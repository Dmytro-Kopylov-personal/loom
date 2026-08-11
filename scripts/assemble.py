#!/usr/bin/env python3
"""Slot-fill page assembly. seed → page. No LLM at runtime.

Polish spice (scripts/spice.py) is applied by default: sentence capitals,
terminators, spacing fixes. --raw disables it.
"""
import argparse, json, os, random, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "..", "store", "store.json")
SLOT = re.compile(r"\{\{(\w+)\}\}")
PROPER = {"band", "city", "country"}   # title-cased at fill time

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

def assemble(store, rng, budget=200, raw=False):
    parts = [fill_slots(rng.choice(store["templates"]), store["pools"], rng, proper=not raw)]
    n = len(parts[0].split())
    frags, conns = store["pools"]["fragment"], store["connectors"]
    while n < budget:
        frag = rng.choice(frags)
        if rng.random() < 0.25 and n > 40:
            frag = rng.choice(conns) + " " + frag   # connector prefixes the next sentence
        parts.append(frag)
        n += len(frag.split())
    if raw:
        return " ".join(parts).strip()
    return polish_page(parts)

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
