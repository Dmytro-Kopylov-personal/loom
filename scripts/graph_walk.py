#!/usr/bin/env python3
"""Generic graph walk — render pages from ANY domain graph (nodes/edges).

Schema-flexible: finds the anchor type (artist/band if present, else the
most connected type), follows typed edges, renders leads with a verb map
(fallback: generic phrasing), and stitches the store's neighbor fragments
as the body. This is the G1 "graph mode" walker, standalone for testing.

Usage:
  python scripts/graph_walk.py --graph store/graph.json --pages 3 --seed 5
"""
import argparse, json, os, random, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
STORE = os.path.join(ROOT, "store", "store.json")

sys.path.insert(0, HERE)
from assemble import load_store
from spice import polish_page

ANCHOR_TYPES = ("artist", "band", "musician", "person", "group")
VERBS = {"released": "released", "contains": "included", "produced_by": "produced by",
         "signed_to": "signed to", "genre": "played", "formed_in": "formed in",
         "released_on": "released in", "composed_by": "composed by",
         "performed_by": "performed by", "influenced_by": "influenced by",
         "recorded_at": "recorded at", "recorded": "recorded", "won": "won",
         "starred_in": "starred in", "located_in": "located in",
         "founded": "founded", "founded_in": "founded in"}

def load_graph(path):
    return json.load(open(path))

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
    # most connected type
    counts = {t: len(v) for t, v in by_type.items()}
    t = max(counts, key=counts.get)
    return t, by_type[t]

def lead_sentence(anchor, adj, nodes, rng):
    parts = [anchor["name"].title()]
    rels = adj.get(anchor["id"], [])
    if not rels:
        return f"{anchor['name'].title()} was an important figure in the scene."
    rng.shuffle(rels)
    used = 0
    for rel, to in rels:
        if used >= 2:
            break
        target = nodes.get(to)
        if not target:
            continue
        verb = VERBS.get(rel, f"was linked to")
        parts.append(f"{verb} {target['name'].title()}")
        used += 1
    return ", ".join(parts) + "."

def render(graph, store, rng, budget=200):
    nodes = {n["id"]: n for n in graph["nodes"]}
    fwd, _ = build_adj(graph)
    atype, anchors = pick_anchor(graph)
    connected = [a for a in anchors if fwd.get(a["id"])] or anchors
    anchor = rng.choice(connected)
    lead = lead_sentence(anchor, fwd, nodes, rng)
    frags = store["pools"]["fragment"]
    neighbors = store.get("fragment_neighbors")
    used, aidx = set(), None
    units = [lead]
    n = len(lead.split())
    while n < budget:
        if neighbors is not None:
            if aidx is None:
                aidx = rng.randrange(len(frags))
            cand = [i for i in neighbors[aidx] if i not in used]
            if not cand:
                cand = [i for i in range(len(frags)) if i not in used]
            if not cand:
                cand = [rng.randrange(len(frags))]
            pick = rng.choice(cand)
        else:
            pick = rng.randrange(len(frags))
        used.add(pick)
        frag = frags[pick]
        if rng.random() < 0.25 and n > 40:
            frag = rng.choice(store["connectors"]) + " " + frag
        units.append(frag)
        n += len(frag.split())
    return polish_page(units)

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
    rng = random.Random(args.seed)
    for i in range(args.pages):
        print(f"--- page {i} (seed {args.seed + i}, anchor type {pick_anchor(graph)[0]}) ---")
        print(render(graph, store, rng, args.budget))

if __name__ == "__main__":
    main()
