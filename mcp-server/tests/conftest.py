"""Fixtures shared by all tests."""

from pathlib import Path

import pytest

from campaign_studio.config import ROOT_ENV_VAR

BRAND_YAML = """\
name: Test Coffee
tone: warm
banned_words: [cheap, best ever]
colors: ["#1B2A41", "#F2B544"]
rules:
  - max_slogan_words: 7
  - no health claims
"""


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A temporary project folder, so tests never touch the real output/."""
    (tmp_path / "brand").mkdir()
    (tmp_path / "brand" / "nordlys.yaml").write_text(BRAND_YAML, encoding="utf-8")
    (tmp_path / "output").mkdir()
    monkeypatch.setenv(ROOT_ENV_VAR, str(tmp_path))
    monkeypatch.delenv("IMAGE_PROVIDER", raising=False)
    monkeypatch.delenv("VOICE_PROVIDER", raising=False)
    monkeypatch.delenv("MAX_PAID_IMAGES_PER_CAMPAIGN", raising=False)
    monkeypatch.delenv("MAX_PAID_SOUNDS_PER_CAMPAIGN", raising=False)
    return tmp_path.resolve()
