"""Shared paths and supported operational scopes."""
import os
from pathlib import Path
from typing import Literal

APP_DIR = Path(__file__).resolve().parents[1]
ROOT = APP_DIR.parents[1]
DATA_DIR = Path(os.environ.get("SRE_DATA_DIR", ROOT / "data"))
CORPUS = ROOT / "knowledge"
SQL_DIR = APP_DIR / "storage" / "sql"
DIST = ROOT / "frontend" / "dist"

Environment = Literal["all", "prod", "test", "dev"]
ENVS = ["prod", "test", "dev"]
