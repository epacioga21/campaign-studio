"""Tests for the ad designs and the render_ad tool."""

import asyncio
import shutil
from pathlib import Path
from typing import get_args

import pytest
from mcp.server.fastmcp.exceptions import ToolError
from PIL import Image, ImageChops

from campaign_studio import check_brand, server
from campaign_studio.ad_layouts import CANVASES, AdRenderer, LayoutError
from campaign_studio.config import load_brand
from campaign_studio.models import AdTemplate, PanelColor, Platform
from campaign_studio.tools.ad import render_ad

REAL_BRAND = Path(__file__).resolve().parents[2] / "brand"
INK, PAPER = (27, 42, 65), (245, 241, 232)


@pytest.fixture
def studio(project: Path) -> Path:
    """The temporary project, with the real brand kit."""
    shutil.rmtree(project / "brand")
    shutil.copytree(REAL_BRAND, project / "brand")
    return project


def save_photo(path: Path, color: tuple[int, int, int] = (200, 200, 200)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (800, 1000), color).save(path)
    return path


def has_color(image: Image.Image, color: tuple[int, int, int]) -> bool:
    """True if some pixels are very close to `color` (JPEG changes them slightly)."""
    difference = ImageChops.difference(image, Image.new("RGB", image.size, color)).convert("L")
    return difference.getextrema()[0] <= 3


@pytest.mark.parametrize("platform", get_args(Platform))
@pytest.mark.parametrize("template", get_args(AdTemplate))
@pytest.mark.parametrize("color", get_args(PanelColor))
def test_every_design_has_the_right_size(
    studio: Path, platform: Platform, template: AdTemplate, color: PanelColor
) -> None:
    photo = save_photo(studio / "photo.jpg")
    output = studio / "ad.jpg"
    AdRenderer(load_brand()).render(
        output, platform, template, "Dimineața ta, în lumină de auroră.", photo, "Aurora", color
    )
    with Image.open(output) as ad:
        canvas = CANVASES[platform]
        assert (ad.format, ad.size) == ("JPEG", (canvas.width, canvas.height))


@pytest.mark.parametrize(
    ("photo_color", "text_color"), [((255, 255, 255), INK), ((0, 0, 0), PAPER)]
)
def test_text_color_follows_the_photo(
    studio: Path, photo_color: tuple[int, int, int], text_color: tuple[int, int, int]
) -> None:
    photo = save_photo(studio / "photo.png", photo_color)
    AdRenderer(load_brand()).render(
        studio / "ad.jpg", "instagram", "full-photo", "Bună dimineața", photo
    )
    with Image.open(studio / "ad.jpg") as ad:
        assert has_color(ad, text_color)
        middle = ad.getpixel((ad.width // 2, ad.height // 2))
    assert isinstance(middle, tuple)
    assert max(abs(a - b) for a, b in zip(middle, photo_color)) <= 3  # photo not darkened


def test_busy_photo_is_darkened_behind_text(studio: Path) -> None:
    photo = studio / "photo.png"
    stripes = Image.new("RGB", (800, 1000), "white")
    for x in range(0, 800, 200):
        stripes.paste((0, 0, 0), (x, 0, x + 100, 1000))
    stripes.save(photo)
    AdRenderer(load_brand()).render(
        studio / "ad.jpg", "instagram", "full-photo", "Bună dimineața", photo
    )
    with Image.open(studio / "ad.jpg") as ad:
        above_text = ad.crop((0, 0, ad.width, 40)).convert("L").getextrema()
        middle = ad.crop((0, 660, ad.width, 700)).convert("L").getextrema()
    assert above_text[1] < 140 < middle[1]


def test_too_long_headline_is_an_error(studio: Path) -> None:
    with pytest.raises(LayoutError, match="too long"):
        AdRenderer(load_brand()).render(
            studio / "ad.jpg", "linkedin", "type-only", "dimineață " * 40
        )
    assert not (studio / "ad.jpg").exists()


def test_uses_campaign_photo(studio: Path) -> None:
    save_photo(studio / "output" / "aurora" / "images" / "post-1.jpg", (200, 30, 30))
    ad = render_ad("aurora", "post-1", "instagram", "Bună dimineața", "split", load_brand())
    assert (ad.template, ad.path) == ("split", "ads/post-1.jpg")
    with Image.open(studio / "output" / "aurora" / "ads" / "post-1.jpg") as image:
        assert has_color(image, (200, 30, 30))


def test_placeholder_card_is_never_used(studio: Path) -> None:
    images = studio / "output" / "aurora" / "images"
    images.mkdir(parents=True)
    (images / "post-1.svg").write_text("<svg/>", encoding="utf-8")
    ad = render_ad("aurora", "post-1", "tiktok", "Bună dimineața", "full-photo", load_brand())
    assert ad.template == "type-only"


def test_brand_without_kit_gives_clear_error(project: Path) -> None:
    with pytest.raises(LayoutError, match="logo_light"):
        AdRenderer(load_brand())


def test_tool_call_through_mcp(studio: Path) -> None:
    arguments = {
        "slug": "aurora",
        "image_id": "post-1",
        "platform": "linkedin",
        "headline": "Tu, nu încă.",
        "template": "type-only",
        "color": "accent",
    }
    _, result = asyncio.run(server.mcp.call_tool("render_ad", arguments))
    assert result == {
        "image_id": "post-1",
        "platform": "linkedin",
        "headline": "Tu, nu încă.",
        "template": "type-only",
        "path": "ads/post-1.jpg",
    }
    assert (studio / "output" / "aurora" / "ads" / "post-1.jpg").is_file()
    with pytest.raises(ToolError):
        asyncio.run(server.mcp.call_tool("render_ad", {**arguments, "slug": "../evil"}))


# --- other brands ---


def test_brand_without_sun_gets_plain_designs(studio: Path) -> None:
    brand = load_brand()
    plain = brand.model_copy(update={"motif": "none"})
    accent = (242, 181, 68)
    for motif_brand, expected in ((brand, True), (plain, False)):
        path = studio / "ad.png.jpg"
        AdRenderer(motif_brand).render(path, "tiktok", "type-only", "Hello")
        with Image.open(path) as image:
            lower_half = image.crop((0, 1100, 1080, 1650))
            assert has_color(lower_half, accent) is expected


def test_text_on_the_accent_color_is_readable(studio: Path) -> None:
    brand = load_brand().model_copy(update={"colors": ["#101010", "#402060", "#FFFFFF"]})
    path = studio / "ad.jpg"
    AdRenderer(brand).render(path, "linkedin", "type-only", "Hello", color="accent")
    with Image.open(path) as image:
        assert has_color(image.crop((60, 56, 500, 300)), (255, 255, 255))


@pytest.mark.parametrize("colors", [["#FFFFFF", "#F2B544", "#000000"], ["#777777", "#F2B544", "#888888"]])
def test_unreadable_brand_colors_are_rejected(studio: Path, colors: list[str]) -> None:
    with pytest.raises(LayoutError, match="brand color"):
        AdRenderer(load_brand().model_copy(update={"colors": colors}))


def test_check_brand_draws_samples(studio: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    brand = load_brand()
    assert check_brand.missing_settings(brand) == []
    paths = check_brand.draw_samples(brand, "Bună dimineața")
    assert len(paths) == 4 and all(path.is_file() for path in paths)
    bare = brand.model_copy(update={"product": None, "photo_style": None})
    assert len(check_brand.missing_settings(bare)) == 2
    assert len(check_brand.draw_samples(bare, "Hello")) == 1


def test_check_brand_explains_a_broken_brand(project: Path) -> None:
    with pytest.raises(SystemExit, match="logo_light"):
        check_brand.main()
