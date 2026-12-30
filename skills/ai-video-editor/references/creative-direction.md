# creative-direction

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** brief, selects, listening, influence → treatment.json → storyboard and design skills

State what the viewer should understand first and feel at the end. Contrast two plausible openings against actual evidence. Choose one and explain what it reveals too soon or leaves intriguing. Define an emotional progression, attention hierarchy, camera restraint and audio perspective. Include a list of effects to omit.

Translate adjectives into observable choices. A reflective diary can hold a completed gesture through a breath. An urgent hook might reveal the result first and shorten setup. Neither permits slicing a required sentence. For minimalist work explicitly permit zero overlays. Read capabilities.json and identify substitutes for unsupported requests. Record impact on intent before substituting. Escalate essential missing footage to the editor.

Supply success criteria that a reviewer can locate in time, such as a readable handwritten goal before the tick. Keep aesthetic hypotheses separate from facts.

## Stay with the film

The director looks twice more, against the idea, the peak and the question map.

1. **Before the storyboard is sent,** once timeline.json exists: python scripts/director.py --look JOB --stills. Give the printed folder to one fresh agent, never a fork. Tell it: you direct short films, read only this folder, film.json says what was meant, look at every picture, be strict but fair, reply with the JSON in form.json only. Do not tell it what you suspect or what the program counted. Store the reply with --save JOB reply.json.
2. Read --show JOB. Change the plan freely, then look again, at most twice. After that show the storyboard and tell the creator what is still open. **When the idea itself is called weak, take another idea** and go back to the card. Do not add a caption, a drawn line or a longer shot to save it: both films that lost a blind test had been mended that way. Store every verdict with --save, also a bad one.
3. **After the preview** the same with --look JOB, on the real frames.

Each weak place gets a change, or --answer with a reason that names a shot or a second: [{"ask": "peak", "answer": "..."}]. "It feels right" is refused. A change is better than a reason when the fix is small. "Count" lines are what the program measured: a number from the idea that no viewer reads or hears, and a turn that changes less than half as much of the picture as the usual cut. They ask, and may be wrong in a dark or quiet film.

A preview with weak places goes to the creator **with the proposed fixes from --show**, in plain words. If they want one, their words reopen the storyboard.

## Build a visual language from the rushes

The film card already holds the idea and its one limit (content-director), the made thing, the sources of colour and lettering, the one movement and the peak (originality). Carry them out and add nothing that competes with them.

Tie the made thing to a frame or time and to a moment that breaks or retires it. Borrow geometry, spacing, colour or rhythm from the clips. A motif can live entirely in framing and cuts. Avoid imposing a house style across unrelated projects.

Sketch a quiet version and an expressive version of the key beat mentally. Choose the one that best serves the brief and explain the gain. Plan where energy builds, where it peaks and how the viewer gets time to absorb the result. For playful work, a deliberately exaggerated accent can carry the peak. Let surrounding beats establish contrast. Respect explicit style requests and cuts-only limits.

## Somebody speaking to the camera

The words are the picture. Use the depth-captions skill as the starting point unless the creator asked for another look. Direct it: name the one thing the viewer should remember, choose the few words that go behind the head so that they tell it on their own, plan where the picture stays quiet, and decide whether the measured palette suits the feeling. Write this in the treatment before the captions are laid out. The two openings to compare are two first big words.

## Inputs and dials

Required: brief, moments.json and the chosen concept in stories.json. Optional: direction.json (the idea the person chose, which leads), influence, song map. Safe default: every dial at 5, reported as a default.

The nine dials travel with the plan, in a treatment entry named dials. They set how strong a chosen effect is, never how many there are:

| Dial | What it changes today |
|---|---|
| energy | For you: how close together turns and payoffs lie. In the program: brightness of a flash. At 2 or less a flash is refused |
| motionIntensity | For you: how strong the few chosen events are. In the program: distance of a whip and depth of a zoom-through. At 2 or less both are refused |
| warmth, texture | Strength of a light leak |
| soundIntensity | Level of the sound made for a speed change |
| pacing, textDensity, humour, polish | Guidance for storyboard, typography and motion. No automatic effect |

If a dial and a wanted effect disagree, the dial wins unless the creator says otherwise. Say in plain words which effects the film does without.
