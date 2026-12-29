# Campaign Studio

Turns a short marketing brief into a campaign package: slogans, social posts,
photos, finished ads for each platform, a voiceover, and an HTML preview.
The brand in `brand/` can be replaced (`/new-brand`). The included one, Nordlys Coffee, is
FICTIONAL. Never use other companies' brands or real characters.

## Stack
- MCP server: Python 3.11+, official `mcp` SDK (FastMCP), pydantic v2, PyYAML,
  pytest. Stdio transport.
- Providers are Protocols. The defaults are free: a placeholder SVG image provider
  and the macOS `say` command for voice.
- Paid APIs are opt-in through `.env`: FLUX 3.1 Image for photos, with a limit on
  images per campaign, and ElevenLabs for voice, music and sound effects, with a limit
  on sounds per campaign. Tests must never call a paid API.

## Commands
- Setup: `cd mcp-server && python3 -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]"`
- Tests: `cd mcp-server && pytest`
- Check the brand files: `cd mcp-server && python -m campaign_studio.check_brand`
- Run server manually: `python -m campaign_studio.server`

## Rules
- Plan before coding; work in small steps; one commit per step.
- Type hints everywhere; validate tool inputs and campaign.json with pydantic.
- Never print to stdout in the server (stdio transport uses it); use logging to stderr.
- Never commit secrets; keys go in `.env` (gitignored), keep `.env.example`.
- Ads are drawn with Pillow. Do not add a browser (Playwright, Chromium) for this.
- Ask before making paid API calls outside `/campaign`.
- Brand details belong in `brand/brand.yaml`, never in the code or the agents.
- Every tool needs at least one pytest test.
- Keep README, examples, and a demo GIF up to date.

## Workflow
`/campaign <brief file>` -> copywriter -> art-director -> qa-reviewer -> sound and videos -> preview.
Campaign data is stored as `output/<slug>/campaign.json`; finished ads are in
`output/<slug>/ads/`, and videos in `output/<slug>/videos/`.
