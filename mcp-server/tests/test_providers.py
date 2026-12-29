"""Tests for the image and voice providers."""

import shutil
import subprocess
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import pytest

from campaign_studio.providers.base import ImageProvider, ProviderError, VoiceProvider
from campaign_studio.providers.macos_say import SayVoiceProvider
from campaign_studio.providers.placeholder_svg import PlaceholderSvgProvider

COLORS = ["#1B2A41", "#F2B544", "#F5F1E8"]
VOICES = """\
Bad News            en_US    # Hello! My name is Bad News.
Ioana (Romanian (Romania)) ro_RO    # Salut! Numele meu este Ioana.
"""


def test_providers_match_protocols() -> None:
    image: ImageProvider = PlaceholderSvgProvider()
    voice: VoiceProvider = SayVoiceProvider("Ioana")
    assert (image.file_extension, voice.file_extension) == (".svg", ".m4a")


# --- images ---


def render(prompt: str, path: Path, colors: list[str] = COLORS) -> str:
    PlaceholderSvgProvider().generate(prompt, colors, path)
    return path.read_text(encoding="utf-8")


def test_svg_is_valid_and_uses_brand_colors(tmp_path: Path) -> None:
    svg = render("O cană caldă la fereastră", tmp_path / "a.svg")
    ElementTree.fromstring(svg)
    assert "O cană caldă la fereastră" in svg
    assert all(color in svg for color in COLORS)


def test_svg_escapes_markup_and_drops_control_characters(tmp_path: Path) -> None:
    svg = render("<script>alert(1)</script> & milk\x00", tmp_path / "a.svg")
    ElementTree.fromstring(svg)
    assert "<script>" not in svg


def test_svg_same_prompt_same_image(tmp_path: Path) -> None:
    first = render("Sunrise", tmp_path / "a.svg")
    assert first == render("Sunrise", tmp_path / "b.svg")
    assert first != render("Sunset", tmp_path / "c.svg")


def test_svg_shortens_long_prompts(tmp_path: Path) -> None:
    svg = render("coffee " * 200, tmp_path / "a.svg")
    assert svg.count("<tspan") == 8
    assert "…" in svg


def test_svg_needs_a_color(tmp_path: Path) -> None:
    with pytest.raises(ProviderError, match="color"):
        render("Sunrise", tmp_path / "a.svg", colors=[])


# --- voice (fake `say`, works on any system) ---


@pytest.fixture
def fake_say(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Replace the real command and record how it was called."""
    calls: list[dict[str, Any]] = []

    def run(command: list[str], **options: Any) -> subprocess.CompletedProcess[str]:
        calls.append({"command": command, "input": options["input"]})
        if "-o" in command:
            Path(command[command.index("-o") + 1]).write_bytes(b"audio")
            return subprocess.CompletedProcess(command, 0, "", "")
        return subprocess.CompletedProcess(command, 0, VOICES, "")

    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(subprocess, "run", run)
    return calls


def test_say_sends_text_through_stdin(fake_say: list[dict[str, Any]], tmp_path: Path) -> None:
    SayVoiceProvider("Ioana").synthesize("-v tricky text", "Ioana", tmp_path / "a.m4a")
    assert fake_say[-1]["input"] == "-v tricky text"
    assert "-v tricky text" not in fake_say[-1]["command"]


@pytest.mark.parametrize("voice", ["Ioana", "ioana", "Ioana (Romanian (Romania))", "Bad News"])
def test_say_accepts_installed_voices(
    fake_say: list[dict[str, Any]], tmp_path: Path, voice: str
) -> None:
    SayVoiceProvider("Ioana").synthesize("Salut", voice, tmp_path / "a.m4a")
    assert voice in fake_say[-1]["command"]


@pytest.mark.parametrize("voice", ["Nobody", "?", ""])
def test_say_rejects_unknown_voices(
    fake_say: list[dict[str, Any]], tmp_path: Path, voice: str
) -> None:
    with pytest.raises(ProviderError, match="not installed"):
        SayVoiceProvider("Ioana").synthesize("Salut", voice, tmp_path / "a.m4a")
    assert not (tmp_path / "a.m4a").exists()


def test_say_missing_gives_clear_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None)
    with pytest.raises(ProviderError, match="needs macOS"):
        SayVoiceProvider("Ioana").synthesize("Salut", "Ioana", tmp_path / "a.m4a")


def test_say_failure_is_reported(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def run(command: list[str], **options: Any) -> None:
        raise subprocess.CalledProcessError(1, command, stderr="disk full")

    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(ProviderError, match="disk full"):
        SayVoiceProvider("Ioana").synthesize("Salut", "Ioana", tmp_path / "a.m4a")


# --- voice (real `say`) ---


@pytest.mark.skipif(shutil.which("say") is None, reason="needs macOS")
def test_real_say_writes_m4a(tmp_path: Path) -> None:
    path = tmp_path / "a.m4a"
    SayVoiceProvider("Ioana").synthesize("Hello", "Samantha", path)
    assert path.read_bytes()[4:8] == b"ftyp"
