# depth-captions

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

The built-in sounds are placeholders: the six steps of the sound-design skill replace them with varied ones.

**Handoff** treatment and talk.json with confirmed words → captions {"place": "depth"} and show → plan.json → storyboard

The creator asked for this style to come first whenever somebody speaks to the camera. It is learned from Shaan Johari's (@viashaan) public write-up of a captions reel, rebuilt with the parts of this editor. talking-head still chooses the takes and the cuts. This skill decides how the words look, move and sound.

| Input | Status |
|---|---|
| Cut list from talking-head, with every word confirmed | Required |
| Person model in workspace/models | Required. Without it use captions in front, say so, and ask before any download |
| Free wall above the head | Required. If the head nearly touches the top, use captions in front |

**Use another style when** the creator asks for one, several people talk, the speaker walks about or is small in the picture, or somebody only speaks from behind the camera. Say why in one sentence.

## First, with creative-direction

creative-direction leads. Before writing show, settle these with it and put them in the treatment:

1. **What must stay in the viewer's head afterwards?** That is the big word. It is the thing, number or promise the line is about, never "this", "really" or a joining word.
2. **What is the message?** The big words read alone, in order, should tell it: NPTEL, I RECOMMEND, KNOWLEDGE. If they do not, choose again.
3. **How does it build?** Give the strongest word the calmest moment around it. Leave some lines without a big word, so that the next one counts.
4. **What is left out?** No second effect on the same word, no emoji, no drawn arrows, no plain fade or zoom.

If the profile of the creator is asked for, or their words in this job name a wish, that comes before these defaults.

## Write show

One show for every kept line, in talk.json:

- | ends a phrase. Two to four words each, broken where the voice breaks. Small joining words go with what follows.
- *word* alone between | goes behind the head, in large capitals. One word, or two short ones: "*NPTEL* | course was _good_". One at most in a line, and in about two lines of three. Never write it again as a small word.
- _word_ is set apart by the accent colour, in the same typeface. At most one in a phrase, for the word the voice leans on.
- @words@ alone in a line travel around the head: a thin line is drawn along its outline, and up to three short words come up from behind one shoulder, pass over the hair slowly enough to read, and go down behind the other. Keep it for one line in a film, best the last. It needs the shot for itself, about two seconds, and wall on both sides. Give the line holdBefore (up to 3 s of the real pause before it) when it is short. captions may hold start: "left" or "right" as seen in the picture, and around, the letter size (128).
- || instead of | clears the screen for the phrase after it. Use it where a new sentence or thought begins, so that words of two sentences never stand together: I learned / _a lot_ || *I recommend* | you.
- / starts a second row. One row leaves more room for the big word.

- plain: true on a line in talk.json leaves that line alone: a simple caption, no big word, no movement and no sound. Give it to at least one line in a film of ten seconds or more, best the most human one. show is optional there.

Then set captions: {"place": "depth"} and run python scripts/talk.py "<job>" --plan. The program measures the head in every shot, places the words, picks the colours and lands each word on the sound itself. It refuses what cannot be read and says what to change.

Optional settings: letters (each letter of the big word lands by itself: the creator kept this one, so consider it first), font (one typeface for every word), big (460, the largest size), small (82), width (930), color, accent, bigColor, drift (0.03, how much closer the picture comes behind a big word), y (lowest edge of the small words) and sounds (true).

## What the program decides, and why

- **Three layers.** The room, the big word, the person, then the small words. The head covers a third to under half of the big word's height, so depth shows and the word can still be read.
- **One style of lettering.** A plain bold one for most words and a tall one for the word that matters, or a single typeface for both with font. The word set apart changes colour, not style: a slanted serif on the last word of every phrase is what every generated caption does. apart: "italic" brings it back when the person asks for it.
- **Colour means something.** Nearly every word has one ink, dark on a pale wall and cream on a dark one. The accent comes from the clothes and marks only the words set apart. Give color, accent and bigColor yourself when the treatment has a palette, and look at them on the wall.
- **Moves.** The big word rises from behind the head and settles. Small words flick in fast, stop, and make way for the next phrase. The picture drifts slightly closer than the word, which gives depth. It is not a zoom, so leave it small.
- **Every move has a quiet sound.** A swoosh and a low hit for the big word, a click for a phrase, a light swoosh for a word set apart. They stay well under the voice. A glitch sound exists for a break or a mistake that the speaker names: add it with sounds.
- **Away from the buttons.** Words stay above the head, off the face, off the right side and off the lower third.

## Look before you send

On the storyboard check each phrase once: is every letter of the big word recognisable, does it say something else when half hidden, is any word on hair or skin, is there one main thing to read at a time? Look at the hair edge at full size: a pale line around dark hair shows most on a pale wall behind dark letters. Choose another word or a wider shot if it distracts.

Send the storyboard and stop. Nobody has listened: ask the creator to watch the preview with sound and to give notes by moment ("this word comes late", "make this one bigger"). Expect several rounds. Change only what they name.

## Not possible here

- A new room behind the speaker with matching light. The write-up used a paid outside service for it.
- Glowing or changing light on the person, letters that turn in space, or a full circle that passes in front of the body.
- Cleaning a noisy voice.

Say so when it is asked for, offer what comes closest, and never send a clip to an outside service without permission.

## Done when

The big words alone tell the message, every word lands when it is said, nothing covers the face, and the creator has seen the storyboard.

The big word can also build letter by letter: add letters to captions in talk.json, one of pop, drop, rise, turn, stand or type. Hindi words arrive whole, because their letters join.
