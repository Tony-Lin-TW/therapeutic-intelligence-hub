"""Build outgoing links. Trial names link to a live search, never to an identifier typed from memory."""

from __future__ import annotations

import re
from urllib.parse import quote_plus

_GENERIC = re.compile(
    r"\b(guidance|guidelines?|consensus|data|cohort|practice|series|meta-analysis|registry|strategy|database|"
    r"experience|criteria|trials|see |classification|definition|risk score|milestones|grade)\b",
    re.I,
)


def is_trial_name(text: str) -> bool:
    if _GENERIC.search(text):
        return False
    return bool(re.search(r"\d", text) or re.search(r"[A-Z]{3,}", text) or re.search(r"[a-z][A-Z]", text))


def pubmed_search(term: str) -> str:
    return "https://pubmed.ncbi.nlm.nih.gov/?term=" + quote_plus(term)


def trial_link(trial: str, disease: dict) -> str:
    return pubmed_search(f"{trial} {disease['search_terms'][0]}")


def ctgov_search(condition: str, term: str = "") -> str:
    url = "https://clinicaltrials.gov/search?cond=" + quote_plus(condition)
    return url + ("&term=" + quote_plus(term) if term else "")


def dailymed_search(drug: str) -> str:
    return "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=" + quote_plus(drug)


def guideline_search(society: str, disease: dict) -> str:
    term = " OR ".join(f'"{t}"[ti]' for t in disease["search_terms"])
    return pubmed_search(f"({term}) AND guideline[ti] AND ({society.split('/')[0]})")
