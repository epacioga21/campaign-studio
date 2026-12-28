"""Paid image provider: FLUX 3.1 Image by Black Forest Labs.

API guide: https://docs.bfl.ml/flux_3_1/flux31_image_overview.md
One image takes three requests: submit the prompt, poll until it is ready, then
download the file.
"""

import base64
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import httpx

from campaign_studio.models import AspectRatio
from campaign_studio.providers.base import ProviderError, RequestRejected

SUBMIT_URL = "https://api.bfl.ai/v1/flux-3.1-image"
IN_PROGRESS = {"Pending", "Reasoning", "Generating"}
MODERATED = {"Request Moderated", "Content Moderated"}
MAX_REFERENCES = 10
MAX_REFERENCE_BYTES = 20 * 1024 * 1024
REFERENCE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}
STATUS_HINTS = {
    401: "the API key was not accepted; check BFL_API_KEY",
    402: "not enough credits; add credits at bfl.ai",
    403: "the API key was not accepted; check BFL_API_KEY",
    429: "too many requests; wait a moment and try again",
}


class FluxImageProvider:
    file_extension: str = ".jpg"
    is_paid: bool = True

    def __init__(
        self,
        api_key: str,
        client: httpx.Client | None = None,
        poll_seconds: float = 1.0,
        timeout_seconds: float = 300.0,
    ) -> None:
        self._headers = {"x-key": api_key}
        self._client = client or httpx.Client(timeout=60)
        self._poll_seconds = poll_seconds
        self._timeout_seconds = timeout_seconds

    def generate(
        self,
        prompt: str,
        colors: Sequence[str],
        output_path: Path,
        aspect_ratio: AspectRatio = "1:1",
        references: Sequence[Path] = (),
    ) -> None:
        """Create a photo. `colors` is unused: describe colors in the prompt."""
        payload: dict[str, Any] = {
            "prompt": prompt,
            "aspect_ratio": aspect_ratio,
            "resolution": "2k",
            "mode": "quality",
            "output_format": "jpeg",
        }
        if references:
            payload["images"] = _encode_references(references)
        polling_url = self._submit(payload)
        output_path.write_bytes(self._download(self._wait(polling_url)))

    def _submit(self, payload: dict[str, Any]) -> str:
        # Never retried automatically: a repeated request could be charged twice.
        try:
            response = self._client.post(SUBMIT_URL, headers=self._headers, json=payload)
        except (httpx.ConnectError, httpx.ConnectTimeout) as error:
            raise RequestRejected(f"Could not connect to FLUX: {error}") from error
        except httpx.HTTPError as error:
            raise ProviderError(f"FLUX request failed: {error}") from error
        if 400 <= response.status_code < 500:
            raise RequestRejected(_describe(response))
        if not response.is_success:
            raise ProviderError(_describe(response))
        return _trusted_url(_json(response).get("polling_url"))

    def _wait(self, polling_url: str) -> str:
        """Poll until the image is ready and return its download address."""
        deadline = time.monotonic() + self._timeout_seconds
        while time.monotonic() < deadline:
            time.sleep(self._poll_seconds)
            try:
                response = self._client.get(polling_url, headers=self._headers)
            except httpx.TransportError:
                continue  # The image is still being made; ask again.
            if response.status_code == 429 or response.status_code >= 500:
                continue
            if not response.is_success:
                raise ProviderError(_describe(response))
            result = _json(response)
            status = result.get("status")
            if status in IN_PROGRESS:
                continue
            if status == "Ready":
                return _trusted_url((result.get("result") or {}).get("sample"))
            if status in MODERATED:
                reasons = (result.get("details") or {}).get("Moderation Reasons") or []
                listed = ", ".join(map(str, reasons)) or "no reason given"
                raise ProviderError(f"FLUX blocked this image ({listed}); change the prompt")
            raise ProviderError(f"FLUX could not create the image: {status}")
        raise ProviderError(f"FLUX was not ready after {self._timeout_seconds:.0f} seconds")

    def _download(self, url: str) -> bytes:
        # The address is already signed, so the API key is not sent with it.
        try:
            response = self._client.get(url)
        except httpx.HTTPError as error:
            raise ProviderError(f"Could not download the FLUX image: {error}") from error
        if not response.is_success:
            raise ProviderError(f"Could not download the FLUX image: {response.status_code}")
        if not response.content.startswith(b"\xff\xd8"):
            raise ProviderError("FLUX returned a file that is not a JPEG image")
        return response.content


def _encode_references(references: Sequence[Path]) -> list[str]:
    if len(references) > MAX_REFERENCES:
        raise RequestRejected(f"FLUX accepts at most {MAX_REFERENCES} reference images")
    encoded: list[str] = []
    for path in references:
        media_type = REFERENCE_TYPES.get(path.suffix.lower())
        if media_type is None:
            raise RequestRejected(f"Reference image must be PNG, JPEG or WebP: {path.name}")
        content = path.read_bytes()
        if len(content) > MAX_REFERENCE_BYTES:
            raise RequestRejected(f"Reference image is larger than 20 MB: {path.name}")
        encoded.append(f"data:{media_type};base64,{base64.b64encode(content).decode('ascii')}")
    return encoded


def _trusted_url(value: Any) -> str:
    """Only follow addresses on bfl.ai, so the key cannot be sent elsewhere."""
    if isinstance(value, str):
        url = httpx.URL(value)
        if url.scheme == "https" and url.host.endswith(".bfl.ai"):
            return value
    raise ProviderError("FLUX returned an unexpected address")


def _json(response: httpx.Response) -> dict[str, Any]:
    try:
        data = response.json()
    except ValueError as error:
        raise ProviderError("FLUX returned an unreadable answer") from error
    if not isinstance(data, dict):
        raise ProviderError("FLUX returned an unexpected answer")
    return data


def _describe(response: httpx.Response) -> str:
    hint = STATUS_HINTS.get(response.status_code) or response.text[:300]
    return f"FLUX error {response.status_code}: {hint}"
