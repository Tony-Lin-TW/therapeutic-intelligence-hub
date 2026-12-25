import json

import streamlit as st
import ui

FIELDS = ("kind", "title", "url", "detail", "topic", "saved_on")


def to_markdown(items: list[dict]) -> str:
    lines = ["# Saved items", ""]
    for x in items:
        lines += [f"## {x['title']}", f"{x['kind']}, {x['topic'] or 'general'}, saved {x['saved_on']}", "", x["detail"], x["url"], ""]
    return "\n".join(lines)


def read_upload(raw: bytes) -> list[dict]:
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, list) or not all(isinstance(x, dict) and x.get("title") for x in data):
        raise ValueError
    return [{k: str(x.get(k) or "")[:5000] for k in FIELDS} for x in data[:1000]]


st.title("Saved")
st.write("Your list stays in this browser session and is never stored on the server. Download it to keep it, and load the file next time.")
items = ui.saved()

with st.form("note", clear_on_submit=True, border=True):
    st.subheader("Add a note or open question")
    title = st.text_input("Question or insight", help="Never enter names, dates of birth or anything else that identifies a patient.")
    detail = st.text_area("Details and source")
    if st.form_submit_button("Save note"):
        if title.strip():
            ui.save_item("Note", title.strip(), detail=detail.strip())
        else:
            st.info("Write a question or insight first.")

if items:
    c1, c2, c3 = st.columns(3)
    c1.download_button("Download as Markdown", to_markdown(items), "saved-items.md", "text/markdown", width="stretch")
    c2.download_button("Download as JSON", json.dumps(items, ensure_ascii=False, indent=1), "saved-items.json", "application/json", width="stretch")
    if c3.button("Clear list", width="stretch"):
        items.clear()
        st.rerun()
    for n, x in enumerate(items):
        with st.container(border=True):
            left, right = st.columns([6, 1])
            with left:
                link = f"<br>{ui.a(x['url'], 'Open source')}" if x["url"] else ""
                ui.block(f"<b>{ui.esc(x['title'])}</b><br><span class='muted'>{ui.esc(x['kind'])}, {ui.esc(x['saved_on'])}</span><br>{ui.esc(x['detail'])}{link}")
            if right.button("Remove", key=f"remove_{n}", width="stretch"):
                items.pop(n)
                st.rerun()
else:
    st.info("Nothing saved yet. Use Save on a pathway, trial or paper.")

up = st.file_uploader("Load a saved JSON file", type="json", key="load_saved")
if up and st.session_state.get("_loaded") != up.file_id:
    st.session_state["_loaded"] = up.file_id
    try:
        new = [x for x in read_upload(up.getvalue()) if x["title"] not in {i["title"] for i in items}]
    except (ValueError, UnicodeDecodeError):
        st.error("That file is not a saved list from this app. Choose the JSON file you downloaded here.")
    else:
        items.extend(new)
        st.rerun()
