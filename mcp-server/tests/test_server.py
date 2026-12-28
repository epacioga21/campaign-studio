"""Tests for the server skeleton."""

import asyncio
import logging

import pytest

from campaign_studio.server import configure_logging, mcp


def test_server_name() -> None:
    assert mcp.name == "campaign-studio"


def test_registered_tools() -> None:
    tools = asyncio.run(mcp.list_tools())
    assert {tool.name for tool in tools} == {
        "check_brand_rules",
        "generate_image",
        "render_ad",
        "generate_voiceover",
        "generate_sound",
        "render_video",
        "build_preview",
    }
    assert all(tool.description for tool in tools)


def test_logging_goes_to_stderr_not_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging()
    logging.getLogger("campaign_studio").info("hello")
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "hello" in captured.err
