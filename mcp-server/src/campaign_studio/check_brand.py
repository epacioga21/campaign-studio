"""Checks the brand folder and draws sample ads. Free: it uses no paid service.

Run it after changing the brand:
    python -m campaign_studio.check_brand "A headline in your language"
"""

import sys
from pathlib import Path

from campaign_studio.ad_layouts import AdRenderer
from campaign_studio.config import brand_file, load_brand, project_root
from campaign_studio.models import AdTemplate, Brand, PanelColor, Platform

SAMPLES: list[tuple[Platform, AdTemplate, PanelColor]] = [
    ("instagram", "split", "light"),
    ("tiktok", "type-only", "dark"),
    ("linkedin", "split", "accent"),
    ("instagram", "full-photo", "dark"),
]


def missing_settings(brand: Brand) -> list[str]:
    """Return advice about useful settings that are not in the brand file."""
    advice = {
        "product": "photos will not show your real product",
        "product_description": "the art-director will not know what the product photo shows",
        "photo_style": "the art-director will have to guess the look of the photos",
        "say_voice": "the free voiceover will not work",
        "elevenlabs_voice": "the ElevenLabs voiceover will not work",
    }
    return [f"{name} is not set: {text}" for name, text in advice.items() if not getattr(brand, name)]


def draw_samples(brand: Brand, headline: str) -> list[Path]:
    """Draw sample ads in output/brand-check/, using the product photo if there is one."""
    renderer = AdRenderer(brand)
    photo = brand_file(brand.product) if brand.product else None
    folder = project_root() / "output" / "brand-check"
    folder.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for platform, template, color in SAMPLES:
        if photo is None and template != "type-only":
            continue
        path = folder / f"{platform}-{template}.jpg"
        renderer.render(path, platform, template, headline, photo, brand.name, color)
        paths.append(path)
    return paths


def main() -> None:
    # Printing is fine here: this is a separate command, not the MCP server.
    headline = " ".join(sys.argv[1:]) or "Hello from your brand"
    try:
        brand = load_brand()
        paths = draw_samples(brand, headline)
    except (OSError, ValueError) as error:
        sys.exit(f"The brand is not ready: {error}")
    for note in missing_settings(brand):
        print(f"Note: {note}")
    print(f"{brand.name} is ready. Look at these sample ads:")
    for path in paths:
        print(f"  {path}")


if __name__ == "__main__":
    main()
