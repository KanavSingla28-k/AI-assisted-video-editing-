# reference-analysis

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** brief and media → influence.json → creative-direction

When absent write an empty influence list and skip imitation. For each supplied edit build a time log. Identify shot boundaries from persistent changes in subject or framing. Distinguish camera movement from wipes and intrashot zooms. Record measured shot lengths, range, median, opening delay, longest hold and change of pace. Resample across suspected short transitions. Mark uncertain boundaries as intervals.

Measure lettering relative to frame height, line count, contrast, alignment, reveal rhythm and persistence. Describe type class without guessing a font name. Track graphics from first visible frame through rest to exit. Compare visual accents with heard audio only when accessible.

For each trait record time, evidence, interpretation, transfer rule, exclusions and confidence. Separate requested, suggested and rejected traits. If asked for pacing alone, transfer duration ratios while adapting to source actions. Keep the reference out of render tracks. Never promote inferred taste into approved memory.

## Copy a movement

When the creator likes how something moves in a reference ("make the text come in like that"), measure it instead of judging by eye. Find a moment at which the thing rests and is sharp, and give its box as parts of the frame:

python scripts/mimic.py measure "<reference>" --box X Y W H --at <second at rest> --from <before it moves> --to <after it rests> --out <job>/understanding/move.json

It gives the distance, length and easing for x, y and scale, how sure it is, and steps for the motion-design skill. "poor" or "lost sight of it" means do not use the numbers: describe the movement in words as interpreted. Fades, blur and turning are not measured. After our preview run mimic.py compare with move.json and the same thing in our film, and repair what it names. Take the movement only, never the lettering, picture or wording.

## A reference that arrives later

edit.py --resume JOB --add-reference adds it to a running job until the storyboard is approved. Write its card and record what was taken as the directions skill describes. story.py then writes the influence list from that record. For a job without a direction write understanding/influence.json, a list of the records above, and story.py carries it into the plan.

## Inputs and layers

Optional stage: with no reference, write an empty list. Read these layers and keep **measured**, **interpreted** and **borrowed** apart in every record: story (how information is revealed), feeling, picture, movement (direction, speed, acceleration), sound, text, signature (the one or two things that make it distinctive) and restraint (where the editor did nothing). Translate what is borrowed into the nine dials and a principle. Name the effect a reference uses only if capabilities.json lists it, and never copy its sequence.
