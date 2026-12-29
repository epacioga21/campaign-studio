"""Tests for the check_brand_rules tool."""

import asyncio
from pathlib import Path

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from campaign_studio import server
from campaign_studio.config import ROOT_ENV_VAR, load_brand
from campaign_studio.models import Brand
from campaign_studio.tools.brand_rules import TextKind, check_brand_rules


@pytest.fixture
def brand(monkeypatch: pytest.MonkeyPatch) -> Brand:
    """The real brand file, so its bilingual word list is tested too."""
    monkeypatch.delenv(ROOT_ENV_VAR, raising=False)
    return load_brand()


def rules_broken(text: str, kind: TextKind, brand: Brand) -> list[str]:
    return [violation.rule for violation in check_brand_rules(text, kind, brand).violations]


@pytest.mark.parametrize("text", ["Dimineața începe blând", "Your calm morning ritual"])
@pytest.mark.parametrize("kind", ["slogan", "post"])
def test_clean_text_passes(text: str, kind: TextKind, brand: Brand) -> None:
    result = check_brand_rules(text, kind, brand)
    assert result.passed
    assert result.violations == []


@pytest.mark.parametrize(
    "text",
    [
        "CHEAP mornings",
        "The best ever morning",
        "Best-ever morning",
        "Morning #BestEver",
        "morning #bestever",
        "Morning #cheap_coffee",
        "Guaranteed calm",
        "A revolutionary morning",
        "Cafea ieftină",
        "Cafeaua ieftina de dimineata",
        "Cea mai bună cafea",
        "Cele mai bune dimineți",
        "Gust garantat",
        "O aromă revoluționară",
        "O aromă revoluţionară",  # old cedilla form of the letter
    ],
)
def test_banned_words_fail(text: str, brand: Brand) -> None:
    result = check_brand_rules(text, "slogan", brand)
    assert not result.passed
    assert [violation.rule for violation in result.violations] == ["banned_words"]


def test_banned_words_match_whole_words_only(brand: Brand) -> None:
    assert rules_broken("Cheapside morning", "slogan", brand) == []


def test_slogan_length_limit(brand: Brand) -> None:
    assert rules_broken("one two three - four five six seven", "slogan", brand) == []
    assert rules_broken("one two three four five six seven eight", "slogan", brand) == [
        "max_slogan_words"
    ]


def test_length_limit_does_not_apply_to_posts(brand: Brand) -> None:
    assert rules_broken("A slow morning with a warm cup and nothing else", "post", brand) == []


@pytest.mark.parametrize("text", ["Your morning energy boost", "Doza de energie a dimineții"])
def test_energy_boost_fails(text: str, brand: Brand) -> None:
    assert not check_brand_rules(text, "post", brand).passed


@pytest.mark.parametrize("text", ["A healthy morning", "O dimineață sănătoasă"])
def test_health_claims_only_warn(text: str, brand: Brand) -> None:
    result = check_brand_rules(text, "post", brand)
    assert result.passed
    assert [violation.rule for violation in result.violations] == ["no_health_claims"]


def test_post_without_morning_warns(brand: Brand) -> None:
    result = check_brand_rules("Caramel și migdale", "post", brand)
    assert result.passed
    assert [violation.rule for violation in result.violations] == ["required_mention"]


def test_brand_without_these_rules_gets_no_warnings() -> None:
    soap = Brand.model_validate(
        {
            "name": "Test Soap",
            "tone": "warm",
            "colors": ["#000000"],
            "check_health_claims": False,
        }
    )
    assert rules_broken("Healthy skin, an energy boost", "post", soap) == []


def test_empty_text_is_rejected(brand: Brand) -> None:
    with pytest.raises(ValueError, match="empty"):
        check_brand_rules("  ", "slogan", brand)


def test_tool_call_through_mcp(project: Path) -> None:
    _, result = asyncio.run(
        server.mcp.call_tool("check_brand_rules", {"text": "Cheap coffee", "kind": "slogan"})
    )
    assert result["passed"] is False


@pytest.mark.parametrize("arguments", [{"text": "", "kind": "slogan"}, {"text": "Hi", "kind": "ad"}])
def test_tool_rejects_bad_arguments(project: Path, arguments: dict[str, str]) -> None:
    with pytest.raises(ToolError):
        asyncio.run(server.mcp.call_tool("check_brand_rules", arguments))
