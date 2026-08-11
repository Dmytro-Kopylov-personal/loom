"""Tests for the polish spice (5 tests)."""
import json, os, random, sys, tempfile

sys.path.insert(0, os.path.dirname(__file__))
from assemble import assemble, load_store
from spice import polish_page, polish_piece, title_case

TINY_STORE = {
    "templates": ["{{band}} released {{album}}."],
    "pools": {
        "band": ["the beatles", "queen"],
        "album": ["a dark album", "the second record"],
        "year": ["<num>"],
        "claim": ["the grammy awards were held in new york city."],
        "fragment": ["the band toured europe that summer",
                     "critics praised the recording",
                     "the album sold well in several countries"],
    },
    "connectors": ["in an interview,"],
}

def make_store(path):
    with open(path, "w") as fh:
        json.dump(TINY_STORE, fh)

def test_title_case():
    assert title_case("the beatles") == "The Beatles"
    assert title_case("new york city") == "New York City"

def test_polish_piece_capitalizes_and_terminates():
    assert polish_piece("in an interview, the song was a hit") == "In an interview, the song was a hit."
    assert polish_piece("already done.") == "Already done."
    assert polish_piece("ok,") == "Ok,"

def test_polish_piece_fixes_spacing():
    assert polish_piece("the record , released later") == "The record, released later."

def test_assemble_polished():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "store.json")
        make_store(p)
        store = load_store(p)
        for seed in range(20):
            page = assemble(store, random.Random(seed), 200)
            assert page[0].isupper(), f"seed {seed}: no leading capital"
            assert page.rstrip().endswith("."), f"seed {seed}: no terminator"
            assert " ," not in page, f"seed {seed}: space before comma"
            assert "@" not in page, f"seed {seed}: wikitext artifact"
            assert "\n\n" in page, f"seed {seed}: no paragraph breaks"
            assert "{{" not in page

def test_assemble_raw_unchanged():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "store.json")
        make_store(p)
        store = load_store(p)
        raw = assemble(store, random.Random(3), 200, raw=True)
        assert raw == raw.lower()
        assert "\n\n" not in raw
        polished = assemble(store, random.Random(3), 200, raw=False)
        assert polished != raw

def test_assemble_no_repeat_real_store():
    """Real store: no fragment appears twice in a page (neighbor sampling)."""
    store = load_store(os.path.join(os.path.dirname(__file__), "..", "store", "store.json"))
    frags = store["pools"]["fragment"]
    from loom_metrics import _norm
    for seed in range(5):
        page = _norm(assemble(store, random.Random(seed), 200))
        for f in frags:
            assert page.count(_norm(f)) <= 1, f"seed {seed}: fragment repeated: {f[:40]}"
