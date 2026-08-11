#!/usr/bin/env python3
"""Local graph DB spike — Kuzu: load the domain graph, run Cypher queries.

Spike for docs/local-graph-db.md: prove the embedded graph DB layer for
Loom bundles (build/query/serve) without a server process.
"""
import json, os, sys, time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
GRAPH = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "store", "graph.json")
DB = sys.argv[1] if len(sys.argv) > 1 else "/tmp/loom-graph-db"

def main():
    import kuzu
    g = json.load(open(GRAPH))
    nodes, edges = g["nodes"], g["edges"]
    print(f"graph: {len(nodes)} nodes, {len(edges)} edges")

    db = kuzu.Database(DB)
    conn = kuzu.Connection(db)

    t0 = time.time()
    conn.execute("CREATE NODE TABLE entity(id STRING, type STRING, name STRING, PRIMARY KEY(id))")
    conn.execute("CREATE REL TABLE rel(FROM entity TO entity, type STRING)")
    for n in nodes:
        conn.execute("CREATE (:entity {id: $id, type: $type, name: $name})",
                     {"id": n["id"], "type": n["type"], "name": n["name"]})
    for e in edges:
        conn.execute("MATCH (a:entity {id: $f}), (b:entity {id: $t}) CREATE (a)-[:rel {type: $r}]->(b)",
                     {"f": e["from"], "t": e["to"], "r": e["rel"]})
    load_s = time.time() - t0
    print(f"bulk load: {load_s:.2f}s")

    def q(label, query, params=None):
        t0 = time.time()
        res = conn.execute(query, params or {})
        rows = []
        while res.has_next():
            rows.append(res.get_next())
        print(f"\n[{label}] ({time.time()-t0:.3f}s, {len(rows)} rows)")
        for r in rows[:6]:
            print("  ", r)

    q("node types", "MATCH (n:entity) RETURN n.type AS type, count(*) AS n ORDER BY n DESC")
    q("bands + albums", "MATCH (b:entity {type:'band'})-[:rel {type:'released'}]->(a:entity {type:'album'}) "
                        "RETURN b.name AS band, a.name AS album LIMIT 6")
    q("album → producer path", "MATCH (b:entity {type:'band'})-[:rel {type:'released'}]->(a:entity {type:'album'})-[:rel {type:'produced_by'}]->(p:entity {type:'producer'}) "
                               "RETURN b.name AS band, a.name AS album, p.name AS producer LIMIT 6")
    q("band degree (edges per band)", "MATCH (b:entity {type:'band'})-[r:rel]->() "
                                      "RETURN b.name AS band, count(r) AS degree ORDER BY degree DESC LIMIT 6")
    q("genre distribution", "MATCH (b:entity {type:'band'})-[:rel {type:'genre'}]->(g:entity {type:'genre'}) "
                            "RETURN g.name AS genre, count(*) AS bands ORDER BY bands DESC")

    print("\ndb at:", os.path.abspath(DB))

if __name__ == "__main__":
    main()
