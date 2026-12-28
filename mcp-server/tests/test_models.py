"""Tests for the pydantic models."""

from typing import Any

import pytest
from pydantic import ValidationError

from campaign_studio.models import Brand, Campaign, ImageConcept, SocialPost


def campaign_data() -> dict[str, Any]:
    return {
        "slug": "aurora-blend",
        "title": "Aurora Blend",
        "slogans": [{"text": "Dimineața începe blând"}],
        "posts": [{"platform": "Instagram", "text": "Bună dimineața!"}],
        "images": [{"image_id": "post-1", "prompt": "O cană la fereastră"}],
    }


def test_brand_splits_mixed_rules() -> None:
    brand = Brand.model_validate(
        {
            "name": "Test",
            "tone": "warm",
            "colors": ["#FFFFFF"],
            "rules": [{"max_slogan_words": 7}, "no health claims"],
        }
    )
    assert brand.max_slogan_words == 7
    assert brand.rules == ["no health claims"]


def test_brand_rejects_unknown_rule_key() -> None:
    with pytest.raises(ValidationError):
        Brand.model_validate(
            {"name": "T", "tone": "t", "colors": ["#FFFFFF"], "rules": [{"max_slogn_words": 7}]}
        )


def test_brand_rejects_bad_color() -> None:
    with pytest.raises(ValidationError):
        Brand(name="T", tone="t", colors=["blue"])


def test_campaign_survives_json_round_trip() -> None:
    campaign = Campaign.model_validate(campaign_data())
    assert Campaign.model_validate_json(campaign.model_dump_json()) == campaign
    assert campaign.posts[0].platform == "instagram"


def test_campaign_requires_a_slogan() -> None:
    with pytest.raises(ValidationError):
        Campaign.model_validate({**campaign_data(), "slogans": []})


def test_campaign_rejects_duplicate_image_ids() -> None:
    data = campaign_data()
    data["images"] = data["images"] * 2
    with pytest.raises(ValidationError, match="unique"):
        Campaign.model_validate(data)


def test_post_rejects_unknown_platform() -> None:
    with pytest.raises(ValidationError):
        SocialPost.model_validate({"platform": "myspace", "text": "Hi"})


@pytest.mark.parametrize("path", ["/etc/passwd", "../secret.svg", "https://example.com/a.svg"])
def test_media_path_must_stay_in_campaign_folder(path: str) -> None:
    with pytest.raises(ValidationError):
        ImageConcept(image_id="post-1", prompt="A cup", path=path)
