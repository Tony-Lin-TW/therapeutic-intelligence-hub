"""Functions an LLM or agent can call. Plain Python in, JSON-ready data out.

Every answer carries its sources and review status, so a model can cite them and say when content is unreviewed.
TOOL_SPECS follows the JSON Schema format used by the Anthropic API; see docs/AGENTS.md for OpenAI-style use.
"""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

from . import database, links, store

NOTICE = "Educational reference, not medical advice. Content marked 'draft' has not been signed off by a clinician. Confirm with the current guideline and product label."


def search_knowledge(query: str, area: str | None = None, limit: int = 8) -> dict:
    hits = database.search(query, area=area, limit=min(max(limit, 1), 25))
    keep = ("id", "kind", "disease_id", "title", "body", "sources", "status")
    return {"results": [{k: h[k] for k in keep} for h in hits], "notice": NOTICE}


def list_diseases(area: str | None = None) -> dict:
    rows = [d for d in store.diseases().values() if area in (None, d["area"])]
    return {"diseases": [{"id": d["id"], "name": d["name"], "area": d["area"], "group": d["group"]} for d in rows]}


def get_disease(disease_id: str) -> dict:
    d = store.diseases().get(disease_id)
    if not d:
        return {"error": f"Unknown disease id '{disease_id}'. Call list_diseases to see valid ids."}
    keep = ("id", "name", "area", "group", "also_known_as", "overview", "workup", "where_guidelines_differ", "review")
    out = {k: d[k] for k in keep}
    out["scenarios"] = [{**s, "sources": database.scenario_sources(d, s)} for s in d["scenarios"]]
    out["guidelines"] = [{**g, "portal": (store.society_for(g["society"]) or {}).get("url")} for g in d["guidelines"]]
    out["recent_approvals"] = [a for a in store.approvals() if a["disease"] == disease_id]
    out["notice"] = NOTICE
    return out


def find_scenarios(disease_id: str, stage: str | None = None, line: str | None = None, marker: str | None = None) -> dict:
    """Filter a disease's scenarios. Returns nothing, rather than a near miss, when no scenario fits."""
    full = get_disease(disease_id)
    if "error" in full:
        return full

    def fits(s: dict) -> bool:
        blob = f"{s['population']} {' '.join(s['first_choice'])} {s['key_point']}".lower()
        return (not stage or stage.lower() in s["stage"].lower()) and (not line or line.lower() in s["line"].lower()) and (not marker or marker.lower() in blob)

    hits = [s for s in full["scenarios"] if fits(s)]
    out = {"disease": full["name"], "review": full["review"], "scenarios": hits, "notice": NOTICE}
    if not hits:
        out["available"] = [{"stage": s["stage"], "line": s["line"], "population": s["population"]} for s in full["scenarios"]]
    return out


def get_drug(name: str) -> dict:
    d = store.drug_by_name(name)
    if not d:
        return {"error": f"'{name}' is not in the drug list. Try search_knowledge."}
    label = store.synced("drug_labels").get("labels", {}).get(d["name"]) or {}
    used = store.drug_usage().get(d["name"], [])
    return {
        **d,
        "type": store.modality_label(d["modality"]),
        "used_in": [{"id": i, "name": store.diseases()[i]["name"]} for i in used],
        "approvals": [a for a in store.approvals() if d["name"].lower() in a["generic"].lower()],
        "us_label": label or {"url": links.dailymed_search(d["name"])},
        "notice": NOTICE,
    }


def recent_updates(days: int = 90, area: str | None = None) -> dict:
    since = (date.today() - timedelta(days=days)).isoformat()
    table = store.diseases()
    in_area = lambda i: area is None or (i in table and table[i]["area"] == area)  # noqa: E731
    return {
        "since": since,
        "approvals": [a for a in store.approvals() if a["date"] >= since and in_area(a["disease"])],
        "guidelines": [g for g in store.guideline_updates() if str(g["date"]) >= since[:7] and any(map(in_area, g["diseases"]))],
        "needs_review": [q for q in store.synced("review_queue").get("items", []) if in_area(q["disease_id"])],
    }


def chart_data(metric: str, area: str | None = None) -> dict:
    """Counts ready to plot. metric: approvals_by_month, approvals_by_area, scenarios_by_area, drugs_by_type."""
    table = store.diseases()
    if metric == "approvals_by_month":
        rows = [a for a in store.approvals() if area is None or (a["disease"] and table[a["disease"]]["area"] == area)]
        counts = sorted(Counter(a["date"][:7] for a in rows).items())
    elif metric == "approvals_by_area":
        counts = Counter(table[a["disease"]]["area_label"] for a in store.approvals() if a["disease"]).most_common()
    elif metric == "scenarios_by_area":
        c: Counter = Counter()
        for d in table.values():
            c[d["area_label"]] += len(d["scenarios"])
        counts = c.most_common()
    elif metric == "drugs_by_type":
        counts = Counter(store.modality_label(d["modality"]) for d in store.drugs()).most_common()
    else:
        return {"error": "Unknown metric. Use approvals_by_month, approvals_by_area, scenarios_by_area or drugs_by_type."}
    return {"metric": metric, "area": area, "points": [{"label": k, "value": v} for k, v in counts]}


_AREA = {"type": "string", "description": "Optional area key, for example oncology, cardiovascular or rare_genetic."}


def _spec(name: str, description: str, properties: dict, required: tuple[str, ...] = ()) -> dict:
    return {
        "name": name,
        "description": description,
        "input_schema": {"type": "object", "properties": properties, "required": list(required), "additionalProperties": False},
    }


TOOL_SPECS = [
    _spec(
        "search_knowledge",
        "Full-text search over treatment scenarios, disease overviews, drugs, cell products, approvals and glossary. Start here.",
        {"query": {"type": "string"}, "area": _AREA, "limit": {"type": "integer", "minimum": 1, "maximum": 25}},
        ("query",),
    ),
    _spec("list_diseases", "List disease ids and names, optionally for one area.", {"area": _AREA}),
    _spec(
        "get_disease",
        "Everything on one disease: overview, workup, all scenarios with sources, guidelines and recent approvals.",
        {"disease_id": {"type": "string"}},
        ("disease_id",),
    ),
    _spec(
        "find_scenarios",
        "Filter one disease's scenarios by stage, line and biomarker or population text. An empty result means no curated match: say so.",
        {
            "disease_id": {"type": "string"},
            "stage": {"type": "string"},
            "line": {"type": "string"},
            "marker": {"type": "string", "description": "Biomarker or population text, for example 'EGFR exon 20'."},
        },
        ("disease_id",),
    ),
    _spec("get_drug", "Mechanism, main safety points, label link and diseases for one generic drug name.", {"name": {"type": "string"}}, ("name",)),
    _spec("recent_updates", "FDA approvals and guideline publications in the last N days.", {"days": {"type": "integer", "minimum": 1}, "area": _AREA}),
    _spec(
        "chart_data",
        "Counts ready to plot.",
        {"metric": {"type": "string", "enum": ["approvals_by_month", "approvals_by_area", "scenarios_by_area", "drugs_by_type"]}, "area": _AREA},
        ("metric",),
    ),
]

_FUNCTIONS = {f.__name__: f for f in (search_knowledge, list_diseases, get_disease, find_scenarios, get_drug, recent_updates, chart_data)}


def call(name: str, arguments: dict | None = None) -> dict:
    """Run a tool by name. Mistakes come back as data, so an agent loop never crashes on a bad call."""
    if name not in _FUNCTIONS:
        return {"error": f"Unknown tool '{name}'."}
    try:
        return _FUNCTIONS[name](**(arguments or {}))
    except TypeError as exc:
        return {"error": f"Wrong arguments for {name}: {exc}"}
