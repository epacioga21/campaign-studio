"""Tests for project paths and brand loading."""

from pathlib import Path
from xml.etree import ElementTree

import pytest

from campaign_studio.config import ROOT_ENV_VAR, brand_file, campaign_dir, load_brand, project_root


def test_root_comes_from_environment(project: Path) -> None:
    assert project_root() == project


def test_root_is_auto_detected_and_real_brand_is_valid(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(ROOT_ENV_VAR, raising=False)
    brand = load_brand()
    assert brand.name == "Nordlys Coffee"
    assert brand.max_slogan_words == 7


def test_missing_root_gives_clear_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv(ROOT_ENV_VAR, str(tmp_path / "missing"))
    with pytest.raises(FileNotFoundError, match=ROOT_ENV_VAR):
        project_root()


def test_campaign_dir(project: Path) -> None:
    assert campaign_dir("aurora-blend") == project / "output" / "aurora-blend"


@pytest.mark.parametrize(
    "slug", ["", "..", "../evil", "/tmp", "a/b", "Aurora", "a b", "-a", "a--b", "a\n", "a" * 81]
)
def test_unsafe_slugs_are_rejected(project: Path, slug: str) -> None:
    with pytest.raises(ValueError, match="Invalid slug"):
        campaign_dir(slug)


def test_symlink_out_of_output_is_rejected(project: Path) -> None:
    (project / "output" / "sneaky").symlink_to(project / "brand")
    with pytest.raises(ValueError, match="outside"):
        campaign_dir("sneaky")


def test_real_brand_kit_files_are_usable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(ROOT_ENV_VAR, raising=False)
    brand = load_brand()
    assert brand.logo is not None and brand.fonts is not None
    ElementTree.parse(brand_file(brand.logo))
    assert brand.product is not None
    assert brand_file(brand.product).read_bytes()[:2] == b"\xff\xd8"  # JPEG
    for font in (brand.fonts.headline, brand.fonts.body):
        assert brand_file(font).read_bytes()[:4] == b"\x00\x01\x00\x00"  # TrueType


def test_missing_brand_file_gives_clear_error(project: Path) -> None:
    with pytest.raises(FileNotFoundError, match="brand/logo.svg"):
        brand_file("logo.svg")


def test_brand_file_cannot_leave_brand_folder(project: Path) -> None:
    (project / "secret.txt").write_text("secret", encoding="utf-8")
    (project / "brand" / "logo.svg").symlink_to(project / "secret.txt")
    for path in ("../secret.txt", "logo.svg"):
        with pytest.raises(ValueError, match="outside"):
            brand_file(path)
