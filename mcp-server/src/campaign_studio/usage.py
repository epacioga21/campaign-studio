"""Limits how many paid images and sounds one campaign can request."""

import os
import threading
from dataclasses import dataclass

from campaign_studio.config import campaign_file
from campaign_studio.providers.base import RequestRejected


@dataclass(frozen=True)
class PaidItem:
    """Something that costs money, with its own limit and counter file."""

    name: str
    limit_variable: str
    default_limit: int
    usage_file: str


PAID_IMAGES = PaidItem("images", "MAX_PAID_IMAGES_PER_CAMPAIGN", 20, "paid_images.txt")
PAID_SOUNDS = PaidItem("sounds", "MAX_PAID_SOUNDS_PER_CAMPAIGN", 10, "paid_sounds.txt")
_lock = threading.Lock()


def reserve(slug: str, item: PaidItem) -> None:
    """Count one paid item before requesting it, or refuse if at the limit."""
    limit = _limit(item)
    with _lock:
        used = _read(slug, item)
        if used >= limit:
            raise RequestRejected(
                f"Campaign {slug!r} has used its limit of {limit} paid {item.name}. "
                f"Only the user should raise {item.limit_variable} in .env"
            )
        _write(slug, item, used + 1)


def release(slug: str, item: PaidItem) -> None:
    """Give back a reservation when the service did not accept the request."""
    with _lock:
        _write(slug, item, max(_read(slug, item) - 1, 0))


def _limit(item: PaidItem) -> int:
    value = os.environ.get(item.limit_variable, "").strip()
    if not value:
        return item.default_limit
    if not value.isdecimal():
        raise RequestRejected(f"{item.limit_variable} must be a whole number, not {value!r}")
    return int(value)


def _read(slug: str, item: PaidItem) -> int:
    path = campaign_file(slug, item.usage_file)
    if not path.is_file():
        return 0
    text = path.read_text(encoding="utf-8").strip()
    if not text.isdecimal():
        raise RequestRejected(f"output/{slug}/{item.usage_file} is damaged; it must hold a number")
    return int(text)


def _write(slug: str, item: PaidItem, used: int) -> None:
    path = campaign_file(slug, item.usage_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{used}\n", encoding="utf-8")
