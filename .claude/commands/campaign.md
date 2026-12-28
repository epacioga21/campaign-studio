Run the full campaign workflow for the brief in $ARGUMENTS:
1. Create a slug and the folder output/<slug>/.
2. Use the copywriter subagent, then the art-director subagent.
3. Call generate_voiceover for the main slogan.
4. Use the qa-reviewer subagent and apply its fixes.
5. Save campaign.json and call build_preview.
Report where the preview is.
