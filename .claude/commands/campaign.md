Run the full campaign workflow for the brief in $ARGUMENTS. If no brief is given and
briefs/ has only one, use it; otherwise ask which one.

1. Create a slug (lowercase letters, digits and single hyphens) and the folder
   output/<slug>/. If it already holds a campaign, ask before replacing it.
2. Use the copywriter subagent. Run check_brand_rules on its slogans, headlines (kind
   "slogan") and posts, and fix errors before any photo is made.
3. Use the art-director subagent for the photos and finished ads.
4. Call generate_voiceover for the main slogan (the first one).
5. Use the qa-reviewer subagent and apply its required fixes. A changed headline needs
   only render_ad, which is free. Ask the art-director for a new photo only if the review
   says one is needed. After changes, have the qa-reviewer check those items again, once.
6. Save output/<slug>/campaign.json in the format of examples/campaign.json, with the
   main slogan first, and call build_preview.

Never read .env: it contains API keys. If generate_image reports a missing key, missing
credits or the image limit, stop making photos and tell the user.

Report where the preview is, any warnings it returned, problems that remain, and the
number of paid photos (in output/<slug>/paid_images.txt, if it exists).
