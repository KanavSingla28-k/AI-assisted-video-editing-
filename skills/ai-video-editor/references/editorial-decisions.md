# editorial-decisions

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** brief, moments.json, signals.json, song map → stories.json → creative-direction, storyboard

| Input | Status |
|---|---|
| Brief, moments.json, signals.json | Required. Stop and run media-analysis if missing |
| Song map | Optional. Without it, cut to the action and natural sound |
| direction.json | Optional. When the person chose a direction, both concepts tell its idea in different ways, with its colour, pace, words, joins and sound. Take its shape and dials as the start. Each concept still needs its own question map. What they said while choosing comes before the recipe, and its fixed list is binding: a plan that breaks it is refused |
| Profile in the job | Optional. python scripts/taste.py JOB lists it. Each concept carries taste, as creator-profile explains, and the one that is made answers every rule and habit. The two concepts still have to disagree: they may lean on different traits |
| card.json | Required for new jobs. The chosen idea becomes one concept and another idea of the card the second. content-director owns the idea: tell it here, and go back there if the clips cannot carry it |
| Style words | Safe default: read the mood from the footage, and say so |

## Decide in this order

1. **Is there enough?** Add up the good seconds on the cards. If there are only eight, propose a strong short film. Never fill time with repeats or slow motion.
2. **Write two concepts that disagree about what the footage means.** Each carries its own biggest question and pays it. If both share most shots, start again. Then write its question map, below.
3. **Give every shot a job.** Compare two moments for the same job instead of scoring them. A plain shot can win: an empty courtyard is dull alone and exactly right in a film about absence.
4. **Removal test.** Write what the film loses without the shot. If nothing, cut it, even if it is beautiful or a favourite. Tell the creator when a favourite is left out.
5. **Check each join.** Direction of movement, place, light and people. Say what carries the eye across, or why the jolt is wanted.
6. **Set the rhythm.** Vary shot lengths for a reason. Give the emotional peak the most time. Mark each cut on, before, after the beat or free.
7. **Events.** The opening, the turn and the payoff each need something seen or heard: a held frame, a word, a sound, a join, a silence, or simply the cut that falls there. Say where to do nothing: the rest stays plain, so that these stand out. Straight cuts must already tell the story.
8. **Choose.** Rank the two, give the reason and the biggest risk. The creator can overrule it.

Words like nostalgic set the dials (energy, warmth, pacing, texture, motionIntensity, textDensity, soundIntensity, humour, polish, each 0 to 10). They never set the story or the number of effects. energy is how close together the turns and payoffs lie: a lively film pays and opens more often, it does not cut or shake more. motionIntensity is how strong the few chosen events are.

## stories.json

Top level: concepts (two) and choice (ranking, reason). Each concept: id, title, oneLine, questions (old jobs: question and answer), feelFirst, feelLast, motif, restraint, risk, dials, music (start second in the song, levels as [film second, volume 0 to 2]) and shots. Each shot: moment, in and out in source seconds, job, ifRemoved, and optional sound (volume of its own audio) and focus (list of [source second, horizontal position 0 to 1]) for the vertical crop, closer (1 to 1.5, or up to 2.2 on a clip sharp enough, such as an upright 1080 by 1920 one) and focusY when a detail is too small or the edges distract, on upright clips too. grade on the concept, or on one shot to replace it, holds contrast (0.8 to 1.3), saturate (0 to 1.4) and brightness (0.8 to 1.3): match rooms and faces across cuts, and use {} for none. When one clip carries on across a cut at the same volume its sound runs unbroken. From the second shot on also joins and cut.

### The question map

Attention is held by something unfinished, not by speed. Read "Hold the viewer" in CREATIVE_LESSONS.md first.

- questions: a list of {ask, shot, at, by, paid: {shot, at, by}, big}. ask is in the viewer's words. shot counts from 1 and at is seconds into it. by names what is **seen or heard** there: a question that exists only in your notes does not count. Mark the one that carries the film with big: true.
- turn: {shot, at, expected, shown, by}. The viewer expects A and gets B. by is needed when the clip itself does it: say what is seen.
- stakes, only when real: {what, said: "<their exact words>"} or {what, shot, by}. Never invent what somebody could lose.
- quiet: why this film is calm. One soft question may carry it from start to end, and it needs no turn. Not for a request that asked for energy.

story.py --plan prints "Ask yourself" where nothing is open in the first two seconds or for more than about three seconds, where a question is never paid, where the biggest is not last, and where a source is missing. The limits are starting values. Repair the story, or keep it for a reason you can say. Never fill the map to silence it: write the second at which a stranger would really start to wonder, and the second at which they stop.

Open the next question before the last one closes. Change the kind of question from film to film. Never promise more than the film pays.

**The cold viewer,** once timeline.json exists and before the creator sees the storyboard (the sound stage is a good moment), and again on the preview:
1. python scripts/critique.py --cold JOB (add --stills for planned pictures when a preview exists). It prints a folder with the first two seconds.
2. Give only that folder to one fresh agent, never a fork. Tell it: you are an ordinary person scrolling, read only this folder, answer its two questions honestly, nothing is a good answer, reply with the JSON only. Say nothing about the film.
3. --told JOB reply.json stores the answer as it was given and prints the next folder. Send that to the **same** agent, until the steps end.
4. The answers are printed beside the map. Write --match JOB match.json with same, other or nothing for each step, and ending: true where they guessed the end. Judge strictly: a polite or weak "maybe" is nothing. Same means the question on the map, not any curiosity.

"Nothing" means the place needs work, except in a film with quiet: there it is no fault, and the storyboard asks the creator whether the film is for strangers. Never add quiet afterwards to get rid of a weak place. "Other" means that the film asks something it may not pay, a guessed ending that the turn is too weak. Repair it and look again with another fresh agent, at most twice. It never stops a film. Tell the creator what stayed weak. The viewer is also Claude and cannot hear, so it is no real audience.

### Text, drawings, camera moves and sounds

Never write code or hand-made plan layers for these. Put them in stories.json and story.py makes the layers. All of it is optional.

On a shot: move, a list of [second in the shot, {scale, x, y, tiltX, tiltY, rotate, brightness}, easing], every step with the same settings, scale 1 to 2.2, rotate -45 to 45 degrees, brightness 0 to 1.5. A turned picture needs a larger scale, about 1.2 at 6 degrees. A move with brightness alone may be used together with closer and focus. A photo is a shot like any other: its card and shot start at in 0, out is how long it is shown, and it may come back. whole: true shows all of a picture on background, a flat colour named on the concept, and there scale may go from 0.5 to 4 (a wide photo fills the height at about 2.7). backdrop: true lets the picture float in space over a blurred copy of itself. Use move or closer and focus, not both.

On a concept: overlays, a list of {id, shot, at or clipAt, until, kind, x, y}. shot counts from 1. at is seconds into the shot. clipAt is seconds in the clip, for landing on a real action such as a pen stroke. until is cut (default), end, or {shot, at}. The film is 1080 wide and 1920 high, and x and y are the top left corner. in and out are [preset, seconds]. keys moves it: {property: [[second, value, easing]]}. sound is pop, impact, swoosh, click, slash or glitch, with soundVolume.

- text: text, font (serif, sans, hindi, script, heavy or italic), fontSize, color, letterSpacing, outline, and shadow: false for ink that lies on something.
  - reveal: {by: letters or words, style: pop, drop, rise, turn, stand or type, every: seconds between pieces, at: one time for each word, length} instead of in. stand rises from the page like a pop-up book. hindi and script land only by words. A caption may carry reveal without at, and then each word lands when it is said.
  - path: [[x, y], ...] from the text's own corner, with keys {along: [[second, pixels]]}, for words that travel on a line.
- brush: points, color, thickness, seed. One wide brush mark that goes where the points go. Use in: ["draw", seconds].
- picture: file, width, height, radius, for a frozen frame (motion-design, Stop and zoom). brush: a direction, with in: ["draw", seconds], paints it on.
- write: text written by a pen in a built-in handwriting, with size (height of a capital), color, thickness. Use in: ["draw", seconds].
- paint: a painted block. check, underline, arrow: drawn lines. card, circle: shapes that fade or pop in. All need width and height.

An overlay may also carry follow, to stick to something moving, or behind: true, to pass behind a person. A shot may carry keep, a view that follows its subject. The cutout-layers skill explains all three.

Also on a concept: captions, a list of {shot, words, y, fontSize, font, color} for what is said in a shot. The words and times come from speech.json. words replaces what the program heard, with one line per caption. When the program was unsure it refuses until words is given, and only the creator can confirm what was said. Put the wording in the shot's ask so that they check it on the storyboard.

Also on a concept: sounds, a list of {shot, at or clipAt, file: one of pop, swoosh, click, glitch, slash or impact, volume}. The files are built in and join the job by themselves.

story.py refuses an overlay that leaves the picture or a move that shows an empty edge, and points out words that share space with something else, and cuts that fall in the middle of a spoken word.

### Two videos, masks and groups

- A second video: overlay kind video with file and from (the second in that clip), and optional width, height, x, y, focus, radius, shadow. It is silent and takes the colour of the film.
- A mask is what a layer is seen through: mask: {circle: [across, down, radius]}, {box: [left, top, width, height]}, {points: [[x, y], ...]}, {text, font, size, at}, {brush: way} or {person: true}. Places are in the finished frame. invert shows the layer everywhere else. feather softens the edge. keys moves it: x, y, scale, rotate, and draw for a brush. pivot is the point it grows from. A shot may carry a mask too.
- A group moves several overlays as one: write group: "name" on each, and on the concept groups: {name: {keys, mask, origin}}. The times in keys count from the first of them.

A mask holds something back, so it can open a question: what is behind the word, who is in the outline? Use it for that, not as decoration. One in a film is usually enough. Words must be large, heavy and few, with a clip that moves behind them. To go in through a word, put pivot inside a thick part of a letter and grow it until the frame is clear. A person needs a clean outline: look at every frame of it, because leaves or a trunk that touch the head become part of the head. The storyboard shows these frames as the renderer draws them, so the page takes longer.

### What the words say

Safe default: no words. When a film has them, they are part of the story and not labels, so write them after the order of shots is settled.

1. Write the whole set as one short text and read it without the pictures. It should make sense, move forward and end somewhere.
2. Each line adds what the picture alone does not give: which thing to look at, how to see it, or what it has to do with the line before. "Two by the scooter" gives the eye a place to go. "Two" over five pictures says one thing five times.
3. A pattern may repeat its first word or its shape while the rest changes. Repeat a line whole only when the repetition is the point.
4. The last line turns what came before: it answers, corrects or adds to it. If the film works as well without it, cut it.
5. Write three versions of the whole set in different voices, such as plain, dry and warm. Keep the best and give the reason in the concept's restraint. Do not blend them.
6. Use everyday words, concrete things and few adjectives. No slogans, no advice, no feeling that the picture already shows. Each line must be true of its picture.
7. Leave at least one picture without words where the film should breathe, and give each line time to be read (typography).

story.py points out words that are written three times or more.

Run python scripts/story.py "<folder>" --song-map "<map>" and fix every problem. Add --concept <id> --song-file "<staged name>" --plan "<job>/plan.json" for a straight-cut version. Look at that film before designing anything on top of it: is the subject visible from the first frame of each shot, does any background detail contradict the story (a closed shutter, a stranger's face), and is every written claim still true? The script proves the plan is possible, not that it is moving.

### A part written for this film

{"kind": "part", "part": "wall", "shot": 4, "at": 0, "x": 0, "y": 0} places an animation from the job's parts folder. props changes single settings. Think of one when the idea has a B that no shape, word or picture can show: a thing that leaves its wall, a table that becomes eight roads. motion-design explains how a part is written, and the creator sees each one alone first. The same part in shot after shot wears out like any treatment.

## Tied to the music

Read the listening report before the shots get their lengths. Let the questions and the song meet: an opening in a quiet place, the turn on an accent, the big answer where the music returns. story.py asks about these three when a song and a question map are there. Answer in the story, or keep the difference for a reason you can say.

Write a tie and the program finds the frame. Kinds: beat, bar, accent, section, return, quiet.
- a cut, on the shot that begins there: "tie": "beat", or "tie": {"to": "accent", "at": 42.1} with at in song seconds. The shot before gets a little longer or shorter
- words, a drawing or a built-in sound: "tie": "accent" beside at
- each word on the next beat: "reveal": {"by": "words", "style": "pop", "tie": "beat"}
- a camera step: "moveTie": {"step": 2, "to": "bar"} on the shot
A join sits on its cut, so tie the cut. Without a song, the music inside the clip is used. A beat that is unsure still works and asks you a question: use an accent there. Do not tie everything. Cuts on every beat are the first thing anybody would do.

revise.py keeps ties. A trim may become a few frames longer or shorter so that what follows stays on the beat, and its notes say so. Tell the creator. After the preview the film itself is measured: python scripts/listen.py "<job>" --film shows it again. A true peak above 0 dB stops the preview.

## The peak

story.py's questions, printed with the storyboard, include two about events: a turn or answer at which nothing happens, and a peak that gets no longer look and nothing to see that other places do not get too. They count no effects. A longer look answers the second one, and so does making its neighbours plainer. A calm film with quiet is not asked about its peak. Answer them in the story, or keep the place for a reason you can say.

## When a cut may carry an effect

Decide this after the straight cut works, with the technique shelf in the transitions skill. An effect needs a reason from the story, such as a memory breaking in, time passing, or one place turning into another. Zero effects is a good answer, and two different effects in a short film is usually the most it can carry. On the incoming shot write effect: {type, reason, fallback} with type dissolve, wipe, fade, flash, leak, whip, zoom, match, object or open. dissolve, wipe and fade also take seconds. fromBlack and toBlack on the concept fade the film in and out. The transitions skill says what each needs. A zoom also needs aimOut and aimIn, the subject's place in the finished frame of each shot.

A shot may change speed: speed is a list of [source second, rate], with speedWhy and speedSound (bend, air, both or silent). The film length follows the speed, so check the cuts against the beat again. The transitions skill owns the first group and motion-design the second.
