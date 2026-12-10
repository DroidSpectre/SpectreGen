# SpectreGen v1.0-Ember: Instruction & Tool-Use Corpus (Synth + Raw)

**Short IDs:** `SGE-V1-synth` · `SGE-V1-raw` · **Release:** `SpectreGen-v1.0-Ember` (tags `v1.0-Ember`, `v1.0-Ember-whole`)
**Author:** Droid Spectre · **Construction batch:** Muse Ember 1.1 Free agent session (freeze/extract/dedup/split/validation)
**License (this compilation):** Apache-2.0. Upstream terms preserved per source (see §7).

## Abstract

We release the Ember-batch products for the whole v1.0 corpus. The synthetic subset derives
from three sources: (i) deterministic toolcall trajectories (`opencode-toolcall-5k` +
`toolcall-gapfill`, DSv4Flash-seeded), (ii) PerGen v4 instruction data (21,002 records
after prior dedup/regeneration), and (iii) PerGen v4.5 Qwen-regenerated Tier-2 replacements
(Qwen3.5-0.8B-IQ4_XS via llama.cpp on a Samsung S20 FE, no reasoning traces). The raw subset
derives from frozen local OpenCode/Codex work logs (68 sessions, multi-model).
Synth contains **26,250 chat-form SFT rows** (`dataset/chat.jsonl`), **20,419 canonical
Alpaca rows**, and **10,535 exploded toolcall rows**. Raw contains **68 chat sessions**,
68 trajectories, **8,124 toolcall rows**, and **7,289 reasoning traces** (`dataset-raw/`).
Original toolcall splits are respected; Alpaca splits are instruction-grouped; raw splits
are session-grouped. All processing is offline, deterministic (seeds 42/7), and
reproducible from the bundled analyzers (`analyzer/`, `analyzer-raw/`).

## 1. Intended and out-of-scope uses

**Intended:** supervised fine-tuning (SFT/LoRA) research for instruction following and
tool-calling in small/open models; dataset-curation studies (dedup, topic balancing);
evaluation slicing by topic/behavior.

**Out of scope:** continued pretraining claims; capability benchmarks beyond the
synthetic toolcall scope; direct answers requiring factual currency (responses are
generated/synthetic and must be verified before deployment use).

## 2. Composition

Synth views:

| View | Rows | Chars | Est. tokens (chars/4) |
|---|---:|---:|---:|
| `dataset/chat.jsonl` (merged) | 26,250 | 25,538,628 | 6,384,657 |
| `dataset/alpaca.jsonl` (canonical) | 20,419 | 17,789,369 | 4,447,342 |
| `dataset/toolcall.jsonl` (exploded) | 10,535 | 1,105,364 | 276,341 |

Raw views (`dataset-raw/`; session counters are authoritative token totals, chars/4 for views):

| View | Rows | Notes |
|---|---:|---|
| `chat.jsonl` | 68 sessions (37,024 msgs pre-topic in synth sense; raw: 902 user / 16,957 assistant) | ChatML + reasoning field |
| `trajectories.jsonl` | 68 | Session-ordered parts, outputs hashed |
| `toolcall.jsonl` | 8,124 | Deduped outputs, 8K cap (1,035 capped) |
| `reasoning.jsonl` | 7,289 | ≥200 chars; 15,262,814 chars ≈ 3.8M tok |
| `codex_trajectories.jsonl` | 6 | 1 substantive thread, 5 stubs |

Raw session counters: input 186,241,956 · output 4,320,070 · reasoning 4,052,556 ·
cache-read 5,117,151,372 (counters re-send context each step; unique text far smaller).
Raw toolcall view: 23,504,736 chars ≈ 5.9M tok; chat view ≈ 72.2M chars ≈ 18.1M tok.

By source (chat): `pergen_v4` 10,627 · `qwen_v45_tier2` 8,992 · `toolcall-5k` 4,753 ·
`toolcall-gapfill` 1,078 · `qwen_anthro_responses` 800.
Roles in chat: system 5,831 · user 27,340 · assistant 37,193 · tool 10,535.
Difficulty (Alpaca): medium 12,501 · hard 5,088 · easy 2,018 · basic 613 · intermediate 186 · advanced 13.

*Figure 1 (`docs/figures/fig1_topics.svg`): rows by topic. Figure 4: rows by source.*

## 3. Provenance timeline

- **PerGen raw:** 32 JSONL files, 60,212 records (Perplexity Deep Research → CSV → JSONL).
- **PerGen v2:** exact dedup on `(instruction,input)` → 21,042 unique records.
- **PerGen v4:** tiered reconstruction → **21,002 records, 17.8 MB** (Tier 1 metadata 2,221;
  Tier 2 script-regeneration 8,993; Tier 3 conversations 726; Tier 4 text-only 186;
  Tier 5 replacements 16; math gold sets preserved).
- **PerGen v4.5 (QwenGen):** Tier-2 nine files regenerated with Qwen3.5-0.8B-IQ4_XS
  (llama.cpp, S20 FE, ~30 h checkpointed pipeline); anthropology expansion
  (5,000 prompts + 800 responses). Manifest: avg response 1,260 chars, 0% boilerplate.
- **Toolcall sets:** deterministic generation (`Random(42)`), stratified split (`Random(7)`),
  12 OpenCode-mirrored schemas, 8-rule validation gates.
- **Raw logs:** frozen snapshot of local OpenCode SQLite stores (main 60 sessions +
  October backup 8 sessions, disjoint IDs) and Codex rollouts (6 threads). Mock
  `opencode-local.db` excluded; `event` replay table and `step-*` bodies dropped
  (token sums retained).

*Figure 2 (`docs/figures/fig2_funnel.svg`): PerGen funnel to Ember chat rows.*

## 4. Preprocessing (Ember batch)

Inputs were frozen via Latchkey RPC (same-device loopback) into a hashed snapshot
(155 files); all steps below read the snapshot only (`analyzer/`).

- **Alpaca canonicalization (35,795 → 20,419):** PerGen-v4 superseded Tier-2 excluded
  (8,993); Phase-Zero quarantined (170, byte-identical in both sets); anthropology
  prompts-only excluded (5,000); exact `(instruction,output)` dedup skipped 1,213.
  *Overlap evidence:* the nine Tier-2 files share 100% of distinct instructions
  (2,782) but ~0% of outputs; PerGen-v4 Tier-2 is heavily templated
  (e.g. `fine_arts`: 7 distinct outputs / 1,333 rows) vs Qwen unique per row.
  Qwen outputs are therefore canonical for Tier 2; superseded rows remain only in the
  local extracted layer.
- **Toolcall (6,200 → 5,831 trajectories):** cross-set content-hash dedup skipped 369
  (gapfill ids ⊂ 5k ids; 5k copy wins). Tool observations capped at 8,000 chars
  head/tail in chat view (synthetic observations are short: mean 32 chars, max 765;
  0 rows truncated in exploded view).
- **Redaction:** `sk-…`, pairing links, credential patterns, private keys replaced
  (verified 0 hits in released views).
- **Raw views:** tool outputs deduped by SHA-256 (10,881 duplicates skipped), capped at
  8,000 chars head/tail (errors verbatim); reasoning floor 200 chars dropped 5,212 short
  + 191 empty traces. Splits are session-level 80/10/10 (54/7/7, seed 42).

## 5. Topics, behaviors, and balance

Hybrid layer: coarse `topic` (12 groups) + untouched leaf `file`/`category`
(`docs` taxonomy in `dataset/topics/taxonomy.json`; catalog in `index.jsonl`).
Counts (chat): math 8,542 · tech_pro 1,568 · general_reasoning 1,475 · stem_science 1,453 ·
life_skills 1,352 · fine_arts 1,333 · language_comm 1,308 · social 1,241 · academic 1,087 ·
anthropology 806 · conversation 163 · programming 91. Toolcall rows use
`topic=toolcall` + orthogonal `behavior` (source-qualified codes decoded from frozen
dataset cards; `S/P/E/N/F` are redefined in gapfill — always qualify by source).

*Figure 3 (`docs/figures/fig3_behaviors.svg`): toolcall rows by behavior.*

Balance policy for v1.0 is **natural/proportional** (math ~43% of Alpaca retained).
Subsets are materialized on demand (`analyzer/materialize_topic.py --topic X --split Y`,
`--behavior Z`); no duplicated shards are stored.

## 6. Splits and leakage control

- **Toolcall:** original `splits.jsonl` verified functional (disjoint, complete) and
  **respected** (train 5,251 / test 580 after dedup). Train/test content overlap = 0.
- **Alpaca:** instruction-group 80/10/10 (13,780 groups; train 16,443 / val 1,986 /
  test 1,990). Verified 0 groups span splits. Merged chat split totals:
  train 21,694 · val 1,986 · test 2,570.
- **Raw:** session-level 80/10/10 (54 train / 7 val / 7 test, seed 42); no session spans
  splits (verified).
- **Cross-subset note:** raw and synth subsets are disjoint by construction (real sessions
  vs synthetic seeds) and shipped as separate directories with independent splits. A future
  merged training mix still requires a cross-source hash census before concatenating.

## 7. Licensing and distribution

This repository's Ember-batch compilation is Apache-2.0. Upstream terms are preserved:
toolcall sets CC-BY-4.0 (see frozen `DATASET_CARD.md`); PerGen upstream repo carries
NOASSERTION — consult `DroidSpectre/PerGen` for its terms. Redistribution of upstream
rows should honor those terms. Version tags are immutable: `v1.0-Ember` will never be
reused for different bytes. The synth-only state is preserved at tag `v1.0-Ember`;
the whole-corpus state is tagged `v1.0-Ember-whole`.

## 8. Limitations and bias

- **Quality ceilings:** Qwen-0.8B (v4.5) and script regeneration (v4) are weaker teachers
  than frontier models; responses follow predictable structures (v4 report §4.3).
- **Thin areas:** programming (91 rows) and conversation (163 rows) are severely
  underrepresented. Audit: `multi_turn_chat_5k` has 5 distinct instructions /
  149 distinct conversations (662 rows are template repeats); `mature_comm_skills`
  has 4 distinct conversations. Treat conversation metrics accordingly.
- **Synthetic-observation gap:** toolcall observations are simulated short strings,
  unlike real agent logs (median 461 chars, p99 ~30K in raw logs).
- **Difficulty labels** are heuristic (keyword/length-based in PerGen v4).

## 9. QA

Schema validation 0 errors · pair-hash uniqueness 20,419/20,419 · instruction-group
leakage 0 · session-split leakage 0 · secret scan 0 · materializer verified
(math/train 6,786; verify_loop 200; programming 91). Snapshot integrity via SHA-256
manifest (local archive); release integrity via `MANIFEST.sha256`.

## 10. Reproducibility

```sh
python3 analyzer/synthetic_profile.py    # synth census from frozen snapshot
python3 analyzer/synthetic_extract.py    # -> extracted/*.jsonl (synth)
python3 analyzer/synthetic_build.py      # -> dataset/*.jsonl
python3 analyzer/build_topic_index.py    # -> dataset/topics/* + topic fields
python3 analyzer/materialize_topic.py --list-topics
python3 analyzer-raw/profile.py          # raw census from frozen snapshot
python3 analyzer-raw/extract.py          # -> extracted/*.jsonl (raw)
python3 analyzer-raw/build.py            # -> dataset-raw/*.jsonl
```

## References

- PerGen v2/v4 reports (frozen in snapshot): cleanup methodology, tier reconstruction.
- QwenGen `AI_DATASET_MANIFEST.json` / `README.md`: v4.5 regeneration provenance.
- Toolcall `DATASET_CARD.md` / `DATASET_CARD2.md` / `GUIDE2.md`: seeds, categories, validation.
- Datasheets for Datasets (Gebru et al.); Hugging Face dataset-card guidance;
  WebOrganizer / data-mixing surveys (topic×format domains); BFCL/APIGen taxonomies
  (tool-use slicing by capability).
