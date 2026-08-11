# Loom Domain Graph — Combining Graphs and LLMs

*August 11, 2026. Design + spike for the "funny combination": an LLM builds
a domain knowledge graph at bundle-build time; the assembler walks the graph
instead of drawing independent slot values.*

## Why

Loom v2's remaining structural weakness: **slots are independent random
draws**. "{{band}} released {{album}}" pairs "the beatles" with "a dark
album" — a generic adjective phrase, never a real (or plausible fake)
record. The store has no *relationships*.

A domain graph fixes that: band → released → album → produced_by → producer
→ recorded_at → studio. Every entity in a page is then *connected* to the
page's anchor. Pages get inner consistency by construction.

## The funny combination

- **LLM builds the world model** (creative, expensive, one-time at build):
  reads the domain corpus or hallucinates from scratch → nodes + typed edges.
- **Graph is the world model** (structural, cheap, the artifact):
  nodes with types + properties; edges with relation types. Constraint,
  not content.
- **Walk is the storyteller** (trivial at runtime):
  seeded random walk over edges fills template slots; neighbor-stitched
  fragments carry the body. Deterministic per seed.

The graph does NOT need to be true — it needs to be structurally coherent.
That is exactly the snake-pit thesis: put the expensive intelligence into
the artifact once, keep runtime a cheap mechanical walk. And a fake graph
is a *structurally coherent lie library* — the "brutal hallucinations"
idea promoted from flat claims to typed relations.

## Graph schema (v1)

Node types: `band, album, city, country, genre, producer, studio, venue,
critic, year`

Edge types:

| Edge | Meaning |
|---|---|
| band → released → album | discography |
| band → formed_in → city | origin |
| album → year → year | release year (property edge) |
| album → produced_by → producer | production |
| album → recorded_at → studio | sessions |
| band → genre → genre | style |
| band → influenced_by → genre/band | influences |
| band → played_at → venue | touring |
| critic → reviewed → album | press |

Format (compiled into the bundle's store.json):

```json
{
  "nodes": [{"id": "b12", "type": "band", "name": "the velvet marauders"}],
  "edges": [{"from": "b12", "rel": "released", "to": "a31"}]
}
```

## Three build paths

1. **Generate from scratch** (fast, demo, fully fake): prompt a local LLM —
   "invent 25 fake bands with albums, cities, genres, producers, venues" →
   JSON graph. ~1,500 output tokens ≈ 40 s on Qwen 1.5B. Every fact in the
   graph is a lie; the graph makes the lies structurally consistent.
2. **Extract from corpus** (accurate, slow): LLM reads domain articles and
   extracts entities + relations. Full corpus (1030 articles ≈ 500k tokens)
   is hours on local Qwen; sample the most on-topic ~100 articles
   (~50k tokens ≈ 20 min) or use a frontier API for the full pass.
3. **Hybrid** (recommended for real bundles): cheap extraction of seed
   entities (titles, capitalization patterns) → LLM fills the relations and
   invents the missing connective tissue. Graph grows from fact seeds +
   LLM imagination.

## Assembly (graph mode)

Templates become **edge-pattern queries** instead of slot names:

```
"{{band}} released {{album}} in {{year}}, produced by {{producer}}."
  → walk: pick band → released → album → year; album → produced_by → producer
```

Walk algorithm (seed-deterministic):
1. pick a random band node (or any anchor type)
2. for each slot: follow the declared edge from the current node, pick a
   random target (unused first)
3. lead sentence from the walk; body = existing neighbor-stitched fragments
   (the v2 coherence machinery is untouched)
4. polish spice as usual

The body can also become graph-aware later: fragments tagged with the
entity they're about, picked to match the page's anchor band (embedding
tagging at build — the "embedding-guided selection" already proven).

## The poison connection (snake-pit)

- A generated graph is a **fake-fact library with structure**: "the velvet
  marauders released 'silent harbor' in 1971, produced by alex morrow" —
  every claim false, all relations consistent.
- The existing 80-claim library becomes graph EDGES (claim → attached to
  band/album nodes).
- snake-pit's damage checker can verify lie density per page directly
  against the graph ("page contains ≥1 graph fact; graph fact is invented
  by construction").

## Metrics

Existing gates unchanged (dup, Jaccard, coverage, determinism) + new:

- **Graph coverage**: fraction of nodes/edges touched by N pages
  (want the whole graph exercised — the "mix" of the store)
- **Walk validity**: 100% by construction (slots only from walked edges)
- **Fake-fact density**: lies per page (snake-pit damage checker)
- PPL: honest number, with the verbatim-fragment caveat already documented

## Cost / runtime

- Build (LLM, one-time): 40 s (generate) to ~20 min (extract sample)
- Runtime walk: pure Python, same order as v2 (~8k pages/s)
- No LLM at runtime — the graph is the compiled intelligence

## G0 spike results (2026-08-11, live)

Ran the full loop with local Qwen 2.5-1.5B (llama-server):

- **Build**: one prompt → 165 nodes / 150 edges on attempt 1 (~40 s).
  Prompt-quality rules (no color names, unique albums, no "john smith")
  visibly improved the graph on the second prompt — varied band names
  ("the silver strings", "the chordal collective"), evocative invented
  albums ("aural odyssey", "melodic nexus").
- **Walk**: lead sentences are structurally correct by construction —
  "The Silver Strings formed in Los Angeles and became a Jazz band."
  "The Harmonic Harmony released Melodic Nexus in 1996, produced by Nuno
  Bettencourt." Inner consistency that flat slot-pools cannot give.
- **Quality ceiling (honest)**: Qwen 1.5B leaked real names despite rules
  (producers "George Martin", "Miles Davis"; city "Los Angeles"), repeated
  bands ("the harmonic harmony" ×3), and duplicated album names. The
  mechanism is proven; the model is the limit. A frontier model or a
  multi-attempt cherry-pick would clear most of it.
- **Body mixing** (the G3 gap, confirmed): fake-band leads sit next to
  real-name fragments ("Rihanna", "guitar hero") — fragment tagging by
  entity is the fix, as designed.
- **Corpus artifact**: the guitar-hero neighbor cluster dominates bodies
  (many near-identical chart/game fragments); anchor selection lands there
  often. A flatter similarity landscape (or topic-balanced fragment caps)
  would spread the body.

Verdict: architecture validated end to end in ~40 s with a local 1.5B.
The fun combination works — LLM imagination + graph constraint + cheap walk.

## Milestones

| M | Scope | Exit |
|---|---|---|
| **G0** | This spike: LLM-generated fake graph + graph-walk pages | demo pages + graph.json committed |
| **G1** | Graph mode in `loom assemble` (bundle field `graph: true`); graph templates; graph coverage gate | music bundle with graph pages passing gates |
| **G2** | Extract path (local-LLM sample of corpus → graph); hybrid seeds | a graph built from the music corpus, not just hallucinated |
| **G3** | Graph-aware body (fragments tagged by entity, picked to match anchor) | pages whose body matches the anchor band |

## Risks / honest notes

- **LLM JSON flakiness**: Qwen 1.5B needs a strict schema prompt + lenient
  parsing (extract JSON block, tolerate missing fields); validate before
  committing the graph.
- **Graph size**: 25-100 bands is a toy; a real bundle wants 500-2000
  nodes. Generation cost scales linearly (more attempts), not worse.
- **Name collisions**: fake bands vs real corpus fragments (fragments
  mention real artists); pages can still mix "the velvet marauders" (graph)
  with "radiohead" (fragment). Graph-tagged fragments (G3) fix this.
- The demo graph is FULLY FAKE — that's the point, and it must be labeled
  as such in the committed artifact (license: generated fiction).
