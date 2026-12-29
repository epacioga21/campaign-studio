"""Checks that the agent files match the server, since a typo would fail silently."""

import asyncio
import re
from pathlib import Path

import pytest

from campaign_studio.models import Campaign
from campaign_studio.server import mcp

CLAUDE_FOLDER = Path(__file__).resolve().parents[2] / ".claude"
EXPECTED_TOOLS = {
    "copywriter": set(),
    "art-director": {"generate_image", "render_ad"},
    "qa-reviewer": {"check_brand_rules"},
}


@pytest.mark.parametrize("agent", EXPECTED_TOOLS)
def test_agents_can_use_their_tools(agent: str) -> None:
    text = (CLAUDE_FOLDER / "agents" / f"{agent}.md").read_text(encoding="utf-8")
    header = text.split("---")[1]
    allowed = set(re.findall(r"mcp__campaign-studio__(\w+)", header))
    assert allowed == EXPECTED_TOOLS[agent]
    assert allowed <= {tool.name for tool in asyncio.run(mcp.list_tools())}


def test_instructions_name_only_real_tools() -> None:
    tools = {tool.name for tool in asyncio.run(mcp.list_tools())}
    command = (CLAUDE_FOLDER / "commands" / "campaign.md").read_text(encoding="utf-8")
    texts = [command]
    texts += [path.read_text(encoding="utf-8") for path in (CLAUDE_FOLDER / "agents").glob("*.md")]
    named = set(re.findall(r"\b(?:check|generate|render|build)_\w+", " ".join(texts)))
    assert named == tools  # every tool is used, and no name is misspelled


def test_example_videos_use_a_photo_ad() -> None:
    example = CLAUDE_FOLDER.parent / "examples" / "campaign.json"
    campaign = Campaign.model_validate_json(example.read_text(encoding="utf-8"))
    ads = {ad.image_id: ad for ad in campaign.ads}
    assert campaign.videos
    for video in campaign.videos:
        ad = ads[video.image_id]
        assert (ad.platform, ad.template, ad.headline) == ("tiktok", "full-photo", video.headline)


def test_instructions_do_not_depend_on_one_brand() -> None:
    files = [*(CLAUDE_FOLDER / "agents").glob("*.md"), *(CLAUDE_FOLDER / "commands").glob("*.md")]
    details = r"\b(?:nordlys|coffee|cup|navy|amber|cream|morning|romanian|product\.jpg)\b"
    for path in files:
        found = re.findall(details, path.read_text(encoding="utf-8"), flags=re.IGNORECASE)
        assert found == [], f"{path.name} mentions {found}"
