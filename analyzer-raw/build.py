"""Build training-ready JSONL views from extracted/. Offline, deterministic (seed 42).

Outputs (dataset/):
  trajectories.jsonl  - one row per session, ordered messages (OpenCode) — full fidelity
  chat.jsonl          - {messages:[...]} per session (user/assistant text + tool calls)
  toolcall.jsonl      - one row per completed toolcall (deduped output, capped)
  reasoning.jsonl     - one row per reasoning trace >= REASONING_FLOOR chars
  codex_trajectories.jsonl - normalized Codex threads (stub threads flagged)
  splits.json         - session-level 80/10/10 split assignment
  stats.json          - counts, chars, token estimates, dedup stats
"""
import json, sys, hashlib, random, collections
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import EXTRACTED, DATASET, TOOL_CAP, REASONING_FLOOR

SEED = 42

def cap_text(s, cap=TOOL_CAP):
    if len(s) <= cap:
        return s, False
    head = cap // 2
    tail = cap - head
    return s[:head] + f"\n[...TRUNCATED {len(s)-cap} chars omitted...]\n" + s[-tail:], True

def load_jsonl(p):
    with open(p) as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)

def main():
    DATASET.mkdir(parents=True, exist_ok=True)
    sessions = list(load_jsonl(EXTRACTED / "sessions.jsonl"))
    messages = list(load_jsonl(EXTRACTED / "messages.jsonl"))
    parts = list(load_jsonl(EXTRACTED / "parts.jsonl"))

    msg_by_id = {m["id"]: m for m in messages}
    parts_by_msg = collections.defaultdict(list)
    parts_by_sess = collections.defaultdict(list)
    for p in parts:
        parts_by_msg[p["message_id"]].append(p)
        parts_by_sess[p["session_id"]].append(p)
    for d in (parts_by_msg, parts_by_sess):
        for v in d.values():
            v.sort(key=lambda x: (x["time_created"], x["id"]))

    # ordered messages per session
    msgs_by_sess = collections.defaultdict(list)
    for m in messages:
        msgs_by_sess[m["session_id"]].append(m)
    for v in msgs_by_sess.values():
        v.sort(key=lambda x: (x["time_created"], x["id"]))

    # ---- trajectories.jsonl + chat.jsonl ----
    traj_rows, chat_rows = [], []
    for s in sessions:
        sid = s["id"]
        turns = []
        for m in msgs_by_sess.get(sid, []):
            mp = parts_by_msg.get(m["id"], [])
            turn = {"message_id": m["id"], "role": m["role"], "agent": m.get("agent"),
                    "modelID": m.get("modelID"), "time_created": m["time_created"], "parts": []}
            for p in mp:
                if p["type"] in ("text", "reasoning"):
                    turn["parts"].append({"type": p["type"], "text": p["text"]})
                elif p["type"] == "tool":
                    turn["parts"].append({"type": "tool", "tool": p.get("tool"), "status": p.get("status"),
                                          "input": p.get("input"), "output_sha256": p.get("output_sha256"),
                                          "output_chars": p.get("output_chars")})
                # step-start/step-finish/compaction: omitted from views (token sums kept in session row)
            turns.append(turn)
        traj_rows.append({"session_id": sid, "source": s["source"], "title": s.get("title"),
                          "parent_id": s.get("parent_id"), "agent": s.get("agent"), "model": s.get("model"),
                          "tokens_input": s.get("tokens_input"), "tokens_output": s.get("tokens_output"),
                          "tokens_reasoning": s.get("tokens_reasoning"), "tokens_cache_read": s.get("tokens_cache_read"),
                          "messages": turns})
        # chat view: user text + assistant text/tool_calls (tool role carries capped output)
        cmsgs = []
        for m in msgs_by_sess.get(sid, []):
            mp = parts_by_msg.get(m["id"], [])
            texts = [p["text"] for p in mp if p["type"] == "text"]
            reasoning = [p["text"] for p in mp if p["type"] == "reasoning" and len(p.get("text") or "") >= REASONING_FLOOR]
            tools = [p for p in mp if p["type"] == "tool"]
            content = "\n".join(texts).strip()
            if m["role"] == "user":
                if content:
                    cmsgs.append({"role": "user", "content": content})
            else:
                am = {"role": "assistant", "content": content}
                if reasoning:
                    am["reasoning"] = "\n\n".join(reasoning)
                if tools:
                    am["tool_calls"] = [{"tool": p.get("tool"), "input": p.get("input"),
                                         "status": p.get("status")} for p in tools]
                if content or tools or reasoning:
                    cmsgs.append(am)
                # tool results as following tool messages (capped in toolcall view; full hash here)
                for p in tools:
                    out_capped, _ = cap_text(p.get("output") or "")
                    cmsgs.append({"role": "tool", "name": p.get("tool"),
                                  "content": out_capped, "output_sha256": p.get("output_sha256")})
        if cmsgs:
            chat_rows.append({"session_id": sid, "source": s["source"], "messages": cmsgs})

    # ---- toolcall.jsonl (dedup by output hash, cap outputs; keep errors verbatim) ----
    seen_hash = {}
    tool_rows = []
    dup_skipped = 0
    for p in parts:
        if p["type"] != "tool":
            continue
        h = p.get("output_sha256") or ""
        if h and h in seen_hash and p.get("status") != "error":
            dup_skipped += 1
            continue
        if h:
            seen_hash[h] = p["id"]
        out = p.get("output") or ""
        if p.get("status") == "error":
            out_view, trunc = out, False
        else:
            out_view, trunc = cap_text(out)
        tool_rows.append({"session_id": p["session_id"], "message_id": p["message_id"],
                          "source": p.get("source"), "tool": p.get("tool"), "status": p.get("status"),
                          "title": p.get("title"), "input": p.get("input"),
                          "output": out_view, "output_truncated": trunc,
                          "output_chars_full": p.get("output_chars"), "output_sha256": h})

    # ---- reasoning.jsonl ----
    rsess = {s["id"]: s for s in sessions}
    reasoning_rows = []
    dropped_short = dropped_empty = 0
    for p in parts:
        if p["type"] != "reasoning":
            continue
        t = p.get("text") or ""
        if not t.strip():
            dropped_empty += 1; continue
        if len(t) < REASONING_FLOOR:
            dropped_short += 1; continue
        reasoning_rows.append({"session_id": p["session_id"], "message_id": p["message_id"],
                               "source": p.get("source"), "model": (rsess.get(p["session_id"]) or {}).get("model"),
                               "reasoning": t, "chars": len(t)})

    # ---- codex trajectories ----
    codex_rows = []
    codex_path = EXTRACTED / "codex_rollouts.jsonl"
    by_file = collections.defaultdict(list)
    for r in load_jsonl(codex_path):
        by_file[r["file"]].append(r)
    for fname, rows in sorted(by_file.items()):
        kinds = collections.Counter(r["type"] for r in rows)
        substantive = len(rows) > 20
        codex_rows.append({"file": fname, "lines": len(rows), "kinds": dict(kinds),
                           "substantive": substantive,
                           "note": "substantive" if substantive else "stub (9-12 lines; setup only)"})

    # ---- session-level split 80/10/10 (stratified-ish by source+root/child) ----
    rng = random.Random(SEED)
    ids = sorted(s["id"] for s in sessions)
    rng.shuffle(ids)
    n = len(ids)
    n_test = max(1, round(n * 0.10)); n_val = max(1, round(n * 0.10))
    test_ids, val_ids, train_ids = set(ids[:n_test]), set(ids[n_test:n_test + n_val]), set(ids[n_test + n_val:])
    def split_of(sid):
        return "test" if sid in test_ids else ("val" if sid in val_ids else "train")

    def write_jsonl(path, rows):
        with open(path, "w") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        return len(rows)

    counts = {
        "trajectories": write_jsonl(DATASET / "trajectories.jsonl", traj_rows),
        "chat": write_jsonl(DATASET / "chat.jsonl", chat_rows),
        "toolcall": write_jsonl(DATASET / "toolcall.jsonl", tool_rows),
        "reasoning": write_jsonl(DATASET / "reasoning.jsonl", reasoning_rows),
        "codex_trajectories": write_jsonl(DATASET / "codex_trajectories.jsonl", codex_rows),
    }
    splits = {"seed": SEED, "method": "session-level shuffle 80/10/10",
              "train": sorted(train_ids), "val": sorted(val_ids), "test": sorted(test_ids),
              "counts": {"train": len(train_ids), "val": len(val_ids), "test": len(test_ids)}}
    (DATASET / "splits.json").write_text(json.dumps(splits, indent=2))

    def est_tokens(rows, key_fn):
        chars = sum(len(key_fn(r) or "") for r in rows)
        return {"chars": chars, "est_tokens_chars4": chars // 4}

    stats = {
        "counts": counts,
        "sessions_total": len(sessions),
        "toolcall_dup_skipped": dup_skipped,
        "reasoning_dropped_empty": dropped_empty,
        "reasoning_dropped_short": dropped_short,
        "tool_output_capped_rows": sum(1 for r in tool_rows if r["output_truncated"]),
        "session_tokens": {"input": sum(s.get("tokens_input") or 0 for s in sessions),
                           "output": sum(s.get("tokens_output") or 0 for s in sessions),
                           "reasoning": sum(s.get("tokens_reasoning") or 0 for s in sessions),
                           "cache_read": sum(s.get("tokens_cache_read") or 0 for s in sessions)},
        "chat_est": est_tokens(chat_rows, lambda r: json.dumps(r)),
        "toolcall_est": est_tokens(tool_rows, lambda r: (r.get("output") or "") + json.dumps(r.get("input") or "")),
        "reasoning_est": est_tokens(reasoning_rows, lambda r: r["reasoning"]),
        "splits": splits["counts"],
        "codex": codex_rows,
    }
    (DATASET / "stats.json").write_text(json.dumps(stats, indent=2))
    print(json.dumps({k: stats[k] for k in ("counts", "toolcall_dup_skipped", "reasoning_dropped_short",
                                            "reasoning_dropped_empty", "tool_output_capped_rows", "splits")}, indent=2))
    print("session_tokens:", stats["session_tokens"])
    print("wrote dataset/{trajectories,chat,toolcall,reasoning,codex_trajectories}.jsonl splits.json stats.json")

if __name__ == "__main__":
    main()
