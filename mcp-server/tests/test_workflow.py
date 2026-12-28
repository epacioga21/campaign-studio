"""Checks that the agent files match the server, since a typo would fail silently."""

import asyncio
import re
from pathlib import Path

import pytest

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
