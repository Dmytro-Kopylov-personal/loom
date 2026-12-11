#!/usr/bin/env python3
"""Generic domain-graph extraction from a corpus via any OpenAI-compatible LLM.

Two-pass design:
  pass 1 (schema): the LLM proposes node types + relation signatures from a
    sample of documents — NOTHING is hardcoded, so any domain works
  pass 2 (extract): documents are batched; the LLM extracts entities +
    relations per the discovered schema (or a fixed --schema file)

Merge (dedupe by normalized name+type), validate, and emit:
  graph.json          — Loom graph format (nodes/edges)
  graph-schema.json   — node types + relation signatures (bundle manifest input)

Works with any OpenAI-compatible endpoint: local llama-server / LM Studio /
remote API. --offline replays recorded responses (tests, reproducibility).

Usage:
  python scripts/domain_extract.py --corpus /path/to/corpus --out graph.json
  python scripts/domain_extract.py --corpus DIR --schema my-schema.json --out g.json
  python scripts/domain_extract.py --offline responses.jsonl --out g.json
"""
import argparse, json, os, random, re, sys, urllib.request

DEFAULT_BASE_URL = "http://127.0.0.1:8080/v1"
DEFAULT_MODEL = "qwen"
DOC_CHARS = 900           # per-doc truncation for extraction prompts
SCHEMA_DOC_CHARS = 1200   # per-doc truncation for schema discovery

# ---------------------------------------------------------------- LLM client

def chat(base_url, model, prompt, max_tokens=1500, timeout=240, attempts=2):
    """LLM chat with retry — local models are flaky on JSON output."""
    headers = {"Content-Type": "application/json"}
    api_key = os.environ.get("OPENAI_API_KEY")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    last = None
    for i in range(attempts):
        try:
            body = json.dumps({"model": model,
                               "messages": [{"role": "user", "content": prompt}],
                               "temperature": 0.2, "max_tokens": max_tokens}).encode()
            req = urllib.request.Request(base_url + "/chat/completions", body, headers)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)["choices"][0]["message"]["content"]
        except Exception as e:
            last = e
            print(f"chat attempt {i+1} failed: {e}", file=sys.stderr)
    raise last

def parse_json_block(text):
    """Robust JSON extraction: strip fences, find the first balanced {...}.

    Greedy {.*} matching breaks on degenerate output (repeated tokens after
    the real block) — this scans to the matching close brace.
    """
    text = re.sub(r"```(?:json)?", "", text)
    start = text.find("{")
    if start < 0:
        raise ValueError("no JSON object in LLM output")
    depth, in_str, esc = 0, False, False
    for i in range(start, len(text)):
        c = text[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        else:
            if c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return json.loads(text[start:i + 1], strict=False)
    raise ValueError("unbalanced JSON in LLM output")

# ---------------------------------------------------------------- schema pass

SCHEMA_PROMPT = """You are analyzing a domain corpus to build a knowledge graph schema.
Sample documents from the corpus:
<<DOCS>>

Propose a schema. Respond with ONLY JSON, no prose:
{"node_types": ["..."], "relation_types": [{"rel": "...", "from": "...", "to": "..."}]}

Rules:
- 5-10 node types (entity kinds), lowercase, singular nouns (e.g. "band", "city")
- 8-15 relation types with type signatures, lowercase verbs (e.g. "released",
  "formed_in"); from/to must reference your node types
- base the schema ONLY on what the sample documents are about

Example (for a cooking corpus, format ONLY):
{"node_types": ["chef", "dish", "ingredient", "restaurant", "cuisine"],
 "relation_types": [{"rel": "cooks", "from": "chef", "to": "dish"},
                    {"rel": "uses", "from": "dish", "to": "ingredient"}]}"""

def build_schema_prompt(docs):
    sample = "\n\n".join(d[:SCHEMA_DOC_CHARS] for d in docs)
    return SCHEMA_PROMPT.replace("<<DOCS>>", sample)

def discover_schema(base_url, model, docs, attempts=4):
    """Schema discovery with sanity checks + retry.

    Local models degenerate (token repetition) and wander off the schema;
    reject junk responses and retry with a stricter directive.
    """
    prompt = build_schema_prompt(docs)
    for i in range(attempts):
        try:
            out = chat(base_url, model, prompt, max_tokens=1200)
            data = parse_json_block(out)
            types = [str(t).lower() for t in data.get("node_types", [])]
            types = list(dict.fromkeys(types))[:15]      # dedupe + cap
            rels = []
            for r in data.get("relation_types", []):
                if isinstance(r, dict) and r.get("rel"):
                    rels.append({"rel": str(r["rel"]).lower(),
                                 "from": str(r.get("from", "unknown")).lower(),
                                 "to": str(r.get("to", "unknown")).lower()})
            if len(types) < 3:
                raise ValueError(f"schema too thin ({len(types)} node types)")
            return {"node_types": types, "relation_types": rels}
        except Exception as e:
            print(f"schema attempt {i+1} failed: {e}", file=sys.stderr)
            prompt = (build_schema_prompt(docs) +
                      "\nRespond with ONLY the JSON object. No markdown, "
                      "no prose, no repeated words, no commentary.")
    raise SystemExit("schema discovery failed after retries")

# ---------------------------------------------------------------- extract pass

EXTRACT_PROMPT = """Extract a knowledge graph from the documents using the schema.
Schema:
<<SCHEMA>>

Documents:
<<DOCS>>

Respond with ONLY JSON, no prose:
{"entities": [{"type": "...", "name": "..."}],
 "relations": [{"from": "...", "rel": "...", "to": "..."}]}

Rules:
- entity names: lowercase, as mentioned in the documents (no extra words)
- 5-15 entities per document; entities must match schema node types
- relations: from/to must be entity names appearing in your entities list
  (or verbatim names from the documents); rel must match the schema
- NEVER repeat a relation — each relation appears at most once
- if a document has nothing matching the schema, respond {"entities": [], "relations": []}

Example output format (for a cooking corpus, format ONLY):
{"entities": [{"type": "chef", "name": "marco pierre"}, {"type": "dish", "name": "fish stew"}],
 "relations": [{"from": "marco pierre", "rel": "cooks", "to": "fish stew"}]}"""

def build_extract_prompt(schema, docs):
    schema_s = json.dumps(schema)
    docs_s = "\n\n".join(d[:DOC_CHARS] for d in docs)
    return EXTRACT_PROMPT.replace("<<SCHEMA>>", schema_s).replace("<<DOCS>>", docs_s)

def filter_relations(rels, entities, schema):
    """Enforce schema relation signatures; drop mismatches.

    The schema declares (from_type, rel, to_type) signatures. Relations
    whose BOTH endpoints resolve to entities with wrong types are dropped
    (counted). Unknown endpoints are kept — they become stubs at merge.
    """
    sigs = {(r["rel"], r["from"], r["to"]) for r in schema.get("relation_types", [])}
    type_of = {e["name"]: e["type"] for e in entities}
    kept, dropped = [], 0
    for r in rels:
        ft, tt = type_of.get(r["from"]), type_of.get(r["to"])
        if ft and tt and (r["rel"], ft, tt) not in sigs:
            dropped += 1
            continue
        kept.append(r)
    return kept, dropped

def extract_batch(base_url, model, schema, docs):
    data = parse_json_block(chat(base_url, model, build_extract_prompt(schema, docs)))
    ents = [{"type": str(e.get("type", "unknown")).lower(),
             "name": normalize_name(e.get("name", ""))}
            for e in data.get("entities", []) if e.get("name")]
    rels = [{"from": normalize_name(r.get("from", "")),
             "rel": str(r.get("rel", "")).lower(),
             "to": normalize_name(r.get("to", ""))}
            for r in data.get("relations", []) if r.get("from") and r.get("to")]
    rels, dropped = filter_relations(rels, ents, schema)
    if dropped:
        print(f"  dropped {dropped} relations (schema signature mismatch)", file=sys.stderr)
    return {"entities": ents, "relations": rels}

# ---------------------------------------------------------------- merge + validate

def normalize_name(s):
    """Entity-name normalization: lowercase, single spaces."""
    return re.sub(r"\s+", " ", s.strip().lower())

def merge_graph(batches):
    """Merge extraction batches: dedupe entities by (type, name); relations
    reference entities by name (type-qualified); stub entities are created
    for relation endpoints missing from the entity list."""
    entities, ekeys = [], {}
    relations, seen_rels = [], set()
    for b in batches:
        for e in b.get("entities", []):
            name = normalize_name(e.get("name", ""))
            if not name:
                continue
            etype = str(e.get("type", "unknown")).lower()
            key = (etype, name)
            if key not in ekeys:
                ekeys[key] = len(entities)
                entities.append({"type": etype, "name": name})
        for r in b.get("relations", []):
            frm, to = normalize_name(r.get("from", "")), normalize_name(r.get("to", ""))
            if not frm or not to:
                continue
            rk = (frm, str(r.get("rel", "")).lower(), to)
            if rk not in seen_rels:
                seen_rels.add(rk)
                relations.append(rk)
    # stub entities for dangling relation endpoints
    names_by_type = {}
    for e in entities:
        names_by_type.setdefault(e["name"], set()).add(e["type"])
    stubs = []
    for frm, rel, to in relations:
        for name in (frm, to):
            if name not in names_by_type:
                names_by_type[name] = set()
                stubs.append({"type": "unknown", "name": name})
    entities += stubs
    ekeys = {(e["type"], e["name"]): i for i, e in enumerate(entities)}
    edges = [{"from": frm, "rel": rel, "to": to} for frm, rel, to in relations]
    return {"entities": entities, "edges": edges, "stubs": len(stubs)}

def graph_to_loom(graph, schema=None):
    """Convert merged graph to the Loom graph.json format (nodes/edges)."""
    nodes = [{"id": f"n{i}", "type": e["type"], "name": e["name"]}
             for i, e in enumerate(graph["entities"])]
    by_name_type = {}
    for n in nodes:
        by_name_type.setdefault(n["name"], {})[n["type"]] = n["id"]
    rel_sigs = {}
    if schema:
        for r in schema.get("relation_types", []):
            rel_sigs[r["rel"]] = (r.get("from"), r.get("to"))
    def resolve(name, want_type):
        ids = by_name_type.get(name, {})
        return ids.get(want_type) or next(iter(ids.values()), None)
    edges = []
    for e in graph["edges"]:
        want_from, want_to = rel_sigs.get(e["rel"], (None, None))
        fid = resolve(e["from"], want_from)
        tid = resolve(e["to"], want_to)
        if fid and tid:
            edges.append({"from": fid, "rel": e["rel"], "to": tid})
    return {"nodes": nodes, "edges": edges}

def validate_graph(graph, schema):
    """Report-only validation: type coverage, relation signature mismatches."""
    types = {n["type"] for n in graph["nodes"]}
    reports = []
    if schema:
        missing = set(schema["node_types"]) - types
        if missing:
            reports.append(f"schema node types absent from graph: {sorted(missing)}")
    rels = {e["rel"] for e in graph["edges"]}
    if schema:
        known = {r["rel"] for r in schema["relation_types"]}
        unknown = rels - known
        if unknown:
            reports.append(f"relations not in schema: {sorted(unknown)}")
    return reports

# ---------------------------------------------------------------- retry helper

def _extract_with_retry(args, schema, docs, texts, group, depth=0):
    """Extract a doc group with retries; split in half on repeated failure.

    Local models truncate/ramble under load — a smaller batch usually
    completes. Returns a batch dict, or None if the group ultimately fails.
    """
    if depth > 2:
        return None
    for attempt in range(3):
        try:
            return extract_batch(args.base_url, args.model, schema,
                                 [texts[docs.index(d)] for d in group])
        except Exception as e:
            print(f"  retry {attempt + 1} for {len(group)} docs: {e}", file=sys.stderr)
    if len(group) <= 1:
        return None
    mid = len(group) // 2
    left = _extract_with_retry(args, schema, docs, texts, group[:mid], depth + 1)
    right = _extract_with_retry(args, schema, docs, texts, group[mid:], depth + 1)
    if left is None and right is None:
        return None
    merged = {"entities": [], "relations": []}
    for part in (left, right):
        if part:
            merged["entities"] += part.get("entities", [])
            merged["relations"] += part.get("relations", [])
    return merged

# ---------------------------------------------------------------- offline replay

def run_offline(responses_path):
    batches = []
    with open(responses_path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            batches.append(parse_json_block(line))
    return batches

def load_resume_state(resume_path):
    """Load previously extracted batches and processed doc-group keys from work.jsonl."""
    batches, seen = [], set()
    if not resume_path or not os.path.exists(resume_path):
        return batches, seen
    with open(resume_path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            key = tuple(rec.get("_docs", []))
            if key:
                seen.add(key)
            batches.append({
                "entities": rec.get("entities", []),
                "relations": rec.get("relations", []),
            })
    return batches, seen

# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corpus", default="", help="corpus dir of .txt files")
    ap.add_argument("--out", default="graph.json", help="output graph.json")
    ap.add_argument("--schema-out", default="graph-schema.json", help="discovered schema output")
    ap.add_argument("--schema", default="auto", help="auto | path to fixed schema JSON")
    ap.add_argument("--base-url", default=DEFAULT_BASE_URL)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--sample-docs", type=int, default=5, help="docs for schema discovery")
    ap.add_argument("--batch", type=int, default=4, help="docs per extraction call")
    ap.add_argument("--limit", type=int, default=0, help="max docs to process (0 = all)")
    ap.add_argument("--filter", default="",
                    help="comma keywords: keep only docs containing any keyword (e.g. album,band,song)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--resume", default="", help="work.jsonl: append responses; skip processed docs")
    ap.add_argument("--offline", default="", help="replay recorded responses (.jsonl) instead of calling the LLM")
    ap.add_argument("--dry-run", action="store_true", help="print the plan and exit")
    args = ap.parse_args()

    if args.offline:
        batches = run_offline(args.offline)
        graph = merge_graph(batches)
        loom = graph_to_loom(graph)
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(loom, fh, indent=1)
        print(f"offline replay: {len(graph['entities'])} entities, {len(loom['edges'])} edges -> {args.out}")
        return

    docs = sorted(os.path.join(args.corpus, f) for f in os.listdir(args.corpus) if f.endswith(".txt"))
    if args.filter:
        kws = [k for k in args.filter.split(",") if k]
        filtered = []
        for d in docs:
            with open(d, encoding="utf-8", errors="ignore") as fh:
                low = fh.read().lower()
            if any(k in low for k in kws):
                filtered.append(d)
        docs = filtered
        print(f"filter kept {len(docs)} docs")
    rng = random.Random(args.seed)
    rng.shuffle(docs)
    if args.limit:
        docs = docs[: args.limit]
    print(f"corpus: {len(docs)} docs")

    if args.schema == "auto":
        sample = docs[: args.sample_docs]
        print(f"schema discovery on {len(sample)} docs ...", flush=True)
        sample_texts = []
        for d in sample:
            with open(d, encoding="utf-8", errors="ignore") as fh:
                sample_texts.append(fh.read())
        schema = discover_schema(args.base_url, args.model, sample_texts)
        print("schema:", json.dumps(schema))
        if args.schema_out:
            with open(args.schema_out, "w", encoding="utf-8") as fh:
                json.dump(schema, fh, indent=1)
    else:
        with open(args.schema, encoding="utf-8") as fh:
            schema = json.load(fh)
        print("schema (fixed):", json.dumps(schema))

    if args.dry_run:
        n_batches = (len(docs) + args.batch - 1) // args.batch
        print("dry-run: extraction would call", n_batches, "batches")
        return

    texts = []
    for d in docs:
        with open(d, encoding="utf-8", errors="ignore") as fh:
            texts.append(fh.read())
    batches, seen = load_resume_state(args.resume)
    with open(args.resume or os.devnull, "a", encoding="utf-8") as wf:
        for i in range(0, len(docs), args.batch):
            group = docs[i:i + args.batch]
            gkey = tuple(group)
            if gkey in seen:
                print(f"skip batch {i // args.batch} (resumed)", flush=True)
                continue
            res = _extract_with_retry(args, schema, docs, texts, group)
            if res is None:
                print(f"batch {i // args.batch}: FAILED after retries — skipped", file=sys.stderr)
                continue
            batches.append(res)
            if args.resume:
                wf.write(json.dumps({"_docs": list(gkey), **res}) + "\n")
                wf.flush()
            print(f"batch {i // args.batch}: +{len(res['entities'])} entities, +{len(res['relations'])} relations", flush=True)

    graph = merge_graph(batches)
    loom = graph_to_loom(graph, schema)
    json.dump(loom, open(args.out, "w"), indent=1)
    print("\nmerged:", len(graph["entities"]), "entities,", len(loom["edges"]), "edges,", graph["stubs"], "stubs")
    for rep in validate_graph(loom, schema):
        print("note:", rep)
    from collections import Counter
    print("node types:", dict(Counter(n["type"] for n in loom["nodes"])))
    print("edge rels:", dict(Counter(e["rel"] for e in loom["edges"])))
    print("wrote:", os.path.abspath(args.out))

if __name__ == "__main__":
    main()
