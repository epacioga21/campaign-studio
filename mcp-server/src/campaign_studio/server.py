"""Campaign Studio MCP server (stdio transport).

stdout carries the MCP protocol, so nothing here may print to it.
All logging goes to stderr.
"""

import logging
import sys
from typing import Annotated

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from campaign_studio.config import load_brand
from campaign_studio.models import (
    BrandCheckResult,
    ImageConcept,
    NonEmptyText,
    PreviewResult,
    Slug,
    Voiceover,
)
from campaign_studio.providers.base import ImageProvider, VoiceProvider
from campaign_studio.providers.macos_say import SayVoiceProvider
from campaign_studio.providers.placeholder_svg import PlaceholderSvgProvider
from campaign_studio.tools import brand_rules, image, preview, voiceover

logger = logging.getLogger("campaign_studio")

mcp = FastMCP("campaign-studio")

# Swap these lines to use other image or voice services.
image_provider: ImageProvider = PlaceholderSvgProvider()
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
def generate_image(
    slug: Annotated[Slug, Field(description="Campaign folder name, such as 'aurora-blend'")],
    image_id: Annotated[Slug, Field(description="Image name without extension, such as 'post-1'")],
    prompt: Annotated[NonEmptyText, Field(description="What the image should show")],
) -> ImageConcept:
    """Create one campaign image in the brand colors.

    Saves it in output/<slug>/images/ and returns the entry to put in the
    "images" list of campaign.json. Reusing an image_id replaces that image.
    """
    return image.generate_image(slug, image_id, prompt, load_brand().colors, image_provider)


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
    first post, "post-2" with the second, and so on. Returns the preview path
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
    logger.info("Starting Campaign Studio MCP server")
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
