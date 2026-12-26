"""Generate a realistic, fully fictional job-search dataset so the project runs out of the box.

Companies are invented. Outcomes are simulated with a logistic model whose drivers
(match score, channel, speed of applying, resume-variant fit, ...) are what the SQL
and ML modules later try to rediscover — a good self-check that the analysis works.

Run:  python -m jobpilot.sample_data
"""

from __future__ import annotations

import math
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from . import config
from .db import init_db
from .matcher import ResumeMatcher
from .skills_catalog import SKILLS

TODAY = date(2026, 12, 16)
SEED = 42

COMPANY_PARTS = {
    "Fintech": ["PayNova", "Rupeeflow", "Kredible", "UPay Labs", "Settlr", "Walletly", "Tapzo Pay"],
    "Banking": ["Meridian Bank", "Coastal Co-op Bank", "Unity Finance Bank", "Sahyadri Bank", "Northstar Bank"],
    "IT Services": ["Infovance", "Cognia Tech", "Bluepeak Systems", "Techverse Solutions", "Nimbus IT"],
    "Consulting": ["Ardent Advisory", "Keystone Consulting", "Clearpath Partners", "Vantage Insights"],
    "E-commerce": ["Kartify", "Bazaarly", "Shopsy Hub", "QuickCart"],
    "Healthcare": ["Medisphere", "CareGrid", "HealthNest Analytics"],
    "GCC": ["Atlas Global Services India", "Harbor Capital GCC", "Summit Insurance Tech Centre",
            "Pioneer Retail Capability Centre"],
}
SIZE_BY_INDUSTRY = {
    "Fintech": ["Startup", "Mid", "Mid", "Large"], "Banking": ["Large", "Enterprise"],
    "IT Services": ["Large", "Enterprise"], "Consulting": ["Mid", "Large", "Enterprise"],
    "E-commerce": ["Startup", "Mid", "Large"], "Healthcare": ["Startup", "Mid"],
    "GCC": ["Enterprise"],
}
CITIES = ["Pune", "Bangalore", "Mumbai", "Hyderabad", "Chennai", "Gurugram"]

ROLE_FAMILIES = {
    "Business Analyst": {
        "titles": ["Business Analyst", "Senior Business Analyst", "Functional Business Analyst",
                   "Business Analyst - Payments", "Business Analyst - Banking"],
        "core": ["SQL", "Requirements Gathering", "BRD/FRD", "Stakeholder Management", "Process Mapping"],
        "extra": ["User Stories", "UAT", "Agile", "Jira", "Confluence", "Payments", "Retail Banking",
                  "Lending", "Temenos T24", "Excel", "Power BI"],
        "variant": "B",
    },
    "Data Analyst": {
        "titles": ["Data Analyst", "Senior Data Analyst", "Analytics Analyst", "Product Data Analyst"],
        "core": ["SQL", "Python", "Excel", "Statistics"],
        "extra": ["Pandas", "Tableau", "Power BI", "BigQuery", "Snowflake", "AWS", "ETL", "R", "SAS",
                  "Marketing Analytics", "Dashboarding"],
        "variant": "O",
    },
    "BI Analyst": {
        "titles": ["BI Analyst", "BI Developer", "Reporting Analyst", "MIS Analyst"],
        "core": ["SQL", "Power BI", "Dashboarding", "Excel"],
        "extra": ["Tableau", "Looker Studio", "BigQuery", "Snowflake", "ETL", "Azure", "Marketing Analytics"],
        "variant": "O",
    },
    "Operations": {
        "titles": ["Operations Analyst", "Business Operations Analyst", "Operations Manager",
                   "Product Operations Analyst"],
        "core": ["Operations", "Excel", "Stakeholder Management", "Dashboarding"],
        "extra": ["SQL", "Process Mapping", "Payments", "Power BI", "Jira", "Python"],
        "variant": "O",
    },
    "AI Business Analyst": {
        "titles": ["AI Business Analyst", "GenAI Business Analyst", "Business Analyst - AI Products"],
        "core": ["Requirements Gathering", "GenAI / LLMs", "Stakeholder Management", "SQL"],
        "extra": ["Prompt Engineering", "Chatbots", "NLP", "Machine Learning", "Python", "User Stories",
                  "Agile", "Azure", "AWS"],
        "variant": "G",
    },
}
FAMILY_WEIGHTS = {"Business Analyst": 0.36, "Data Analyst": 0.2, "BI Analyst": 0.14,
                  "Operations": 0.17, "AI Business Analyst": 0.13}
SENIORITY = [("Associate", 1, 3), ("Mid", 3, 6), ("Senior", 5, 8), ("Lead", 8, 12)]
SOURCES = ["Naukri", "LinkedIn", "Greenhouse", "Referral", "Company Site", "WhatsApp"]

SKILL_SENTENCES = [
    "Strong hands-on experience with {s}.",
    "Must have working knowledge of {s}.",
    "You will use {s} every day to support the business.",
    "Proven track record with {s} in a fast-paced environment.",
]
OPTIONAL_SENTENCES = ["Exposure to {s} is a plus.", "Good to have: {s}.", "Familiarity with {s} preferred."]
RESP = {
    "Business Analyst": ["Gather and document business requirements with product and engineering teams.",
                         "Translate business needs into clear functional specifications.",
                         "Own UAT sign-off and drive adoption after go-live."],
    "Data Analyst": ["Analyse large datasets to answer business questions.",
                     "Build self-serve reports and automate recurring analysis.",
                     "Design and read A/B experiments with product managers."],
    "BI Analyst": ["Design and maintain dashboards used by leadership.",
                   "Model data for reporting and define KPI logic.",
                   "Automate MIS packs and reduce manual reporting effort."],
    "Operations": ["Monitor daily operational KPIs and fix process bottlenecks.",
                   "Coordinate with field teams, vendors and support to resolve escalations.",
                   "Run root-cause analysis on recurring customer issues."],
    "AI Business Analyst": ["Identify use cases where LLMs and automation create business value.",
                            "Write requirements and evaluation criteria for AI assistants.",
                            "Work with data scientists to take AI features from pilot to production."],
}


def _logistic(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def _make_description(rng: random.Random, title: str, company: str, family: str,
                      req: list[str], opt: list[str], lo: int, hi: int) -> str:
    lines = [f"{company} is hiring a {title}.", "", "What you will do:"]
    lines += [f"- {r}" for r in rng.sample(RESP[family], k=len(RESP[family]))]
    lines += ["", "What we are looking for:", f"- {lo}-{hi} years of relevant experience."]
    lines += [f"- {rng.choice(SKILL_SENTENCES).format(s=s)}" for s in req]
    if opt:
        lines += [f"- {rng.choice(OPTIONAL_SENTENCES).format(s=s)}" for s in opt]
    return "\n".join(lines)


def generate(db_path: Path = config.DB_PATH, n_jobs: int = 650, seed: int = SEED) -> dict:
    rng = random.Random(seed)
    init_db(db_path)
    resume_text = config.RESUME_PATH.read_text(encoding="utf-8")

    companies = []
    for industry, names in COMPANY_PARTS.items():
        for name in names:
            companies.append((len(companies) + 1, name, industry, rng.choice(SIZE_BY_INDUSTRY[industry]),
                              rng.choice(CITIES)))
    skills = [(i + 1, name, cat) for i, (name, (cat, _)) in enumerate(SKILLS.items())]
    skill_id = {name: sid for sid, name, _ in skills}

    jobs, job_skills, job_meta = [], [], {}
    families, fweights = zip(*FAMILY_WEIGHTS.items())
    for job_id in range(1, n_jobs + 1):
        comp = rng.choice(companies)
        family = rng.choices(families, weights=fweights)[0]
        spec = ROLE_FAMILIES[family]
        title = rng.choice(spec["titles"])
        sen, lo, hi = rng.choices(SENIORITY, weights=[0.2, 0.45, 0.28, 0.07])[0]
        if title.startswith("Senior") and sen in ("Associate",):
            sen, lo, hi = SENIORITY[2]
        mode = rng.choices(["Onsite", "Hybrid", "Remote"], weights=[0.35, 0.5, 0.15])[0]
        location = "Remote" if mode == "Remote" else rng.choice(CITIES)
        source = rng.choices(SOURCES, weights=[0.34, 0.3, 0.12, 0.07, 0.1, 0.07])[0]
        posted = TODAY - timedelta(days=rng.randint(1, 92))
        req = list(spec["core"]) + rng.sample(spec["extra"], k=rng.randint(1, 3))
        opt = rng.sample([s for s in spec["extra"] if s not in req], k=rng.randint(0, 3))
        sal_min = sal_max = None
        if rng.random() < 0.55:
            base = {"Associate": 6, "Mid": 10, "Senior": 16, "Lead": 24}[sen]
            sal_min = round(base * rng.uniform(0.85, 1.15), 1)
            sal_max = round(sal_min * rng.uniform(1.25, 1.6), 1)
        desc = _make_description(rng, title, comp[1], family, req, opt, lo, hi)
        jobs.append((job_id, comp[0], title, family, sen, location, mode, source, posted.isoformat(),
                     lo, hi, sal_min, sal_max, desc))
        job_skills += [(job_id, skill_id[s], 1) for s in req] + [(job_id, skill_id[s], 0) for s in opt]
        job_meta[job_id] = dict(family=family, sen=sen, mode=mode, source=source, posted=posted,
                                req=set(req), opt=set(opt), desc=desc, size=comp[3])

    matcher = ResumeMatcher(resume_text, corpus=[m["desc"] for m in job_meta.values()])

    applications, events = [], []
    event_id = 0
    for job_id, m in job_meta.items():
        res = matcher.match(m["desc"], m["req"], m["opt"])
        # You apply to most good matches and fewer weak ones; very fresh posts may not be applied yet.
        p_apply = 0.25 + 0.6 * (res.score / 100)
        if rng.random() > p_apply:
            continue
        days_to_apply = min(int(rng.expovariate(1 / 4)), 20)
        applied = m["posted"] + timedelta(days=days_to_apply)
        if applied > TODAY:
            continue
        channel = "Referral" if m["source"] == "Referral" else rng.choices(
            [m["source"], "Email to recruiter"], weights=[0.85, 0.15])[0]
        if channel in ("WhatsApp",):
            channel = "Email to recruiter"
        fam_variant = ROLE_FAMILIES[m["family"]]["variant"]
        variant = fam_variant if rng.random() < 0.75 else rng.choice([v for v in "BOG" if v != fam_variant])

        logit = (-2.0 + 0.055 * (res.score - 60)
                 + {"Referral": 1.4, "Email to recruiter": 0.45, "Greenhouse": 0.2, "Company Site": 0.0,
                    "LinkedIn": 0.0, "Naukri": -0.35}.get(channel, 0)
                 - 0.09 * min(days_to_apply, 14)
                 + (0.45 if variant == fam_variant else -0.35)
                 + {"Associate": 0.1, "Mid": 0.2, "Senior": -0.1, "Lead": -0.8}[m["sen"]]
                 + (-0.5 if m["mode"] == "Remote" else 0)
                 + (0.3 if m["size"] == "Startup" else 0))
        shortlisted = rng.random() < _logistic(logit)

        app_id = len(applications) + 1
        timeline = [("applied", applied, None)]
        status = "Applied"
        d = applied
        if rng.random() < (0.85 if shortlisted else 0.55):
            d = d + timedelta(days=rng.randint(1, 5))
            timeline.append(("viewed", d, None)); status = "Viewed"
        if shortlisted:
            d = d + timedelta(days=rng.randint(2, 10))
            timeline.append(("recruiter_reply", d, "Recruiter call to discuss profile"))
            timeline.append(("shortlisted", d, None)); status = "Shortlisted"
            if rng.random() < 0.6:
                d = d + timedelta(days=rng.randint(3, 10))
                timeline.append(("interview", d, "Round 1")); status = "Interview"
                r = rng.random()
                if r < 0.2:
                    d = d + timedelta(days=rng.randint(5, 14))
                    timeline.append(("offer", d, None)); status = "Offer"
                elif r < 0.75:
                    d = d + timedelta(days=rng.randint(3, 12))
                    timeline.append(("rejected", d, "Rejected after interview")); status = "Rejected"
        elif rng.random() < 0.3:
            d = d + timedelta(days=rng.randint(5, 25))
            timeline.append(("rejected", d, "Auto-rejection email")); status = "Rejected"

        timeline = [t for t in timeline if t[1] <= TODAY]
        status = _status_from(timeline)
        applications.append((app_id, job_id, applied.isoformat(), channel, variant, round(res.score, 1), status))
        for etype, edate, note in timeline:
            event_id += 1
            events.append((event_id, app_id, etype, edate.isoformat(), note))

    with sqlite3.connect(db_path) as conn:
        conn.executemany("INSERT INTO companies VALUES (?,?,?,?,?)", companies)
        conn.executemany("INSERT INTO skills VALUES (?,?,?)", skills)
        conn.executemany("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", jobs)
        conn.executemany("INSERT INTO job_skills VALUES (?,?,?)", job_skills)
        conn.executemany("INSERT INTO applications VALUES (?,?,?,?,?,?,?)", applications)
        conn.executemany("INSERT INTO application_events VALUES (?,?,?,?,?)", events)
    return {"companies": len(companies), "jobs": len(jobs), "applications": len(applications),
            "events": len(events)}


_STATUS_ORDER = {"applied": "Applied", "viewed": "Viewed", "recruiter_reply": "Viewed",
                 "shortlisted": "Shortlisted", "interview": "Interview", "offer": "Offer",
                 "rejected": "Rejected", "withdrawn": "Withdrawn"}


def _status_from(timeline: list) -> str:
    return _STATUS_ORDER[timeline[-1][0]]


if __name__ == "__main__":
    print(generate())
