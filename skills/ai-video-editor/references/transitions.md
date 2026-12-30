# transitions

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** rough board and treatment → joins.json → storyboard timing lock

For each boundary compare subject motion, spatial direction, exposure and narrative time. Ask what this moment of the story needs. A hard cut on a decisive gesture is often the answer. Use dissolve for a shift in time when double exposure stays legible. In stories.json write effect: {type: dissolve or wipe, seconds, reason, fallback} on the incoming shot. story.py lays it around the cut, so the beat falls in its middle and the film keeps its length. It uses half its length of spare footage from each clip, and refuses when a clip has none, when a shot is too short, or beside a speed change. The two sounds cross. Nothing can go behind a person in either shot. The wipe reveals from the left. Use it only when direction supports the eye path. Inspect both shots at midpoint for ghosting or a face split.

For a fade through black write type fade, with seconds for the whole of it (0.2 to 3, usually 1). The cut stays where it is and is black, and no spare footage is needed. It says that something has ended, so use it once or twice at most. fromBlack and toBlack on the concept, in seconds, open and end the film. Words over a fade stay visible, so give them their own out when they should go too.

Turning a dissolve or wipe into a cut in a later revision puts the cut where the join began, half its length early. Say so and check it against the beat.

In a plan written by hand, record outgoing and incoming ID, type, overlapFrames, reason and fallback. A cut omits transitionIn. For other joins start incoming at prior exclusive end minus overlap. Reject overlap at least as long as either shot, triple overlap or missing source handles. For fixed runtime extend a flexible hold with actual available frames or shorten the transition. Return the proposal to storyboard.

Incoming visual must be above outgoing. The renderer transitions video only. Time text and graphics separately and coordinate audio bridges. Avoid compounding a dissolve with a second opacity fade. Check first, middle and last overlap frames.

## Cut effects

These effects sit around a straight cut. The cut stays on its frame, no spare footage is used, and removing the effect leaves the straight cut. In joins write sceneId of the incoming shot, type, reason and fallback. The controller measures the pictures and fills in the rest, or refuses.

| type | Suits | You must supply | Refused when | Fallback |
|---|---|---|---|---|
| flash | A jolt, a memory, a jump in energy | Nothing more | More than 3 would fall within one second | Straight cut |
| leak | Warm memory, time passing | side only if the light clearly comes from one side | | Dissolve, then straight cut |
| whip | Two shots whose camera turns the same way | Nothing. The direction is measured | The camera is still, or the turns disagree | Straight cut |
| fade | A pause, time passing, the end of a chapter | seconds, if not 1 | A shot is too short | Straight cut |
| zoom | Travelling from one subject into another | aimOut and aimIn, [across, down] in the finished frame | An aim is missing or at the edge | Straight cut |

Two more use what is in the footage, and are often better than a drawn effect:

| type | Suits | You must supply | Refused when | Fallback |
|---|---|---|---|---|
| match | Two similar shapes: a face and a face, a wheel and a plate | out and in, each [across, down, height] of the shape in the finished frame, at the last frame before and the first frame after the cut | The shapes differ too much in size or place, or a shot has its own camera move or is a wide clip | Straight cut |
| object | Something passes close to the camera and fills the height: a person, a pillar, a door frame | at (seconds from the start of the shot before) and box of the passing thing. End the first shot as it enters, and leave at least 0.2 s of the clip after it | It is too slow, does not cross, or the clip ends | Straight cut |

In a match both shots come slightly closer so that the shapes lie on top of each other at the cut. In an object cut the new shot appears where the thing has been, along its middle, so anything see-through or narrow will show the edge. Look at the six storyboard pictures for a half-and-half frame.

Read the aims from pictures of the cropped shot: the last frame before the cut and the first frame after it, not the middle. before and after change the length in frames. Both shots must be long enough, and two effects may not touch. Do not put a whip or zoom on a face that is speaking. When the controller refuses, use the fallback. Do not argue with the measurement by naming a direction.

Required: board and moments.json. Optional: signals.json camera moves as a first hint. When nothing is asked of a join, a straight cut is right.

## Opening through the last picture

open keeps the last picture for a moment after the cut and lets the next shot appear through it: effect {type: open, way: circle, curtain or edge, at: [across, down], seconds, reason, fallback}. The cut stays where it is. seconds is 0.3 to 1.5. Let a circle start from the thing that carries the story across, never from an empty middle: a creator once asked what the circle was for.

## Suggested joins

For the two or three cuts where the story turns, small samples can be shown before the storyboard is final: python scripts/seams.py "<job>", or --cut and the shots. Each video shows A, B, C and D in turn, and A is always the plain cut. Only joins the footage supports are drawn. Look at them yourself first. Say what each letter is, recommend one if the story asks for it, and wait. --choose SHOT LETTER "their words" writes it down and prints the lines for stories.json. The other cuts stay plain. If they like none, say so in the record and do not offer it again for that film.

## The technique shelf

techniques.json holds joins and movements that were each checked by eye: what one says, when it serves the story, what the clips must have, how it is made here, when not to use it. Use it at the opening, the turn and the payoff, where something should be seen or heard. Leave the other joins plain. Never choose from the library's own labels: they are often wrong.

1. **The story.** Name what the moment is: opening, turn, payoff, time, place, likeness, speech, travel or ending. Run python scripts/references.py --shelf turn payoff --job JOB.
2. **The clips.** The program leaves out what the measured clips cannot give. Check the needs line of the others in the frames yourself.
3. **The person.** What they love comes first and what they marked never does not come. A guess only orders the list.
4. **Variety.** What was in their last two films sinks to the end, unless their signature keeps it.

Then choose by the sentence that a card says: if it is not what the moment says, refuse the card. Two in a short film are usually enough, and one is common. In the concept, or in talk.json, write techniques: [{id, shot, why}] for each one used and [{id, refused: "why"}] for each one looked at and left. The storyboard shows it in one line, and references.py --used lists it for all films. "Plain cuts say it better" is a full reason. Cards marked 7 or 8 cannot be made yet. Take the principle of a card and never a picture, a drawing or words from the film it was seen in.

## Plan the exit with the entrance

Before choosing in and out, ask what leaves the first picture and what enters the next: a movement in the same direction, a thing in the same place, a colour that goes on. Then trim both shots to it and cut straight. Look for it yourself in the last and first frames. Many good cuts carry nothing.

A brush join paints the next shot over the last: effect {type: brush, way, seconds, reason, fallback}. way is right, left, down, up, a diagonal such as down-right, or round. No direction comes twice in one film. It needs spare footage like a dissolve, and a reason from the film, such as paint, chalk or a page being written on. Without one, cut straight.

## Edit the seam before adding an effect

One drawn join at every cut says nothing. Give a join one meaning on the film card, use it where that meaning occurs, and cut straight elsewhere.

Compare the last usable outgoing frames with the first usable incoming frames. Locate the eye target in both. Try a straight cut and nearby trims within available handles before committing to overlap. Match a moving hand on the same phase of action, removing repeated motion. For a graphic match, align a dominant contour or point of light across different subjects. For a deliberate rupture, land the change of scale or direction on a story turn and allow recovery.

A passing foreground object can hide a cut (type object). Skip the synthetic wipe if the footage supplies the reveal. Where audio is allowed and available, consider carrying room sound across a picture cut or anticipating the next scene with its sound. Avoid a whoosh per join. Reserve recurring effects for recurring meanings, such as a time jump. Inspect several joins together for mechanical beat cutting, alternating presets and unintended reversals.
