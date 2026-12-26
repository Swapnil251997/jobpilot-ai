"""Central paths and settings. Override with environment variables or a .env file."""

from __future__ import annotations

import os
from pathlib import Path

try:  # optional dependency
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

ROOT = Path(__file__).resolve().parents[2]
SQL_DIR = ROOT / "sql"
DATA_DIR = ROOT / "data"
SAMPLE_DIR = DATA_DIR / "sample"
MODEL_DIR = Path(os.getenv("JOBPILOT_MODEL_DIR", ROOT / "models"))

DB_PATH = Path(os.getenv("JOBPILOT_DB", DATA_DIR / "jobpilot.db"))
RESUME_PATH = Path(os.getenv("JOBPILOT_RESUME", SAMPLE_DIR / "sample_resume.txt"))

# LLM settings. With no key the chatbot runs in offline mode (rule-based SQL templates).
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# Guardrails for generated SQL
MAX_ROWS = int(os.getenv("JOBPILOT_MAX_ROWS", "200"))
