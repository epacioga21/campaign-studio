"""Tests for the generate_sound tool. No real calls, no credits."""

import asyncio
import json
from pathlib import Path

import httpx
import pytest
from mcp.server.fastmcp.exceptions import ToolError

from campaign_studio import server
from campaign_studio.models import SoundKind
from campaign_studio.providers.base import ProviderError, RequestRejected
from campaign_studio.providers.elevenlabs import ElevenLabsSoundProvider
from campaign_studio.providers.factory import sound_provider_from_env
from campaign_studio.tools.sound import generate_sound


class FakeSoundProvider:
    """Fits SoundProvider without inheriting from it."""

    file_extension: str = ".mp3"

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error

    def compose_music(self, prompt: str, duration_seconds: float, output_path: Path) -> None:
        self._write("music", output_path)

    def create_effect(self, prompt: str, duration_seconds: float, output_path: Path) -> None:
        self._write("effect", output_path)

    def _write(self, text: str, output_path: Path) -> None:
        if self.error:
            raise self.error
        output_path.write_text(text, encoding="utf-8")


def usage(project: Path) -> str:
    return (project / "output" / "aurora" / "paid_sounds.txt").read_text(encoding="utf-8").strip()


@pytest.mark.parametrize("kind", ["music", "effect"])
def test_writes_sound_and_returns_entry(project: Path, kind: SoundKind) -> None:
    sound = generate_sound("aurora", "one", kind, "Calm piano", 10, FakeSoundProvider())
    assert (sound.kind, sound.path) == (kind, "sounds/one.mp3")
    written = project / "output" / "aurora" / "sounds" / "one.mp3"
    assert written.read_text(encoding="utf-8") == kind
    assert usage(project) == "1"


@pytest.mark.parametrize(
    ("sound_id", "kind", "seconds"),
    [("../evil", "music", 10), ("a", "music", 2), ("a", "music", 61), ("a", "effect", 16)],
)
def test_bad_input_costs_nothing(
    project: Path, sound_id: str, kind: SoundKind, seconds: float
) -> None:
    with pytest.raises(ValueError):
        generate_sound("aurora", sound_id, kind, "Calm piano", seconds, FakeSoundProvider())
    assert list((project / "output").iterdir()) == []


def test_sounds_stop_at_the_limit(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAX_PAID_SOUNDS_PER_CAMPAIGN", "1")
    generate_sound("aurora", "one", "music", "Calm piano", 10, FakeSoundProvider())
    with pytest.raises(RequestRejected, match="limit of 1 paid sounds"):
        generate_sound("aurora", "two", "music", "Calm piano", 10, FakeSoundProvider())


def test_refused_request_is_not_counted(project: Path) -> None:
    with pytest.raises(RequestRejected):
        generate_sound(
            "aurora", "one", "music", "Piano", 10, FakeSoundProvider(RequestRejected("no"))
        )
    assert usage(project) == "0"


def test_elevenlabs_requests(tmp_path: Path) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, content=b"mp3", headers={"content-type": "audio/mpeg"})

    provider = ElevenLabsSoundProvider(
        "secret-key", httpx.Client(transport=httpx.MockTransport(handler))
    )
    provider.compose_music("Calm piano", 12.5, tmp_path / "a.mp3")
    provider.create_effect("Coffee pouring", 4, tmp_path / "b.mp3")
    assert [request.url.path for request in requests] == ["/v1/music", "/v1/sound-generation"]
    assert json.loads(requests[0].content) == {
        "prompt": "Calm piano",
        "music_length_ms": 12500,
        "model_id": "music_v2_5",
        "force_instrumental": True,
    }
    assert json.loads(requests[1].content) == {
        "text": "Coffee pouring",
        "duration_seconds": 4,
        "model_id": "eleven_text_to_sound_v3",
    }


def test_needs_elevenlabs(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ProviderError, match="VOICE_PROVIDER=elevenlabs"):
        sound_provider_from_env()
    arguments = {
        "slug": "aurora", "sound_id": "music", "kind": "music", "prompt": "Piano",
        "duration_seconds": 10,
    }
    with pytest.raises(ToolError, match="VOICE_PROVIDER"):
        asyncio.run(server.mcp.call_tool("generate_sound", arguments))
    monkeypatch.setattr(server, "sound_provider_from_env", FakeSoundProvider)
    _, result = asyncio.run(server.mcp.call_tool("generate_sound", arguments))
    assert result["path"] == "sounds/music.mp3"
