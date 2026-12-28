# Campaign Studio

An MCP server and a set of Claude Code subagents that turn a short marketing brief
into a campaign package: slogans, social posts, finished ads for Instagram, TikTok and
LinkedIn, a voiceover and an HTML preview.

The brand, Nordlys Coffee, is **fictional**. It is free to run by default;
AI photos are an optional paid extra.

## Requirements
- Python 3.11 or newer
- Claude Code
- `ffmpeg` for the video ads (`brew install ffmpeg`)
- macOS for the free voiceover, which uses the built-in `say` command with the Romanian
  voice Ioana. It is not needed with ElevenLabs.

## Setup
```
cd mcp-server
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```
Then start Claude Code in the project folder and approve the `campaign-studio`
server when asked. `/mcp` shows whether it is connected.

### Optional: AI photos
By default, images are free placeholder cards. For real photos, copy `.env.example`
to `.env`, set `IMAGE_PROVIDER=flux` and add a [Black Forest Labs](https://bfl.ai) API
key. A campaign usually needs 4 to 15 photos at about $0.06 each, and is limited to 20 unless you
change `MAX_PAID_IMAGES_PER_CAMPAIGN`. Reconnect the server in `/mcp` after editing `.env`.

### Optional: natural voice, music and sound effects
By default, the voiceover uses the free macOS voice. For a natural voice, set
`VOICE_PROVIDER=elevenlabs` in `.env` and add an [ElevenLabs](https://elevenlabs.io) API
key. The voice is set by `elevenlabs_voice` in `brand/nordlys.yaml`. This also turns on
`generate_sound`, which is limited to 10 sounds per campaign.

## Use
```
/campaign briefs/example-brief.md
```
The copywriter writes the texts, the art-director creates the photos and ads, the
qa-reviewer checks everything, and the result is saved in `output/<slug>/`. The finished
ads are in `ads/`. `preview.html` shows the whole campaign in a single file, with the
images and audio inside.

## Tools
| Tool | What it does |
|---|---|
| `check_brand_rules` | Checks a slogan or post against `brand/nordlys.yaml`, in Romanian and English |
| `generate_image` | Creates a placeholder card, or an AI photo with FLUX 3.1 |
| `render_ad` | Combines a photo, headline and logo into a finished ad, sized for each platform |
| `generate_voiceover` | Reads a text aloud into an audio file |
| `generate_sound` | Creates instrumental music or a sound effect with ElevenLabs |
| `render_video` | Turns an ad into a vertical video with camera movement, voice, music and effects |
| `build_preview` | Turns `campaign.json` into `preview.html` |

`check_brand_rules` matches keywords, so it cannot judge meaning. The qa-reviewer
covers the rest.

[examples/campaign.json](examples/campaign.json) shows the campaign format. Its
images, ads and audio are not included.

## Project layout
- `brand/`: the brand file, with its rules, colors and banned words
- `briefs/`: input briefs
- `.claude/`: the subagents and the `/campaign` command
- `mcp-server/src/campaign_studio/server.py`: registers the tools
- `mcp-server/src/campaign_studio/tools/`: the logic of each tool
- `mcp-server/src/campaign_studio/ad_layouts.py`: the three ad designs
- `mcp-server/src/campaign_studio/providers/`: image and voice services. To use
  another one, add a class with the same method and change one line in `server.py`.

## Tests
```
cd mcp-server && pytest
```
