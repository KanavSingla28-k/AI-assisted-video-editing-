# Setting up

For 64-bit Windows 10 or 11. The editor does not run on Mac or Linux yet.

Only Python 3.11 or newer (python.org, best 3.13) must be there first. One installer brings the rest.

    python scripts/install.py            lists every part, its size, source and licence. Downloads nothing
    python scripts/install.py --yes      gets everything that is missing
    python scripts/setup.py --prepare    makes the private work folder and checks everything
    python scripts/check_install.py      uses each tool once for real, about a minute

Show the person the list and wait for a clear yes to it. The yes also accepts the licence terms of the programs, so name Remotion's: free for companies of up to 3 people. Run the second command in the background, because it can take half an hour or more. Windows may ask for permission for Node, Shotcut or Python. Only the person can answer that.

| Part | Without it |
|---|---|
| node, browser, shotcut, packages, remotion | No films |
| cutouts | No titles or drawings behind people |
| speech | No captions, no talking clips |
| hearing | No new sound effects. Only the built-in ones |
| words | Captions can be a little early or late. English only in any case |

It is finished when setup.py ends with "Ready, with every part." and check_install.py with "Every tool was used and works." If something fails, read what it printed and run the installer again: it goes on with what is missing. To get only some parts, name them: `python scripts/install.py --yes speech cutouts`.

After Node was installed for the first time, start a new Claude Code session. Then prove it with a drawn sample film. No footage or approval is needed:

    python scripts/demo.py cuts

What setup cannot bring: the calligraphy font Script MT Bold, which comes only with Microsoft Office (the serif font takes its place), and Openverse, which needs no installation but an internet connection when sounds are searched.

## Different places

Set these before running, if something is installed elsewhere:

| Setting | Points to |
|---|---|
| REEL_HOME | The private work folder. Choose one outside OneDrive for client footage |
| REEL_MODULES | A node_modules folder with Remotion 4.0.410 |
| REEL_BROWSER | chrome.exe or msedge.exe |
| REEL_FFMPEG | ffmpeg.exe, with ffprobe.exe beside it |
| REEL_FONTS | A folder with georgia.ttf and arialbd.ttf |
