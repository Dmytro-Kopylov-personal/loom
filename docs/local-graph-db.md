# Local Graph DB — Kuzu Layer for Loom

*August 11, 2026. Design + spike: the domain graph moves from a flat JSON
file into an embedded local graph database.*

## Why now

The graph is becoming Loom's core artifact:

- **Extraction is incremental** — new documents merge into an existing
  graph; a JSON rewrite loses that story (and a crashed batch loses work).
- **People want to query bundles** — "what's in the music world?" is a
  graph query, not a file read.
- **The walk needs adjacency** — currently loaded from JSON at start; the
  DB becomes the source of truth and exports the adjacency snapshot.
- **Serving needs versioning** — bundle+graph version → immutable view.

## Options considered

| Option | Type | Cypher | Server | Footprint | Verdict |
|---|---|---|---|---|---|
| **Kuzu** | embedded, columnar | ✓ | none | ~30MB, pip | **chosen** — graph DB the way SQLite is a DB |
| Neo4j | server | ✓ | JVM process | ~1GB+ | overkill for bundle worlds |
| Memgraph | server | ✓ | process | heavy | overkill |
| ArangoDB | document+graph | AQL | process | medium | not Cypher, server needed |
| SQLite-custom | relational | ✗ | none | tiny | no graph query language, hand-rolled traversals |

Kuzu wins on: embedded (no server, no ops), Cypher (standard query
language), pip-installable, columnar performance, zero-config — exactly the
SQLite-of-graphs niche Loom occupies.

## Architecture

```
LLM extraction / generation
        │  (incremental batches)
        ▼
   graph.db (Kuzu)          ← source of truth; schema = labels + rel types
        │
        ├──► Cypher queries  (inspection, bundle API, /graph endpoints)
        ├──► adjacency snapshot export  (the fast in-memory walk — JSON or
        │     binary, loaded once at process start; 8k pages/s unchanged)
        └──► graph.json     (portable artifact, committed for reproducibility)
```

Key decision: **the DB is the build/query/serve layer; the runtime walk
keeps its in-memory adjacency snapshot.** Per-page DB queries would cost
more than the walk itself (page assembly is ~100µs); the snapshot is
loaded once (1.6s for the demo graph) and the walk stays as fast as v2.

## Kuzu spike results (2026-08-11, live)

Loaded the LLM-generated music graph (130 nodes / 117 edges):

```
bulk load: 1.62s
node types:           0.014s  (6 types: genre 39, producer 26, album 26, band 13, venue 13, city 13)
band → album:         0.006s
band → album → producer path:  0.002s
band degree:          0.003s
genre distribution:   0.001s
```

Sample queries:

```
MATCH (b:entity {type:'band'})-[:rel {type:'released'}]->(a:entity {type:'album'})
RETURN b.name, a.name
→ The Silver Strings — Harmony's Reach / In the Keys ...

MATCH (b:entity {type:'band'})-[:rel {type:'released'}]->(a:entity {type:'album'})
     -[:rel {type:'produced_by'}]->(p:entity {type:'producer'})
RETURN b.name, a.name, p.name
→ The Silver Strings — In the Keys — George Martin ...
```

The spike also re-surfaced graph-quality issues as data (duplicate band
"The Harmonic Harmony" with degree 70; real-name producers) — the DB makes
data problems *visible and queryable* instead of buried in JSON.

## Integration points

1. **Extraction tool** (`scripts/domain_extract.py`): batches upsert into
   Kuzu with Cypher `MERGE` (entity by type+name, relation by endpoints) —
   resumable by construction, no separate `--resume` file needed.
2. **Bundle manifest**:
   ```yaml
   graph:
     mode: extract          # or generate / fixed
     db: bundles/music/graph.db
     schema: auto
   ```
3. **Bundle API** (`loom serve`, M1): `GET /bundle/{name}/graph?query=...`
   — safe Cypher over the bundle's world (read-only, parameterized).
4. **Walk**: `loom build` exports the adjacency snapshot from the DB at
   bundle-compile time; the runtime never touches the DB.

## Open questions

- **Snapshot format**: JSON (now) vs binary (snake-pit .snkpt-style) when
  graphs reach 100k+ nodes.
- **Multi-bundle isolation**: one Kuzu file per bundle (simple, clear) vs
  one DB with bundle namespaces — per-bundle files, initially.
- **Co-reference pass**: Kuzu doesn't solve entity resolution; aliases
  still need an LLM pass before MERGE (the extraction tool's known limit).
- **GC/transactions**: Kuzu has no MVCC GC for long-lived DBs yet —
  fine for bundle-sized worlds; revisit at scale.

## Files

- `scripts/graph_db_spike.py` — the spike (load graph.json → Kuzu → Cypher)
- `scripts/domain_extract.py` — extraction tool (DB write path is the next
  increment)
- `docs/domain-extraction.md` — the extraction pipeline this DB serves
