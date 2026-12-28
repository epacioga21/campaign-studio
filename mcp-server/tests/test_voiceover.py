"""Tests for the generate_voiceover tool."""

import asyncio
from pathlib import Path

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from campaign_studio import server
from campaign_studio.models import Voiceover
from campaign_studio.providers.base import ProviderError
from campaign_studio.tools.voiceover import generate_voiceover


class FakeVoiceProvider:
    """Fits VoiceProvider without inheriting from it."""

    file_extension: str = ".mp3"
    default_voice: str = "Ioana"

    def synthesize(self, text: str, voice: str, output_path: Path) -> None:
        if voice == "Nobody":
            raise ProviderError("Voice 'Nobody' is not installed")
        output_path.write_text(f"{voice}: {text}", encoding="utf-8")


def test_writes_audio_and_returns_entry(project: Path) -> None:
    voiceover = generate_voiceover("aurora", "Bună dimineața", "Ioana", FakeVoiceProvider())
    assert voiceover == Voiceover(text="Bună dimineața", voice="Ioana", path="voiceover.mp3")
    written = project / "output" / "aurora" / "voiceover.mp3"
    assert written.read_text(encoding="utf-8") == "Ioana: Bună dimineața"


@pytest.mark.parametrize(
    ("slug", "text", "voice"),
    [("../evil", "Hi", "Ioana"), ("aurora", "  ", "Ioana"), ("aurora", "Hi", "")],
)
def test_bad_input_writes_nothing(project: Path, slug: str, text: str, voice: str) -> None:
    with pytest.raises(ValueError):
        generate_voiceover(slug, text, voice, FakeVoiceProvider())
    assert list((project / "output").iterdir()) == []


def test_tool_uses_the_default_voice(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(server, "voice_provider_from_env", lambda voice: FakeVoiceProvider())
    arguments = {"slug": "aurora", "text": "Bună dimineața"}
    _, result = asyncio.run(server.mcp.call_tool("generate_voiceover", arguments))
    assert result == {"text": "Bună dimineața", "voice": "Ioana", "path": "voiceover.mp3"}


def test_tool_accepts_another_voice(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "voice_provider_from_env", lambda voice: FakeVoiceProvider())
    arguments = {"slug": "aurora", "text": "Good morning", "voice": "Daniel"}
    _, result = asyncio.run(server.mcp.call_tool("generate_voiceover", arguments))
    assert result["voice"] == "Daniel"


def test_tool_reports_provider_errors(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "voice_provider_from_env", lambda voice: FakeVoiceProvider())
    arguments = {"slug": "aurora", "text": "Hi", "voice": "Nobody"}
    with pytest.raises(ToolError, match="not installed"):
        asyncio.run(server.mcp.call_tool("generate_voiceover", arguments))
