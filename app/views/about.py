import streamlit as st
import ui

from hub import database, store

table = store.diseases()
st.title("About this reference")
ui.block(
    '<p class="lead">An open-source map of how diseases are treated, written for students, clinicians and anyone moving into an unfamiliar field. '
    "It points you to the primary source; it does not replace it.</p>"
)

st.header("How to read a pathway")
reviewed = sum(d["review"]["status"] == "expert_reviewed" for d in table.values())
ui.block(
    '<ul class="workup">'
    "<li><b>First choice</b> lists what current evidence and approvals support most. Several entries mean real alternatives, not a ranking.</li>"
    "<li><mark>New</mark> marks a situation changed by a US approval in the last 12 months. FDA dates were checked against FDA's own lists.</li>"
    "<li><b>Draft</b> means the text was prepared with AI help and has not been signed off by a clinician. "
    f"{reviewed} of {len(table)} diseases are signed off so far.</li>"
    "<li>Trial names open a PubMed search rather than one fixed paper, so follow-up reports appear too.</li>"
    "<li>Approvals are mainly from the US. Europe, Japan, China, Taiwan and others may differ.</li></ul>"
)

st.header("What updates by itself")
manifest = store.synced("manifest").get("steps", {})
names = {
    "guidelines": "Guideline papers (PubMed)", "trials": "Recruiting trials (ClinicalTrials.gov)", "labels": "US labels (openFDA)",
    "approvals": "New approvals (Drugs@FDA)", "review": "Review queue", "exports": "Database",
}  # fmt: skip
rows = [[ui.esc(v), ui.esc(manifest.get(k, {}).get("last_success", "Not yet")), ui.esc(manifest.get(k, {}).get("last_result", ""))] for k, v in names.items()]
ui.block(ui.table(["Data", "Last success", "Result"], rows))
st.write("Clinical text never changes automatically. When something newer appears, the disease joins the review queue on the What's new page.")

st.header("Coverage")
rows = []
for key, label in store.areas().items():
    ds = [d for d in table.values() if d["area"] == key]
    rows.append([ui.esc(label), str(len(ds)), str(sum(len(d["scenarios"]) for d in ds))])
ui.block(ui.table(["Area", "Diseases", "Situations"], rows))

st.header("Guideline sources")
ui.block(
    ui.table(
        ["Society", "Region", "Reuse in this project", "Note"],
        [[ui.a(s["url"], s["name"]), ui.esc(s["region"]), "Link only" if s["reuse"] == "link_only" else "Short summary in our own words", ui.esc(s["note"])] for s in store.societies().values()],
    )
)

st.header("Glossary")
word = st.text_input("Find a term", key="gloss")
hits = [g for g in store.glossary() if word.lower() in f"{g['term']} {g['meaning']}".lower()]
if hits:
    ui.block(ui.table(["Term", "Meaning"], [[f"<b>{ui.esc(g['term'])}</b>", ui.esc(g["meaning"])] for g in hits]))
else:
    st.info("No term matches.")

st.header("Take the data")
st.write("The whole reference as one database, or as passages ready for search and language models.")


@st.cache_data(show_spinner=False)
def exports(stamp: float) -> tuple[bytes, str]:
    import json

    return database.DB_PATH.read_bytes(), "\n".join(json.dumps(c, ensure_ascii=False) for c in database.chunks())


database.connect().close()
db, jsonl = exports(database.DB_PATH.stat().st_mtime)
c1, c2 = st.columns(2)
c1.download_button("Download SQLite database", db, "therapeutic-hub.db", "application/vnd.sqlite3", width="stretch")
c2.download_button("Download JSONL passages", jsonl, "therapeutic-hub.jsonl", "application/x-ndjson", width="stretch")
