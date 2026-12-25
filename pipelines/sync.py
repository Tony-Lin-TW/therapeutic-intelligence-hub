"""Refresh everything in data_curated from public APIs.

    python -m pipelines.sync                  # all steps
    python -m pipelines.sync guidelines trials
    python -m pipelines.sync --only breast-tnbc,sma guidelines

Only data_curated is written. Curated clinical text in data_seed is never changed by a machine; when something
new appears, the disease is added to the review queue for a person to look at.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timedelta, timezone

from hub import database, queries, sources, store
from hub.sources import SourceError

GUIDELINE_WINDOW_DAYS = 730
STALE_AFTER_DAYS = 180


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _save(name: str, payload: dict) -> None:
    store.write_json(store.CURATED / f"{name}.json", payload)


def _targets(only: set[str] | None) -> list[dict]:
    return [d for d in store.diseases().values() if not only or d["id"] in only]


def _give_up(errors: list[str], done: int) -> None:
    """Stop early when a service is clearly down instead of waiting through every disease."""
    if len(errors) >= 5 and done == 0:
        raise SourceError(f"service unavailable ({errors[-1]})")


def sync_guidelines(only: set[str] | None = None) -> str:
    """Recent guideline publications per disease: title, journal, date and PMID."""
    old = store.synced("guideline_publications")
    result = dict(old.get("diseases", {}))
    found: dict[str, list[str]] = {}
    errors: list[str] = []
    for d in _targets(only):
        try:
            found[d["id"]] = sources.pubmed_ids(queries.pubmed_guidelines(d), days=GUIDELINE_WINDOW_DAYS, retmax=15)
        except SourceError as exc:
            errors.append(f"{d['id']}: {exc}")
            _give_up(errors, len(found))
    details = sources.pubmed_summaries(sorted({p for ids in found.values() for p in ids}))
    for did, ids in found.items():
        records = [details[p] for p in ids if p in details and not _is_noise(details[p])]
        result[did] = {"synced_at": _now(), "records": sorted(records, key=lambda r: r["date"], reverse=True)}
    _save("guideline_publications", {"generated_at": _now(), "diseases": result})
    return f"{len(found)} diseases, {len(details)} publications" + _error_note(errors)


def _is_noise(rec: dict) -> bool:
    kinds = {t.lower() for t in rec["types"]}
    return bool(kinds & {"comment", "letter", "editorial", "news", "published erratum"}) and "practice guideline" not in kinds


def sync_trials(only: set[str] | None = None) -> str:
    """Recruiting phase 2 and 3 trials per disease: a count and the 12 most recently updated phase 3 studies."""
    old = store.synced("trials_snapshot")
    result = dict(old.get("diseases", {}))
    errors: list[str] = []
    done = 0
    for d in _targets(only):
        cond = queries.ctgov_condition(d)
        try:
            total, _ = sources.ctgov_search(condition=cond, phases=("2", "3"), recruiting=True, size=1)
            total3, studies = sources.ctgov_search(condition=cond, phases=("3",), recruiting=True, size=12)
        except SourceError as exc:
            errors.append(f"{d['id']}: {exc}")
            _give_up(errors, done)
            continue
        for s in studies:
            s.pop("summary", None)
        result[d["id"]] = {"synced_at": _now(), "recruiting_phase2_3": total, "recruiting_phase3": total3, "studies": studies}
        done += 1
    _save("trials_snapshot", {"generated_at": _now(), "diseases": result})
    return f"{done} diseases" + _error_note(errors)


def sync_labels(only: set[str] | None = None) -> str:
    """Label date, brand names and boxed warning for every drug, from openFDA."""
    result = dict(store.synced("drug_labels").get("labels", {}))
    errors: list[str] = []
    done = 0
    names = frozenset(x["name"].lower() for x in store.drugs())
    for x in store.drugs():
        try:
            label = sources.fda_label(x["name"], names)
        except SourceError as exc:
            errors.append(f"{x['name']}: {exc}")
            _give_up(errors, done)
            continue
        done += 1
        if label:
            result[x["name"]] = label
    _save("drug_labels", {"generated_at": _now(), "labels": result})
    return f"{len(result)} of {len(store.drugs())} drugs have a US label on file" + _error_note(errors)


def sync_approvals(only: set[str] | None = None) -> str:
    """New approvals and new uses from Drugs@FDA, kept for one year. Shown as unreviewed until a person adds them to data_seed."""
    old = store.synced("approvals_feed").get("items", [])
    keep_from = (date.today() - timedelta(days=365)).isoformat()
    merged = {(a["application"], a["submission"]): a for a in old}
    fresh = sources.fda_recent_actions(days=60)
    merged.update({(a["application"], a["submission"]): a for a in fresh})
    items = sorted((a for a in merged.values() if a["date"] >= keep_from), key=lambda a: a["date"], reverse=True)
    _save("approvals_feed", {"generated_at": _now(), "items": items})
    return f"{len(fresh)} actions in the last 60 days, {len(items)} kept"


def review_queue(only: set[str] | None = None) -> str:
    """List diseases where something newer than the last human check exists."""
    pubs = store.synced("guideline_publications").get("diseases", {})
    feed = store.synced("approvals_feed").get("items", [])
    known = {(a["date"], a["generic"].lower().split()[0]) for a in store.approvals()}
    items = []
    for d in store.diseases().values():
        checked = str(d["review"]["last_checked"])
        reasons = []
        new_pubs = [p for p in pubs.get(d["id"], {}).get("records", []) if p["date"] > checked]
        if new_pubs:
            reasons.append({"type": "guideline", "text": f"{len(new_pubs)} newer guideline publication(s)", "links": [p["url"] for p in new_pubs[:5]]})
        names = {x["name"].lower() for x in store.disease_drugs(d)}
        for a in feed:
            generic = a["generic"].lower()
            is_new = a["date"] > checked and (a["date"], generic.split()[0] if generic else "") not in known
            if is_new and any(n in generic or generic in n for n in names if generic):
                reasons.append({"type": "approval", "text": f"FDA action on {a['generic']} ({a['date']}): {a['kind'].lower()}", "links": [a["url"]]})
        age = (date.today() - date.fromisoformat(checked)).days
        if age > STALE_AFTER_DAYS:
            reasons.append({"type": "age", "text": f"Written or checked {age} days ago", "links": []})
        if reasons:
            items.append({"disease_id": d["id"], "name": d["name"], "file": d["file"], "reasons": reasons})
    items.sort(key=lambda i: -len(i["reasons"]))
    _save("review_queue", {"generated_at": _now(), "items": items})
    return f"{len(items)} diseases to review"


def build_exports(only: set[str] | None = None) -> str:
    database.build(jsonl=database.JSONL_PATH)
    return f"{database.DB_PATH.name} and {database.JSONL_PATH.name}"


def _error_note(errors: list[str]) -> str:
    return f"; {len(errors)} failed, old data kept (first: {errors[0]})" if errors else ""


STEPS = {
    "guidelines": sync_guidelines,
    "trials": sync_trials,
    "labels": sync_labels,
    "approvals": sync_approvals,
    "review": review_queue,
    "exports": build_exports,
}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("steps", nargs="*", metavar="step", help=f"any of: {', '.join(STEPS)} (default: all)")
    ap.add_argument("--only", help="comma-separated disease ids, for a quick test run")
    args = ap.parse_args(argv)
    unknown = [s for s in args.steps if s not in STEPS]
    only = set(args.only.split(",")) if args.only else None
    if unknown:
        ap.error(f"unknown step: {', '.join(unknown)}")
    if only and (bad := only - set(store.diseases())):
        ap.error(f"unknown disease id: {', '.join(sorted(bad))}")

    manifest = store.synced("manifest", {"steps": {}})
    failed = 0
    for name in args.steps or STEPS:
        try:
            note, ok = STEPS[name](only), True
        except SourceError as exc:
            note, ok = f"skipped, old data kept: {exc}", False
            failed += 1
        print(f"{'ok    ' if ok else 'FAILED'} {name}: {note}", flush=True)
        entry = manifest.setdefault("steps", {}).setdefault(name, {})
        entry["last_result"] = note
        if ok:
            entry["last_success"] = _now()
    manifest["generated_at"] = _now()
    _save("manifest", manifest)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
