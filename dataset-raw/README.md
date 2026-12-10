# SpectreGen-v1.0-Ember-raw (SGE-V1-raw) — local raw history (frozen snapshot)

See `/root/SpectreGen/README.md` for the naming and batch-provenance note (`Ember` = construction batch, not universal generator).

Built offline from a frozen snapshot of the local OpenCode/Codex stores (hashes in local
manifest; snapshot itself is not published — see `../README.md`). Re-running `analyzer-raw/`
against a fresh snapshot reproduces these views.

## Files
| File | Rows | What |
|---|---|---|
| `trajectories.jsonl` | 68 | Session-ordered messages with parts (full fidelity, tool outputs hashed) |
| `chat.jsonl` | 68 | ChatML-style `messages` per session (user/assistant/tool, reasoning field) |
| `toolcall.jsonl` | 8,124 | One row per toolcall; outputs deduped by SHA-256 and capped at 8,000 chars (errors verbatim) |
| `reasoning.jsonl` | 7,289 | Reasoning traces ≥200 chars (15,262,814 chars) |
| `codex_trajectories.jsonl` | 6 | Codex thread summaries; 5 stubs flagged, 1 substantive (Dec 3, 188 lines) |
| `splits.json` | 54/7/7 | Session-level 80/10/10 (seed 42); no session spans splits |
| `stats.json` | — | Counts, token totals, dedup/filter tallies |

## Provenance
- OpenCode main DB (60 sessions) + Oct 2026 backup DB (8 sessions, disjoint) = 68 sessions.
- `opencode-local.db` (mock) excluded. `event` replay table and `step-*` bodies dropped
  (token sums retained in session rows). Secrets redacted at extract time (verified 0 `sk-`/pairing hits).
- Synthetic sets are published separately under `../dataset/` (`SGE-V1-synth`); this subset
  contains only raw-log-derived views. Original source DBs/logs are not in this repo.

## Scale
- Session counters: input 186,241,956 · output 4,320,070 · reasoning 4,052,556 · cache-read 5.12B
  (counters re-send context each step; unique text is far smaller).
- Reasoning view: 15.3M chars ≈ 3.8M tok (chars/4 est.). Toolcall view: 23.5M chars ≈ 5.9M tok.
