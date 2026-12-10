"""Profile frozen synthetic snapshot. Read-only. Writes reports/synth_profile.{json,md}."""
import json, sys, collections, zipfile, io
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from synth_common import SNAP, REPORTS, len_stats, norm, sha_norm

def load_jsonl_rows(path, limit=None):
    rows = []
    try:
        with open(path, errors="ignore") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except Exception:
                    rows.append({"_bad_json": line[:120]})
                if limit and len(rows) >= limit:
                    break
    except Exception as e:
        return [{"_error": str(e)}]
    return rows

def instr_of(r):
    if not isinstance(r, dict):
        return ""
    return r.get("instruction") or r.get("prompt") or r.get("question") or ""

def out_str(r):
    if not isinstance(r, dict):
        return ""
    o = r.get("output", "")
    if isinstance(o, str):
        return o
    if isinstance(o, list):
        parts = []
        for x in o:
            if isinstance(x, dict):
                parts.append(str(x.get("content", "")))
            else:
                parts.append(str(x))
        return "\n".join(parts)
    if isinstance(o, dict):
        return json.dumps(o, sort_keys=True)
    return str(o or "")

def profile_file(path, rel):
    p = Path(path)
    info = {"path": rel, "bytes": p.stat().st_size}
    if p.suffix == ".jsonl":
        rows = load_jsonl_rows(p)
        info["rows"] = len(rows)
        if rows:
            info["keys"] = sorted(rows[0].keys())
            info["key_shapes_top"] = collections.Counter(tuple(sorted((r or {}).keys())) for r in rows if isinstance(r, dict)).most_common(3)
            info["key_shapes_top"] = [(list(k), v) for k, v in info["key_shapes_top"]]
            info["instr_distinct"] = len({sha_norm(instr_of(r)) for r in rows if isinstance(r, dict)})
            info["out_distinct"] = len({sha_norm(out_str(r)) for r in rows if isinstance(r, dict)})
            info["out_chars"] = len_stats([len(out_str(r)) for r in rows if isinstance(r, dict)])
            info["instr_chars"] = len_stats([len(instr_of(r)) for r in rows if isinstance(r, dict)])
            info["bad_rows"] = sum(1 for r in rows if isinstance(r, dict) and "_bad_json" in r)
            # role hist if messages present
            roles = collections.Counter()
            tools = collections.Counter()
            for r in rows[:2000]:
                if isinstance(r, dict):
                    for m in (r.get("messages") or []):
                        if isinstance(m, dict):
                            roles[m.get("role", "?")] += 1
                            for tc in (m.get("tool_calls") or []):
                                fn = ((tc.get("function") or tc).get("name") if isinstance(tc, dict) else None)
                                if fn:
                                    tools[fn] += 1
            if roles:
                info["roles_sample2000"] = dict(roles)
                info["tools_sample2000"] = dict(tools)
    elif p.suffix == ".csv":
        lines = sum(1 for _ in open(p, errors="ignore"))
        info["lines"] = lines
        info["note"] = "csv original (header row included in lines)"
    elif p.suffix == ".txt":
        data = p.read_bytes()
        info["lines"] = data.count(b"\n") + 1
        info["note"] = "derived text render"
    return info

def check_toolcall_splits():
    out = {}
    for label, base in [("toolcall-5k", SNAP / "toolcall-5k/data"),
                        ("toolcall-gapfill", SNAP / "toolcall-gapfill/data2")]:
        try:
            splits = {}
            for line in open(base / "splits.jsonl"):
                o = json.loads(line)
                splits[o["id"]] = o.get("split")
            train_ids = set()
            test_ids = set()
            for line in open(base / "train.jsonl"):
                train_ids.add(json.loads(line)["id"])
            for line in open(base / "test.jsonl"):
                test_ids.add(json.loads(line)["id"])
            s_train = {k for k, v in splits.items() if v == "train"}
            s_test = {k for k, v in splits.items() if v == "test"}
            out[label] = {
                "splits_jsonl_rows": len(splits), "splits_train": len(s_train), "splits_test": len(s_test),
                "train_file": len(train_ids), "test_file": len(test_ids),
                "train_overlap_test_file": len(train_ids & test_ids),
                "splits_train_eq_train_file": s_train == train_ids,
                "splits_test_eq_test_file": s_test == test_ids,
                "functional": (s_train == train_ids and s_test == test_ids and not (train_ids & test_ids)),
            }
        except Exception as e:
            out[label] = {"error": str(e)}
    # cross-set id overlap
    try:
        a = {json.loads(l)["id"] for l in open(SNAP / "toolcall-5k/data/splits.jsonl")}
        b = {json.loads(l)["id"] for l in open(SNAP / "toolcall-gapfill/data2/splits.jsonl")}
        out["cross_id_overlap"] = {"5k": len(a), "gapfill": len(b), "overlap": len(a & b), "gapfill_subset_of_5k": b <= a}
    except Exception as e:
        out["cross_id_overlap"] = {"error": str(e)}
    return out

def main():
    REPORTS.mkdir(parents=True, exist_ok=True)
    files = []
    for p in sorted(SNAP.rglob("*")):
        if p.is_file() and p.suffix in (".jsonl", ".csv", ".txt") and "manifest" not in p.name and "SHA256SUMS" not in p.name:
            files.append(profile_file(p, str(p.relative_to(SNAP))))
    # PerGen vs Qwen overlap (canonical extracted trees)
    pergen_dir = SNAP / "extracted/PerGen_v4_cleaned"
    qwen_dir = SNAP / "extracted/QwenGen_v1/datasets/qwen_regenerated"
    overlap = {}
    if pergen_dir.exists() and qwen_dir.exists():
        per_by = {p.name: p for p in pergen_dir.glob("*.jsonl")}
        q_by = {p.name: p for p in qwen_dir.glob("*.jsonl")}
        for base in sorted(set(per_by) & set(q_by)):
            pr = load_jsonl_rows(per_by[base])
            qr = load_jsonl_rows(q_by[base])
            pi = {sha_norm(instr_of(r)) for r in pr}
            qi = {sha_norm(instr_of(r)) for r in qr}
            po = {sha_norm(out_str(r)) for r in pr}
            qo = {sha_norm(out_str(r)) for r in qr}
            overlap[base] = {"pergen_rows": len(pr), "qwen_rows": len(qr),
                             "instr_distinct_pergen": len(pi), "instr_distinct_qwen": len(qi),
                             "instr_overlap": len(pi & qi),
                             "out_distinct_pergen": len(po), "out_distinct_qwen": len(qo),
                             "out_overlap": len(po & qo)}
    rep = {"files": files, "toolcall_splits": check_toolcall_splits(), "pergen_qwen_overlap": overlap}
    (REPORTS / "synth_profile.json").write_text(json.dumps(rep, indent=2, default=str))
    lines = ["# Synthetic profile (frozen snapshot)", "",
             f"Files profiled: {len(files)}", "",
             "## Toolcall splits validity"]
    for k, v in rep["toolcall_splits"].items():
        lines.append(f"- {k}: {v}")
    lines += ["", "## PerGen v4 vs QwenGen (shared basenames)"]
    for k, v in overlap.items():
        lines.append(f"- {k}: instr_overlap={v['instr_overlap']} out_overlap={v['out_overlap']} pergen_out_distinct={v['out_distinct_pergen']} qwen_out_distinct={v['out_distinct_qwen']}")
    lines += ["", "## Files"]
    for f in files:
        lines.append(f"- {f['path']} bytes={f['bytes']} rows={f.get('rows', f.get('lines', '?'))} instr_distinct={f.get('instr_distinct','-')} out_distinct={f.get('out_distinct','-')}")
    (REPORTS / "synth_profile.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[:60]))

if __name__ == "__main__":
    main()
