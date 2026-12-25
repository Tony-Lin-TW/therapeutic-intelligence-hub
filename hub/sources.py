"""Clients for the public APIs: PubMed E-utilities, ClinicalTrials.gov v2 and openFDA."""

from __future__ import annotations

import os
import re
import threading
import time
import xml.etree.ElementTree as ET
from datetime import date, timedelta

import requests

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
CTGOV = "https://clinicaltrials.gov/api/v2/studies"
OPENFDA = "https://api.fda.gov/drug"
TOOL = "therapeutic-intelligence-hub"

_session = requests.Session()
_session.headers["User-Agent"] = f"{TOOL}/2.0 (open-source medical education project)"
_lock = threading.Lock()
_last_call: dict[str, float] = {}


class SourceError(RuntimeError):
    """A public API could not be reached or gave an unusable answer."""


def _wait(host: str, gap: float) -> None:
    with _lock:
        pause = _last_call.get(host, 0) + gap - time.monotonic()
        if pause > 0:
            time.sleep(pause)
        _last_call[host] = time.monotonic()


def _get(url: str, params: dict, host: str, gap: float, tries: int = 3, ok_404: bool = False) -> requests.Response | None:
    error = ""
    for attempt in range(tries):
        _wait(host, gap)
        try:
            r = _session.get(url, params=params, timeout=30)
        except requests.RequestException as exc:
            error = type(exc).__name__
        else:
            if r.status_code == 404 and ok_404:
                return None
            if r.ok:
                return r
            error = f"HTTP {r.status_code}"
            if r.status_code not in (429, 500, 502, 503, 504):
                break
        if attempt < tries - 1:
            time.sleep(1.5 * 2**attempt)
    raise SourceError(f"{host}: {error}")


# --- PubMed -----------------------------------------------------------------


def _ncbi(params: dict) -> dict:
    extra = {"tool": TOOL}
    for env, key in (("NCBI_API_KEY", "api_key"), ("NCBI_EMAIL", "email")):
        if os.getenv(env):
            extra[key] = os.environ[env]
    return {**params, **extra}


def _ncbi_gap() -> float:
    return 0.11 if os.getenv("NCBI_API_KEY") else 0.36


def pubmed_ids(term: str, days: int | None = None, retmax: int = 20, sort: str = "pub_date") -> list[str]:
    params = {"db": "pubmed", "term": term, "retmax": retmax, "retmode": "json", "sort": sort}
    if days:
        # E-utilities ignores mindate unless maxdate is sent as well.
        today = date.today()
        params |= {
            "datetype": "pdat",
            "mindate": (today - timedelta(days=days)).strftime("%Y/%m/%d"),
            "maxdate": (today + timedelta(days=365)).strftime("%Y/%m/%d"),
        }
    r = _get(f"{EUTILS}/esearch.fcgi", _ncbi(params), "PubMed", _ncbi_gap())
    try:
        return r.json()["esearchresult"].get("idlist", [])
    except (ValueError, KeyError) as exc:
        raise SourceError("PubMed: unexpected search answer") from exc


def pubmed_summaries(pmids: list[str]) -> dict[str, dict]:
    """Bibliographic details only. Abstracts are copyrighted, so they are never stored in the repository."""
    out: dict[str, dict] = {}
    for start in range(0, len(pmids), 150):
        batch = pmids[start : start + 150]
        params = _ncbi({"db": "pubmed", "id": ",".join(batch), "retmode": "json"})
        r = _get(f"{EUTILS}/esummary.fcgi", params, "PubMed", _ncbi_gap())
        try:
            result = r.json().get("result", {})
        except ValueError as exc:
            raise SourceError("PubMed: unexpected summary answer") from exc
        for pmid in result.get("uids", []):
            s = result[pmid]
            out[pmid] = {
                "pmid": pmid,
                "title": s.get("title", "").rstrip("."),
                "journal": s.get("source", ""),
                "date": (s.get("sortpubdate", "") or "")[:10].replace("/", "-"),
                "types": s.get("pubtype", []),
                "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            }
    return out


def pubmed_articles(term: str, days: int, retmax: int = 25) -> list[dict]:
    """Live search with abstracts, for display in the app."""
    pmids = pubmed_ids(term, days=days, retmax=retmax, sort="relevance")
    if not pmids:
        return []
    params = _ncbi({"db": "pubmed", "id": ",".join(pmids), "retmode": "xml"})
    r = _get(f"{EUTILS}/efetch.fcgi", params, "PubMed", _ncbi_gap())
    return parse_pubmed_xml(r.text)


def parse_pubmed_xml(xml: str) -> list[dict]:
    rows = []
    for art in ET.fromstring(xml).findall(".//PubmedArticle"):
        cite = art.find("MedlineCitation")
        pmid = (cite.findtext("PMID") or "").strip()
        title = art.find(".//ArticleTitle")
        parts = []
        for ab in art.findall(".//Article/Abstract/AbstractText"):
            text = "".join(ab.itertext()).strip()
            parts.append(f"{ab.get('Label').capitalize()}: {text}" if ab.get("Label") else text)
        year = art.findtext(".//JournalIssue/PubDate/Year") or art.findtext(".//JournalIssue/PubDate/MedlineDate") or ""
        rows.append(
            {
                "pmid": pmid,
                "year": year[:4],
                "journal": art.findtext(".//Journal/ISOAbbreviation") or art.findtext(".//Journal/Title") or "",
                "title": "".join(title.itertext()).strip() if title is not None else "",
                "types": [t.text for t in art.findall(".//PublicationType") if t.text],
                "abstract": "\n\n".join(parts),
                "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            }
        )
    return rows


# --- ClinicalTrials.gov -----------------------------------------------------

_CT_FIELDS = (
    "NCTId|BriefTitle|OverallStatus|Phase|EnrollmentCount|LeadSponsorName|Condition|InterventionName|InterventionType|BriefSummary|LastUpdatePostDate|PrimaryCompletionDate|StudyType|LocationCountry"
)


def parse_study(study: dict) -> dict:
    p = study.get("protocolSection", {})
    ident, status = p.get("identificationModule", {}), p.get("statusModule", {})
    design = p.get("designModule", {})
    nct = ident.get("nctId", "")
    phases = [x.replace("EARLY_PHASE1", "Early 1").replace("PHASE", "").replace("NA", "n/a") for x in design.get("phases", [])]
    locations = p.get("contactsLocationsModule", {}).get("locations", [])
    return {
        "nct_id": nct,
        "title": ident.get("briefTitle", ""),
        "phase": "/".join(phases) or "n/a",
        "status": status.get("overallStatus", "").replace("_", " ").capitalize(),
        "enrollment": design.get("enrollmentInfo", {}).get("count"),
        "sponsor": p.get("sponsorCollaboratorsModule", {}).get("leadSponsor", {}).get("name", ""),
        "interventions": [i.get("name", "") for i in p.get("armsInterventionsModule", {}).get("interventions", [])][:6],
        "countries": sorted({x["country"] for x in locations if x.get("country")}),
        "primary_completion": status.get("primaryCompletionDateStruct", {}).get("date", ""),
        "updated": status.get("lastUpdatePostDateStruct", {}).get("date", ""),
        "summary": (p.get("descriptionModule", {}).get("briefSummary", "") or "").strip(),
        "url": f"https://clinicaltrials.gov/study/{nct}",
    }


def ctgov_search(
    condition: str = "",
    term: str = "",
    phases: tuple[str, ...] = (),
    recruiting: bool = False,
    size: int = 40,
) -> tuple[int, list[dict]]:
    """Return (total matches, first page of studies), newest update first."""
    params: dict = {
        "format": "json",
        "pageSize": size,
        "countTotal": "true",
        "sort": "LastUpdatePostDate:desc",
        "fields": _CT_FIELDS,
    }
    if condition:
        params["query.cond"] = condition
    if term:
        params["query.term"] = term
    if phases:
        params["filter.advanced"] = " OR ".join(f"AREA[Phase]PHASE{p}" for p in phases)
    if recruiting:
        params["filter.overallStatus"] = "RECRUITING"
    r = _get(CTGOV, params, "ClinicalTrials.gov", 0.25)
    try:
        body = r.json()
    except ValueError as exc:
        raise SourceError("ClinicalTrials.gov: unexpected answer") from exc
    return body.get("totalCount", 0), [parse_study(s) for s in body.get("studies", [])]


# --- openFDA ----------------------------------------------------------------


def _fda(params: dict) -> dict:
    key = os.getenv("OPENFDA_API_KEY")
    return {**params, "api_key": key} if key else params


def fda_label(drug: str, other_names: frozenset[str] = frozenset()) -> dict | None:
    """Newest US label for a generic name. US labels are public domain."""
    params = _fda({"search": f'openfda.generic_name:"{drug}"', "sort": "effective_time:desc", "limit": 25})
    r = _get(f"{OPENFDA}/label.json", params, "openFDA", 0.3, ok_404=True)
    if r is None:
        return None
    for res in r.json().get("results") or []:
        if any(same_drug(drug, g, other_names) for g in res.get("openfda", {}).get("generic_name", [])):
            return parse_label(res)
    return None


def same_drug(drug: str, label_name: str, other_names: frozenset[str] = frozenset()) -> bool:
    """'trastuzumab' matches 'TRASTUZUMAB-DKST' but not 'fam-trastuzumab deruxtecan-nxki' or a fixed combination."""
    want, got = drug.lower(), label_name.lower().strip()
    got = re.sub(r"-[a-z]{4}$", "", got)
    got = re.sub(r"^(fam|ado)-", "", got)
    if got == want:
        return True
    salt = got.startswith(want + " ") and got not in other_names
    return salt and not re.search(r"\band\b|,|/", got)


def parse_label(res: dict) -> dict:
    t = res.get("effective_time", "")
    boxed = " ".join(res.get("boxed_warning", []))
    set_id = res.get("set_id", "")
    return {
        "brand": ", ".join(res.get("openfda", {}).get("brand_name", [])[:3]),
        "label_date": f"{t[:4]}-{t[4:6]}-{t[6:8]}" if len(t) == 8 else "",
        "boxed_warning": boxed[:400],
        "url": f"https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={set_id}" if set_id else "",
    }


def fda_recent_actions(days: int = 45, limit: int = 100) -> list[dict]:
    """Recent original approvals and efficacy supplements from Drugs@FDA. Cell and gene products are not in this source."""
    since, today = date.today() - timedelta(days=days), date.today()
    window = f"[{since:%Y%m%d} TO {today:%Y%m%d}]"
    out: list[dict] = []
    for kind in ("submissions.submission_type:ORIG", 'submissions.submission_class_code:"EFFICACY"'):
        params = _fda({"search": f"submissions.submission_status_date:{window} AND {kind}", "limit": limit})
        r = _get(f"{OPENFDA}/drugsfda.json", params, "openFDA", 0.3, ok_404=True)
        if r is not None:
            for app in r.json().get("results", []):
                out += parse_drugsfda(app, f"{since:%Y%m%d}")
    unique = {(a["application"], a["submission"]): a for a in out}
    return sorted(unique.values(), key=lambda a: a["date"], reverse=True)


def parse_drugsfda(app: dict, since: str) -> list[dict]:
    """Keep new drugs, new biologics and efficacy supplements; skip generics and labeling changes."""
    number = app.get("application_number", "")
    if number.startswith("ANDA"):
        return []
    products = app.get("products") or [{}]
    generic = " and ".join(i.get("name", "").lower() for i in products[0].get("active_ingredients", []))
    rows = []
    for s in app.get("submissions", []):
        when = s.get("submission_status_date", "")
        efficacy = s.get("submission_class_code", "").upper() == "EFFICACY"
        original = s.get("submission_type") == "ORIG"
        if s.get("submission_status") != "AP" or when < since or not (original or efficacy):
            continue
        rows.append(
            {
                "date": f"{when[:4]}-{when[4:6]}-{when[6:8]}",
                "brand": products[0].get("brand_name", "").title(),
                "generic": generic,
                "kind": "New approval" if original else "New or changed use",
                "sponsor": app.get("sponsor_name", "").title(),
                "application": number,
                "submission": f"{s.get('submission_type')}-{s.get('submission_number')}",
                "url": "https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=overview.process&ApplNo=" + "".join(c for c in number if c.isdigit()),
            }
        )
    return rows
