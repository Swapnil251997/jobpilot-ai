# Portfolio guide — resume bullets, interview talking points, publishing

## Resume bullets (Projects section)

**JobPilot AI — Conversational Job-Search Analytics Assistant** · Python, SQL, scikit-learn, Gemini, Streamlit · github.com/Swapnil251997/jobpilot-ai

- Built an LLM-powered chat assistant that answers plain-English questions about a job-search warehouse via text-to-SQL, with 3-layer guardrails (SELECT-only validation, read-only engine connection, timeout) and automatic error self-correction.
- Designed a SQLite star-schema warehouse and wrote 15 analytical SQL queries (CTEs, window functions, cohorts, top-N per group, median without built-ins) covering funnel, channel and skill-demand questions.
- Developed an NLP resume-to-JD matcher (skill extraction + TF-IDF similarity) whose top-scoring quintile was shortlisted ~4× as often as the bottom quintile.
- Trained and compared logistic regression, random forest and gradient boosting to predict shortlisting (CV ROC-AUC 0.69, holdout 0.73), handling right-censored recent applications.
- Benchmarked text-to-SQL with an execution-accuracy harness on a 20-question gold set; wrote a BRD with KPIs and acceptance criteria; 26 automated tests.

Use 3 of these for BA roles (warehouse, chatbot, BRD) and all 5 for AI BA / data roles. Once you've run
the Gemini evaluation, add its accuracy number to the first bullet.

## How to explain it in an interview (60 seconds)

> "During my job search I had hundreds of applications across Naukri, LinkedIn, Greenhouse and referrals in
> spreadsheets, and I couldn't quickly answer which channel or resume worked. So I treated it as a BA problem:
> wrote a BRD with KPIs, modelled the data as a star schema in SQL, and built a chat assistant where I ask in
> English and an LLM writes the SQL. Because LLM SQL can't be trusted blindly, I added guardrails and measured
> accuracy against a gold question set. I also added an NLP matcher that scores a JD against my resume and a
> model that predicts shortlisting. The insight I acted on: applying within a day and sending the right resume
> variant mattered more than volume."

## Questions you should be ready for

| Question | Short answer |
|---|---|
| Why SQLite, not BigQuery? | Local, free, private; the SQL is standard and ports to BigQuery with small date-function changes. |
| How do you stop the LLM from deleting data? | Three independent layers: validator, `mode=ro` connection + authorizer, time budget. Tests try DROP/DELETE/PRAGMA. |
| How do you know the text-to-SQL is right? | Execution accuracy: compare the result table to a gold query's result, like the Spider/BIRD benchmarks. |
| Why did logistic regression beat random forest? | ~330 labelled rows; simpler models overfit less on small tabular data. |
| What is right-censoring here? | Recent applications have no outcome yet; counting them as failures would bias the model, so they are excluded. |
| TF-IDF limitations? | Misses synonyms; that's why the score is mostly skill-dictionary coverage, with sentence embeddings on the roadmap. |
| How does the follow-up question work? | The last three question→SQL pairs go into the prompt, so "now only Pune" edits the previous query. |
| Is the data real? | The public repo uses fictional sample data; I run it locally on my own tracker via the CSV ingest. |

## Publishing on GitHub

```bash
cd jobpilot-ai
git init
git add .
git commit -m "JobPilot AI v1: warehouse, SQL pack, NLP matcher, shortlist model, conversational assistant"
gh repo create jobpilot-ai --public --source=. --push      # or create the repo on github.com and push
```

Then: pin the repo on your GitHub profile, add topics (`text-to-sql`, `llm`, `streamlit`, `sql`,
`business-analysis`, `conversational-ai`), and link it in your LinkedIn Featured section.

Before pushing, check that `git status` shows **no** `.env`, `.db` or personal CSV files.
