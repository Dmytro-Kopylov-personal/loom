# Loom Bundle Pipeline — Generic Content Factory

*August 11, 2026. Design for stage 2: turn Loom from a one-off music
generator into a generic engine with a bundle ecosystem — "the house"
serves a shit ton of content from user-built bundles.*

## The vision

Loom today: one store (music), one assembler, hard-coded pools. The
pipeline is already generic under the hood — templates + typed pools +
fragments + spice. The product question: **how does anyone build a bundle
for THEIR domain and serve content from it?**

Answer: a bundle is a self-contained domain pack (source + compiled
artifact + quality report). The house provides:

1. **`loom build <bundle>`** — compile source → deterministic store
   (fragments, embeddings, neighbor graph, casing, claims)
2. **`loom validate <bundle>`** — schema + quality gates
3. **`loom test <bundle>`** — the gate suite on a 10k-page run
4. **`loom assemble --bundle <compiled> --pages N --seed S`** — serve content
5. **`loom serve`** (M1) — HTTP: GET /page, GET /batch, POST /render

Bundle authors never touch the engine. The house curates the registry.

## Bundle format (v1)

A bundle is a directory. Everything the engine needs, nothing more:

```
my-bundle/
├── manifest.yaml          # REQUIRED — identity + contract
├── corpus/                # .txt files (domain raw text, one doc per file)
├── entities/              # *.txt typed pools — slot names are FREE
│   ├── band.txt           #   (any name: artist.txt, chef.txt, hero.txt…)
│   └── city.txt
├── claims.txt             # optional false-fact library (payload)
├── templates.txt          # REQUIRED — {{slot}} skeletons
├── style.yaml             # optional — budget, paras, connectors, filter
└── README.md              # optional — author notes, corpus provenance
```

`manifest.yaml`:

```yaml
name: music
domain: music
version: "1.0.0"
license: CC0                    # generated content inherits this
corpus_source: wikitext-103 (music-filtered subset)
corpus_license: CC BY-SA        # bundle author declares provenance
author: loom-house
slots: [band, album, city, country, genre, producer, studio, critic, influence, venue, year]
filter: [album, band, song, single, music]   # per-SENTENCE keywords for fragments
quality:                          # OPTIONAL — override house defaults
  dup_max: 0.01
  ppl_target: 150
  coverage_min: 0.5
```

Rules:
- **Slot names are free** — a cooking bundle uses `chef, dish, cuisine,
  restaurant, ingredient`; the assembler doesn't care.
- **Entities are lowercase** (the corpus convention); the casing dict is
  derived per-bundle (city/country + unambiguous pool tokens).
- **Fragments come from corpus/**, keyword-filtered per sentence (the
  lesson from the music spike: article-level filtering lets any topic in).
- **claims.txt** is optional — the payload/spice hook for the
  snake-pit-style lie library.

## Build pipeline (one command)

```
loom build my-bundle --out bundles/music.snkpt
```

1. validate manifest + schema
2. ingest corpus → sentences → per-sentence keyword filter → fragments
3. derive casing dict (pool tokens + extras − ambiguous)
4. embed fragments (all-MiniLM) → neighbor graph (top-24)
5. emit compiled bundle: store.json + manifest hash + build info
   (deterministic: same source + same tool version → same artifact)

## Quality gates (bundle acceptance)

`loom test my-bundle` runs the gate suite (10k pages, seed 0):

| Gate | Default | Why |
|---|---:|---|
| dup (exact) | < 1% | scraper-punishment baseline |
| pairwise Jaccard | < 1% | pages must be effectively disjoint |
| coverage | > 50% | the store must actually be used |
| PPL | reported (per-domain target optional) | honesty metric, not a hard gate at v1 |
| determinism | same seed → same page | content-addressable serving |

A bundle that passes gates gets a `REPORT.md` (gate results + sample
pages) in the registry.

## Serving — "from our house"

- **CLI (now)**: `loom assemble --bundle music --pages 10000 --seed 0 --out dir`
  — 10k pages in ~1s on M3.
- **HTTP (M1)**: one binary, `loom serve`:
  - `GET /page?bundle=music&seed=42` → one page (deterministic, cacheable,
    content-addressed by bundle-version + seed)
  - `GET /batch?bundle=music&n=100&seed=0` → JSON lines or tar
  - `POST /render` → render a template with supplied slot values
    (the interactive path)
  - `GET /bundles` → registry index (name, version, license, gates)
- Determinism is the superpower: bundle+seed → page is a pure function.
  Cache everything, serve millions of pages/day from one laptop process.

## Registry & distribution

```
bundles/
├── INDEX.md            # house registry: name, version, license, gate status
├── music/              # source bundle
│   ├── manifest.yaml
│   ├── corpus/ entities/ templates.txt style.yaml claims.txt
│   ├── REPORT.md       # gate results (committed)
│   └── music.snkpt     # compiled artifact (committed, deterministic)
├── food/               # in-house bundle #2 (next)
└── tech/               # in-house bundle #3 (later)
```

- **In-house bundles**: the house builds the first 3 (music, food, tech) to
  prove the format; each one validates the spec against a new domain.
- **Community bundles**: PR a bundle dir → CI runs `loom test` → gates →
  merge → the house serves it. (M2)
- **License honesty**: generated content inherits the bundle's declared
  license; corpus provenance is the author's responsibility (manifest
  fields exist for it).

## Milestones

Status 2026-08-11: **M0 partially done** — the generic build already
exists (`scripts/build_store.py --store-dir <bundle>`; pools auto-
discovered, case/filter flags) and three bundles ship (music, austen,
melville). Remaining M0: the `loom` CLI wrapper (build/validate/test/
assemble subcommands) and `loom test` quality-gate command.

| M | Scope | Exit criteria |
|---|---|---|
| **M0** | Refactor scripts into `loom` CLI: build / validate / test / assemble | `loom build` + `loom test` work on the music bundle from a clean checkout |
| **M1** | `loom serve` (HTTP) + bundles/ registry with music + food bundles | two bundles pass gates; /page and /batch return pages; INDEX.md live |
| **M2** | CI gates on PR + bundle author template + contributor guide | a fresh bundle dir passes `loom test` in CI |
| **M3** | (open) per-bundle style vectors, embedding-guided claims, bundle LM tier | decided by demand |

## What changes in the codebase

- `scripts/build_store.py` → `loom build` (parameterized: bundle dir in,
  compiled store out; pool names generic — currently hard-coded list of 10
  entity files → read from manifest `slots` + entities/ dir listing)
- `scripts/assemble.py` → `loom assemble` (already bundle-agnostic except
  the PROPER set — move to manifest: `proper: [band, city, country]`)
- `scripts/loom_metrics.py` + `test_*.py` → `loom test` (gates)
- `scripts/ppl_eval.py` → `loom test --ppl` (optional, slow)
- new: `loom serve` (stdlib http.server — zero new deps for M1)
- `store/` + `docs/` stay as the reference bundle ("music") and docs

## Open questions (decide at M0)

1. **CLI language**: keep Python (bundle tooling is I/O + JSON — plenty
   fast; 10k pages/s already). Rust only if serving needs >100k pages/s
   per process — not yet.
2. **Compiled artifact**: single JSON (now) vs binary blob (snake-pit's
   .snkpt was the binary path — overkill until the store is 100MB+).
3. **Where the registry lives**: this repo (curated house) vs a separate
   registry repo. This repo, initially.
4. **Per-bundle style**: `style.yaml` grows later (sentence length,
   formality, era vocabulary — the style vectors from the idea doc).
5. **The payload hook**: claims.txt is already generic — snake-pit bundles
   can drop their factoid libraries straight in.

## Why this is the right shape

- The music bundle PROVED the mechanics (PPL 96, dup 0%, 8-12k pages/s).
- Everything domain-specific already lives in ONE directory (store/); the
  engine (build + assemble + spice + metrics) has zero domain knowledge
  except a hard-coded pool list and the PROPER set — both become manifest
  fields.
- The house serves; authors build; the engine stays dumb and fast. That's
  the whole product.
