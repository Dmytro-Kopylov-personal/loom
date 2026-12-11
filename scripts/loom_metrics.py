#!/usr/bin/env python3
"""Metrics: uniqueness (exact + 4-shingle), pairwise Jaccard, coverage, lead-body coherence.
PPL via ppl_eval.py.
"""
import argparse, glob, json, os, random, re

_WORD_RE = re.compile(r"[a-zA-Z0-9]+")
_STOPWORDS = {
    "the", "and", "for", "that", "with", "this", "from", "was", "were", "are",
    "has", "have", "had", "not", "but", "his", "her", "its", "their", "they",
    "she", "him", "who", "what", "when", "where", "which", "while", "into",
    "over", "under", "about", "after", "before", "later", "then", "than",
    "also", "been", "being", "would", "could", "should", "will", "can", "one",
    "two", "new", "more", "most", "some", "many", "such", "only", "very",
    "just", "well", "out", "all", "any", "each", "other", "first", "last",
    "same", "own", "num", "said", "described", "noted", "called", "known",
}


def shingles(text, k=4):
    toks = text.split()
    return set(tuple(toks[i:i+k]) for i in range(len(toks) - k + 1))


def uniqueness(files, sample=None):
    exact = set()
    dup_exact = 0
    sh = {}
    dup_sh = 0
    paths = sorted(glob.glob(files))
    if sample:
        paths = random.Random(0).sample(paths, min(sample, len(paths)))
    total_sh = 0
    for p in paths:
        with open(p, encoding="utf-8", errors="ignore") as fh:
            t = fh.read().strip()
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
    """Normalize for coverage matching: lowercase, punctuation-insensitive."""
    return re.sub(r"\s+", " ", re.sub(r"[.,;:!?\"'“”‘’]", " ", s.lower())).strip()


def coverage(store_path, files, sample=2000):
    with open(store_path, encoding="utf-8") as fh:
        store = json.load(fh)
    pools = {k: v for k, v in store["pools"].items() if k != "casing"}
    # Pre-normalize pool entries once outside the page loop
    norm_pools = {}
    for k, items in pools.items():
        entries = []
        for it in items:
            if not it:
                continue
            ni = _norm(it)
            if not ni:
                continue
            # Use word-boundary matching for short items so 'u2' / 'mr' don't false-match inside words
            pat = re.compile(r"\b" + re.escape(ni) + r"\b") if len(ni) <= 4 else None
            entries.append((it, ni, pat))
        norm_pools[k] = entries

    used = {k: set() for k in pools}
    paths = sorted(glob.glob(files))[:sample]
    for p in paths:
        with open(p, encoding="utf-8", errors="ignore") as fh:
            t = _norm(fh.read())
        for k, entries in norm_pools.items():
            u = used[k]
            for it, ni, pat in entries:
                if it in u:
                    continue
                if pat is not None:
                    if pat.search(t):
                        u.add(it)
                elif ni in t:
                    u.add(it)
    return {k: len(v) / max(1, len(pools[k])) for k, v in used.items()}


def pairwise_similarity(files, pairs=2000, sample=200, seed=42):
    """Mean 4-shingle Jaccard over random page pairs."""
    paths = sorted(glob.glob(files))
    if len(paths) < 2:
        return 0.0
    rng = random.Random(seed)
    sel = rng.sample(paths, min(sample, len(paths)))
    ss = []
    for p in sel:
        with open(p, encoding="utf-8", errors="ignore") as fh:
            ss.append(shingles(fh.read()))
    total = 0.0
    for _ in range(pairs):
        a, b = rng.sample(range(len(ss)), 2)
        inter = len(ss[a] & ss[b])
        total += inter / max(1, len(ss[a] | ss[b]))
    return total / pairs


def lead_body_coherence(files, sample=500):
    """Measure semantic seam tightness between sentence 1 (lead) and body.

    Returns:
      - hit_rate: fraction of pages where >=1 salient lead content token recurs in the body
      - mean_overlap: mean fraction of salient lead content tokens recurring in the body
    """
    paths = sorted(glob.glob(files))[:sample]
    if not paths:
        return {"pages": 0, "hit_rate": 0.0, "mean_overlap": 0.0}
    hits = 0
    overlaps = []
    for p in paths:
        with open(p, encoding="utf-8", errors="ignore") as fh:
            text = fh.read().strip()
        m = re.search(r"[.!?](?:[\"”’'\)\]]+)?\s+", text)
        if not m:
            continue
        lead, body = text[:m.end()], text[m.end():]
        lt = {w for w in _WORD_RE.findall(lead.lower()) if len(w) >= 3 and w not in _STOPWORDS}
        bt = {w for w in _WORD_RE.findall(body.lower()) if len(w) >= 3 and w not in _STOPWORDS}
        if not lt:
            continue
        ov = len(lt & bt) / len(lt)
        overlaps.append(ov)
        if ov > 0:
            hits += 1
    n = max(1, len(overlaps))
    return {"pages": len(overlaps), "hit_rate": hits / n, "mean_overlap": sum(overlaps) / n}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages-dir", required=True)
    ap.add_argument("--store", default="store/store.json")
    ap.add_argument("--mode", choices=["all", "uniqueness", "coverage", "similarity", "coherence"], default="all")
    args = ap.parse_args()
    files = os.path.join(args.pages_dir, "page-*.txt")
    if args.mode in ("all", "uniqueness"):
        print("uniqueness:", uniqueness(files))
    if args.mode in ("all", "coverage"):
        print("coverage:", coverage(args.store, files))
    if args.mode in ("all", "similarity"):
        print("similarity:", pairwise_similarity(files))
    if args.mode in ("all", "coherence"):
        print("coherence:", lead_body_coherence(files))


if __name__ == "__main__":
    main()
