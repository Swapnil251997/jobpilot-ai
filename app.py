"""JobPilot AI — Streamlit front end.

Run:  streamlit run app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import altair as alt
import pandas as pd
import streamlit as st

from jobpilot import config
from jobpilot.analysis import list_queries, run
from jobpilot.chatbot import Assistant
from jobpilot.db import query_df

SERIES = "#257de0"   # single-series colour (validated palette slot 1)

st.set_page_config(page_title="JobPilot AI", page_icon="🧭", layout="wide")


# ------------------------------------------------------------------ bootstrap
def ensure_data() -> None:
    if not config.DB_PATH.exists():
        from jobpilot.sample_data import generate

        with st.spinner("First run: building the sample database..."):
            generate()
    if not (config.MODEL_DIR / "shortlist_model.joblib").exists():
        from jobpilot.model import train

        with st.spinner("Training the shortlist model..."):
            train()


ensure_data()

if "assistant" not in st.session_state:
    st.session_state.assistant = Assistant()
    st.session_state.messages = []
bot: Assistant = st.session_state.assistant


def hbar(df: pd.DataFrame, cat: str, val: str, title: str, fmt: str = ".1f") -> alt.Chart:
    """Single-series horizontal bar chart: thin bars, rounded ends, hover tooltip, no legend."""
    return (
        alt.Chart(df, title=title)
        .mark_bar(color=SERIES, cornerRadiusEnd=4, size=14)
        .encode(
            y=alt.Y(f"{cat}:N", sort="-x", title=None),
            x=alt.X(f"{val}:Q", title=val.replace("_", " "), axis=alt.Axis(grid=True, gridOpacity=0.3)),
            tooltip=[alt.Tooltip(f"{cat}:N"), alt.Tooltip(f"{val}:Q", format=fmt)],
        )
        .properties(height=alt.Step(26))
    )


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.title("🧭 JobPilot AI")
    st.caption("Conversational analytics for your own job search")
    st.markdown(f"**LLM:** `{bot.mode}`")
    if not config.GEMINI_API_KEY:
        st.info("Running offline: common questions work via templates. Add `GEMINI_API_KEY` to `.env` "
                "for free-form questions, follow-ups and resume tailoring tips.")
    st.markdown(f"**Resume:** `{config.RESUME_PATH.name}`")
    if st.button("Clear chat"):
        st.session_state.assistant = Assistant()
        st.session_state.messages = []
        st.rerun()

chat_tab, dash_tab, match_tab, sql_tab, model_tab = st.tabs(
    ["💬 Chat", "📊 Dashboard", "🎯 JD Matcher", "🧮 SQL Explorer", "🤖 Model"])

# ------------------------------------------------------------------ chat
with chat_tab:
    if not st.session_state.messages:
        st.markdown("Ask anything about your job search. Examples:")
        cols = st.columns(3)
        examples = ["Which channel gets me shortlisted most?", "What should I apply to next?",
                    "What skills should I learn next?", "Show my funnel", "What are my chances for job 220?",
                    "Where do I get ghosted?"]
        for i, ex in enumerate(examples):
            if cols[i % 3].button(ex, width="stretch"):
                st.session_state.pending = ex
                st.rerun()

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("meta"):
                st.caption(msg["meta"])
            if msg.get("df") is not None:
                st.dataframe(msg["df"], width="stretch", hide_index=True)
            if msg.get("sql"):
                with st.expander("SQL used"):
                    st.code(msg["sql"], language="sql")

    prompt = st.chat_input("Ask a question, or paste a job description...")
    prompt = prompt or st.session_state.pop("pending", None)
    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.spinner("Thinking..."):
            reply = bot.ask(prompt)
        st.session_state.messages.append({
            "role": "assistant",
            "content": reply.text, "meta": f"intent: {reply.intent} · engine: {reply.source}",
            "df": reply.df, "sql": reply.sql})
        st.rerun()

# ------------------------------------------------------------------ dashboard
with dash_tab:
    k = query_df("SELECT COUNT(*) apps, SUM(got_response) resp, SUM(was_shortlisted) sl, "
                 "SUM(got_interview) iv, SUM(got_offer) offers FROM v_application_funnel").iloc[0]
    c = st.columns(5)
    c[0].metric("Applications", int(k.apps))
    for col, (label, val) in zip(c[1:], [("Responses", k.resp), ("Shortlisted", k.sl), ("Interviews", k.iv),
                                         ("Offers", k.offers)]):
        col.metric(label, int(val))
        col.caption(f"{val / k.apps:.1%} of applications")

    qs = {q.key: q for q in list_queries()}
    left, right = st.columns(2)
    funnel = run(qs["01_funnel_overall"])
    left.altair_chart(hbar(funnel.assign(stage=pd.Categorical(funnel.stage, funnel.stage)), "stage", "apps",
                           "Application funnel", fmt=".0f").encode(y=alt.Y("stage:N", sort=None, title=None)),
                      width="stretch")
    ch = run(qs["02_channel_performance"])
    right.altair_chart(hbar(ch, "channel", "shortlist_rate_pct", "Shortlist rate by channel (%)"),
                       width="stretch")

    left, right = st.columns(2)
    weekly = run(qs["06_weekly_trend"])
    line = (alt.Chart(weekly, title="Applications per week")
            .mark_line(color=SERIES, strokeWidth=2, point=alt.OverlayMarkDef(size=60, color=SERIES))
            .encode(x=alt.X("week_start:T", title=None), y=alt.Y("applications:Q", title="applications"),
                    tooltip=["week_start:T", "applications:Q", "shortlisted:Q", "rolling_4wk_avg:Q"]))
    left.altair_chart(line, width="stretch")
    speed = run(qs["04_speed_to_apply"])
    right.altair_chart(hbar(speed, "applied_after_posting", "shortlist_rate_pct",
                            "Shortlist rate by days from posting to applying (%)")
                       .encode(y=alt.Y("applied_after_posting:N", sort=None, title=None)),
                       width="stretch")

    skills = run(qs["08_skill_demand"]).head(12)
    st.altair_chart(hbar(skills, "skill", "pct_of_all_jobs", "Most requested skills (% of tracked jobs)"),
                    width="stretch")
    st.subheader("Best jobs you haven't applied to yet")
    st.dataframe(run(qs["12_best_unapplied_jobs"]), width="stretch", hide_index=True)

# ------------------------------------------------------------------ JD matcher
with match_tab:
    st.markdown("Paste a job description to score it against your resume.")
    jd = st.text_area("Job description", height=260)
    if st.button("Score this JD", type="primary") and jd.strip():
        reply = bot.ask("Job description:\n" + jd)
        st.markdown(reply.text)
        st.progress(min(int(reply.extras.get("score", 0)), 100) / 100)

# ------------------------------------------------------------------ SQL explorer
with sql_tab:
    queries = list_queries()
    choice = st.selectbox("Analysis", queries, format_func=lambda q: f"{q.key[:2]} · {q.question}")
    st.caption(f"Techniques: {choice.techniques}")
    st.dataframe(run(choice), width="stretch", hide_index=True)
    with st.expander("SQL", expanded=True):
        st.code(choice.sql, language="sql")

# ------------------------------------------------------------------ model
with model_tab:
    import json

    metrics_path = config.MODEL_DIR / "metrics.json"
    if metrics_path.exists():
        m = json.loads(metrics_path.read_text())
        st.markdown(f"**Best model:** `{m['best_model']}` · holdout ROC-AUC **{m['holdout_auc']}** · "
                    f"trained on {m['n_train_rows']} applications (base shortlist rate {m['base_rate']:.0%})")
        cv = pd.DataFrame(m["cv_auc"].items(), columns=["model", "cv_roc_auc"])
        drivers = pd.DataFrame(m["top_drivers"])
        a, b = st.columns(2)
        a.altair_chart(hbar(cv, "model", "cv_roc_auc", "5-fold CV ROC-AUC", fmt=".3f"), width="stretch")
        b.altair_chart(hbar(drivers, "feature", "auc_drop", "What drives shortlisting (permutation importance)",
                            fmt=".3f"), width="stretch")
        st.caption("Applications younger than 21 days are excluded from training because their outcome is not "
                   "known yet. Probabilities are estimates from your own history, not guarantees.")
