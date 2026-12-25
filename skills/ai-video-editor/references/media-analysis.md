# media-analysis

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** brief → media.json and selects.json → audio-analysis, reference-analysis, creative-direction

Run python scripts/analyze.py --raw "<source>" --no-reference --out "<job>" or replace --no-reference with repeated --reference "<path>" only for supplied references. Keep the scan outside the source tree. Inspect errors, duplicateOf, rotation, actual stream duration and audio availability. Exclude prior exports and nonselected assets. Use staged basenames from sources.json for integrated jobs. Check hashes before reuse.

In integrated jobs also read understanding/signals.json and its sheets. Outside a job run python scripts/intake.py "<source>" and then python scripts/understand.py "<printed folder>" --out "<folder>". The signals are hints: camera moves are dependable, action peaks are wrong about one time in three and miss some small or slow movement, possibleVoice cannot tell words from laughter or traffic. View every clip's sheet before leaving it out. Look closer around each likely moment, at 4 or more frames per second, especially just before and after the planned cut. Watch for people who object to being filmed, readable plates, the person filming in reflections and faces that need permission.

Write moments.json beside signals.json: brief, moments, picks and unused. Each moment has id, file, start, prepare, peak, finish, end, what, people, feeling, quality, camera, subject, sound, roles (hook, build, payoff, breath, ending), confidence (high, medium, low), ifWrong, evidence, and where needed caution and neverAfter. Describe people by clothing or position only. Compare candidates in pairs for one job in the film. Each pick has id, title, job, reason and runnerUp. Give a reason for every clip left out. Then run python scripts/moments.py "<folder>" --media "<clips>" and fix every problem it reports. Selects come from these cards.

Open sheets, then adjacent full samples. Label action onset, contact, release and hold. Rank by story relevance, visibility, usable handles and continuity. Flag focus changes, clipped highlights, baked bars, occlusions, repeated gestures and screen direction. High delta can be a moving hand. Use --focus "<basename>" <start> <end> in a separate output directory around ambiguous action. Inspect the actual frames before claiming precision.

Write selects with source hash, file, inSec, outSec, anchorSec, evidence image, subject exclusion rectangles, crop risk, role, confidence and rejected alternatives. Stills need composition and crop notes. Stills may fill primary scenes in selects. Set durationFrames explicitly. Omit source trim and playback rate for stills. Use the layout list for image overlays only.

## Inputs and what later skills need

Required: the footage, media.json, signals.json. A clip that cannot be read stops the stage. Optional: a reference. Safe default: confidence low when unsure, and say so.

For each likely moment also note on the card, in camera or caution, what an effect would need: which way the camera turns in its first and last half second, where the subject sits in the finished vertical frame, and whether the moment can stand a change of speed. realFps in intake.json is the clip's true frame rate. Slow motion can go down to about 30 divided by realFps and no slower.
