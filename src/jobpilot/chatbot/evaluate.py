"""Text-to-SQL evaluation: execution accuracy on a gold question set.

A prediction counts as correct when its result table has the same values as the gold query's
result (column names, column order and row order ignored; numbers compared after rounding).
This is the standard way text-to-SQL systems are measured (e.g. the Spider / BIRD benchmarks).

Run:  python -m jobpilot.chatbot.evaluate            # uses Gemini if GEMINI_API_KEY is set
      python -m jobpilot.chatbot.evaluate --offline  # measures the offline template engine
"""

from __future__ import annotations

import argparse
import json
import time

import pandas as pd

from .. import config
from .llm import get_llm
from .sql_guard import run_safe
from .text_to_sql import llm_to_sql, offline_to_sql

GOLD = [
    ("How many applications have I sent?", "SELECT COUNT(*) FROM applications"),
    ("How many applications did I send in Pune?", "SELECT COUNT(*) FROM v_application_funnel WHERE location='Pune'"),
    ("How many offers do I have?", "SELECT SUM(got_offer) FROM v_application_funnel"),
    ("What is my overall shortlist rate in percent?", "SELECT ROUND(100.0*AVG(was_shortlisted),1) FROM v_application_funnel"),
    ("Shortlist rate by channel", "SELECT channel, ROUND(100.0*AVG(was_shortlisted),1) FROM v_application_funnel GROUP BY channel"),
    ("Response rate by industry", "SELECT industry, ROUND(100.0*AVG(got_response),1) FROM v_application_funnel GROUP BY industry"),
    ("How many applications per resume variant?", "SELECT resume_variant, COUNT(*) FROM applications GROUP BY resume_variant"),
    ("Which company did I apply to the most?", "SELECT company FROM v_application_funnel GROUP BY company ORDER BY COUNT(*) DESC LIMIT 1"),
    ("How many remote jobs are in the database?", "SELECT COUNT(*) FROM jobs WHERE work_mode='Remote'"),
    ("How many jobs have I not applied to yet?", "SELECT COUNT(*) FROM jobs j LEFT JOIN applications a ON a.job_id=j.job_id WHERE a.application_id IS NULL"),
    ("Average match score of applications that got an interview", "SELECT ROUND(AVG(match_score),1) FROM v_application_funnel WHERE got_interview=1"),
    ("Which 5 skills are required most often?", "SELECT s.name FROM job_skills js JOIN skills s USING(skill_id) WHERE js.is_required=1 GROUP BY s.name ORDER BY COUNT(*) DESC LIMIT 5"),
    ("List the companies where I got an offer", "SELECT DISTINCT company FROM v_application_funnel WHERE got_offer=1"),
    ("How many applications are currently in Interview status?", "SELECT COUNT(*) FROM applications WHERE current_status='Interview'"),
    ("Number of applications per week", "SELECT date(applied_date,'weekday 1','-7 days'), COUNT(*) FROM applications GROUP BY 1"),
    ("What is the average salary midpoint in lakhs for Senior roles that disclose salary?", "SELECT ROUND(AVG((salary_min_lpa+salary_max_lpa)/2.0),1) FROM jobs WHERE seniority='Senior' AND salary_min_lpa IS NOT NULL"),
    ("How many applications did I send through Naukri that got shortlisted?", "SELECT COUNT(*) FROM v_application_funnel WHERE channel='Naukri' AND was_shortlisted=1"),
    ("Shortlist rate for applications sent within 1 day of posting vs later", "SELECT days_to_apply<=1, ROUND(100.0*AVG(was_shortlisted),1) FROM v_application_funnel GROUP BY 1"),
    ("Which role family has the most jobs?", "SELECT role_family FROM jobs GROUP BY role_family ORDER BY COUNT(*) DESC LIMIT 1"),
    ("How many applications got no response at all?", "SELECT COUNT(*) FROM v_application_funnel WHERE got_response=0"),
]


def _normalise(df: pd.DataFrame) -> list[tuple]:
    def cell(v):
        if isinstance(v, float):
            return round(v, 1)
        return str(v).strip().lower() if isinstance(v, str) else v
    rows = [tuple(sorted((cell(v) for v in r), key=str)) for r in df.itertuples(index=False)]
    return sorted(rows, key=str)


def _same(pred: pd.DataFrame, gold: pd.DataFrame) -> bool:
    if pred is None:
        return False
    if _normalise(pred) == _normalise(gold):
        return True
    # tolerate extra columns (e.g. the model also returned a count): every gold column must appear in pred
    gold_cols = [_normalise(gold[[c]]) for c in gold.columns]
    pred_cols = [_normalise(pred[[c]]) for c in pred.columns]
    return len(pred) == len(gold) and all(g in pred_cols for g in gold_cols)


def evaluate(offline: bool = False, sleep_s: float = 0.0) -> dict:
    llm = None if offline else get_llm()
    results = []
    for q, gold_sql in GOLD:
        gold = run_safe(gold_sql)
        if llm:
            ans = llm_to_sql(llm, q)
            time.sleep(sleep_s)          # stay under free-tier rate limits
        else:
            ans = offline_to_sql(q)
        pred = ans.df if ans and not ans.error else None
        results.append({"question": q, "correct": _same(pred, gold), "answered": pred is not None,
                        "sql": ans.sql if ans else None})
    n = len(results)
    summary = {
        "engine": llm.name if llm else "offline-templates",
        "questions": n,
        "execution_accuracy": round(sum(r["correct"] for r in results) / n, 3),
        "coverage": round(sum(r["answered"] for r in results) / n, 3),
    }
    out = config.ROOT / "docs" / f"eval_{'llm' if llm else 'offline'}.json"
    out.write_text(json.dumps({"summary": summary, "results": results}, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--sleep", type=float, default=4.0, help="seconds between LLM calls (free tier)")
    a = ap.parse_args()
    print(evaluate(offline=a.offline, sleep_s=a.sleep))
