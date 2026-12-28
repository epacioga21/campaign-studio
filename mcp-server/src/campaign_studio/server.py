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
    TextPosition,
    Voiceover,
)
from campaign_studio.providers.base import VoiceProvider
from campaign_studio.providers.factory import image_provider_from_env
from campaign_studio.providers.macos_say import SayVoiceProvider
from campaign_studio.tools import ad, brand_rules, image, preview, voiceover

logger = logging.getLogger("campaign_studio")

mcp = FastMCP("campaign-studio")

# Swap this line to use another voice service. Images are chosen in .env.
voice_provider: VoiceProvider = SayVoiceProvider()
DEFAULT_VOICE = "Ioana"  # Romanian, like the briefs


@mcp.tool()
def check_brand_rules(
    text: Annotated[NonEmptyText, Field(description="The slogan or post to check")],
    kind: Annotated[
        brand_rules.TextKind,
        Field(description="'slogan' also checks length; 'post' also checks the morning ritual"),
    ],
) -> BrandCheckResult:
    """Check one Romanian or English text against the brand rules.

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
        Field(description="Send the product photo along, so the bag and cup look the same"),
    ] = True,
) -> ImageConcept:
    """Create one campaign image. This may cost money, depending on .env.

    Saves it in output/<slug>/images/ and returns the entry to put in the
    "images" list of campaign.json. Reusing an image_id replaces that image.
    With show_product, call the product photo "image 1" in the prompt and say
    which parts to use, for example "the coffee bag and the cup from image 1".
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
def generate_voiceover(
    slug: Annotated[Slug, Field(description="Campaign folder name, such as 'aurora-blend'")],
    text: Annotated[NonEmptyText, Field(description="The words to speak")],
    voice: Annotated[
        NonEmptyText,
        Field(description="Installed voice that speaks the language of the text"),
    ] = DEFAULT_VOICE,
) -> Voiceover:
    """Create the campaign voiceover. The default voice is Romanian.

    Saves it in output/<slug>/ and returns the "voiceover" entry for
    campaign.json. Each campaign has one voiceover; a new one replaces it.
    """
    return voiceover.generate_voiceover(slug, text, voice, voice_provider)


@mcp.tool()
def build_preview(
    slug: Annotated[Slug, Field(description="Campaign folder name, such as 'aurora-blend'")],
) -> PreviewResult:
    """Build the HTML preview from output/<slug>/campaign.json.

    Save campaign.json first. The image with image_id "post-1" is shown with the
    first post, "post-2" with the second, and so on. If the campaign has a
    finished ad with that image_id, the ad is shown instead. Returns the preview path
    and warnings about missing images or audio.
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
