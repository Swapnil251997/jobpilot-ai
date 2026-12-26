"""Resume-vs-job-description matching (NLP module).

Score = 60% must-have skill coverage + 25% overall skill coverage + 15% TF-IDF text similarity.
The skill parts make the score explainable ("you have 5 of 7 must-haves"); TF-IDF catches
wording overlap the skill dictionary misses.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .skills_catalog import extract_skills

WEIGHT_REQUIRED, WEIGHT_ALL, WEIGHT_TEXT = 0.60, 0.25, 0.15
OPTIONAL_CUES = re.compile(r"\b(plus|good to have|nice to have|preferred|bonus|desirable|exposure to)\b", re.I)


def split_required_optional(jd_text: str) -> tuple[set[str], set[str]]:
    """Skills mentioned only in sentences like 'X is a plus' / 'good to have: X' count as optional."""
    sentences = re.split(r"(?<=[.!?;])\s+|\n+", jd_text)
    required, optional = set(), set()
    for s in sentences:
        (optional if OPTIONAL_CUES.search(s) else required).update(extract_skills(s))
    return required, optional - required


@dataclass
class MatchResult:
    score: float                          # 0-100
    text_similarity: float                # 0-1 cosine
    matched_skills: list[str] = field(default_factory=list)
    missing_required: list[str] = field(default_factory=list)
    missing_optional: list[str] = field(default_factory=list)

    @property
    def verdict(self) -> str:
        if self.score >= 75:
            return "Strong match — apply today"
        if self.score >= 55:
            return "Good match — tailor the resume to the gaps first"
        if self.score >= 40:
            return "Stretch role — apply only with a referral or a strong cover note"
        return "Weak match — probably skip"

    def to_dict(self) -> dict:
        return {
            "score": round(self.score, 1),
            "verdict": self.verdict,
            "text_similarity": round(self.text_similarity, 3),
            "matched_skills": self.matched_skills,
            "missing_required": self.missing_required,
            "missing_optional": self.missing_optional,
        }


class ResumeMatcher:
    """Fit once on a corpus of job descriptions, then score any JD against the resume."""

    def __init__(self, resume_text: str, corpus: list[str] | None = None):
        self.resume_text = resume_text
        self.resume_skills = extract_skills(resume_text)
        docs = [resume_text] + list(corpus or [])
        self.vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=1, sublinear_tf=True)
        self.vectorizer.fit(docs)
        self._resume_vec = self.vectorizer.transform([resume_text])

    def text_similarity(self, jd_text: str) -> float:
        return float(cosine_similarity(self._resume_vec, self.vectorizer.transform([jd_text]))[0, 0])

    def match(self, jd_text: str, required: set[str] | None = None, optional: set[str] | None = None) -> MatchResult:
        """Score a JD. If required/optional skills are not given, they are extracted from the text
        and all treated as required."""
        if required is None and optional is None:
            required, optional = split_required_optional(jd_text)
        required, optional = set(required or ()), set(optional or ())
        all_skills = required | optional

        req_cov = len(required & self.resume_skills) / len(required) if required else 1.0
        all_cov = len(all_skills & self.resume_skills) / len(all_skills) if all_skills else 1.0
        # TF-IDF cosines between a resume and a JD rarely exceed ~0.5, so rescale to 0-1.
        sim = self.text_similarity(jd_text)
        sim_scaled = min(sim / 0.5, 1.0)

        score = 100 * (WEIGHT_REQUIRED * req_cov + WEIGHT_ALL * all_cov + WEIGHT_TEXT * sim_scaled)
        return MatchResult(
            score=score,
            text_similarity=sim,
            matched_skills=sorted(all_skills & self.resume_skills),
            missing_required=sorted(required - self.resume_skills),
            missing_optional=sorted(optional - self.resume_skills),
        )
