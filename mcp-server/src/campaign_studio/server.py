"""Campaign Studio MCP server (stdio transport).

stdout carries the MCP protocol, so nothing here may print to it.
All logging goes to stderr.
"""

import logging
import sys
from typing import Annotated

import anyio.to_thread
from mcp.server.fastmcp import FastMCP
from pydantic import Field

from campaign_studio.config import brand_file, load_brand, load_environment
from campaign_studio.models import (
    Ad,
    AdTemplate,
    AspectRatio,
    BrandCheckResult,
    ImageConcept,
    NonEmptyText,
    PanelColor,
    PhotoFocus,
    Platform,
    PreviewResult,
    Slug,
    Sound,
    SoundKind,
    SunMotion,
    TextPosition,
    Video,
    Voiceover,
)
from campaign_studio.providers.factory import (
    image_provider_from_env,
    sound_provider_from_env,
    voice_provider_from_env,
)
from campaign_studio.tools import ad, brand_rules, image, preview, sound, video, voiceover

logger = logging.getLogger("campaign_studio")

mcp = FastMCP("campaign-studio")


@mcp.tool()
def check_brand_rules(
    text: Annotated[NonEmptyText, Field(description="The slogan or post to check")],
    kind: Annotated[
        brand_rules.TextKind,
        Field(description="'slogan' also checks length; 'post' also checks what every post should mention"),
    ],
) -> BrandCheckResult:
    """Check one text against the rules in the brand file.

    Returns passed=false if any error is found. Warnings do not fail the check
    but need a human or reviewer decision. Include hashtags in the text.
    """
    return brand_rules.check_brand_rules(text, kind, load_brand())


@mcp.tool()
async def generate_image(
    slug: Annotated[Slug, Field(description="Campaign folder name, such as 'aurora-blend'")],
    image_id: Annotated[Slug, Field(description="Image name without extension, such as 'post-1'")],
    prompt: Annotated[NonEmptyText, Field(description="What the image should show")],
    aspect_ratio: Annotated[
        AspectRatio,
        Field(
            description="For full-photo ads: Instagram 4:5, TikTok 9:16, LinkedIn 16:9. "
            "For split ads: 1:1"
        ),
    ] = "1:1",
    show_product: Annotated[
        bool,
        Field(description="Send the product photo along, so the product always looks the same"),
    ] = True,
) -> ImageConcept:
    """Create one campaign image. This may cost money, depending on .env.

    Saves it in output/<slug>/images/ and returns the entry to put in the
    "images" list of campaign.json. Reusing an image_id replaces that image.
    With show_product, call the product photo "image 1" in the prompt and say
    which parts to use, for example "the glass jar from image 1".
    Paid images are limited per campaign; do not retry a failed call in a loop.
    """
    provider = image_provider_from_env()
    brand = load_brand()
    references = [brand_file(brand.product)] if show_product and brand.product else []
    # A paid image takes a while, so it runs in a thread and the server stays responsive.
    return await anyio.to_thread.run_sync(
        lambda: image.generate_image(
            slug, image_id, prompt, brand.colors, provider, aspect_ratio, references
        )
    )


@mcp.tool()
def render_ad(
    slug: Annotated[Slug, Field(description="Campaign folder name, such as 'aurora-blend'")],
    image_id: Annotated[Slug, Field(description="Which photo to use, such as 'post-1'")],
    platform: Annotated[Platform, Field(description="Sets the size of the ad")],
    headline: Annotated[NonEmptyText, Field(description="Short text on the ad, 2 to 7 words")],
    template: Annotated[
        AdTemplate,
        Field(
            description="full-photo: text over the photo, which needs calm empty space there. "
            "split: photo beside a color panel. type-only: big text, no photo"
        ),
    ],
    footer: Annotated[
        NonEmptyText | None,
        Field(description="Optional short text next to the logo, such as the product name"),
    ] = None,
    color: Annotated[
        PanelColor, Field(description="Panel color for split and type-only")
    ] = "dark",
    text_position: Annotated[
        TextPosition, Field(description="Where the headline goes in full-photo")
    ] = "top",
    focus: Annotated[
        PhotoFocus, Field(description="Part of the photo to keep when it is cropped")
    ] = "center",
) -> Ad:
    """Make a finished ad from a campaign photo. Free: it uses no paid service.

    Saves it in output/<slug>/ads/ and returns its entry for campaign.json.
    Without a photo it uses type-only. Look at the result before accepting it.
    """
    return ad.render_ad(
        slug,
        image_id,
        platform,
        headline,
        template,
        load_brand(),
        footer,
        color,
        text_position,
        focus,
    )


@mcp.tool()
async def generate_voiceover(
    slug: Annotated[Slug, Field(description="Campaign folder name, such as 'aurora-blend'")],
    text: Annotated[NonEmptyText, Field(description="The words to speak")],
    voice: Annotated[
        NonEmptyText | None,
        Field(description="Leave out to use the brand's voice"),
    ] = None,
) -> Voiceover:
    """Create the campaign voiceover. This may use paid credits, depending on .env.

    Saves it in output/<slug>/ and returns the "voiceover" entry for
    campaign.json. Each campaign has one voiceover; a new one replaces it.
    """
    provider = voice_provider_from_env(load_brand())
    return await anyio.to_thread.run_sync(
        lambda: voiceover.generate_voiceover(
            slug, text, voice or provider.default_voice, provider
        )
    )


@mcp.tool()
async def generate_sound(
    slug: Annotated[Slug, Field(description="Campaign folder name, such as 'aurora-blend'")],
    sound_id: Annotated[Slug, Field(description="Name without extension, such as 'music'")],
    kind: Annotated[SoundKind, Field(description="'music' is always instrumental")],
    prompt: Annotated[
        NonEmptyText,
        Field(description="In English: mood, instruments and tempo, or the exact sound"),
    ],
    duration_seconds: Annotated[
        float, Field(description="Music 3 to 60 seconds, effects 0.5 to 15 seconds")
    ],
) -> Sound:
    """Create music or a sound effect for a campaign. Uses paid credits.

    Saves it in output/<slug>/sounds/ and returns the entry to put in the
    "sounds" list of campaign.json. Reusing a sound_id replaces that sound.
    Never name real songs or artists in the prompt. Sounds are limited per
    campaign; do not retry a failed call in a loop.
    """
    provider = sound_provider_from_env()
    return await anyio.to_thread.run_sync(
        lambda: sound.generate_sound(slug, sound_id, kind, prompt, duration_seconds, provider)
    )


@mcp.tool()
async def render_video(
    slug: Annotated[Slug, Field(description="Campaign folder name, such as 'aurora-blend'")],
    image_id: Annotated[Slug, Field(description="The ad to turn into a video, such as 'post-1'")],
    opening_effect: Annotated[
        Slug | None, Field(description="sound_id of an effect that fits the photo")
    ] = None,
    closing_effect: Annotated[
        Slug | None, Field(description="sound_id of an effect for the end, after the voice")
    ] = None,
    sun: Annotated[
        SunMotion,
        Field(description="How the sun moves at the end, for brands with the sun motif"),
    ] = "rising",
) -> Video:
    """Make a vertical video ad for TikTok and Reels. Free: it uses no paid service.

    Save campaign.json first: the video uses its photo, ad headline, voiceover
    and music. Saves it in output/<slug>/videos/ and returns its entry for
    campaign.json. Takes up to a minute.
    """
    brand = load_brand()
    return await anyio.to_thread.run_sync(
        lambda: video.render_video(slug, image_id, brand, opening_effect, closing_effect, sun)
    )


@mcp.tool()
def build_preview(
    slug: Annotated[Slug, Field(description="Campaign folder name, such as 'aurora-blend'")],
) -> PreviewResult:
    """Build the HTML preview from output/<slug>/campaign.json.

    Save campaign.json first. The image with image_id "post-1" is shown with the
    first post, "post-2" with the second, and so on. If the campaign has a
    finished ad with that image_id, the ad is shown instead. Returns the preview path
    and warnings about missing images, audio or videos.
    """
    return preview.build_preview(slug, load_brand())


def configure_logging() -> None:
    """Send log messages to stderr, keeping stdout free for the protocol."""
    logging.basicConfig(
        stream=sys.stderr,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        force=True,
    )


def main() -> None:
    """Start the server and block until the client disconnects."""
    configure_logging()
    load_environment()
    logger.info("Starting Campaign Studio MCP server")
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
