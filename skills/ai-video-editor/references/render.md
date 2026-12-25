# render

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** validated timeline → preview.mp4 and render.json → quality-review

Run from the skill folder. Run python scripts/setup.py to verify the installed dependencies. Jobs have isolated props and staged assets. The controller queues local renders. Use a new relative output path. Never overwrite an approved export.

For integrated jobs run python scripts/edit.py --resume "<version directory>". It renders only an approved storyboard. For the full-size film use --export after the creator approves the preview, or review.py export with --hd for a revised version. Never start a render another way. Check exit code and probe actual video frame count, dimensions, frame rate, duration and expected audio. A short AAC tail can extend container duration. Compare video frames against project duration.

Record timeline and output hashes, render scale, paths, tool versions, probes and errors. Classify missing software, invalid source, font issue, decode failure or composition error before retrying. Ask before any software download or installation. Never substitute a stale render.

## After the render

The controller runs quality gates 1 and 2 itself. gate_failed means a serious fault was measured: read error in state.json, return it to the stage it names and do not send the preview. Render one film at a time and keep other heavy work off the computer, because a browser page can crash when memory runs short. The controller then tries once more.

Required: an approved storyboard and a valid timeline. There are no optional inputs or defaults here.
