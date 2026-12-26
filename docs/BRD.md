# Business Requirements Document — JobPilot AI

| | |
|---|---|
| Owner | Swapnil Gaikwad |
| Version | 1.0 (Dec 2026) |
| Status | v1 delivered |

## 1. Background and problem

A Business Analyst running an active job search applies to 30-40 roles a week across Naukri, LinkedIn,
Greenhouse, company sites, referrals and WhatsApp groups, with three resume variants. Tracking lives in
spreadsheets. Basic questions take manual pivoting every time:

- Which channels and resume variants actually lead to shortlists?
- Which open jobs fit best and should be applied to today?
- Which skills keep coming up in job descriptions that the resume doesn't show?

**Cost of the status quo:** time spent on low-yield channels, generic resumes, and late applications.

## 2. Objectives and success metrics

| Objective | KPI | Target |
|---|---|---|
| Answer job-search questions without manual analysis | Questions answered from chat | ≥ 80% of everyday questions |
| Focus effort on high-yield actions | Shortlist rate (shortlisted ÷ applications) | +5 pp over 8 weeks |
| Apply faster to good matches | Median days from posting to applying | ≤ 2 days |
| Close skill gaps | Top-3 missing must-have skills | Each added with proof within 3 months |
| Trustworthy AI answers | Text-to-SQL execution accuracy on gold set | ≥ 85% with LLM |

## 3. Scope

**In scope (v1):** warehouse + CSV ingest; 15 SQL analyses; dashboard; JD matcher; shortlist model;
chat assistant with text-to-SQL, JD matching, predictions, skill gaps and advice; offline mode; tests and evaluation.

**Out of scope (v1):** auto-applying to jobs; scraping job boards; multi-user accounts; cloud hosting of personal data.

## 4. Stakeholders and users

| Role | Need |
|---|---|
| Job seeker (primary user) | Fast, trustworthy answers and a daily to-do list |
| Recruiter / hiring manager (reviewer of the portfolio) | Evidence of SQL, Python, AI and BA practice |
| University admissions (MPS Applied AI) | Evidence of applied conversational AI work |

## 5. Functional requirements

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| FR-1 | Load a tracker CSV with company, title, description (other columns optional) | Must | Rows appear in `jobs`; applied rows in `applications` with events derived from status |
| FR-2 | Score each JD against the resume 0-100 with matched and missing skills | Must | Relevant JD scores > 75; unrelated JD < 75; optional ("is a plus") skills not treated as must-haves |
| FR-3 | Answer natural-language questions about the data | Must | Returns a table, the SQL used, and a 2-4 sentence summary using only result numbers |
| FR-4 | Support follow-up questions | Should | Previous SQL is included in the prompt for the next question |
| FR-5 | Never modify data from chat | Must | DROP/DELETE/UPDATE/PRAGMA/ATTACH/stacked statements are blocked; read-only connection |
| FR-6 | Predict shortlist probability for a job per channel | Should | Probabilities in [0,1]; model compared on CV ROC-AUC; right-censored rows excluded |
| FR-7 | Recommend skills to learn | Should | Ranked list of must-have skills missing from the resume with share of jobs |
| FR-8 | Dashboard with funnel, channel, timing, skills, backlog | Must | All charts load from the SQL pack |
| FR-9 | Work without an API key | Must | Template engine answers common questions; UI states offline mode |

## 6. Non-functional requirements

- **Privacy:** personal data stays on the local machine; database, `.env` and private folders git-ignored.
- **Cost:** runs on Gemini's free tier or fully offline.
- **Reliability:** LLM/network failures fall back to offline answers instead of crashing.
- **Quality:** automated tests run with no network (the LLM is faked in tests).
- **Explainability:** match scores list matched and missing skills; the model reports its drivers.

## 7. Process (to-be)

1. Save interesting jobs into the tracker (status `Saved`).
2. Each morning: ask *"What should I apply to next?"* → check the match score of the top jobs → tailor the resume to the gaps.
3. Ask *"What are my chances for job N?"* → use the recommended channel (ask for a referral where it helps most).
4. Update statuses; re-ingest weekly; retrain the model monthly.
5. Monthly: review the skill-gap list and pick one skill to learn.

## 8. Assumptions, risks and constraints

| Item | Mitigation |
|---|---|
| Small sample size makes the model noisy | Report CV AUC with honest caveats; prefer a simple model; retrain as data grows |
| Event dates beyond "applied" may be unknown in real trackers | Ingest uses today's date for later events; recommend logging dates going forward |
| LLM may write wrong SQL | Few-shot examples, glossary, self-correction retry, execution-accuracy evaluation |
| LLM may overstate fit when tailoring a resume | Prompt forbids claiming skills that aren't in the resume |

## 9. Glossary

- **Response rate:** share of applications with any recruiter reply, shortlist, interview, offer or rejection.
- **Shortlist rate:** share of applications reaching shortlist, interview or offer.
- **Resume variant:** B = core BA, O = operations/MIS/BI/data, G = GenAI-oriented.
- **Right-censoring:** recent applications whose outcome isn't known yet.
