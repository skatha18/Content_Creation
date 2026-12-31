"""Shared paths and environment loading for the multi-niche daily pipeline."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "output"
HISTORY_LOG = ROOT / "history_log.json"
PATTERN_LOG = ROOT / "pattern_log.json"
POST_LOG = ROOT / "post_log.json"
RESEARCH_LOG = ROOT / "research_log.json"
PREVIEW_REEL = ROOT / "preview_reel.mp4"
PREVIEW_DIR = ROOT / "output" / "previews"

GRAPH_BASE_URL = "https://graph.facebook.com"
GRAPH_VERSION = "v21.0"
BASE_URL = f"{GRAPH_BASE_URL}/{GRAPH_VERSION}"

NAVY = "#121622"
GOLD = "#D4AF37"
CREAM = "#F6F1E7"


def load_env() -> None:
    load_dotenv(ROOT / ".env")
    load_dotenv(ROOT / "Config.env", override=False)


def env(name: str) -> str:
    load_env()
    return os.getenv(name, "").strip()
