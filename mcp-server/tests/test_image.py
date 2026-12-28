"""Tests for the generate_image tool."""

import asyncio
from collections.abc import Sequence
from pathlib import Path

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from campaign_studio import server
from campaign_studio.models import AspectRatio, ImageConcept
from campaign_studio.providers.base import ProviderError, RequestRejected
from campaign_studio.tools.image import generate_image


class FakeImageProvider:
    """Fits ImageProvider without inheriting from it."""

    file_extension: str = ".png"
    is_paid: bool = False
    received: Sequence[Path] = ()

    def generate(
        self,
        prompt: str,
        colors: Sequence[str],
        output_path: Path,
        aspect_ratio: AspectRatio = "1:1",
        references: Sequence[Path] = (),
    ) -> None:
        self.received = references
        output_path.write_text(f"{prompt}|{','.join(colors)}", encoding="utf-8")


def test_writes_image_and_returns_entry(project: Path) -> None:
    concept = generate_image("aurora", "post-1", "A cup", ["#FFFFFF"], FakeImageProvider())
    assert concept == ImageConcept(image_id="post-1", prompt="A cup", path="images/post-1.png")
    written = project / "output" / "aurora" / "images" / "post-1.png"
    assert written.read_text(encoding="utf-8") == "A cup|#FFFFFF"


def test_same_id_replaces_image(project: Path) -> None:
    for prompt in ("First", "Second"):
        generate_image("aurora", "post-1", prompt, ["#FFFFFF"], FakeImageProvider())
    images = list((project / "output" / "aurora" / "images").iterdir())
    assert [image.read_text(encoding="utf-8") for image in images] == ["Second|#FFFFFF"]


@pytest.mark.parametrize(
    ("slug", "image_id", "prompt"),
    [("../evil", "post-1", "A cup"), ("aurora", "../evil", "A cup"), ("aurora", "post-1", "  ")],
)
def test_bad_input_writes_nothing(project: Path, slug: str, image_id: str, prompt: str) -> None:
    with pytest.raises(ValueError):
        generate_image(slug, image_id, prompt, ["#FFFFFF"], FakeImageProvider())
    assert list((project / "output").iterdir()) == []


def test_symlinked_images_folder_is_rejected(project: Path) -> None:
    campaign = project / "output" / "aurora"
    campaign.mkdir()
    (campaign / "images").symlink_to(project / "brand")
    with pytest.raises(ValueError, match="outside"):
        generate_image("aurora", "post-1", "A cup", ["#FFFFFF"], FakeImageProvider())


def test_tool_call_through_mcp(project: Path) -> None:
    arguments = {"slug": "aurora", "image_id": "post-1", "prompt": "O cană caldă"}
    _, result = asyncio.run(server.mcp.call_tool("generate_image", arguments))
    assert result["path"] == "images/post-1.svg"
    svg = (project / "output" / "aurora" / result["path"]).read_text(encoding="utf-8")
    assert "O cană caldă" in svg
    assert "#1B2A41" in svg  # color from the brand file


def test_tool_rejects_unsafe_slug(project: Path) -> None:
    arguments = {"slug": "../evil", "image_id": "post-1", "prompt": "A cup"}
    with pytest.raises(ToolError):
        asyncio.run(server.mcp.call_tool("generate_image", arguments))


# --- paid image limit ---


class PaidProvider(FakeImageProvider):
    is_paid: bool = True

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls = 0

    def generate(
        self,
        prompt: str,
        colors: Sequence[str],
        output_path: Path,
        aspect_ratio: AspectRatio = "1:1",
        references: Sequence[Path] = (),
    ) -> None:
        self.calls += 1
        if self.error:
            raise self.error
        super().generate(prompt, colors, output_path)


def test_paid_images_stop_at_the_limit(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAX_PAID_IMAGES_PER_CAMPAIGN", "2")
    provider = PaidProvider()
    for _ in range(2):
        generate_image("aurora", "post-1", "A cup", ["#FFFFFF"], provider)
    with pytest.raises(RequestRejected, match="limit of 2"):
        generate_image("aurora", "post-1", "A cup", ["#FFFFFF"], provider)
    assert provider.calls == 2
    generate_image("other-campaign", "post-1", "A cup", ["#FFFFFF"], provider)


@pytest.mark.parametrize(
    ("error", "counted"), [(RequestRejected("no credits"), "0"), (ProviderError("timeout"), "1")]
)
def test_only_accepted_requests_count(project: Path, error: Exception, counted: str) -> None:
    with pytest.raises(ProviderError):
        generate_image("aurora", "post-1", "A cup", ["#FFFFFF"], PaidProvider(error))
    usage = project / "output" / "aurora" / "paid_images.txt"
    assert usage.read_text(encoding="utf-8").strip() == counted


def test_invalid_limit_is_an_error(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAX_PAID_IMAGES_PER_CAMPAIGN", "lots")
    with pytest.raises(RequestRejected, match="whole number"):
        generate_image("aurora", "post-1", "A cup", ["#FFFFFF"], PaidProvider())


def test_tool_passes_aspect_ratio(project: Path) -> None:
    arguments = {
        "slug": "aurora", "image_id": "post-1", "prompt": "A cup", "aspect_ratio": "9:16"
    }
    asyncio.run(server.mcp.call_tool("generate_image", arguments))
    svg = (project / "output" / "aurora" / "images" / "post-1.svg").read_text(encoding="utf-8")
    assert 'viewBox="0 0 1080 1920"' in svg


@pytest.mark.parametrize("show_product", [True, False])
def test_tool_sends_product_photo(
    project: Path, monkeypatch: pytest.MonkeyPatch, show_product: bool
) -> None:
    photo = project / "brand" / "product.jpg"
    photo.write_bytes(b"photo")
    with (project / "brand" / "nordlys.yaml").open("a", encoding="utf-8") as brand:
        brand.write("product: product.jpg\n")
    provider = FakeImageProvider()
    monkeypatch.setattr(server, "image_provider_from_env", lambda: provider)
    arguments = {
        "slug": "aurora",
        "image_id": "post-1",
        "prompt": "The bag from image 1",
        "show_product": show_product,
    }
    asyncio.run(server.mcp.call_tool("generate_image", arguments))
    assert list(provider.received) == ([photo] if show_product else [])
