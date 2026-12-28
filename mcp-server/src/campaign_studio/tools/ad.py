"""Turns a campaign photo and a headline into a finished ad."""

from pathlib import Path

from campaign_studio.ad_layouts import AdRenderer
from campaign_studio.config import campaign_file
from campaign_studio.models import (
    Ad,
    AdTemplate,
    Brand,
    PanelColor,
    PhotoFocus,
    Platform,
    TextPosition,
)

PHOTO_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")


def render_ad(
    slug: str,
    image_id: str,
    platform: Platform,
    headline: str,
    template: AdTemplate,
    brand: Brand,
    footer: str | None = None,
    color: PanelColor = "dark",
    text_position: TextPosition = "top",
    focus: PhotoFocus = "center",
) -> Ad:
    """Write output/<slug>/ads/<image_id>.jpg and return its campaign.json entry."""
    # Building the model first validates image_id before it is used in a path.
    ad = Ad(image_id=image_id, platform=platform, headline=headline, template=template)
    photo = find_photo(slug, ad.image_id)
    if photo is None:  # Placeholder cards never appear in an ad.
        ad = ad.model_copy(update={"template": "type-only"})
    relative_path = f"ads/{ad.image_id}.jpg"
    output_path = campaign_file(slug, relative_path)
    renderer = AdRenderer(brand)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    renderer.render(
        output_path, platform, ad.template, ad.headline, photo, footer, color, text_position, focus
    )
    return ad.model_copy(update={"path": relative_path})


def find_photo(slug: str, image_id: str) -> Path | None:
    """Return the real photo with this image_id, ignoring placeholder cards."""
    for extension in PHOTO_EXTENSIONS:
        path = campaign_file(slug, f"images/{image_id}{extension}")
        if path.is_file():
            return path
    return None
