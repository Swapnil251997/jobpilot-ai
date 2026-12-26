"""Point the whole package at a throw-away database BEFORE it is imported, then build sample data once."""

import os
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="jobpilot_test_"))
os.environ["JOBPILOT_DB"] = str(_TMP / "test.db")
os.environ["JOBPILOT_MODEL_DIR"] = str(_TMP / "models")
os.environ["GEMINI_API_KEY"] = ""          # tests never call a real LLM
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


@pytest.fixture(scope="session", autouse=True)
def sample_db():
    from jobpilot import sample_data
    from jobpilot.model import train

    sample_data.generate(n_jobs=400)
    train()
    return Path(os.environ["JOBPILOT_DB"])
