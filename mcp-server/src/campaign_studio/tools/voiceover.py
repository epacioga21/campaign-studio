"""Creates the campaign voiceover using a voice provider."""

from campaign_studio.config import campaign_file
from campaign_studio.models import Voiceover
from campaign_studio.providers.base import VoiceProvider


def generate_voiceover(slug: str, text: str, voice: str, provider: VoiceProvider) -> Voiceover:
    """Write output/<slug>/voiceover.* and return its campaign.json entry."""
    voiceover = Voiceover(text=text, voice=voice)
    relative_path = f"voiceover{provider.file_extension}"
    output_path = campaign_file(slug, relative_path)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    provider.synthesize(voiceover.text, voiceover.voice, output_path)
    return voiceover.model_copy(update={"path": relative_path})
