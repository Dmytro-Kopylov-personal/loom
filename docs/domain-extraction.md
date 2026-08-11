# Generic Domain-Graph Extraction

*August 11, 2026. The tool that takes Loom out of the music-hallucination
corner: point it at ANY corpus, get a domain graph.*

## What it is

`scripts/domain_extract.py` — a two-pass LLM pipeline that turns a plain
corpus of `.txt` files into a knowledge graph:

```
corpus/*.txt
    │
    ▼  pass 1 — schema discovery (LLM proposes node types + relation
    │           signatures from a sample; NOTHING is hardcoded)
    ▼  pass 2 — batched extraction (LLM extracts entities + relations
    │           per the discovered schema, N docs per call)
    ▼  merge — dedupe by normalized name+type; stub dangling endpoints
    ▼  validate — report-only type/signature checks
graph.json (+ graph-schema.json)
```

Works with **any OpenAI-compatible endpoint**: local llama-server, LM
Studio, or a remote API (`--base-url`, `--model`). No domain knowledge in
the code — the schema comes from the LLM (or a `--schema` file).

## Usage

```bash
# discover schema + extract from a corpus
./.venv/bin/python scripts/domain_extract.py \
    --corpus /path/to/corpus \
    --out graph.json \
    --base-url http://127.0.0.1:8080/v1 --model qwen

# fixed schema (skip discovery; e.g. from a previous run)
./.venv/bin/python scripts/domain_extract.py \
    --corpus DIR --schema graph-schema.json --out graph.json

# replay recorded LLM responses (tests / reproducibility / no LLM)
./.venv/bin/python scripts/domain_extract.py --offline responses.jsonl --out graph.json
```

Flags: `--sample-docs 5` (schema discovery sample), `--batch 4` (docs per
extraction call), `--limit N` (cap docs), `--seed` (doc order),
`--resume work.jsonl` (incremental: append responses, skip done batches),
`--dry-run`.

## Design notes

- **Two-pass is the generic trick.** If extraction and schema were one
  pass, every batch could invent different types ("album" vs "record")
  and the graph would never merge. Discovery fixes the type vocabulary
  first; extraction then conforms.
- **Entity resolution is exact-normalized-name matching** (lowercase,
  single spaces, type-qualified). Aliases and coreference ("the band",
  "they") are NOT resolved — honest limitation; an LLM co-reference pass
  is the future upgrade.
- **Stubs**: a relation endpoint missing from the entity list creates a
  stub node (type `unknown`) and is counted — the graph never drops
  information silently.
- **Lenient parsing**: the LLM output is regex-extracted for its JSON
  block; malformed batches are skipped and reported, not fatal.
- **Determinism**: `--seed` controls doc order; with `--offline` replay
  the whole pipeline is fully reproducible without an LLM.

## Quality levers (from the G0 spike)

| Lever | Effect |
|---|---|
| Better model | the 1.5B leaks real names / repeats types; frontier models extract cleaner |
| More docs | wider graph coverage; cost scales linearly (batched) |
| Fixed `--schema` | consistent types across runs; hand-tuned signatures |
| Bigger `--batch` | fewer calls, but prompt gets long — 3-5 docs is the sweet spot for local models |
| `--resume` | re-run after failures without re-paying for completed batches |

## Outside Loom

The tool is standalone: feed it a corpus of anything (product docs, legal
texts, recipes, game lore, research notes) and get a typed graph with a
discovered schema. Natural next steps as a product: `--format neo4j`
export, co-reference resolution pass, chunked long-doc support.

## Inside Loom (the bundle connection)

A bundle manifest can declare the graph pipeline:

```yaml
graph:
  mode: extract          # extract (LLM from corpus) | generate | fixed
  corpus: corpus/
  schema: auto           # or path to a fixed schema
  base_url: http://127.0.0.1:8080/v1
```

`loom build` then runs extraction at build time; the assembler walks the
extracted graph (G1/G2 in `docs/domain-graph.md`) — pages get real entities
and real relations from the bundle author's own corpus, not just
hallucinated ones. The two paths complement: extraction for the skeleton,
generation for the connective tissue.

## Demo (2026-08-11, local Qwen 2.5-1.5B)

Extraction from 12 music-corpus articles (5-doc schema sample, batches of
4): see the run output — discovered schema + merged graph stats + the
committed `docs/eval/` artifact if kept. Expect small numbers on a 12-doc
sample; the point is the pipeline, not the volume.
