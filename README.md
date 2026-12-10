# SpectreGen v1.0-Ember-synth

Synthetic instruction & tool-use corpus built in the **Ember batch**
(freeze / extract / dedup / split / validation via Muse Ember 1.1 Free).
Short ID: `SGE-V1-synth`.

> **Ember = construction batch, not universal generator.** Per-record `source`
> is authoritative: DSv4Flash-seeded toolcall traces, script-regenerated
> PerGen v4, and Qwen3.5-0.8B (S20 FE / llama.cpp) PerGen v4.5 Tier-2 + anthropology.

## Contents

| Path | Rows | What |
|---|---|---|
| `dataset/chat.jsonl` | 26,250 | Merged SFT rows (toolcall trajectories + Alpaca-as-chat) |
| `dataset/alpaca.jsonl` | 20,419 | Canonical instruction rows (Qwen Tier-2 winners) |
| `dataset/toolcall.jsonl` | 10,535 | Exploded tool_call ↔ observation pairs |
| `dataset/topics/` | 26,250 index | 12-group topics + toolcall behaviors (hybrid, no shards) |
| `analyzer/` | — | Offline stdlib pipeline (profile → extract → build → topics) |
| `docs/REPORT.md` / `REPORT.pdf` | — | Technical report (Datasheets-style) + figures |

## Quick start

```sh
python3 analyzer/materialize_topic.py --list-topics
python3 analyzer/materialize_topic.py --topic math --split train -o math-train.jsonl
python3 analyzer/materialize_topic.py --behavior verify_loop -o verify.jsonl
sha256sum -c MANIFEST.sha256   # verify release files
```

Splits: toolcall originals respected (verified functional); Alpaca grouped by
instruction hash (no prompt crosses splits). Balance is natural/proportional in v1.0.
Upstream source data lives in `DroidSpectre/PerGen` and
`DroidSpectre/Aetherix-Datasets` — this repo ships only the Ember-batch products.
See `docs/REPORT.md` for provenance, curation rationale, and limitations.

## License

Apache-2.0 for this compilation. Upstream terms preserved (toolcall CC-BY-4.0;
PerGen NOASSERTION — see `docs/REPORT.md` §7).
