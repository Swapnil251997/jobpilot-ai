"""Natural language -> SQL.

LLM path: schema + business glossary + few-shot examples -> SQL -> guardrails -> run.
If the query fails, the error is sent back to the model once to self-correct.
Offline path: a small library of parameterised templates matched by keywords, so the app
still answers the common questions with no API key.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .. import config
from ..analysis import list_queries
from ..db import table_schema_text
from .llm import LLM, extract_sql
from .sql_guard import UnsafeSQLError, run_safe

GLOSSARY = """
Business rules (use these definitions exactly):
- Prefer the view v_application_funnel for anything about applications; it has one row per application with
  company, industry, title, role_family, seniority, location, work_mode, source (where the job was found),
  channel (how I applied), resume_variant (B=core BA, O=operations/MIS/BI/data, G=GenAI), match_score (0-100),
  applied_date, posted_date, days_to_apply, current_status, and 0/1 flags was_viewed, got_response,
  was_shortlisted, got_interview, got_offer, plus first_response_date.
- "response rate" = AVG(got_response); "shortlist rate" = AVG(was_shortlisted); show rates as percentages
  rounded to 1 decimal.
- Jobs I have NOT applied to = jobs LEFT JOIN applications ... WHERE application_id IS NULL.
- Skills live in skills + job_skills (is_required = 1 means must-have).
- Dates are ISO text (YYYY-MM-DD); use date(), julianday(), strftime(). "Last N days" is relative to
  (SELECT MAX(applied_date) FROM applications), not the real current date.
- Location 'Remote' means a remote job. Text filters should be case-insensitive (use LIKE or lower()).
"""

SYSTEM = (
    "You are a senior analytics engineer who writes SQLite SQL for a personal job-search database. "
    "Return ONLY one SQL SELECT statement inside a ```sql block. No explanations. Never modify data. "
    "Use clear column aliases. Add ORDER BY for rankings and LIMIT 50 unless the user asks for everything."
)


@dataclass
class SQLAnswer:
    sql: str
    df: pd.DataFrame | None
    error: str | None = None
    source: str = "llm"          # llm | llm-retry | template
    template_name: str | None = None


def _few_shots(k: int = 6) -> str:
    keep = ["02_channel_performance", "04_speed_to_apply", "09_top_skills_per_role",
            "12_best_unapplied_jobs", "13_ghosting_rate", "07_median_days_to_response"]
    shots = [q for q in list_queries() if q.key in keep][:k]
    out = []
    for q in shots:
        sql = "\n".join(l for l in q.sql.splitlines() if not l.startswith("--"))
        out.append(f"Question: {q.question}\n```sql\n{sql.strip()}\n```")
    return "\n\n".join(out)


def build_prompt(question: str, schema: str, history: list[tuple[str, str]] | None = None) -> str:
    hist = ""
    if history:
        hist = "Earlier in this conversation (use it to resolve follow-ups like 'now only for Pune'):\n" + "\n".join(
            f"Q: {q}\nSQL: {s}" for q, s in history[-3:]) + "\n\n"
    return (f"Database schema:\n{schema}\n{GLOSSARY}\nExamples:\n{_few_shots()}\n\n{hist}"
            f"Question: {question}\nSQL:")


def llm_to_sql(llm: LLM, question: str, history=None, db_path: Path = config.DB_PATH) -> SQLAnswer:
    prompt = build_prompt(question, table_schema_text(db_path), history)
    sql = extract_sql(llm.generate(SYSTEM, prompt))
    try:
        return SQLAnswer(sql, run_safe(sql, db_path))
    except UnsafeSQLError as e:
        return SQLAnswer(sql, None, f"Blocked by guardrail: {e}")
    except Exception as e:  # one self-correction round
        fix_prompt = (f"{prompt}\n```sql\n{sql}\n```\nThat query failed with: {e}\n"
                      "Return a corrected SQLite query.")
        sql2 = extract_sql(llm.generate(SYSTEM, fix_prompt))
        try:
            return SQLAnswer(sql2, run_safe(sql2, db_path), source="llm-retry")
        except Exception as e2:
            return SQLAnswer(sql2, None, f"Query failed after retry: {e2}", source="llm-retry")


# ---------------------------------------------------------------- offline templates
DIMENSIONS = {
    "channel": "channel", "resume": "resume_variant", "variant": "resume_variant", "industry": "industry",
    "role": "role_family", "seniority": "seniority", "work mode": "work_mode", "remote": "work_mode",
    "city": "location", "location": "location", "source": "source", "company": "company",
}
CITIES = ["pune", "bangalore", "mumbai", "hyderabad", "chennai", "gurugram", "remote"]


def _city_filter(q: str) -> tuple[str, str]:
    for c in CITIES:
        if re.search(rf"\b{c}\b", q):
            return f" WHERE lower(location) = '{c}'", f" in {c.title()}"
    return "", ""


def template_to_sql(question: str) -> tuple[str, str] | None:
    """Return (template_name, sql) or None if no template fits."""
    q = question.lower()
    where, _ = _city_filter(q)

    if re.search(r"\bfunnel\b|drop.?off|conversion", q):
        return "funnel", next(x.sql for x in list_queries() if x.key == "01_funnel_overall")
    if re.search(r"ghost", q):
        return "ghosting", next(x.sql for x in list_queries() if x.key == "13_ghosting_rate")
    if re.search(r"(what|which).*(apply|applied).*(next|today|not|yet)|not applied|unapplied|to.?do", q):
        return "best_unapplied", next(x.sql for x in list_queries() if x.key == "12_best_unapplied_jobs")
    if re.search(r"skill", q) and re.search(r"top|most|demand|popular|ask", q):
        return "skill_demand", next(x.sql for x in list_queries() if x.key == "08_skill_demand")
    if re.search(r"week|trend|rhythm|over time", q):
        return "weekly_trend", next(x.sql for x in list_queries() if x.key == "06_weekly_trend")
    if re.search(r"how long|days to (reply|respond|response)|reply time|response time", q):
        return "response_time", next(x.sql for x in list_queries() if x.key == "07_median_days_to_response")
    if re.search(r"\boffers?\b|\binterviews?\b", q) and re.search(r"list|show|which|where|who", q):
        flag = "got_offer" if "offer" in q else "got_interview"
        return "list_" + flag, (f"SELECT company, title, location, channel, applied_date, current_status "
                                f"FROM v_application_funnel WHERE {flag} = 1 ORDER BY applied_date DESC")
    m = re.search(r"by (\w+(?: mode)?)|per (\w+)|each (\w+)|which (\w+)", q)
    if m and re.search(r"rate|best|work|perform|response|shortlist", q):
        word = next(g for g in m.groups() if g)
        dim = next((col for key, col in DIMENSIONS.items() if word.startswith(key.split()[0])), None)
        if dim:
            return f"rate_by_{dim}", (
                f"SELECT {dim}, COUNT(*) AS applications, ROUND(100.0*AVG(got_response),1) AS response_rate_pct, "
                f"ROUND(100.0*AVG(was_shortlisted),1) AS shortlist_rate_pct FROM v_application_funnel{where} "
                f"GROUP BY {dim} HAVING COUNT(*) >= 3 ORDER BY shortlist_rate_pct DESC")
    if re.search(r"how many|count|number of|total", q) and re.search(r"appl", q):
        return "count_applications", (
            f"SELECT COUNT(*) AS applications, SUM(got_response) AS responses, SUM(was_shortlisted) AS shortlisted, "
            f"SUM(got_interview) AS interviews, SUM(got_offer) AS offers FROM v_application_funnel{where}")
    if re.search(r"status|pipeline|where do i stand|summary", q):
        return "status_summary", ("SELECT current_status, COUNT(*) AS applications FROM applications "
                                  "GROUP BY current_status ORDER BY applications DESC")
    return None


def offline_to_sql(question: str, db_path: Path = config.DB_PATH) -> SQLAnswer | None:
    hit = template_to_sql(question)
    if not hit:
        return None
    name, sql = hit
    try:
        return SQLAnswer(sql, run_safe(sql, db_path), source="template", template_name=name)
    except Exception as e:
        return SQLAnswer(sql, None, str(e), source="template", template_name=name)
