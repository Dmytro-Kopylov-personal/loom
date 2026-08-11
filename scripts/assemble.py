#!/usr/bin/env python3
"""Slot-fill page assembly. seed → page. No LLM at runtime."""
import argparse, json, os, random, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "..", "store", "store.json")
SLOT = re.compile(r"\{\{(\w+)\}\}")

def load_store(path=STORE):
    return json.load(open(path, encoding="utf-8"))

def fill_slots(template, pools, rng):
    def repl(m):
        pool = pools.get(m.group(1))
        return rng.choice(pool) if pool else m.group(0)
    return SLOT.sub(repl, template)

def assemble(store, rng, budget=200):
    parts = [fill_slots(rng.choice(store["templates"]), store["pools"], rng)]
    n = len(parts[0].split())
    frags, conns = store["pools"]["fragment"], store["connectors"]
    while n < budget:
        frag = rng.choice(frags)
        if rng.random() < 0.25 and n > 40:
            parts.append(rng.choice(conns))
            n += 1
        parts.append(frag)      # append after the lead template
        n += len(frag.split())
    return " ".join(parts).strip()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", default=STORE)
    ap.add_argument("--pages", type=int, default=1)
    ap.add_argument("--budget", type=int, default=200)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    store = load_store(args.store)
    rng = random.Random(args.seed)
    pages = [assemble(store, rng, args.budget) for _ in range(args.pages)]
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
