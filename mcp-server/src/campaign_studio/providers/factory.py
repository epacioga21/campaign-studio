"""Chooses the image and voice providers from the environment (see .env.example)."""

import os

from campaign_studio.models import Brand
from campaign_studio.providers.base import (
    ImageProvider,
    ProviderError,
    SoundProvider,
    VoiceProvider,
)
from campaign_studio.providers.elevenlabs import (
    ElevenLabsSoundProvider,
    ElevenLabsVoiceProvider,
)
from campaign_studio.providers.flux import FluxImageProvider
from campaign_studio.providers.macos_say import SayVoiceProvider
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


def voice_provider_from_env(brand: Brand) -> VoiceProvider:
    """Return the provider named in VOICE_PROVIDER, with the brand's voice.

    The free macOS voice is the default.
    """
    name = os.environ.get("VOICE_PROVIDER", "").strip().lower() or "say"
    if name == "say":
        if not brand.say_voice:
            raise ProviderError("Set say_voice in the brand file; to list voices: say -v '?'")
        return SayVoiceProvider(brand.say_voice)
    if name == "elevenlabs":
        api_key = _elevenlabs_key()
        if not brand.elevenlabs_voice:
            raise ProviderError("Set elevenlabs_voice in the brand file to a voice ID")
        return ElevenLabsVoiceProvider(api_key, brand.elevenlabs_voice)
    raise ProviderError(f"Unknown VOICE_PROVIDER {name!r}: use say or elevenlabs")


def sound_provider_from_env() -> SoundProvider:
    """Return ElevenLabs if it is turned on; there is no free sound provider."""
    if os.environ.get("VOICE_PROVIDER", "").strip().lower() != "elevenlabs":
        raise ProviderError("Music and effects need VOICE_PROVIDER=elevenlabs in .env")
    return ElevenLabsSoundProvider(_elevenlabs_key())


def _elevenlabs_key() -> str:
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not api_key:
        raise ProviderError(
            "VOICE_PROVIDER is elevenlabs, but ELEVENLABS_API_KEY is missing from .env"
        )
    return api_key
