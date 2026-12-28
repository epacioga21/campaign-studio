"""Locates project files and keeps all output inside output/<slug>/."""

import os
from pathlib import Path

import yaml

from campaign_studio.models import Brand, is_valid_slug

ROOT_ENV_VAR = "CAMPAIGN_STUDIO_ROOT"
BRAND_FILE = Path("brand") / "nordlys.yaml"


def project_root() -> Path:
    """Return the project folder: the env variable if set, else auto-detected."""
    configured = os.environ.get(ROOT_ENV_VAR)
    if configured:
        root = Path(configured).expanduser().resolve()
        if not root.is_dir():
            raise FileNotFoundError(f"{ROOT_ENV_VAR} is not a folder: {root}")
        return root
    for parent in Path(__file__).resolve().parents:
        if (parent / BRAND_FILE).is_file():
            return parent
    raise FileNotFoundError(f"Project root not found; set {ROOT_ENV_VAR}")


def campaign_dir(slug: str) -> Path:
    """Return output/<slug>, refusing anything that would leave output/."""
    if not is_valid_slug(slug):
        raise ValueError(
            f"Invalid slug {slug!r}: use lowercase letters, digits and single hyphens"
        )
    output = (project_root() / "output").resolve()
    folder = (output / slug).resolve()
    if folder.parent != output:
        raise ValueError(f"Campaign folder {slug!r} is outside output/")
    return folder


def load_brand() -> Brand:
    """Read and validate the brand file."""
    text = (project_root() / BRAND_FILE).read_text(encoding="utf-8")
    return Brand.model_validate(yaml.safe_load(text))
