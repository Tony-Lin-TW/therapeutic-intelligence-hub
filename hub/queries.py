"""Search strings for PubMed and ClinicalTrials.gov."""

from __future__ import annotations


def pubmed_disease(d: dict, field: str = "Title/Abstract") -> str:
    return "(" + " OR ".join(f'"{t}"[{field}]' for t in d["search_terms"]) + ")"


def pubmed_guidelines(d: dict) -> str:
    """Title match keeps out papers that only mention the disease in passing."""
    return (
        f'{pubmed_disease(d, "Title")} AND ("practice guideline"[Publication Type] OR "guideline"[Publication Type] OR guideline*[Title] OR "consensus statement"[Title] OR "living guideline"[Title])'
    )


def ctgov_condition(d: dict) -> str:
    return " OR ".join(f'"{t}"' if " " in t else t for t in d["search_terms"])


def add_terms(base: str, *terms: str, joiner: str = "AND") -> str:
    extra = [t.strip() for t in terms if t and t.strip()]
    return base if not extra else f"({base}) " + " ".join(f"{joiner} ({t})" for t in extra)
