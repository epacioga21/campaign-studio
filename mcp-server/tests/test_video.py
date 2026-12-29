"""Tests for the render_video tool. Videos are very short here, to keep tests fast."""

import asyncio
import json
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any

import pytest
from PIL import Image, ImageFont

from campaign_studio import server, video
from campaign_studio.ad_layouts import AdRenderer, _wrap_sentences
from campaign_studio.config import load_brand
from campaign_studio.models import SunMotion
from campaign_studio.tools.video import render_video

REAL_BRAND = Path(__file__).resolve().parents[2] / "brand"
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")


def save_sound(path: Path, seconds: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as file:
        file.setparams((1, 2, 8000, 0, "NONE", ""))
        file.writeframes(b"\x00\x20\x00\xe0" * int(seconds * 4000))


@pytest.fixture
def campaign(project: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A campaign with a photo, voice, music and an effect."""
    for name, seconds in (("CARD_START", 0.4), ("ENDING", 0.2), ("VOICE_DELAY", 0.0)):
        monkeypatch.setattr(video, name, seconds)
    shutil.rmtree(project / "brand")
    shutil.copytree(REAL_BRAND, project / "brand")
    folder = project / "output" / "aurora"
    (folder / "images").mkdir(parents=True)
    Image.new("RGB", (900, 1600), (30, 60, 90)).save(folder / "images" / "post-1.jpg")
    save_sound(folder / "voiceover.wav", 0.5)
    save_sound(folder / "sounds" / "music.wav", 2)
    save_sound(folder / "sounds" / "pour.wav", 0.3)
    data: dict[str, Any] = {
        "slug": "aurora",
        "title": "Aurora Blend",
        "slogans": [{"text": "Întâi cafeaua."}],
        "posts": [{"platform": "tiktok", "text": "Bună!"}],
        "ads": [
            {
                "image_id": name,
                "platform": "tiktok",
                "headline": "Liniște. Se face cafeaua.",
                "template": "full-photo",
            }
            for name in ("post-1", "post-2")
        ],
        "voiceover": {"text": "Întâi cafeaua.", "path": "voiceover.wav"},
        "sounds": [
            {"sound_id": "music", "kind": "music", "prompt": "Piano", "path": "sounds/music.wav"},
            {"sound_id": "pour", "kind": "effect", "prompt": "Coffee", "path": "sounds/pour.wav"},
        ],
    }
    (folder / "campaign.json").write_text(json.dumps(data), encoding="utf-8")
    return folder


@needs_ffmpeg
def test_makes_a_vertical_video_with_sound(campaign: Path) -> None:
    arguments = {"slug": "aurora", "image_id": "post-1", "opening_effect": "pour"}
    _, result = asyncio.run(server.mcp.call_tool("render_video", arguments))
    assert result["path"] == "videos/post-1.mp4"
    assert result["duration_seconds"] == pytest.approx(1.1, abs=0.1)
    path = campaign / result["path"]
    assert [file.name for file in path.parent.iterdir()] == ["post-1.mp4"]  # nothing left over
    details = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(path)], capture_output=True, text=True
    ).stderr
    assert "1080x1920" in details
    assert "Audio: aac" in details


@needs_ffmpeg
def test_works_without_any_sound(campaign: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(video, "SILENT_VOICE", 0.2)
    data = json.loads((campaign / "campaign.json").read_text(encoding="utf-8"))
    del data["voiceover"], data["sounds"]
    (campaign / "campaign.json").write_text(json.dumps(data), encoding="utf-8")
    assert render_video("aurora", "post-1", load_brand()).duration_seconds > 0


@needs_ffmpeg
def test_failure_keeps_the_old_video(campaign: Path) -> None:
    (campaign / "voiceover.wav").write_bytes(b"not audio")
    old = campaign / "videos" / "post-1.mp4"
    old.parent.mkdir()
    old.write_bytes(b"old video")
    with pytest.raises(video.VideoError, match="voiceover.wav"):
        render_video("aurora", "post-1", load_brand())
    assert old.read_bytes() == b"old video"


@pytest.mark.parametrize(
    ("image_id", "effect", "message"),
    [
        ("post-9", None, "no ad"),
        ("post-2", None, "no real photo"),
        ("post-1", "music", "no sound effect"),
    ],
)
def test_missing_parts_are_explained(
    campaign: Path, image_id: str, effect: str | None, message: str
) -> None:
    with pytest.raises((ValueError, FileNotFoundError), match=message):
        render_video("aurora", image_id, load_brand(), effect)


def test_missing_ffmpeg_is_explained(campaign: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None)
    with pytest.raises(video.VideoError, match="brew install ffmpeg"):
        render_video("aurora", "post-1", load_brand())


def test_sentences_start_on_a_new_line() -> None:
    font = ImageFont.truetype(str(REAL_BRAND / "fonts" / "Figtree.ttf"), 40)
    lines = _wrap_sentences(font, "Liniște. Se face cafeaua.", 400)
    assert lines == ["Liniște.", "Se face cafeaua."]


def test_sun_rises_sets_or_is_left_out(campaign: Path) -> None:
    def sun_height(motion: SunMotion, motif: str, time: float) -> int:
        brand = load_brand().model_copy(update={"motif": motif})
        canvas = video.CANVAS
        photo = Image.new("RGB", (canvas.width, canvas.height), (20, 20, 20))
        layers = AdRenderer(brand).video_layers(canvas, [photo], "Hello", "Hello", "Test")
        card = video._end_card(layers, time, motion)
        column = card.crop((540, 800, 541, 1750)).tobytes()
        return sum(column[i] > 200 and column[i + 2] < 100 for i in range(0, len(column), 3))

    start, end = video.CARD_START + 0.15, video.CARD_START + 5
    assert sun_height("rising", "sun", start) < sun_height("rising", "sun", end)
    assert sun_height("setting", "sun", start) > sun_height("setting", "sun", end) > 0
    assert sun_height("rising", "none", end) == 0


def test_bright_photo_keeps_a_dark_headline(campaign: Path) -> None:
    canvas = video.CANVAS
    photo = Image.new("RGB", (canvas.width, canvas.height), (225, 218, 210))
    photo.paste((110, 115, 110), (0, 1200, canvas.width, canvas.height))
    brand = load_brand()
    layers = AdRenderer(brand).video_layers(canvas, [photo], "Hello", "Hello", "Test")
    assert layers.lines[0].image.getpixel((0, 0))[:3] == (27, 42, 65)  # the dark brand color
    assert layers.footer.image.getpixel((500, 0))[:3] == (245, 241, 232)  # the light one
    shade = layers.shade.getchannel("A")
    assert shade.crop((0, 0, canvas.width, 600)).getextrema() == (0, 0)
    assert shade.getextrema()[1] > 0
