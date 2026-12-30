# audio-analysis

Read pipeline.md in this folder for shared rules and job paths. Follow the requested scope.

**Handoff** brief and media → listening.json → creative-direction, storyboard, sound-design

Inventory stream presence, duration, channel layout and sample rate. Decode selected ranges with the configured FFmpeg to PCM for inspection. A stream can be silent. Check channels individually before downmix and flag clipping, noise, missing dialogue or phase cancellation. Inspect quiet and loud windows. Report measured peak separately from perceived loudness.

In integrated jobs read understanding/<file>.json, the listening report, for each song of 5 seconds or more and each clip with music in it. python scripts/listen.py "<job>" makes missing ones. Two programs, songmap.py and Earshot, followed the beat in two ways. listening.state is sure, partly or unsure, and why says the reason. Only a beat with sure true was put in the same place by both. If they were unsure, a third listener (Beat This!, optional) may have helped: third is then true, the state is at most partly, and its bars stay unsure. Never call an unsure beat a beat to the creator. Outside a job run python scripts/songmap.py "<song>" --out "<file.json>", which is one listener only. Plan from sections, energy, quiet places and accents first. changeStrength 1 is the clearest change and values under about 0.3 are only candidates. Bars are counted in fours, which is a guess where sure is false. Record for each cut whether it lands before, on or after the beat. The beat count may be half or double what a listener would tap.

In integrated jobs read understanding/speech.json. For each clip it gives the language, the words with start and end in clip seconds, and sure from 0 to 1. It was written by a program that nobody checked. Treat words under 0.55, names, and anything over music as unknown. It hears nonsense in noisy clips, and mixes up Hindi and Urdu. Never quote it to the creator as fact: ask. Its start and end times run late before a pause, and exact is a point inside the word that is good to about 0.2 s. English clips also have onset when WhisperX is installed: where the word begins, good to about 0.05 s. Use onset first for anything that must land on a word. Use its times to keep a cut out of the middle of a word, and to lower music under speech.

When listening is available, mark complete phrases, breaths, consonant endings, environmental cues, beat groups, phrase changes and silence in source seconds. Confirm recurring accents across multiple bars before inferring tempo. Treat waveform peaks as candidates only. Without listening, mark content and beat confidence unknown. Protect possible dialogue and avoid claiming transcripts or precise beat sync.

Deliver file, stream, source interval, cue type, confidence, protected ranges and mix priority. Keep dialogue intelligibility ahead of discretionary music accents. For silent footage offer a quiet cut or supplied score within usage permissions.

## Inputs

Required: stream facts from media.json. Optional: the song map and signals.json possibleVoice. Safe default without them: cut to the action, protect any possible speech, and record that nobody has listened. For a shot that may change speed, note whether its own sound has a clear action worth bending (steps, an engine, water) or only wind and voices. Voices should not be bent unless the brief is playful.
