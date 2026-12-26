# Reviewing and changing a preview

## Using review mode

Run from the skill folder. Replace PROJECT with a fresh name and JOB with a finished version directory. A job must have technical_pass status.

    python scripts/review.py init PROJECT --job JOB
    python scripts/review.py history PROJECT
    python scripts/review.py approve PROJECT --scenes s0 s2
    python scripts/review.py revise PROJECT --feedback "Change the heading font to sans, remove the rule and keep the ending exactly the same"
    python scripts/review.py select PROJECT --version v001
    python scripts/review.py export PROJECT
    python scripts/review.py accept PROJECT --version v002 --feedback "the creator's approval, word for word"
    python scripts/review.py export PROJECT --version v002 --hd --as "Film name"

A full-size export is refused until that exact preview has been accepted.

Selection controls the default parent and export. Explicit --version targets another saved version without deleting later work. A revision selects the resulting child. A failed revision stays in a pending directory outside history. Check history.json for the selected version, ancestry, events, operations and inherited locks. The preview sheet, QA and proof reside next to each revised video. The master cache under masters has separate proofs. Never silently branch from an earlier version to circumvent an approval. Locks bind the approved version and subsequent descendants. They do not retroactively change existing branches.

## Translating feedback

Accept exact layer IDs from history. Direct phrases include “remove rule”, “set tick volume to 0.35”, “make the music 30% quieter”, “change the heading size to 76” and “keep the ending exactly the same”. A single title can toggle fonts. Ordinal pop-ups refer to distinct pop entrances in start order. A single wipe can become a dissolve with the same overlap. Ambiguous phrases stop for clarification. Match language to actual layer purpose before acting. The local parser is deliberately limited.

For more complex instructions the host identifies the scene from timestamps and timeline content, confirms exclusions, registers approvals and writes a patch outside workspace/reviews. Run revise PROJECT --patch PATH --feedback "original wording". When a patch is supplied it is authoritative, so register locks with approve before applying it. Example patch follows.

    [
      {"id":"heading","set":{"font":"sans","fontSize":76}},
      {"id":"rule","remove":true}
    ]

For a transition use {"transition":"incoming-scene-id","type":"dissolve"} on an existing overlap. Primary footage removal and scene restructuring need a new editorial plan. Motion, image, text, volume, source audio and effect changes use allowed fields on existing layers. A move checks both old and new bounds. A global score crossing a lock cannot be changed wholesale. Reject it and identify the conflict. Render only validated edits.

Shortening, extending, removing or replacing shots, and changing cut effects, now belong to scripts/revise.py. 

## Integrity and tradeoffs

The job's assets and version 1 are copied into a new review project. Media hashes, timeline identity and preview hashes are checked on use. Original source files remain separate. The controller queues Remotion renders. Version selection and writes are serialized per project. History is local and requires the working review folder to remain available.

Each protected scene covers [startFrame, startFrame + durationFrames), including overlap. Compare every decoded YUV frame and the corresponding stereo 48 kHz signed 16-bit PCM samples against the parent at matching resolution. A fresh encode can change pixels outside the edit. If so, reconstruct the affected stream from parent intervals and new intervals with lossless encoding, then repeat the comparisons. Reject publication if any mismatch remains. Neither different resolutions nor compressed MP4 files are expected to share hashes. The first HD baseline is generated from the approved parent timeline and staged assets. A preview alone cannot demonstrate pixel identity with HD.

Lossless protected video can use H.264 High 4:4:4 Predictive. Audio restoration can use ALAC. Some mobile and browser decoders may need a conventional distribution copy. Such a transcode requires a new comparison and cannot inherit a pixel-exact claim automatically.

## Preference memory

Use remember only on explicit future-use instructions. Examples for an authorized request follow.

    python scripts/review.py preferences
    python scripts/review.py remember font --value serif --approved
    python scripts/review.py remember fontSize --value 76 --approved
    python scripts/review.py remember musicVolume --value 0.22 --approved
    python scripts/review.py forget font --approved

A client's choices are kept apart. They are used only by jobs started with the same name, and such a job uses none of the creator's own.

    python scripts/review.py remember font --value sans --client "Shop A" --approved
    python scripts/edit.py --raw "<folder>" --brief "<request>" --client "Shop A"
    python scripts/review.py preferences --client "Shop A"
    python scripts/review.py preferences --all
    python scripts/review.py forget --all --client "Shop A" --approved

A whole look (colour, pace, words, joins) is saved from an agreed direction with python scripts/flavour.py --keep JOB --parts colour words --words "<their exact words>", and removed with review.py forget flavour --approved.

Remember the same name again to change it.

Defaults are local to workspace/preferences.json and are sampled once into a fresh job brief. Supply explicit fields for overrides. A music volume default applies only to MP3 layers without an explicit gain or volume envelope. Existing jobs retain their snapshots.
