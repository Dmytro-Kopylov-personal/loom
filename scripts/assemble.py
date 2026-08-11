#!/usr/bin/env python3
"""Slot-fill page assembly. seed → page. No LLM at runtime.

v2 (2026-08-11):
  - fragment stitching uses the build-time neighbor graph: an anchor
    fragment is drawn, then only its embedding-neighbors are used —
    pages stay topically tight
  - fragments are never repeated within a page (sampled without
    replacement; falls back to the global pool only when exhausted)
  - output is split into 2-3 paragraphs

Polish spice (scripts/spice.py) is applied by default: sentence capitals,
terminators, spacing fixes. --raw disables it.
"""
import argparse, json, os, random, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "..", "store", "store.json")
SLOT = re.compile(r"\{\{(\w+)\}\}")
PROPER = {"band", "city", "country", "character", "place"}   # title-cased at fill time

sys.path.insert(0, HERE)
from spice import polish_page, title_case

def load_store(path=STORE):
    return json.load(open(path, encoding="utf-8"))

def fill_slots(template, pools, rng, proper=True):
    def repl(m):
        pool = pools.get(m.group(1))
        if not pool:
            return m.group(0)
        val = rng.choice(pool)
        return title_case(val) if proper and m.group(1) in PROPER else val
    return SLOT.sub(repl, template)

def _pick_fragment(frags, neighbors, used, rng, anchor):
    """Sample without replacement; prefer anchor's embedding-neighbors."""
    if neighbors is not None:
        nb = neighbors[anchor] if anchor is not None else []
        cand = [i for i in nb if i not in used]
        if not cand:
            cand = [i for i in range(len(frags)) if i not in used]
        if not cand:                      # pool exhausted
            cand = [rng.randrange(len(frags))]
        return rng.choice(cand)
    cand = [i for i in range(len(frags)) if i not in used]
    if not cand:
        cand = [rng.randrange(len(frags))]
    return rng.choice(cand)

def assemble(store, rng, budget=200, raw=False):
    pools = store["pools"]
    tpl = fill_slots(rng.choice(store["templates"]), pools, rng, proper=not raw)
    units = [tpl]
    n = len(tpl.split())
    frags = pools["fragment"]
    neighbors = store.get("fragment_neighbors")
    used, anchor = set(), None
    while n < budget:
        pick = _pick_fragment(frags, neighbors, used, rng, anchor)
        if anchor is None:
            anchor = pick
        used.add(pick)
        frag = frags[pick]
        if rng.random() < 0.25 and n > 40:
            conn = rng.choice(store["connectors"])
            if not raw:
                # a fragment following a connector continues the sentence —
                # lowercase its first word unless it's a known proper noun
                first = frag.split()[0]
                casing = set(pools.get("casing", []))
                if first.lower() not in casing:
                    frag = first[0].lower() + first[1:] + " " + " ".join(frag.split()[1:])
            frag = conn + " " + frag
        units.append(frag)
        n += len(frag.split())
    if raw:
        return " ".join(units).strip()
    return polish_page(units)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", default=STORE)
    ap.add_argument("--pages", type=int, default=1)
    ap.add_argument("--budget", type=int, default=200)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="")
    ap.add_argument("--raw", action="store_true", help="skip the polish spice (raw lowercase blob)")
    args = ap.parse_args()
    store = load_store(args.store)
    rng = random.Random(args.seed)
    pages = [assemble(store, rng, args.budget, args.raw) for _ in range(args.pages)]
    for i, p in enumerate(pages):
        print(f"--- page {i} (seed {args.seed + i}) ---")
        print(p)
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        for i, p in enumerate(pages):
            with open(os.path.join(args.out, f"page-{args.seed + i:05d}.txt"), "w") as fh:
                fh.write(p + "\n")
        print(f"wrote {len(pages)} pages to {args.out}", file=sys.stderr)

if __name__ == "__main__":
    main()
