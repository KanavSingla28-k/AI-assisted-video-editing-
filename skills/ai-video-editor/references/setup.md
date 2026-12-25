# Setting up

For 64-bit Windows 10 or 11. The editor does not run on Mac or Linux yet.

Ask before each download. Name the program, where it comes from and its size as the page shows it. Then check again with `python scripts/setup.py`.

| Needed | Where from | Notes |
|---|---|---|
| Python 3.11 or newer | python.org | Tested with 3.13 |
| Node 18 or newer, with npm | nodejs.org | |
| Google Chrome or Microsoft Edge | Usually there already | Draws the film |
| Shotcut | shotcut.org | Its video tools (FFmpeg) and speech program are used. Any full FFmpeg with libx264 also works, but then speech is not available |
| Georgia and Arial Bold | Come with Windows | Used from Windows, never copied into a package |

Then, from the skill folder:

    python scripts/setup.py --prepare

This makes the private work folder and prints where it is. It will still list what is missing. Next, with permission (Remotion and its parts take several hundred MB):

    python -m pip install -r requirements.txt
    npm ci --prefix "<work folder>"
    python scripts/setup.py

Check it with a drawn sample film. No footage or approval is needed:

    python scripts/demo.py cuts

## Optional models

Both run on this computer only.

    python scripts/get_models.py                  shows size and source
    python scripts/get_models.py cutouts --yes    titles behind people, 26 MB
    python scripts/get_models.py speech --yes     words and captions, 488 MB

## Different places

Set these before running, if something is installed elsewhere:

| Setting | Points to |
|---|---|
| REEL_HOME | The private work folder. Choose one outside OneDrive for client footage |
| REEL_MODULES | A node_modules folder with Remotion 4.0.410 |
| REEL_BROWSER | chrome.exe or msedge.exe |
| REEL_FFMPEG | ffmpeg.exe, with ffprobe.exe beside it |
| REEL_FONTS | A folder with georgia.ttf and arialbd.ttf |
