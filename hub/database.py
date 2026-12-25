"""Build one SQLite file (with full-text search) and a JSONL export from every data source.

The database is a build product. It is created on demand and never committed, so the
YAML files stay the single source of truth.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import tempfile
from pathlib import Path

from . import links, store

DB_PATH = store.CURATED / "knowledge.db"
JSONL_PATH = store.CURATED / "knowledge.jsonl"

SCHEMA = """
CREATE TABLE diseases(id TEXT PRIMARY KEY, name TEXT, area TEXT, area_label TEXT, grp TEXT, overview TEXT,
  workup TEXT, where_guidelines_differ TEXT, review_status TEXT, last_checked TEXT, reviewer TEXT);
CREATE TABLE scenarios(id TEXT PRIMARY KEY, disease_id TEXT REFERENCES diseases(id), position INTEGER, stage TEXT,
  line TEXT, population TEXT, first_choice TEXT, alternatives TEXT, evidence TEXT, fda_dates TEXT, key_point TEXT);
CREATE TABLE guidelines(disease_id TEXT REFERENCES diseases(id), society TEXT, topic TEXT, year INTEGER, portal TEXT, reuse TEXT);
CREATE TABLE drugs(name TEXT PRIMARY KEY, target TEXT, watch_for TEXT, modality TEXT, brand TEXT, label_date TEXT,
  boxed_warning TEXT, label_url TEXT);
CREATE TABLE drug_uses(drug TEXT REFERENCES drugs(name), disease_id TEXT REFERENCES diseases(id));
CREATE TABLE approvals(date TEXT, brand TEXT, generic TEXT, use TEXT, disease_id TEXT, agency TEXT, source TEXT, url TEXT);
CREATE TABLE cell_products(brand TEXT, generic TEXT, class TEXT, cell_type TEXT, regulators TEXT, use TEXT);
CREATE TABLE guideline_updates(date TEXT, society TEXT, title TEXT, disease_id TEXT);
CREATE TABLE publications(pmid TEXT, disease_id TEXT, title TEXT, journal TEXT, date TEXT, url TEXT);
CREATE TABLE trials(nct_id TEXT, disease_id TEXT, title TEXT, phase TEXT, status TEXT, sponsor TEXT, updated TEXT, url TEXT);
CREATE TABLE glossary(term TEXT PRIMARY KEY, meaning TEXT);
CREATE TABLE chunks(id TEXT PRIMARY KEY, kind TEXT, disease_id TEXT, area TEXT, title TEXT, body TEXT, sources TEXT, status TEXT);
CREATE VIRTUAL TABLE chunks_fts USING fts5(title, body, keywords, content='', tokenize="porter unicode61");
CREATE INDEX idx_scenarios_disease ON scenarios(disease_id);
"""


def lower_first(text: str) -> str:
    """'Later line' -> 'later line', but keep 'T-DXd' and 'DKA' as they are."""
    return text if len(text) < 2 or text[1].isupper() or text[1] == "-" else text[0].lower() + text[1:]


def scenario_text(s: dict) -> str:
    text = f"Situation: {s['stage']}, {lower_first(s['line'])}. Who: {s['population']}. First choice: {'; or '.join(s['first_choice'])}."
    if s["alternatives"]:
        text += f" Alternatives: {'; '.join(s['alternatives'])}."
    if s["evidence"]:
        text += f" Evidence: {', '.join(s['evidence'])}."
    if s["fda_dates"]:
        text += f" FDA action dates: {', '.join(s['fda_dates'])}."
    return text + f" Key point: {s['key_point']}"


def scenario_sources(d: dict, s: dict) -> list[dict]:
    out = [{"label": t, "url": links.trial_link(t, d)} for t in s["evidence"] if links.is_trial_name(t)]
    for when in s["fda_dates"]:
        for a in store.approvals():
            if a["date"] == when and a["disease"] == d["id"]:
                out.append({"label": f"FDA {when}: {a['brand']}", "url": a["url"]})
    return out


def chunks() -> list[dict]:
    """Self-contained passages for search, retrieval and embeddings."""
    out: list[dict] = []

    def add(cid, kind, title, body, sources=(), disease=None, status="reference", keywords=""):
        out.append(
            {
                "id": cid,
                "kind": kind,
                "disease_id": disease["id"] if disease else None,
                "area": disease["area"] if disease else None,
                "title": title,
                "body": body,
                "sources": list(sources),
                "status": status,
                "keywords": keywords,
            }
        )

    for d in store.diseases().values():
        status = d["review"]["status"]
        aka = " ".join(d["also_known_as"] + d["search_terms"])
        body = f"{d['overview']} Workup: {'; '.join(d['workup'])}. Where guidelines differ: {d['where_guidelines_differ']}"
        guide = [{"label": f"{g['society']}: {g['topic']}" + (f" ({g['year']})" if g["year"] else ""), "url": (store.society_for(g["society"]) or {}).get("url")} for g in d["guidelines"]]
        add(f"disease:{d['id']}", "disease", d["name"], body, guide, d, status, aka)
        for s in d["scenarios"]:
            title = f"{d['name']}: {s['stage']}, {lower_first(s['line'])}, {s['population']}"
            add(f"scenario:{s['id']}", "scenario", title, scenario_text(s), scenario_sources(d, s), d, status, aka)
    for x in store.drugs():
        used = [store.diseases()[i]["name"] for i in store.drug_usage().get(x["name"], [])]
        body = f"{x['target']}. Type: {store.modality_label(x['modality'])}. Watch for: {x['watch_for']}."
        body += f" Appears in: {', '.join(used)}." if used else ""
        add(f"drug:{x['name']}", "drug", x["name"], body, [{"label": "DailyMed", "url": links.dailymed_search(x["name"])}])
    for ck, c in store.cell_therapy().items():
        for p in c["products"]:
            body = f"{p['generic']}. {p['cell_type']}. Regulators: {p['regulators']}. Use: {p['use']}."
            add(f"cell:{ck}:{p['brand']}", "cell_product", p["brand"], body, [], None, "reference", c["label"])
    for i, a in enumerate(store.approvals()):
        disease = store.diseases().get(a["disease"])
        body = f"FDA approved {a['generic']} ({a['brand']}) on {a['date']}. {a['use']}."
        add(f"approval:{i}:{a['date']}", "approval", f"{a['brand']} ({a['generic']})", body, [{"label": a["source"], "url": a["url"]}], disease)
    for g in store.glossary():
        add(f"term:{g['term']}", "term", g["term"], g["meaning"])
    return out


def build(path: Path = DB_PATH, jsonl: Path | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(suffix=".db", dir=path.parent)
    os.close(fd)
    con = sqlite3.connect(tmp)
    try:
        con.executescript(SCHEMA)
        _fill(con)
        rows = chunks()
        for n, c in enumerate(rows, 1):
            con.execute(
                "INSERT INTO chunks(rowid,id,kind,disease_id,area,title,body,sources,status) VALUES(?,?,?,?,?,?,?,?,?)",
                (n, c["id"], c["kind"], c["disease_id"], c["area"], c["title"], c["body"], json.dumps(c["sources"]), c["status"]),
            )
            con.execute("INSERT INTO chunks_fts(rowid,title,body,keywords) VALUES(?,?,?,?)", (n, c["title"], c["body"], c["keywords"]))
        con.commit()
    except BaseException:
        con.close()
        Path(tmp).unlink(missing_ok=True)
        raise
    con.close()
    Path(tmp).replace(path)
    if jsonl:
        with jsonl.open("w", encoding="utf-8") as fh:
            for c in rows:
                fh.write(json.dumps(c, ensure_ascii=False) + "\n")
    return path


def _fill(con: sqlite3.Connection) -> None:
    labels = store.synced("drug_labels").get("labels", {})
    for d in store.diseases().values():
        r = d["review"]
        con.execute(
            "INSERT INTO diseases VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (
                d["id"],
                d["name"],
                d["area"],
                d["area_label"],
                d["group"],
                d["overview"],
                json.dumps(d["workup"], ensure_ascii=False),
                d["where_guidelines_differ"],
                r["status"],
                str(r["last_checked"]),
                r["reviewer"],
            ),
        )
        for n, s in enumerate(d["scenarios"], 1):
            lists = [json.dumps(s[k], ensure_ascii=False) for k in ("first_choice", "alternatives", "evidence", "fda_dates")]
            con.execute("INSERT INTO scenarios VALUES(?,?,?,?,?,?,?,?,?,?,?)", (s["id"], d["id"], n, s["stage"], s["line"], s["population"], *lists, s["key_point"]))
        for g in d["guidelines"]:
            soc = store.society_for(g["society"]) or {}
            con.execute("INSERT INTO guidelines VALUES(?,?,?,?,?,?)", (d["id"], g["society"], g["topic"], g["year"], soc.get("url"), soc.get("reuse")))
    for x in store.drugs():
        lab = labels.get(x["name"]) or {}
        con.execute(
            "INSERT INTO drugs VALUES(?,?,?,?,?,?,?,?)",
            (x["name"], x["target"], x["watch_for"], x["modality"], lab.get("brand"), lab.get("label_date"), lab.get("boxed_warning"), lab.get("url")),
        )
    con.executemany("INSERT INTO drug_uses VALUES(?,?)", [(n, i) for n, ids in store.drug_usage().items() for i in ids])
    con.executemany("INSERT INTO approvals VALUES(:date,:brand,:generic,:use,:disease,:agency,:source,:url)", store.approvals())
    for ck, c in store.cell_therapy().items():
        con.executemany("INSERT INTO cell_products VALUES(?,?,?,?,?,?)", [(p["brand"], p["generic"], ck, p["cell_type"], p["regulators"], p["use"]) for p in c["products"]])
    con.executemany("INSERT INTO guideline_updates VALUES(?,?,?,?)", [(str(g["date"]), g["society"], g["title"], i) for g in store.guideline_updates() for i in g["diseases"]])
    con.executemany("INSERT INTO glossary VALUES(:term,:meaning)", store.glossary())
    for did, rec in store.synced("guideline_publications").get("diseases", {}).items():
        con.executemany("INSERT INTO publications VALUES(?,?,?,?,?,?)", [(p["pmid"], did, p["title"], p["journal"], p["date"], p["url"]) for p in rec["records"]])
    for did, rec in store.synced("trials_snapshot").get("diseases", {}).items():
        con.executemany(
            "INSERT INTO trials VALUES(?,?,?,?,?,?,?,?)",
            [(t["nct_id"], did, t["title"], t["phase"], t["status"], t["sponsor"], t["updated"], t["url"]) for t in rec["studies"]],
        )


def _source_mtime() -> float:
    files = list(store.SEED.rglob("*.yaml")) + list(store.CURATED.glob("*.json")) + list(Path(__file__).parent.glob("*.py"))
    return max(f.stat().st_mtime for f in files)


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    """Open the database read-only, building it first when it is missing or older than its sources."""
    if not path.exists() or path.stat().st_mtime < _source_mtime():
        build(path)
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


_STOP = frozenset(
    [
        *["a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for", "from", "how", "i", "in", "is", "it", "of", "on", "or"],
        *["should", "the", "to", "treat", "treatment", "treated", "what", "when", "which", "who", "with"],
    ]
)


def search(query: str, area: str | None = None, kinds: tuple[str, ...] = (), limit: int = 20) -> list[dict]:
    """Full-text search. All words must match; if nothing does, any word may match."""
    words = re.findall(r"\w+", query.lower())
    useful = [w for w in words if w not in _STOP] or words
    if not useful:
        return []
    where, args = "", []
    if area:
        where += " AND c.area = ?"
        args.append(area)
    if kinds:
        where += f" AND c.kind IN ({','.join('?' * len(kinds))})"
        args += kinds
    sql = f"SELECT c.*, bm25(chunks_fts, 6.0, 1.0, 3.0) AS score FROM chunks_fts JOIN chunks c ON c.rowid = chunks_fts.rowid WHERE chunks_fts MATCH ?{where} ORDER BY score LIMIT ?"
    con = connect()
    try:
        for joiner in (" ", " OR "):
            match = joiner.join(f'"{w}"' + ("*" if len(w) > 3 else "") for w in useful)
            rows = con.execute(sql, [match, *args, limit]).fetchall()
            if rows:
                return [{**dict(r), "sources": json.loads(r["sources"])} for r in rows]
    finally:
        con.close()
    return []
