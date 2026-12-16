"""Resolve the checkout paths used by desktop commands."""

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[2]
TOPICS_FILE = BASE_DIR / "topics.yaml"
