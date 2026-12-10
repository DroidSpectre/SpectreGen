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
pretty_name: SpectreGen v1.0-Ember-synth
configs:
- config_name: synth
  data_files: dataset/chat.jsonl
note: "chat.jsonl mixes splits in one file; use the per-row split field (see splits.json). train/val/test counts in stats.json."
---
# SpectreGen v1.0-Ember-synth — Dataset Card

26250 chat SFT rows (20419 Alpaca canonical + 5831 toolcall trajectories)
from DSv4Flash-seeded toolcall traces, PerGen v4, and Qwen3.5-0.8B PerGen v4.5
Tier-2 replacements. Original toolcall splits respected; Alpaca split by
instruction group. See README.md and docs/REPORT.md for full documentation.
License: Apache-2.0 (this compilation); upstream terms preserved per source.
