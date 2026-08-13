# Loom

A component-store content factory: generate a shit ton of unique domain
content by **mixing and shifting pieces from a store** — not by generating
every word from scratch.

The bet: content is not the unit of generation, the **component** is. Store
thousands of atomic pieces (templates, entities, claims, passage fragments,
styles); a specialized mixer assembles them into endlessly varying pages.
Volume comes from the combinatorics of the store, not from token sampling.

```mermaid
%%{init: {'theme': 'dark'}}%%
flowchart LR
    subgraph STORE[store — components]
        T[templates]
        E[entities]
        C[claims — factoids]
        F[passage fragments]
    end
    STORE -->|per-seed draw| M[mixer<br/>slot-fill + polish spice]
    M --> P[pages]
```

## Status

- **2026-08-11**: V1 viable (PPL 96 → 54.8 after polish, dup 0%,
  ~10k pages/s). Generic bundle pipeline live: music + **Austen** +
  **Melville** bundles through the same engine. Graph layer spiked
  (LLM-built domain graphs, generic extraction tool, Kuzu graph DB).
  Next: `loom` CLI (M0), `loom serve` (M1) — see `docs/bundle-pipeline.md`.

## What it does

A **bundle** is a self-contained domain pack: corpus + entities + templates
(+ optional claims/connectors). `scripts/build_store.py` compiles it into a
`store.json` (fragments, embedding neighbor graph, casing dict);
`scripts/assemble.py` walks the store per seed to produce pages; the polish
spice (`scripts/spice.py`) turns the raw blob into readable prose
(sentence capitals, punctuation, paragraphs, proper-noun casing).

```mermaid
%%{init: {'theme': 'dark'}}%%
flowchart LR
    B[bundle<br/>corpus, entities, templates] --> S[build_store]
    S --> J[store.json]
    J --> A[assemble]
    SEED[seed] --> A
    A --> SP[polish spice]
    SP --> P[pages]
```

Three bundles shipped:

| Bundle | Domain | Fragments | Notes |
|---|---|---|---|
| `store/` (music) | fake music encyclopedia | 1,663 | the original; factoid claims, PPL 54.8 |
| `bundles/austen` | Pride and Prejudice | 3,209 | verbatim Austen prose, case preserved |
| `bundles/melville` | Moby-Dick | 4,259 | verbatim Melville, case preserved |

Plus a **graph layer** (experimental): an LLM can build a domain graph
(hallucinated or extracted from a corpus), the graph lives in a Kuzu graph
DB, and `scripts/graph_walk.py` renders pages from it.

## Quick start

```bash
# compile a bundle (music = store/, novels use --case preserve)
./.venv/bin/python scripts/build_store.py /tmp/loom-corpus                 # music
./.venv/bin/python scripts/build_store.py bundles/austen/corpus \
    --store-dir bundles/austen --case preserve                             # novel

# generate pages (deterministic per seed; --raw disables the polish spice)
./.venv/bin/python scripts/assemble.py --store bundles/austen/store.json --pages 3 --seed 7
./.venv/bin/python scripts/assemble.py --store store/store.json --pages 10000 --seed 0 --out /tmp/pages

# metrics (dup, pairwise similarity, coverage; PPL separately)
./.venv/bin/python scripts/loom_metrics.py --pages-dir /tmp/pages --store store/store.json
./.venv/bin/python scripts/ppl_eval.py --pages-dir /tmp/pages --samples 500 --tokens 500

# tests (29)
./.venv/bin/python -m pytest scripts/ -q
```

## Scripts

| Script | Role |
|---|---|
| `build_store.py` | compile a bundle → store.json (fragments, neighbor graph, casing; `--case`, `--filter`, `--store-dir`) |
| `assemble.py` | seed-deterministic page assembly (slot-fill + neighbor stitching + polish) |
| `spice.py` | polish: sentence capitals, terminators, paragraphs, proper-noun casing |
| `loom_metrics.py` | dup%, pairwise Jaccard, coverage (`uniqueness/similarity/coverage`) |
| `ppl_eval.py` | GPT-2-small perplexity over generated pages (slow, MPS) |
| `domain_graph.py` | LLM-built domain graph (hallucinated) + graph-walk pages |
| `domain_extract.py` | generic two-pass extraction: corpus → schema → graph (any OpenAI-compatible LLM) |
| `graph_db_spike.py` | load a graph into Kuzu, run Cypher queries |
| `graph_walk.py` | schema-flexible walker for any graph.json |
| `test_*.py` | 29 unit tests (metrics, spice, extraction — no LLM needed) |

## Docs

| Doc | Content |
|---|---|
| [`loom-v1-report.md`](docs/loom-v1-report.md) | V1 spike: store + slot-fill, 10k pages, decision (V1 viable) |
| [`polish-spice.md`](docs/polish-spice.md) | v1: punctuation/capitals; v2: neighbor stitching, paragraphs, casing (PPL 96 → 54.8) |
| [`novel-bundles.md`](docs/novel-bundles.md) | Austen + Melville bundles: the genericity proof, samples, metrics |
| [`bundle-pipeline.md`](docs/bundle-pipeline.md) | the product: generic bundle format, quality gates, serving, milestones |
| [`domain-graph.md`](docs/domain-graph.md) | LLM-built domain graphs + graph-walk assembly (G0 spike results) |
| [`domain-extraction.md`](docs/domain-extraction.md) | generic corpus → graph extraction tool (live test results) |
| [`local-graph-db.md`](docs/local-graph-db.md) | Kuzu embedded graph DB: architecture + spike numbers |
| [`plans/2026-08-11-loom-v1.md`](docs/plans/2026-08-11-loom-v1.md) | original V1 plan (spec + tasks + code) |

## Why

The Snake Pit arc (n-gram engine, 8M tok/s but drifty; tiny LM, coherent
but 1-5k tok/s; frontier LLM, great but too slow for volume) leaves a gap:
nobody produces a SHIT TON of unique plausible domain content cheaply.
Loom is that tier — the delivery layer for the repellent/poison use case
and any content-at-scale problem. Idea doc (vault):
`projects/loom-content-factory.md` (notes repo).

## License

MIT — see [LICENSE](LICENSE). Bundles ship public-domain corpora
(Project Gutenberg); a bundle's manifest must declare its own corpus
provenance and license.

## Content disclaimer

Loom assembles text from stored components. It does not write original
prose, and it can be pointed at fictional or adversarial material (see the
graph-layer docs). Generated pages are not factual, may reproduce
fragment text verbatim, and should be reviewed before any public use.
The bundled novel corpora are public domain; the music bundle is a
deliberately fictional encyclopedia.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) — bundles are the best way to
contribute; ground rules: no AI co-author trailers, deterministic builds,
corpus licensing is the author's responsibility.

## Conventions

- **No AI co-author trailers in commit messages** — enforced by
  `.githooks/commit-msg` (`git config core.hooksPath .githooks`).
  Messages look human-written, conventional prefixes (`feat:`, `fix:`,
  `docs:`, `data:`, `test:`, `chore:`).
- Private repo. HTTPS origin.
- Docs pattern: README + reports in `docs/` + plans + committed bundle data.
- Bundles are self-contained: corpus (public-domain), entities, templates,
  compiled store.json — reproducible from a clean checkout.

## Glossary

- **Bundle**: a self-contained domain pack (corpus, entities, templates,
  optional claims/connectors) compiled into a store.
- **Store**: typed component collections (pools) the mixer draws from;
  includes the fragment neighbor graph for coherent stitching.
- **Fragment**: a corpus sentence — the body-building unit.
- **Polish spice**: the assembly-time text layer — sentence capitals,
  terminators, paragraphs, spacing fixes, proper-noun casing.
- **Mixer**: the assembly policy — V1 slot-fill (deterministic, fast),
  V2 tiny-LM (coherent recombination, planned), V3 compile-time
  distillation (planned).
- **Domain graph**: typed nodes + edges built by an LLM (hallucinated or
  extracted); walked instead of slot-pooled for structurally consistent
  pages.
