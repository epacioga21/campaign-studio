"""Chooses the image provider from the environment (see .env.example)."""

import os

from campaign_studio.providers.base import ImageProvider, ProviderError
from campaign_studio.providers.flux import FluxImageProvider
from campaign_studio.providers.placeholder_svg import PlaceholderSvgProvider


def image_provider_from_env() -> ImageProvider:
    """Return the provider named in IMAGE_PROVIDER; the free one by default."""
    name = os.environ.get("IMAGE_PROVIDER", "").strip().lower() or "placeholder"
    if name == "placeholder":
        return PlaceholderSvgProvider()
    if name == "flux":
        api_key = os.environ.get("BFL_API_KEY", "").strip()
        if not api_key:
            raise ProviderError("IMAGE_PROVIDER is flux, but BFL_API_KEY is missing from .env")
        return FluxImageProvider(api_key)
    raise ProviderError(f"Unknown IMAGE_PROVIDER {name!r}: use placeholder or flux")
