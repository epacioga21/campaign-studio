"""Provider interfaces.

A Protocol describes the methods an object must have. Any class with a matching
method fits, without inheriting from anything here, so a paid API can replace a
v1 provider without changing the tools.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol


class ProviderError(RuntimeError):
    """A provider could not produce its file."""


class ImageProvider(Protocol):
    file_extension: str
    """Extension of the files it writes, such as ".svg"."""

    def generate(self, prompt: str, colors: Sequence[str], output_path: Path) -> None:
        """Create an image for `prompt` at `output_path`, or raise ProviderError."""
        ...


class VoiceProvider(Protocol):
    file_extension: str
    """Extension of the files it writes, such as ".m4a"."""

    def synthesize(self, text: str, voice: str | None, output_path: Path) -> None:
        """Speak `text` into `output_path`, or raise ProviderError."""
        ...
