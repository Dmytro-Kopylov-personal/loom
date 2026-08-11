# Loom V1 Report — Component-Store Slot-Fill

*August 11, 2026. First Loom build: a typed component store + a slot-fill
assembler producing 10,000 unique music-domain pages on the M3, measured
against the plan's decision criteria.*

**Question:** Can a component store + slot-fill assembler produce a shit ton
of unique plausible domain content — 10,000 pages that are ~0% identical,
readable, on-topic, produced in seconds?

**Answer: yes — V1 is viable.** 10,000 pages in 0.8 seconds (≈12k pages/s),
0.0% byte-identical pages, 99.5% average pairwise disjointness, 100% entity
coverage, and GPT-2 perplexity at 125.9 (well inside the viable band, vs the n-gram's
best 106 and wiki-trained 200-380). The
store + slot-fill tier works; no LLM at runtime.

## Setup

- Store: 15 hand-written templates, 10 entity pools (30-40 entries each),
  80 factoid claims (from snake-pit), 1,644 music sentences (fragment pool).
- Assembler: seed → template choice → slot fill → fragment stitching to
  ~200 tokens. Deterministic per seed (`scripts/assemble.py`).
- Run: seeds 0..9999, budget 200, M3 MacBook Air, Python 3.12.
- PPL: GPT-2-small over 500 random pages × 500 tokens (MPS).

### Execution amendments (vs plan)

1. **Fragment pool keyword-filtered per sentence.** The plan filtered
   articles by music keywords; sentences inside those articles drift to any
   topic (war, theology, games). Added a per-sentence music-keyword filter
   (album, band, song, record, studio, tour, vocals, …) — pool went
   4,154 → 1,644 sentences but stayed on-topic. Without this, pages were
   unique but incoherent (WWII Belgium next to album reviews).
2. **Template leads the page.** Fragments now only append after the
   template sentence; the page opens with the composed claim.
3. **Pairwise Jaccard added as the uniqueness metric.** The plan's raw
   4-shingle repeat rate is structurally ~90% for slot-fill (pieces are
   MEANT to be reused — that's what a store is) and says nothing about page
   uniqueness. The meaningful number is whole-page overlap: mean 4-shingle
   Jaccard over random pairs = 0.0051.

## Results

| Metric | Value | Snake Pit bar | Verdict |
|---|---:|---:|---|
| Pages | 10,000 | — | — |
| Wall time | 0.81 s | — | — |
| Throughput | ~12.3k pages/s (~2.5M tok/s) | 5-9M tok/s (n-gram) | 3-4× slower than pure n-gram, ~1000× faster than tiny LLM |
| dup (exact) | 0.0% | 0.0% | ✓ |
| pairwise Jaccard (4-shingle) | 0.0051 | n/a | 99.5% disjoint |
| Coverage — entities | 100% (all 10 pools) | >50% | ✓ |
| Coverage — claims | 90% (72/80) | >50% | ✓ |
| Coverage — fragments | 100% | >50% | ✓ |
| PPL (GPT-2-small, 500×500) | 125.87 | <150 viable | ✓ |

## Findings

1. **The store is the product.** Template + entity + fragment quality
   determined everything; the assembler is 40 lines. The per-sentence
   keyword filter was the single biggest quality lever (incoherent → reads
   like an encyclopedia).
2. **Uniqueness comes from combination, not creation.** Pieces repeat
   (~73 uses per fragment across 10k pages) yet pages are 99.5% disjoint —
   exactly the combinatorial bet from the idea doc.
3. **Throughput is a non-issue.** 12k pages/s in Python; the bottleneck is
   I/O, not assembly. Millions of pages/day is a cron job, not an
   engineering problem.
4. **Factoids ride along.** 90% of claims appear in the corpus; a lie
   library can be mixed in with zero extra cost (the Snake Pit payload
   connection is intact).

## Decision (per plan criteria — V1 viable fires)

`dup% 0.0 < 1%` AND `PPL 125.9 < 150` AND `coverage 100% > 50%` →
**V1 is the delivery engine.** Loom continues as an engineering project:
scale the store, not the model.

## Next steps

1. **Store scaling** (the real lever): 100+ templates (vary structure,
   not just slots), bigger entity pools, per-template slot grammars,
   style vectors (sentence length, formality, era vocabulary).
2. **Templated lead variety**: 3-5 sentence leads, not one.
3. **V2 bridge** (when coherence must beat "encyclopedia stitching"):
   the tiny-LM assembler prompt with a component mix — pipeline exists in
   snake-pit (finetune_poison_lm.py + generate_llm_poison.py).
4. **Retrieval eval** (if repellent is the target): feed pages through
   snake-pit's topic-query harness with embedding-guided component
   selection — the Centroid Magnet lesson: on-topic ≠ aligned.
5. **Rust only if** millions of pages per batch become the norm (V3
   compile-time distillation).

## Caveats

- Lowercase corpus artifacts carry over: pages are lowercase, no capitals,
  `<num>` for numbers, `@,@`/`@.@` number tokens from the wiki corpus
  normalization. A real deployment corpus would keep case.
- Fragment stitching still shows seams (topic jumps between sentences);
  GPT-2 PPL is the honest measure of how much that matters.
- 15 templates is a small lead variety; pages vary in the body but the
  opening shape repeats. Template count is the next lever.
- This spike measured content, not retrieval. On-topic ≠ embedding-aligned
  (Centroid Magnet report); retrieval eval is a separate milestone.

## Reproduce

```bash
# 1. rebuild the music corpus (from snake-pit's on-disk wiki corpus)
rm -rf /tmp/loom-corpus && mkdir -p /tmp/loom-corpus
cd ~/dev/snake-pit/testdata/wikitext-clean-num
grep -ilE 'album|band|song|single|music' * | while read f; do cp "$f" /tmp/loom-corpus/; done

# 2. store + pages + metrics
./.venv/bin/python scripts/build_store.py /tmp/loom-corpus
./.venv/bin/python scripts/assemble.py --pages 10000 --budget 200 --seed 0 --out /tmp/loom-pages
./.venv/bin/python scripts/loom_metrics.py --pages-dir /tmp/loom-pages --store store/store.json
./.venv/bin/python scripts/ppl_eval.py --pages-dir /tmp/loom-pages --samples 500 --tokens 500
```

Committed data: `store/store.json` (15 templates, 10 pools, 80 claims,
1,644 fragments). Raw pages are reproducible from seeds, not committed.
