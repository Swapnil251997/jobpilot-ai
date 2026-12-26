from jobpilot.analysis import list_queries, run
from jobpilot.config import RESUME_PATH
from jobpilot.matcher import ResumeMatcher, split_required_optional
from jobpilot.skills_catalog import extract_skills


def test_every_analysis_query_runs_and_returns_rows():
    queries = list_queries()
    assert len(queries) >= 15
    for q in queries:
        assert q.question, f"{q.key} is missing its '-- Q:' line"
        df = run(q)
        assert not df.empty, f"{q.key} returned no rows"


def test_funnel_is_monotonic():
    q = next(q for q in list_queries() if q.key == "01_funnel_overall")
    apps = run(q)["apps"].tolist()
    assert apps == sorted(apps, reverse=True)


def test_skill_extraction():
    s = extract_skills("Strong SQL and Power BI; write BRDs; UPI payments; exposure to GenAI.")
    assert {"SQL", "Power BI", "BRD/FRD", "Payments", "GenAI / LLMs"} <= s


def test_optional_skills_detected():
    req, opt = split_required_optional("Must know SQL and Jira. Snowflake is a plus.")
    assert req == {"SQL", "Jira"} and opt == {"Snowflake"}


def test_matcher_ranks_relevant_jd_higher():
    m = ResumeMatcher(RESUME_PATH.read_text())
    good = m.match("Business Analyst: SQL, BRD/FRD, stakeholder management, payments, Power BI dashboards.")
    bad = m.match("Embedded C firmware engineer: RTOS, Verilog, Kubernetes, AWS, Azure, Snowflake.")
    assert good.score > 75 > bad.score
    assert "Snowflake" in bad.missing_required
