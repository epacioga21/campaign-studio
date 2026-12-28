"""Provider interfaces.

A Protocol describes the methods an object must have. Any class with a matching
method fits, without inheriting from anything here, so a paid API can replace a
v1 provider without changing the tools.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from campaign_studio.models import AspectRatio


class ProviderError(RuntimeError):
    """A provider could not produce its file."""


class RequestRejected(ProviderError):
    """The request was refused before any work started, so nothing was charged."""


class ImageProvider(Protocol):
    file_extension: str
    """Extension of the files it writes, such as ".svg"."""
    is_paid: bool
    """True if each image costs money, so the per-campaign limit applies."""

    def generate(
        self,
        prompt: str,
        colors: Sequence[str],
        output_path: Path,
        aspect_ratio: AspectRatio = "1:1",
        references: Sequence[Path] = (),
    ) -> None:
        """Create an image for `prompt` at `output_path`, or raise ProviderError.

        `references` are pictures to stay consistent with, such as the product.
        """
        ...


class VoiceProvider(Protocol):
    file_extension: str
    """Extension of the files it writes, such as ".m4a"."""
    default_voice: str
    """The voice used when none is requested."""

    def synthesize(self, text: str, voice: str, output_path: Path) -> None:
        """Speak `text` into `output_path`, or raise ProviderError."""
        ...


class SoundProvider(Protocol):
    file_extension: str
    """Extension of the files it writes, such as ".mp3"."""

    def compose_music(self, prompt: str, duration_seconds: float, output_path: Path) -> None:
        """Create instrumental music at `output_path`, or raise ProviderError."""
        ...

    def create_effect(self, prompt: str, duration_seconds: float, output_path: Path) -> None:
        """Create a sound effect at `output_path`, or raise ProviderError."""
        ...
