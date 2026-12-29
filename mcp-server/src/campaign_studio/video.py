"""Draws video ads with Pillow and encodes them with ffmpeg."""

import re
import shutil
import subprocess
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

from campaign_studio.ad_layouts import CANVASES, AdRenderer, Layer, VideoLayers
from campaign_studio.models import Brand, SunMotion

FPS = 30
CANVAS = CANVASES["tiktok"]
SIZE = (CANVAS.width, CANVAS.height)
ZOOM = 1.12  # The camera moves in by 12 percent.
CARD_START = 4.6  # The end card with the slogan appears here.
CARD_FADE = 0.6
TEXT_EXIT = 0.35  # The headline leaves this long before the end card.
VOICE_DELAY = 0.35  # Seconds between the end card and the voice.
SILENT_VOICE = 2.4  # Time to read the slogan if there is no voiceover.
SUNSET_LEFT = 0.35  # How much of a setting sun is still visible at the end.
ENDING = 1.7  # Time after the voice.
TIMEOUT_SECONDS = 300


class VideoError(RuntimeError):
    """The video could not be made."""


@dataclass(frozen=True)
class Soundtrack:
    """Audio files of a video. Each one is optional."""

    voice: Path | None = None
    music: Path | None = None
    opening: Path | None = None
    closing: Path | None = None


def make_video(
    photo_path: Path,
    headline: str,
    slogan: str,
    footer: str,
    brand: Brand,
    soundtrack: Soundtrack,
    output_path: Path,
    sun: SunMotion = "rising",
) -> float:
    """Write an MP4 file and return its length in seconds."""
    if shutil.which("ffmpeg") is None:
        raise VideoError("ffmpeg was not found; install it with: brew install ffmpeg")
    with Image.open(photo_path) as source:
        photo = ImageOps.fit(
            ImageOps.exif_transpose(source).convert("RGB"),
            (round(SIZE[0] * ZOOM), round(SIZE[1] * ZOOM)),
            Image.Resampling.LANCZOS,
        )
    voice_length = _length(soundtrack.voice) if soundtrack.voice else SILENT_VOICE
    voice_end = CARD_START + VOICE_DELAY + voice_length
    frame_count = round((voice_end + ENDING) * FPS)
    duration = frame_count / FPS
    layers = AdRenderer(brand).video_layers(
        CANVAS, [_camera(photo, 0), _camera(photo, 1)], headline, slogan, footer
    )

    # A finished video replaces the old one only if everything worked.
    temporary = output_path.with_suffix(".part.mp4")
    command = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{SIZE[0]}x{SIZE[1]}", "-r", str(FPS),
        "-i", "pipe:0",
        *_audio_arguments(soundtrack, voice_end, duration),
        "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-t", f"{duration:.3f}", "-movflags", "+faststart", str(temporary),
    ]  # fmt: skip
    try:
        _encode(command, _frames(photo, layers, frame_count, sun))
        temporary.replace(output_path)
    finally:
        temporary.unlink(missing_ok=True)
    return round(duration, 2)


# --- pictures ---


def _frames(
    photo: Image.Image, layers: VideoLayers, count: int, sun: SunMotion
) -> Iterator[bytes]:
    """Draw frames on several threads, a few at a time to save memory."""

    def draw(index: int) -> bytes:
        return _frame(photo, layers, index / FPS, sun).tobytes()

    batch = 16
    with ThreadPoolExecutor(max_workers=4) as pool:
        for start in range(0, count, batch):
            yield from pool.map(draw, range(start, min(start + batch, count)))


def _frame(
    photo: Image.Image, layers: VideoLayers, time: float, sun: SunMotion
) -> Image.Image:
    card = _ease((time - CARD_START) / CARD_FADE)
    if card >= 1:
        return _end_card(layers, time, sun)
    frame = _camera(photo, time / (CARD_START + CARD_FADE)).convert("RGBA")
    frame.alpha_composite(_faded(layers.shade, _ease((time - 0.1) / 0.6)))
    leaving = _ease((CARD_START - time) / TEXT_EXIT)
    _place(frame, layers.footer, _ease((time - 0.3) / 0.6) * leaving, 0)
    for index, line in enumerate(layers.lines):
        shown = _ease((time - 0.3 - index * 0.18) / 0.7)
        _place(frame, line, shown * leaving, round((1 - shown) * 46))
    result = frame.convert("RGB")
    return Image.blend(result, _end_card(layers, time, sun), card) if card > 0 else result


def _camera(photo: Image.Image, progress: float) -> Image.Image:
    """Return the view of a camera that slowly moves towards the photo."""
    scale = ZOOM - (ZOOM - 1) * min(max(progress, 0), 1)
    width, height = SIZE[0] * scale, SIZE[1] * scale
    left, top = (photo.width - width) / 2, (photo.height - height) / 2
    # Fractions of a pixel are kept, which makes the movement smooth.
    box = (
        max(left, 0),
        max(top, 0),
        min(left + width, photo.width),
        min(top + height, photo.height),
    )
    return photo.resize(SIZE, Image.Resampling.BICUBIC, box=box)


def _end_card(layers: VideoLayers, time: float, sun: SunMotion) -> Image.Image:
    """Return the slogan card, with the sun rising from the horizon or setting."""
    card = layers.end_card.copy()
    if layers.sun is None:
        return card
    shown = _ease((time - CARD_START - 0.1) / 1.9)
    if sun == "setting":
        shown = 1 - (1 - SUNSET_LEFT) * _ease((time - CARD_START - 0.3) / 3)
    visible = round(layers.sun.height * shown)
    if visible > 0:
        picture = layers.sun.crop((0, 0, layers.sun.width, visible))
        card.paste(picture, (layers.sun_x, layers.horizon - visible), picture)
    return card


def _place(frame: Image.Image, layer: Layer, opacity: float, drop: int) -> None:
    if opacity > 0:
        frame.alpha_composite(_faded(layer.image, opacity), (layer.x, layer.y + drop))


def _faded(picture: Image.Image, opacity: float) -> Image.Image:
    if opacity >= 1:
        return picture
    result = picture.copy()
    result.putalpha(picture.getchannel("A").point(lambda value: round(value * opacity)))
    return result


def _ease(progress: float) -> float:
    """Start fast and slow down gently, between 0 and 1."""
    return 1 - (1 - min(max(progress, 0), 1)) ** 3


# --- sound ---


def _audio_arguments(soundtrack: Soundtrack, voice_end: float, duration: float) -> list[str]:
    """Return the ffmpeg arguments that mix all sounds at balanced levels."""
    inputs: list[str] = []
    filters: list[str] = []
    mixed: list[str] = []

    def add(path: Path, name: str, peak: float, start: float, extra: str = "") -> None:
        gain = peak - _peak(path)
        number = len(inputs) // 2 + 1  # Input 0 is the picture.
        inputs.extend(["-i", str(path)])
        filters.append(
            f"[{number}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"volume={gain:.1f}dB,adelay={round(start * 1000)}:all=1{extra},"
            f"apad,atrim=0:{duration:.3f}[{name}]"
        )

    if soundtrack.voice:
        add(soundtrack.voice, "voice", -3, CARD_START + VOICE_DELAY)
    if soundtrack.music:
        fade = f",afade=t=out:st={max(duration - 1.4, 0):.3f}:d=1.4"
        add(soundtrack.music, "music", -11, 0, fade)
        if soundtrack.voice:  # The music gets quieter while the voice speaks.
            filters.append("[voice]asplit=2[voice_out][voice_key]")
            filters.append(
                "[music][voice_key]sidechaincompress="
                "threshold=0.03:ratio=6:attack=80:release=500[music_out]"
            )
            mixed += ["[voice_out]", "[music_out]"]
        else:
            mixed.append("[music]")
    elif soundtrack.voice:
        mixed.append("[voice]")
    if soundtrack.opening:
        add(soundtrack.opening, "opening", -9, 0.2)
        mixed.append("[opening]")
    if soundtrack.closing:
        add(soundtrack.closing, "closing", -10, voice_end + 0.15)
        mixed.append("[closing]")

    if not mixed:
        return ["-an"]
    filters.append(
        f"{''.join(mixed)}amix=inputs={len(mixed)}:normalize=0,"
        "loudnorm=I=-15:TP=-1.5:LRA=11,aresample=48000[audio]"
    )
    return [
        *inputs,
        "-filter_complex", ";".join(filters),
        "-map", "0:v", "-map", "[audio]", "-c:a", "aac", "-b:a", "192k",
    ]  # fmt: skip


def _length(path: Path) -> float:
    """Return the length of an audio file in seconds."""
    times = re.findall(r"time=(\d+):(\d+):(\d+\.?\d*)", _analyze(path))
    if not times:
        raise VideoError(f"Could not read the audio file {path.name}")
    hours, minutes, seconds = times[-1]
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def _peak(path: Path) -> float:
    """Return the loudest point of an audio file in decibels."""
    match = re.search(r"max_volume: (-?[\d.]+) dB", _analyze(path))
    if match is None:
        raise VideoError(f"Could not read the audio file {path.name}")
    return float(match[1])


def _analyze(path: Path) -> str:
    result = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    return result.stderr


def _encode(command: list[str], frames: Iterator[bytes]) -> None:
    """Send the frames to ffmpeg."""
    # ffmpeg prints only errors, so its output cannot fill the pipe and block.
    process = subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
    )
    assert process.stdin is not None and process.stderr is not None
    try:
        try:
            for frame in frames:
                process.stdin.write(frame)
            process.stdin.close()
        except BrokenPipeError:
            pass  # ffmpeg stopped early; its message is reported below.
        message = process.stderr.read().decode("utf-8", "replace").strip()
        code = process.wait(timeout=TIMEOUT_SECONDS)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    if code != 0:
        raise VideoError(f"ffmpeg failed: {message[-500:]}")
