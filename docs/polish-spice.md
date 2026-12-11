# Polish Spice — Believable Sentences, Punctuation, Capitals

*August 11, 2026. A snake-pit-style spice rack module for Loom: turns the
lowercase corpus-blob output into pages that read like real prose.*

## Problem

V1 pages were one lowercase blob: fragments carry no sentence terminators
(86% had none), nothing was capitalized, and the wiki corpus's number
artifacts (`@,@`, `@.@`) leaked through. "the stone roses released a short
album in <num>, produced by a mixing engineer. produced by sergio george , it
was the first album… the single most important prognostic factor in aml is
cytogenetics" — unique and on-topic, but obviously machine-stitched.

## What the spice does (scripts/spice.py)

Applied at assembly time (default on; `--raw` disables):

1. **Sentence boundaries**: every assembled unit gets a terminator (`.` `!`
   `?`) unless it already ends with `,`. Fragments are cleaned at build time
   (trailing punctuation stripped, re-added at assembly) so boundaries are
   always present.
2. **Capitals**: every sentence unit starts with a capital letter.
3. **Proper nouns**: slot values from proper-noun pools (band, city,
   country) are title-cased at fill time — "the beatles" → "The Beatles",
   "new york" → "New York".
4. **Spacing**: corpus artifacts `" ,"` / `" ."` → `","` / `"."`.
5. **Number artifacts**: `@,@` / `@.@` (wikitext comma/decimal tokens)
   dropped at build time.

Connector phrases ("in an interview,") are merged with the following
fragment into one unit so capitalization stays correct mid-sentence.

## v2 (2026-08-11) — coherence + structure + casing

The v1 spice fixed punctuation and capitals; the remaining believability
killers were topical seams (random sentence salad), proper nouns inside
fragments staying lowercase, and the one-giant-paragraph layout.

**v2 changes:**

1. **Embedding-guided stitching.** `build_store` now embeds all fragments
   (all-MiniLM) and stores a top-24 neighbor graph. Assembly draws an
   anchor fragment, then stitches ONLY from its neighbors (no repeats
   within a page). Pages become topically tight mini-articles instead of
   random sentence mixes. (The Centroid Magnet lesson, applied for
   coherence instead of retrieval.)
2. **Paragraph breaks.** Pages split into 2-3 paragraphs (~65 tokens each)
   at assembly.
3. **Fragment casing dictionary.** Known proper nouns inside fragments are
   title-cased at build time (city/country tokens + unambiguous band
   tokens + curated extras, minus an ambiguity blacklist — "the who" /
   "the four tops" leaked "Who"/"Four" into every page before the fix).
4. **More templates** (15 → 30).

**v2 metrics (10k pages, seed 0):**

| Metric | v1 (polished) | v2 |
|---|---:|---:|
| dup (exact) | 0.0% | 0.0% |
| pairwise Jaccard | 0.0049 | 0.0075 (clusters repeat more, still < 1%) |
| coverage — entities | 100% | 100% |
| coverage — fragments | 100% | 99.3% |
| PPL (GPT-2-small, 500×500) | 96.16 | **54.81** (≈ human baseline 54.6 — see caveat) |
| throughput | ~11k pages/s | ~8k pages/s (neighbor lookups) |

**v2 warts (honest):**

- The neighbor graph is only as good as MiniLM on this corpus: the
  "guyue bridge" fragment (Chinese stone bridge, matched on the word
  "song") can still land next to music fragments.
- Fragment casing is dictionary-based; names outside the dict stay
  lowercase ("tennant", "vig").
- Pages are topically tight in the BODY but the template lead is drawn
  independently — a guitar-hero body can follow a Radiohead lead.
- **PPL caveat**: 54.81 ≈ the human baseline (54.6) partly because the
  fragments are VERBATIM wiki sentences — in-distribution for GPT-2, and
  wikitext-103 text may have leaked into GPT-2's training data. Treat the
  number as a lower bound on stitching quality; a held-out judge or a
  non-wiki corpus would be the stricter test.

## Before / after

Same seed 2, same store:

**Before (raw):**
> the stone roses released a short album in <num>, produced by a mixing
> engineer. produced by sergio george , it was the first album by anthony to
> record in salsa after starting his career as a freestyle musician the
> single most important prognostic factor in aml is cytogenetics …

**After (polished):**
> Led Zeppelin collaborated with the band's producer on the last record,
> their most ambitious record. The song spent eight consecutive weeks atop
> the chart, as well as topping the charts in australia, canada and new
> zealand. … A concert hall hosted The Supremes during the follow up record
> tour in <num>.

## Metrics (10k pages, seed 0)

| Metric | Before (raw) | After (polished) |
|---|---:|---:|
| dup (exact) | 0.0% | 0.0% |
| pairwise Jaccard | 0.0051 | 0.0049 |
| coverage — entities | 100% | 100% |
| coverage — fragments | 100% | 100% |
| coverage — claims | 90% | 84% (template-draw sampling) |
| PPL (GPT-2-small, 500×500) | 125.87 | **96.16** (−24%) |
| throughput | ~12.3k pages/s | ~11k pages/s (polish adds ~10%) |

Uniqueness and coverage are unchanged (the spice transforms text, it doesn't
reuse pieces). PPL is the real test — GPT-2 expects proper case and
punctuation, so polished pages should score better: **96.16 vs 125.87
(−24%)** — and below Snake Pit's n-gram best of 106.3.

## Tests

`scripts/test_spice.py` — 5 tests: title case, capital + terminator,
spacing fix, polished-assembly invariants (leading capital, terminator,
no `" ,"`, no `@` artifacts), raw-vs-polished difference. Suite: 15/15.

## Remaining warts (honest)

- **Proper nouns inside fragments** stay lowercase (the corpus is lowercase;
  "australia", "simon cowell", "britain" appear lowercase mid-fragment).
  Fixing needs NER or a dictionary — a future spice, not this one.
- **Quote artifacts**: fragments starting with `"` don't get capitalized
  (`" thelen heavily criticized…`). Rare, cosmetic.
- `<num>` tokens and the `@`-cleaned number joins remain ("sold <num> <num>
  copies") — the corpus's number normalization is not fully recoverable.

## Files

- `scripts/spice.py` — title_case, polish_piece, polish_page
- `scripts/assemble.py` — proper-noun title case at fill, connector merge,
  `--raw` flag
- `scripts/build_store.py` — `@,@`/`@.@` cleanup, trailing-punctuation strip
- `scripts/loom_metrics.py` — coverage matching normalized (punctuation-
  and case-insensitive), because the spice transforms text
- `scripts/test_spice.py` — 6 tests (full suite: 44 tests across `scripts/test_*.py`)

## v3 follow-up (G3 alignment + quote/casing fixes)

- **Lead-to-body seam closed (G3):** `assemble.py` now picks the anchor fragment
  via an in-memory IDF inverted index over the lead's entities and salient terms
  instead of drawing a random anchor, lifting music lead→body hit rate from
  57.0% → 98.0% (see [`docs/cross-eval-report.md`](cross-eval-report.md)).
- **Curly quotes & connectors:** `spice.py` now capitalizes inside opening quotes
  (`“it` → `“It`) and avoids doubling terminators after closing quotes (`!”`).
  Connector merging preserves `"I"`, honorifics, and punctuated proper nouns,
  and per-bundle casing lives in `manifest.yaml`.
