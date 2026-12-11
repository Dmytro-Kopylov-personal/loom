# Novel Bundles — Austen & Melville

*August 11, 2026. The genericity proof: the same engine that produces fake
music pages, fed with real 19th-century novels, produces prose that reads
like lost chapters.*

## What we did

Built two author bundles from public-domain Gutenberg texts:

| Bundle | Corpus | Fragments | Characters | Places |
|---|---|---:|---:|---:|
| `bundles/austen` | Pride and Prejudice (~127k words) | 3,209 | 20 | 15 |
| `bundles/melville` | Moby-Dick (~213k words) | 4,259 | 16 | 14 |

The engine was NOT modified per-author. The only differences are the files
in the bundle directory: corpus/, entities/character.txt, entities/place.txt,
templates.txt, connectors.txt. This required making the build generic —
pools are auto-discovered from the bundle's entities/ dir, templates drive
slot defaults, case handling is a flag (`--case preserve` for novels, the
music convention stays `lower`).

## Sample output (verbatim novel sentences, neighbor-stitched)

**Austen:**
> The story of Kitty begins in Derbyshire, long ago. But pride--where there
> is a real superiority of mind--pride will be always under good regulation.
> Elizabeth's mind was too full for conversation, but she saw and admired
> every remarkable spot and point of view.

**Melville:**
> Starbuck never spoke of The Japan Sea again. For be this Parsee what he
> may, all rib and keel was solid Ahab.
>
> Thou hast seen enough to split the planets and make an infidel of
> Abraham, and not one syllable is thine!

That last sentence is genuine Melville — the fragment pool IS the novel.
The neighbor graph keeps each page topically tight (one page is all about
Ahab's brow, another all Queequeg's pipe), and preserved case does the
rest. The output is far more convincing than the music pages.

## Metrics (5,000 pages per bundle, seed 0)

| Metric | Austen | Melville |
|---|---:|---:|
| dup (exact) | 0.0% | 0.0% |
| pairwise Jaccard (4-shingle) | 0.0028 | 0.0022 |
| coverage — character | 100% | 100% |
| coverage — place | 100% | 100% |
| coverage — fragments | 96.9% | 93.7% |
| PPL (GPT-2-small, 300×500) | **45.53** (below human baseline 54.6) | (not run) |

## What the test proved

1. **The engine is domain-agnostic.** Zero domain knowledge in the code:
   pools come from entity files, templates from the bundle, fragments from
   the corpus, case from a flag. Music and novels flow through identical
   code.
2. **Real prose in, real prose out.** Because fragments are verbatim
   author sentences, the stitching inherits the author's voice, idiom, and
   punctuation. Austen PPL 45.5 — below the human baseline (54.6) — with
   the honest caveat that this measures in-distribution reuse of real
   sentences (and GPT-2 likely saw wikitext-era text), not generative
   novelty.
3. **Case preservation matters for fiction.** `--case preserve` keeps the
   novels' native capitals and italics (the `_word_` emphasis is intact).
   The music corpus was pre-lowercased; novels are not.

## Warts (honest)

- **Connector grammar** was fixed along the way: a fragment after "Later
  that day," now lowercases its first word unless it's a known proper noun
  ("Later that day, Elizabeth found..." not "...Elizabeth found...").
  Proper nouns are known via the casing dict — works for pool names,
  misses names not in the pools.
- **`The Japan Sea`** — place names starting with "the" get title-cased to
  "The Japan Sea". Grammatically fine, stylistically odd; a `the`-aware
  title caster is a future nicety.
- **Book artifacts leak**: `[Illustration]` markers, `*/` quote marks, and
  chapter-heading fragments appear in pages — the corpus was only lightly
  cleaned. A bundle author would clean their corpus first.
- **Voice mixing within a page is impossible here** (one author per
  bundle); a multi-novel bundle would need the fragment-tagging upgrade
  (G3) to keep voices separable.

## Reproduce

```bash
# build (case preserved — novels keep capitals)
./.venv/bin/python scripts/build_store.py bundles/austen/corpus --store-dir bundles/austen --case preserve
./.venv/bin/python scripts/build_store.py bundles/melville/corpus --store-dir bundles/melville --case preserve

# generate
./.venv/bin/python scripts/assemble.py --store bundles/austen/store.json --pages 3 --seed 7
./.venv/bin/python scripts/assemble.py --store bundles/melville/store.json --pages 3 --seed 7

# metrics
./.venv/bin/python scripts/loom_metrics.py --pages-dir /tmp/loom-pages-austen --store bundles/austen/store.json
```

Corpora are public domain (Project Gutenberg) and committed, so both
bundles rebuild from a clean checkout. Compiled store.json files (with
fragment neighbor graphs) are committed for immediate use.

## Where this sits

- Bundle pipeline: `docs/bundle-pipeline.md` — these are bundles #2 and #3
  (music is #1); the format held without changes.
- Graph layer: a natural next step is LLM extraction of the novel's
  character graph (who knows whom, who visits where) and walking THAT —
  graph-driven Austen.

## Follow-up update (hygiene + G3 alignment)

A subsequent hardening pass resolved several of the warts above and rebuilt both stores:

- **Abbreviation-aware splitting + Gutenberg cleanup (`scripts/build_store.py`):**
  eliminated 516 truncated honorific fragments (`Mr`/`Mrs`/`Dr`/`St`) in Austen
  and 38 in Melville, stripped Gutenberg front-matter / `[Illustration]` markers /
  `_italics_`, and moved per-bundle settings into `manifest.yaml` (removing leaked
  music casing). Rebuilt sizes: **Austen `3,477` fragments**, **Melville `4,709` fragments**.
- **Connector & quote polish (`scripts/assemble.py`, `scripts/spice.py`):**
  connectors now preserve `"I"`, honorifics (`Mr.`/`Mrs.`/`Dr.`), and punctuated
  names (`Elizabeth,`), and curly quotes (`“`/`”`) capitalize and terminate cleanly.
- **G3 lead-to-body alignment:** lead→body salient-token hit rate jumped from
  **40.0% → 100.0%** in Austen and **34.7% → 100.0%** in Melville at 0% exact dup
  (full numbers in [`docs/cross-eval-report.md`](cross-eval-report.md)).
