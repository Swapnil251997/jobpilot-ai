"""Load YOUR real job tracker (CSV export from Google Sheets / Excel) into the warehouse.

Expected columns (case-insensitive; extra columns are ignored; only the first three are required):
    company, title, description,
    location, work_mode, source, channel, posted_date, applied_date,
    status, resume_variant, salary_min_lpa, salary_max_lpa, industry

`status` can be any of: Saved, Applied, Viewed, Shortlisted, Interview, Offer, Rejected, Withdrawn.
Rows with status Saved (or no applied_date) are loaded as jobs only — the backlog the chatbot can rank.

Run:  python -m jobpilot.ingest path/to/tracker.csv [--append]
"""

from __future__ import annotations

import argparse
import re
import sqlite3
from datetime import date
from pathlib import Path

import pandas as pd

from . import config
from .db import init_db
from .matcher import ResumeMatcher
from .skills_catalog import SKILLS, extract_skills

STATUS_EVENTS = {
    "applied": ["applied"],
    "viewed": ["applied", "viewed"],
    "shortlisted": ["applied", "viewed", "recruiter_reply", "shortlisted"],
    "interview": ["applied", "viewed", "recruiter_reply", "shortlisted", "interview"],
    "offer": ["applied", "viewed", "recruiter_reply", "shortlisted", "interview", "offer"],
    "rejected": ["applied", "rejected"],
    "withdrawn": ["applied", "withdrawn"],
}
FAMILY_RULES = [
    (r"\b(ai|genai|gen ai|llm)\b", "AI Business Analyst"),
    (r"\b(bi|mis|reporting|power ?bi|tableau)\b", "BI Analyst"),
    (r"\b(operations|ops)\b", "Operations"),
    (r"\bdata analyst|analytics analyst\b", "Data Analyst"),
    (r"business analyst|\bba\b|functional|process analyst", "Business Analyst"),
]


def infer_role_family(title: str) -> str:
    t = title.lower()
    for pattern, family in FAMILY_RULES:
        if re.search(pattern, t):
            return family
    return "Other"


def infer_seniority(title: str) -> str:
    t = title.lower()
    if re.search(r"\b(lead|principal|manager|head)\b", t):
        return "Lead"
    if re.search(r"\b(senior|sr\.?)\b", t):
        return "Senior"
    if re.search(r"\b(associate|junior|jr\.?|trainee)\b", t):
        return "Associate"
    return "Mid"


def _clean(v, default=None):
    return default if pd.isna(v) or str(v).strip() == "" else str(v).strip()


def load_tracker(csv_path: Path, db_path: Path = config.DB_PATH, append: bool = False) -> dict:
    df = pd.read_csv(csv_path)
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
    missing = {"company", "title", "description"} - set(df.columns)
    if missing:
        raise ValueError(f"Tracker is missing required columns: {sorted(missing)}")

    if not append or not db_path.exists():
        init_db(db_path)
    resume = config.RESUME_PATH.read_text(encoding="utf-8")
    matcher = ResumeMatcher(resume, corpus=df["description"].fillna("").tolist())
    today = date.today().isoformat()

    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executemany("INSERT OR IGNORE INTO skills(name, category) VALUES (?,?)",
                         [(n, c) for n, (c, _) in SKILLS.items()])
        skill_ids = dict(conn.execute("SELECT name, skill_id FROM skills"))
        n_jobs = n_apps = 0
        for row in df.itertuples(index=False):
            r = row._asdict()
            company = _clean(r.get("company"), "Unknown")
            conn.execute("INSERT OR IGNORE INTO companies(name, industry, size_band, hq_city) VALUES (?,?,?,?)",
                         (company, _clean(r.get("industry"), "Unknown"), "Unknown", None))
            company_id = conn.execute("SELECT company_id FROM companies WHERE name = ?", (company,)).fetchone()[0]
            title, desc = _clean(r.get("title"), "Untitled"), _clean(r.get("description"), "")
            mode = _clean(r.get("work_mode"), "Hybrid")
            location = _clean(r.get("location"), "Remote" if mode == "Remote" else "Unknown")
            applied = _clean(r.get("applied_date"))
            posted = _clean(r.get("posted_date"), applied or today)
            cur = conn.execute(
                "INSERT INTO jobs(company_id,title,role_family,seniority,location,work_mode,source,posted_date,"
                "min_exp,max_exp,salary_min_lpa,salary_max_lpa,description) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (company_id, title, infer_role_family(title), infer_seniority(title), location, mode,
                 _clean(r.get("source"), "Unknown"), posted, None, None,
                 r.get("salary_min_lpa") if "salary_min_lpa" in r else None,
                 r.get("salary_max_lpa") if "salary_max_lpa" in r else None, desc))
            job_id = cur.lastrowid
            n_jobs += 1
            jd_skills = extract_skills(desc)
            conn.executemany("INSERT OR IGNORE INTO job_skills VALUES (?,?,1)",
                             [(job_id, skill_ids[s]) for s in jd_skills])

            status = (_clean(r.get("status"), "applied" if applied else "saved")).lower()
            if status == "saved" or not applied:
                continue
            score = matcher.match(desc).score
            cur = conn.execute(
                "INSERT INTO applications(job_id,applied_date,channel,resume_variant,match_score,current_status)"
                " VALUES (?,?,?,?,?,?)",
                (job_id, applied, _clean(r.get("channel"), _clean(r.get("source"), "Unknown")),
                 _clean(r.get("resume_variant"), "B"), round(score, 1), status.title()))
            app_id = cur.lastrowid
            n_apps += 1
            for etype in STATUS_EVENTS.get(status, ["applied"]):
                # Only the applied date is known for sure; later events default to today.
                conn.execute("INSERT INTO application_events(application_id,event_type,event_date) VALUES (?,?,?)",
                             (app_id, etype, applied if etype == "applied" else today))
    return {"jobs": n_jobs, "applications": n_apps}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", type=Path)
    ap.add_argument("--append", action="store_true", help="add to the existing database instead of rebuilding it")
    args = ap.parse_args()
    print(load_tracker(args.csv, append=args.append))


if __name__ == "__main__":
    main()
