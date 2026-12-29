"""Builds a single-file HTML preview from campaign.json.

Images, audio and videos are embedded in the page, so preview.html can be moved or sent
on its own. All campaign text is escaped before it goes into the HTML.
"""

import base64
from html import escape
from pathlib import Path

from campaign_studio.ad_layouts import contrast_ratio
from campaign_studio.config import brand_file, campaign_file
from campaign_studio.models import (
    Ad,
    Brand,
    Campaign,
    ImageConcept,
    PreviewResult,
    SocialPost,
    Video,
)

CAMPAIGN_FILE = "campaign.json"
PREVIEW_FILE = "preview.html"

IMAGE_TYPES = {
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}
AUDIO_TYPES = {".m4a": "audio/mp4", ".mp3": "audio/mpeg", ".wav": "audio/wav"}
VIDEO_TYPES = {".mp4": "video/mp4"}
PLATFORM_NAMES = {"instagram": "Instagram", "tiktok": "TikTok", "linkedin": "LinkedIn"}

STYLE = """
* { box-sizing: border-box; }
body { margin: 0; background: var(--paper); color: var(--ink);
  font: 17px/1.55 Body, system-ui, sans-serif; }
header { background: var(--ink); color: var(--paper); }
header > div, main { max-width: 1080px; margin: 0 auto; padding: 56px 24px; }
h1 { margin: 0 0 40px; font-size: 1rem; font-weight: 600; }
h2 { margin: 0 0 20px; font: 600 1.5rem/1.2 Headline, Georgia, serif; }
.main-slogan { margin: 0; max-width: 16ch; color: var(--accent); text-wrap: balance;
  font: 400 clamp(2.4rem, 7vw, 4.6rem)/1.05 Headline, Georgia, serif; }
.slogans { margin: 32px 0 0; padding: 0; list-style: none; font: 1.2rem/1.6 Headline, Georgia, serif; }
audio { display: block; width: 100%; max-width: 420px; margin-top: 36px; }
section + section { margin-top: 56px; }
.grid { display: grid; grid-auto-flow: dense; gap: 48px 28px; align-items: start;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 290px), 1fr)); }
@media (min-width: 690px) { .wide { grid-column: span 2; } }
article { overflow-wrap: anywhere; }
img { display: block; width: 100%; aspect-ratio: 1; object-fit: cover; border-radius: 6px; }
img.ad { aspect-ratio: auto; height: auto; }
video { display: block; width: 100%; aspect-ratio: 9 / 16; object-fit: cover; border-radius: 6px; background: var(--ink); }
h3 { margin: 16px 0 4px; font-size: 1rem; }
article p { margin: 0; white-space: pre-line; }
.tags { margin-top: 8px; opacity: .75; }
.missing { padding: 16px; border: 1px dashed currentColor; border-radius: 6px; }
header .missing { margin-top: 36px; }
"""


def build_preview(slug: str, brand: Brand) -> PreviewResult:
    """Validate campaign.json and write output/<slug>/preview.html."""
    source = campaign_file(slug, CAMPAIGN_FILE)
    if not source.is_file():
        raise FileNotFoundError(f"output/{slug}/{CAMPAIGN_FILE} does not exist; create it first")
    campaign = Campaign.model_validate_json(source.read_text(encoding="utf-8"))
    if campaign.slug != slug:
        raise ValueError(f"{CAMPAIGN_FILE} has slug {campaign.slug!r}, but its folder is {slug!r}")

    warnings: list[str] = []
    html = _render_page(campaign, brand, warnings)
    campaign_file(slug, PREVIEW_FILE).write_text(html, encoding="utf-8")
    return PreviewResult(path=f"output/{slug}/{PREVIEW_FILE}", warnings=warnings)


def _render_page(campaign: Campaign, brand: Brand, warnings: list[str]) -> str:
    images = {image.image_id: image for image in campaign.images}
    ads = {ad.image_id: ad for ad in campaign.ads}
    posts: list[str] = []
    for number, post in enumerate(campaign.posts, start=1):
        image_id = f"post-{number}"
        image = images.pop(image_id, None)
        ad = ads.pop(image_id, None)
        if image is None and ad is None:
            warnings.append(f"Post {number} has no image with image_id '{image_id}'")
        posts.append(_render_post(campaign.slug, post, image, ad, warnings))

    for ad in ads.values():
        warnings.append(f"Ad '{ad.image_id}' belongs to no post, so it is not shown")

    # Images that belong to no post still appear, in a section of their own.
    extra = "\n".join(
        f"<article>{_render_image(campaign.slug, image, warnings)}</article>"
        for image in images.values()
    )
    extra_section = (
        f'<section><h2>More images</h2><div class="grid">{extra}</div></section>' if extra else ""
    )

    covers = {ad.image_id: ad.path for ad in campaign.ads}
    videos = "\n".join(
        _render_video(campaign.slug, video, covers.get(video.image_id), warnings)
        for video in campaign.videos
    )
    video_section = (
        f'<section><h2>Videos</h2><div class="grid">{videos}</div></section>' if videos else ""
    )

    main_slogan, *other_slogans = campaign.slogans
    slogan_items = "".join(f"<li>{escape(slogan.text)}</li>" for slogan in other_slogans)
    slogans = f'<ul class="slogans">{slogan_items}</ul>' if slogan_items else ""

    ink = brand.colors[0]
    accent = brand.colors[1] if len(brand.colors) > 1 else "#FFFFFF"
    paper = brand.colors[2] if len(brand.colors) > 2 else "#FFFFFF"
    if contrast_ratio(accent, ink) < 3:
        accent = paper  # The large slogan would be hard to read.
    newline = "\n"
    return f"""<!DOCTYPE html>
<html lang="{brand.language}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; media-src data:; font-src data:; style-src 'unsafe-inline'">
<title>{escape(campaign.title)} – {escape(brand.name)}</title>
<style>:root {{ --ink: {ink}; --accent: {accent}; --paper: {paper}; }}{_font_faces(brand)}{STYLE}</style>
</head>
<body>
<header><div>
<h1>{escape(brand.name)}: {escape(campaign.title)}</h1>
<p class="main-slogan">{escape(main_slogan.text)}</p>
{slogans}
{_render_voiceover(campaign, warnings)}
</div></header>
<main>
{video_section}
<section><h2>Posts</h2><div class="grid">
{newline.join(posts)}
</div></section>
{extra_section}
</main>
</body>
</html>
"""


def _font_faces(brand: Brand) -> str:
    """Embed the brand fonts, so the page looks the same on any computer."""
    if brand.fonts is None:
        return ""
    faces = ""
    for name, font in (("Headline", brand.fonts.headline), ("Body", brand.fonts.body)):
        data = base64.b64encode(brand_file(font).read_bytes()).decode("ascii")
        faces += (
            f"@font-face {{ font-family: {name}; font-weight: 300 900; "
            f"src: url(data:font/ttf;base64,{data}); }}\n"
        )
    return faces


def _render_post(
    slug: str,
    post: SocialPost,
    image: ImageConcept | None,
    ad: Ad | None,
    warnings: list[str],
) -> str:
    picture = _render_ad(slug, ad, image, warnings) if ad else None
    if picture is None:
        picture = _render_image(slug, image, warnings) if image else ""
    tags = " ".join(f"#{escape(tag.lstrip('#'))}" for tag in post.hashtags)
    tag_line = f'<p class="tags">{tags}</p>' if tags else ""
    platform = PLATFORM_NAMES[post.platform]
    wide = ' class="wide"' if ad and ad.platform == "linkedin" else ""
    return (
        f"<article{wide}>{picture}<h3>{platform}</h3>"
        f"<p>{escape(post.text)}</p>{tag_line}</article>"
    )


def _render_ad(
    slug: str, ad: Ad, image: ImageConcept | None, warnings: list[str]
) -> str | None:
    """Return the finished ad, or None to fall back to its photo."""
    source = _embed(slug, ad.path, IMAGE_TYPES)
    if source is None:
        warnings.append(f"Ad file missing or unsupported: {ad.image_id}")
        return None
    description = f"{ad.headline} {image.prompt}" if image else ad.headline
    return f'<img class="ad" src="{source}" alt="{escape(description)}">'


def _render_image(slug: str, image: ImageConcept, warnings: list[str]) -> str:
    source = _embed(slug, image.path, IMAGE_TYPES)
    if source is None:
        warnings.append(f"Image file missing or unsupported: {image.image_id}")
        return f'<p class="missing">Image not available: {escape(image.image_id)}</p>'
    return f'<img src="{source}" alt="{escape(image.prompt)}">'


def _render_video(slug: str, video: Video, cover: str | None, warnings: list[str]) -> str:
    """Return a video player that shows the finished ad until it is played."""
    source = _embed(slug, video.path, VIDEO_TYPES)
    title = escape(video.headline)
    if source is None:
        warnings.append(f"Video file missing or unsupported: {video.image_id}")
        player = f'<p class="missing">Video not available: {escape(video.image_id)}</p>'
    else:
        picture = _embed(slug, cover, IMAGE_TYPES)
        poster = f'poster="{picture}" ' if picture else ""
        player = (
            f'<video controls playsinline preload="metadata" src="{source}" '
            f'{poster}aria-label="{title}"></video>'
        )
    return f"<article>{player}<h3>{title}</h3></article>"


def _render_voiceover(campaign: Campaign, warnings: list[str]) -> str:
    if campaign.voiceover is None:
        warnings.append("The campaign has no voiceover")
        return ""
    source = _embed(campaign.slug, campaign.voiceover.path, AUDIO_TYPES)
    if source is None:
        warnings.append("Voiceover file missing or unsupported")
        return '<p class="missing">Voiceover not available</p>'
    return f'<audio controls src="{source}" aria-label="Voiceover"></audio>'


def _embed(slug: str, relative_path: str | None, types: dict[str, str]) -> str | None:
    """Return the file as a data: URL, or None if it cannot be shown."""
    if relative_path is None:
        return None
    media_type = types.get(Path(relative_path).suffix.lower())
    path = campaign_file(slug, relative_path)
    if media_type is None or not path.is_file():
        return None
    return f"data:{media_type};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"
