from collections import Counter

import altair as alt
import pandas as pd
import streamlit as st
import ui

from hub import store

table = store.diseases()
CHART_FROM = "2025-07-01"
labels = {"all": "All areas", **store.areas()}

st.title("What's new")
manifest = store.synced("manifest")
st.caption(f"Automatic sync last ran {manifest['generated_at']}." if manifest.get("generated_at") else "Curated list checked 25 December 2026. The automatic sync has not run yet.")
area = st.selectbox("Area", list(labels), format_func=labels.get, key="upd_area")


def in_area(did) -> bool:
    return area == "all" or (did in table and table[did]["area"] == area)


tab_a, tab_g, tab_q = st.tabs(["US approvals", "Guidelines", "Needs review"])

with tab_a:
    rows = [x for x in store.approvals() if in_area(x["disease"])]
    if rows:
        # Oncology label expansions are complete only from July 2025, so earlier months would look falsely quiet.
        counts = Counter(x["date"][:7] for x in rows if x["date"] >= CHART_FROM)
        months = pd.period_range(CHART_FROM[:7], max(x["date"][:7] for x in store.approvals()), freq="M").astype(str)
        df = pd.DataFrame({"month": pd.to_datetime([m + "-01" for m in months]), "n": [counts.get(m, 0) for m in months]})
        st.header("Approvals per month")
        st.caption("All new drugs, plus new uses in oncology. New uses outside oncology are only partly covered.")
        chart = (
            alt.Chart(df)
            .mark_bar(color=ui.color("blue"), cornerRadiusEnd=4)
            .encode(
                x=alt.X("yearmonth(month):O", title=None, axis=alt.Axis(format="%b %Y", labelAngle=0, labelOverlap="greedy")),
                y=alt.Y("n:Q", title="Approvals", axis=alt.Axis(tickMinStep=1, gridOpacity=0.4)),
                tooltip=[alt.Tooltip("month:T", title="Month", format="%B %Y"), alt.Tooltip("n:Q", title="Approvals")],
            )
            .properties(height=200)
        )
        st.altair_chart(chart, width="stretch")
        ui.block("".join(map(ui.approval_row, rows)))
    else:
        st.info("No approval recorded for this area since January 2025.")
    feed = store.synced("approvals_feed")
    if feed.get("items"):
        st.header("Picked up automatically from Drugs@FDA")
        st.caption("Not yet reviewed or linked to a pathway. Cell and gene products are not part of this feed.")
        out = []
        for x in feed["items"][:60]:
            text = f"<b>{ui.esc(x['brand'])}</b> ({ui.esc(x['generic'])}), {ui.esc(x['sponsor'])}. {ui.esc(x['kind'])}. {ui.a(x['url'], 'Drugs@FDA')}"
            out.append(f'<div class="day"><time>{ui.esc(x["date"])}</time><div>{text}</div></div>')
        ui.block("".join(out))

with tab_g:
    rows = [g for g in store.guideline_updates() if any(map(in_area, g["diseases"]))]
    if not rows:
        st.info("No guideline publication recorded for this area since January 2025.")
    out = []
    for g in rows:
        soc = store.society_for(g["society"])
        where = "; ".join(table[i]["name"] for i in g["diseases"])
        link = ui.a(soc["url"], "Society website") if soc else ""
        out.append(f'<div class="day"><time>{ui.esc(g["date"])}</time><div><b>{ui.esc(g["society"])}</b> {ui.esc(g["title"])}. {link}<br><span class="muted">{ui.esc(where)}</span></div></div>')
    ui.block("".join(out))

with tab_q:
    st.write("Diseases where the sync found something newer than the last human check. The text of a pathway only changes when a person edits it.")
    queue = store.synced("review_queue")
    items = [q for q in queue.get("items", []) if in_area(q["disease_id"])]
    if not queue:
        st.info("The queue fills after the first sync.")
    elif not items:
        st.success("Nothing is waiting for review in this area.")
    for q in items:
        with st.expander(f"{q['name']} ({len(q['reasons'])})"):
            for r in q["reasons"]:
                ui.block(ui.esc(r["text"]) + " " + " ".join(ui.a(u, f"[{n}]") for n, u in enumerate(r["links"], 1)))
            st.caption(f"Edit {q['file']}")
