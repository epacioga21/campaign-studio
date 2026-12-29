# Campaign Studio

An MCP server and a set of Claude Code subagents that turn a short marketing brief
into a campaign package: slogans, social posts, finished ads for Instagram, TikTok and
LinkedIn, a voiceover, vertical video ads and an HTML preview.

![A brief goes in, and five finished ads and a video ad come out](docs/demo.gif)

The included brand, Nordlys Coffee, is **fictional**; you can
[replace it with your own](#use-your-own-brand). It is free to run by default;
AI photos, a natural voice, music and sound effects are optional paid extras, and need
your own API keys: you pay the providers for what you use.

The full `/campaign` workflow needs Claude Code. Other agents that support MCP can use
the tools, but not the subagents; this has not been tested yet. The campaign texts are in
Romanian here because the copywriter writes in the language of the brief.

## Requirements
- macOS. Other systems have not been tested.
- Python 3.11 or newer
- Claude Code
- `ffmpeg` for the video ads (`brew install ffmpeg`)
- For the free voiceover, the macOS voice Ioana (Romanian). It is not needed with
  ElevenLabs.

## Setup
```
git clone https://github.com/epacioga21/campaign-studio.git
cd campaign-studio/mcp-server
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```
Then start Claude Code in the `campaign-studio` folder and approve the `campaign-studio`
server when asked. `/mcp` shows whether it is connected.

### Optional: AI photos
By default, images are free placeholder cards. For real photos, copy `.env.example`
to `.env`, set `IMAGE_PROVIDER=flux` and add a [Black Forest Labs](https://bfl.ai) API
key. A campaign usually needs 4 to 15 photos at about $0.06 each, and is limited to 20 unless you
change `MAX_PAID_IMAGES_PER_CAMPAIGN`. Reconnect the server in `/mcp` after editing `.env`.

### Optional: natural voice, music and sound effects
By default, the voiceover uses the free macOS voice. For a natural voice, set
`VOICE_PROVIDER=elevenlabs` in `.env` and add an [ElevenLabs](https://elevenlabs.io) API
key. The voice is set by `elevenlabs_voice` in `brand/brand.yaml`. This also turns on
`generate_sound`, which is limited to 10 sounds per campaign.

## Use
```
/campaign briefs/example-brief.md
```
The copywriter writes the texts, the art-director creates the photos and ads and plans
the videos, and the qa-reviewer checks everything. Then the voice, music, effects and
videos are made. The result is saved in `output/<slug>/`, with the finished ads in `ads/`
and the videos in `videos/`. `preview.html` shows the whole campaign in a single file, with
the images, audio and videos inside. Videos need real photos, so the free placeholder cards
give a campaign without them.

## Use your own brand
These ads are for a second fictional brand, Fernwick Soap. Only the brand folder and the
brief are different; the code and the agents are the same.

![Four ads for a soap bar, in green and terracotta, with English headlines](docs/soap-example.jpg)

In Claude Code, run:
```
/new-brand
```
It asks about your brand, puts your files in `brand/`, and draws sample ads for you to
check. It asks before replacing the current brand. To do it by hand, edit
`brand/brand.yaml` and check it with:
```
cd mcp-server && .venv/bin/python -m campaign_studio.check_brand "A headline in your language"
```
You need:
- **three colors**, in this order: dark, accent, light. Text uses the dark and light ones;
- **your logo as two PNG files** with a transparent background: one for dark backgrounds
  and one for light backgrounds;
- **two fonts** (TTF or OTF) that include all letters of your language and allow this use.
  The two included fonts are free to use;
- **a product photo** (JPG or PNG), so the AI photos show your real product. Optional;
- **a voice**: a macOS voice (`say -v '?'` lists them) or an ElevenLabs voice ID.

Only use logos, photos and fonts that you have the right to use. With FLUX turned on, the
product photo is sent to Black Forest Labs with each photo request.

## Tools
| Tool | What it does |
|---|---|
| `check_brand_rules` | Checks a slogan or post against `brand/brand.yaml` |
| `generate_image` | Creates a placeholder card, or an AI photo with FLUX 3.1 |
| `render_ad` | Combines a photo, headline and logo into a finished ad, sized for each platform |
| `generate_voiceover` | Reads a text aloud into an audio file |
| `generate_sound` | Creates instrumental music or a sound effect with ElevenLabs |
| `render_video` | Turns an ad into a vertical video with camera movement, voice, music and effects |
| `build_preview` | Turns `campaign.json` into `preview.html` |

`check_brand_rules` matches keywords, so it cannot judge meaning. The qa-reviewer
covers the rest. The health-claim words are in Romanian and English only.

[examples/campaign.json](examples/campaign.json) shows the campaign format. Its
images, ads, audio and videos are not included.

## Project layout
- `brand/`: the brand file, with its rules, colors and banned words, plus logo and fonts
- `briefs/`: input briefs
- `.claude/`: the subagents and the `/campaign` and `/new-brand` commands
- `mcp-server/src/campaign_studio/server.py`: registers the tools
- `mcp-server/src/campaign_studio/tools/`: the logic of each tool
- `mcp-server/src/campaign_studio/ad_layouts.py`: the three ad designs
- `mcp-server/src/campaign_studio/video.py`: draws the videos and mixes their sound
- `mcp-server/src/campaign_studio/providers/`: image, voice and sound services. To
  use another one, add a class with the same methods and choose it in `factory.py`.

## Tests
```
cd mcp-server && pytest
```

## License
The code is under the [MIT License](LICENSE). The fonts in `brand/fonts/` keep their own
SIL Open Font License. The product photos and the ads shown here were made with AI.
