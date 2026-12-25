# Contributing

Corrections from clinicians, pharmacists and researchers are the most valuable contribution.

## Fix or add a clinical situation

1. Open the YAML file named under the disease in `data_seed/diseases/`.
2. Edit it. The format is in [docs/DATA.md](docs/DATA.md).
3. Update `review.last_checked`. If you are qualified to sign off the whole disease, set `status: expert_reviewed` and `reviewer: Your Name, role`.
4. Run `python -m pipelines.validate` and `pytest`, then open a pull request with your source and any conflict of interest.

## Rules

- Write in your own words, in plain English. Do not copy guideline text, tables or algorithms.
- Never add NCCN or ESC recommendations, categories or classes. Their licenses forbid it.
- No doses. Link to the label instead.
- Name a trial only if it supports the statement. Add an FDA date only if it is in `data_seed/approvals.yaml`.
- Describe competing products evenly, and say what is uncertain.
- No patient information, ever.
