# motion-design

When something should follow a person, or pass behind one, read the cutout-layers skill.

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** board, layout and treatment → motion.json → typography, sound-design and timeline

## Choreograph the eye

Start with the unaltered shot. Identify what should be seen first, the frame that changes its meaning, and where the eye should land next. If the action already makes that handoff, leave the camera alone. Add motion to reveal, connect, explain or deliberately surprise. Drop a move whose only justification is that a shot feels long. Reconsider the trim first.

Design the settled composition before the entrance. Anchor graphics to an edge or baseline visible in the footage, leave room for the moving subject and derive travel distance from the layout. Give one element the lead at a time. Group related layers by timing and direction. Avoid cascading every item, looping idle drift, repeated zoom resets and identical entrance/exit pairs. A graphic can disappear on a cut.

Work backward from the landing in layer-local frames. Use easeOut into a readable stop, easeInOut for a deliberate transfer between holds, linear for constant travel across a cut. Put easing on the destination key. Avoid a preset and keys driving the same property. Inspect the fastest interval, overshoot and settled frame for jitter, exposed edges and crop changes.

For example, at 30 fps a heading could travel from 18 output pixels below its baseline at local frame 0 to rest at frame 7 with easeOut, then hold through frame 51. That leaves 45 settled frames. Adapt distance to type size and duration to copy. For a notebook reveal, let the pen clear the word before drawing a short underline in free space. If the real stroke already supplies emphasis, keep it clean. For a fast product reveal, cut from the moving hand to the aligned detail and hold the detail still while the label arrives. These are alternatives, never automatic presets.

Use scale and rotate keys for images. Use draw for checks, arrows, underlines, painted blocks and handwriting only. Write drawings as overlays and camera moves as move in stories.json, never as code. Use fade or pop for circles and cards. Pop uses a spring whose settling time can exceed its declared duration. Reserve room for overshoot. Never assume a drawn check follows a moving pen. Sample start, peak and end. If alignment drifts, use a detached label or omit it.

Return layer ID, scene, rectangle over time, property keys, entrance, exit, event frame and sound candidate. Avoid simultaneous camera punch, large type and a second moving insert. Give typography first claim on protected reading time.

## Speed changes and layers

You own speed. Put it where the shot's own action gains from it: fast through the approach, slow on the instant that matters, then back. The slow part starts just before the peak on the moment card. Write speed as [source second, rate] pairs. Rates ease into each other. The controller drops repeated phone frames, blends frames in fast parts and refuses a slowdown the clip has no real frames for. Then choose a gentler rate or normal speed. Never slow a shot to fill time.

Every key can choose its easing: linear, easeIn, easeOut, easeInOut, soft (gentle at both ends), snapIn, snapOut (fast then long settle), overshoot (passes the target and returns), glide (a gentle landing for medium moves), gentleIn (a soft start, for leaving) and lean (passes the target late and slightly, then settles). Choose per movement. overshoot is an option for playful work, not a default. Text, images and graphics may cross a cut with acrossCuts: true, and z lifts a layer above or below others (0 keeps the track order). Keep one leading movement at a time around a cut effect.

Usual lengths at 30 fps, measured by others on 53 short product films: something arrives in about 12 frames and leaves in 13, a fade takes about 6, neighbours start 1 to 5 frames apart, and words follow each other after 2 to 12. Fewer than one movement in ten passes its mark. Things leave with easeIn or gentleIn. A calm personal film may be slower. A movement measured from the creator's own reference (mimic.py) comes before these numbers.

Required: board, layout and moments.json. Optional: motionIntensity dial. Safe default: no added movement.
