"""Tests for build_store hygiene, batch seed determinism, G3 alignment, and graph walkers."""
import json, os, random, subprocess, sys, tempfile

sys.path.insert(0, os.path.dirname(__file__))
from assemble import _attach_connector, assemble, fill_slots, load_store, select_anchor
from build_store import build_casing, clean_gutenberg_text, load_manifest, split_sentences
from domain_graph import parse_graph
from graph_walk import lead_sentence, pick_anchor
from loom_metrics import lead_body_coherence, pairwise_similarity
from spice import polish_piece


def test_split_sentences_preserves_abbreviations():
    text = "Mr. Darcy spoke to Mrs. Bennet at St. James. Dr. Smith arrived later!"
    sents = split_sentences(text)
    assert len(sents) == 2
    assert sents[0] == "Mr. Darcy spoke to Mrs. Bennet at St. James."
    assert sents[1] == "Dr. Smith arrived later!"


def test_clean_gutenberg_strips_boilerplate_and_illustrations():
    raw = (
        "The Project Gutenberg eBook of Sample\n"
        "*** START OF THE PROJECT GUTENBERG EBOOK SAMPLE ***\n\n"
        "CHAPTER I.\n\n"
        "[Illustration: A grand ballroom]\n\n"
        "Mr. Darcy walked into the _grand_ room and greeted Elizabeth.\n\n"
        "*** END OF THE PROJECT GUTENBERG EBOOK SAMPLE ***\n"
        "End of Project Gutenberg license text."
    )
    cleaned = clean_gutenberg_text(raw)
    assert "Project Gutenberg" not in cleaned
    assert "Illustration" not in cleaned
    assert "CHAPTER I" not in cleaned
    assert "_grand_" not in cleaned
    assert "Mr. Darcy walked into the grand room and greeted Elizabeth." in cleaned


def test_build_casing_isolated_per_bundle():
    pools = {"character": ["Elizabeth Bennet", "Mr. Darcy"], "place": ["Pemberley"]}
    casing = build_casing(pools, proper_pools=("character", "place"), extra_casing=())
    assert "elizabeth" in casing
    assert "darcy" in casing
    assert "pemberley" in casing
    assert "beyonce" not in casing
    assert "kanye" not in casing


def test_manifest_loader():
    root = os.path.join(os.path.dirname(__file__), "..")
    m_austen = load_manifest(os.path.join(root, "bundles", "austen"))
    assert m_austen["name"] == "austen"
    assert m_austen["case"] == "preserve"
    assert m_austen["proper_pools"] == ["character", "place"]
    assert m_austen["quality"]["dup_max"] == 0.01


def test_spice_curly_quotes():
    assert polish_piece("“it is a truth universally acknowledged”") == "“It is a truth universally acknowledged”."
    assert polish_piece("“what a surprise!”") == "“What a surprise!”"
    assert not polish_piece("“what a surprise!”").endswith("!”.”")


def test_connector_preserves_pronoun_I_and_punctuated_names():
    casing = {"elizabeth", "darcy"}
    assert _attach_connector("later that day,", "I walked to town", casing) == "later that day, I walked to town"
    assert _attach_connector("later that day,", "Elizabeth, smiling, agreed", casing) == "later that day, Elizabeth, smiling, agreed"
    assert _attach_connector("later that day,", "Darcy's estate was quiet", casing) == "later that day, Darcy's estate was quiet"
    assert _attach_connector("later that day,", "“He left at dawn", casing) == "later that day, “he left at dawn"


def test_fill_slots_no_duplicate_same_slot():
    pools = {"city": ["london", "manchester"]}
    for seed in range(20):
        out = fill_slots("{{city}} and {{city}}", pools, random.Random(seed), proper=False)
        a, b = out.split(" and ")
        assert a != b


def test_cli_batch_seed_determinism():
    script = os.path.join(os.path.dirname(__file__), "assemble.py")
    store_path = os.path.join(os.path.dirname(__file__), "..", "bundles", "austen", "store.json")
    with tempfile.TemporaryDirectory() as d:
        batch_dir = os.path.join(d, "batch")
        single_dir = os.path.join(d, "single")
        subprocess.run(
            [sys.executable, script, "--store", store_path, "--pages", "3", "--seed", "7", "--out", batch_dir],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            [sys.executable, script, "--store", store_path, "--pages", "1", "--seed", "8", "--out", single_dir],
            check=True,
            capture_output=True,
        )
        with open(os.path.join(batch_dir, "page-00008.txt"), encoding="utf-8") as f1, \
             open(os.path.join(single_dir, "page-00008.txt"), encoding="utf-8") as f2:
            assert f1.read() == f2.read()


def test_select_anchor_aligns_lead_to_body():
    store = {
        "templates": ["{{band}} released {{album}}."],
        "pools": {
            "band": ["radiohead"],
            "album": ["ok computer"],
            "fragment": [
                "guitar hero players unlock bonus songs by scoring combos in career mode",
                "the treaty signed in vienna reshaped European borders in the nineteenth century",
                "radiohead recorded ok computer in a historic mansion near bath with nigel godrich",
                "baseball pitchers rely on grip pressure and arm angle to throw a slider",
            ],
        },
        "fragment_neighbors": [[1, 2, 3], [0, 2, 3], [0, 1, 3], [0, 1, 2]],
        "connectors": ["in an interview,"],
    }
    pick = select_anchor(store, "Radiohead released Ok Computer.", random.Random(0), extra_terms=["radiohead", "ok computer"])
    assert pick == 2


def test_domain_graph_deduplicates_nodes():
    raw = json.dumps({
        "bands": [
            {"name": "Velvet Static", "city": "Bristol", "genre": "shoegaze",
             "albums": [{"name": "Fog", "year": 1994, "producer": "Ada Voss"}]},
            {"name": "Glass Harbor", "city": "bristol", "genre": "Shoegaze",
             "albums": [{"name": "Tide", "year": 1996, "producer": "ada voss"}]},
        ]
    })
    g = parse_graph(raw)
    cities = [n for n in g["nodes"] if n["type"] == "city"]
    producers = [n for n in g["nodes"] if n["type"] == "producer"]
    assert len(cities) == 1
    assert len(producers) == 1


def test_graph_walk_degree_selection_and_non_mutating_adj():
    g = {
        "nodes": [
            {"id": "n0", "type": "hub", "name": "alpha"},
            {"id": "n1", "type": "leaf", "name": "b1"},
            {"id": "n2", "type": "leaf", "name": "b2"},
            {"id": "n3", "type": "leaf", "name": "b3"},
        ],
        "edges": [
            {"from": "n0", "rel": "founded", "to": "n1"},
            {"from": "n0", "rel": "founded", "to": "n2"},
            {"from": "n0", "rel": "founded", "to": "n3"},
        ],
    }
    # Both types have 3 incident edges; leaf has 3 nodes vs hub 1 node — ensure pick_anchor works
    # and when hub has more total edges (add self/extra edge), hub wins over larger leaf pool.
    g["edges"].append({"from": "n0", "rel": "located_in", "to": "n0"})
    atype, _ = pick_anchor(g)
    assert atype == "hub"

    adj = {"n0": [("founded", "n1"), ("founded", "n2"), ("founded", "n3")]}
    orig = list(adj["n0"])
    nodes = {n["id"]: n for n in g["nodes"]}
    sent, terms = lead_sentence(g["nodes"][0], adj, nodes, random.Random(5))
    assert adj["n0"] == orig  # must not mutate caller's adjacency list
    assert " and " in sent
    assert "alpha" in terms


def test_metrics_edge_cases_and_coherence():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "page-00000.txt")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("Radiohead released Ok Computer. Radiohead toured Europe after recording Ok Computer.\n")
        assert pairwise_similarity(os.path.join(d, "page-*.txt")) == 0.0
        coh = lead_body_coherence(os.path.join(d, "page-*.txt"))
        assert coh["pages"] == 1
        assert coh["hit_rate"] == 1.0
        assert coh["mean_overlap"] > 0.5
