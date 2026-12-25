# sound-design

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** listening, board, joins, motion and type → mix.json → timeline

Build dialogue and room tone first, then score and selective effects. Video layers are muted. Add explicit audio layers for original sound with matching trim and playback speed. Prevent duplicate source playback. For a sound bridge extend the independent audio layer only within real source handles. Keep scene ownership at the cue origin.

Align the audible transient, allowing for leading silence. For example a pop peaking three frames into its file starts three frames before contact. Trim or omit an effect that would start before zero. Avoid hitting every title. Duck music before speech with volume keys and recover after the last syllable. Use short fades on exposed cuts and longer tails for ambience.

Write cue ID, file, source trim, output start, duration, gain envelope, target event and reason. Check combined headroom, mono compatibility, speech masking and exposed tails. Lower overlapping gains if clipping occurs. Leave absent effects out. Record any listening checks still outstanding.

Two built-in sounds, pop and impact, need no file from the creator. Name them on an overlay or in sounds in stories.json.

## Sound for speed changes and effects

A speed change must name its sound: bend (the clip's own sound follows the speed, so pitch rises and falls), air (a made rush of air that swells with the speed), both, or silent. scripts/story.py adds the layer. In a hand-written plan use the file name from steady.sound_name. Normal-speed sound under a changing picture is refused, because it drifts. Prefer bend for steps, engines and water, air when the clip holds voices or wind, and silent when music carries the moment.

Flash, leak, whip and zoom are silent. Add a sound only when the cut needs weight, and not to each one. Required: board, listening and mix choices. Safe default: music alone. State that nobody has listened.
