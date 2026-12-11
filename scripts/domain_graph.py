#!/usr/bin/env python3
"""Domain graph demo — LLM builds a fake music graph; the assembler walks it.

Spike for docs/domain-graph.md (G0):
  1. generate: prompt the local LLM (OpenAI-compatible /v1) for a JSON
     graph of invented bands + albums + cities + genres + producers +
     venues; parse leniently with node deduplication; save graph.json
  2. pages: seeded graph walk fills lead templates; body = lead-aligned
     neighbor-stitched fragments from store.json via assemble.stitch_body
"""
import argparse, json, os, random, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
STORE = os.path.join(ROOT, "store", "store.json")
GRAPH = os.path.join(ROOT, "store", "graph.json")
BASE_URL = "http://127.0.0.1:8080/v1"

sys.path.insert(0, HERE)
from assemble import load_store, stitch_body
from domain_extract import parse_json_block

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
    headers = {"Content-Type": "application/json"}
    api_key = os.environ.get("OPENAI_API_KEY")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    body = json.dumps({
        "model": "qwen", "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.9, "max_tokens": max_tokens}).encode()
    req = urllib.request.Request(base_url + "/chat/completions", body, headers)
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.load(r)["choices"][0]["message"]["content"]


def parse_graph(text):
    """Balanced-brace JSON extraction from LLM output with (type, name) node deduplication."""
    data = parse_json_block(text)
    nodes, edges = [], []
    seen_nodes, seen_edges = {}, set()
    nid = 0

    def node(ntype, name, extra=None):
        nonlocal nid
        clean = " ".join(str(name).strip().split())
        key = (ntype, clean.lower())
        if key in seen_nodes:
            return seen_nodes[key]
        nid += 1
        d = {"id": f"{ntype[:2]}{nid}", "type": ntype, "name": clean}
        if extra:
            d.update(extra)
        nodes.append(d)
        seen_nodes[key] = d["id"]
        return d["id"]

    def edge(frm, rel, to):
        ek = (frm, rel, to)
        if ek not in seen_edges:
            seen_edges.add(ek)
            edges.append({"from": frm, "rel": rel, "to": to})

    for b in data.get("bands", []):
        bid = node("band", b.get("name", "unknown band"))
        if b.get("city"):
            edge(bid, "formed_in", node("city", b["city"]))
        if b.get("genre"):
            edge(bid, "genre", node("genre", b["genre"]))
        for a in b.get("albums", []):
            aid = node("album", a.get("name", "untitled"), {"year": a.get("year")})
            edge(bid, "released", aid)
            if a.get("producer"):
                edge(aid, "produced_by", node("producer", a["producer"]))
        for inf in b.get("influences", []):
            edge(bid, "influenced_by", node("genre", inf))
        for v in b.get("venues", []):
            edge(bid, "played_at", node("venue", v))
    return {"nodes": nodes, "edges": edges}


def generate(base_url, out=GRAPH, attempts=2):
    for i in range(attempts):
        try:
            g = parse_graph(chat(base_url, PROMPT))
            if len(g["nodes"]) >= 40:
                with open(out, "w", encoding="utf-8") as fh:
                    json.dump(g, fh, indent=1)
                print(f"graph written: {out} — {len(g['nodes'])} nodes, {len(g['edges'])} edges (attempt {i+1})")
                return g
            print(f"attempt {i+1}: only {len(g['nodes'])} nodes, retrying")
        except Exception as e:
            print(f"attempt {i+1} failed: {e}")
    raise SystemExit("could not build a usable graph")


def load_graph(path=GRAPH):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _index_graph(graph):
    if "_index" not in graph:
        nodes = {n["id"]: n for n in graph["nodes"]}
        adj = {}
        for e in graph["edges"]:
            adj.setdefault((e["from"], e["rel"]), []).append(e["to"])
        bands = [n for n in graph["nodes"] if n["type"] == "band"]
        graph["_index"] = (nodes, adj, bands)
    return graph["_index"]


def walk_page(graph, store, rng, budget=200, align_anchor=True):
    """Lead from a graph walk; body from lead-aligned neighbor-stitched fragments."""
    nodes, adj, bands = _index_graph(graph)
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
    terms = [band.get("name", ""), album.get("name", ""), city.get("name", ""),
             genre.get("name", ""), producer.get("name", "")]
    return stitch_body(store, rng, lead, budget=budget, align_anchor=align_anchor, extra_terms=terms)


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
    pages = [walk_page(graph, store, random.Random(args.seed + i), args.budget)
             for i in range(args.pages)]
    if not args.out:
        for i, p in enumerate(pages):
            print(f"--- page {i} (seed {args.seed + i}) ---")
            print(p)
    else:
        os.makedirs(args.out, exist_ok=True)
        for i, p in enumerate(pages):
            with open(os.path.join(args.out, f"page-{args.seed + i:05d}.txt"), "w", encoding="utf-8") as fh:
                fh.write(p + "\n")


if __name__ == "__main__":
    main()
