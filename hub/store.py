"""Load the curated YAML (data_seed) and the auto-synced JSON (data_curated)."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "data_seed"
CURATED = ROOT / "data_curated"

_Loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def read_yaml(path: Path):
    return yaml.load(path.read_text(encoding="utf-8"), Loader=_Loader)  # noqa: S506 (a safe loader, in C when available)


def read_json(path: Path, default):
    """Return parsed JSON, or the default when the file is missing or damaged."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write_json(path: Path, payload) -> None:
    """Write through a temporary file so a crash never leaves half a file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)


@lru_cache(maxsize=1)
def diseases() -> dict[str, dict]:
    """All diseases keyed by id. Each carries its area, area_label and group."""
    out: dict[str, dict] = {}
    for path in sorted((SEED / "diseases").rglob("*.yaml")):
        doc = read_yaml(path)
        for d in doc["diseases"]:
            if d["id"] in out:
                raise ValueError(f"Duplicate disease id {d['id']} in {path}")
            out[d["id"]] = {
                **d,
                "area": doc["area"],
                "area_label": doc["area_label"],
                "group": doc["group"],
                "file": str(path.relative_to(ROOT)),
            }
    return out


@lru_cache(maxsize=1)
def areas() -> dict[str, str]:
    labels = {d["area"]: d["area_label"] for d in diseases().values()}
    return {k: labels[k] for k in sorted(labels, key=lambda k: (k != "oncology", labels[k]))}


@lru_cache(maxsize=1)
def drugs() -> list[dict]:
    return read_yaml(SEED / "drugs.yaml")


@lru_cache(maxsize=1)
def modalities() -> dict[str, dict]:
    return read_yaml(SEED / "modalities.yaml")


@lru_cache(maxsize=1)
def cell_therapy() -> dict[str, dict]:
    return read_yaml(SEED / "cell_therapy.yaml")


@lru_cache(maxsize=1)
def approvals() -> list[dict]:
    return sorted(read_yaml(SEED / "approvals.yaml"), key=lambda a: a["date"], reverse=True)


@lru_cache(maxsize=1)
def guideline_updates() -> list[dict]:
    return sorted(read_yaml(SEED / "guideline_updates.yaml"), key=lambda g: g["date"], reverse=True)


@lru_cache(maxsize=1)
def societies() -> dict[str, dict]:
    return {s["id"]: s for s in read_yaml(SEED / "societies.yaml")}


@lru_cache(maxsize=1)
def glossary() -> list[dict]:
    return read_yaml(SEED / "glossary.yaml")


def society_for(label: str) -> dict | None:
    """Match a guideline label such as 'ACC/AHA' or 'ESGO' to a society record."""
    table = societies()
    if label in table:
        return table[label]
    if {"AHA", "ACC"} & set(re.split(r"[/ ]", label)):
        return table["AHA/ACC"]
    for part in re.split(r"[/ ]", label):
        if part in table:
            return table[part]
    return None


# --- Drug recognition -------------------------------------------------------

_ALIASES = {
    "trastuzumab deruxtecan": ["t-dxd"],
    "trastuzumab emtansine": ["t-dm1"],
    "datopotamab deruxtecan": ["dato-dxd"],
    "insulin icodec": ["icodec"],
    "insulin efsitora": ["efsitora"],
    "axicabtagene ciloleucel": ["axi-cel"],
    "tisagenlecleucel": ["tisa-cel"],
    "lisocabtagene maraleucel": ["liso-cel"],
}


@lru_cache(maxsize=1)
def _drug_index() -> tuple[re.Pattern, dict[str, dict]]:
    lookup: dict[str, dict] = {}
    first_words: dict[str, list[dict]] = {}
    for d in drugs():
        name = d["name"].lower()
        lookup[name] = d
        for alias in _ALIASES.get(name, []):
            lookup[alias] = d
        first = name.split()[0]
        if first != name:
            first_words.setdefault(first, []).append(d)
    for first, owners in first_words.items():
        # "ciltacabtagene" is unambiguous; "trastuzumab" is not, because the plain antibody exists.
        if len(owners) == 1 and len(first) > 9 and first not in lookup:
            lookup[first] = owners[0]
    names = sorted(lookup, key=len, reverse=True)
    pattern = re.compile(r"(?<![\w-])(" + "|".join(map(re.escape, names)) + r")(?![\w])", re.I)
    return pattern, lookup


def drug_pattern() -> re.Pattern:
    return _drug_index()[0]


def drug_by_name(name: str) -> dict | None:
    return _drug_index()[1].get(name.strip().lower())


def find_drugs(text: str) -> list[dict]:
    """Drugs mentioned in a text, in order of appearance, without repeats."""
    pattern, lookup = _drug_index()
    seen: dict[str, dict] = {}
    for m in pattern.finditer(text):
        d = lookup[m.group(1).lower()]
        seen.setdefault(d["name"], d)
    return list(seen.values())


def disease_drugs(d: dict) -> list[dict]:
    text = " ; ".join(" ; ".join(s["first_choice"] + s["alternatives"]) for s in d["scenarios"])
    return find_drugs(text)


@lru_cache(maxsize=1)
def drug_usage() -> dict[str, list[str]]:
    """Drug name -> disease ids where a scenario mentions it."""
    out: dict[str, list[str]] = {}
    for did, d in diseases().items():
        for drug in disease_drugs(d):
            out.setdefault(drug["name"], []).append(did)
    return out


# --- Auto-synced data -------------------------------------------------------


def synced(name: str, default=None):
    """Read data_curated/<name>.json."""
    return read_json(CURATED / f"{name}.json", {} if default is None else default)


def modality_label(key: str) -> str:
    top, _, sub = key.partition(".")
    if top == "cell_therapy":
        return "Cell therapy: " + cell_therapy().get(sub, {}).get("label", sub)
    m = modalities().get(top, {})
    return m.get("subclasses", {}).get(sub, {}).get("label", key)
