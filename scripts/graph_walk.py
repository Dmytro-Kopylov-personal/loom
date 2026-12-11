#!/usr/bin/env python3
"""Generic graph walk — render pages from ANY domain graph (nodes/edges).

Schema-flexible: finds the anchor type (artist/band if present, else the
highest edge-degree type), follows typed edges, renders natural English leads,
and delegates body stitching to assemble.stitch_body (with G3 lead alignment).

Usage:
  python scripts/graph_walk.py --graph store/graph.json --pages 3 --seed 5
"""
import argparse, json, os, random, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
STORE = os.path.join(ROOT, "store", "store.json")

sys.path.insert(0, HERE)
from assemble import load_store, stitch_body

ANCHOR_TYPES = ("artist", "band", "musician", "person", "group")
VERBS = {"released": "released", "contains": "included", "produced_by": "was produced by",
         "signed_to": "signed to", "genre": "played", "formed_in": "formed in",
         "released_on": "was released in", "composed_by": "was composed by",
         "performed_by": "was performed by", "influenced_by": "was influenced by",
         "recorded_at": "recorded at", "recorded": "recorded", "won": "won",
         "starred_in": "starred in", "located_in": "is located in",
         "founded": "founded", "founded_in": "was founded in",
         "played_at": "performed at"}


def load_graph(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def build_adj(graph):
    fwd, rev = {}, {}
    for e in graph["edges"]:
        fwd.setdefault(e["from"], []).append((e["rel"], e["to"]))
        rev.setdefault(e["to"], []).append((e["rel"], e["from"]))
    return fwd, rev


def pick_anchor(graph):
    nodes = graph["nodes"]
    by_type = {}
    for n in nodes:
        by_type.setdefault(n["type"], []).append(n)
    for t in ANCHOR_TYPES:
        if by_type.get(t):
            return t, by_type[t]
    # Most connected type by total incident edge degree (not raw node count)
    id_to_type = {n["id"]: n["type"] for n in nodes}
    deg = {t: 0 for t in by_type}
    for e in graph["edges"]:
        ft = id_to_type.get(e["from"])
        tt = id_to_type.get(e["to"])
        if ft in deg:
            deg[ft] += 1
        if tt in deg:
            deg[tt] += 1
    t = max(deg, key=lambda k: (deg[k], len(by_type[k])))
    return t, by_type[t]


def lead_sentence(anchor, adj, nodes, rng):
    name = anchor["name"].title()
    rels = adj.get(anchor["id"], [])
    if not rels:
        return f"{name} was an important figure in the scene.", [anchor["name"]]
    chosen = rng.sample(rels, k=min(2, len(rels)))
    clauses = []
    terms = [anchor["name"]]
    for rel, to in chosen:
        target = nodes.get(to)
        if not target:
            continue
        verb = VERBS.get(rel, "was linked to")
        clauses.append(f"{verb} {target['name'].title()}")
        terms.append(target["name"])
    if not clauses:
        return f"{name} was an important figure in the scene.", terms
    if len(clauses) == 1:
        return f"{name} {clauses[0]}.", terms
    return f"{name} {clauses[0]} and {clauses[1]}.", terms


def _index_graph(graph):
    if "_walk_index" not in graph:
        nodes = {n["id"]: n for n in graph["nodes"]}
        fwd, _ = build_adj(graph)
        atype, anchors = pick_anchor(graph)
        connected = [a for a in anchors if fwd.get(a["id"])] or anchors
        graph["_walk_index"] = (nodes, fwd, atype, connected)
    return graph["_walk_index"]


def render(graph, store, rng, budget=200, align_anchor=True):
    nodes, fwd, _, connected = _index_graph(graph)
    anchor = rng.choice(connected)
    lead, terms = lead_sentence(anchor, fwd, nodes, rng)
    return stitch_body(store, rng, lead, budget=budget, align_anchor=align_anchor, extra_terms=terms)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--graph", required=True)
    ap.add_argument("--store", default=STORE)
    ap.add_argument("--pages", type=int, default=1)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--budget", type=int, default=200)
    args = ap.parse_args()
    graph = load_graph(args.graph)
    store = load_store(args.store)
    atype = _index_graph(graph)[2]
    for i in range(args.pages):
        print(f"--- page {i} (seed {args.seed + i}, anchor type {atype}) ---")
        print(render(graph, store, random.Random(args.seed + i), args.budget))


if __name__ == "__main__":
    main()
