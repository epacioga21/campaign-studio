"""Paid voice provider: ElevenLabs text to speech.

API guide: https://elevenlabs.io/docs/api-reference/text-to-speech/convert
"""

import re
from pathlib import Path

import httpx

from campaign_studio.providers.base import ProviderError, RequestRejected

SPEECH_URL = "https://api.elevenlabs.io/v1/text-to-speech"
MODEL = "eleven_v4"
OUTPUT_FORMAT = "mp3_44100_128"
MAX_CHARACTERS = 1000  # A voiceover is short; this stops a mistake from using many credits.
_VOICE_ID = re.compile(r"[A-Za-z0-9]{10,40}")
STATUS_HINTS = {
    401: "the API key was not accepted; check ELEVENLABS_API_KEY and its permissions",
    402: "not enough credits, or the plan does not include this voice",
    404: "the voice was not found; check elevenlabs_voice in the brand file",
    429: "too many requests; wait a moment and try again",
}


class ElevenLabsVoiceProvider:
    file_extension: str = ".mp3"

    def __init__(
        self, api_key: str, default_voice: str, client: httpx.Client | None = None
    ) -> None:
        self.default_voice = default_voice
        self._headers = {"xi-api-key": api_key}
        self._client = client or httpx.Client(timeout=120)

    def synthesize(self, text: str, voice: str, output_path: Path) -> None:
        if not _VOICE_ID.fullmatch(voice):
            raise RequestRejected(f"{voice!r} is not an ElevenLabs voice ID")
        if len(text) > MAX_CHARACTERS:
            raise RequestRejected(
                f"The text has {len(text)} characters; the maximum is {MAX_CHARACTERS}"
            )
        # Never retried automatically: a repeated request could use credits twice.
        try:
            response = self._client.post(
                f"{SPEECH_URL}/{voice}",
                headers=self._headers,
                params={"output_format": OUTPUT_FORMAT},
                json={"text": text, "model_id": MODEL},
            )
        except httpx.HTTPError as error:
            raise ProviderError(f"ElevenLabs request failed: {error}") from error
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
