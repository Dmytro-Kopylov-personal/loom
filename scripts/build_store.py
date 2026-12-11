#!/usr/bin/env python3
"""Compile a bundle directory + corpus into store.json.

A bundle directory holds:
  manifest.yaml  optional metadata (case, filter, proper_pools, extra_casing, strip_gutenberg)
  templates.txt  sentence templates with {{slot}} placeholders
  entities/      one .txt file per slot type (band.txt, character.txt, ...)
  claims.txt     optional false-claim pool
  connectors.txt optional phrase connectors (defaults to music connectors)

Generic across domains: pools are discovered from entities/*.txt and casing
metadata comes from manifest.yaml (never hardcoded across bundles).

Usage:
  python scripts/build_store.py /tmp/loom-corpus --filter music           # music
  python scripts/build_store.py bundles/austen/corpus \\
      --store-dir bundles/austen --case preserve                          # novel
"""
import argparse, glob, json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_STORE = os.path.join(HERE, "..", "store")
SLOT = re.compile(r"\{\{(\w+)\}\}")

# music-domain keywords used when --filter music is given (per-SENTENCE filter)
KW = re.compile(r"\b(album|band|song|single|music|record|released|recorded|"
                r"singer|songwriter|studio|track|concert|tour|vocal|"
                r"guitar|drum|bass|lyrics|chart|label|cd|vinyl|perform|"
                r"artist|hit|debut|melody|chorus|verse|rhythm|audience|"
                r"performance|fame|number one|producer|sessions?|gig)\b", re.I)

# Default proper-noun pool names (overridable via manifest.yaml `proper_pools`)
DEFAULT_PROPER_POOLS = ("character", "place", "band", "city", "country")

# Common English words that collide with proper-noun pool entries — never
# capitalize these globally (the "the who" / "the four tops" lesson).
AMBIGUOUS = {"the", "and", "of", "in", "on", "at", "a", "an", "to", "for",
             "with", "by", "from", "as", "was", "were", "their", "his", "her",
             "who", "what", "when", "where", "why", "how", "this", "that",
             "these", "those", "there", "police", "cure", "doors", "kinks",
             "zombies", "animals", "queen", "four", "tops", "sex", "five",
             "jackson", "beach", "boys", "talk", "eagles", "stones", "clash",
             "smiths", "verve", "pixies", "bee", "gees", "ramones", "supremes",
             "temptations", "byrds", "blur", "oasis", "revival", "new", "page",
             "stone", "led", "states", "plant", "massive", "mode", "attack",
             "rolling", "roses"}

DEFAULT_CONNECTORS = ["in an interview,", "according to the band,",
                      "the record was later described as", "critics noted that"]

# Abbreviations whose trailing period must NOT terminate a sentence split.
_ABBREV = re.compile(
    r"\b(Mr|Mrs|Ms|Miss|Dr|St|Capt|Col|Gen|Lt|Prof|Rev|Hon|Sr|Jr|No|Vol|Ch|Fig|etc|vs|e\.g|i\.e)\.",
    re.I,
)
_INITIAL = re.compile(r"\b([A-Z])\.(?=\s+[A-Z])")
_SENT_SPLIT = re.compile(r"(?<=[.!?])(?:[\"”’'\)\]]+)?\s+")
_GUTENBERG_START = re.compile(r"\*\*\*\s*START OF (?:THE|THIS) PROJECT GUTENBERG.*?\*\*\*", re.I)
_GUTENBERG_END = re.compile(r"\*\*\*\s*END OF (?:THE|THIS) PROJECT GUTENBERG.*?\*\*\*", re.I)
_ILLUSTRATION = re.compile(r"\[Illustration[^\]]*\]", re.I | re.S)
_CHAPTER_HEADING = re.compile(r"^(?:CHAPTER|BOOK|VOLUME|PART|LETTER|EPILOGUE|PREFACE|CONTENTS|ETYMOLOGY|EXTRACTS)\b", re.I)


def load_manifest(store_dir):
    """Parse a lightweight YAML-subset manifest.yaml (zero external deps)."""
    path = os.path.join(store_dir, "manifest.yaml")
    if not os.path.exists(path):
        return {}
    out = {}
    section = None
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.split("#", 1)[0].rstrip()
            if not line.strip():
                continue
            indent = len(line) - len(line.lstrip())
            stripped = line.strip()
            if ":" not in stripped:
                continue
            k, v = stripped.split(":", 1)
            k, v = k.strip(), v.strip()
            if indent == 0:
                if v == "":
                    out[k] = {}
                    section = k
                else:
                    section = None
                    out[k] = _parse_yaml_scalar(v)
            elif section is not None:
                out[section][k] = _parse_yaml_scalar(v)
    return out


def _parse_yaml_scalar(v):
    if v.startswith("[") and v.endswith("]"):
        inner = v[1:-1].strip()
        if not inner:
            return []
        return [item.strip().strip("\"'") for item in inner.split(",") if item.strip()]
    if v.lower() in ("true", "yes"):
        return True
    if v.lower() in ("false", "no"):
        return False
    if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
        return v[1:-1]
    try:
        return int(v)
    except ValueError:
        pass
    try:
        return float(v)
    except ValueError:
        return v


def load_lines(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [l.strip() for l in fh if l.strip()]


def clean_gutenberg_text(text):
    """Strip Project Gutenberg boilerplate, illustrations, TOC/chapter headers, and _italics_."""
    m_start = _GUTENBERG_START.search(text)
    if m_start:
        text = text[m_start.end():]
    m_end = _GUTENBERG_END.search(text)
    if m_end:
        text = text[:m_end.start()]
    text = _ILLUSTRATION.sub(" ", text)
    # Strip markdown/Gutenberg _italic_ wrappers (including multi-line italics)
    text = re.sub(r"_([^_]+)_", r"\1", text)
    # Drop front-matter/chapter/TOC paragraphs (short lines, all-caps headings, Gutenberg credits)
    kept_paras = []
    for para in re.split(r"\n\s*\n", text):
        p = " ".join(para.split())
        if not p:
            continue
        if _CHAPTER_HEADING.match(p) and len(p.split()) < 20:
            continue
        if p.isupper() and len(p.split()) < 25:
            continue
        low = p.lower().replace("’", "'")
        if any(tok in low for tok in ("project gutenberg", "george allen", "ruskin house",
                                      "charing cross", "transcriber's note", "table of contents",
                                      "list of illustrations", "preface.", "with a preface by",
                                      "illustrations by", "produced by")):
            continue
        # Drop TOC-style blocks with many chapter/page numbers
        if low.count("chapter ") >= 2:
            continue
        kept_paras.append(p)
    return "\n\n".join(kept_paras)


def split_sentences(text):
    """Abbreviation-aware sentence splitter (protects Mr., Mrs., Dr., St., initials)."""
    sentinel = "\uE000"
    protected = _ABBREV.sub(lambda m: m.group(1) + sentinel, text)
    protected = _INITIAL.sub(lambda m: m.group(1) + sentinel, protected)
    raw_sents = _SENT_SPLIT.split(protected)
    return [s.replace(sentinel, ".") for s in raw_sents if s.strip()]


def extract_fragments(corpus_dir, cap=5000, min_tokens=8, max_tokens=30,
                      case="lower", filter_kw=None, strip_gutenberg=True):
    """Sentences from the corpus, deduped, capped, deterministic across platforms.

    case=preserve keeps native capitalization (novels); filter_kw is an optional
    per-sentence keyword regex.
    """
    seen, frags = set(), []
    for p in sorted(glob.glob(os.path.join(corpus_dir, "*.txt"))):
        with open(p, encoding="utf-8", errors="ignore") as fh:
            text = fh.read()
        if strip_gutenberg and ("project gutenberg" in text[:8000].lower()
                                or "[illustration" in text[:40000].lower()):
            text = clean_gutenberg_text(text)
        for s in split_sentences(text):
            # drop wikitext number artifacts (@,@ = comma, @.@ = decimal point)
            s = " ".join(s.replace("@,@", " ").replace("@.@", " ").split())
            if "[illustration" in s.lower() or "project gutenberg" in s.lower():
                continue
            if case == "lower":
                s = s.lower()
            s = s.rstrip(".,;:!?\"'”’")  # clean terminator; spice re-adds at assembly
            n = len(s.split())
            if min_tokens <= n <= max_tokens and s not in seen:
                if filter_kw and not filter_kw.search(s):
                    continue
                seen.add(s)
                frags.append(s)
                if len(frags) >= cap:
                    return frags
    return frags


def build_casing(pools, proper_pools=DEFAULT_PROPER_POOLS, extra_casing=()):
    """Proper-noun dictionary derived ONLY from this bundle's proper pools + manifest extras."""
    words = {w.lower() for w in extra_casing if w}
    for k in proper_pools:
        for v in pools.get(k, []):
            for w in v.split():
                clean = w.strip(".,;:!?\"'()“”‘’").lower()
                if clean:
                    words.add(clean)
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
    if not frags:
        store["fragment_neighbors"] = []
        return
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
    k = min(cap, max(0, len(frags) - 1))
    idx = np.argsort(-sims, axis=1)[:, :k]
    store["fragment_neighbors"] = idx.tolist()
    print(f"fragment neighbors: {len(frags)} x top-{k}")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("corpus", nargs="?", default="/tmp/loom-corpus", help="corpus dir of .txt files")
    ap.add_argument("--store-dir", default=DEFAULT_STORE, help="bundle dir (manifest.yaml, templates, entities/, claims.txt, connectors.txt)")
    ap.add_argument("--case", choices=["lower", "preserve"], default="",
                    help="lower (music corpus convention) or preserve (novels keep capitals); defaults to manifest or lower")
    ap.add_argument("--filter", default="", help="comma keywords or 'music' preset: keep only sentences containing any (defaults to manifest)")
    args = ap.parse_args()

    store_dir = os.path.abspath(args.store_dir)
    os.makedirs(store_dir, exist_ok=True)
    manifest = load_manifest(store_dir)
    case = args.case or manifest.get("case", "lower")
    proper_pools = tuple(manifest.get("proper_pools") or DEFAULT_PROPER_POOLS)
    extra_casing = manifest.get("extra_casing") or []
    strip_gutenberg = bool(manifest.get("strip_gutenberg", True))

    store = {
        "manifest": manifest,
        "proper_pools": list(proper_pools),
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
    store["pools"]["casing"] = sorted(build_casing(store["pools"], proper_pools, extra_casing))

    filter_kw = None
    flt = args.filter or manifest.get("filter", "")
    if flt == "music":
        filter_kw = KW
    elif isinstance(flt, list) and flt:
        filter_kw = re.compile(r"\b(" + "|".join(re.escape(k) for k in flt) + r")\b", re.I)
    elif isinstance(flt, str) and flt:
        kws = [k.strip() for k in flt.split(",") if k.strip()]
        if kws:
            filter_kw = re.compile(r"\b(" + "|".join(re.escape(k) for k in kws) + r")\b", re.I)

    frags = extract_fragments(args.corpus, case=case, filter_kw=filter_kw,
                              strip_gutenberg=strip_gutenberg)
    store["pools"]["fragment"] = (case_fragments(frags, set(store["pools"]["casing"]))
                                  if case == "lower" else frags)
    add_fragment_neighbors(store)

    out = os.path.join(store_dir, "store.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(store, fh, indent=1)
    n = {k: len(v) for k, v in store["pools"].items() if k not in ("fragment", "casing")}
    print("store written:", os.path.abspath(out))
    print("pools:", n)
    print("fragments:", len(store["pools"]["fragment"]))
    print("templates:", len(store["templates"]))


if __name__ == "__main__":
    main()
