#!/usr/bin/env python3
"""Slot-fill page assembly. seed -> page. No LLM at runtime.

v3 (G3 lead-to-body alignment):
  - lead-aligned anchor selection: uses an in-memory IDF inverted index over
    fragments to pick an anchor fragment that matches the lead's entities and
    salient terms (closing the lead-vs-body seam without runtime ML)
  - fragment stitching walks the build-time embedding neighbor graph without
    replacement so pages stay topically tight
  - per-page deterministic seeding (`Random(seed + i)`) for content-addressable
    serving
  - polish spice (scripts/spice.py) applied by default; --raw disables it
"""
import argparse, json, math, os, random, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "..", "store", "store.json")
SLOT = re.compile(r"\{\{(\w+)\}\}")
PROPER = {"band", "city", "country", "character", "place"}  # fallback if store lacks proper_pools
_WORD_RE = re.compile(r"[a-zA-Z0-9]+")
_KEEP_UPPER = {"i", "i'm", "i've", "i'll", "i'd", "i’m", "i’ve", "i’ll", "i’d",
               "mr", "mrs", "ms", "dr", "st", "capt", "sir", "lady", "lord"}
_STOPWORDS = {
    "the", "and", "for", "that", "with", "this", "from", "was", "were", "are",
    "has", "have", "had", "not", "but", "his", "her", "its", "their", "they",
    "she", "him", "who", "what", "when", "where", "which", "while", "into",
    "onto", "upon", "over", "under", "about", "after", "before", "later",
    "then", "than", "also", "been", "being", "would", "could", "should",
    "will", "can", "may", "might", "must", "one", "two", "new", "more",
    "most", "some", "many", "such", "only", "very", "just", "well", "out",
    "all", "any", "each", "other", "first", "last", "same", "own", "num",
    "said", "described", "noted", "called", "known", "became", "made",
}

sys.path.insert(0, HERE)
from spice import polish_page, title_case


def _content_tokens(text):
    return [w for w in _WORD_RE.findall(text.lower()) if len(w) >= 3 and w not in _STOPWORDS]


def _ensure_runtime_cache(store):
    """Build lightweight in-memory casing set and IDF fragment index once per loaded store."""
    if "_casing_set" not in store:
        store["_casing_set"] = {w.lower() for w in store.get("pools", {}).get("casing", [])}
    if "_proper_pools" not in store:
        store["_proper_pools"] = set(store.get("proper_pools") or PROPER)
    if "_frag_index" not in store:
        frags = store.get("pools", {}).get("fragment", [])
        postings = {}
        frags_low = []
        for idx, f in enumerate(frags):
            low = f.lower()
            frags_low.append(low)
            for tok in set(_content_tokens(low)):
                postings.setdefault(tok, []).append(idx)
        n_frags = max(1, len(frags))
        idf = {tok: math.log((n_frags + 1) / (len(ids) + 1)) + 1.0
               for tok, ids in postings.items()}
        store["_frag_index"] = (postings, idf, frags_low)


def load_store(path=STORE):
    with open(path, encoding="utf-8") as fh:
        store = json.load(fh)
    _ensure_runtime_cache(store)
    return store


def fill_slots_with_values(template, pools, rng, proper=True, proper_pools=PROPER):
    """Fill {{slot}} placeholders, sampling without replacement for repeated slot types."""
    drawn = {}
    values = []

    def repl(m):
        key = m.group(1)
        pool = pools.get(key)
        if not pool:
            return m.group(0)
        seen = drawn.setdefault(key, set())
        if len(seen) < len(pool):
            avail = [v for v in pool if v not in seen]
            val = rng.choice(avail)
        else:
            val = rng.choice(pool)
        seen.add(val)
        values.append(val)
        return title_case(val) if proper and key in proper_pools else val

    return SLOT.sub(repl, template), values


def fill_slots(template, pools, rng, proper=True, proper_pools=PROPER):
    text, _ = fill_slots_with_values(template, pools, rng, proper=proper, proper_pools=proper_pools)
    return text


def select_anchor(store, lead, rng, top_k=8, extra_terms=()):
    """Select an anchor fragment aligned with the lead's entities and salient terms."""
    frags = store["pools"]["fragment"]
    if not frags:
        return 0
    _ensure_runtime_cache(store)
    postings, idf, frags_low = store["_frag_index"]

    scores = {}
    lead_toks = set(_content_tokens(lead))
    entity_toks = set()
    phrases = []
    for term in extra_terms:
        low = str(term).strip().lower()
        if not low or low == "<num>":
            continue
        toks = _content_tokens(low)
        entity_toks.update(toks)
        if len(low) >= 4:
            phrases.append(low)

    for tok in lead_toks | entity_toks:
        ids = postings.get(tok)
        if not ids:
            continue
        w = idf.get(tok, 1.0) * (2.0 if tok in entity_toks else 1.0)
        for idx in ids:
            scores[idx] = scores.get(idx, 0.0) + w

    if not scores:
        return rng.randrange(len(frags))

    # Boost exact phrase matches (e.g. multi-word band/character/place names)
    if phrases:
        for idx in list(scores.keys()):
            fl = frags_low[idx]
            for ph in phrases:
                if ph in fl:
                    scores[idx] += 4.0

    # Keep deterministic top-K candidates so different seeds vary within the matched cluster
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    best_score = ranked[0][1]
    cutoff = best_score * 0.55
    cands = [idx for idx, sc in ranked[:top_k] if sc >= cutoff]
    return rng.choice(cands) if cands else ranked[0][0]


def _pick_fragment(frags, neighbors, used, rng, anchor):
    """Sample without replacement; prefer anchor's embedding-neighbors."""
    if not used and anchor is None:
        return rng.randrange(len(frags))
    if neighbors is not None and anchor is not None:
        nb = neighbors[anchor]
        cand = [i for i in nb if i not in used]
        if cand:
            return rng.choice(cand)
    if len(used) < len(frags):
        # Fast rejection sampling when pool is mostly unused
        if len(used) * 2 < len(frags):
            for _ in range(8):
                i = rng.randrange(len(frags))
                if i not in used:
                    return i
        cand = [i for i in range(len(frags)) if i not in used]
        return rng.choice(cand)
    return rng.randrange(len(frags))


def _attach_connector(conn, frag, casing_set, raw=False):
    """Prepend a connector phrase, lowercasing frag's leading word unless proper noun or 'I'."""
    if raw or not frag:
        return conn + " " + frag
    parts = frag.split(None, 1)
    first = parts[0]
    rest = parts[1] if len(parts) > 1 else ""
    stripped = first.strip(".,;:!?\"'()[]“”‘’")
    base = stripped.split("'")[0].split("’")[0].lower()
    if stripped.lower() in _KEEP_UPPER or stripped.lower() in casing_set or base in casing_set:
        return conn + " " + frag
    # Lowercase the first alphabetic character (handles leading quotes like “He -> “he)
    lowered = first
    for idx, ch in enumerate(first):
        if ch.isalpha():
            lowered = first[:idx] + ch.lower() + first[idx + 1:]
            break
    return conn + " " + (f"{lowered} {rest}" if rest else lowered)


def stitch_body(store, rng, lead, budget=200, raw=False, align_anchor=True, extra_terms=()):
    """Stitch neighbor fragments onto a lead sentence and apply polish spice."""
    _ensure_runtime_cache(store)
    frags = store["pools"]["fragment"]
    neighbors = store.get("fragment_neighbors")
    casing_set = store["_casing_set"]
    connectors = store.get("connectors") or []

    units = [lead]
    n = len(lead.split())
    used = set()
    anchor = None

    while n < budget and frags:
        if anchor is None:
            pick = (select_anchor(store, lead, rng, extra_terms=extra_terms)
                    if align_anchor else rng.randrange(len(frags)))
            anchor = pick
        else:
            pick = _pick_fragment(frags, neighbors, used, rng, anchor)
        used.add(pick)
        frag = frags[pick]
        if connectors and rng.random() < 0.25 and n > 40:
            conn = rng.choice(connectors)
            frag = _attach_connector(conn, frag, casing_set, raw=raw)
        units.append(frag)
        n += len(frag.split())

    if raw:
        return " ".join(units).strip()
    return polish_page(units)


def assemble(store, rng, budget=200, raw=False, align_anchor=True):
    _ensure_runtime_cache(store)
    pools = store["pools"]
    tpl, filled_vals = fill_slots_with_values(
        rng.choice(store["templates"]),
        pools,
        rng,
        proper=not raw,
        proper_pools=store["_proper_pools"],
    )
    return stitch_body(
        store,
        rng,
        tpl,
        budget=budget,
        raw=raw,
        align_anchor=align_anchor,
        extra_terms=filled_vals,
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", default=STORE)
    ap.add_argument("--pages", type=int, default=1)
    ap.add_argument("--budget", type=int, default=200)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="")
    ap.add_argument("--raw", action="store_true", help="skip the polish spice (raw lowercase blob)")
    ap.add_argument("--no-align", action="store_true", help="disable G3 lead-to-body anchor alignment")
    ap.add_argument("--print", dest="do_print", action="store_true", help="print pages even when --out is set")
    args = ap.parse_args()

    store = load_store(args.store)
    align = not args.no_align
    # Per-page deterministic seeding: seed S always yields the exact same page whether batch or single.
    pages = [assemble(store, random.Random(args.seed + i), args.budget, args.raw, align_anchor=align)
             for i in range(args.pages)]

    if not args.out or args.do_print:
        for i, p in enumerate(pages):
            print(f"--- page {i} (seed {args.seed + i}) ---")
            print(p)
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        for i, p in enumerate(pages):
            with open(os.path.join(args.out, f"page-{args.seed + i:05d}.txt"), "w", encoding="utf-8") as fh:
                fh.write(p + "\n")
        print(f"wrote {len(pages)} pages to {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
