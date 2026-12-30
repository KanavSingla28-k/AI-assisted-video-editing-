# originality

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** brief, frames of the clips, moments.json, the idea from content-director → understanding/card.json → editorial-decisions, creative-direction, storyboard

New films stop without a card. It is short, written once, and the person reads its heart on the storyboard under "What makes this one yours". The fields are listed at the top of scripts/card.py.

## In this order

1. **Write the obvious film first**, before any idea of your own and before the directions page. Five versions of what anybody would get for this request, with a rough chance for each. Be honest: the first idea that comes is usually on this list, and it belongs there. The film may share no more than two of their five parts.
2. **Then the idea.** The content-director skill finds three and one is chosen. Jobs from before it keep three ideas with thing, clip and at.
3. **Choose one thing to make**, out of the clips themselves. Say in which shots it appears, and why the others go without. It is new the first time, a pleasure the second, and a habit from the third, so let it change or stop. The program refuses it in three quarters of the shots or more.
4. **Give every look a source.** python scripts/card.py JOB --colours CLIP SECOND lists the colours really in a frame. A colour may be lighter or darker than the thing, so that it can be read. A typeface, and the place of the words, come from something in frame, the person's own words, or what the film is about. Praise such as cinematic, clean or warm is not a source.
5. **One way of moving**, and what it says. One peak. Everything else stays quieter than the peak.
6. Run python scripts/card.py JOB, then go on to the story. After the plan it runs again and names what departs from the card.

## When a plan is refused

New jobs stop at needs_original after the plan compiles, before sounds are chosen. The message names each rule, the shots, and two or three ways out.

1. Read the question first, then open the frames of the named shots. Turn a way out into something these clips can do. The ways are directions, not recipes, and a way marked as a habit is a poor choice.
2. Change the cause, once, for the whole plan. Changing single words to slip under a limit gives the same film.
3. After the change say which way was taken: python scripts/original.py JOB --changed RULE NUMBER, or in a few words of your own. The next films are warned with it.
4. An ask rule may stay for a reason that names something in this footage: --keep RULE --because, --thing, --clip, --at. Any rule stays when the person asked for it: --keep RULE --said "their words". Never put words in their mouth.
5. Two refusals, then the storyboard goes to the person with the open points on it. Tell them those points plainly. Do not present them as solved.

When they call a film or a moment generic, record it at once: python scripts/original.py JOB --generic "their exact words" --at SECOND --rule RULE. Leave the rule out when none fits, because that is how a missing rule is found. Silence teaches nothing.

## Judgment

- **None is a real answer.** When the clips carry the film, write made: {none: why}. The person has called films of nothing but clips in a row generic, so the reason must say what they will see instead, and the storyboard tells them.
- **A place is not its people.** When the film is about a place, the made thing and the ideas come from the place. Choose seconds in which nobody walks through it, unless they are the point.
- **Different is not louder.** A quiet film can be the most their own. Do not add effects to pass the card.
- **Never invent.** The made thing may move, draw over or cut out what is there. It may not show something that did not happen.
- **What they ask for wins.** If they want the obvious film, quote them with said and make it.
- **When the card cannot be met**, change the card first and say why, never fill it with words that only satisfy the program. It checks that things are real, not that they are good.
- Somebody speaking to the camera keeps the depth-captions style first. The card then says where its colours come from, which words matter most, and how it differs from the last one.

## More ways to say it

Letters that land one by one, words on a line, brush marks, painted joins, and a stop and zoom are described in typography, motion-design and transitions. A new tool becomes the next cliché when every film uses it. Pick the one the clips ask for, usually one, often none.
