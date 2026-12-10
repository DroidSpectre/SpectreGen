"""Build hybrid topic layer: dataset/topics/{index.jsonl, taxonomy.json, stats.json}
plus add topic/behavior/concepts into dataset/chat.jsonl + alpaca.jsonl (in place, content untouched).

Index rows point into canonical views (no duplication). Taxonomy: see dataset/topics/taxonomy.json.
Balance: natural/proportional (no resampling). Offline, deterministic.
"""
import json, sys, collections
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from synth_common import SYNTH, DATASET

TOPICS_DIR = DATASET / "topics"
TAX_PATH = TOPICS_DIR / "taxonomy.json"

def load_jsonl(p):
    with open(p) as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)

def main():
    tax = json.loads(TAX_PATH.read_text())
    topics = tax["topics"]
    # file -> topic (first match wins in rules order; files are unique per topic except conversation cats)
    file_to_topic = {}
    cat_to_topic = {}
    for tname, tdef in topics.items():
        for fn in tdef.get("files", []):
            file_to_topic.setdefault(fn, tname)
        for c in tdef.get("categories", []):
            cat_to_topic.setdefault(c, tname)
    # Explicit priority overrides (same as rules order): programming/conversation files win.
    # file_to_topic built in dict order; ensure conversation/programming files map correctly:
    for fn in ["python_500.jsonl", "c_cpp_500.jsonl", "java_android_500.jsonl"]:
        file_to_topic[fn] = "programming"
    for fn in ["multi_turn_chat_5k.jsonl", "mature_comm_skills_1k.jsonl",
               "simulated_conversations_1500.jsonl", "synthetic_multi_turn_chat_500.jsonl"]:
        file_to_topic[fn] = "conversation"
    behaviors = tax["toolcall_behaviors"]

    def alpaca_topic(row):
        fn = row.get("file") or ""
        if fn in file_to_topic:
            return file_to_topic[fn]
        cat = str(row.get("category") or "")
        return cat_to_topic.get(cat, "general_reasoning")

    # concepts lookup for chat rows: alpaca.jsonl has concepts; chat alpaca metadata lacks it.
    alpaca_rows = list(load_jsonl(DATASET / "alpaca.jsonl"))
    concepts_by_id = {}
    topic_by_alpaca_id = {}
    for r in alpaca_rows:
        key = f"{r.get('source')}:{r.get('file')}:{r.get('row_idx')}"
        concepts_by_id[key] = r.get("concepts")
        topic_by_alpaca_id[key] = alpaca_topic(r)

    # --- rewrite alpaca.jsonl with topic field (append field; preserve all else) ---
    with open(DATASET / "alpaca.jsonl", "w") as out:
        for r in alpaca_rows:
            r2 = dict(r)
            r2["topic"] = alpaca_topic(r)
            out.write(json.dumps(r2, ensure_ascii=False) + "\n")

    # --- rewrite chat.jsonl with topic/behavior/concepts ---
    chat_rows = list(load_jsonl(DATASET / "chat.jsonl"))
    unmapped = collections.Counter()
    for r in chat_rows:
        if r.get("kind") == "toolcall":
            code = str((r.get("metadata") or {}).get("category") or "")
            bkey = f"{r.get('source')}:{code}"
            beh = behaviors.get(bkey)
            if beh is None:
                unmapped[bkey] += 1
                beh = "toolcall"
            r["behavior"] = beh
            r["toolcall_code"] = code
            r["topic"] = "toolcall"
        elif r.get("kind") == "alpaca":
            rid = r.get("id") or ""
            r["topic"] = topic_by_alpaca_id.get(rid) or alpaca_topic(
                {"file": (r.get("metadata") or {}).get("file") or "",
                 "category": (r.get("metadata") or {}).get("category")})
            # restore concepts into metadata (was dropped in chat view)
            md = r.get("metadata") or {}
            if concepts_by_id.get(rid) is not None:
                md["concepts"] = concepts_by_id[rid]
                r["metadata"] = md
            r["behavior"] = None
    with open(DATASET / "chat.jsonl", "w") as out:
        for r in chat_rows:
            out.write(json.dumps(r, ensure_ascii=False) + "\n")

    # --- also add topic to toolcall.jsonl rows (via chat lookup by source+id+split) ---
    tc_topic = {}
    for r in chat_rows:
        if r.get("kind") == "toolcall":
            tc_topic[(r.get("source"), r.get("id"))] = (r.get("topic"), r.get("behavior"))
    tool_rows = list(load_jsonl(DATASET / "toolcall.jsonl"))
    with open(DATASET / "toolcall.jsonl", "w") as out:
        for t in tool_rows:
            tp, bh = tc_topic.get((t.get("source"), t.get("id")), ("toolcall", None))
            t2 = dict(t)
            t2["topic"] = tp
            t2["behavior"] = bh
            out.write(json.dumps(t2, ensure_ascii=False) + "\n")

    # --- build index.jsonl (one line per chat row; alpaca rows covered via chat) ---
    counts = collections.Counter()
    tok_by_topic = collections.Counter()
    index_rows = []
    for r in chat_rows:
        # rough token estimate from messages payload
        chars = len(json.dumps(r.get("messages") or []))
        tok = chars // 4
        topic = r.get("topic") or "general_reasoning"
        counts[topic] += 1
        tok_by_topic[topic] += tok
        index_rows.append({
            "id": r.get("id"), "kind": r.get("kind"), "source": r.get("source"),
            "topic": topic, "behavior": r.get("behavior"),
            "file": (r.get("metadata") or {}).get("file") or r.get("file"),
            "category": (r.get("metadata") or {}).get("category"),
            "difficulty": (r.get("metadata") or {}).get("difficulty"),
            "split": r.get("split"), "tok_est": tok,
            "view": "chat",
        })
    with open(TOPICS_DIR / "index.jsonl", "w") as out:
        for row in index_rows:
            out.write(json.dumps(row, ensure_ascii=False) + "\n")

    stats = {
        "topics_named": sorted(topics.keys()),
        "chat_rows": len(chat_rows),
        "counts_by_topic": dict(counts.most_common()),
        "tok_est_by_topic": dict(tok_by_topic.most_common()),
        "unmapped_toolcall_codes": dict(unmapped),
        "balance_policy": tax.get("balance_policy"),
        "note": "toolcall rows carry topic=toolcall + behavior axis; alpaca rows carry 12-group topic. Index tok_est = len(messages JSON)//4.",
    }
    (TOPICS_DIR / "stats.json").write_text(json.dumps(stats, indent=2))
    print(json.dumps(stats, indent=2))

if __name__ == "__main__":
    main()
