# SpectreGen-v1.0-Ember-synth (SGE-V1-synth) — synthetic datasets

See `/root/SpectreGen/README.md` for the naming and batch-provenance note.
`Ember` identifies the construction batch (freeze/extract/dedup/split/validation),
not the generator of every record. Per-record `source` is authoritative:

- `toolcall-5k`, `toolcall-gapfill` — DSv4Flash-seeded synthetic toolcall trajectories
- `pergen_v4` — script-regenerated PerGen v4 (Tier 1/3/4/5 + math gold sets)
- `qwen_v45_tier2` — Qwen3.5-0.8B-IQ4_XS on Samsung S20 FE via llama.cpp (no reasoning)
- `qwen_anthro_responses` — same Qwen pipeline, anthropology expansion

## Files
| File | Rows | What |
|---|---|---|
| `chat.jsonl` | 26,250 | Unified SFT rows: toolcall trajectories + Alpaca-as-chat (system/user/assistant/tool) |
| `toolcall.jsonl` | 10,535 | One row per tool_call ↔ observation (8K cap; synthetic observations are short, mean 32 chars) |
| `alpaca.jsonl` | 20,419 | Canonical instruction rows with group splits |
| `splits.json` | — | Toolcall: original splits respected. Alpaca: instruction-group 80/10/10 (seed 42) |
| `stats.json` | — | Counts, exclusions, dedup tallies, token estimates |

## Curation decisions (evidence-based)
- **PerGen v4 vs QwenGen (v4.5):** 9 Tier-2 files share 100% of distinct instructions
  (2,782) but ~0% of outputs. PerGen-v4 Tier-2 outputs are heavily templated
  (e.g. fine_arts: 7 distinct outputs / 1,333 rows); Qwen outputs are unique per row.
  **QwenGen kept as canonical for Tier 2**; PerGen-v4 Tier-2 rows retained in
  `../extracted/alpaca_rows.jsonl` flagged `pergen_v4_superseded_tier2`, excluded here.
- **Phase-Zero** (170 rows, byte-identical in both sets): quarantined, excluded from views.
- **Anthropology:** `responses_800` included; `instructions_5k` (prompt-only, 5,000)
  excluded from training views, retained in extracted layer.
- **Toolcall splits:** original `splits.jsonl` verified functional (disjoint, complete)
  and **respected**. Gapfill ids are a subset of 5k ids; 369 cross-set content
  duplicates skipped by message-hash dedup (5k copy wins). Train/test content overlap = 0.
- **Alpaca splits:** grouped by normalized instruction hash — same prompt never
  crosses splits (verified 0 groups spanning splits).
- **Not in views (frozen for audit):** PerGen-Project raw trees (66 JSONL + 17 CSV),
  `smollm2*.txt` derived renders, `training_data.zip` superset (inventoried, not fetched).

## Scale
- Alpaca canonical: 20,419 rows · 17,789,369 chars ≈ 4.45M tok (chars/4 est.)
- Toolcall exploded: 10,535 calls · 1,105,364 chars ≈ 0.28M tok (short synthetic observations)
- Chat merged: 26,250 rows · 25.5M chars ≈ 6.38M tok

## Topics (hybrid index + materializer)

Canonical views (`chat`/`toolcall`/`alpaca`) gained `topic` (12 groups, natural balance)
and toolcall `behavior` (source-qualified codes decoded from frozen dataset cards).
Full map: `topics/taxonomy.json`. Per-row catalog: `topics/index.jsonl` (26,250 rows).
No duplicated shards are stored; generate on demand:

    python3 /root/SpectreGen/analyzer/materialize_topic.py --list-topics
    python3 /root/SpectreGen/analyzer/materialize_topic.py --topic math --split train -o out.jsonl
    python3 /root/SpectreGen/analyzer/materialize_topic.py --behavior verify_loop -o out.jsonl

Topic counts (chat rows): math 8,542 · tech_pro 1,568 · general_reasoning 1,475 ·
stem_science 1,453 · life_skills 1,352 · fine_arts 1,333 · language_comm 1,308 ·
social 1,241 · academic 1,087 · anthropology 806 · conversation 163 · programming 91.
Toolcall rows (5,831) use `topic=toolcall` + `behavior` axis (single_call 2,100 ·
multiturn 1,200 · tool_choice 1,000 · clarify 274 · error_recovery 220 · parallel 200 ·
verify_loop 200 · long_workflow 200 · deep_single_tool 140 · delegate_cost 120 ·
nocall 75 · refusal 56 · abstain 46).

**Audit notes:** conversation thinness is genuine templating, not a build bug —
`multi_turn_chat_5k` has 5 distinct instructions / 149 distinct conversations
(662 extracted rows are 16x repeats; pair-dedup keeps 149); `mature_comm_skills`
has 4 distinct conversations (64 rows = 16x repeats). Programming (91 rows total)
is genuinely thin in source; all distinct. `concepts` restored into chat metadata
(19,619 alpaca rows). Balance is natural/proportional in v1.0 — math is not downsampled.
