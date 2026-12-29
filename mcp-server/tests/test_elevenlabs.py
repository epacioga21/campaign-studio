"""Tests for the ElevenLabs provider. A fake transport is used: no real calls, no credits."""

import json
from pathlib import Path

import httpx
import pytest

from campaign_studio.models import Brand
from campaign_studio.providers.base import ProviderError, RequestRejected
from campaign_studio.providers.elevenlabs import ElevenLabsVoiceProvider
from campaign_studio.providers.factory import voice_provider_from_env
from campaign_studio.providers.macos_say import SayVoiceProvider

VOICE = "abcDEF1234567890wxyz"
AUDIO = httpx.Response(200, content=b"mp3 data", headers={"content-type": "audio/mpeg"})


def provider(
    response: httpx.Response, requests: list[httpx.Request] | None = None
) -> ElevenLabsVoiceProvider:
    def handler(request: httpx.Request) -> httpx.Response:
        if requests is not None:
            requests.append(request)
        return response

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return ElevenLabsVoiceProvider("secret-key", VOICE, client)


def test_sends_text_and_saves_audio(tmp_path: Path) -> None:
    requests: list[httpx.Request] = []
    provider(AUDIO, requests).synthesize("Bună dimineața", VOICE, tmp_path / "a.mp3")
    assert (tmp_path / "a.mp3").read_bytes() == b"mp3 data"
    [request] = requests
    assert request.url.host == "api.elevenlabs.io"
    assert request.url.path == f"/v1/text-to-speech/{VOICE}"
    assert request.headers["xi-api-key"] == "secret-key"
    assert json.loads(request.content) == {"text": "Bună dimineața", "model_id": "eleven_v4"}


@pytest.mark.parametrize(("text", "voice"), [("Hi", "../user"), ("Hi", "Ioana"), ("a" * 1001, VOICE)])
def test_bad_input_is_refused_before_sending(tmp_path: Path, text: str, voice: str) -> None:
    requests: list[httpx.Request] = []
    with pytest.raises(RequestRejected):
        provider(AUDIO, requests).synthesize(text, voice, tmp_path / "a.mp3")
    assert requests == []


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(401, json={"detail": {"message": "Missing permission"}}), "Missing perm"),
        (httpx.Response(402), "credits"),
        (httpx.Response(404, text="not json"), "elevenlabs_voice"),
        (httpx.Response(200, json={}), "did not return audio"),
    ],
)
def test_errors_are_explained(tmp_path: Path, response: httpx.Response, message: str) -> None:
    with pytest.raises(ProviderError, match=message) as caught:
        provider(response).synthesize("Hi", VOICE, tmp_path / "a.mp3")
    assert "secret-key" not in str(caught.value)
    assert not (tmp_path / "a.mp3").exists()


def brand(**voices: str) -> Brand:
    return Brand.model_validate({"name": "Test", "tone": "warm", "colors": ["#000000"], **voices})


def test_default_voice_provider_is_free(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VOICE_PROVIDER", raising=False)
    monkeypatch.setenv("ELEVENLABS_API_KEY", "secret-key")
    found = voice_provider_from_env(brand(say_voice="Daniel", elevenlabs_voice=VOICE))
    assert isinstance(found, SayVoiceProvider)
    assert found.default_voice == "Daniel"
    with pytest.raises(ProviderError, match="say_voice"):
        voice_provider_from_env(brand())


def test_elevenlabs_needs_key_and_voice(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VOICE_PROVIDER", "elevenlabs")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "")
    with pytest.raises(ProviderError, match="ELEVENLABS_API_KEY is missing"):
        voice_provider_from_env(brand(elevenlabs_voice=VOICE))
    monkeypatch.setenv("ELEVENLABS_API_KEY", "secret-key")
    with pytest.raises(ProviderError, match="elevenlabs_voice"):
        voice_provider_from_env(brand())
    assert voice_provider_from_env(brand(elevenlabs_voice=VOICE)).default_voice == VOICE
