"""Turns a finished ad into a vertical video ad."""

from pathlib import Path

from campaign_studio.config import campaign_file
from campaign_studio.models import Brand, Campaign, SunMotion, Video
from campaign_studio.tools.ad import find_photo
from campaign_studio.video import Soundtrack, make_video


def render_video(
    slug: str,
    image_id: str,
    brand: Brand,
    opening_effect: str | None = None,
    closing_effect: str | None = None,
    sun: SunMotion = "rising",
) -> Video:
    """Write output/<slug>/videos/<image_id>.mp4 and return its campaign.json entry."""
    source = campaign_file(slug, "campaign.json")
    if not source.is_file():
        raise FileNotFoundError(f"output/{slug}/campaign.json does not exist; create it first")
    campaign = Campaign.model_validate_json(source.read_text(encoding="utf-8"))
    ad = next((ad for ad in campaign.ads if ad.image_id == image_id), None)
    if ad is None:
        raise ValueError(f"The campaign has no ad with image_id {image_id!r}")
    photo = find_photo(slug, image_id)
    if photo is None:
        raise FileNotFoundError(f"{image_id!r} has no real photo, which a video needs")

    voiceover = campaign.voiceover
    music = next((sound.path for sound in campaign.sounds if sound.kind == "music"), None)
    soundtrack = Soundtrack(
        voice=_media(slug, voiceover.path) if voiceover else None,
        music=_media(slug, music),
        opening=_effect(slug, campaign, opening_effect),
        closing=_effect(slug, campaign, closing_effect),
    )
    # The end card shows the words that the voice says.
    slogan = voiceover.text if voiceover else campaign.slogans[0].text
    relative_path = f"videos/{ad.image_id}.mp4"
    output_path = campaign_file(slug, relative_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    duration = make_video(
        photo, ad.headline, slogan, campaign.title, brand, soundtrack, output_path, sun
    )
    return Video(
        image_id=image_id, headline=ad.headline, duration_seconds=duration, path=relative_path
    )


def _effect(slug: str, campaign: Campaign, sound_id: str | None) -> Path | None:
    if sound_id is None:
        return None
    for sound in campaign.sounds:
        if sound.sound_id == sound_id and sound.kind == "effect":
            return _media(slug, sound.path)
    raise ValueError(f"The campaign has no sound effect {sound_id!r}")


def _media(slug: str, relative_path: str | None) -> Path | None:
    if relative_path is None:
        return None
    path = campaign_file(slug, relative_path)
    if not path.is_file():
        raise FileNotFoundError(f"File not found: output/{slug}/{relative_path}")
    return path
