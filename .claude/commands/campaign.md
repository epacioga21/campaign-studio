Run the full campaign workflow for the brief in $ARGUMENTS. If no brief is given and
briefs/ has only one, use it; otherwise ask which one.

1. Create a slug (lowercase letters, digits and single hyphens) and the folder
   output/<slug>/. If it already holds a campaign, ask before replacing it.
2. Use the copywriter subagent. Run check_brand_rules on its slogans, headlines (kind
   "slogan") and posts, and fix errors before any photo is made.
3. Use the art-director subagent for the photos, the finished ads and the video plan.
4. Use the qa-reviewer subagent and apply its required fixes. A changed headline needs
   only render_ad, which is free. Ask the art-director for a new photo only if the review
   says one is needed. After changes, have the qa-reviewer check those items again, once.
5. Make the sound only now, because it costs credits: call generate_voiceover for the
   main slogan (the first one), then generate_sound for the music and each effect in the
   video plan (output/<slug>/visuals.json), with its exact id, prompt and length.
6. Save output/<slug>/campaign.json in the format of examples/campaign.json, with the
   main slogan first and an empty "videos" list.
7. Call render_video for each video in the plan, with its effects and "sun" value. It is free, and reads campaign.json. Put
   the entries it returns in "videos", save the file again and call build_preview.

Never read .env: it contains API keys. If generate_image reports a missing key, missing
credits or the image limit, stop making photos and tell the user. If generate_sound fails,
do not retry it more than once: continue without that sound, and leave its effect out of
render_video. If a video cannot be made, continue without it. Report what is missing.

Report where the preview is, any warnings it returned, problems that remain, and the
number of paid photos and sounds (in output/<slug>/paid_images.txt and paid_sounds.txt, if
they exist). Ask the user to watch the videos with sound, since you cannot hear them.
