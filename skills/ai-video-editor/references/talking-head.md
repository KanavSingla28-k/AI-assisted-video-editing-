# talking-head

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** brief, speech.json, signals.json → talk.json → plan.json → storyboard

| Input | Status |
|---|---|
| Clips where one person talks, with clear sound | Required |
| understanding/speech.json with words | Required. Without the speech model, stop and offer it. Ask before any download |
| Request | Required. It says what must stay and how long the film may be |

Use this instead of moments.json and stories.json when the words carry the film. The rule about two competing concepts does not apply: the speaker already chose the story. Use the normal route for trips, events and montages, and for clips with music under the voice.

## Steps

1. Run python scripts/talk.py "<job>". It writes understanding/talk.json and prints every line as KEEP or drop with the reason.
2. **Read the whole list as a viewer.** Does it make sense without the dropped lines? Look at the frames of each kept take: eyes open, looking at the camera, hands not cut off.
3. Settle every "Look at this". Two takes that differ in a number, a name or a "not" are never a program's choice. If the brief does not settle it, keep one for the storyboard and put the question on its ask.
4. Edit talk.json, then run python scripts/talk.py "<job>" --plan. It refuses a cut that falls inside sound.
5. Resume the controller. The storyboard opens with the cut list: what is kept, what is left out and why. The creator approves it as usual.

## talk.json

Top level: title and oneLine (you write both), lines, maybe (questions shown to the creator: remove the settled ones), and optionally dials, grade, music, overlays and sounds, written as in stories.json, and captions and loudness, described below. A shot number counts the shots that --plan makes.

When the job has a profile, taste is there to fill in, as creator-profile explains, with kind ["talking"]. When they brought a reference, write what was taken from it in understanding/influence.json, a list of {reference, trait, time, evidence, transfer}, or {reference, trait: "none", transfer: "nothing taken", reason}.

Each line has file, start, end, text, sure, keep and why. Change keep, and give a why for every dropped line. You may also add:

- said: the confirmed wording, when the program misheard. Never correct what the speaker chose to say.
- holdBefore: 0 to 3 seconds of the real pause to keep before a line, for words that need time to arrive.
- holdAfter: 0 to 3 seconds of the real pause to keep, for a line that must land. Give the last line about 0.5.
- closer (1 to 1.5) with focus and focusY: a closer view. A change of about 1.12 between two neighbouring shots hides the jump of a cut. Keep the eyes at the same height, and do not change the view on every cut.
- show: the caption phrases of this line, with | between phrases and *stars* around a key phrase.
- title, job, ask: for the storyboard.

Also at the top level: questions, turn, stakes and quiet, the question map of editorial-decisions, with the shot numbers that --plan makes. Order whole statements so that a question is open before its answer is said, but only where the meaning stays the same: the creator approves the cut list as always.

Move a line in the list to move it in the film. Leave start and end alone, unless you copy them from other stretches of sound that the program names. A long line may be split there in two, to change the view on a phrase that matters.

## Captions and voice level

**Start with the depth-captions skill.** The creator wants that style first for anybody speaking to the camera, and a new talk.json already asks for it with captions: {"place": "depth"}. The two styles below are for when they ask for something else, or when it does not fit the clip.

captions: {} at the top level turns on word-timed captions. It may hold fontSize (84), y (1490), color, accent, outline (8) and words (at most 3 in a phrase). Each phrase appears when it is said.

1. **Confirm the words first.** Show the creator the full text, then write it in said. Unsure words are refused.
2. Write show for every line. Break where the voice breaks and keep small words with what follows: "this one habit | saves me | *an hour a day*". Mark about one phrase in three, only words that carry the point.
3. **Never on the face.** Check the eyes, mouth and chin in every shot on the storyboard. Move the shot with closer and focusY before you move the captions. Keep one place for the whole film.
4. **Large lines behind the head:** captions: {"place": "behind"}, with fontSize (230, the largest), y (622, the lower edge of the last line), color, accent, font (script or serif) and width. In show, / starts a new line and + starts one that arrives with the line before it. _NASA_ gives a plain bold font for capitals and names, ~and do~ is small for joining words, and < after a line makes it leave when the last line of its phrase arrives. Each line swishes in as it is said and the phrase swishes out together. It needs the person model and free wall above the head.
   - Leave the shot wide enough to keep that space. The hair may touch the feet of the letters, never hide a word. Look at every phrase, since the head moves.
   - Choose color for the wall: dark ink on a pale wall, a light colour on a dark one.
   - A line needs half a second. Join short words with their neighbours. Set capitals such as NASA in the plain font, since script capitals are hard to read.
5. A phrase under the chin wider than 800 is refused, because the buttons of the app cover the right side.

loudness: -14 brings the voice to the usual level for reels. The clip stays as it is, and a louder copy with held-back peaks is used. Noise rises with the voice, so tell the creator when the room is noisy. More than 24 dB is not given.

After the preview run python scripts/talk.py "<job>" --check. It writes down the finished film, compares it with the kept words and measures the loudness. A number may be spelt another way. Look at every other difference.

## Judgment

- **Never change what the speaker means.** Do not join halves of two sentences, drop a condition or a "not", or move an answer to another question.
- The last take is usually better, not always. Prefer the one that is complete, clear at its end and looks at the camera. Say when you chose an earlier one.
- Pauses over 0.45 s are shortened to about 0.2 s. If the talk now sounds rushed, hold some back. A joke, a hard fact and a change of subject need air.
- A sound without words is dropped as a breath or an um. A laugh or a clap looks the same to the program, so look at the frames.
- An um that runs into the next word stays, because cutting it would damage the word. The program names it.

## Changing it later

For other lines or takes, reopen the job with the creator's words, edit talk.json, run --plan again and show the new storyboard. Use scripts/revise.py only for framing, order and lengths of whole shots.

## Done when

Every dropped line has a true reason, no question is hidden, the kept words read as one clear talk, and the creator knows that the words were written by a program and that nobody has listened to the joins.

## When they can still film

Offer this before they record, or when a take has to be made again:

- Film in the real room, by a window, with no camera filter and no face tracking. The phone stands still.
- Pause and go on from another spot, two or three in a film, at a new thought. A real change of place holds attention better than any zoom.
- Leave wall above the head for the big word, and a second of quiet before the first word and after the last.
