Set up a new brand in brand/, so that /campaign makes ads for it. $ARGUMENTS may name the
brand or a folder with its files.

1. Read brand/brand.yaml: it is the format to follow. Tell the user which brand is active
   now, and that its files will be replaced. Continue only if they agree. Save a copy of
   brand/ first, in output/brand-backup-<date>/, and tell them where it is. Never
   overwrite an older backup.
2. Ask for what you do not know yet, a few questions at a time:
   - name, language, tone, and what the brand sells;
   - three colors: dark, accent, light (offer to suggest them from the logo);
   - the logo as PNG with a transparent background, for dark and for light backgrounds. If
     they have only one version, offer to make the other in a single color with Pillow;
   - headline and body fonts, or keep the two included ones;
   - a product photo, and what it shows;
   - words to avoid, rules, and something that every post should mention, if any;
   - a macOS voice for their language (say -v '?' lists them), or an ElevenLabs voice ID.
   Only use files the user says they may use. Never copy another company's brand.
3. Put the files in brand/ and write brand/brand.yaml. Leave out settings that do not
   apply, such as required_mention, and do not keep any from the old brand by accident. Set
   motif to "sun" only if a large half sun suits the brand. Put quotes around the language
   code, because YAML reads an unquoted "no" as false.
4. Run this in mcp-server/, with a headline that uses special letters of the language:
   .venv/bin/python -m campaign_studio.check_brand "<headline>"
   Fix what it reports. Look at every sample ad with Read: check that all letters are
   drawn, the logo is sharp and visible, and the colors are readable. Show the samples to
   the user and ask if they like them.
5. If the brand has no product photo, offer to make one with generate_image. Say that it
   may cost money, and wait for a yes. Copy the approved photo to brand/ and set product and
   product_description.

Never read .env: it contains API keys. If the user wants to share the repository, remind
them that everything in brand/ is shared too. Finish with the next step: write a brief in
briefs/ and run /campaign with it.
