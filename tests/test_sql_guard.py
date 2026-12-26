import pytest

from jobpilot.chatbot.sql_guard import UnsafeSQLError, run_safe, validate


@pytest.mark.parametrize("sql", [
    "DROP TABLE jobs",
    "DELETE FROM applications",
    "SELECT 1; DROP TABLE jobs",
    "UPDATE jobs SET title = 'x'",
    "PRAGMA table_info(jobs)",
    "ATTACH DATABASE 'x.db' AS x",
    "WITH x AS (SELECT 1) INSERT INTO skills(name, category) SELECT 'a','b'",
    "",
])
def test_blocks_unsafe_sql(sql):
    with pytest.raises(UnsafeSQLError):
        validate(sql)


def test_allows_select_and_adds_limit():
    out = validate("SELECT * FROM jobs")
    assert out.endswith("LIMIT 200")


def test_keywords_inside_strings_are_fine():
    df = run_safe("SELECT 'drop-off; delete' AS label")
    assert df.iloc[0, 0] == "drop-off; delete"


def test_existing_limit_kept():
    assert validate("select * from jobs limit 5") == "select * from jobs limit 5"


def test_read_only_connection_blocks_writes_even_if_validator_is_bypassed():
    from jobpilot.db import connect

    with connect(read_only=True) as conn, pytest.raises(Exception):
        conn.execute("DELETE FROM jobs")


def test_run_safe_returns_rows():
    df = run_safe("SELECT COUNT(*) AS n FROM jobs")
    assert df["n"].iloc[0] == 400
