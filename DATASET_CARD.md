---
license: apache-2.0
language:
- en
task_categories:
- text-generation
- function-calling
tags:
- spectregen
- synthetic
- instruction-tuning
- tool-calling
size_categories:
- 10K<n<100K
pretty_name: SpectreGen v1.0-Ember
configs:
- config_name: synth
  data_files: dataset/chat.jsonl
- config_name: raw
  data_files: dataset-raw/chat.jsonl
note: "chat files mix splits in one file; use per-row/per-session split fields (see splits.json files). Counts in stats.json files."
---
# SpectreGen v1.0-Ember — Dataset Card

Whole-corpus Ember-batch release: synth subset (26250 chat rows: 20419 Alpaca
canonical + 5831 toolcall trajectories from DSv4Flash seeds, PerGen v4, and
Qwen3.5-0.8B PerGen v4.5 Tier-2 replacements) plus raw subset (68 OpenCode/Codex
sessions processed into chat/trajectories/toolcall/reasoning views).
Original toolcall splits respected; Alpaca split by instruction group; raw
split by session. See README.md and docs/REPORT.md for full documentation.
License: Apache-2.0 (this compilation); upstream terms preserved per source.
