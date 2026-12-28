"""Limits how many paid images one campaign can request."""

import os
import threading

from campaign_studio.config import campaign_file
from campaign_studio.providers.base import RequestRejected

LIMIT_ENV_VAR = "MAX_PAID_IMAGES_PER_CAMPAIGN"
DEFAULT_LIMIT = 20
USAGE_FILE = "paid_images.txt"
_lock = threading.Lock()


def reserve_paid_image(slug: str) -> None:
    """Count one paid image before requesting it, or refuse if at the limit."""
    limit = _limit()
    with _lock:
        used = _read(slug)
        if used >= limit:
            raise RequestRejected(
                f"Campaign {slug!r} has used its limit of {limit} paid images. "
                f"Only the user should raise {LIMIT_ENV_VAR} in .env"
            )
        _write(slug, used + 1)


def release_paid_image(slug: str) -> None:
    """Give back a reservation when the service did not accept the request."""
    with _lock:
        _write(slug, max(_read(slug) - 1, 0))


def _limit() -> int:
    value = os.environ.get(LIMIT_ENV_VAR, "").strip()
    if not value:
        return DEFAULT_LIMIT
    if not value.isdecimal():
        raise RequestRejected(f"{LIMIT_ENV_VAR} must be a whole number, not {value!r}")
    return int(value)


def _read(slug: str) -> int:
    path = campaign_file(slug, USAGE_FILE)
    if not path.is_file():
        return 0
    text = path.read_text(encoding="utf-8").strip()
    if not text.isdecimal():
        raise RequestRejected(f"output/{slug}/{USAGE_FILE} is damaged; it must hold a number")
    return int(text)


def _write(slug: str, used: int) -> None:
    path = campaign_file(slug, USAGE_FILE)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{used}\n", encoding="utf-8")
