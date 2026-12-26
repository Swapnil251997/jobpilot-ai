"""Skill dictionary used for extraction from resumes and job descriptions.

Each skill has a category and a list of regex aliases (matched case-insensitively on word boundaries).
Extend this list as you see new skills in real job posts.
"""

from __future__ import annotations

import re
from functools import lru_cache

SKILLS: dict[str, tuple[str, list[str]]] = {
    # Data
    "SQL": ("Data", [r"sql", r"t-?sql", r"pl/?sql", r"mysql", r"postgres(?:ql)?"]),
    "Python": ("Data", [r"python"]),
    "Pandas": ("Data", [r"pandas"]),
    "NumPy": ("Data", [r"numpy"]),
    "Excel": ("Data", [r"excel", r"vlookup", r"pivot tables?"]),
    "Statistics": ("Data", [r"statistics", r"statistical", r"hypothesis testing", r"a/b testing"]),
    "R": ("Data", [r"\br\b(?= programming| language|,)"]),
    "SAS": ("Data", [r"sas"]),
    # BI
    "Power BI": ("BI", [r"power ?bi", r"dax"]),
    "Tableau": ("BI", [r"tableau"]),
    "Looker Studio": ("BI", [r"looker(?: studio)?", r"data studio"]),
    "Dashboarding": ("BI", [r"dashboards?", r"mis reports?", r"reporting"]),
    # Cloud / data platforms
    "BigQuery": ("Cloud", [r"big ?query", r"gcp", r"google cloud"]),
    "Snowflake": ("Cloud", [r"snowflake"]),
    "AWS": ("Cloud", [r"aws", r"amazon web services", r"redshift"]),
    "Azure": ("Cloud", [r"azure"]),
    "ETL": ("Cloud", [r"etl", r"data pipelines?", r"airflow", r"dbt"]),
    # BA practice
    "Requirements Gathering": ("BA Practice", [r"requirements? gathering", r"requirement elicitation", r"elicit"]),
    "BRD/FRD": ("BA Practice", [r"brds?", r"frds?", r"business requirements? documents?", r"functional specifications?"]),
    "User Stories": ("BA Practice", [r"user stor(?:y|ies)", r"acceptance criteria"]),
    "Process Mapping": ("BA Practice", [r"process mapping", r"process flows?", r"bpmn", r"as-is", r"to-be"]),
    "Stakeholder Management": ("BA Practice", [r"stakeholder management", r"stakeholders?"]),
    "UAT": ("BA Practice", [r"uat", r"user acceptance testing"]),
    "Agile": ("BA Practice", [r"agile", r"scrum", r"sprints?"]),
    "Jira": ("Tooling", [r"jira"]),
    "Confluence": ("Tooling", [r"confluence"]),
    # Domain
    "Payments": ("Domain", [r"payments?", r"upi", r"card networks?", r"merchant acquiring", r"pos", r"edc"]),
    "Retail Banking": ("Domain", [r"retail banking", r"core banking", r"casa", r"deposits"]),
    "Lending": ("Domain", [r"lending", r"loans?", r"credit risk", r"underwriting"]),
    "Temenos T24": ("Domain", [r"temenos", r"t24"]),
    "Healthcare": ("Domain", [r"healthcare", r"claims", r"hospital"]),
    "Operations": ("Domain", [r"operations", r"ops excellence", r"process improvement"]),
    "Marketing Analytics": ("Domain", [r"marketing analytics", r"campaign analytics", r"ga4", r"google analytics"]),
    # AI
    "Machine Learning": ("AI", [r"machine learning", r"\bml\b", r"predictive model(?:l)?ing", r"scikit-?learn"]),
    "GenAI / LLMs": ("AI", [r"gen ?ai", r"generative ai", r"llms?", r"large language models?", r"chatgpt", r"gemini"]),
    "Prompt Engineering": ("AI", [r"prompt engineering", r"prompting"]),
    "NLP": ("AI", [r"\bnlp\b", r"natural language processing", r"text analytics"]),
    "Chatbots": ("AI", [r"chatbots?", r"conversational ai", r"virtual assistants?"]),
}


@lru_cache(maxsize=None)
def _compiled() -> list[tuple[str, re.Pattern]]:
    out = []
    for name, (_cat, aliases) in SKILLS.items():
        pattern = "|".join(f"(?:{a})" if a.startswith(r"\b") else rf"\b(?:{a})\b" for a in aliases)
        out.append((name, re.compile(pattern, re.IGNORECASE)))
    return out


def extract_skills(text: str) -> set[str]:
    """Return the canonical skill names mentioned in a piece of text."""
    return {name for name, pat in _compiled() if pat.search(text or "")}


def category_of(skill: str) -> str:
    return SKILLS.get(skill, ("Other", []))[0]
