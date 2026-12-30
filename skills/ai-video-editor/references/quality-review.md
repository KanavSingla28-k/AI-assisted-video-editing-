# quality-review

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** brief, treatment, board, mix, timeline, render and actual MP4 → qa.json → edit-video

Inspect the actual export at mobile size and full resolution where available. Compare first and last frames, shot contacts, transition edges and midpoint, typography extremes, highest zoom and sound cues. Sample adjacent frames on both sides of a defect. Watch at normal speed when possible. Verify story clarity without sound and intelligibility without visuals. Distinguish measured, viewed, heard and unverified checks.

Check decode, frame count, aspect, safe margins, accidental black frames, duplicate holds, cropped subjects, unreadable text, continuity, clicks, masking and sync. Revisit the brief for missing required moments and unwarranted claims. Flag technically valid decoration that distracts from the action.

Write verdict, evidence paths, coverage and defects with scene, frame, expected, observed, severity, owner and retest. Block broken playback, missing requirements and misleading meaning. Mark incomplete listening or playback review conditional. Send taste options separately. After repair compare affected boundaries and confirm protected scenes remain intact.

## The two gates

**Gate 1, technical.** A script checks frame count, black frames, frozen pictures, flashes per second, stereo clipping and sound length. It is in qa.json under gates.gate1.

**Gate 2, visual.** A script looks for exposed background, repeated frames inside an effect and a jump where an effect ends, and draws every frame around every join in preview-N-joins.jpg. Then you look. Open that sheet, cropped into readable parts, and check each item in gate2.lookAt against its question. Enlarge any frame you doubt. A script cannot see a cropped face, a recognisable mirrored edge or a badly aimed zoom.

Write creative-review.json in the job folder: preview (the encoded hash from state.json), viewed (a list of {id, saw} for every scene or text layer in lookAt, saying what you saw, not only that it passed), defects (a list of {time, severity, what, cause, fix, stage, fixed}) and verdict. The controller refuses approval of a preview until every join has been viewed and no serious defect is open. One serious defect blocks the film, whatever else is good. At most 2 repairs per defect, then use the effect's fallback and say so.

Required: the preview, qa.json and the brief. Neither gate listens, plays at normal speed or judges the story. Say that each time.

**Gate 3, story.** After gates 1 and 2, someone who has not seen the editor's reasons judges the film. Run python scripts/critique.py --packet JOB. Give the printed folder to one fresh agent (never a fork, which would know the reasons) and tell it: read only this folder, look at every picture, answer the questions in form.json from the frames with times, at most six points, serious only when the film should not go out without a fix or the creator's decision, no guessing of names, never tell it which direction was chosen, reply with the JSON only. The folder also holds strips of the person's last films and pairs they called their own and generic, all without names. Store the reply with --save JOB reply.json. A weak swap test (own) needs a change to the film or an answer that names what only these clips give it: {"point": "own", "answer": "..."} with --answer. The most generic moment is always named and is no fault by itself: ask whether it is worth changing, and tell the creator which it is. For each serious point either repair the film (at most 2 rounds, then stop and explain) or give the reason with --answer. An answer may quote the creator only if they said it. Tell the creator the main points in plain words, including the ones you disagree with. The preview cannot be approved while the review is missing or a serious point has no answer. The reviewer is still Claude and shares its blind spots. Only the creator accepts a film.

In a job with a director (directed: true in brief.json, every new job) every question the reviewer calls weak or fails needs a change or an answer that names a shot or a second: {"point": "hook", "answer": "..."} with --answer. The preview cannot be approved before that, nor before the director's look and its weak places are answered (creative-direction, Stay with the film). The reviewer never learns the idea and the director does: use two agents.

The cold viewer looks at the preview too, before this review and with another agent (editorial-decisions, The question map).

## Review motion in context

Run python scripts/pace.py JOB. It names up to three passages in which the picture changes much less than in the rest of the film, and movements of unusual length. This is advice: look at each place, then repair it or keep it for a reason. A held moment is often the point of a film. edit.py also prints "Look at this before showing it" with every storyboard and preview: a silent hole, a fade over a sound that was kept, or music left under it. Look at each one before the creator sees the film, and repair it or say why it stays. The strongest moment of a film is never cut apart to hide a join.

During the existing review, watch the sequence muted at delivery size and normal speed when available. Name what caught your eye at each designed accent. Compare with the treatment. Then check with sound for competing accents or a landing that feels late. A sheet alone cannot establish fluidity. Mark unobserved timing or sound conditional.

For each distinct motion pattern and the busiest passage, inspect the lead-in, fastest movement, landing and first settled hold. Check the next cut for a one-frame reset, doubled action, restless captions or competing focal points. Compare repeated uses across the sequence. Mentally remove the effect. If the story, clarity, rhythm and requested style lose nothing, recommend simplification. Preserve intentional repetition and user requirements.

Record distractions in the existing review with timestamp or frame, intended focus, observed problem and smallest repair. For example, if a title steals attention from a decisive gesture, delay the title until the hand clears and recheck reading time. Route to the responsible skill within existing revision limits. Respect approved intervals. Separate taste suggestions from defects that obscure required content.
