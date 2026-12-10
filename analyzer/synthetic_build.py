"""Build SGE-V1-synth dataset views from extracted/. Offline, deterministic (seed 42).

Views (dataset/):
  chat.jsonl       - merged chat SFT rows: toolcall trajectories + alpaca-as-chat
                     PerGen/Qwen rows. Each row: {id, source, split, messages[, tools, metadata]}
  toolcall.jsonl   - one row per tool_call paired with its tool observation (capped)
  alpaca.jsonl     - canonical instruction rows (Qwen Tier-2 winners; PerGen superseded kept flagged)
  splits.json      - toolcall: original splits respected. alpaca: instruction-group 80/10/10.
  stats.json       - counts/chars/token estimates + overlap/dedup tallies
"""
import json, sys, random, collections
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from synth_common import EXTRACTED, DATASET, cap_text, norm, sha_norm

SEED = 42

def load_jsonl(p):
    with open(p) as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)

def toolcall_to_chat(r):
    msgs = []
    for m in r.get("messages") or []:
        if not isinstance(m, dict):
            continue
        role = m.get("role")
        if role == "tool":
            content, trunc = cap_text(m.get("content") or "")
            msgs.append({"role": "tool", "content": content, "tool_call_id": m.get("tool_call_id"),
                         "truncated": trunc})
        elif role == "assistant" and m.get("tool_calls"):
            am = {"role": "assistant", "content": m.get("content") or "", "tool_calls": m.get("tool_calls")}
            msgs.append(am)
        else:
            msgs.append({"role": role, "content": m.get("content") or ""})
    return {"id": r.get("id"), "source": r.get("source"), "split": r.get("split_original"),
            "kind": "toolcall", "tools": r.get("tools") or [], "metadata": r.get("metadata") or {},
            "messages": msgs}

def alpaca_to_chat(r):
    # conversation-array outputs become multi-turn messages after the instruction turn
    instr = (r.get("instruction") or "").strip()
    inp = (r.get("input") or "").strip()
    user_text = instr + (("\n\n" + inp) if inp else "")
    msgs = []
    if r.get("output_is_messages"):
        msgs.append({"role": "user", "content": user_text})
        for m in (r.get("output_messages") or []):
            if isinstance(m, dict):
                msgs.append({"role": m.get("role", "assistant"), "content": m.get("content") or ""})
    else:
        msgs.append({"role": "user", "content": user_text})
        msgs.append({"role": "assistant", "content": r.get("output") or ""})
    return {"id": f"{r.get('source')}:{r.get('file')}:{r.get('row_idx')}",
            "source": r.get("source"), "kind": "alpaca",
            "file": r.get("file"), "messages": msgs,
            "metadata": {"category": r.get("category"), "difficulty": r.get("difficulty"),
                         "instr_sha": r.get("instr_sha")}}

def main():
    DATASET.mkdir(parents=True, exist_ok=True)
    alpaca = list(load_jsonl(EXTRACTED / "alpaca_rows.jsonl"))
    tools_in = list(load_jsonl(EXTRACTED / "toolcall_rows.jsonl"))

    # ---- alpaca canonicalization ----
    # Keep: pergen non-tier2, qwen tier2 (winners), anthro responses. Flag/drop:
    # pergen superseded tier2 (kept in extracted, excluded from views), prompt_only, phase_zero.
    canonical = []
    excluded = collections.Counter()
    for r in alpaca:
        if r.get("prompt_only"):
            excluded["prompt_only_anthro"] += 1
            continue
        if r.get("phase_zero"):
            excluded["phase_zero_quarantined"] += 1
            continue
        if r.get("source") == "pergen_v4_superseded_tier2":
            excluded["pergen_tier2_superseded_by_qwen"] += 1
            continue
        if not (r.get("output") or "").strip() and not r.get("output_is_messages"):
            excluded["empty_output"] += 1
            continue
        canonical.append(r)

    # exact (instruction,output) dedup within canonical (keep first; Qwen winners already unique)
    seen_pair = set()
    deduped = []
    dup_skipped = 0
    for r in canonical:
        key = (r.get("instr_sha"), r.get("pair_sha"))
        if key in seen_pair:
            dup_skipped += 1
            continue
        seen_pair.add(key)
        deduped.append(r)
    canonical = deduped

    # instruction-group split for alpaca (same instruction never crosses splits; seed 42)
    rng = random.Random(SEED)
    groups = sorted({r["instr_sha"] for r in canonical})
    rng.shuffle(groups)
    n = len(groups)
    n_test = max(1, round(n * 0.10)); n_val = max(1, round(n * 0.10))
    test_g, val_g = set(groups[:n_test]), set(groups[n_test:n_test + n_val])
    def alpaca_split(r):
        g = r["instr_sha"]
        return "test" if g in test_g else ("val" if g in val_g else "train")

    # toolcall content-hash dedup across 5k+gapfill (ids overlap; keep 5k copy, flag gapfill dups)
    # Hash on normalized messages JSON (content-level). Keep first occurrence in 5k-first order.
    seen_tc = set()
    tc_kept, tc_dup = [], 0
    for r in sorted(tools_in, key=lambda x: (0 if x["source"] == "toolcall-5k" else 1, x["id"] or "")):
        blob = json.dumps(r.get("messages") or [], sort_keys=True, ensure_ascii=False)
        h = sha_norm(blob)
        if h in seen_tc:
            tc_dup += 1
            continue
        seen_tc.add(h)
        tc_kept.append(r)

    # ---- build views ----
    chat_rows = []
    for r in tc_kept:
        chat_rows.append(toolcall_to_chat(r))
    for r in canonical:
        c = alpaca_to_chat(r)
        c["split"] = alpaca_split(r)
        chat_rows.append(c)

    # toolcall exploded view (pair tool_calls with tool observations by order/id)
    tool_rows = []
    for r in tc_kept:
        msgs = r.get("messages") or []
        # index tool observations in order
        tool_msgs = [m for m in msgs if isinstance(m, dict) and m.get("role") == "tool"]
        ti = 0
        for m in msgs:
            if not (isinstance(m, dict) and m.get("tool_calls")):
                continue
            for tc in m["tool_calls"]:
                obs = tool_msgs[ti] if ti < len(tool_msgs) else {}
                ti += 1
                fn = (tc.get("function") or tc) if isinstance(tc, dict) else {}
                out_capped, trunc = cap_text(obs.get("content") or "")
                tool_rows.append({"source": r.get("source"), "id": r.get("id"),
                                  "split": r.get("split_original"),
                                  "tool": fn.get("name"), "arguments": fn.get("arguments"),
                                  "tool_call_id": tc.get("id") if isinstance(tc, dict) else None,
                                  "output": out_capped, "output_truncated": trunc})

    def write_jsonl(path, rows):
        with open(path, "w") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return len(rows)

    counts_chat = write_jsonl(DATASET / "chat.jsonl", chat_rows)
    counts_tool = write_jsonl(DATASET / "toolcall.jsonl", tool_rows)
    # alpaca.jsonl: canonical instruction rows with split assigned
    alpaca_view = []
    for r in canonical:
        v = dict(r)
        v["split"] = alpaca_split(r)
        alpaca_view.append(v)
    counts_alp = write_jsonl(DATASET / "alpaca.jsonl", alpaca_view)

    # splits summary
    tc_split_counts = collections.Counter(r["split"] for r in chat_rows if r.get("kind") == "toolcall")
    alp_split_counts = collections.Counter(r["split"] for r in alpaca_view)
    splits = {
        "seed": SEED,
        "toolcall": {"method": "original splits.jsonl respected (verified functional); content-hash dedup across 5k/gapfill",
                     "counts": dict(tc_split_counts), "cross_content_dups_skipped": tc_dup},
        "alpaca": {"method": "instruction-group 80/10/10 (same normalized instruction in one split)",
                   "groups": len(groups), "counts": dict(alp_split_counts)},
    }
    (DATASET / "splits.json").write_text(json.dumps(splits, indent=2))

    def est(rows, fn):
        chars = sum(len(fn(r) or "") for r in rows)
        return {"chars": chars, "est_tokens_chars4": chars // 4}

    stats = {
        "counts": {"chat": counts_chat, "toolcall_exploded": counts_tool, "alpaca": counts_alp},
        "alpaca_excluded": dict(excluded),
        "alpaca_pair_dups_skipped": dup_skipped,
        "toolcall_cross_content_dups_skipped": tc_dup,
        "toolcall_rows_in": len(tools_in),
        "alpaca_rows_in": len(alpaca),
        "by_source_chat": dict(collections.Counter(r.get("source") for r in chat_rows)),
        "by_split_chat": dict(collections.Counter(r.get("split") for r in chat_rows)),
        "chat_est": est(chat_rows, lambda r: json.dumps(r.get("messages") or [])),
        "toolcall_est": est(tool_rows, lambda r: (r.get("output") or "") + json.dumps(r.get("arguments") or "")),
        "alpaca_est": est(alpaca_view, lambda r: (r.get("instruction") or "") + (r.get("output") or "")),
        "splits": splits,
    }
    (DATASET / "stats.json").write_text(json.dumps(stats, indent=2, default=str))
    print(json.dumps({k: stats[k] for k in ("counts", "alpaca_excluded", "alpaca_pair_dups_skipped",
                                            "toolcall_cross_content_dups_skipped", "by_source_chat")}, indent=2))
    print("wrote dataset/{chat,toolcall,alpaca}.jsonl splits.json stats.json")

if __name__ == "__main__":
    main()
