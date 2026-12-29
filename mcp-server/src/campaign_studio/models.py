"""Data models shared by the tools. Pydantic validates every field."""

import re
from pathlib import PurePosixPath
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

SLUG_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"


def _check_relative_path(value: str) -> str:
    """Accept only paths that stay inside the folder they are used in."""
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or "\\" in value or ":" in value:
        raise ValueError("must be a relative path that stays inside its folder")
    return value


Slug = Annotated[str, StringConstraints(pattern=SLUG_PATTERN, max_length=80)]
NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
HexColor = Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
RelativePath = Annotated[NonEmptyText, AfterValidator(_check_relative_path)]
AspectRatio = Literal["1:1", "4:5", "9:16", "16:9"]
Platform = Literal["instagram", "tiktok", "linkedin"]
AdTemplate = Literal["full-photo", "split", "type-only"]
PanelColor = Literal["dark", "light", "accent"]
TextPosition = Literal["top", "bottom"]
SoundKind = Literal["music", "effect"]
SunMotion = Literal["rising", "setting"]
PhotoFocus = Literal["center", "top", "bottom", "left", "right"]


class StrictModel(BaseModel):
    """Base model that rejects unknown fields, so typos are caught early."""

    model_config = ConfigDict(extra="forbid")


class BrandFonts(StrictModel):
    """Font files, relative to the brand folder."""

    headline: RelativePath
    body: RelativePath


class RequiredMention(StrictModel):
    """Something that every post should mention."""

    topic: NonEmptyText
    words: list[NonEmptyText] = Field(min_length=1)


class Brand(StrictModel):
    """The brand file (brand/brand.yaml)."""

    name: NonEmptyText
    tone: NonEmptyText
    language: Annotated[str, StringConstraints(pattern=r"^[a-z]{2}$")] = "en"
    product_description: NonEmptyText | None = None
    photo_style: NonEmptyText | None = None
    banned_words: list[NonEmptyText] = Field(default_factory=list)
    check_health_claims: bool = True
    required_mention: RequiredMention | None = None
    colors: list[HexColor] = Field(min_length=1)
    logo: RelativePath | None = None
    logo_light: RelativePath | None = None
    logo_dark: RelativePath | None = None
    product: RelativePath | None = None
    fonts: BrandFonts | None = None
    motif: Literal["sun", "none"] = "none"
    say_voice: NonEmptyText | None = None
    elevenlabs_voice: NonEmptyText | None = None
    max_slogan_words: int | None = Field(default=None, gt=0)
    rules: list[NonEmptyText] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _split_rules(cls, data: Any) -> Any:
        """Move `key: value` entries out of `rules` into their own fields."""
        if not isinstance(data, dict) or not isinstance(data.get("rules"), list):
            return data
        result = dict(data)
        text_rules: list[Any] = []
        for rule in data["rules"]:
            if isinstance(rule, dict):
                for key, value in rule.items():
                    if key in result:
                        raise ValueError(f"'{key}' is defined more than once")
                    result[key] = value
            else:
                text_rules.append(rule)
        result["rules"] = text_rules
        return result


class Slogan(StrictModel):
    text: NonEmptyText


class SocialPost(StrictModel):
    platform: Platform
    headline: NonEmptyText | None = None
    text: NonEmptyText
    hashtags: list[NonEmptyText] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _lowercase_platform(cls, data: Any) -> Any:
        """Accept "Instagram" as well as "instagram"."""
        if isinstance(data, dict) and isinstance(data.get("platform"), str):
            return {**data, "platform": data["platform"].strip().lower()}
        return data


class ImageConcept(StrictModel):
    image_id: Slug
    prompt: NonEmptyText
    path: RelativePath | None = None


class Ad(StrictModel):
    """A finished ad: photo, headline and logo in the platform's size."""

    image_id: Slug
    platform: Platform
    headline: NonEmptyText
    template: AdTemplate
    path: RelativePath | None = None


class Voiceover(StrictModel):
    text: NonEmptyText
    voice: NonEmptyText | None = None
    path: RelativePath | None = None


class Sound(StrictModel):
    """Background music or a sound effect."""

    sound_id: Slug
    kind: SoundKind
    prompt: NonEmptyText
    path: RelativePath | None = None


class Video(StrictModel):
    """A finished vertical video ad."""

    image_id: Slug
    headline: NonEmptyText
    duration_seconds: float = Field(gt=0)
    path: RelativePath


class Campaign(StrictModel):
    """The full package, stored as output/<slug>/campaign.json."""

    slug: Slug
    title: NonEmptyText
    slogans: list[Slogan] = Field(min_length=1)
    posts: list[SocialPost] = Field(min_length=1)
    images: list[ImageConcept] = Field(default_factory=list)
    ads: list[Ad] = Field(default_factory=list)
    voiceover: Voiceover | None = None
    sounds: list[Sound] = Field(default_factory=list)
    videos: list[Video] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_image_ids(self) -> "Campaign":
        for entries in (self.images, self.ads, self.videos):
            ids = [entry.image_id for entry in entries]
            if len(ids) != len(set(ids)):
                raise ValueError("image_id values must be unique")
        return self


class Violation(StrictModel):
    """One problem found by check_brand_rules."""

    rule: NonEmptyText
    severity: Literal["error", "warning"]
    message: NonEmptyText


class BrandCheckResult(StrictModel):
    passed: bool
    violations: list[Violation] = Field(default_factory=list)


class PreviewResult(StrictModel):
    """Where the preview was saved, and what is missing from it."""

    path: RelativePath
    warnings: list[str] = Field(default_factory=list)


def is_valid_slug(value: str) -> bool:
    """Return True if `value` is a safe folder or file name."""
    return len(value) <= 80 and re.fullmatch(SLUG_PATTERN, value) is not None
