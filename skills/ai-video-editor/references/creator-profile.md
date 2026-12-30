# creator-profile

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** references and their words → draft.json → the page they answer → voice.md

Use this when somebody wants a profile, brings videos "like this is my taste", or corrects how you see them. The program is scripts/creator.py, and the top of it lists every command and field. Each person has a folder in workspace/creators. Add --client "<name>" for a client, whose profile is never mixed with the creator's.

## In a film

A new job keeps a copy of the profile, so a change of taste never alters a film that has begun. A client's job uses only that client's profile, and --no-profile on edit.py makes a film without one. It learns after each exported film, as in After a film.

1. Read it with python scripts/taste.py JOB --kind <sort of film>. It lists rules, habits and guesses.
2. The order is: this film's request, what they fixed or brought for it, the direction they chose, their rules, their habits, the library. A guess only breaks a tie.
3. Every direction, every concept and talk.json carries taste: {"kind": ["event"], "uses": {"t2": "what in this film shows it"}, "aside": {"t8": "why not here"}}. The top of scripts/taste.py explains it. Rules are answered everywhere. The film that is made answers every habit too.
4. A rule is set aside only with their words for this film, {"said": "..."}, or with what the clips cannot give, {"clips": "..."}. Something you would rather not do is no reason. What the editor cannot do is set aside honestly, never claimed.
5. uses is a claim about this film. Name the shot, the join or the words that show it. If you cannot, set it aside. Do not bend the story to collect traits: a true film with four of them beats a crowded one with twelve.
6. The storyboard lists both, in the profile's own words. When they object to one, that is a note on this film. Change the profile only when they say it holds for others too.
7. Never tell the independent reviewer about the profile.

## After a film

A full-size export says when a film can teach the profile, and the next film does not begin before that is done. The export is already safe. If anything here fails, say so and leave the film alone.

1. Ask one question about the finished film, once, and only if they have not already said what they thought. Ask about this film, for example which moment felt most like them. They may ignore it. Do not wait for it: learn from what is there. Write an answer down with python scripts/learn.py --answer FILM --words "<exact words>".
2. Run python scripts/learn.py --show. It lists what they said about the film. Approvals, repairs, retries and what Claude decided are not in it, and are no evidence of taste.
3. Write draft.json in the profile's folder, as the top of scripts/learn.py explains. Name an old trait when it says the same thing. Write a new one only for taste that could hold for another film. A wish about one shot, a mistake put right or a wrong word is left, with the reason.
4. Quote, never paraphrase. The program sets how sure each trait is. One film makes a guess, two make a habit, and only their words for all films make a rule.
5. Run --apply. Where they asked to be asked first, show the change and quote their yes with --words.
6. Tell them in two or three lines what changed and what you left out, and that they can say "undo that". --undo in creator.py does it. If nothing was learned, say that.
7. A client's film teaches only that client's profile, with --client.

## Begin

1. Explain in two sentences: you will study videos they love, write down what you think their taste is, and they correct it. Frames you look at are processed by Anthropic. Ask whether the profile may update itself after each finished film (--automatic) or should ask first. Start only on a clear yes, quoted in --words.
2. Ask for three to five videos or pictures, as files, and for each one: what do you love in it, and what would you not want copied? One is enough to begin. Never download from a link without permission for that link.
3. Add each with its own words: --add-reference "<file>" --words "<their exact words>". Add --own for a film they made. Films made with this editor show mostly Claude's choices, so their words count for more than the frames.
4. Things they said elsewhere about their taste go in with --said and --about. Quote, never tidy.

## Study

Look at every sheet the program prints. Open single frames where the sheet is unclear. Follow reference-analysis for what to look at, and keep measured, seen and guessed apart. You cannot hear: tempo and written-down words say nothing about how a sound feels. Cuts closer than 0.2 s are usually an effect.

## Write draft.json

- **cards**: one for each reference, as for a library film.
- **traits**: 8 to 16 single sentences, in everyday words, about how they tell things. Each needs a second in a reference or a real quote. The program checks that the quote and the second exist. It cannot check that the sentence is fair, so test each one: would it be wrong for some other creator? If it fits everybody, leave it out.
- Look first for what several references share, then for what is missing from all of them. One film's subject is not a taste. When two references disagree, use when to keep them apart, or leave both out and ask.
- Something they said they dislike is kind avoid. Something merely absent is not.
- Never guess at who the person is beyond their films: no age, belief, health, mood or background.
- part and set only when the editor really has that setting. A wish it cannot carry out, such as warmer colour, goes in cannot.
- **ideas**: run --ideas and choose up to six library ideas that differ from each other, one of them a stretch.

Run --draft, look at the page yourself, send it and wait. Everything in it is a guess until they answer.

## Joins and movements they love

After the first draft is answered, or when they ask, find six to eight cards of techniques.json that their references show or their words name. Not from what you like.

1. Mark each as a guess, with their exact words: python scripts/creator.py --guess --technique page-breaks love "<their words>" --technique ... Leave a card unmarked when their words pull both ways, and still show it.
2. Give each a sample of our own work: --sample CARD FILM START END cuts a short piece from a finished film of theirs. Nothing is rendered for this before they agree to samples. A card without a sample is shown in words.
3. Run --techniques, look at the page yourself, send it and wait. Save what they paste and run --answer. A line reads technique melt: sometimes - <their words>.
4. love comes first, sometimes comes after, never is kept away. A guess only orders the shelf. A film's own request comes before any mark.

## Their answer

Save what they paste, unchanged, as a text file and run --answer. If they answer in free words, write the same lines yourself (t3: always, t4: usually - <their words>, t5: not me, idea 453: love, add: <their words>, add never: <their words>) and only for what they clearly said. "Looks good" about the whole page is not an answer for each line: ask which ones.

- A long answer often holds several wishes. Write a new draft.json: give that trait (by id) one short sentence, and make each further wish a trait of its own with from and a quote. Do the same with what they wrote beside "not me", because the reason is usually a wish. Their full words stay under the short sentence. Show them your short sentences and let them correct you.
- When two of their answers pull apart, say so and say how you read it. Do not quietly pick one.
- Check each wish against capabilities.json. What the editor cannot do yet goes in cannot, with the reason.
- Always is a rule. Usually is a habit that a request for one film sets aside. What they skipped stays a guess.
- What they turned down is never proposed again.
- They may edit voice.md in any editor. The next command takes the edit in as their own words. Do not write in that file yourself.
- --undo goes back one version, with their words. Nothing is lost.
- More references later: add them, then write a new draft. It replaces the guesses nobody answered, so repeat those that still hold. To add evidence to a trait, use its id.
