# typography

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** brief, locked board, layout, motion and listening → type.json → sound-design and timeline

Separate verbatim speech, editorial title and decorative label. Use confirmed wording for quotations. Preserve spelling, names and negations. Break on semantic units. Avoid separating quantities from units, articles from nouns or a speaker from their line. For uncertain speech omit invented captions and flag the missing transcript.

Test the longest line at actual width with the installed serif or sans. Check glyph coverage and mobile size. Start with two lines or fewer. Estimate reading rate from fully settled display time, excluding entrance and exit. For English use roughly 12–17 characters per second as a review cue, adapting to audience and language. Shorten editorial text before shrinking it. Never silently paraphrase required speech.

Specify exact copy, rectangle, font, size, colour, alignment, hold interval and entry/exit. Simulate keyword changes with timed text layers only when positions remain stable. Check lightest and darkest frames for contrast. If motion conflicts, relocate, back with a card or ask storyboard for a longer hold.

## Chosen, never left over

Name a font and a colour for every text and drawing, each with its source on the film card (originality). The program refuses the ones it would have chosen itself. When people speak, each word appears when it is said: a phrase that is shown whole before its first word has been spoken was called lazy. Change how the words arrive with what they say, and do not let one entrance serve them all.

## How words may arrive

A word can land letter by letter, stand up out of a page, be typed, or travel along a line that is in the picture (editorial-decisions lists the fields). Each is a choice for one film, with its reason on the film card, and none is a default. Letters landing must finish while the word is being said. Words on a line need a wide bend and time to be read. Depth captions take letters in talk.json captions for the big word.

No recipe names a typeface. Take the lettering from something in the clips: a sign, a label, a ticket, a real hand. Then pick the installed font that is nearest, or draw it.

## One style for the whole film

Choose one typeface and stay with it. Mark a word by its colour, its size or a pause before it, never by changing its style. A second typeface needs its own reason, such as another voice or a real sign, and never a place at the end of each line. python scripts/typefaces.py lists nine open typefaces and what each suits. Take the one nearest to something in the clips.

## Keep the reading position stable

Compose the longest phrase first. Align title, secondary line and any rule to a shared edge. Use spacing, weight where supported, scale or colour to establish hierarchy before animating. Keep the baseline steady across caption changes. For expressive type, choose the word that changes the meaning and time its emphasis to the delivery. Keep surrounding words readable. Avoid re-centering the phrase on every word, bouncing every syllable or underlining text while the viewer is still finding it. If the shot carries the beat, let the type hold.

For what people say, use captions in stories.json and never type a transcript by hand. Hindi text uses font hindi. Font script is calligraphy for a few large words, heavy is a tall bold face for one big word, and italic is an elegant accent for a word set apart. For a speaker use the depth-captions skill, which lays these out. The entrance and exit swish fly in from the left and out to the right. Write text as overlays in stories.json (kind text or write). The editorial-decisions skill lists the fields. The handwriting covers English letters, digits and common marks only.

## Inputs and cut effects

Required: brief and locked board. Ask whether this moment needs a word the picture cannot say. If no moment does, the film has no text. Flash and light leak are drawn under text, so words stay readable, but a whip or zoom moves the picture beneath them. Avoid starting or ending a line inside an effect. A title may stay up across a cut with acrossCuts: true. The textDensity dial guides how much text there is: at 2 or less, use none unless the creator asked. Gate 2 lists every text layer for viewing.
