"""The public APIs are replaced by small recorded-shape answers, so the tests run offline."""

import json
from datetime import date, timedelta

import pytest

from hub import sources, store
from pipelines import sync

SOON = date.today() + timedelta(days=1)


class Reply:
    def __init__(self, body, status=200):
        self.body, self.status_code, self.ok = body, status, status < 400

    def json(self):
        return self.body

    @property
    def text(self):
        return self.body


STUDY = {
    "protocolSection": {
        "identificationModule": {"nctId": "NCT01234567", "briefTitle": "A trial"},
        "statusModule": {"overallStatus": "RECRUITING", "lastUpdatePostDateStruct": {"date": "2026-12-01"}},
        "designModule": {"phases": ["PHASE2", "PHASE3"], "enrollmentInfo": {"count": 300}},
        "sponsorCollaboratorsModule": {"leadSponsor": {"name": "Sponsor"}},
        "armsInterventionsModule": {"interventions": [{"name": "Drug A"}]},
        "contactsLocationsModule": {"locations": [{"country": "Taiwan"}, {"country": "Japan"}, {"country": "Taiwan"}]},
        "descriptionModule": {"briefSummary": "Summary"},
    }
}


def fake_get(url, params=None, timeout=None):
    if "esearch" in url:
        assert params["maxdate"], "PubMed ignores mindate without maxdate"
        return Reply({"esearchresult": {"idlist": ["111", "222"]}})
    if "esummary" in url:
        rec = lambda t, kinds: {"title": t, "source": "J Test", "sortpubdate": f"{SOON:%Y/%m/%d} 00:00", "pubtype": kinds}  # noqa: E731
        return Reply({"result": {"uids": ["111", "222"], "111": rec("New guideline.", ["Practice Guideline"]), "222": rec("Reply", ["Letter"])}})
    if "clinicaltrials" in url:
        return Reply({"totalCount": 42, "studies": [STUDY]})
    if "drugsfda" in url:
        approved = {"submission_type": "ORIG", "submission_number": "1", "submission_status": "AP", "submission_status_date": f"{SOON:%Y%m%d}"}
        product = {"brand_name": "NEWDRUG", "active_ingredients": [{"name": "OSIMERTINIB"}]}
        rows = [
            {"application_number": "NDA123456", "sponsor_name": "SPONSOR", "products": [product], "submissions": [approved]},
            {"application_number": "ANDA999999", "products": [product], "submissions": [approved]},
        ]
        return Reply({"results": rows})
    if "label.json" in url:
        return Reply({}, 404)
    raise AssertionError(url)


@pytest.fixture
def online(monkeypatch):
    monkeypatch.setattr(sources._session, "get", fake_get)
    monkeypatch.setattr(sources, "_wait", lambda *a: None)
    monkeypatch.setattr(sources.time, "sleep", lambda s: None)


@pytest.fixture
def offline(monkeypatch):
    def down(*a, **k):
        raise sources.requests.ConnectionError

    monkeypatch.setattr(sources._session, "get", down)
    monkeypatch.setattr(sources, "_wait", lambda *a: None)
    monkeypatch.setattr(sources.time, "sleep", lambda s: None)


def test_full_sync_writes_data_and_flags_review(curated, online):
    assert sync.main(["--only", "nsclc-met,gout", "guidelines", "trials", "approvals", "review", "exports"]) == 0
    pubs = store.synced("guideline_publications")["diseases"]
    assert [r["pmid"] for r in pubs["gout"]["records"]] == ["111"], "letters are dropped"
    trial = store.synced("trials_snapshot")["diseases"]["gout"]["studies"][0]
    assert trial["phase"] == "2/3" and trial["countries"] == ["Japan", "Taiwan"]
    feed = store.synced("approvals_feed")["items"]
    assert [x["application"] for x in feed] == ["NDA123456"], "generics are dropped"
    queue = {q["disease_id"]: {r["type"] for r in q["reasons"]} for q in store.synced("review_queue")["items"]}
    assert queue["nsclc-met"] >= {"guideline", "approval"}
    assert "approval" not in queue["gout"]
    assert (curated / "knowledge.jsonl").exists()


def test_an_outage_keeps_old_data(curated, offline):
    old = {"generated_at": "x", "diseases": {"gout": {"synced_at": "x", "records": [{"pmid": "9", "date": "2020-01-01", "url": ""}]}}}
    (curated / "guideline_publications.json").write_text(json.dumps(old))
    assert sync.main(["guidelines", "review"]) == 1
    assert store.synced("guideline_publications") == old
    assert "last_success" not in store.synced("manifest")["steps"]["guidelines"]


def test_curated_text_is_never_written(curated, online):
    before = {p: p.stat().st_mtime_ns for p in store.SEED.rglob("*.yaml")}
    sync.main(["--only", "sma"])
    assert before == {p: p.stat().st_mtime_ns for p in store.SEED.rglob("*.yaml")}


@pytest.mark.parametrize(
    ("drug", "label", "same"),
    [
        ("trastuzumab", "TRASTUZUMAB-DKST", True),
        ("trastuzumab", "FAM-TRASTUZUMAB DERUXTECAN-NXKI", False),
        ("trastuzumab deruxtecan", "FAM-TRASTUZUMAB DERUXTECAN-NXKI", True),
        ("abiraterone", "ABIRATERONE ACETATE", True),
        ("pertuzumab", "PERTUZUMAB, TRASTUZUMAB, AND HYALURONIDASE-ZZXF", False),
    ],
)
def test_label_matching(drug, label, same):
    names = frozenset(x["name"].lower() for x in store.drugs())
    assert sources.same_drug(drug, label, names) is same


def test_pubmed_xml():
    xml = """<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>5</PMID><Article><Journal><JournalIssue><PubDate>
    <Year>2026</Year></PubDate></JournalIssue><ISOAbbreviation>J T</ISOAbbreviation></Journal><ArticleTitle>A <i>b</i> c</ArticleTitle>
    <Abstract><AbstractText Label="METHODS">x</AbstractText></Abstract></Article></MedlineCitation></PubmedArticle></PubmedArticleSet>"""
    row = sources.parse_pubmed_xml(xml)[0]
    assert (row["title"], row["year"], row["abstract"]) == ("A b c", "2026", "Methods: x")
