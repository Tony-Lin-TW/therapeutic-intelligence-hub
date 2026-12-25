# Changelog

## 2.0.0

Rebuilt from the MSC-Tracker prototype.

**Fixed**

- `sync_guidelines.py` crashed on its first record (`gk` and `registry` were undefined inside `fetch_pubmed_guidelines`).
- Hematology never appeared: the playbook used `heme`, the pipeline and trees used `hematology`.
- Five of the eleven tumor groups had no guideline query, and `skin_cns_sarcoma` did not match the registry's `skin`, `cns` and `sarcoma`.
- Automatic regimen cards were saved under `group|default`, a key the app never looked up.
- When no regimen matched, the app showed one from another stage or biomarker. It now says that nothing matches.
- The classifier read the English word "met" as the MET gene and "learning" as ARNI. Keyword classification was removed.
- PubMed searches were fixed to 2025–2026 and, in the live search, ignored their date limit.
- Duplicate guideline selector and registry table on one tab; mixed-language disclaimer and digests.
- Trial and article text went into the page as raw HTML.
- The vault and field notes were written to the server, so every visitor of a public app would have shared them.

**Changed**

- `cancer_playbook.json`, `regimen_cards.json`, `guideline_trees.json` and `guideline_registry.json` became one YAML file per tumor group or area.
- NCCN category labels were removed because of NCCN's license.

**Added**

- 13 non-oncology areas, drug and therapy explanations, approvals and guideline timelines, review queue, search, database, agent tools, tests and GitHub Actions.
