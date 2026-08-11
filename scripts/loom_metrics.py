#!/usr/bin/env python3
"""Metrics: uniqueness (exact + 4-shingle), coverage. PPL via ppl_eval.py."""
import argparse, glob, json, os, random, re

def shingles(text, k=4):
    toks = text.split()
    return set(tuple(toks[i:i+k]) for i in range(len(toks) - k + 1))

def uniqueness(files, sample=None):
    exact = set(); dup_exact = 0
    sh = {}; dup_sh = 0
    paths = sorted(glob.glob(files))
    if sample:
        paths = random.Random(0).sample(paths, min(sample, len(paths)))
    total_sh = 0
    for p in paths:
        t = open(p, encoding="utf-8", errors="ignore").read().strip()
        if t in exact:
            dup_exact += 1
        exact.add(t)
        ss = shingles(t)
        total_sh += len(ss)
        for s in ss:
            if s in sh:
                dup_sh += 1
            sh[s] = sh.get(s, 0) + 1
    return {"pages": len(paths), "dup_exact": dup_exact / max(1, len(paths)),
            "dup_shingle4": dup_sh / max(1, total_sh)}

def _norm(s):
    """Normalize for coverage matching: lowercase, punctuation-insensitive.

    The polish spice changes ' ,' -> ',' and adds capitals/terminators;
    naive substring matching would miss fragments that were transformed.
    """
    return re.sub(r"\s+", " ", re.sub(r"[.,;:!?\"']", " ", s.lower()))

def coverage(store_path, files, sample=2000):
    store = json.load(open(store_path))
    pools = store["pools"]
    used = {k: set() for k in pools}
    paths = sorted(glob.glob(files))[:sample]
    for p in paths:
        t = _norm(open(p, encoding="utf-8", errors="ignore").read())
        for k, items in pools.items():
            for it in items:
                if it and _norm(it) in t:
                    used[k].add(it)
    return {k: len(v) / max(1, len(pools[k])) for k, v in used.items()}

def pairwise_similarity(files, pairs=2000, sample=200, seed=42):
    """Mean 4-shingle Jaccard over random page pairs.

    For slot-fill content the right uniqueness question is not 'do pieces
    repeat' (they must — that's what a store is) but 'how much do whole
    pages overlap'. Random pairs should be ~0.
    """
    paths = sorted(glob.glob(files))
    rng = random.Random(seed)
    sel = rng.sample(paths, min(sample, len(paths)))
    ss = [shingles(open(p, encoding="utf-8", errors="ignore").read()) for p in sel]
    total = 0.0
    for _ in range(pairs):
        a, b = rng.sample(range(len(ss)), 2)
        inter = len(ss[a] & ss[b])
        total += inter / max(1, len(ss[a] | ss[b]))
    return total / pairs

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages-dir", required=True)
    ap.add_argument("--store", default="store/store.json")
    ap.add_argument("--mode", choices=["all", "uniqueness", "coverage", "similarity"], default="all")
    args = ap.parse_args()
    files = os.path.join(args.pages_dir, "page-*.txt")
    if args.mode in ("all", "uniqueness"):
        print("uniqueness:", uniqueness(files))
    if args.mode in ("all", "coverage"):
        print("coverage:", coverage(args.store, files))
    if args.mode in ("all", "similarity"):
        print("similarity:", pairwise_similarity(files))

if __name__ == "__main__":
    main()
