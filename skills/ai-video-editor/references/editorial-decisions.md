# editorial-decisions

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** brief, moments.json, signals.json, song map → stories.json → creative-direction, storyboard

| Input | Status |
|---|---|
| Brief, moments.json, signals.json | Required. Stop and run media-analysis if missing |
| Song map | Optional. Without it, cut to the action and natural sound |
| Style words | Safe default: read the mood from the footage, and say so |

## Decide in this order

1. **Is there enough?** Add up the good seconds on the cards. If there are only eight, propose a strong short film. Never fill time with repeats or slow motion.
2. **Write two concepts that disagree about what the footage means.** Each has a question the viewer carries and an answer the film gives. A different look, order or speed is not a different story. If both share most shots, start again.
3. **Give every shot a job.** Compare two moments for the same job instead of scoring them. A plain shot can win: an empty courtyard is dull alone and exactly right in a film about absence.
4. **Removal test.** Write what the film loses without the shot. If nothing, cut it, even if it is beautiful or a favourite. Tell the creator when a favourite is left out.
5. **Check each join.** Direction of movement, place, light and people. Say what carries the eye across, or why the jolt is wanted.
6. **Set the rhythm.** Vary shot lengths for a reason. Give the emotional peak the most time. Mark each cut on, before, after the beat or free.
7. **Restraint.** Say where to do nothing. Straight cuts must already tell the story before any effect is considered.
8. **Choose.** Rank the two, give the reason and the biggest risk. The creator can overrule it.

Words like nostalgic set the dials (energy, warmth, pacing, texture, motionIntensity, textDensity, soundIntensity, humour, polish, each 0 to 10). They never set the story or the number of effects.

## stories.json

Top level: concepts (two) and choice (ranking, reason). Each concept: id, title, oneLine, question, answer, feelFirst, feelLast, motif, restraint, risk, dials, music (start second in the song, levels as [film second, volume 0 to 2]) and shots. Each shot: moment, in and out in source seconds, job, ifRemoved, and optional sound (volume of its own audio) and focus (list of [source second, horizontal position 0 to 1]) for the vertical crop, closer (1 to 1.5) and focusY when a detail is too small or the edges distract, on upright clips too. grade on the concept, or on one shot to replace it, holds contrast (0.8 to 1.3), saturate (0 to 1.4) and brightness (0.8 to 1.3): match rooms and faces across cuts, and use {} for none. When one clip carries on across a cut at the same volume its sound runs unbroken. From the second shot on also joins and cut.

### Text, drawings, camera moves and sounds

Never write code or hand-made plan layers for these. Put them in stories.json and story.py makes the layers. All of it is optional.

On a shot: move, a list of [second in the shot, {scale, x, y, tiltX, tiltY}, easing], every step with the same settings, scale 1 to 2.2. backdrop: true lets the picture float in space over a blurred copy of itself. Use move or closer and focus, not both.

On a concept: overlays, a list of {id, shot, at or clipAt, until, kind, x, y}. shot counts from 1. at is seconds into the shot. clipAt is seconds in the clip, for landing on a real action such as a pen stroke. until is cut (default), end, or {shot, at}. The film is 1080 wide and 1920 high, and x and y are the top left corner. in and out are [preset, seconds]. keys moves it: {property: [[second, value, easing]]}. sound is pop or impact, with soundVolume.

- text: text, font (serif, sans or hindi), fontSize, color, letterSpacing.
- write: text written by a pen in a built-in handwriting, with size (height of a capital), color, thickness. Use in: ["draw", seconds].
- paint: a painted block. check, underline, arrow: drawn lines. card, circle: shapes that fade or pop in. All need width and height.

An overlay may also carry follow, to stick to something moving, or behind: true, to pass behind a person. A shot may carry keep, a view that follows its subject. The cutout-layers skill explains all three.

Also on a concept: captions, a list of {shot, words, y, fontSize, font, color} for what is said in a shot. The words and times come from speech.json. words replaces what the program heard, with one line per caption. When the program was unsure it refuses until words is given, and only the creator can confirm what was said. Put the wording in the shot's ask so that they check it on the storyboard.

Also on a concept: sounds, a list of {shot, at or clipAt, file: pop or impact, volume}. The files are built in and join the job by themselves.

story.py refuses an overlay that leaves the picture or a move that shows an empty edge, and points out words that share space with something else, and cuts that fall in the middle of a spoken word.

Run python scripts/story.py "<folder>" --song-map "<map>" and fix every problem. Add --concept <id> --song-file "<staged name>" --plan "<job>/plan.json" for a straight-cut version. Look at that film before designing anything on top of it: is the subject visible from the first frame of each shot, does any background detail contradict the story (a closed shutter, a stranger's face), and is every written claim still true? The script proves the plan is possible, not that it is moving.

## When a cut may carry an effect

Decide this last, after the straight cut works. An effect needs a reason from the story, such as a memory breaking in, time passing, or one place turning into another. Zero effects is a good answer, and two different effects in a short film is usually the most it can carry. On the incoming shot write effect: {type, reason, fallback} with type flash, leak, whip, zoom, match or object. The transitions skill says what each needs. A zoom also needs aimOut and aimIn, the subject's place in the finished frame of each shot.

A shot may change speed: speed is a list of [source second, rate], with speedWhy and speedSound (bend, air, both or silent). The film length follows the speed, so check the cuts against the beat again. The transitions skill owns the first group and motion-design the second.
