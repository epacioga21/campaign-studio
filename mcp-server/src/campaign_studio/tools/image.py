"""Creates one campaign image using an image provider."""

from collections.abc import Sequence

from campaign_studio.config import campaign_dir
from campaign_studio.models import ImageConcept
from campaign_studio.providers.base import ImageProvider

IMAGES_FOLDER = "images"


def generate_image(
    slug: str, image_id: str, prompt: str, colors: Sequence[str], provider: ImageProvider
) -> ImageConcept:
    """Write output/<slug>/images/<image_id> and return its campaign.json entry."""
    # Building the model first validates image_id before it is used in a path.
    concept = ImageConcept(image_id=image_id, prompt=prompt)
    folder = campaign_dir(slug)
    relative_path = f"{IMAGES_FOLDER}/{concept.image_id}{provider.file_extension}"
    output_path = folder / relative_path
    if not output_path.resolve().is_relative_to(folder):
        raise ValueError(f"Image path {relative_path!r} is outside the campaign folder")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    provider.generate(concept.prompt, colors, output_path)
    return concept.model_copy(update={"path": relative_path})
