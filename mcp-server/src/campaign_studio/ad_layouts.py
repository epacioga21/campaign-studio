"""Draws finished ads with Pillow: photo, headline, logo and brand colors."""

import re
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

from campaign_studio.config import brand_file
from campaign_studio.models import (
    AdTemplate,
    Brand,
    PanelColor,
    PhotoFocus,
    Platform,
    TextPosition,
)

Box = tuple[int, int, int, int]
RGB = tuple[int, int, int]

MIN_CONTRAST = 4.5  # WCAG level AA for normal text


@dataclass(frozen=True)
class Canvas:
    """Size of an ad, and the margins that keep content clear of the app's buttons."""

    width: int
    height: int
    left: int
    top: int
    right: int
    bottom: int


CANVASES: dict[Platform, Canvas] = {
    "instagram": Canvas(1080, 1350, 80, 84, 80, 84),
    "tiktok": Canvas(1080, 1920, 80, 190, 150, 400),
    "linkedin": Canvas(1200, 627, 60, 56, 60, 56),
}
FOCUS_POINTS: dict[PhotoFocus, tuple[float, float]] = {
    "center": (0.5, 0.5),
    "top": (0.5, 0.0),
    "bottom": (0.5, 1.0),
    "left": (0.0, 0.5),
    "right": (1.0, 0.5),
}


class LayoutError(ValueError):
    """The ad cannot be drawn with this content."""


@dataclass(frozen=True)
class Layer:
    """A transparent picture and where it goes on the ad."""

    image: Image.Image
    x: int
    y: int


@dataclass(frozen=True)
class VideoLayers:
    """The parts of a video that move separately."""

    shade: Image.Image
    footer: Layer
    lines: list[Layer]
    end_card: Image.Image
    sun: Image.Image | None  # None if the brand has no sun
    sun_x: int
    horizon: int


class AdRenderer:
    """Draws ads for one brand."""

    def __init__(self, brand: Brand) -> None:
        if brand.fonts is None or brand.logo_light is None or brand.logo_dark is None:
            raise LayoutError("The brand file needs fonts, logo_light and logo_dark to draw ads")
        if len(brand.colors) < 3:
            raise LayoutError("The brand file needs 3 colors to draw ads: dark, accent, light")
        self._headline_font = brand_file(brand.fonts.headline)
        self._body_font = brand_file(brand.fonts.body)
        self._logo_light = Image.open(brand_file(brand.logo_light)).convert("RGBA")
        self._logo_dark = Image.open(brand_file(brand.logo_dark)).convert("RGBA")
        self._ink, self._accent, self._paper = (_rgb(color) for color in brand.colors[:3])
        if _luminance(self._ink) > _luminance(self._paper):
            raise LayoutError("The first brand color must be the dark one, the third the light one")
        if _contrast(_luminance(self._ink), _luminance(self._paper)) < MIN_CONTRAST:
            raise LayoutError("The dark and light brand colors are too similar to read text")
        self._has_sun = brand.motif == "sun"

    def render(
        self,
        output_path: Path,
        platform: Platform,
        template: AdTemplate,
        headline: str,
        photo_path: Path | None = None,
        footer: str | None = None,
        color: PanelColor = "dark",
        text_position: TextPosition = "top",
        focus: PhotoFocus = "center",
    ) -> None:
        canvas = CANVASES[platform]
        if template == "type-only":
            image = self._type_only(canvas, headline, footer, color)
        else:
            if photo_path is None:
                raise LayoutError(f"The {template} design needs a photo")
            with Image.open(photo_path) as source:
                photo = ImageOps.exif_transpose(source).convert("RGB")
            if template == "split":
                image = self._split(canvas, photo, headline, footer, color, focus)
            else:
                image = self._full_photo(canvas, photo, headline, footer, text_position, focus)
        image.save(output_path, "JPEG", quality=92, subsampling=0)

    def video_layers(
        self, canvas: Canvas, frames: list[Image.Image], headline: str, slogan: str, footer: str
    ) -> VideoLayers:
        """Draw the text and end card of a video.

        `frames` are the first and last pictures of the camera move. Text must be
        readable on all of them.
        """
        lightest = darkest = frames[0]
        for frame in frames[1:]:
            lightest = ImageChops.lighter(lightest, frame)
            darkest = ImageChops.darker(darkest, frame)
        inner = canvas.width - canvas.left - canvas.right
        font, lines = self._fit(headline, inner, int(canvas.height * 0.27), canvas.width // 9)
        text_bottom = canvas.top + _text_height(font, lines)
        logo_width = self._logo_width(canvas)
        logo_height = self._logo_height(logo_width)
        logo_y = canvas.height - canvas.bottom - logo_height
        headline_box = (canvas.left, canvas.top, canvas.left + inner, text_bottom)
        footer_box = (canvas.left, logo_y, canvas.left + inner, logo_y + logo_height)

        # Each text gets its own color, so a bright photo is not darkened needlessly.
        mask = Image.new("L", (canvas.width, canvas.height))
        colors: list[RGB] = []
        areas: list[tuple[Box, TextPosition]] = [(headline_box, "top"), (footer_box, "bottom")]
        for box, edge in areas:
            if self._readable_color(darkest, box) == self._ink:
                colors.append(self._ink)
                continue
            colors.append(self._paper)
            if self._readable_color(lightest, box) != self._paper:
                mask = ImageChops.lighter(mask, self._shade_mask(lightest, box, edge))
        color, footer_color = colors
        shade = Image.new("RGBA", mask.size, (*self._ink, 255))
        shade.putalpha(mask)

        line_layers: list[Layer] = []
        for index, line in enumerate(lines):
            # The background has the text color, so soft edges get no dark outline.
            picture = Image.new("RGBA", (inner, _text_height(font, [line])), (*color, 0))
            self._draw_lines(picture, (0, 0), font, [line], color)
            line_layers.append(
                Layer(picture, canvas.left, canvas.top + index * _line_height(font))
            )
        footer_picture = Image.new("RGBA", (inner, logo_height), (*footer_color, 0))
        self._draw_footer(footer_picture, 0, 0, inner, logo_width, footer, footer_color)

        radius, center_x, horizon = self._sun(canvas)
        sun = Image.new("RGBA", (radius * 2, radius * 2), (*self._accent, 0))
        _paste_circle(sun, (radius, radius), radius, (*self._accent, 255))
        return VideoLayers(
            shade=shade,
            footer=Layer(footer_picture, canvas.left, logo_y),
            lines=line_layers,
            end_card=self._type_only(canvas, slogan, footer, "dark", draw_sun=False),
            sun=sun.crop((0, 0, radius * 2, radius)) if self._has_sun else None,
            sun_x=center_x - radius,
            horizon=horizon,
        )

    # --- designs ---

    def _full_photo(
        self,
        canvas: Canvas,
        photo: Image.Image,
        headline: str,
        footer: str | None,
        position: TextPosition,
        focus: PhotoFocus,
    ) -> Image.Image:
        image = _cover(photo, (canvas.width, canvas.height), focus)
        landscape = canvas.width > canvas.height
        inner = canvas.width - canvas.left - canvas.right
        text_width = int(inner * 0.52) if landscape else inner
        text_height = int(canvas.height * (0.5 if landscape else 0.27))
        font, lines = self._fit(headline, text_width, text_height, canvas.width // 9)
        height = _text_height(font, lines)

        logo_width = self._logo_width(canvas)
        logo_height = self._logo_height(logo_width)
        far_edge = canvas.height - canvas.bottom
        if position == "top":
            text_y, logo_y = canvas.top, far_edge - logo_height
        else:
            text_y, logo_y = far_edge - height, canvas.top

        text_box = (canvas.left, text_y, canvas.left + text_width, text_y + height)
        text_color = self._readable_color(image, text_box)
        if text_color is None:
            image = self._shade(image, text_box, position)
            text_color = self._paper
        self._draw_lines(image, (canvas.left, text_y), font, lines, text_color)

        footer_box = (canvas.left, logo_y, canvas.width - canvas.right, logo_y + logo_height)
        footer_color = self._readable_color(image, footer_box)
        if footer_color is None:
            image = self._shade(image, footer_box, "bottom" if position == "top" else "top")
            footer_color = self._paper
        self._draw_footer(image, canvas.left, logo_y, inner, logo_width, footer, footer_color)
        return image

    def _split(
        self,
        canvas: Canvas,
        photo: Image.Image,
        headline: str,
        footer: str | None,
        color: PanelColor,
        focus: PhotoFocus,
    ) -> Image.Image:
        background, text_color = self._panel(color)
        image = Image.new("RGB", (canvas.width, canvas.height), background)
        logo_width = self._logo_width(canvas)
        logo_height = self._logo_height(logo_width)
        logo_y = canvas.height - canvas.bottom - logo_height

        if canvas.width > canvas.height:
            photo_x = canvas.width // 2
            image.paste(_cover(photo, (canvas.width - photo_x, canvas.height), focus), (photo_x, 0))
            text_y = canvas.top
            inner = photo_x - canvas.left - canvas.right
        else:
            # TikTok needs a shorter photo, since its buttons cover the bottom.
            tall = canvas.height > canvas.width * 1.5
            photo_height = int(canvas.height * (0.53 if tall else 0.64))
            image.paste(_cover(photo, (canvas.width, photo_height), focus), (0, 0))
            text_y = photo_height + 52
            inner = canvas.width - canvas.left - canvas.right

        room = logo_y - 40 - text_y
        font, lines = self._fit(headline, inner, room, canvas.width // 11)
        self._draw_lines(image, (canvas.left, text_y), font, lines, text_color)
        self._draw_footer(
            image, canvas.left, logo_y, inner, logo_width, footer, text_color, color == "accent"
        )
        return image

    def _type_only(
        self,
        canvas: Canvas,
        headline: str,
        footer: str | None,
        color: PanelColor,
        draw_sun: bool = True,
    ) -> Image.Image:
        background, text_color = self._panel(color)
        image = Image.new("RGB", (canvas.width, canvas.height), background)
        landscape = canvas.width > canvas.height
        inner = canvas.width - canvas.left - canvas.right

        # A large sun rises from the bottom edge, like the one in the logo.
        sun = self._paper if color == "accent" else self._accent
        radius, center_x, center_y = self._sun(canvas)
        if self._has_sun and draw_sun:
            _paste_circle(image, (center_x, center_y), radius, sun)
        if not landscape:
            ImageDraw.Draw(image).rectangle(
                (0, center_y, canvas.width, canvas.height), fill=background
            )

        logo_width = self._logo_width(canvas)
        logo_height = self._logo_height(logo_width)
        if landscape:
            logo_y, text_y = canvas.height - canvas.bottom - logo_height, canvas.top
            room = logo_y - 40 - text_y
            text_width = inner
            if self._has_sun:
                # Stop where the sun's edge is, level with the lowest line of text.
                rise = center_y - (text_y + room)
                sun_edge = center_x - int((radius**2 - rise**2) ** 0.5)
                text_width = sun_edge - 24 - canvas.left
                footer = None  # It would run into the sun.
        else:
            logo_y, text_y = canvas.top, canvas.top + logo_height + 72
            text_width = inner
            bottom = center_y - radius - 60 if self._has_sun else canvas.height - canvas.bottom
            room = bottom - text_y
        font, lines = self._fit(headline, text_width, room, canvas.width // 7)
        self._draw_lines(image, (canvas.left, text_y), font, lines, text_color)
        self._draw_footer(
            image, canvas.left, logo_y, inner, logo_width, footer, text_color, color == "accent"
        )
        return image

    # --- parts ---

    def _sun(self, canvas: Canvas) -> tuple[int, int, int]:
        """Return the radius and center of the large sun."""
        if canvas.width > canvas.height:
            radius = int(canvas.height * 0.62)
            return radius, canvas.width - int(radius * 0.45), canvas.height
        radius = int(canvas.width * 0.46)
        return radius, canvas.width // 2, canvas.height - int(canvas.bottom * 0.55)

    def _panel(self, color: PanelColor) -> tuple[RGB, RGB]:
        """Return the background and text colors of a panel."""
        accent = _luminance(self._accent)
        on_accent = max(
            (self._ink, self._paper), key=lambda text: _contrast(_luminance(text), accent)
        )
        return {
            "dark": (self._ink, self._paper),
            "light": (self._paper, self._ink),
            "accent": (self._accent, on_accent),
        }[color]

    def _fit(
        self, text: str, width: int, height: int, largest: int
    ) -> tuple[ImageFont.FreeTypeFont, list[str]]:
        """Find the largest headline size that fits, with lines of similar length."""
        smallest = max(largest // 3, 30)
        for size in range(largest, smallest - 1, -2):
            font = _load_font(self._headline_font, size, weight=560)
            lines = _wrap(font, text, width)
            if lines is None or len(lines) > 5 or _text_height(font, lines) > height:
                continue
            by_sentence = _wrap_sentences(font, text, width)
            if by_sentence is not None and len(by_sentence) == len(lines):
                return font, by_sentence
            return font, _balance(font, text, width, lines)
        raise LayoutError(f"The headline is too long for this ad: {text!r}")

    def _draw_lines(
        self,
        image: Image.Image,
        position: tuple[int, int],
        font: ImageFont.FreeTypeFont,
        lines: list[str],
        color: RGB,
    ) -> None:
        draw = ImageDraw.Draw(image)
        ascent, _ = font.getmetrics()
        x, y = position
        for index, line in enumerate(lines):
            baseline = y + int(ascent * 0.92) + index * _line_height(font)
            draw.text((x, baseline), line, font=font, fill=color, anchor="ls")

    def _draw_footer(
        self,
        image: Image.Image,
        x: int,
        y: int,
        width: int,
        logo_width: int,
        text: str | None,
        color: RGB,
        one_color_logo: bool = False,
    ) -> None:
        """Draw the logo on the left and a short line of text on the right."""
        source = self._logo_light if color == self._paper else self._logo_dark
        logo_height = self._logo_height(logo_width)
        logo = source.resize((logo_width, logo_height), Image.Resampling.LANCZOS)
        if one_color_logo:  # Accent-colored parts would vanish on an accent panel.
            solid = Image.new("RGBA", logo.size, (*color, 255))
            solid.putalpha(logo.getchannel("A"))
            logo = solid
        image.paste(logo, (x, y), logo)
        if text:
            font = _load_font(self._body_font, max(logo_height // 2, 22), weight=600)
            if logo_width + 40 + font.getlength(text) > width:
                raise LayoutError(f"The footer is too long for this ad: {text!r}")
            middle = y + logo_height // 2
            ImageDraw.Draw(image).text((x + width, middle), text, font=font, fill=color, anchor="rm")

    def _logo_width(self, canvas: Canvas) -> int:
        return int(min(canvas.width, canvas.height) * 0.24)

    def _logo_height(self, width: int) -> int:
        return round(width * self._logo_light.height / self._logo_light.width)

    # --- readability ---

    def _readable_color(self, image: Image.Image, box: Box) -> RGB | None:
        """Return a text color that is readable on every part of `box`, if any."""
        darkest, lightest = _luminance_range(image, box)
        if _contrast(_luminance(self._ink), darkest) >= MIN_CONTRAST:
            return self._ink
        if _contrast(_luminance(self._paper), lightest) >= MIN_CONTRAST:
            return self._paper
        return None

    def _shade(self, image: Image.Image, box: Box, edge: TextPosition) -> Image.Image:
        """Darken one edge of the photo just enough for light text."""
        overlay = Image.new("RGB", image.size, self._ink)
        return Image.composite(overlay, image, self._shade_mask(image, box, edge))

    def _shade_mask(self, image: Image.Image, box: Box, edge: TextPosition) -> Image.Image:
        """Find the lightest shadow that makes light text readable in `box`."""
        width, height = image.size
        solid_until = box[3] if edge == "top" else height - box[1]
        fade = int(height * 0.22)
        overlay = Image.new("RGB", image.size, self._ink)
        for strength in range(110, 256, 12):
            column = Image.new("L", (1, height))
            for distance in range(height):
                past = max(distance - solid_until, 0) / fade
                alpha = int(strength * max(1 - past, 0) ** 1.6)
                column.putpixel((0, distance if edge == "top" else height - 1 - distance), alpha)
            mask = column.resize(image.size)
            shaded = Image.composite(overlay, image, mask)
            _, lightest = _luminance_range(shaded, box)
            if _contrast(_luminance(self._paper), lightest) >= MIN_CONTRAST:
                return mask
        return mask


# --- helpers ---


def contrast_ratio(first: str, second: str) -> float:
    """Return the WCAG contrast of two hex colors, from 1 to 21."""
    return _contrast(_luminance(_rgb(first)), _luminance(_rgb(second)))


def _rgb(color: str) -> RGB:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def _cover(photo: Image.Image, size: tuple[int, int], focus: PhotoFocus) -> Image.Image:
    """Resize and crop the photo so that it fills `size` without stretching."""
    return ImageOps.fit(photo, size, Image.Resampling.LANCZOS, centering=FOCUS_POINTS[focus])


def _paste_circle(
    image: Image.Image,
    center: tuple[int, int],
    radius: int,
    color: RGB | tuple[int, int, int, int],
) -> None:
    """Draw a circle with smooth edges."""
    scale = 4
    mask = Image.new("L", (radius * 2 * scale, radius * 2 * scale))
    ImageDraw.Draw(mask).ellipse((0, 0, mask.width - 1, mask.height - 1), fill=255)
    mask = mask.resize((radius * 2, radius * 2), Image.Resampling.LANCZOS)
    image.paste(color, (center[0] - radius, center[1] - radius), mask)


def _load_font(path: Path, size: int, weight: int) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(path), size)
    try:
        axes = font.get_variation_axes()
    except OSError:
        return font  # A normal font with a single weight.
    values: list[float] = []
    for axis in axes:
        name = axis["name"]
        label = name.decode("ascii", "replace") if isinstance(name, bytes) else str(name)
        if label == "Weight":
            values.append(min(max(weight, axis["minimum"]), axis["maximum"]))
        elif label == "Optical Size":
            values.append(min(max(size, axis["minimum"]), axis["maximum"]))
        else:
            values.append(axis["default"])
    font.set_variation_by_axes(values)
    return font


def _line_height(font: ImageFont.FreeTypeFont) -> int:
    return int(font.size * 1.08)


def _text_height(font: ImageFont.FreeTypeFont, lines: list[str]) -> int:
    ascent, descent = font.getmetrics()
    return int(ascent * 0.92) + descent + (len(lines) - 1) * _line_height(font)


def _wrap(font: ImageFont.FreeTypeFont, text: str, width: int) -> list[str] | None:
    """Break text into lines, or return None if one word is too wide."""
    lines: list[str] = []
    for word in text.split():
        if font.getlength(word) > width:
            return None
        if lines and font.getlength(f"{lines[-1]} {word}") <= width:
            lines[-1] = f"{lines[-1]} {word}"
        else:
            lines.append(word)
    return lines


def _wrap_sentences(font: ImageFont.FreeTypeFont, text: str, width: int) -> list[str] | None:
    """Start each sentence on a new line, or return None if that is not possible."""
    lines: list[str] = []
    for sentence in re.split(r"(?<=[.!?…])\s+", text.strip()):
        wrapped = _wrap(font, sentence, width)
        if wrapped is None:
            return None
        lines += _balance(font, sentence, width, wrapped)
    return lines


def _balance(
    font: ImageFont.FreeTypeFont, text: str, width: int, lines: list[str]
) -> list[str]:
    """Narrow the text while it keeps the same number of lines."""
    best = lines
    for narrower in range(width, width // 3, -10):
        candidate = _wrap(font, text, narrower)
        if candidate is None or len(candidate) != len(lines):
            break
        best = candidate
    return best


def _luminance(color: RGB) -> float:
    """Relative luminance as defined by WCAG."""
    channels = [value / 255 for value in color]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(first: float, second: float) -> float:
    lighter, darker = max(first, second), min(first, second)
    return (lighter + 0.05) / (darker + 0.05)


def _luminance_range(image: Image.Image, box: Box) -> tuple[float, float]:
    """Return the darkest and lightest areas in `box`, ignoring single pixels."""
    small = image.crop(box).resize((24, 12), Image.Resampling.BOX).convert("RGB")
    raw = small.tobytes()
    values = [
        _luminance((raw[index], raw[index + 1], raw[index + 2])) for index in range(0, len(raw), 3)
    ]
    return min(values), max(values)
