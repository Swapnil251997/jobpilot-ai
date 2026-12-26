# 🧭 JobPilot AI — a conversational co-pilot for my own job search

> Ask your job search questions in plain English. JobPilot turns them into SQL, scores job descriptions
> against your resume with NLP, predicts which applications are likely to be shortlisted, and tells you what
> to do next.

I built this because I was applying to Business Analyst roles across Naukri, LinkedIn, Greenhouse and
referrals, and tracking everything in spreadsheets. I wanted answers to real questions — *which channel
actually works for me? which resume variant should I send? what should I apply to today?* — without writing a
new pivot table every time.

**Stack:** Python · SQLite (SQL with CTEs and window functions) · pandas · scikit-learn · Google Gemini (LLM) · Streamlit

![Chat](docs/img/chat.png)

---

## What it does

| Feature | How it works | Skill shown |
|---|---|---|
| **Ask your data in English** | LLM text-to-SQL over a star-schema warehouse, with 3-layer guardrails and one self-correction retry. Remembers context, so follow-ups like *"now only for Pune"* work | Conversational AI, prompt engineering, SQL |
| **JD Matcher** | Paste a job description → match score (0-100), the skills you already show, must-have gaps, and honest resume-tailoring tips | NLP (skill extraction + TF-IDF cosine similarity) |
| **Shortlist predictor** | *"What are my chances for job 220?"* → estimated shortlist probability for each application channel | ML (logistic regression vs random forest vs gradient boosting) |
| **Skill-gap advisor** | Market demand across tracked jobs minus the skills on your resume, ranked | SQL + NLP |
| **Dashboard** | Funnel, channel performance, weekly rhythm, speed-to-apply effect, skill demand, best jobs not yet applied to | BI / data storytelling |
| **SQL analysis pack** | 15 business questions answered in SQL — funnels, cohorts, medians without `MEDIAN()`, top-N per group, anti-joins | Advanced SQL |

Works **offline** with no API key: common questions are answered by a template engine. Adding a free
Gemini key enables free-form questions, follow-ups and AI summaries.

## Architecture

```mermaid
flowchart LR
    U[User message] --> R{Intent router}
    R -->|data question| T2S[Text-to-SQL<br/>Gemini + schema + glossary + few-shot]
    R -->|pasted JD| M[NLP matcher<br/>skills + TF-IDF]
    R -->|job chances| ML[Shortlist model<br/>scikit-learn]
    R -->|skill gap| SG[Demand vs resume]
    R -->|advice| ADV[LLM coach grounded<br/>in my funnel stats]
    T2S --> G[Guardrails<br/>SELECT-only · LIMIT · read-only conn · timeout]
    G --> DB[(SQLite warehouse)]
    G -- error --> T2S
    DB --> S[LLM summary<br/>numbers only from result]
    S --> UI[Streamlit chat + dashboard]
    M --> UI
    ML --> UI
    SG --> UI
    ADV --> UI
    CSV[My tracker CSV] --> ING[Ingest + match scoring] --> DB
```

**Data model** (`sql/schema.sql`): `applications` (fact) → `jobs` → `companies`, plus `skills` / `job_skills`
(bridge) and an `application_events` log. The view `v_application_funnel` flattens one row per application with
0/1 stage flags, and is what both the dashboard and the LLM query.

## Guardrails (why the chatbot can't damage the data)

LLM-written SQL is never trusted:

1. **Static validation** — exactly one statement; must start with `SELECT`/`WITH`; write, DDL, `PRAGMA` and
   `ATTACH` keywords are rejected (string literals are stripped first, so `'drop-off'` is fine).
2. **Row cap** — a `LIMIT` is added if missing.
3. **Engine-level read-only** — queries run on a `mode=ro` SQLite connection with an authorizer that denies
   anything except reads, plus a 5-second time budget.

Unit tests try `DROP`, `DELETE`, stacked statements, `PRAGMA`, `ATTACH` and CTE-wrapped `INSERT`.

## Results on the sample data

| | |
|---|---|
| Shortlist model (5-fold CV ROC-AUC) | logistic regression **0.69** · random forest 0.65 · gradient boosting 0.64 |
| Holdout ROC-AUC (chosen model) | **0.73** |
| Strongest drivers | match score, seniority, role family, industry, resume-variant fit, channel, days to apply |
| Text-to-SQL, offline template baseline | 25% execution accuracy, 60% coverage on a 20-question gold set |
| Text-to-SQL, Gemini | run `python -m jobpilot.chatbot.evaluate` with your key → `docs/eval_llm.json` |

Two honest notes:

- Applications younger than 21 days are **excluded from training** — their outcome isn't known yet, and
  labelling them "not shortlisted" would bias the model (right-censoring).
- The simpler model won. With ~330 labelled rows, logistic regression generalised better than the tree
  ensembles; that's the expected result for small tabular data, so I kept it.

Selected SQL findings (sample data; full output in [`docs/sql_results.md`](docs/sql_results.md)):

- Referrals are shortlisted at **1.6×** the overall rate; company career sites at **0.4×**.
- Applying within a day of posting: **27%** shortlist rate vs **13%** after 8-14 days.
- Sending the resume variant that matches the role family lifts shortlisting in 4 of 5 role families
  (e.g. Data Analyst 33% vs 9%).
- The top match-score quintile is shortlisted **4×** as often as the bottom one — evidence the NLP score is useful.

![Dashboard](docs/img/dashboard.png)

## Run it

```bash
git clone https://github.com/Swapnil251997/jobpilot-ai.git
cd jobpilot-ai
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

python -m jobpilot.sample_data        # build the sample warehouse (fictional companies)
python -m jobpilot.model              # train the shortlist model
streamlit run app.py                  # open http://localhost:8501
```

**Windows shortcut:** double-click `setup_windows.bat` once, then `run_app.bat` (or in VS Code: *Terminal → Run Task*).

Optional — enable the LLM (free key from Google AI Studio):

```bash
cp .env.example .env                  # then paste your GEMINI_API_KEY
```

### Use your own data

1. Export your tracker as CSV with at least `company, title, description` (template:
   `data/sample/tracker_template.csv`; optional columns: `location, work_mode, source, channel, posted_date,
   applied_date, status, resume_variant, industry`).
2. Put your resume text in a `.txt` file and set `JOBPILOT_RESUME` in `.env`.
3. `python -m jobpilot.ingest path/to/tracker.csv` then `python -m jobpilot.model`.

Your real data stays local — `data/*.db`, `.env` and `data/private/` are git-ignored.

### Other commands

```bash
python -m jobpilot.analysis                    # print all 15 SQL analyses
python -m jobpilot.analysis --md docs/sql_results.md
python -m jobpilot.chatbot.evaluate --offline  # text-to-SQL eval (template engine)
python -m jobpilot.chatbot.evaluate            # text-to-SQL eval (Gemini)
pytest                                         # 26 tests, no network needed (LLM is faked)
```

## Project structure

```
app.py                      Streamlit UI (chat, dashboard, JD matcher, SQL explorer, model)
sql/schema.sql              warehouse schema + funnel view
sql/analysis/*.sql          15 documented business queries
src/jobpilot/
  sample_data.py            realistic fictional dataset with simulated outcomes
  ingest.py                 load your real tracker CSV
  skills_catalog.py         skill dictionary + regex extraction
  matcher.py                resume-vs-JD scoring (NLP)
  model.py                  shortlist prediction (ML)
  analysis.py               runs the SQL pack
  chatbot/
    assistant.py            intent router, memory, handlers
    text_to_sql.py          prompt building, self-correction, offline templates
    sql_guard.py            guardrails
    llm.py                  Gemini wrapper (swappable)
    evaluate.py             execution-accuracy benchmark
docs/BRD.md                 business requirements for the project
tests/                      pytest suite
```

## Roadmap

- [ ] Gemini eval results + compare prompt variants (zero-shot vs few-shot vs schema-only)
- [ ] Sentence-embedding matcher alongside TF-IDF
- [ ] Probability calibration and a "send the referral request first" recommender
- [ ] Google Sheets connector instead of CSV export
- [ ] Deploy on Streamlit Community Cloud with the sample data

## Author

**Swapnil Gaikwad** — Business Analyst (payments, retail banking, healthcare analytics) ·
[LinkedIn](https://www.linkedin.com/in/swapnil-gaikwad1)

All company names in the sample data are fictional. MIT licensed.
