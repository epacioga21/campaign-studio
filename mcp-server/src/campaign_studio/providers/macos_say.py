"""Free voice provider: uses the `say` command built into macOS."""

import re
import shutil
import subprocess
from pathlib import Path

from campaign_studio.providers.base import ProviderError

TIMEOUT_SECONDS = 120
# A line of `say -v ?` looks like: "Bad News            en_US    # Hello! ..."
_VOICE_LINE = re.compile(r"^(?P<name>.+?)\s+[a-z]{2,3}_\w+\s+#")


class SayVoiceProvider:
    file_extension: str = ".m4a"

    def __init__(self, default_voice: str) -> None:
        self.default_voice = default_voice

    def synthesize(self, text: str, voice: str, output_path: Path) -> None:
        if shutil.which("say") is None:
            raise ProviderError("The 'say' command was not found; this provider needs macOS")

        self._require_voice(voice)
        command = ["say", "-v", voice, "-o", str(output_path), "--file-format=m4af", "--data-format=aac"]
        # "-f -" reads the text from stdin, so it can never be taken for an option.
        self._run([*command, "-f", "-"], text)

        if not output_path.is_file() or output_path.stat().st_size == 0:
            raise ProviderError("'say' finished but created no audio")

    def _require_voice(self, voice: str) -> None:
        """Check the voice exists: `say` silently uses the default if it does not."""
        names: set[str] = set()
        for line in self._run(["say", "-v", "?"], "").splitlines():
            if match := _VOICE_LINE.match(line):
                name = match["name"].casefold()
                # "Ioana (Romanian (Romania))" can also be requested as "Ioana".
                names |= {name, name.split(" (")[0]}
        if voice.casefold() not in names:
            raise ProviderError(f"Voice {voice!r} is not installed; run: say -v '?'")

    def _run(self, command: list[str], text: str) -> str:
        """Run a command without a shell and return its output."""
        try:
            result = subprocess.run(
                command,
                input=text,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=TIMEOUT_SECONDS,
                check=True,
            )
        except subprocess.TimeoutExpired as error:
            raise ProviderError(f"'say' took longer than {TIMEOUT_SECONDS} seconds") from error
        except subprocess.CalledProcessError as error:
            raise ProviderError(f"'say' failed: {error.stderr.strip()}") from error
        return result.stdout
