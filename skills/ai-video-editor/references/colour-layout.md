# colour-layout

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** locked board, selects and treatment → layout.json → motion-design and typography

For each scene map the visible source crop. Cover scales by the larger of canvas width/source width and canvas height/source height. Subtract half the overflow per axis and account for animated zoom. Compare beginning, midpoint, largest zoom and end. Mark faces, fingers, writing, existing subtitles and platform UI as exclusion zones. For uncertain framing use contain or reduce zoom.

Match neutrals and skin before adding a look. Compare adjacent shots with the same object. Use restrained brightness, contrast, saturate or sepia filters on video. Inspect paper whites, skin warmth, shadow detail and banding. Avoid aggressive contrast on already clipped material.

Return filter, fit, safe rectangles, forbidden rectangles, scale ceiling, overlay bounds, layer order and contrast strategy per scene. Start with 8% horizontal, 10% top and 18% bottom clearance when platform guidance is absent. Recheck against the target display. A backing card precedes its text.

## Inputs and tools

Required: board and selects. Ask what the story does with colour: a light that goes out at the turn, warmth that arrives with the answer. If it does nothing, only match the shots, or leave them. A steady grade goes in stories.json as grade, and the storyboard draws it. The picture tracks accept moving blur (0 to 200 pixels), brightness, contrast and saturate (0 to 4, where 1 is unchanged) as keyframes. Use them for a change the viewer should notice, such as colour draining from a memory, and the fixed filter for matching shots. A blurred full picture is enlarged slightly to keep its edges out of view, so check the crop. Beside a flash or a light leak keep bright areas below clipping: the flash strength is chosen from the brightness of both shots.

## The real room

Correct the light and stop. A look over the whole film, such as old cinema, hides the one thing nobody else has: this room, in this light. A strong grade needs a meaning, such as one remembered shot, and then only that shot carries it.
