# motion-design

When something should follow a person, or pass behind one, read the cutout-layers skill.

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** board, layout and treatment → motion.json → typography, sound-design and timeline

## Choreograph the eye

Start with the unaltered shot. Identify what should be seen first, the frame that changes its meaning, and where the eye should land next. If the action already makes that handoff, leave the camera alone. Add motion to reveal, connect, explain or deliberately surprise. Drop a move whose only justification is that a shot feels long. Reconsider the trim first.

Design the settled composition before the entrance. Anchor graphics to an edge or baseline visible in the footage, leave room for the moving subject and derive travel distance from the layout. Give one element the lead at a time. Group related layers by timing and direction. Avoid cascading every item, looping idle drift, repeated zoom resets and identical entrance/exit pairs. A graphic can disappear on a cut.

Work backward from the landing in layer-local frames. Use easeOut into a readable stop, easeInOut for a deliberate transfer between holds, linear for constant travel across a cut. Put easing on the destination key. Avoid a preset and keys driving the same property. Inspect the fastest interval, overshoot and settled frame for jitter, exposed edges and crop changes.

The film card names the one way things move here. Let what is in the picture set each distance and length, and do not carry numbers over from another shot or film. For a notebook reveal, let the pen clear the word before drawing a short underline in free space. If the real stroke already supplies emphasis, keep it clean. For a fast product reveal, cut from the moving hand to the aligned detail and hold the detail still while the label arrives. These are alternatives, never automatic presets.

Use scale and rotate keys for images. Use draw for checks, arrows, underlines, painted blocks and handwriting only. Write drawings as overlays and camera moves as move in stories.json, never as code. Use fade or pop for circles and cards. Pop uses a spring whose settling time can exceed its declared duration. Reserve room for overshoot. Never assume a drawn check follows a moving pen. Sample start, peak and end. If alignment drifts, use a detached label or omit it.

Return layer ID, scene, rectangle over time, property keys, entrance, exit, event frame and sound candidate. Avoid simultaneous camera punch, large type and a second moving insert. Give typography first claim on protected reading time.

## Leave parts alone

Decide first where nothing is added: the most human moment, or the one after the biggest. In a film of ten seconds or more give it at least two seconds, with a simple caption at most. Then add only where something is gained.

Do not make the view follow a face. It makes the frame swim. Hold it still and let the person move, or cut to another view. keep is for something that really travels, once.

Behind anything drawn use a surface from the clips or one flat colour taken from them. No soft gradients. Dots or a grid only where the clips have them, or they become the next default.

## Stop and zoom

The creator likes this one most, when it is used well. python scripts/drawing.py "<job>" CLIP SECOND NAME takes one frame. Show it as a full picture over a shot that starts on that same second, let keys go close, then start the next shot on the same second again so the film carries on. Use it once, where the viewer should look at one thing.

## Speed changes and layers

You own speed. Put it where the shot's own action gains from it: fast through the approach, slow on the instant that matters, then back. The slow part starts just before the peak on the moment card. Write speed as [source second, rate] pairs. Rates ease into each other. The controller drops repeated phone frames, blends frames in fast parts and refuses a slowdown the clip has no real frames for. Then choose a gentler rate or normal speed. Never slow a shot to fill time.

Every key can choose its easing: linear, easeIn, easeOut, easeInOut, soft (gentle at both ends), snapIn, snapOut (fast then long settle), overshoot (passes the target and returns), glide (a gentle landing for medium moves), gentleIn (a soft start, for leaving) and lean (passes the target late and slightly, then settles). Choose per movement. overshoot is an option for playful work, not a default. Text, images and graphics may cross a cut with acrossCuts: true, and z lifts a layer above or below others (0 keeps the track order). Keep one leading movement at a time around a cut effect.

Usual lengths at 30 fps, measured by others on 53 short product films: something arrives in about 12 frames and leaves in 13, a fade takes about 6, neighbours start 1 to 5 frames apart, and words follow each other after 2 to 12. Fewer than one movement in ten passes its mark. Things leave with easeIn or gentleIn. A calm personal film may be slower. A movement measured from the creator's own reference (mimic.py) comes before these numbers.

Required: board, layout and moments.json. Optional: motionIntensity dial. Start from what this moment needs. The opening, the turn and the payoff each need something to be seen or heard, and it may be a held frame. Everywhere else the movement in the clip is usually enough. The technique shelf in the transitions skill lists movements too.

## Animation for one film

When the idea needs something the engine cannot draw, write a part: a small Remotion component in the job's parts folder. scripts/parts.py explains the files. Use one only where the film cannot be told without it. One strong part is better than three.

1. Start from something real: a detail in a frame, or the creator's own words. from in parts.json names it, and a part without it is refused. Look at that frame at full size first, and trace shapes on it with a measuring grid.
2. Build it out of their footage. Cut a thing out of the real picture, turn a real wall or table, print their real words. Drawings made from nothing looked weak and were dropped by the creator. Invent no names, prices or facts.
3. Only react, remotion and film-helpers (Picture, Clip, between, chance, mix, curve, font). Everything follows frame. python scripts/parts.py "<job>" says what is outside the limits. The check catches mistakes and is no security wall, so never download a part from anywhere.
4. --sample NAME draws it small and alone. This is allowed before a storyboard, for a sample only. Look at it as a sheet of frames and ask: does the thing look real where it was cut, is every word on screen long enough to read, does something still happen at the end? Repair it before they see it.
5. Show the sample to the creator and wait. --keep or --drop records their exact words. A changed part has to be seen again. No storyboard with a part they have not kept is shown.
6. Put it in the film with an overlay of kind part, as editorial-decisions explains. It can be tied to a beat like any overlay. The storyboard shows pictures the engine itself drew from the part.

Many clips inside one part make it slow to draw: nine clips took about a minute for seven seconds. Do not change a filter such as brightness in every frame over a zooming picture: black with a changing opacity looks the same and two renders agree more often.
