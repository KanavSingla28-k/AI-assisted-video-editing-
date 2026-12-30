# Licence review

Checked 2026-12-26 against the licence files or official pages named here. This is a plain summary, not legal advice. For a paid client or a company, ask someone qualified.

## Can I sell a film made with this?

| Part | Licence | A film for yourself or a client | Selling this editor itself |
|---|---|---|---|
| Remotion 4.0.410 | Its own licence (LICENSE.md in its repository) | Free, also for paid work, for a person, a non-profit, or a company of up to 3 employees. A larger company needs a paid licence. For a larger client, check the Remotion FAQ first | Not allowed to sell or relicense a changed copy of Remotion |
| React 18.3.1 | MIT | Yes | Yes, with its notice |
| Shotcut's FFmpeg | GPL version 3, with x264 and x265 | Yes. It is a separate program and does not affect the film | Do not bundle it without following the GPL. Let each user install Shotcut |
| Chrome | Google's terms | Yes, as an installed program | Do not bundle it |
| whisper.cpp model `ggml-small.bin` (speech) | MIT | Yes | Yes, with its notice |
| MODNet model `modnet.onnx` (person cut-outs) | Apache 2.0, for code and models, says its README and LICENSE | Yes | Yes, with its notice |
| ONNX Runtime 1.32.0 | MIT | Yes | Yes, with its notice |
| Openverse sound effects (scripts/sfx.py) | Only CC0, public domain and CC BY are searched. Each file's licence, author and page are kept with it | Yes. A CC BY sound needs its credit line where the film is posted. sfx.py --report prints them. Uploaders name the licence themselves, so open the page before paid work | Do not bundle the sounds |
| Earshot (optional, hears and makes sounds) | MIT. Its listening models have their own terms: check them before selling | Yes. The sounds it makes are yours to use, says its README | Let each user install it |
| Beat This! (optional, finds the beat) | MIT, and the project says the same for its model | Yes | Let each user install it |
| WhisperX 3.8.6 (optional, finds where words begin) | BSD 2-clause. It brings other packages with their own licences. Its English model comes from torchaudio (MIT): check the model's terms before selling | Yes | Let each user install it |
| Motionmaxxing (three curves and usual lengths of movements) | Apache 2.0. No files copied, only the numbers, credited in engine/index.jsx and scripts/pace.py | Yes | Yes, with the credit |
| Cinetic Studio, reanimate | MIT. Only an idea each, written anew in scripts/pace.py and scripts/mimic.py | Yes | Yes |
| numpy, scipy, Pillow, jsonschema | BSD, BSD, MIT-CMU, MIT | Yes | Yes, with their notices |
| Georgia, Arial, Nirmala UI | Come with Windows | Microsoft treats text drawn into a picture or video like any graphic. The font files must not be given away | Never include the font files. Each computer uses its own |
| Impact, Georgia Italic | Come with Windows | As above | As above |
| Caveat, Kalam, Courier Prime, DM Serif Display, Barlow Condensed, Stardos Stencil, VT323, Yatra One, Anton (typefaces/) | SIL Open Font License 1.1, each with its licence file beside it. Downloaded 2026-12-27 from the google/fonts repository | Yes | Yes, with the licence files. Do not sell the fonts by themselves |
| Script MT Bold (calligraphy) | Comes with Microsoft Office | As above, and check that your Office edition allows commercial use | Never include the font file. Without it, use serif |
| `pop.wav`, `impact.wav`, `samples/`, the handwriting | Made in this project | Yes | Yes |

## What you must clear yourself

- **Music.** Buying or streaming a song does not give the right to post it with a video. Get a licence, use the platform's own licensed copy, or go without.
- **People.** Ask anyone who can be recognised before publishing.
- **Your Windows and Office edition.** Some home and student editions limit commercial use. For paid work, check yours, or use a font with an open licence.

## Before each paid job

1. How many employees does the company that makes the film have? More than 3 needs a paid Remotion licence.
2. Is every song, clip, logo and font in ASSETS.md with a clear permission? The delivery package prints what is missing.
3. Did the client agree that frames Claude looks at are sent to Anthropic?
4. Is the footage outside OneDrive?

Prices and terms change, and Remotion has announced small changes for version 5. Check again before updating it.

Sources: [Remotion licence](https://github.com/remotion-dev/remotion/blob/main/LICENSE.md), [Remotion licence FAQ](https://www.remotion.dev/docs/license/faq), [Microsoft font FAQ](https://learn.microsoft.com/typography/fonts/font-faq) (read as a search summary), [MODNet](https://github.com/ZHKKKe/MODNet), [whisper.cpp models](https://huggingface.co/ggerganov/whisper.cpp), [ONNX Runtime](https://pypi.org/project/onnxruntime/).
