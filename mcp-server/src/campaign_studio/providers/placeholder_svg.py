"""Free image provider: draws an SVG card showing the prompt in brand colors."""

import hashlib
import re
import textwrap
from collections.abc import Sequence
from html import escape
from pathlib import Path

from campaign_studio.models import AspectRatio
from campaign_studio.providers.base import ProviderError

SIZES: dict[AspectRatio, tuple[int, int]] = {
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
}
MAX_LINES = 8
LINE_LENGTH = 38
# Control characters that are not allowed in XML, even when escaped.
_INVALID_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


class PlaceholderSvgProvider:
    file_extension: str = ".svg"
    is_paid: bool = False

    def generate(
        self,
        prompt: str,
        colors: Sequence[str],
        output_path: Path,
        aspect_ratio: AspectRatio = "1:1",
        references: Sequence[Path] = (),
    ) -> None:
        if not colors:
            raise ProviderError("At least one brand color is required")
        output_path.write_text(self._render(prompt, colors, aspect_ratio), encoding="utf-8")

    def _render(self, prompt: str, colors: Sequence[str], aspect_ratio: AspectRatio) -> str:
        width, height = SIZES[aspect_ratio]
        background = colors[0]
        accent = colors[1] if len(colors) > 1 else "#FFFFFF"
        foreground = colors[2] if len(colors) > 2 else "#FFFFFF"

        clean = _INVALID_XML.sub("", prompt)
        lines = textwrap.wrap(clean, LINE_LENGTH, max_lines=MAX_LINES, placeholder=" …")
        text = "\n".join(
            f'    <tspan x="90" dy="{0 if index == 0 else 54}">{escape(line)}</tspan>'
            for index, line in enumerate(lines)
        )

        # The prompt decides where the sun sits, so images differ from each
        # other but the same prompt always gives the same picture.
        digest = hashlib.sha256(prompt.encode("utf-8", "replace")).digest()
        sun_x = 250 + digest[0] * 580 // 255
        sun_y = 200 + digest[1] * 160 // 255
        radius = 90 + digest[2] * 60 // 255

        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img">
  <title>{escape(clean)}</title>
  <rect width="{width}" height="{height}" fill="{escape(background)}"/>
  <circle cx="{sun_x}" cy="{sun_y}" r="{radius}" fill="{escape(accent)}"/>
  <text x="90" y="{height - 480}" font-family="Georgia, serif" font-size="42" fill="{escape(foreground)}">
{text}
  </text>
  <text x="90" y="{height - 60}" font-family="sans-serif" font-size="24" fill="{escape(foreground)}" opacity="0.7">Placeholder image</text>
</svg>
"""
