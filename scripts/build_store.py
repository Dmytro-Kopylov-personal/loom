#!/usr/bin/env python3
"""Build store/store.json from templates + entity lists + claims + corpus."""
import glob, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
STORE_DIR = os.path.join(HERE, "..", "store")

def load_lines(path):
    with open(path, encoding="utf-8") as fh:
        return [l.strip() for l in fh if l.strip()]

def extract_fragments(corpus_dir, cap=5000, min_tokens=8, max_tokens=30):
    """Music-related sentences from the corpus, lowercase, deduped, capped.

    Execution amendment (2026-08-11): the music keyword filter on ARTICLES
    is too loose — sentences drift to any topic (war, theology, games).
    Require a music keyword per SENTENCE so fragments stay on-topic.
    """
    kw = re.compile(r"\b(album|band|song|single|music|record|released|recorded|"
                    r"singer|songwriter|studio|track|concert|tour|vocal|"
                    r"guitar|drum|bass|lyrics|chart|label|cd|vinyl|perform|"
                    r"artist|hit|debut|melody|chorus|verse|rhythm|audience|"
                    r"performance|fame|number one|producer|sessions?|gig)\b")
    seen, frags = set(), []
    for p in glob.glob(os.path.join(corpus_dir, "*.txt")):
        text = open(p, encoding="utf-8", errors="ignore").read()
        for s in re.split(r"[.!?]\s+", text):
            # drop wikitext number artifacts (@,@ = comma, @.@ = decimal point)
            s = " ".join(s.replace("@,@", " ").replace("@.@", " ").split()).lower()
            s = s.rstrip(".,;:!?\"'")   # clean terminator; spice re-adds at assembly
            n = len(s.split())
            if min_tokens <= n <= max_tokens and kw.search(s) and s not in seen:
                seen.add(s)
                frags.append(s)
                if len(frags) >= cap:
                    return frags
    return frags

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
    store["pools"]["fragment"] = extract_fragments(corpus_dir)
    out = os.path.join(STORE_DIR, "store.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(store, fh, indent=1)
    n = {k: len(v) for k, v in store["pools"].items()}
    print("store written:", os.path.abspath(out))
    print("pools:", n)
    print("templates:", len(store["templates"]))

if __name__ == "__main__":
    main()
