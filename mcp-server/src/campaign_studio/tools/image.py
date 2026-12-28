"""Creates one campaign image using an image provider."""

from collections.abc import Sequence
from pathlib import Path

from campaign_studio.config import campaign_file
from campaign_studio.models import AspectRatio, ImageConcept
from campaign_studio.providers.base import ImageProvider, RequestRejected
from campaign_studio.usage import release_paid_image, reserve_paid_image

IMAGES_FOLDER = "images"


def generate_image(
    slug: str,
    image_id: str,
    prompt: str,
    colors: Sequence[str],
    provider: ImageProvider,
    aspect_ratio: AspectRatio = "1:1",
    references: Sequence[Path] = (),
) -> ImageConcept:
    """Write output/<slug>/images/<image_id> and return its campaign.json entry."""
    # Building the model first validates image_id before it is used in a path.
    concept = ImageConcept(image_id=image_id, prompt=prompt)
    relative_path = f"{IMAGES_FOLDER}/{concept.image_id}{provider.file_extension}"
    output_path = campaign_file(slug, relative_path)

    if provider.is_paid:
        reserve_paid_image(slug)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        provider.generate(concept.prompt, colors, output_path, aspect_ratio, references)
    except RequestRejected:
        if provider.is_paid:
            release_paid_image(slug)
        raise
    return concept.model_copy(update={"path": relative_path})
