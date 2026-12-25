# Therapeutic Intelligence Hub

How diseases are treated, by clinical situation, in plain English. For students, clinicians and anyone moving into an unfamiliar field.

![HER2-positive breast cancer pathway](docs/images/pathway.png)

- **154 diseases, 736 clinical situations** across 14 areas: first choice, alternatives, key trials and one practical point each
- **Where guidelines differ** for every disease, with links to the official sources
- **469 drugs** explained by mechanism and main risks, and **71 cell and gene products** by regulator
- **Live search** of ClinicalTrials.gov and PubMed on every disease page
- **Weekly automatic update** from PubMed, ClinicalTrials.gov and openFDA
- **One SQLite database and ready-made tool functions** for language models and agents

> **Not medical advice.** The pathways were drafted with AI help. FDA approval dates since January 2025 were checked against FDA's lists on 25 December 2026; the other clinical text has **not yet been signed off by clinicians**. Every page shows its review status. There are no doses, by design.

## Run it

```bash
git clone https://github.com/Tony-Lin-TW/therapeutic-intelligence-hub.git
cd therapeutic-intelligence-hub
pip install -r requirements.txt
streamlit run app/app.py
```

Python 3.10 or newer. To put it online for free, connect the repository to [Streamlit Community Cloud](https://streamlit.io/cloud) and choose `app/app.py`.

## Fill and update the data

```bash
python -m pipelines.sync                              # everything; takes several minutes
python -m pipelines.sync --only breast-tnbc guidelines trials   # a quick try
```

On GitHub, `.github/workflows/update-data.yml` does this every Monday. Run it once by hand after your first push: **Actions, Weekly data update, Run workflow**. Optional repository secrets make it faster: `NCBI_API_KEY`, `NCBI_EMAIL`, `OPENFDA_API_KEY`.

| Changes by itself | Changes only when a person edits it |
| --- | --- |
| Guideline papers, recruiting trials, US label dates and boxed warnings, new FDA actions, the review queue | Pathways, drug descriptions, guideline comparisons |

When the sync finds a newer guideline or approval, the disease is flagged on its page and listed under **What's new, Needs review**.

## Where things are

```
app/            Streamlit interface
hub/            Library: data loading, search, API clients, database, agent tools
pipelines/      sync.py (automatic updates) and validate.py (content checks)
data_seed/      Curated content in YAML. Edit this.
data_curated/   Synced data in JSON. Do not edit; the next sync overwrites it.
docs/           Data format and agent guide
```

To correct or add clinical content, see [CONTRIBUTING.md](CONTRIBUTING.md). To connect a language model, see [docs/AGENTS.md](docs/AGENTS.md).

## Licenses and limits

- Code: MIT. Curated text in `data_seed`: CC BY 4.0. Font: SIL Open Font License.
- NCCN and ESC forbid reuse of their guideline content in software and AI tools without a license. This project **only links** to them. Do not paste their recommendations, categories or classes into `data_seed`.
- PubMed abstracts are shown live and never stored, because publishers hold the copyright.
- Approvals are US-centered. Check local approval and reimbursement elsewhere.
- Saved items stay in the visitor's browser session. Never enter patient identifiers.

**Maintainers and conflicts of interest:** _list each maintainer, employer and any relationship with companies whose products appear here._
