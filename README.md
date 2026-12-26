# AI-assisted video editing

A skill for [Claude Code](https://claude.com/claude-code) that turns phone clips and one sentence into a finished vertical video.

You say: *"These are from my friend's birthday. Make a short, warm reel that ends on the cake."* Claude looks through the clips, picks the moments, decides a story and shows you a storyboard. You approve it, or send notes. Then you get a preview, and after your approval the full-size film.

## What it can do

- Choose moments from messy phone footage and explain each choice
- Help when you have no idea yet: say "make a cinematic video" and choose from three directions drawn on your own clips, backed by 33 film ideas and 391 short idea cards. Mix them, change them or bring a video you like
- Compare two story ideas before it edits
- Time cuts to a song, or work with the clips' own sound
- Steady shaky shots and change speed smoothly
- Titles, handwriting, painted highlights, circles, ticks and arrows
- Camera moves, including leaning a page in 3D
- Flash, light leak, whip pan and zoom-through cuts, cuts matched on a shape, cuts hidden behind something passing
- Labels that follow a person, titles that sit behind them
- Captions in English and Hindi, after you confirm the words
- Talking to the camera: cut pauses, ums and repeated takes from a list you check, and bring a quiet voice to the usual level for reels
- Captions timed to the voice, below the chin or as large calligraphy behind the head that swishes in and out
- Precise changes: "make the opening faster, keep everything else"
- Learn your taste: give two or three videos you love and say why. It writes a profile you can read and correct, uses it in every film, and learns from what you say about each finished one

It asks before rendering, never changes your original clips and never publishes anything.

## What you need

- Windows 10 or 11, 64-bit. **Mac and Linux are not supported yet**
- Claude Code
- [Python](https://python.org) 3.11 or newer, best 3.13. The setup below brings the rest
- About 8 GB of free space for everything, or 2 GB without the listening and word timing parts

## Install

**As a plugin.** In Claude Code:

    /plugin marketplace add KanavSingla28-k/AI-assisted-video-editing-
    /plugin install ai-video-editor@ai-assisted-video-editing

**Or as a plain skill.** In PowerShell:

    git clone https://github.com/KanavSingla28-k/AI-assisted-video-editing-.git
    New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
    Copy-Item -Recurse "AI-assisted-video-editing-\skills\ai-video-editor" "$HOME\.claude\skills\"

## Setup guide

You need Python and Claude Code first. Start a new Claude Code session and paste this:

> Set up the AI video editor with everything it can use. List every part with its size and source, wait for my yes, then install all of it, run the check, and make the drawn sample film to prove that it works.

Claude lists what your computer lacks and asks once. Then one installer fetches all of it, in the versions the editor was tested with: Node, Shotcut, Remotion, and the models for captions, titles behind people, listening to sound effects and exact word timing. **Allow about 8 GB of space.** Windows may ask you to allow a program. If it stops, ask again and it goes on where it was. The steps are in [setup.md](skills/ai-video-editor/references/setup.md).

## Use

> Make a 15 second reel from C:\Users\me\Videos\Trip. Energetic, ends at the beach.

To give it your taste first:

> Make my creator profile. I love these three videos, and here is why: ...

The profile is a text file, `voice.md`. Something you say about one film is kept as a guess until another film or your own answer confirms it. You can edit it, undo an update, or make a film without it.

Your films, copies of clips and settings stay in the folder `AI Video Editor` in your home folder, apart from the skill. Updating the skill does not touch them.

## Privacy

Rendering, tracking, cut-outs and speech run on your computer. The frames Claude looks at, and the notes it writes, are sent to Anthropic like anything else in Claude Code. If your home folder is synced to a cloud, set `REEL_HOME` to a folder that is not.

## Limits

- Claude cannot hear the film or watch it at normal speed. Do that yourself before you share it.
- Films are 1080 by 1920.
- Person cut-outs can miss thin hair, held objects and people far away.
- Speech recognition makes mistakes, above all in noisy clips.
- Cutting a talking clip has been used on one real recording, in English. Hindi speech, noisy rooms and real repeated takes are not tested, so read the cut list with care.
- The calligraphy font, Script MT Bold, comes with Microsoft Office. Without it, choose the serif font.
- The installer has not yet been run from start to finish on a second computer. Each tool, version and download address in it was checked on the computer it was made on. Please open an issue if a step fails.

## The idea library

`recipes.json` holds 33 ideas for whole films, and `reference-cards.json` holds 391 cards. Each card says in our own words what a short film's idea was, how it unfolds and what your clips would need. The films were made by other people, so their videos, pictures, titles and names are not included. The cards are for learning from an idea, never for copying a film. They were written from still pictures and some will be wrong.

## Licences

The code here is under the [MIT licence](LICENSE). The programs it uses have their own. The main one is **Remotion**: free for individuals, non-profits and companies of up to 3 employees, paid above that. See [licenses.md](skills/ai-video-editor/references/licenses.md). You are responsible for the rights to your music and footage, and for asking the people in it.

## For developers

    cd skills/ai-video-editor
    python -m unittest discover -s scripts -p "test_phase*.py"
    node scripts/check-validator.cjs

`SKILL.md` is the workflow, `references/` the specialist guides, `scripts/` the controller and measuring tools, `engine/` the Remotion renderer, `samples/` drawn test clips. No footage, fonts, models or dependencies are included.
