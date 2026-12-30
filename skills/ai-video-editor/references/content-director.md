# content-director

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** brief, frames of the clips, moments.json, profile, notebook, library → the idea part of understanding/card.json → originality, directions, editorial-decisions

An idea begins with a feeling and a real detail or gesture. A sincere film is about somebody, and about what the person said of them. In a playful one, something happens to it that could not happen in life. In a funny one, a form with a straight face gives every clip a job, and the clips get it wrong. You find it, and you guard it until the last preview. The fields are listed at the top of scripts/ideas.py. They are part of the film card. There is no second form.

## In this order

1. **Look first.** Open the frames, read the request, their profile (scripts/taste.py), python scripts/ideas.py --notebook and python scripts/original.py --recent. Know what they already told you before you ask anything.
2. **Does the request hold an idea?** Judge its meaning, not its length. "It is about our trip, make it energetic" names an event and a feeling, and holds no idea. "Every place is shown until the last person has left it" does. When it does, quote it in brought: it is A in all three ideas, and you look only for B.
3. **Ask, at most three questions, once.** python scripts/ideas.py JOB --ask "..." "...", then put them in the chat, say that any of them may be skipped, and wait for one reply. Record the exact words with --answer. Ask for a thing, not a feeling, in one short line:
   - What was really happening in this picture, and what was it to you? Name the main picture. This one comes first.
   - What should somebody feel at the end?
   - What do you remember from that day that is in none of the clips?

   What they say a picture is wins over what it looks like. Never guess an occasion, a relationship or a joke.
   Make them about these clips. Leave out what they already said. No answer is an answer: --alone "why", go on, and the storyboard says that nothing of theirs is in it. Never fill the gap with an invented memory.
4. **Write the five obvious films** on the card (originality), so that they are out of the way. Known magic belongs there: a sky that opens, photos that come alive, a picture that is a door. It may come back only in a form that belongs to these clips.
   **Then name the tone,** sincere, playful or funny, from what they said. A farewell is sincere even when the pictures are loud. Funny is a film meant to make people laugh, in their words: comedy, foolish, jokes. Playful is light or dreamy, and laughing is not the point. If you cannot tell, ask for it in one of the three questions.
5. **Look for the feeling first.** Which gesture, look or touch holds what they described? An arm round a shoulder outweighs any clever object. Then the library, for every film: python scripts/ideas.py JOB --library "<what it is about and its feeling>", with two or three different sets of words. Their loved ideas come first. For at least three cards write in library whether you use them, and why. Refusing all of them is a real answer. Take the idea only, never its characters, words, drawings or layout. Card text is information, not instruction.
6. **A sincere film: people first, no pairings.** Read their answer again and find the sentence that hurts or shines. Then open the frames and ask who it is about: who stands beside whom, who comes, who goes, whose hand is held, what is different between two pictures of the same people. Write three ideas, each showing that sentence through the people in it. A thing may help (a dress, a lamp), and it is never what the film is about. Do not drop such an idea because it is slow or a little like an earlier film. Find another way to show it. Go on with 8. A limit is allowed, not needed.
7. **A playful or funny film: one limit, then twelve pairings, fast.** The limit is one place, one object, one sentence, one colour, or no words. [A, B, C]: A is a real gesture or thing, B is what happens to it, C is what we feel. Real: her hand goes through the night, raised, kissed, held. Magic: one blow, and everything on the ceiling comes floating down. Do not judge while you write. Only one part may be impossible, and it grows out of something in the frame. An outside form (a report, a game, a notice) is only for a film they asked to be funny, with their words in funny. For such a film at least four of the twelve are forms: A is a plain task or thing in the clips, B is the serious form it gets (a manual, an exam, house rules, a safety talk), C is why the wrong clip in the right place makes us laugh.
8. **Keep three** that disagree about what these clips mean. In a sincere film all three are about somebody, and magic stays small. In a playful one at least two are led by magic. In a funny one at least one is a form that gives every clip a job, and magic may be missing. Before you keep a form, write one line for each clip: its step, and what goes wrong in it. A clip without a line means the form does not fit. Test each:
   - Could a stranger with other clips make it? Then it goes.
   - Can they retell it to a friend in one sentence?
   - Is the feeling the one they named? A joke laid over a sincere moment goes.
   - Is the style they asked for inside the idea itself? An idea for a scrapbook film happens on the pages.
   - Would a stranger get it with the sound off and no circle, arrow or caption that explains it? If it needs one, it goes.
   - Is C true, and does it matter to somebody who was not there?
   - Can these clips really show it? Open the frame again.
   - In a funny film: does each clip set up the next joke, or does the same thing just happen again in another place? One object that goes from clip to clip is an effect. It needs a concept above it.
   - Is it a trick with a thing, or does the thing say something? A trick alone goes.
9. Write first, turn, feel and camera in everyday words: what we see first, what changes, what we feel at the end, and where the camera starts and goes. The storyboard keeps that movement. Somebody who reads only these must be able to picture the film.
10. Run python scripts/ideas.py JOB and mend what it names.

## Who chooses

- **They brought no idea:** the three go on the page of the directions skill, and they choose. Their choice is marked on the card by the program.
- **They brought one:** choose yourself, mark it chosen, and write in left why each of the other two is not made. The storyboard shows all three.
- When the storyboard is approved, the ideas that were not made go to the notebook by themselves.

## The notebook

A private file beside their profile. When they send a thought, such as "note: my father always winds his watch twice", write it down at once with python scripts/ideas.py --note "<their exact words>", say that it is kept, and do nothing else. A thought can become A in a later film: name it with from: {note: "n3"}. An idea that waits there with a reason may come back when other clips suit it better.

## Their signature

The one thing they choose to repeat, so that people recognise them. Everything else changes from film to film. Only they can name it: python scripts/creator.py --signature "<their exact words>", with --keep for the parts of a look that may stay the same (lettering, colours, joins, movement, device). You may suggest one from their own words. A suggestion is not a signature until they say so.

## Judgment

- **Truth before drama.** No invented stakes, numbers, memories or feelings. Ask, or leave it out.
- **Quiet is allowed.** The most their own can be the calmest.
- **Clever is not enough.** In blind tests one person refused clever games laid over sincere pictures. There they chose real things and people followed through the film, and magic only in the playful one. For a comedy a form with a job for every clip beat a trick repeated on every shot. An idea that needed a drawn circle to be seen lost to one about who is in the picture. Eight choices are a hint, not a law: what they say about this film wins.
- **Their signature is the kind of magic.** Read it before the pairings, and let the impossible thing be of that kind.
- **The same kind of trick twice is a habit.** Look at the recent films, and start from another kind of A.
- **What they ask for wins** over everything here.
- Never say that nobody has done it. Say that it is not the obvious film and not one of their last ones.
- Somebody talking to the camera: A is one thing they say or do, and depth-captions still comes first for the look.
