"""Application configuration."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = str(DATA_DIR / "uzex.duckdb")
RAW_DATA_DIR = str(DATA_DIR / "raw" / "uzex_spot_data")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

# Frontend static files
FRONTEND_DIR = BASE_DIR / "app" / "frontend"
