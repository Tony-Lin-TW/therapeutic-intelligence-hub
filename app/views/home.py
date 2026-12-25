import streamlit as st
import ui

from hub import database, store

PAGES = st.session_state["_pages"]
table = store.diseases()

st.title("What are you treating?")
query = st.text_input(
    "Search",
    placeholder="Try: HER2-positive residual disease, HFpEF with obesity, FcRn blocker, Casgevy",
    label_visibility="collapsed",
    key="q",
)

if query.strip():
    hits = database.search(query, limit=25)
    if not hits:
        st.info("Nothing matched. Try a disease, a generic drug name or a biomarker, or browse below.")
    else:
        # Scenarios of one disease are grouped, so one disease cannot fill the page.
        by_disease: dict[str, list[dict]] = {}
        other = []
        for h in hits:
            if h["disease_id"] and h["kind"] in ("scenario", "disease"):
                by_disease.setdefault(h["disease_id"], []).append(h)
            else:
                other.append(h)
        left, right = st.columns([3, 2], gap="large")
        with left:
            st.subheader("Treatment pathways")
            if not by_disease:
                st.caption("No pathway mentions this. See the drugs and terms found.")
            for did, group in list(by_disease.items())[:6]:
                d = table[did]
                st.page_link(PAGES["disease"], label=f"**{d['name']}**", query_params={"id": did})
                ids = [h["id"].split(":", 1)[1] for h in group if h["kind"] == "scenario"][:3]
                rows = [s for s in d["scenarios"] if s["id"] in ids]
                lines = "".join(
                    f'<div class="hit"><b>{ui.esc(s["stage"])}, {ui.esc(database.lower_first(s["line"]))}.</b> {ui.esc(s["population"])}<br>{ui.with_drugs("; or ".join(s["first_choice"]))}</div>'
                    for s in rows
                )
                ui.block(lines or f'<div class="hit">{ui.esc(d["overview"])}</div>')
        with right:
            st.subheader("Drugs, products and terms")
            if not other:
                st.caption("No drug, product or glossary entry matched.")
            ui.block("".join(f'<div class="hit"><h4>{ui.esc(h["title"])}</h4>{ui.esc(h["body"])}</div>' for h in other[:8]))
else:
    n = sum(len(d["scenarios"]) for d in table.values())
    ui.block(
        f'<p class="lead">Treatment options for {n} clinical situations across {len(table)} diseases, in plain English, each linked to its '
        "trials, guidelines and live registries. <mark>Highlighted</mark> means a US approval changed the picture in the last 12 months.</p>"
    )
    st.space("small")
    labels = store.areas()
    area = st.pills("Browse by area", list(labels), format_func=labels.get, default="oncology", required=True, key="area")
    groups: dict[str, list[dict]] = {}
    for d in table.values():
        if d["area"] == area:
            groups.setdefault(d["group"], []).append(d)
    fresh = {a["disease"] for a in store.approvals() if ui.is_new(a["date"])}
    names = list(groups)

    def link(d: dict) -> None:
        label = d["name"] + (" :yellow-background[New]" if d["id"] in fresh else "")
        st.page_link(PAGES["disease"], label=label, query_params={"id": d["id"]})

    if len(names) == 1:
        cols = st.columns(3)
        for i, d in enumerate(groups[names[0]]):
            with cols[i % 3]:
                link(d)
    else:
        cols = st.columns(3, gap="medium")
        # Longest groups first into the shortest column keeps the index compact.
        height = [0, 0, 0]
        for g in sorted(names, key=lambda g: -len(groups[g])):
            c = height.index(min(height))
            height[c] += len(groups[g]) + 2
            with cols[c]:
                st.subheader(g)
                for d in groups[g]:
                    link(d)
    st.divider()
    st.subheader("Latest US approvals")
    rows = [a for a in store.approvals() if a["disease"] and table[a["disease"]]["area"] == area][:5]
    ui.block("".join(map(ui.approval_row, rows)) or "<p>No entry for this area since January 2025.</p>")
    st.page_link(PAGES["updates"], label="See all updates")
