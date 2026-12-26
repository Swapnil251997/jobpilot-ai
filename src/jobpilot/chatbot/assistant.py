"""The conversational layer: routes each message to the right skill and keeps short-term memory.

Intents
- match_jd     : user pastes a job description -> NLP match score, gaps, tailoring advice
- job_chances  : "what are my chances for job 220?" -> ML shortlist probability per channel
- skill_gap    : "what should I learn next?" -> market demand minus resume skills (SQL + NLP)
- data_question: anything about my applications/jobs -> text-to-SQL (LLM, or offline templates)
- advice       : open career questions -> LLM answer grounded in my own funnel numbers
- help         : greetings / what can you do
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

from .. import config
from ..db import query_df
from ..matcher import ResumeMatcher
from ..skills_catalog import extract_skills
from .llm import LLM, get_llm
from .text_to_sql import SQLAnswer, llm_to_sql, offline_to_sql

HELP_TEXT = """I'm JobPilot, your job-search co-pilot. Try:
- "Which channel gets me shortlisted most?"
- "How many applications did I send in Pune?"
- "Show my funnel" / "Where do I get ghosted?" / "Shortlist rate by industry"
- "What should I apply to next?"
- "What are my chances for job 220?"
- "What skills should I learn next?"
- Paste a full job description to get a match score and the gaps to fix before applying."""

SUMMARY_SYSTEM = (
    "You are JobPilot, a concise career analytics assistant for a Business Analyst's own job search. "
    "Answer in 2-4 short sentences using ONLY the numbers in the result table. Do not invent data. "
    "End with one practical next step when it is useful. Plain text, no markdown tables."
)
TAILOR_SYSTEM = (
    "You are a resume coach. Given a job description, the candidate's resume, and the skills the matcher "
    "found missing, give 3 short, honest tailoring tips. Only suggest rephrasing or highlighting experience "
    "that is actually in the resume; for true gaps, say to learn it or address it in a cover note. Never "
    "suggest claiming a skill the resume does not show. Bullet list, max 70 words total."
)
ADVICE_SYSTEM = (
    "You are JobPilot, a practical career coach for a Business Analyst job search in India. Use the funnel "
    "statistics provided as evidence where relevant. Be specific and brief (max 120 words)."
)


@dataclass
class Reply:
    text: str
    intent: str
    df: pd.DataFrame | None = None
    sql: str | None = None
    source: str = "offline"               # gemini / template / rules
    extras: dict = field(default_factory=dict)


class Assistant:
    def __init__(self, llm: LLM | None = None, use_llm: bool = True):
        self.llm = llm if llm is not None else (get_llm() if use_llm else None)
        self.resume_text = config.RESUME_PATH.read_text(encoding="utf-8")
        self.sql_history: list[tuple[str, str]] = []
        self.turns: list[tuple[str, str]] = []
        self._matcher: ResumeMatcher | None = None

    @property
    def mode(self) -> str:
        return self.llm.name if self.llm else "offline (no API key)"

    # ------------------------------------------------------------------ routing
    def route(self, message: str) -> tuple[str, dict]:
        m = message.strip()
        low = m.lower()
        if len(m) > 350 or re.search(r"(job description|^jd[:\s]|responsibilities|requirements:)", low):
            return "match_jd", {}
        job = re.search(r"\bjob\s*(?:id)?\s*#?\s*(\d+)\b", low)
        if job and re.search(r"chance|probab|likely|odds|should i|which channel|how to apply", low):
            return "job_chances", {"job_id": int(job.group(1))}
        if re.search(r"(skills?|what).*(learn|upskill|improve|missing|gap)", low):
            return "skill_gap", {}
        if re.fullmatch(r"(hi|hello|hey|help|what can you do\??|thanks?( you)?)[!. ]*", low):
            return "help", {}
        if self.llm and re.search(r"^(how (do|should|can) i|tips|advice|should i)\b", low) and not re.search(
                r"\b(rate|count|how many|which channel|by)\b", low):
            return "advice", {}
        return "data_question", {}

    def ask(self, message: str) -> Reply:
        intent, args = self.route(message)
        handler = getattr(self, f"_{intent}")
        reply = handler(message, **args)
        self.turns.append((message, reply.text))
        return reply

    # ------------------------------------------------------------------ handlers
    def _help(self, message: str) -> Reply:
        return Reply(HELP_TEXT, "help", source="rules")

    def _data_question(self, message: str) -> Reply:
        ans: SQLAnswer | None = None
        note = ""
        if self.llm:
            try:
                ans = llm_to_sql(self.llm, message, self.sql_history)
            except Exception as e:  # network / quota problems -> fall back
                note = f" (LLM unavailable: {type(e).__name__}; answered with offline templates)"
        if ans is None:
            ans = offline_to_sql(message)
            if ans is None:
                return Reply("I couldn't map that to a query in offline mode. Add a GEMINI_API_KEY for free-form "
                             "questions, or try one of these:\n\n" + HELP_TEXT, "data_question", source="rules")
        if ans.error:
            return Reply(f"I wrote a query but it didn't run: {ans.error}", "data_question", sql=ans.sql,
                         source=ans.source)
        self.sql_history.append((message, ans.sql))
        text = self._summarise(message, ans.df) + note
        return Reply(text, "data_question", df=ans.df, sql=ans.sql,
                     source="gemini" if ans.source.startswith("llm") else "template")

    def _summarise(self, question: str, df: pd.DataFrame) -> str:
        if df is None or df.empty:
            return "No matching rows — the filters may be too narrow."
        if self.llm:
            try:
                table = df.head(30).to_markdown(index=False)
                return self.llm.generate(SUMMARY_SYSTEM, f"Question: {question}\n\nResult:\n{table}")
            except Exception:
                pass
        return _offline_summary(df)

    def _match_jd(self, message: str) -> Reply:
        if self._matcher is None:
            corpus = query_df("SELECT description FROM jobs LIMIT 1000")["description"].tolist()
            self._matcher = ResumeMatcher(self.resume_text, corpus)
        res = self._matcher.match(message)
        lines = [f"**Match score: {res.score:.0f}/100** — {res.verdict}.",
                 f"Skills you already show: {', '.join(res.matched_skills) or 'none detected'}."]
        if res.missing_required:
            lines.append(f"Gaps the JD asks for: {', '.join(res.missing_required)}.")
        jd_skills = extract_skills(message)
        if not jd_skills:
            lines.append("I couldn't detect specific skills in this text — is it the full JD?")
        if self.llm and res.missing_required:
            try:
                tips = self.llm.generate(TAILOR_SYSTEM, f"JOB DESCRIPTION:\n{message[:4000]}\n\nRESUME:\n"
                                         f"{self.resume_text[:4000]}\n\nMISSING: {res.missing_required}")
                lines.append("\n**How to tailor your resume:**\n" + tips)
            except Exception:
                pass
        return Reply("\n".join(lines), "match_jd", source="gemini" if self.llm else "rules",
                     extras=res.to_dict())

    def _job_chances(self, message: str, job_id: int) -> Reply:
        from ..model import best_channel_for_job, load_model

        if load_model() is None:
            return Reply("The prediction model isn't trained yet. Run `python -m jobpilot.model` first.",
                         "job_chances", source="rules")
        try:
            df = best_channel_for_job(job_id)
        except ValueError as e:
            return Reply(str(e), "job_chances", source="rules")
        top, worst = df.iloc[0], df.iloc[-1]
        text = (f"**{top['title']} at {top['company']}** (match score {top['match_score']:.0f}). "
                f"Estimated shortlist chance if you apply today: {top['shortlist_probability']:.0%} via "
                f"{top['channel']}, vs {worst['shortlist_probability']:.0%} via {worst['channel']}. "
                "These are model estimates from your own history, not guarantees.")
        view = df[["channel", "resume_variant", "shortlist_probability"]].copy()
        view["shortlist_probability"] = (view["shortlist_probability"] * 100).round(1).astype(str) + "%"
        return Reply(text, "job_chances", df=view, source="model")

    def _skill_gap(self, message: str) -> Reply:
        have = extract_skills(self.resume_text)
        demand = query_df(
            "SELECT s.name AS skill, s.category, COUNT(*) AS jobs_requiring, "
            "ROUND(100.0*COUNT(*)/(SELECT COUNT(*) FROM jobs),1) AS pct_of_jobs "
            "FROM job_skills js JOIN skills s USING (skill_id) WHERE js.is_required = 1 "
            "GROUP BY s.name ORDER BY jobs_requiring DESC")
        gaps = demand[~demand["skill"].isin(have)].head(8).reset_index(drop=True)
        if gaps.empty:
            return Reply("Your resume already covers every skill the jobs in your tracker require.", "skill_gap",
                         source="rules")
        top = gaps.iloc[0]
        text = (f"The most-requested skill missing from your resume is **{top['skill']}** "
                f"(must-have in {top['pct_of_jobs']}% of tracked jobs). Next: "
                + ", ".join(gaps["skill"].iloc[1:4]) + ". Learn one, add a small proof project, then update "
                "the resume.")
        return Reply(text, "skill_gap", df=gaps, source="sql+nlp")

    def _advice(self, message: str) -> Reply:
        stats = query_df("SELECT COUNT(*) apps, ROUND(100*AVG(got_response),1) response_pct, "
                         "ROUND(100*AVG(was_shortlisted),1) shortlist_pct, SUM(got_interview) interviews, "
                         "SUM(got_offer) offers FROM v_application_funnel").to_dict("records")[0]
        try:
            text = self.llm.generate(ADVICE_SYSTEM, f"My funnel: {stats}\n\nQuestion: {message}", temperature=0.4)
            return Reply(text, "advice", source="gemini")
        except Exception as e:
            return Reply(f"I couldn't reach the LLM ({type(e).__name__}). Your funnel so far: {stats}.", "advice",
                         source="rules")


def _label(row: pd.Series, df: pd.DataFrame) -> str:
    """Human label for a row: company + title when present, else the first text column."""
    if {"company", "title"} <= set(df.columns):
        return f"{row['title']} at {row['company']}"
    text_cols = [c for c in df.columns if df[c].dtype == object]
    return str(row[text_cols[0] if text_cols else df.columns[0]])


def _offline_summary(df: pd.DataFrame) -> str:
    """Template summary used when no LLM is configured."""
    if len(df) == 1 and len(df.columns) <= 6:
        return "Result: " + ", ".join(f"{c.replace('_', ' ')} = {v}" for c, v in df.iloc[0].items()) + "."
    rate_cols = [c for c in df.columns if c.endswith("_pct") and pd.api.types.is_numeric_dtype(df[c])]
    if rate_cols:
        col = rate_cols[-1]
        nice = col.replace("_pct", "").replace("_", " ")
        if df[col].nunique() > 1:
            best, worst = df.loc[df[col].idxmax()], df.loc[df[col].idxmin()]
            return (f"{len(df)} rows. Highest {nice}: {_label(best, df)} ({best[col]}%). "
                    f"Lowest: {_label(worst, df)} ({worst[col]}%).")
        return f"{len(df)} rows, all at {df[col].iloc[0]}% {nice}. Top of the list: {_label(df.iloc[0], df)}."
    return f"{len(df)} rows. First: {_label(df.iloc[0], df)}."
