#!/usr/bin/env python3
"""Domain graph demo — LLM builds a fake music graph; the assembler walks it.

Spike for docs/domain-graph.md (G0):
  1. generate: prompt the local LLM (OpenAI-compatible /v1) for a JSON
     graph of invented bands + albums + cities + genres + producers +
     venues; parse leniently; save graph.json
  2. pages: seeded graph walk fills lead templates; body = neighbor-
     stitched fragments from store.json; polish spice applied

The graph is FULLY FAKE (invented by the LLM) — that's the point.
"""
import argparse, json, os, random, re, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
STORE = os.path.join(ROOT, "store", "store.json")
GRAPH = os.path.join(ROOT, "store", "graph.json")
BASE_URL = "http://127.0.0.1:8080/v1"

sys.path.insert(0, HERE)
from assemble import load_store
from spice import polish_page

PROMPT = """You are building a fictional music domain graph. Invent 25 fake bands.
Respond with ONLY a JSON object, no prose. Schema:
{"bands":[{"name":"...","formed":1965,"city":"...","genre":"...",
"albums":[{"name":"...","year":1970,"producer":"..."}],
"influences":["..."],"venues":["..."]}]}
Rules: all names invented (no real bands/albums/people), 2-3 albums per band,
years 1950-2025, lowercase only, no quotes inside names.
QUALITY RULES — follow them strictly:
- band names must be varied and evocative (no color words: red/blue/white
  band is banned; no repeating the same word in every name)
- every album name must be UNIQUE across the whole graph and must NOT
  contain the band's name
- producer names must be varied invented full names (no "john smith")
- cities and venues must be invented or fictional
- exactly 25 bands"""

def chat(base_url, prompt, max_tokens=3000):
    body = json.dumps({
        "model": "qwen", "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.9, "max_tokens": max_tokens}).encode()
    req = urllib.request.Request(base_url + "/chat/completions", body,
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.load(r)["choices"][0]["message"]["content"]

def parse_graph(text):
    """Lenient JSON extraction from LLM output."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object in LLM output")
    data = json.loads(m.group(0), strict=False)
    nodes, edges = [], []
    nid = 0
    def node(ntype, name, extra=None):
        nonlocal nid
        nid += 1
        d = {"id": f"{ntype[:2]}{nid}", "type": ntype, "name": name}
        if extra:
            d.update(extra)
        nodes.append(d)
        return d["id"]
    for b in data.get("bands", []):
        bid = node("band", b.get("name", "unknown band"))
        if b.get("city"):
            cid = node("city", b["city"])
            edges.append({"from": bid, "rel": "formed_in", "to": cid})
        if b.get("genre"):
            gid = node("genre", b["genre"])
            edges.append({"from": bid, "rel": "genre", "to": gid})
        for a in b.get("albums", []):
            aid = node("album", a.get("name", "untitled"), {"year": a.get("year")})
            edges.append({"from": bid, "rel": "released", "to": aid})
            if a.get("producer"):
                pid = node("producer", a["producer"])
                edges.append({"from": aid, "rel": "produced_by", "to": pid})
        for inf in b.get("influences", []):
            iid = node("genre", inf)
            edges.append({"from": bid, "rel": "influenced_by", "to": iid})
        for v in b.get("venues", []):
            vid = node("venue", v)
            edges.append({"from": bid, "rel": "played_at", "to": vid})
    return {"nodes": nodes, "edges": edges}

def generate(base_url, out=GRAPH, attempts=2):
    for i in range(attempts):
        try:
            g = parse_graph(chat(base_url, PROMPT))
            if len(g["nodes"]) >= 40:
                json.dump(g, open(out, "w"), indent=1)
                print(f"graph written: {out} — {len(g['nodes'])} nodes, {len(g['edges'])} edges (attempt {i+1})")
                return g
            print(f"attempt {i+1}: only {len(g['nodes'])} nodes, retrying")
        except Exception as e:
            print(f"attempt {i+1} failed: {e}")
    raise SystemExit("could not build a usable graph")

def load_graph(path=GRAPH):
    return json.load(open(path))

def walk_page(graph, store, rng, budget=200):
    """Lead from a graph walk; body from neighbor-stitched fragments."""
    nodes = {n["id"]: n for n in graph["nodes"]}
    adj = {}
    for e in graph["edges"]:
        adj.setdefault((e["from"], e["rel"]), []).append(e["to"])
    bands = [n for n in graph["nodes"] if n["type"] == "band"]
    band = rng.choice(bands)
    def follow(frm, rel):
        tos = adj.get((frm, rel), [])
        return rng.choice(tos) if tos else None
    album_id = follow(band["id"], "released")
    album = nodes.get(album_id, {})
    city = nodes.get(follow(band["id"], "formed_in"), {})
    genre = nodes.get(follow(band["id"], "genre"), {})
    producer = nodes.get(follow(album_id, "produced_by"), {}) if album_id else {}
    year = album.get("year")
    templates = [
        "{{band}} released {{album}} in {{year}}, produced by {{producer}}.",
        "{{band}} formed in {{city}} and became a {{genre}} band.",
        "{{album}} by {{band}} was recorded with {{producer}}.",
    ]
    lead = rng.choice(templates)
    lead = (lead.replace("{{band}}", band["name"].title())
                .replace("{{album}}", (album.get("name") or "an untitled record").title())
                .replace("{{city}}", (city.get("name") or "an unnamed city").title())
                .replace("{{genre}}", genre.get("name") or "new music")
                .replace("{{year}}", str(year) if year else "<num>")
                .replace("{{producer}}", (producer.get("name") or "a local producer").title()))
    # body: same neighbor stitching as assemble.py v2
    frags = store["pools"]["fragment"]
    neighbors = store.get("fragment_neighbors")
    used, anchor = {band["id"]}, None
    units = [lead]
    n = len(lead.split())
    while n < budget:
        if neighbors is not None:
            if anchor is None:
                anchor = rng.randrange(len(frags))
            cand = [i for i in neighbors[anchor] if i not in used]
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
    ap.add_argument("--generate", action="store_true", help="build graph.json from the local LLM")
    ap.add_argument("--base-url", default=BASE_URL)
    ap.add_argument("--pages", type=int, default=1)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--budget", type=int, default=200)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    if args.generate:
        generate(args.base_url)
        return
    graph = load_graph()
    store = load_store(STORE)
    rng = random.Random(args.seed)
    pages = [walk_page(graph, store, rng, args.budget) for _ in range(args.pages)]
    for i, p in enumerate(pages):
        print(f"--- page {i} (seed {args.seed + i}) ---")
        print(p)
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        for i, p in enumerate(pages):
            with open(os.path.join(args.out, f"page-{args.seed + i:05d}.txt"), "w") as fh:
                fh.write(p + "\n")

if __name__ == "__main__":
    main()
