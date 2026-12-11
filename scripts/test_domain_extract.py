"""Tests for domain_extract.py — pure functions only, no LLM needed (10 tests)."""
import json, os, sys, tempfile

sys.path.insert(0, os.path.dirname(__file__))
from domain_extract import (build_extract_prompt, build_schema_prompt,
                            filter_relations, graph_to_loom, load_resume_state,
                            merge_graph, normalize_name, parse_json_block,
                            run_offline, validate_graph)

def test_normalize_name():
    assert normalize_name("  The   Beatles ") == "the beatles"
    assert normalize_name("") == ""

def test_parse_json_block_lenient():
    text = 'Sure! Here is the JSON:\n{"a": 1}\nHope that helps.'
    assert parse_json_block(text) == {"a": 1}

def test_parse_json_block_fenced():
    text = '```json\n{"node_types": ["band"]}\n```'
    assert parse_json_block(text) == {"node_types": ["band"]}

def test_parse_json_block_trailing_garbage():
    text = '{"a": {"b": 2}} potential potential potential potential'
    assert parse_json_block(text) == {"a": {"b": 2}}

def test_parse_json_block_missing():
    import pytest
    with pytest.raises(ValueError):
        parse_json_block("no json here")

def test_merge_graph_dedup():
    b1 = {"entities": [{"type": "band", "name": "the beatles"}],
          "relations": [{"from": "the beatles", "rel": "released", "to": "revolver"}]}
    b2 = {"entities": [{"type": "band", "name": "the beatles"},
                       {"type": "album", "name": "revolver"}],
          "relations": [{"from": "the beatles", "rel": "released", "to": "revolver"}]}
    g = merge_graph([b1, b2])
    assert g["entities"] == [{"type": "band", "name": "the beatles"},
                             {"type": "album", "name": "revolver"}]
    assert len(g["edges"]) == 1
    assert g["stubs"] == 0

def test_merge_graph_stubs():
    b = {"entities": [{"type": "band", "name": "the beatles"}],
         "relations": [{"from": "the beatles", "rel": "formed_in", "to": "liverpool"}]}
    g = merge_graph([b])
    assert g["stubs"] == 1
    assert {"type": "unknown", "name": "liverpool"} in g["entities"]

def test_merge_normalizes_names():
    b1 = {"entities": [{"type": "city", "name": "Liverpool"}], "relations": []}
    b2 = {"entities": [{"type": "city", "name": "  liverpool "}], "relations": []}
    g = merge_graph([b1, b2])
    assert len(g["entities"]) == 1
    assert g["entities"][0]["name"] == "liverpool"

def test_graph_to_loom_resolves():
    g = {"entities": [{"type": "band", "name": "the beatles"},
                      {"type": "album", "name": "revolver"}],
         "edges": [{"from": "the beatles", "rel": "released", "to": "revolver"}],
         "stubs": 0}
    loom = graph_to_loom(g)
    assert len(loom["nodes"]) == 2
    assert len(loom["edges"]) == 1
    e = loom["edges"][0]
    assert loom["nodes"][0]["id"] in (e["from"], e["to"])

def test_validate_graph_reports():
    schema = {"node_types": ["band", "album"], "relation_types": [{"rel": "released", "from": "band", "to": "album"}]}
    loom = {"nodes": [{"id": "n0", "type": "band", "name": "x"}], "edges": [{"from": "n0", "rel": "went_on", "to": "n0"}]}
    reps = validate_graph(loom, schema)
    assert any("absent" in r for r in reps)
    assert any("not in schema" in r for r in reps)

def test_prompts_include_inputs():
    sp = build_schema_prompt(["doc one content"])
    assert "doc one content" in sp
    schema = {"node_types": ["band"], "relation_types": [{"rel": "released", "from": "band", "to": "album"}]}
    ep = build_extract_prompt(schema, ["doc two content"])
    assert "doc two content" in ep
    assert '"band"' in ep

def test_offline_replay():
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "resp.jsonl")
        with open(path, "w") as fh:
            fh.write('{"entities": [{"type": "band", "name": "the beatles"}], "relations": []}\n')
            fh.write('{"entities": [{"type": "album", "name": "revolver"}], "relations": [{"from": "the beatles", "rel": "released", "to": "revolver"}]}\n')
        batches = run_offline(path)
        g = merge_graph(batches)
        assert len(g["entities"]) == 2
        assert len(g["edges"]) == 1

def test_filter_relations_signature():
    schema = {"node_types": ["artist", "album", "song"],
              "relation_types": [{"rel": "released", "from": "artist", "to": "album"},
                                 {"rel": "performed_by", "from": "song", "to": "artist"}]}
    ents = [{"type": "artist", "name": "mariah carey"},
            {"type": "album", "name": "daydream"},
            {"type": "song", "name": "fantasy"}]
    rels = [{"from": "mariah carey", "rel": "released", "to": "daydream"},   # ok
            {"from": "mariah carey", "rel": "performed_by", "to": "daydream"},  # artist→album wrong for performed_by
            {"from": "fantasy", "rel": "performed_by", "to": "mariah carey"},   # ok
            {"from": "mariah carey", "rel": "released", "to": "mystery entity"}]  # unknown target -> kept (stub)
    kept, dropped = filter_relations(rels, ents, schema)
    assert dropped == 1
    assert len(kept) == 3

def test_graph_to_loom_disambiguates_same_name_using_schema():
    schema = {"node_types": ["band", "album"],
              "relation_types": [{"rel": "released", "from": "band", "to": "album"}]}
    g = {"entities": [{"type": "album", "name": "blur"},
                      {"type": "band", "name": "blur"}],
         "edges": [{"from": "blur", "rel": "released", "to": "blur"}],
         "stubs": 0}
    loom = graph_to_loom(g, schema=schema)
    by_id = {n["id"]: n["type"] for n in loom["nodes"]}
    e = loom["edges"][0]
    assert by_id[e["from"]] == "band"
    assert by_id[e["to"]] == "album"

def test_load_resume_state_preserves_batches_and_tuple_keys():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "work.jsonl")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({
                "_docs": ["a.txt", "b.txt"],
                "entities": [{"type": "band", "name": "blur"}],
                "relations": [],
            }) + "\n")
        batches, seen = load_resume_state(p)
        assert ("a.txt", "b.txt") in seen
        assert len(batches) == 1
        assert batches[0]["entities"][0]["name"] == "blur"

def test_build_schema_prompt_uses_all_sampled_docs():
    prompt = build_schema_prompt(["doc1", "doc2", "doc3", "doc4", "doc5"])
    assert "doc5" in prompt
