# SpectreGen v1.0-Ember

Whole-corpus release built in the **Ember batch**
(freeze / extract / dedup / split / validation via Muse Ember 1.1 Free).
Short IDs: `SGE-V1-synth` (`dataset/`) + `SGE-V1-raw` (`dataset-raw/`).

> **Ember = construction batch, not universal generator.** Per-record `source`
> is authoritative. Synth sources: DSv4Flash-seeded toolcall traces,
> script-regenerated PerGen v4, Qwen3.5-0.8B (S20 FE / llama.cpp) PerGen v4.5.
> Raw sources: local OpenCode/Codex work logs (multiple models).

## Contents

| Path | Rows | What |
|---|---|---|
| `dataset/chat.jsonl` | 26,250 | Synth merged SFT rows (toolcall trajectories + Alpaca-as-chat) |
| `dataset/alpaca.jsonl` | 20,419 | Synth canonical instruction rows (Qwen Tier-2 winners) |
| `dataset/toolcall.jsonl` | 10,535 | Synth exploded tool_call ↔ observation pairs |
| `dataset/topics/` | 26,250 index | 12-group topics + toolcall behaviors (hybrid, no shards) |
| `dataset-raw/chat.jsonl` | 68 sessions | Raw ChatML-style messages (reasoning field included) |
| `dataset-raw/trajectories.jsonl` | 68 | Raw session-ordered parts (full fidelity, outputs hashed) |
| `dataset-raw/toolcall.jsonl` | 8,124 | Raw toolcalls (deduped outputs, 8K cap; errors verbatim) |
| `dataset-raw/reasoning.jsonl` | 7,289 | Raw reasoning traces ≥200 chars |
| `dataset-raw/codex_trajectories.jsonl` | 6 | Codex thread summaries (1 substantive, 5 stubs) |
| `analyzer/` · `analyzer-raw/` | — | Offline stdlib pipelines (synth / raw) |
| `docs/REPORT.md` / `REPORT.pdf` | — | Technical report (Datasheets-style) + figures |

## Quick start

```sh
python3 analyzer/materialize_topic.py --list-topics
python3 analyzer/materialize_topic.py --topic math --split train -o math-train.jsonl
sha256sum -c MANIFEST.sha256   # verify release files
```

Splits: synth toolcall originals respected; synth Alpaca grouped by instruction
hash; raw grouped by session (54/7/7). Balance is natural/proportional in v1.0.
Upstream synth source data lives in `DroidSpectre/PerGen` and
`DroidSpectre/Aetherix-Datasets`; original raw DBs/logs are not in this repo —
this repo ships only the Ember-batch processed products.
See `docs/REPORT.md` for provenance, curation rationale, and limitations.

## License

Apache-2.0 for this compilation. Upstream terms preserved (toolcall CC-BY-4.0;
PerGen NOASSERTION — see `docs/REPORT.md` §7).
