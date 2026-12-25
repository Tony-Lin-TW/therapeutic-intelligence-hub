# Data format

## Diseases: `data_seed/diseases/**/*.yaml`

```yaml
area: oncology
area_label: Oncology
group: Breast cancer
diseases:
  - id: breast-her2                 # permanent; used in links
    name: HER2-positive breast cancer
    also_known_as: [ERBB2]          # helps search
    search_terms: [HER2-positive breast cancer, breast cancer]   # used for PubMed and ClinicalTrials.gov
    overview: Two or three sentences for a newcomer.
    workup: [What to test before treating]
    guidelines:
      - {society: ESMO, topic: Early breast cancer, year: 2026}  # year: null means "check latest"
    where_guidelines_differ: The main disagreement, and why.
    review: {status: draft, last_checked: '2026-12-25', reviewer: null}   # draft or expert_reviewed
    scenarios:
      - id: breast-her2-04
        stage: Early
        line: Post-neoadjuvant
        population: Residual invasive disease
        first_choice: [Option A, Option B]    # real alternatives, not a ranking
        alternatives: [Option C]
        evidence: [DESTINY-Breast05]          # trial names become PubMed searches
        fda_dates: ['2026-05-15']             # must exist in approvals.yaml
        key_point: One practical sentence.
```

Drug names in any text are recognized through `drugs.yaml` and get a hover note automatically.

## Other curated files

| File | Content |
| --- | --- |
| `drugs.yaml` | Generic name, target, main risks, modality |
| `modalities.yaml`, `cell_therapy.yaml` | How each therapy class works; cell and gene products |
| `approvals.yaml` | FDA actions since January 2025 with source |
| `guideline_updates.yaml` | Guideline publication dates |
| `societies.yaml` | Links and reuse rules per society |
| `glossary.yaml` | Abbreviations |

## Synced files: `data_curated/`

`guideline_publications.json`, `trials_snapshot.json`, `drug_labels.json`, `approvals_feed.json`, `review_queue.json`, `manifest.json`.

`knowledge.db` and `knowledge.jsonl` are built from all of the above and are not committed. The latest build is attached to the `data-latest` release.
