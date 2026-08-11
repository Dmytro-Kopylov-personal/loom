#!/usr/bin/env python3
"""Build store/store.json from templates + entity lists + claims + corpus.

v2 (2026-08-11): adds embedding-based fragment neighbor graph (for coherent
stitching) and a proper-noun casing dictionary (for believable fragments).
"""
import glob, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
STORE_DIR = os.path.join(HERE, "..", "store")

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

def load_lines(path):
    with open(path, encoding="utf-8") as fh:
        return [l.strip() for l in fh if l.strip()]

def extract_fragments(corpus_dir, cap=5000, min_tokens=8, max_tokens=30):
    """Music-related sentences from the corpus, lowercase, deduped, capped.

    Execution amendment (2026-08-11): the music keyword filter on ARTICLES
    is too loose — sentences drift to any topic (war, theology, games).
    Require a music keyword per SENTENCE so fragments stay on-topic.
    """
    seen, frags = set(), []
    for p in glob.glob(os.path.join(corpus_dir, "*.txt")):
        text = open(p, encoding="utf-8", errors="ignore").read()
        for s in re.split(r"[.!?]\s+", text):
            # drop wikitext number artifacts (@,@ = comma, @.@ = decimal point)
            s = " ".join(s.replace("@,@", " ").replace("@.@", " ").split()).lower()
            s = s.rstrip(".,;:!?\"'")   # clean terminator; spice re-adds at assembly
            n = len(s.split())
            if min_tokens <= n <= max_tokens and KW.search(s) and s not in seen:
                seen.add(s)
                frags.append(s)
                if len(frags) >= cap:
                    return frags
    return frags

# common English words that collide with band names ("the who", "the four
# tops") — never capitalize these globally
AMBIGUOUS = {"the", "and", "of", "in", "on", "at", "a", "an", "to", "for",
             "with", "by", "from", "as", "was", "were", "their", "his", "her",
             "who", "what", "when", "where", "why", "how", "this", "that",
             "these", "those", "there", "police", "cure", "doors", "kinks",
             "zombies", "animals", "queen", "four", "tops", "sex", "five",
             "jackson", "beach", "boys", "talk", "eagles", "stones", "clash",
             "smiths", "verve", "pixies", "bee", "gees", "ramones", "supremes",
             "temptations", "byrds", "blur", "oasis", "revival"}

def build_casing(pools):
    """Proper-noun dictionary: city/country tokens, extras, safe band tokens.

    v2 fix: band names that collide with common words (the who, the four
    tops) are excluded — they caused 'warrior Who' / 'up to Four players'.
    """
    words = set(EXTRA_CASING)
    for k in ("city", "country"):          # unambiguous proper nouns
        for v in pools.get(k, []):
            words.update(w for w in v.split())
    for v in pools.get("band", []):        # only unambiguous band tokens
        for w in v.split():
            if w not in AMBIGUOUS:
                words.add(w)
    words -= AMBIGUOUS
    return words

def case_fragments(frags, casing):
    """Title-case known proper nouns inside fragments (corpus is all-lowercase)."""
    out = []
    for f in frags:
        toks = [w.title() if w in casing else w for w in f.split()]
        out.append(" ".join(toks))
    return out

def add_fragment_neighbors(store, cap=24):
    """Embed fragments (all-MiniLM), keep top-N neighbor indices per fragment.

    Assembly picks an anchor fragment, then stitches from its neighbors —
    pages stay topically tight instead of random sentence salad.
    """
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
    corpus_dir = sys.argv[1] if len(sys.argv) > 1 else "/tmp/loom-corpus"
    store = {
        "templates": load_lines(os.path.join(STORE_DIR, "templates.txt")),
        "pools": {},
        "connectors": ["in an interview,", "according to the band,",
                       "the record was later described as",
                       "critics noted that"],
    }
    for name in ["band", "album", "city", "country", "genre", "producer",
                 "studio", "critic", "influence", "venue"]:
        store["pools"][name] = load_lines(os.path.join(STORE_DIR, "entities", name + ".txt"))
    store["pools"]["year"] = ["<num>"] * 40
    store["pools"]["claim"] = load_lines(os.path.join(STORE_DIR, "claims.txt"))
    frags = extract_fragments(corpus_dir)
    store["pools"]["casing"] = sorted(build_casing(store["pools"]))
    store["pools"]["fragment"] = case_fragments(frags, set(store["pools"]["casing"]))
    add_fragment_neighbors(store)
    out = os.path.join(STORE_DIR, "store.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(store, fh, indent=1)
    n = {k: len(v) for k, v in store["pools"].items() if k != "fragment"}
    print("store written:", os.path.abspath(out))
    print("pools:", n)
    print("fragments:", len(store["pools"]["fragment"]))
    print("templates:", len(store["templates"]))

if __name__ == "__main__":
    main()
