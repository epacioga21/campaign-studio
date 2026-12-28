# Campaign Studio

An MCP server and a set of Claude Code subagents that turn a short marketing brief
into a campaign package: slogans, social posts, placeholder images, a voiceover and
an HTML preview.

The brand, Nordlys Coffee, is **fictional**. Version 1 uses no paid APIs.

## Requirements
- Python 3.11 or newer
- Claude Code
- macOS for the voiceover, which uses the built-in `say` command. The default voice
  is Ioana (Romanian).

## Setup
```
cd mcp-server
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```
Then start Claude Code in the project folder and approve the `campaign-studio`
server when asked. `/mcp` shows whether it is connected.

## Use
```
/campaign briefs/example-brief.md
```
The copywriter writes the texts, the art-director creates the images, the
qa-reviewer checks everything, and the result is saved in `output/<slug>/`.
Open `preview.html` there: it is a single file with the images and audio inside.

## Tools
| Tool | What it does |
|---|---|
| `check_brand_rules` | Checks a slogan or post against `brand/nordlys.yaml`, in Romanian and English |
| `generate_image` | Creates a placeholder SVG in the brand colors |
| `generate_voiceover` | Reads a text aloud into an `.m4a` file |
| `build_preview` | Turns `campaign.json` into `preview.html` |

`check_brand_rules` matches keywords, so it cannot judge meaning. The qa-reviewer
covers the rest.

[examples/campaign.json](examples/campaign.json) shows the campaign format. Its
images and audio are not included.

## Project layout
- `brand/`: the brand file, with its rules, colors and banned words
- `briefs/`: input briefs
- `.claude/`: the subagents and the `/campaign` command
- `mcp-server/src/campaign_studio/server.py`: registers the tools
- `mcp-server/src/campaign_studio/tools/`: the logic of each tool
- `mcp-server/src/campaign_studio/providers/`: image and voice services. To use
  another one, add a class with the same method and change one line in `server.py`.

## Tests
```
cd mcp-server && pytest
```
