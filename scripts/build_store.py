#!/usr/bin/env python3
"""Build a compiled Loom store from a bundle directory.

Generic since 2026-08-11: the bundle declares its own pools by dropping
entity files into entities/*.txt — the music bundle uses band.txt/city.txt,
a novel bundle uses character.txt/place.txt. No domain knowledge here.

  python scripts/build_store.py <corpus-dir> --store-dir <bundle-dir> \
      [--case preserve] [--filter kw1,kw2]

v2: fragment neighbor graph (embedding-based stitching) + casing dict.
"""
import argparse, glob, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
DEFAULT_STORE = os.path.join(ROOT, "store")

SLOT = re.compile(r"\{\{(\w+)\}\}")

# music-domain keywords used when --filter is given (per-SENTENCE filter)
KW = re.compile(r"\b(album|band|song|single|music|record|released|recorded|"
                r"singer|songwriter|studio|track|concert|tour|vocal|"
                r"guitar|drum|bass|lyrics|chart|label|cd|vinyl|perform|"
                r"artist|hit|debut|melody|chorus|verse|rhythm|audience|"
                r"performance|fame|number one|producer|sessions?|gig)\b")

# extra proper nouns beyond the entity pools (music-domain common names)
EXTRA_CASING = ("bono, edge, eno, marley, dylan, cohen, mitchell, simon, "
                "garfunkel, madonna, jackson, carey, mariah, cowell, simon, "
                "townsend, yankovic, erlewine, beyonce, rihanna, kanye, "
                "adelle, taylor, swift, drake, eminem, bowie, presley, "
                "lennon, mccartney, harrison, starr, jagger, richards, "
                "plant, page, mercury, morrison, cobain, vedder, corgan, "
                "glasgow, dublin, liverpool, manchester, nashville, memphis, "
                "australia, canada, japan, germany, france, brazil, mexico").split(", ")

# common English words that collide with proper-noun pool entries — never
# capitalize these globally (the "the who" / "the four tops" lesson)
AMBIGUOUS = {"the", "and", "of", "in", "on", "at", "a", "an", "to", "for",
             "with", "by", "from", "as", "was", "were", "their", "his", "her",
             "who", "what", "when", "where", "why", "how", "this", "that",
             "these", "those", "there", "police", "cure", "doors", "kinks",
             "zombies", "animals", "queen", "four", "tops", "sex", "five",
             "jackson", "beach", "boys", "talk", "eagles", "stones", "clash",
             "smiths", "verve", "pixies", "bee", "gees", "ramones", "supremes",
             "temptations", "byrds", "blur", "oasis", "revival"}

DEFAULT_CONNECTORS = ["in an interview,", "according to the band,",
                      "the record was later described as", "critics noted that"]

def load_lines(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [l.strip() for l in fh if l.strip()]

def extract_fragments(corpus_dir, cap=5000, min_tokens=8, max_tokens=30,
                      case="lower", filter_kw=None):
    """Sentences from the corpus, deduped, capped. case=preserve keeps
    the corpus's native capitalization (novels); filter_kw is an optional
    per-sentence keyword regex (music domain)."""
    seen, frags = set(), []
    for p in glob.glob(os.path.join(corpus_dir, "*.txt")):
        text = open(p, encoding="utf-8", errors="ignore").read()
        for s in re.split(r"[.!?]\s+", text):
            # drop wikitext number artifacts (@,@ = comma, @.@ = decimal point)
            s = " ".join(s.replace("@,@", " ").replace("@.@", " ").split())
            if case == "lower":
                s = s.lower()
            s = s.rstrip(".,;:!?\"'")   # clean terminator; spice re-adds at assembly
            n = len(s.split())
            if min_tokens <= n <= max_tokens and s not in seen:
                if filter_kw and not filter_kw.search(s):
                    continue
                seen.add(s)
                frags.append(s)
                if len(frags) >= cap:
                    return frags
    return frags

def build_casing(pools):
    """Proper-noun dictionary from proper-noun pools + curated extras."""
    words = set(EXTRA_CASING)
    for k in ("character", "place", "band", "city", "country", "venue"):
        for v in pools.get(k, []):
            words.update(w for w in v.split())
    words -= AMBIGUOUS
    return words

def case_fragments(frags, casing):
    """Title-case known proper nouns inside fragments (lowercase corpora)."""
    out = []
    for f in frags:
        toks = [w.title() if w in casing else w for w in f.split()]
        out.append(" ".join(toks))
    return out

def add_fragment_neighbors(store, cap=24):
    """Embed fragments (all-MiniLM), keep top-N neighbor indices per fragment."""
    frags = store["pools"]["fragment"]
    try:
        import numpy as np
        from sentence_transformers import SentenceTransformer
    except ImportError:
        store["fragment_neighbors"] = None
        print("warning: sentence-transformers missing — fragment neighbors disabled")
        return
    model = SentenceTransformer("all-MiniLM-L6-v2")
    vecs = model.encode(frags, normalize_embeddings=True, show_progress_bar=False)
    sims = vecs @ vecs.T
    np.fill_diagonal(sims, -1.0)
    idx = np.argsort(-sims, axis=1)[:, :cap]
    store["fragment_neighbors"] = idx.tolist()
    print(f"fragment neighbors: {len(frags)} x top-{cap}")

def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("corpus", nargs="?", default="/tmp/loom-corpus", help="corpus dir of .txt files")
    ap.add_argument("--store-dir", default=DEFAULT_STORE, help="bundle dir (templates, entities/, claims.txt, connectors.txt)")
    ap.add_argument("--case", choices=["lower", "preserve"], default="lower",
                    help="lower (music corpus convention) or preserve (novels keep capitals)")
    ap.add_argument("--filter", default="", help="comma keywords: keep only sentences containing any (empty = keep all)")
    args = ap.parse_args()

    store_dir = os.path.abspath(args.store_dir)
    os.makedirs(store_dir, exist_ok=True)
    store = {
        "templates": load_lines(os.path.join(store_dir, "templates.txt")),
        "pools": {},
        "connectors": load_lines(os.path.join(store_dir, "connectors.txt")) or DEFAULT_CONNECTORS,
    }
    # pools are whatever entity files the bundle declares — no domain hardcode
    for f in sorted(glob.glob(os.path.join(store_dir, "entities", "*.txt"))):
        name = os.path.splitext(os.path.basename(f))[0]
        store["pools"][name] = load_lines(f)
    # template-driven defaults: every {{slot}} needs a pool
    slots = set(SLOT.findall("\n".join(store["templates"])))
    for slot in slots:
        if slot not in store["pools"]:
            store["pools"][slot] = ["<num>"] * 40 if slot == "year" else []
    store["pools"]["claim"] = load_lines(os.path.join(store_dir, "claims.txt"))
    store["pools"]["casing"] = sorted(build_casing(store["pools"]))

    filter_kw = None
    if args.filter:
        kws = [k for k in args.filter.split(",") if k]
        filter_kw = re.compile(r"\b(" + "|".join(re.escape(k) for k in kws) + r")\b")
    frags = extract_fragments(args.corpus, case=args.case, filter_kw=filter_kw)
    store["pools"]["fragment"] = (case_fragments(frags, set(store["pools"]["casing"]))
                                  if args.case == "lower" else frags)
    add_fragment_neighbors(store)

    out = os.path.join(store_dir, "store.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(store, fh, indent=1)
    n = {k: len(v) for k, v in store["pools"].items() if k != "fragment" and k != "casing"}
    print("store written:", os.path.abspath(out))
    print("pools:", n)
    print("fragments:", len(store["pools"]["fragment"]))
    print("templates:", len(store["templates"]))

if __name__ == "__main__":
    main()
