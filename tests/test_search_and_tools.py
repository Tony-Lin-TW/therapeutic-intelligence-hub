import json

from hub import database, tools


def test_search_finds_the_right_scenario(curated):
    top = database.search("HER2-positive residual disease")[0]
    assert top["disease_id"] == "breast-her2"
    assert "residual" in top["title"].lower()


def test_search_survives_odd_input(curated):
    for q in ("", "   ", '"', "AND OR NOT", "a* (b", "≥ 5", "drop table; --"):
        assert isinstance(database.search(q), list)


def test_database_is_rebuilt_when_missing(curated):
    assert not database.DB_PATH.exists()
    con = database.connect()
    assert con.execute("SELECT count(*) FROM scenarios").fetchone()[0] > 700
    con.close()


def test_every_tool_spec_has_a_function_and_returns_json(curated):
    samples = {
        "search_knowledge": {"query": "HFpEF obesity"},
        "list_diseases": {"area": "nephrology"},
        "get_disease": {"disease_id": "sma"},
        "find_scenarios": {"disease_id": "nsclc-met", "marker": "exon 20"},
        "get_drug": {"name": "Osimertinib"},
        "recent_updates": {"days": 3650},
        "chart_data": {"metric": "approvals_by_month"},
    }
    assert {s["name"] for s in tools.TOOL_SPECS} == set(samples)
    for name, args in samples.items():
        out = tools.call(name, args)
        assert "error" not in out, out
        json.dumps(out)


def test_no_match_is_reported_not_replaced(curated):
    out = tools.call("find_scenarios", {"disease_id": "breast-tnbc", "marker": "ESR1"})
    assert out["scenarios"] == []
    assert out["available"]


def test_bad_calls_return_errors(curated):
    assert "error" in tools.call("nope")
    assert "error" in tools.call("get_disease", {"disease_id": "xyz"})
    assert "error" in tools.call("get_drug", {"wrong": 1})
