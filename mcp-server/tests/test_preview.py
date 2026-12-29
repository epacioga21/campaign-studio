"""Tests for the build_preview tool."""

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import ValidationError

from campaign_studio import server
from campaign_studio.config import load_brand
from campaign_studio.models import PreviewResult
from campaign_studio.tools.preview import build_preview


def campaign_data() -> dict[str, Any]:
    return {
        "slug": "aurora",
        "title": "Aurora Blend",
        "slogans": [{"text": "Dimineața începe blând"}, {"text": "Încă o clipă"}],
        "posts": [{"platform": "tiktok", "text": "Bună!", "hashtags": ["cafea", "#dimineata"]}],
        "images": [{"image_id": "post-1", "prompt": "O cană", "path": "images/post-1.svg"}],
        "voiceover": {"text": "Bună", "voice": "Ioana", "path": "voiceover.m4a"},
    }


def save(project: Path, data: dict[str, Any], media: bool = True) -> Path:
    folder = project / "output" / "aurora"
    (folder / "images").mkdir(parents=True)
    (folder / "campaign.json").write_text(json.dumps(data), encoding="utf-8")
    if media:
        (folder / "images" / "post-1.svg").write_text("<svg/>", encoding="utf-8")
        (folder / "voiceover.m4a").write_bytes(b"audio")
    return folder


def build(folder: Path) -> tuple[PreviewResult, str]:
    result = build_preview("aurora", load_brand())
    return result, (folder / "preview.html").read_text(encoding="utf-8")


def test_complete_campaign(project: Path) -> None:
    result, html = build(save(project, campaign_data()))
    assert result == PreviewResult(path="output/aurora/preview.html", warnings=[])
    for expected in ("Aurora Blend", "Dimineața începe blând", "Încă o clipă", "TikTok", "Bună!"):
        assert expected in html
    assert "#cafea #dimineata" in html
    assert 'src="data:image/svg+xml;base64,' in html
    assert 'src="data:audio/mp4;base64,' in html


def test_page_uses_the_brand_language_and_readable_colors(project: Path) -> None:
    with (project / "brand" / "brand.yaml").open("a", encoding="utf-8") as brand:
        brand.write("language: fr\n")
    text = (project / "brand" / "brand.yaml").read_text(encoding="utf-8")
    dark_accent = text.replace("#F2B544", "#203050")
    (project / "brand" / "brand.yaml").write_text(dark_accent, encoding="utf-8")
    _, html = build(save(project, campaign_data()))
    assert '<html lang="fr">' in html
    assert "--accent: #FFFFFF" in html


def test_text_is_escaped(project: Path) -> None:
    attack = "<script>alert(1)</script>"
    data = campaign_data()
    data["title"] = data["slogans"][0]["text"] = data["posts"][0]["text"] = attack
    data["posts"][0]["hashtags"] = [attack]
    data["images"][0]["prompt"] = '"><script>'
    _, html = build(save(project, data))
    assert "<script" not in html


def test_missing_media_warns_but_builds(project: Path) -> None:
    result, html = build(save(project, campaign_data(), media=False))
    assert len(result.warnings) == 2
    assert "Image not available: post-1" in html
    assert "Voiceover not available" in html


def test_post_without_image_and_extra_image(project: Path) -> None:
    data = campaign_data()
    data["images"][0]["image_id"] = "banner"
    del data["voiceover"]
    result, html = build(save(project, data))
    assert "Post 1 has no image with image_id 'post-1'" in result.warnings
    assert "The campaign has no voiceover" in result.warnings
    assert "More images" in html


def test_missing_campaign_file(project: Path) -> None:
    with pytest.raises(FileNotFoundError, match="create it first"):
        build_preview("aurora", load_brand())


def test_invalid_campaign_is_rejected(project: Path) -> None:
    folder = save(project, {**campaign_data(), "slogans": []})
    with pytest.raises(ValidationError, match="slogans"):
        build_preview("aurora", load_brand())
    assert not (folder / "preview.html").exists()


def test_slug_must_match_folder(project: Path) -> None:
    save(project, {**campaign_data(), "slug": "other"})
    with pytest.raises(ValueError, match="other"):
        build_preview("aurora", load_brand())


def test_media_link_outside_campaign_is_rejected(project: Path) -> None:
    folder = save(project, campaign_data(), media=False)
    (folder / "images" / "post-1.svg").symlink_to(project / "brand" / "brand.yaml")
    with pytest.raises(ValueError, match="outside"):
        build_preview("aurora", load_brand())


def test_tool_call_through_mcp(project: Path) -> None:
    save(project, campaign_data())
    _, result = asyncio.run(server.mcp.call_tool("build_preview", {"slug": "aurora"}))
    assert result == {"path": "output/aurora/preview.html", "warnings": []}


def test_tool_reports_missing_campaign(project: Path) -> None:
    with pytest.raises(ToolError, match="create it first"):
        asyncio.run(server.mcp.call_tool("build_preview", {"slug": "aurora"}))


# --- finished ads ---


def with_ad(**changes: Any) -> dict[str, Any]:
    ad = {
        "image_id": "post-1",
        "platform": "linkedin",
        "headline": "Tu, nu încă.",
        "template": "split",
        "path": "ads/post-1.jpg",
        **changes,
    }
    return {**campaign_data(), "ads": [ad]}


def test_ad_replaces_the_photo(project: Path) -> None:
    folder = save(project, with_ad())
    (folder / "ads").mkdir()
    (folder / "ads" / "post-1.jpg").write_bytes(b"ad")
    result, html = build(folder)
    assert result.warnings == []
    assert 'class="ad" src="data:image/jpeg;base64,' in html
    assert "data:image/svg+xml" not in html
    assert '<article class="wide">' in html
    assert "Tu, nu încă." in html


def test_missing_ad_falls_back_to_the_photo(project: Path) -> None:
    result, html = build(save(project, with_ad()))
    assert result.warnings == ["Ad file missing or unsupported: post-1"]
    assert "data:image/svg+xml" in html


def test_ad_without_a_post_is_reported(project: Path) -> None:
    result, _ = build(save(project, with_ad(image_id="post-9")))
    assert any("post-9" in warning for warning in result.warnings)


def test_brand_fonts_are_embedded(project: Path) -> None:
    (project / "brand" / "a.ttf").write_bytes(b"font")
    with (project / "brand" / "brand.yaml").open("a", encoding="utf-8") as brand:
        brand.write("fonts: {headline: a.ttf, body: a.ttf}\n")
    _, html = build(save(project, campaign_data()))
    assert html.count("url(data:font/ttf;base64,") == 2


# --- videos ---


def with_video() -> dict[str, Any]:
    video = {
        "image_id": "post-1",
        "headline": 'Liniște. "Acum"',
        "duration_seconds": 9.6,
        "path": "videos/post-1.mp4",
    }
    return {**campaign_data(), "videos": [video]}


def test_video_is_embedded(project: Path) -> None:
    folder = save(project, with_video())
    (folder / "videos").mkdir()
    (folder / "videos" / "post-1.mp4").write_bytes(b"video")
    result, html = build(folder)
    assert result.warnings == []
    assert 'src="data:video/mp4;base64,' in html
    assert 'aria-label="Liniște. &quot;Acum&quot;"' in html
    assert html.index("<h2>Videos</h2>") < html.index("<h2>Posts</h2>")


def test_video_shows_its_ad_as_cover(project: Path) -> None:
    folder = save(project, {**with_ad(), "videos": with_video()["videos"]})
    for name in ("ads/post-1.jpg", "videos/post-1.mp4"):
        (folder / name).parent.mkdir()
        (folder / name).write_bytes(b"media")
    _, html = build(folder)
    assert 'poster="data:image/jpeg;base64,' in html


def test_missing_video_warns_but_builds(project: Path) -> None:
    result, html = build(save(project, with_video()))
    assert result.warnings == ["Video file missing or unsupported: post-1"]
    assert "Video not available: post-1" in html


def test_no_video_section_without_videos(project: Path) -> None:
    _, html = build(save(project, campaign_data()))
    assert "<h2>Videos</h2>" not in html
