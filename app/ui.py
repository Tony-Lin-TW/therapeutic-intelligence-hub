"""Shared interface pieces. All text that reaches HTML goes through esc()."""

from __future__ import annotations

import html
import re
from datetime import date, timedelta
from pathlib import Path

import streamlit as st

from hub import links, store

_PALETTES = {
    "light": {
        "ink": "#16243B", "muted": "#54647A", "line": "#C9D3E0", "paper": "#FFFFFF", "blue": "#2457C5",
        "link": "#1D4AAD", "marker": "#FFE07A", "marker-ink": "#2B2200",
    },
    "dark": {
        "ink": "#E7EDF6", "muted": "#A9B7CA", "line": "#35455D", "paper": "#121A26", "blue": "#7FA4F5",
        "link": "#9DBAFA", "marker": "#6B5200", "marker-ink": "#FFF0B5",
    },
}  # fmt: skip


def theme() -> str:
    return "dark" if st.context.theme.type == "dark" else "light"


def color(name: str) -> str:
    return _PALETTES[theme()][name]


def inject_css() -> None:
    tokens = ";".join(f"--{k}:{v}" for k, v in _PALETTES[theme()].items())
    css = (Path(__file__).parent / "style.css").read_text(encoding="utf-8")
    st.html(f"<style>:root{{{tokens}}}\n{css}</style>")


def esc(text) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


def block(markup: str) -> None:
    st.html(f'<div class="tih">{markup}</div>')


def a(url: str, label: str) -> str:
    """Link with an allow-listed scheme, so data from outside cannot inject javascript: links."""
    if not str(url).startswith(("https://", "http://")):
        return esc(label)
    return f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer">{esc(label)}</a>'


def with_drugs(text: str) -> str:
    """Escape text and add a hover note (what it is, what to watch) to each known drug."""
    out, pos = [], 0
    for m in store.drug_pattern().finditer(text):
        d = store.drug_by_name(m.group(1))
        out.append(esc(text[pos : m.start()]))
        tip = f"{d['name']}: {d['target']}. Watch for: {d['watch_for']}"
        out.append(f'<abbr class="drug" title="{esc(tip)}">{esc(m.group(1))}</abbr>')
        pos = m.end()
    return "".join(out) + esc(text[pos:])


def month(iso: str) -> str:
    """'2026-05-15' -> 'May 2026'. Year-only dates are returned unchanged."""
    m = re.match(r"(\d{4})-(\d\d)", str(iso))
    return date(int(m[1]), int(m[2]), 1).strftime("%b %Y") if m else str(iso)


def is_new(iso: str, days: int = 365) -> bool:
    return str(iso) >= (date.today() - timedelta(days=days)).isoformat()


def _bullets(items: list[str]) -> str:
    return "<ul>" + "".join(f"<li>{with_drugs(i)}</li>" for i in items) + "</ul>"


def pathway(d: dict, scenarios: list[dict]) -> str:
    """The treatment pathway: scenarios grouped by stage along a rail."""
    groups: dict[str, list[dict]] = {}
    for s in scenarios:
        groups.setdefault(s["stage"], []).append(s)
    parts = []
    for stage, rows in groups.items():
        stops = []
        for s in rows:
            new = max((x for x in s["fda_dates"] if is_new(x)), default=None)
            tag = f" <mark>New {month(new)}</mark>" if new else ""
            proof = [a(links.trial_link(t, d), t) if links.is_trial_name(t) else esc(t) for t in s["evidence"]]
            for when in s["fda_dates"]:
                hit = next((x for x in store.approvals() if x["date"] == when and x["disease"] == d["id"]), None)
                hit = hit or next(x for x in store.approvals() if x["date"] == when)
                proof.append(a(hit["url"], f"FDA {month(when)}"))
            stops.append(
                f'<div class="stop"><div><span class="line">{esc(s["line"])}{tag}</span>{esc(s["population"])}</div>'
                f'<div class="first"><span class="phone-label">First choice</span>{_bullets(s["first_choice"])}</div>'
                f'<div><span class="phone-label">Alternatives</span>{_bullets(s["alternatives"]) or ""}</div>'
                f'<div class="note">{with_drugs(s["key_point"])}</div>' + (f'<div class="proof">Evidence: {", ".join(proof)}</div>' if proof else "") + "</div>"
            )
        parts.append(f'<section class="stage"><h3>{esc(stage)}</h3><div class="cols"><span>Situation</span><span>First choice</span><span>Alternatives</span></div>{"".join(stops)}</section>')
    return "".join(parts)


def table(headers: list[str], rows: list[list[str]]) -> str:
    """Rows must already be escaped or built with a()/with_drugs()."""
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="scroll"><table class="plain"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def review_line(d: dict) -> str:
    r = d["review"]
    signed = r["status"] == "expert_reviewed"
    state = f"<span><b>{'Reviewed by ' + esc(r['reviewer']) if signed else 'Draft, awaiting clinician review'}</b></span>"
    return f'<div class="status"><span>{esc(d["group"])}</span>{state}<span>{"Checked" if signed else "Drafted"} {esc(r["last_checked"])}</span></div>'


def approval_row(x: dict) -> str:
    text = f"<b>{esc(x['brand'])}</b> ({with_drugs(x['generic'])}). {esc(x['use'])}. {a(x['url'], x['source'])}"
    return f'<div class="day"><time>{esc(x["date"])}</time><div>{text}</div></div>'


# --- Saved items live in the visitor's own session, never on the server ------


def saved() -> list[dict]:
    return st.session_state.setdefault("saved", [])


def save_item(kind: str, title: str, url: str = "", detail: str = "", topic: str = "") -> None:
    item = {"kind": kind, "title": title, "url": url, "detail": detail, "topic": topic, "saved_on": date.today().isoformat()}
    if any(x["kind"] == kind and x["title"] == title for x in saved()):
        st.toast("Already in your saved list")
        return
    saved().insert(0, item)
    st.toast("Saved. Download your list before you close the browser.")


def disclaimer() -> None:
    st.divider()
    block(
        '<p class="foot">For education and literature tracking only. This is not medical advice, a prescribing guide or a reimbursement '
        "decision. Treatment, dosing and companion diagnostics must follow a qualified clinician, the current official guideline, the "
        "approved product label and local regulations. No doses are given here by design.</p>"
    )
