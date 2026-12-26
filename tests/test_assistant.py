"""Assistant tests: offline mode, plus the LLM path with a scripted fake LLM (no network)."""

from jobpilot.chatbot import Assistant
from jobpilot.model import best_channel_for_job, load_training_data


class FakeLLM:
    """Returns scripted outputs in order, and records prompts so tests can inspect them."""

    name = "fake"

    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.prompts = []

    def generate(self, system, prompt, temperature=0.0):
        self.prompts.append(prompt)
        return self.outputs.pop(0)


def test_routing():
    a = Assistant(use_llm=False)
    assert a.route("hello")[0] == "help"
    assert a.route("What are my chances for job 12?") == ("job_chances", {"job_id": 12})
    assert a.route("what skills should I learn next")[0] == "skill_gap"
    assert a.route("x " * 400)[0] == "match_jd"
    assert a.route("shortlist rate by channel")[0] == "data_question"


def test_offline_data_question():
    r = Assistant(use_llm=False).ask("Which channel gets me shortlisted most?")
    assert r.df is not None and "shortlist_rate_pct" in r.df.columns
    assert r.source == "template"


def test_llm_path_runs_sql_and_summarises():
    llm = FakeLLM(["```sql\nSELECT channel, COUNT(*) AS n FROM v_application_funnel GROUP BY channel\n```",
                   "Naukri is your biggest channel."])
    r = Assistant(llm=llm).ask("how many applications per channel")
    assert r.source == "gemini" and r.df is not None and len(r.df) >= 3
    assert r.text == "Naukri is your biggest channel."
    assert "v_application_funnel" in llm.prompts[0]          # schema was given to the model


def test_llm_self_corrects_after_error():
    llm = FakeLLM(["SELECT nope FROM jobs", "SELECT COUNT(*) AS n FROM jobs", "There are 400 jobs."])
    r = Assistant(llm=llm).ask("how many jobs are tracked")
    assert r.df["n"].iloc[0] == 400
    assert "failed with" in llm.prompts[1]


def test_llm_malicious_sql_is_blocked():
    llm = FakeLLM(["DROP TABLE jobs"])
    r = Assistant(llm=llm).ask("delete everything")
    assert "guardrail" in r.text.lower()
    assert Assistant(use_llm=False).ask("how many applications").df is not None   # data still there


def test_follow_up_gets_history():
    llm = FakeLLM(["SELECT COUNT(*) AS n FROM v_application_funnel WHERE location='Pune'", "ok",
                   "SELECT COUNT(*) AS n FROM v_application_funnel WHERE location='Pune' AND got_interview=1", "ok"])
    a = Assistant(llm=llm)
    a.ask("how many applications in Pune")
    a.ask("and how many of those got interviews?")
    assert "location='Pune'" in llm.prompts[2]               # previous SQL included in the follow-up prompt


def test_jd_match_and_skill_gap():
    a = Assistant(use_llm=False)
    jd = "Job description: Business Analyst. Requirements: SQL, Jira, Confluence, Agile, user stories. " * 5
    r = a.ask(jd)
    assert r.intent == "match_jd" and "Jira" in r.extras["missing_required"]
    assert a.ask("what skills should I learn").df is not None


def test_model_outputs_probabilities():
    df = best_channel_for_job(1)
    assert df["shortlist_probability"].between(0, 1).all()
    assert len(load_training_data()) > 100
