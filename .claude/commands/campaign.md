Run the full campaign workflow for the brief in $ARGUMENTS:
1. Create a slug (lowercase letters, digits and single hyphens) and the folder output/<slug>/.
2. Use the copywriter subagent, then the art-director subagent.
3. Call generate_voiceover for the main slogan (the first one).
4. Use the qa-reviewer subagent and apply its fixes. If a fix changes an image prompt
   or the main slogan, call generate_image or generate_voiceover again.
5. Save output/<slug>/campaign.json in the format of examples/campaign.json, with the
   main slogan first, and call build_preview.
Report where the preview is, and any warnings it returned.
