# timeline

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** board, joins, layout, motion, type and mix → timeline.json → render

Read schemas/timeline.schema.json, capabilities.json, engine/index.jsx and examples/diary.json. Build version 1 with project, scenes and tracks. Copy locked IDs and absolute frames. Keep one full-scene video or still per scene, ordered chronologically. Stack additional tracks by intended depth. The renderer ignores video width and height. Use image tracks for small still inserts. Do not send unsupported properties.

Resolve each media filename against staged assets and selected hashes. Verify stream type and duration, real video handles, font availability, finite values and no accidental reference media. Keep audio volume keys on audio and transform keys on visuals. Use destination-key easing. Limit opacity to 0–1 and volume to 0–2. Check bounds at motion extremes. Require increasing local keyframes and unique layer IDs.

Use the controller validation against staged assets. Structural success cannot prove framing or source length. Report invalid field, affected scene and owning skill. Fix the decision and regenerate. Never weaken validation to pass a broken edit.

## Newer fields

Joins with type flash, leak, whip or zoom become cutEffect on the incoming scene, with values measured by scripts/effects.py. Never write a cutEffect by hand. Speed lives in the plan's steady entries, not in playbackRate, which stays for constant rates. hold: true on a steady entry changes speed without steadying. z and acrossCuts are allowed on text, image and graphics layers. Required: every decision list, empty ones included. A missing list stops the stage.
