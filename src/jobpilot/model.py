"""Predict the chance that an application gets shortlisted (ML module).

- Target: was_shortlisted (shortlisted, interview or offer).
- Right-censoring: applications younger than OUTCOME_WINDOW_DAYS are excluded from training,
  because their outcome is not known yet (treating them as "not shortlisted" would bias the model).
- Compares Logistic Regression, Random Forest and Gradient Boosting with stratified 5-fold CV
  (ROC-AUC), refits the best one, and stores it with its metrics and feature importances.

Run:  python -m jobpilot.model
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from . import config
from .db import query_df

OUTCOME_WINDOW_DAYS = 21
NUMERIC = ["match_score", "days_to_apply", "variant_matched"]
CATEGORICAL = ["channel", "seniority", "work_mode", "industry", "role_family", "size_band"]
TARGET = "was_shortlisted"
INTENDED_VARIANT = {"Business Analyst": "B", "AI Business Analyst": "G"}  # everything else -> "O"

FEATURE_SQL = """
SELECT f.application_id, f.job_id, f.match_score, f.days_to_apply, f.channel, f.resume_variant,
       f.seniority, f.work_mode, f.industry, f.role_family, c.size_band, f.applied_date,
       f.was_shortlisted
FROM v_application_funnel f
JOIN jobs j      ON j.job_id = f.job_id
JOIN companies c ON c.company_id = j.company_id
"""


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    intended = df["role_family"].map(INTENDED_VARIANT).fillna("O")
    df["variant_matched"] = (df["resume_variant"] == intended).astype(int)
    df["days_to_apply"] = df["days_to_apply"].clip(lower=0, upper=30)
    return df


def load_training_data(db_path: Path = config.DB_PATH) -> pd.DataFrame:
    df = add_features(query_df(FEATURE_SQL, db_path=db_path))
    as_of = pd.to_datetime(df["applied_date"]).max()
    mature = pd.to_datetime(df["applied_date"]) <= as_of - pd.Timedelta(days=OUTCOME_WINDOW_DAYS)
    return df[mature].reset_index(drop=True)


def _preprocess(scale: bool) -> ColumnTransformer:
    num = StandardScaler() if scale else "passthrough"
    return ColumnTransformer([
        ("num", num, NUMERIC),
        ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
    ])


def candidate_models() -> dict[str, Pipeline]:
    return {
        "logistic_regression": Pipeline([("prep", _preprocess(True)),
                                         ("clf", LogisticRegression(max_iter=2000))]),
        "random_forest": Pipeline([("prep", _preprocess(False)),
                                   ("clf", RandomForestClassifier(n_estimators=400, min_samples_leaf=5,
                                                                  random_state=0))]),
        "gradient_boosting": Pipeline([("prep", _preprocess(False)),
                                       ("clf", GradientBoostingClassifier(n_estimators=200, max_depth=2,
                                                                          learning_rate=0.05, random_state=0))]),
    }


@dataclass
class TrainReport:
    best_model: str
    cv_auc: dict
    holdout_auc: float
    n_train_rows: int
    base_rate: float
    top_drivers: list

    def to_dict(self) -> dict:
        return self.__dict__


def train(db_path: Path = config.DB_PATH, out_dir: Path = config.MODEL_DIR) -> TrainReport:
    df = load_training_data(db_path)
    X, y = df[NUMERIC + CATEGORICAL], df[TARGET].astype(int)
    if y.nunique() < 2 or len(df) < 40:
        raise ValueError("Not enough labelled applications yet to train (need 40+ with both outcomes).")

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=0)
    cv_auc = {name: round(float(cross_val_score(m, X, y, cv=cv, scoring="roc_auc").mean()), 3)
              for name, m in candidate_models().items()}
    best_name = max(cv_auc, key=cv_auc.get)

    # Honest holdout check for the chosen model, then refit on all data.
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.25, stratify=y, random_state=1)
    model = candidate_models()[best_name].fit(X_tr, y_tr)
    holdout_auc = float(roc_auc_score(y_te, model.predict_proba(X_te)[:, 1]))

    imp = permutation_importance(model, X_te, y_te, scoring="roc_auc", n_repeats=20, random_state=0)
    drivers = sorted(zip(X.columns, imp.importances_mean), key=lambda t: -t[1])
    top_drivers = [{"feature": f, "auc_drop": round(float(v), 4)} for f, v in drivers]

    final = candidate_models()[best_name].fit(X, y)
    out_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(final, out_dir / "shortlist_model.joblib")
    report = TrainReport(best_name, cv_auc, round(holdout_auc, 3), len(df), round(float(y.mean()), 3), top_drivers)
    (out_dir / "metrics.json").write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")
    return report


def load_model(out_dir: Path = config.MODEL_DIR) -> Pipeline | None:
    path = out_dir / "shortlist_model.joblib"
    return joblib.load(path) if path.exists() else None


def predict_job(job_id: int, channel: str = "LinkedIn", resume_variant: str | None = None,
                days_to_apply: int = 0, match_score: float | None = None,
                db_path: Path = config.DB_PATH) -> dict:
    """What-if prediction for a job you have not applied to yet (or a different channel/variant)."""
    model = load_model()
    if model is None:
        raise RuntimeError("No trained model. Run: python -m jobpilot.model")
    job = query_df(
        "SELECT j.job_id, j.title, j.role_family, j.seniority, j.work_mode, j.description, "
        "c.name AS company, c.industry, c.size_band FROM jobs j JOIN companies c USING (company_id) "
        "WHERE j.job_id = ?", (job_id,), db_path=db_path)
    if job.empty:
        raise ValueError(f"No job with id {job_id}")
    row = job.iloc[0].to_dict()
    if match_score is None:
        from .matcher import ResumeMatcher  # local import keeps model training light

        # Use the job's tagged skills (same basis as stored match scores) and the full JD corpus for TF-IDF.
        sk = query_df("SELECT s.name, js.is_required FROM job_skills js JOIN skills s USING (skill_id) "
                      "WHERE js.job_id = ?", (job_id,), db_path=db_path)
        corpus = query_df("SELECT description FROM jobs", db_path=db_path)["description"].tolist()
        matcher = ResumeMatcher(config.RESUME_PATH.read_text(encoding="utf-8"), corpus)
        if sk.empty:
            match_score = matcher.match(row["description"]).score
        else:
            match_score = matcher.match(row["description"], set(sk.loc[sk.is_required == 1, "name"]),
                                        set(sk.loc[sk.is_required == 0, "name"])).score
    variant = resume_variant or INTENDED_VARIANT.get(row["role_family"], "O")
    feats = add_features(pd.DataFrame([{**row, "match_score": match_score, "days_to_apply": days_to_apply,
                                        "channel": channel, "resume_variant": variant}]))
    p = float(model.predict_proba(feats[NUMERIC + CATEGORICAL])[0, 1])
    return {"job_id": job_id, "company": row["company"], "title": row["title"], "channel": channel,
            "resume_variant": variant, "match_score": round(float(match_score), 1),
            "shortlist_probability": round(p, 3)}


def best_channel_for_job(job_id: int, db_path: Path = config.DB_PATH) -> pd.DataFrame:
    channels = ["Referral", "Email to recruiter", "Greenhouse", "LinkedIn", "Naukri", "Company Site"]
    rows = [predict_job(job_id, ch, db_path=db_path) for ch in channels]
    return pd.DataFrame(rows).sort_values("shortlist_probability", ascending=False).reset_index(drop=True)


if __name__ == "__main__":
    r = train()
    print(json.dumps(r.to_dict(), indent=2))
    np.set_printoptions(suppress=True)
