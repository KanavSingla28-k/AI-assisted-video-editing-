# The controller

## Integrated command and file contract

Start in the skill folder. The editor reads SKILL.md. Use the route in pipeline.md as a single session with the following integrated protocol. It supersedes standalone render instructions. The host handles creative judgment and writes one decision package. The controller owns individual handoffs and generated files. The creator supplies a request and media only.

1. Run python scripts/edit.py --raw "<source folder>" --brief "<request>" with optional repeated --reference "<path>" and --plan-only. Never concatenate the brief into executable shell syntax. Use literal argument quoting. The controller prints workspace/jobs/<unique id>/v001. Each run is distinct.
2. In needs_decisions read brief.json, media.json, sources.json and the actual samples. Apply media-analysis, reference-analysis, audio-analysis and creative-direction. Read the storyboard and transition instructions together. For a request without an idea write understanding/directions.json after moments.json and resume: the controller stops at needs_direction until directions.py records the person's choice in direction.json. Reconcile overlaps and lock the board. Read colour-layout, motion-design, typography and sound-design. Reconcile geometry, cue placement and protected intervals. Apply timeline constraints and write plan.json once. Use examples/phase5-plan.json for structure only.
3. The first resume stops with a storyboard for the creator. The person approves it before anything is rendered. Run python scripts/edit.py --resume "<version directory>". The controller writes each decision list under its specialist filename and compiles the tracks. Validation runs before rendering. No manual copying between stages. A plan-only job ends at planned.
4. For technical_pass read qa.json and inspect the corresponding preview and JPEG. Apply quality-review. Write creative-review.json and report any unverified listening, style or continuity checks. Technical success never implies creator approval.

### Plan JSON

The top level contains project (id, width, height, fps and durationFrames) and decisions (all ten arrays below). Empty optional arrays signal a deliberate omission. Keep rationale in treatment and evidence in listening or influence. Machine-facing arrays use the fields in schemas/timeline.schema.json. Transfer visual motion keys and colour filters to the affected layer before submitting. Track depth follows the order below unless a layer sets z.

| Decision | Format and owner |
|---|---|
| selects | Media analyst and timeline editor produce one video or still layer per scene in board order. Use staged names from sources.json. |
| influence | Reference analyst supplies observed traits, evidence times and exclusions. Empty only without references. |
| listening | Audio analyst records available streams, cues, uncertainty and protected dialogue. |
| treatment | Director records creative intent, constraints and reasons for selections. |
| board | Storyboard supplies scene IDs, absolute starts and durations. Keep transitionIn out of this array. |
| joins | Transition designer supplies sceneId of incoming shot, type and overlapFrames for dissolve and wipe, or type, reason and fallback for flash, leak, whip and zoom. Omit hard cuts. |
| layout | Layout specialist supplies image layers. Apply video fit and grade directly to selects. |
| motion | Motion designer supplies graphics. Write camera and image keys on selects and layout. |
| type | Typography specialist supplies text layers above graphics. |
| mix | Sound designer supplies audio layers. Video is muted unless duplicated on an audio layer. |

The three interpretive lists inform the host's choices. The controller checks their presence and shape, not the truth of creative judgments. Asset paths are checked against raw input hashes. Reference-only files cannot be selected. Inputs with identical content are deduplicated.

### Offline fallback and recovery

For a local assembly run python scripts/edit.py --rough --raw "<folder>" --frames 60 --brief "First two seconds of each clip". This explicitly selects ordered clip openings or stills at 30 fps with available original audio, or silence with --mute. It records the brief without interpreting prose. It excludes decorative tracks, references and music. Use guided mode for creative decisions.

Read state.json for stage, status, attempts and failure detail. events.jsonl records progression. Resume the same directory after a recoverable failure. The operating system releases the job lock on process exit. Valid manifests and matching exports are reused. A changed source, brief or locked plan requires a new job. Restore missing tools locally before resuming. Never download software without permission.

Only audio overruns of at most one frame at normal speed qualify for trimming, twice at most across a timeline. All other invalid instructions return to the responsible skill. At most two render attempts per job. Unusable previews are retained for diagnosis. A broken inspector can recheck an existing matching export after repair. See preview-N.log, render.json and qa.json. Check sampled frames at cuts, midpoint, ends and layer events. Uniform frames and unusually quiet or high mono peaks are warnings. Full decode and stream checks cannot substitute for listening.

The controller reads originals and works on copies. Use trusted project folders. Keep job storage private because it contains copies of selected media, paths and analysis. Do not run the standalone renderer and controller against the same output.
