"""Materialize a topic/behavior/split subset from canonical chat.jsonl via topics/index.jsonl.

Hybrid model: canonical views stay single-sourced; this streams matching rows to a
temporary output file on demand (delete after training). No shards are stored.

Usage:
  python3 materialize_topic.py --list-topics
  python3 materialize_topic.py --topic math --split train -o /tmp/out.jsonl
  python3 materialize_topic.py --behavior verify_loop --split test -o out.jsonl
  python3 materialize_topic.py --topic programming -o out.jsonl
"""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from synth_common import DATASET

def load_index():
    p = DATASET / "topics/index.jsonl"
    return [json.loads(l) for l in open(p) if l.strip()]

def main():
    ap = argparse.ArgumentParser(description="Materialize topic subset from chat.jsonl")
    ap.add_argument("--topic", help="topic group (e.g. math, anthropology, toolcall)")
    ap.add_argument("--behavior", help="toolcall behavior (e.g. verify_loop, refusal)")
    ap.add_argument("--split", choices=["train", "val", "test"], help="restrict to split")
    ap.add_argument("--list-topics", action="store_true", help="list topics/behaviors with counts and exit")
    ap.add_argument("-o", "--out", required=False, help="output JSONL path")
    args = ap.parse_args()

    index = load_index()
    if args.list_topics:
        from collections import Counter
        print("topics:")
        for k, v in Counter(r.get("topic") for r in index).most_common():
            print(f"  {v:6d}  {k}")
        print("behaviors (toolcall):")
        for k, v in Counter(r.get("behavior") for r in index if r.get("behavior")).most_common():
            print(f"  {v:6d}  {k}")
        print("splits:")
        for k, v in Counter(r.get("split") for r in index).most_common():
            print(f"  {v:6d}  {k}")
        return
    if not args.out:
        ap.error("--out is required (or use --list-topics)")
    keep = set()
    for r in index:
        if args.topic and r.get("topic") != args.topic:
            continue
        if args.behavior and r.get("behavior") != args.behavior:
            continue
        if args.split and r.get("split") != args.split:
            continue
        # ids collide across toolcall sources (trace-* reused) -> composite key required
        keep.add((r.get("source"), r.get("id")))
    n_in = n_out = 0
    with open(DATASET / "chat.jsonl") as fin, open(args.out, "w") as fout:
        for line in fin:
            if not line.strip():
                continue
            n_in += 1
            row = json.loads(line)
            if (row.get("source"), row.get("id")) in keep:
                fout.write(line if line.endswith("\n") else line + "\n")
                n_out += 1
    print(f"matched {n_out} / {n_in} chat rows -> {args.out} (topic={args.topic} behavior={args.behavior} split={args.split})")

if __name__ == "__main__":
    main()
