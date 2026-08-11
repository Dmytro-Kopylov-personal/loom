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
- `scripts/test_spice.py` — 5 tests
