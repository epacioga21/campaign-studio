"""Locates project files and keeps all output inside output/<slug>/."""

import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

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


def load_environment() -> None:
    """Read settings and keys from .env. Existing variables take priority."""
    load_dotenv(project_root() / ".env")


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


def campaign_file(slug: str, relative_path: str) -> Path:
    """Return a file path in output/<slug>, refusing links that lead outside it."""
    folder = campaign_dir(slug)
    path = folder / relative_path
    if not path.resolve().is_relative_to(folder):
        raise ValueError(f"Path {relative_path!r} is outside the campaign folder")
    return path


def brand_file(relative_path: str) -> Path:
    """Return an existing file in brand/, refusing links that lead outside it."""
    folder = (project_root() / BRAND_FILE).parent.resolve()
    path = (folder / relative_path).resolve()
    if not path.is_relative_to(folder):
        raise ValueError(f"Path {relative_path!r} is outside the brand folder")
    if not path.is_file():
        raise FileNotFoundError(f"Brand file not found: brand/{relative_path}")
    return path


def load_brand() -> Brand:
    """Read and validate the brand file."""
    text = (project_root() / BRAND_FILE).read_text(encoding="utf-8")
    return Brand.model_validate(yaml.safe_load(text))
