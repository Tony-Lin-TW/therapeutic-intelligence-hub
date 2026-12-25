"""Check the curated YAML. Run by CI on every pull request: python -m pipelines.validate"""

from __future__ import annotations

import re
import sys
from datetime import date

from hub import store

DISEASE_KEYS = {
    "id", "name", "also_known_as", "search_terms", "overview", "workup", "guidelines", "where_guidelines_differ", "review", "scenarios",
}  # fmt: skip
SCENARIO_KEYS = {"id", "stage", "line", "population", "first_choice", "alternatives", "evidence", "fda_dates", "key_point"}
STATUSES = {"draft", "expert_reviewed"}
DOSE = re.compile(r"\b\d+(\.\d+)?\s?(mg|mcg|µg|g)(/(kg|m2|m²|day|d))?\b(?!/(dL|L|g))", re.I)
# Diagnostic thresholds and safety ceilings are allowed.
DOSE_OK = re.compile(r"hydroxychloroquine|glucocorticoid|2\.5 mg/day|proteinuria|biopsy at|7 g/dL|g/day|mg/dL|sodium", re.I)
NCCN_CATEGORY = re.compile(r"\bcategory (1|2A|2B|3)\b", re.I)


def problems() -> list[str]:
    out: list[str] = []
    table = store.diseases()
    seen: set[str] = set()
    dates = {a["date"] for a in store.approvals()}
    modality_keys = {f"{m}.{s}" for m, v in store.modalities().items() for s in v["subclasses"]}
    modality_keys |= {f"cell_therapy.{c}" for c in store.cell_therapy()}

    for d in table.values():
        at = f"{d['file']} [{d['id']}]"
        if missing := DISEASE_KEYS - set(d):
            out.append(f"{at}: missing {sorted(missing)}")
            continue
        for key in ("name", "overview", "where_guidelines_differ", "search_terms", "workup", "guidelines", "scenarios"):
            if not d[key]:
                out.append(f"{at}: '{key}' is empty")
        r = d["review"]
        if r.get("status") not in STATUSES:
            out.append(f"{at}: review.status must be one of {sorted(STATUSES)}")
        if r.get("status") == "expert_reviewed" and not r.get("reviewer"):
            out.append(f"{at}: expert_reviewed needs a named reviewer")
        try:
            if date.fromisoformat(str(r["last_checked"])) > date.today():
                out.append(f"{at}: last_checked is in the future")
        except ValueError:
            out.append(f"{at}: last_checked is not a date")
        for s in d["scenarios"]:
            sid = f"{at} {s.get('id')}"
            if set(s) != SCENARIO_KEYS:
                out.append(f"{sid}: keys differ from the schema: {sorted(set(s) ^ SCENARIO_KEYS)}")
                continue
            if s["id"] in seen:
                out.append(f"{sid}: duplicate scenario id")
            seen.add(s["id"])
            for key in ("stage", "line", "population", "first_choice", "key_point"):
                if not s[key]:
                    out.append(f"{sid}: '{key}' is empty")
            for when in s["fda_dates"]:
                if when not in dates:
                    out.append(f"{sid}: FDA date {when} is not in approvals.yaml")
            text = " ".join([s["population"], *s["first_choice"], *s["alternatives"], s["key_point"]])
            if NCCN_CATEGORY.search(text):
                out.append(f"{sid}: looks like an NCCN category, which the NCCN license does not allow")
            if DOSE.search(text) and not DOSE_OK.search(text):
                out.append(f"{sid}: contains a dose; doses stay out by design")
    for a in store.approvals():
        if a["disease"] and a["disease"] not in table:
            out.append(f"approvals.yaml: unknown disease '{a['disease']}' ({a['brand']})")
        date.fromisoformat(a["date"])
    for g in store.guideline_updates():
        out += [f"guideline_updates.yaml: unknown disease '{i}' ({g['title']})" for i in g["diseases"] if i not in table]
    names = [x["name"].lower() for x in store.drugs()]
    out += [f"drugs.yaml: duplicate '{n}'" for n in {n for n in names if names.count(n) > 1}]
    out += [f"drugs.yaml: unknown modality '{x['modality']}' ({x['name']})" for x in store.drugs() if x["modality"] not in modality_keys]
    for c in store.cell_therapy().values():
        out += [f"cell_therapy.yaml: unknown disease '{i}' ({p['brand']})" for p in c["products"] for i in p["diseases"] if i not in table]
    return out


def main() -> int:
    issues = problems()
    for p in issues:
        print("ERROR", p)
    n = sum(len(d["scenarios"]) for d in store.diseases().values())
    print(f"{len(store.diseases())} diseases, {n} scenarios, {len(store.drugs())} drugs, {len(store.approvals())} approvals: {len(issues)} problem(s)")
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
