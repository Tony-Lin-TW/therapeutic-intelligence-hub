import altair as alt
import pandas as pd
import streamlit as st
import ui

from hub import database, links, queries, sources, store

table = store.diseases()
state = st.session_state
labels_by_area = store.areas()

# The address bar holds the disease, so a page can be bookmarked or shared. A new link, or a return to this page,
# sets all three pickers at once.
asked = st.query_params.get("id")
target = asked if asked in table and asked != state.get("_shown") else None
if target is None and "disease_pick" not in state:
    target = asked if asked in table else state.get("_shown", "breast-her2")
if target:
    state["area_pick"], state["group_pick"], state["disease_pick"] = table[target]["area"], table[target]["group"], target

c1, c2, c3 = st.columns([3, 3, 4])
area = c1.selectbox("Area", list(labels_by_area), format_func=labels_by_area.get, key="area_pick")
groups = list(dict.fromkeys(x["group"] for x in table.values() if x["area"] == area))
if state.get("group_pick") not in groups:
    state["group_pick"] = groups[0]
if len(groups) > 1:
    group = c2.selectbox("Cancer type", groups, key="group_pick")
    disease_col = c3
else:
    group, disease_col = groups[0], c2
ids = [i for i, x in table.items() if x["area"] == area and x["group"] == group]
if state.get("disease_pick") not in ids:
    state["disease_pick"] = ids[0]
did = disease_col.selectbox("Disease", ids, format_func=lambda i: table[i]["name"], key="disease_pick")
state["_shown"] = did
if asked != did:
    st.query_params["id"] = did
d = table[did]

st.title(d["name"])
ui.block(ui.review_line(d) + f'<p class="lead">{ui.esc(d["overview"])}</p>')
queue = {q["disease_id"]: q for q in store.synced("review_queue").get("items", [])}
if did in queue:
    reasons = "; ".join(r["text"] for r in queue[did]["reasons"][:3])
    ui.block(f"<p><mark>Newer information</mark> {ui.esc(reasons)}. The pathway below has not been updated for it yet.</p>")

tab_path, tab_guide, tab_trials, tab_lit = st.tabs(["Treatment pathway", "Guidelines", "Clinical trials", "Literature"])

with tab_path:
    with st.expander("Before you treat: workup and tests"):
        ui.block('<ul class="workup">' + "".join(f"<li>{ui.esc(w[0].upper() + w[1:])}</li>" for w in d["workup"]) + "</ul>")
    stages = list(dict.fromkeys(s["stage"] for s in d["scenarios"]))
    f1, f2 = st.columns([3, 2], vertical_alignment="bottom")
    chosen = f1.pills("Stage or setting", stages, selection_mode="multi", key=f"stage_{did}") if len(stages) > 1 else []
    word = f2.text_input("Biomarker, patient type or drug", placeholder="For example: BRCA, elderly, CAR-T", key=f"word_{did}")

    def fits(s: dict) -> bool:
        blob = " ".join([s["line"], s["population"], *s["first_choice"], *s["alternatives"], *s["evidence"], s["key_point"]]).lower()
        return (not chosen or s["stage"] in chosen) and all(w in blob for w in word.lower().split())

    shown = [s for s in d["scenarios"] if fits(s)]
    if shown:
        ui.block(ui.pathway(d, shown))
    else:
        st.info("No situation here matches those filters. Clear one to see the rest; nothing similar is substituted for you.")

    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    name = {s["id"]: f"{s['stage']}, {database.lower_first(s['line'])}: {s['population']}" for s in d["scenarios"]}
    pick = c1.selectbox("Save a situation to your list", list(name), index=None, format_func=name.get, placeholder="Choose a situation", key=f"save_{did}")
    if c2.button("Save", disabled=not pick, key=f"savebtn_{did}", width="stretch"):
        s = next(s for s in d["scenarios"] if s["id"] == pick)
        ui.save_item("Situation", f"{d['name']}: {name[pick]}", detail=database.scenario_text(s), topic=d["name"])

    st.header("Drugs on this page")
    labels = store.synced("drug_labels").get("labels", {})
    rows = []
    for x in store.disease_drugs(d):
        lab = labels.get(x["name"]) or {}
        label = ui.a(lab.get("url") or links.dailymed_search(x["name"]), f"Label {lab['label_date']}" if lab.get("label_date") else "US label")
        boxed = "<br><b>Boxed warning on US label</b>" if lab.get("boxed_warning") else ""
        rows.append([f"<b>{ui.esc(x['name'])}</b>", ui.esc(x["target"]), ui.esc(x["watch_for"]) + boxed, label])
    ui.block(ui.table(["Drug", "What it does", "Watch for", "Source"], rows))

with tab_guide:
    st.header("Where guidelines differ")
    ui.block(f'<p class="differ">{ui.esc(d["where_guidelines_differ"])}</p>')
    st.header("Guidelines to open")
    rows = []
    for g in d["guidelines"]:
        soc = store.society_for(g["society"])
        portal = ui.a(soc["url"], "Society website") if soc else ""
        note = "Link only: license bars reuse" if soc and soc["reuse"] == "link_only" else ""
        rows.append(
            [f"<b>{ui.esc(g['society'])}</b>", ui.esc(g["topic"]), ui.esc(g["year"] or "Check latest"), portal,
             ui.a(links.guideline_search(g["society"], d), "Find on PubMed"), ui.esc(note)]
        )  # fmt: skip
    ui.block(ui.table(["Society", "Topic", "Year", "Official source", "Publication", "Note"], rows))
    news = [g for g in store.guideline_updates() if did in g["diseases"]]
    if news:
        st.header("Published since 2025")
        ui.block("".join(f'<div class="day"><time>{ui.esc(g["date"])}</time><div><b>{ui.esc(g["society"])}</b> {ui.esc(g["title"])}</div></div>' for g in news))
    st.header("New guideline papers from PubMed")
    rec = store.synced("guideline_publications").get("diseases", {}).get(did)
    if rec and rec["records"]:
        st.caption(f"Collected automatically {rec['synced_at']}. Not reviewed.")
        ui.block(
            "".join(f'<div class="day"><time>{ui.esc(p["date"])}</time><div>{ui.a(p["url"], p["title"])}<br><span class="muted">{ui.esc(p["journal"])}</span></div></div>' for p in rec["records"])
        )
    elif rec:
        st.info("The last sync found no guideline papers in the past two years.")
    else:
        st.info("Not synced yet. The weekly update fills this in, or run `python -m pipelines.sync guidelines`.")
        ui.block(ui.a(links.pubmed_search(queries.pubmed_guidelines(d)), "Run this search on PubMed now"))


@st.cache_data(ttl=3600, show_spinner=False, max_entries=200)
def live_trials(cond: str, term: str, phases: tuple[str, ...], recruiting: bool):
    return sources.ctgov_search(cond, term, phases, recruiting, size=60)


@st.cache_data(ttl=3600, show_spinner=False, max_entries=200)
def live_papers(term: str, days: int):
    return sources.pubmed_articles(term, days)


with tab_trials:
    snap = store.synced("trials_snapshot").get("diseases", {}).get(did)
    if snap:
        st.caption(f"{snap['recruiting_phase2_3']} phase 2–3 trials recruiting, {snap['recruiting_phase3']} of them phase 3 (synced {snap['synced_at']}).")
    with st.form(f"trials_{did}", border=False):
        c1, c2, c3 = st.columns([3, 2, 1], vertical_alignment="bottom")
        term = c1.text_input("Drug, biomarker or keyword (optional)", placeholder="For example: antibody-drug conjugate")
        phases = c2.pills("Phase", ["1", "2", "3", "4"], selection_mode="multi", default=["2", "3"])
        go = c3.form_submit_button("Search trials", type="primary", width="stretch")
        recruiting = st.checkbox("Recruiting only", value=True)
    key = f"trials_result_{did}"
    if go:
        try:
            with st.spinner("Searching ClinicalTrials.gov"):
                st.session_state[key] = live_trials(queries.ctgov_condition(d), term.strip(), tuple(phases), recruiting)
        except sources.SourceError as exc:
            st.error(f"ClinicalTrials.gov did not answer ({exc}). Try again in a minute, or open the registry directly.")
    total, studies = st.session_state.get(key) or (len(snap["studies"]) if snap else 0, snap["studies"] if snap else [])
    if studies:
        st.caption(f"Showing the {len(studies)} most recently updated of {total}.")
        df = pd.DataFrame(studies)
        event = st.dataframe(
            df,
            column_order=["title", "phase", "status", "sponsor", "enrollment", "updated", "url"],
            column_config={
                "title": st.column_config.TextColumn("Trial", width="large"),
                "phase": "Phase",
                "status": "Status",
                "sponsor": "Sponsor",
                "enrollment": st.column_config.NumberColumn("Participants"),
                "updated": "Updated",
                "url": st.column_config.LinkColumn("Record", display_text=r"study/(.+)"),
            },
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key=f"trials_table_{did}",
        )
        if event.selection.rows:
            t = studies[event.selection.rows[0]]
            with st.container(border=True):
                st.subheader(t["title"])
                ui.block(
                    f'<div class="status"><span>{ui.a(t["url"], t["nct_id"])}</span><span>Phase {ui.esc(t["phase"])}</span><span>{ui.esc(t["status"])}</span>'
                    f"<span>Primary completion {ui.esc(t['primary_completion'] or 'not given')}</span></div><p>{ui.esc(t.get('summary', ''))}</p>"
                    f"<p><b>Interventions:</b> {ui.with_drugs('; '.join(t['interventions']) or 'not listed')}<br>"
                    f"<b>Countries:</b> {ui.esc(', '.join(t['countries']) or 'not listed')}</p>"
                )
                if st.button("Save trial", key=f"save_trial_{t['nct_id']}"):
                    ui.save_item("Trial", f"{t['nct_id']} {t['title']}", t["url"], f"Phase {t['phase']}, {t['status']}, {t['sponsor']}", d["name"])
        top = df["sponsor"].value_counts().head(8).rename_axis("sponsor").reset_index(name="trials")
        if len(top) > 2 and top["trials"].max() > 1:
            st.header("Who is running these trials")
            chart = (
                alt.Chart(top)
                .mark_bar(color=ui.color("blue"), cornerRadiusEnd=4, height=16)
                .encode(
                    x=alt.X("trials:Q", title="Trials in this list", axis=alt.Axis(tickMinStep=1, grid=False)),
                    y=alt.Y("sponsor:N", sort="-x", title=None, axis=alt.Axis(labelLimit=260)),
                    tooltip=[alt.Tooltip("sponsor:N", title="Sponsor"), alt.Tooltip("trials:Q", title="Trials")],
                )
                .properties(height=alt.Step(28))
            )
            st.altair_chart(chart, width="stretch")
    elif go:
        st.info("No trial matched. Clear the keyword, add phases or untick recruiting only.")
    else:
        st.info("Press Search trials for a live list from ClinicalTrials.gov.")
    ui.block(ui.a(links.ctgov_search(queries.ctgov_condition(d)), "Open this search on ClinicalTrials.gov"))

with tab_lit:
    with st.form(f"papers_{did}", border=False):
        c1, c2, c3, c4 = st.columns([3, 2, 1.4, 1], vertical_alignment="bottom")
        word2 = c1.text_input("Drug, biomarker or keyword (optional)", placeholder="For example: overall survival")
        kinds = {
            "All articles": "",
            "Randomized trials": "randomized controlled trial[Publication Type]",
            "Reviews and meta-analyses": "meta-analysis[Publication Type] OR systematic review[Publication Type]",
            "Guidelines": "practice guideline[Publication Type] OR guideline[Publication Type]",
        }
        kind = c2.selectbox("Type", list(kinds))
        years = c3.selectbox("Published in the last", [1, 2, 5], format_func=lambda y: f"{y} year" + ("s" if y > 1 else ""))
        go2 = c4.form_submit_button("Search papers", type="primary", width="stretch")
    key2 = f"papers_result_{did}"
    if go2:
        try:
            with st.spinner("Searching PubMed"):
                st.session_state[key2] = live_papers(queries.add_terms(queries.pubmed_disease(d), word2, kinds[kind]), years * 365)
        except sources.SourceError as exc:
            st.error(f"PubMed did not answer ({exc}). Try again in a minute, or open PubMed directly.")
    papers = st.session_state.get(key2)
    if papers:
        for n, p in enumerate(papers):
            with st.expander(f"{p['title']}  ({p['journal']}, {p['year']})"):
                st.text(p["abstract"] or "No abstract on PubMed.")
                b1, b2, _ = st.columns([1, 1, 4])
                b1.link_button("PubMed", p["url"], width="stretch")
                if b2.button("Save paper", key=f"save_paper_{did}_{p['pmid']}_{n}", width="stretch"):
                    ui.save_item("Paper", p["title"], p["url"], f"{p['journal']} {p['year']}, PMID {p['pmid']}", d["name"])
    elif papers == []:
        st.info("No paper matched. Widen the years or clear the keyword.")
    else:
        st.info("Press Search papers for the most relevant recent articles from PubMed.")
    ui.block(ui.a(links.pubmed_search(queries.pubmed_disease(d)), "Open this search on PubMed"))
