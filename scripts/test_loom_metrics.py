"""Tests for loom_metrics + assemble determinism (9 tests)."""
import json, os, random, sys, tempfile

sys.path.insert(0, os.path.dirname(__file__))
from assemble import assemble, fill_slots, load_store
from loom_metrics import coverage, pairwise_similarity, shingles, uniqueness

TINY_STORE = {
    "templates": ["{{band}} released {{album}}."],
    "pools": {
        "band": ["the beatles", "queen"],
        "album": ["a dark album", "the second record"],
        "year": ["<num>"],
        "claim": ["the grammy awards were held in new york city."],
        "fragment": ["the band toured europe that summer.",
                     "critics praised the recording.",
                     "the album sold well in several countries."],
    },
    "connectors": ["in an interview,"],
}

def make_store(path):
    with open(path, "w") as fh:
        json.dump(TINY_STORE, fh)

def test_shingles():
    ss = shingles("a b c d e f", 4)
    assert ("a", "b", "c", "d") in ss
    assert ("e", "f") not in ss
    assert len(ss) == 3

def test_uniqueness_identical():
    with tempfile.TemporaryDirectory() as d:
        for i in range(2):
            with open(os.path.join(d, f"page-0000{i}.txt"), "w") as fh:
                fh.write("the same text over and over again.")
        u = uniqueness(os.path.join(d, "page-*.txt"))
        assert u["dup_exact"] == 0.5  # 1 of 2 pages is a duplicate of an earlier one

def test_uniqueness_distinct():
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "page-00000.txt"), "w") as fh:
            fh.write("completely different first page content here.")
        with open(os.path.join(d, "page-00001.txt"), "w") as fh:
            fh.write("another page that shares no words with the first.")
        u = uniqueness(os.path.join(d, "page-*.txt"))
        assert u["dup_exact"] == 0.0

def test_assemble_deterministic():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "store.json")
        make_store(p)
        store = load_store(p)
        a = assemble(store, random.Random(7), 200)
        b = assemble(store, random.Random(7), 200)
        assert a == b

def test_assemble_budget():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "store.json")
        make_store(p)
        store = load_store(p)
        for seed in range(10):
            page = assemble(store, random.Random(seed), 200)
            n = len(page.split())
            assert 170 <= n <= 230, f"seed {seed}: {n} tokens"

def test_assemble_slots():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "store.json")
        make_store(p)
        store = load_store(p)
        for seed in range(10):
            page = assemble(store, random.Random(seed), 200)
            assert "{{" not in page

def test_store_loads():
    store = load_store(os.path.join(os.path.dirname(__file__), "..", "store", "store.json"))
    for pool in ["band", "album", "city", "country", "genre", "producer",
                 "studio", "critic", "influence", "venue", "year", "claim", "fragment"]:
        assert len(store["pools"][pool]) > 0, pool
    assert len(store["templates"]) > 0

def test_coverage_synthetic():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "store.json")
        make_store(p)
        with open(os.path.join(d, "page-00000.txt"), "w") as fh:
            fh.write("the beatles released a dark album. the band toured europe that summer.")
        with open(os.path.join(d, "page-00001.txt"), "w") as fh:
            fh.write("queen released the second record. critics praised the recording.")
        c = coverage(p, os.path.join(d, "page-*.txt"))
        assert c["band"] == 1.0
        assert c["album"] == 1.0

def test_pairwise_similarity_identical():
    with tempfile.TemporaryDirectory() as d:
        for i in range(4):
            with open(os.path.join(d, f"page-0000{i}.txt"), "w") as fh:
                fh.write("the same text over and over again, nothing else at all.")
        s = pairwise_similarity(os.path.join(d, "page-*.txt"), pairs=10, sample=4)
        assert s > 0.99

def test_pairwise_similarity_distinct():
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "page-00000.txt"), "w") as fh:
            fh.write("completely different first page content here.")
        with open(os.path.join(d, "page-00001.txt"), "w") as fh:
            fh.write("another page that shares no words with the first.")
        s = pairwise_similarity(os.path.join(d, "page-*.txt"), pairs=10, sample=2)
        assert s == 0.0
