"""End-to-end test: starts the real server and talks to it like Claude Code does."""

import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import CallToolResult

from campaign_studio.config import ROOT_ENV_VAR
from campaign_studio.models import Campaign

REPOSITORY = Path(__file__).resolve().parents[2]


async def talk_to_server(root: Path) -> tuple[set[str], CallToolResult]:
    parameters = StdioServerParameters(
        command=sys.executable,
        args=["-m", "campaign_studio.server"],
        env={ROOT_ENV_VAR: str(root)},
    )
    async with stdio_client(parameters) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            result = await session.call_tool(
                "check_brand_rules", {"text": "Cafea ieftină", "kind": "slogan"}
            )
            return {tool.name for tool in tools.tools}, result


def test_server_over_stdio(project: Path) -> None:
    names, result = asyncio.run(asyncio.wait_for(talk_to_server(project), timeout=30))
    assert names == {
        "check_brand_rules",
        "generate_image",
        "render_ad",
        "generate_voiceover",
        "generate_sound",
        "render_video",
        "build_preview",
    }
    assert not result.isError
    assert result.structuredContent is not None
    assert "passed" in result.structuredContent


def test_example_campaign_is_valid() -> None:
    text = (REPOSITORY / "examples" / "campaign.json").read_text(encoding="utf-8")
    campaign = Campaign.model_validate_json(text)
    assert [image.image_id for image in campaign.images] == [
        f"post-{number}" for number in range(1, len(campaign.posts) + 1)
    ]
