"""Extract/normalize synthetic snapshot -> extracted/*.jsonl. Redacts secrets.

Canonical sources (everything else frozen as inventory/audit only):
  - toolcall-5k + toolcall-gapfill (messages/tools/metadata, original splits)
  - PerGen v4 cleaned tree (33 files) with QwenGen Tier-2 overrides
  - QwenGen cultural anthropology responses_800 (instructions_5k prompt-only)
Outputs: alpaca_rows.jsonl (unified instruction rows), toolcall_rows.jsonl, inventory.json
"""
import json, sys, collections, csv, io
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from synth_common import SNAP, EXTRACTED, redact, redact_obj, norm, sha_norm, sha_text

TIER2_FILES = {
    "PerGen-2-5k.jsonl", "advanced_highschool_dataset_2500.jsonl", "alpaca_format_chat_1k.jsonl",
    "fine_arts_creative_expression_2750.jsonl", "language_communication_2500.jsonl",
    "perp_alpaca_chat_1k_v2.jsonl", "practical_skills_life_readiness_3000.jsonl",
    "social_studies_and_civics_2500.jsonl", "stem_associate_level_dataset_2500.jsonl",
}

def out_str(r):
    o = r.get("output", "") if isinstance(r, dict) else ""
    if isinstance(o, str):
        return o
    if isinstance(o, list):
        parts = []
        for x in o:
            parts.append(str(x.get("content", "") if isinstance(x, dict) else x))
        return "\n".join(parts)
    if isinstance(o, dict):
        return json.dumps(o, sort_keys=True)
    return str(o or "")

def load_rows(path):
    rows = []
    with open(path, errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                rows.append({"_bad_json": line[:120]})
    return rows

def extract_alpaca():
    rows_out = []
    stats = collections.Counter()
    pergen_dir = SNAP / "extracted/PerGen_v4_cleaned"
    qwen_dir = SNAP / "extracted/QwenGen_v1/datasets/qwen_regenerated"
    # PerGen v4 canonical; Tier-2 files overridden by Qwen (unique outputs). Keep PerGen copies flagged superseded.
    pergen_files = sorted(pergen_dir.glob("*.jsonl"))
    for pf in pergen_files:
        base = pf.name
        is_tier2 = base in TIER2_FILES
        is_phase0 = base == "0-Phase_Zero_tokenizer_vocab_dataset.jsonl"
        for idx, r in enumerate(load_rows(pf)):
            if not isinstance(r, dict) or "_bad_json" in r:
                stats["pergen_bad"] += 1
                continue
            instr = r.get("instruction") or ""
            inp = r.get("input") or ""
            outv = r.get("output")
            # conversation variant: output is message array
            if isinstance(outv, list):
                stats["pergen_conversation_array"] += 1
            out_s = out_str(r)
            rec = {"source": "pergen_v4" + ("_superseded_tier2" if is_tier2 else ""),
                   "file": base, "row_idx": idx,
                   "instruction": redact(instr), "input": redact(inp if isinstance(inp, str) else str(inp)),
                   "output": redact(out_s),
                   "output_is_messages": isinstance(outv, list),
                   "output_messages": redact_obj(outv) if isinstance(outv, list) else None,
                   "category": r.get("category") or r.get("conversation_type"),
                   "difficulty": r.get("difficulty"),
                   "concepts": r.get("concepts"),
                   "keys": sorted(r.keys()),
                   "instr_sha": sha_norm(instr), "pair_sha": sha_norm(instr + "\n@@\n" + out_s),
                   "phase_zero": is_phase0, "tier2": is_tier2}
            rows_out.append(rec)
            stats["pergen_rows"] += 1
    # Qwen Tier-2 winners
    for qf in sorted(qwen_dir.glob("*.jsonl")):
        base = qf.name
        for idx, r in enumerate(load_rows(qf)):
            if not isinstance(r, dict) or "_bad_json" in r:
                stats["qwen_bad"] += 1
                continue
            instr = r.get("instruction") or ""
            out_s = out_str(r)
            rec = {"source": "qwen_v45_tier2", "file": base, "row_idx": idx,
                   "instruction": redact(instr), "input": redact(r.get("input") or ""),
                   "output": redact(out_s),
                   "output_is_messages": isinstance(r.get("output"), list),
                   "output_messages": redact_obj(r.get("output")) if isinstance(r.get("output"), list) else None,
                   "category": r.get("category"), "difficulty": r.get("difficulty"),
                   "concepts": r.get("concepts"), "keys": sorted(r.keys()),
                   "instr_sha": sha_norm(instr), "pair_sha": sha_norm(instr + "\n@@\n" + out_s),
                   "phase_zero": False, "tier2": True}
            rows_out.append(rec)
            stats["qwen_tier2_rows"] += 1
    # Anthropology: responses trainable; instructions prompt-only
    anth = SNAP / "extracted/QwenGen_v1/datasets/cultural_anthropology"
    for idx, r in enumerate(load_rows(anth / "responses_800.jsonl")):
        if not isinstance(r, dict):
            continue
        instr = r.get("instruction") or ""
        out_s = out_str(r)
        rec = {"source": "qwen_anthro_responses", "file": "responses_800.jsonl", "row_idx": idx,
               "instruction": redact(instr), "input": redact(r.get("input") or ""),
               "output": redact(out_s), "output_is_messages": False, "output_messages": None,
               "category": r.get("category"), "difficulty": r.get("difficulty"),
               "concepts": r.get("concepts"), "keys": sorted(r.keys()),
               "instr_sha": sha_norm(instr), "pair_sha": sha_norm(instr + "\n@@\n" + out_s),
               "phase_zero": False, "tier2": False}
        rows_out.append(rec)
        stats["anthro_response_rows"] += 1
    prompt_only = 0
    for idx, r in enumerate(load_rows(anth / "instructions_5k.jsonl")):
        if not isinstance(r, dict):
            continue
        instr = r.get("instruction") or ""
        rec = {"source": "qwen_anthro_prompts_only", "file": "instructions_5k.jsonl", "row_idx": idx,
               "instruction": redact(instr), "input": redact(r.get("input") or ""),
               "output": "", "output_is_messages": False, "output_messages": None,
               "category": r.get("category"), "difficulty": r.get("difficulty"),
               "concepts": r.get("concepts"), "keys": sorted(r.keys()),
               "instr_sha": sha_norm(instr), "pair_sha": sha_norm(instr + "\n@@\n"),
               "phase_zero": False, "tier2": False, "prompt_only": True}
        rows_out.append(rec)
        prompt_only += 1
    stats["anthro_prompt_rows"] = prompt_only
    return rows_out, dict(stats)

def extract_toolcall():
    rows_out = []
    stats = collections.Counter()
    for src_label, base in [("toolcall-5k", SNAP / "toolcall-5k/data"),
                            ("toolcall-gapfill", SNAP / "toolcall-gapfill/data2")]:
        # original splits (verified functional in profile)
        split_map = {}
        sp = base / "splits.jsonl"
        if sp.exists():
            for line in open(sp):
                o = json.loads(line)
                split_map[o["id"]] = o.get("split")
        for split_name in ("train", "test"):
            path = base / f"{split_name}.jsonl"
            if not path.exists():
                continue
            for idx, r in enumerate(load_rows(path)):
                if not isinstance(r, dict) or "_bad_json" in r:
                    stats["bad"] += 1
                    continue
                rec = {"source": src_label, "id": r.get("id"), "row_idx": idx,
                       "split_original": split_map.get(r.get("id"), split_name),
                       "split_file": split_name,
                       "messages": redact_obj(r.get("messages") or []),
                       "tools": redact_obj(r.get("tools") or []),
                       "metadata": redact_obj(r.get("metadata") or {})}
                rows_out.append(rec)
                stats[f"{src_label}_{split_name}"] += 1
    return rows_out, dict(stats)

def inventory_extras():
    """Catalog frozen-but-not-canonical material (for data card; not trained on)."""
    inv = {}
    # PerGen-Project raw trees + CSVs
    proj = SNAP / "extracted/PerGen-Project"
    inv["pergen_project_jsonl"] = sorted(str(p.relative_to(proj)) for p in proj.rglob("*.jsonl")) if proj.exists() else []
    inv["pergen_project_csv"] = sorted(str(p.relative_to(proj)) for p in proj.rglob("*.csv")) if proj.exists() else []
    # smollm2 renders
    inv["smollm2"] = sorted(str(p.relative_to(SNAP)) for p in SNAP.rglob("smollm2*.txt"))
    # zips/tarballs
    inv["archives"] = sorted(str(p.relative_to(SNAP)) for p in SNAP.glob("*.zip")) + sorted(str(p.relative_to(SNAP)) for p in SNAP.glob("*.tar.gz"))
    inv["training_data_zip_note"] = "training_data.zip (90,723,186 B, 398 members) inventoried by remote member list only; extracted trees canonical. Not fetched as payload."
    return inv

def main():
    EXTRACTED.mkdir(parents=True, exist_ok=True)
    alpaca, astats = extract_alpaca()
    with open(EXTRACTED / "alpaca_rows.jsonl", "w") as f:
        for r in alpaca:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    tool, tstats = extract_toolcall()
    with open(EXTRACTED / "toolcall_rows.jsonl", "w") as f:
        for r in tool:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    inv = inventory_extras()
    (EXTRACTED / "inventory.json").write_text(json.dumps({"alpaca_stats": astats, "toolcall_stats": tstats, "extras": inv}, indent=2))
    print("alpaca rows:", len(alpaca), astats)
    print("toolcall rows:", len(tool), tstats)
    print("inventory extras: pergen_project jsonl", len(inv["pergen_project_jsonl"]), "csv", len(inv["pergen_project_csv"]))

if __name__ == "__main__":
    main()
