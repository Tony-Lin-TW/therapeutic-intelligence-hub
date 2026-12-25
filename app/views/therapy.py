import streamlit as st
import ui

from hub import links, store

PAGES = st.session_state["_pages"]
table = store.diseases()
usage = store.drug_usage()

st.title("How therapies work")
top = {"cell_therapy": "Cell and gene products", **{k: v["label"] for k, v in store.modalities().items()}}
asked = st.query_params.get("type")
if asked in top and "therapy_top" not in st.session_state:
    st.session_state["therapy_top"] = asked
choice = st.pills("Type of therapy", list(top), format_func=top.get, default=None if "therapy_top" in st.session_state else "cell_therapy", required=True, key="therapy_top")
st.query_params["type"] = choice

is_cell = choice == "cell_therapy"
if is_cell:
    subs = store.cell_therapy()
    ui.block('<p class="lead">Living cells and gene-based products, listed with the regulators that have licensed them. Investigational products are labeled as such.</p>')
else:
    subs = store.modalities()[choice]["subclasses"]
    ui.block(f'<p class="lead">{ui.esc(store.modalities()[choice]["summary"])}</p>')

sub = st.selectbox("Class", list(subs), format_func=lambda k: subs[k]["label"], key=f"sub_{choice}")
info = subs[sub]
c1, c2, c3 = st.columns(3, gap="large")
for col, title, key in ((c1, "How it works", "how_it_works"), (c2, "What to watch for", "watch_for"), (c3, "Where it is going", "where_it_is_going")):
    with col:
        st.subheader(title)
        st.write(info[key])

if is_cell:
    st.header("Products")
    ui.block(
        ui.table(
            ["Product", "Cell or vector", "Regulator", "Use"],
            [[f"<b>{ui.esc(p['brand'])}</b><br>{ui.esc(p['generic'])}", ui.esc(p["cell_type"]), ui.esc(p["regulators"]), ui.esc(p["use"])] for p in info["products"]],
        )
    )
    related = sorted({i for p in info["products"] for i in p["diseases"]}, key=lambda i: table[i]["name"])
else:
    drugs = [x for x in store.drugs() if x["modality"] == f"{choice}.{sub}"]
    st.header("Drugs in this class")
    word = st.text_input("Filter by name or target", placeholder="For example: BTK, PD-1, SGLT2", key=f"filter_{choice}_{sub}") if len(drugs) > 12 else ""
    drugs = [x for x in drugs if word.lower() in f"{x['name']} {x['target']}".lower()]
    if not drugs:
        st.info("No drug in this class matches that filter.")
    else:
        rows = []
        for x in drugs:
            used = "; ".join(table[i]["name"] for i in usage.get(x["name"], [])[:5]) or "Not in a pathway yet"
            rows.append([f"<b>{ui.esc(x['name'])}</b><br>{ui.a(links.dailymed_search(x['name']), 'US label')}", ui.esc(x["target"]), ui.esc(x["watch_for"]), ui.esc(used)])
        ui.block(ui.table(["Drug", "What it does", "Watch for", "Used in"], rows))
    related = sorted({i for x in drugs for i in usage.get(x["name"], [])}, key=lambda i: table[i]["name"])

if related:
    st.header("Read the pathways")
    cols = st.columns(3)
    for n, i in enumerate(related[:30]):
        with cols[n % 3]:
            st.page_link(PAGES["disease"], label=table[i]["name"], query_params={"id": i})
st.header("Search further")
ui.block(ui.a(links.ctgov_search("", info["trial_query"]), "Trials on ClinicalTrials.gov") + "&emsp;" + ui.a(links.pubmed_search(info["pubmed_query"]), "Papers on PubMed"))
