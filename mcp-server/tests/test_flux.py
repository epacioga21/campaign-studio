"""Tests for the FLUX provider. A fake transport is used: no real calls, no costs."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from campaign_studio.providers.base import ProviderError, RequestRejected
from campaign_studio.providers.factory import image_provider_from_env
from campaign_studio.providers.flux import SUBMIT_URL, FluxImageProvider
from campaign_studio.providers.placeholder_svg import PlaceholderSvgProvider

POLL_URL = "https://api.us.bfl.ai/v1/get_result?id=1"
IMAGE_URL = "https://delivery.us1.bfl.ai/image.jpg"
JPEG = b"\xff\xd8 fake jpeg"
READY = {"status": "Ready", "result": {"sample": IMAGE_URL}}


class FakeFlux:
    """Answers like the FLUX API and records every request."""

    def __init__(self, *polls: Any, submit: httpx.Response | None = None) -> None:
        self.submit = submit or httpx.Response(200, json={"id": "1", "polling_url": POLL_URL})
        self.polls = list(polls)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if str(request.url) == SUBMIT_URL:
            return self.submit
        if str(request.url) == POLL_URL:
            answer = self.polls.pop(0)
            if isinstance(answer, httpx.Response):
                return answer
            return httpx.Response(200, json=answer)
        return httpx.Response(200, content=JPEG)


def provider(handler: Callable[[httpx.Request], httpx.Response], timeout: float = 5) -> FluxImageProvider:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return FluxImageProvider("secret-key", client, poll_seconds=0, timeout_seconds=timeout)


def test_submits_polls_and_saves(tmp_path: Path) -> None:
    flux = FakeFlux({"status": "Pending"}, httpx.Response(503), {"status": "Generating"}, READY)
    provider(flux).generate("A cup", [], tmp_path / "a.jpg", "4:5")
    assert (tmp_path / "a.jpg").read_bytes() == JPEG
    assert json.loads(flux.requests[0].content) == {
        "prompt": "A cup",
        "aspect_ratio": "4:5",
        "resolution": "2k",
        "mode": "quality",
        "output_format": "jpeg",
    }
    assert flux.requests[0].headers["x-key"] == "secret-key"
    assert "x-key" not in flux.requests[-1].headers  # not sent with the download


def test_sends_reference_images(tmp_path: Path) -> None:
    (tmp_path / "bag.png").write_bytes(b"png")
    flux = FakeFlux(READY)
    provider(flux).generate("A cup", [], tmp_path / "a.jpg", references=[tmp_path / "bag.png"])
    assert json.loads(flux.requests[0].content)["images"] == ["data:image/png;base64,cG5n"]


@pytest.mark.parametrize("names", [["bag.svg"], [f"{n}.png" for n in range(11)]])
def test_bad_references_are_refused_before_sending(tmp_path: Path, names: list[str]) -> None:
    for name in names:
        (tmp_path / name).write_bytes(b"x")
    flux = FakeFlux()
    with pytest.raises(RequestRejected):
        provider(flux).generate("A", [], tmp_path / "a.jpg", references=[tmp_path / n for n in names])
    assert flux.requests == []


@pytest.mark.parametrize(("status", "message"), [(402, "credits"), (403, "BFL_API_KEY"), (429, "wait")])
def test_refused_request_is_explained(tmp_path: Path, status: int, message: str) -> None:
    flux = FakeFlux(submit=httpx.Response(status))
    with pytest.raises(RequestRejected, match=message) as caught:
        provider(flux).generate("A cup", [], tmp_path / "a.jpg")
    assert "secret-key" not in str(caught.value)
    assert len(flux.requests) == 1  # no automatic retry


def test_server_error_counts_as_possibly_charged(tmp_path: Path) -> None:
    with pytest.raises(ProviderError) as caught:
        provider(FakeFlux(submit=httpx.Response(500))).generate("A cup", [], tmp_path / "a.jpg")
    assert not isinstance(caught.value, RequestRejected)


def test_moderation_reason_is_shown(tmp_path: Path) -> None:
    blocked = {
        "status": "Content Moderated",
        "result": None,
        "details": {"Moderation Reasons": ["Violence"]},
    }
    with pytest.raises(ProviderError, match="Violence"):
        provider(FakeFlux(blocked)).generate("A cup", [], tmp_path / "a.jpg")
    assert not (tmp_path / "a.jpg").exists()


def test_gives_up_after_timeout(tmp_path: Path) -> None:
    with pytest.raises(ProviderError, match="not ready"):
        provider(FakeFlux(), timeout=0).generate("A cup", [], tmp_path / "a.jpg")


@pytest.mark.parametrize(
    "url", ["https://evil.example/x", "http://api.bfl.ai/x", "https://evilbfl.ai/x", None]
)
def test_key_is_only_sent_to_bfl(tmp_path: Path, url: str | None) -> None:
    flux = FakeFlux(submit=httpx.Response(200, json={"id": "1", "polling_url": url}))
    with pytest.raises(ProviderError, match="unexpected address"):
        provider(flux).generate("A cup", [], tmp_path / "a.jpg")
    assert len(flux.requests) == 1


# --- choosing the provider ---


def test_default_provider_is_free(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("IMAGE_PROVIDER", raising=False)
    monkeypatch.setenv("BFL_API_KEY", "secret-key")
    assert isinstance(image_provider_from_env(), PlaceholderSvgProvider)


def test_flux_needs_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IMAGE_PROVIDER", "flux")
    monkeypatch.setenv("BFL_API_KEY", "")
    with pytest.raises(ProviderError, match="BFL_API_KEY is missing"):
        image_provider_from_env()
    monkeypatch.setenv("BFL_API_KEY", "secret-key")
    assert isinstance(image_provider_from_env(), FluxImageProvider)


def test_unknown_provider_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IMAGE_PROVIDER", "dalle")
    with pytest.raises(ProviderError, match="dalle"):
        image_provider_from_env()
