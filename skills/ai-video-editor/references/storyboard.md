# storyboard

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** treatment, selects, listening → board.json → transitions, colour-layout, motion-design, typography, sound-design

Give every scene a stable ID, purpose, source and handles, output interval, action anchors, audience focus, proposed text, sound cue, protected interval, exit motivation and fallback. Sketch continuity across eyelines, movement, hand positions and lighting. A repeated action must add information. Let a reveal register before cutting away.

The creator reviews the storyboard before anything is rendered. For every shot put sceneId, title, what (what is seen, in plain words), job (why it is here), ifRemoved, joins (how it follows the last shot) and, where a real choice is theirs, ask, in a treatment entry named shots. The controller draws the page with exact times and pictures. Describe only what is visible after cropping. Under the bar of shots the page draws a thin line for each question of the map, from where it opens to where it is answered. Before you send the page, let the cold viewer look and settle every "Ask yourself" (editorial-decisions, The question map). Ask few questions and only ones that would change the film.

Handheld phone footage gets steadied: set steady to true on the concept in stories.json, and the controller makes a steadied, cropped copy of each shot before drawing the storyboard. Leave it off only when the shake is wanted. Pictures cannot show steadiness, so tell the creator to judge it in the preview.

Plan with hard cuts first. Reserve time for readable text, silent reaction, complete dialogue and any incoming overlap. Quantize cumulative boundaries once. Compute each length from adjacent boundaries. Reconcile the total with the brief and identify expendable holds if long. Avoid stretching every shot equally.

Mark absolute anchors and flexible beats. After transitions propose overlaps, revise the board once and lock timing before design. If a locked beat moves, invalidate its dependent cues. A source tick at 1.8s with trim 0.5s and speed 1 lands 39 frames after the scene starts at 30 fps.

## Inputs and effects on the page

Required: the chosen concept and moments.json. At the opening, the turn and the payoff name the event: what is seen or heard there. The rest stays simple, with straight cuts at normal speed. The controller draws each cut effect as a short row of approximate pictures, marks the aim of a zoom, and draws the speed of a ramp as a line. In the shots entry write effect, one plain sentence saying why this cut has it. Cut effects never change a cut time. Pictures cannot show how a movement feels or sounds, so say which effects the creator should judge in the preview.
