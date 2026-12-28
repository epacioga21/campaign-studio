"""Paid voice, music and sound effects: ElevenLabs.

API guide: https://elevenlabs.io/docs/api-reference
"""

import re
from pathlib import Path
from typing import Any

import httpx

from campaign_studio.providers.base import ProviderError, RequestRejected

API_URL = "https://api.elevenlabs.io/v1"
SPEECH_MODEL = "eleven_v4"
MUSIC_MODEL = "music_v2_5"
EFFECT_MODEL = "eleven_text_to_sound_v3"
MAX_CHARACTERS = 1000  # A voiceover is short; this stops a mistake from using many credits.
_VOICE_ID = re.compile(r"[A-Za-z0-9]{10,40}")
STATUS_HINTS = {
    401: "the API key was not accepted; check ELEVENLABS_API_KEY and its permissions",
    402: "not enough credits, or the plan does not include this voice",
    404: "the voice was not found; check elevenlabs_voice in the brand file",
    429: "too many requests; wait a moment and try again",
}


class ElevenLabsVoiceProvider:
    """Text to speech."""

    file_extension: str = ".mp3"

    def __init__(
        self, api_key: str, default_voice: str, client: httpx.Client | None = None
    ) -> None:
        self.default_voice = default_voice
        self._audio = _AudioClient(api_key, client)

    def synthesize(self, text: str, voice: str, output_path: Path) -> None:
        if not _VOICE_ID.fullmatch(voice):
            raise RequestRejected(f"{voice!r} is not an ElevenLabs voice ID")
        if len(text) > MAX_CHARACTERS:
            raise RequestRejected(
                f"The text has {len(text)} characters; the maximum is {MAX_CHARACTERS}"
            )
        self._audio.save(
            f"text-to-speech/{voice}",
            {"text": text, "model_id": SPEECH_MODEL},
            output_path,
        )


class ElevenLabsSoundProvider:
    """Music and sound effects."""

    file_extension: str = ".mp3"

    def __init__(self, api_key: str, client: httpx.Client | None = None) -> None:
        self._audio = _AudioClient(api_key, client)

    def compose_music(self, prompt: str, duration_seconds: float, output_path: Path) -> None:
        self._audio.save(
            "music",
            {
                "prompt": prompt,
                "music_length_ms": round(duration_seconds * 1000),
                "model_id": MUSIC_MODEL,
                "force_instrumental": True,
            },
            output_path,
        )

    def create_effect(self, prompt: str, duration_seconds: float, output_path: Path) -> None:
        self._audio.save(
            "sound-generation",
            {"text": prompt, "duration_seconds": duration_seconds, "model_id": EFFECT_MODEL},
            output_path,
        )


class _AudioClient:
    """Sends one request and saves the audio it returns."""

    def __init__(self, api_key: str, client: httpx.Client | None) -> None:
        self._headers = {"xi-api-key": api_key}
        self._client = client or httpx.Client(timeout=300)

    def save(self, endpoint: str, body: dict[str, Any], output_path: Path) -> None:
        # Never retried automatically: a repeated request could use credits twice.
        try:
            response = self._client.post(f"{API_URL}/{endpoint}", headers=self._headers, json=body)
        except (httpx.ConnectError, httpx.ConnectTimeout) as error:
            raise RequestRejected(f"Could not connect to ElevenLabs: {error}") from error
        except httpx.HTTPError as error:
            raise ProviderError(f"ElevenLabs request failed: {error}") from error
        if 400 <= response.status_code < 500:
            raise RequestRejected(_describe(response))
        if not response.is_success:
            raise ProviderError(_describe(response))
        if not response.headers.get("content-type", "").startswith("audio/"):
            raise ProviderError("ElevenLabs did not return audio")
        if not response.content:
            raise ProviderError("ElevenLabs returned an empty file")
        output_path.write_bytes(response.content)


def _describe(response: httpx.Response) -> str:
    """Combine a plain explanation with the message sent by ElevenLabs."""
    parts = [f"ElevenLabs error {response.status_code}"]
    if hint := STATUS_HINTS.get(response.status_code):
        parts.append(hint)
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        detail = None
    message = detail.get("message") if isinstance(detail, dict) else detail
    if message:
        parts.append(str(message)[:300])
    return ": ".join(parts)
