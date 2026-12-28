"""Creates music and sound effects for a campaign."""

from campaign_studio.config import campaign_file
from campaign_studio.models import Sound, SoundKind
from campaign_studio.providers.base import RequestRejected, SoundProvider
from campaign_studio.usage import PAID_SOUNDS, release, reserve

# Shortest and longest length in seconds. The upper limits keep costs small.
DURATIONS: dict[SoundKind, tuple[float, float]] = {"music": (3, 60), "effect": (0.5, 15)}


def generate_sound(
    slug: str,
    sound_id: str,
    kind: SoundKind,
    prompt: str,
    duration_seconds: float,
    provider: SoundProvider,
) -> Sound:
    """Write output/<slug>/sounds/<sound_id> and return its campaign.json entry."""
    # Building the model first validates sound_id before it is used in a path.
    sound = Sound(sound_id=sound_id, kind=kind, prompt=prompt)
    shortest, longest = DURATIONS[kind]
    if not shortest <= duration_seconds <= longest:
        raise ValueError(f"{kind} must last between {shortest:g} and {longest:g} seconds")
    relative_path = f"sounds/{sound.sound_id}{provider.file_extension}"
    output_path = campaign_file(slug, relative_path)

    reserve(slug, PAID_SOUNDS)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if kind == "music":
            provider.compose_music(sound.prompt, duration_seconds, output_path)
        else:
            provider.create_effect(sound.prompt, duration_seconds, output_path)
    except RequestRejected:
        release(slug, PAID_SOUNDS)
        raise
    return sound.model_copy(update={"path": relative_path})
