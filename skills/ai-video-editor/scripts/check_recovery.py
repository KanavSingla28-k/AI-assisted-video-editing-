"""Stop the editor for real at each stage, then resume, and prove nothing was lost. Uses the bundled samples only.

  python scripts/check_recovery.py [stage ...]      default: every stage

The whole program is killed, as in a power cut. The finished film must match an uninterrupted one frame by frame.
"""
import json, os, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
import edit, gates, sample_effects

# Name: the line to wait for, seconds to let it work, and how many times in a row to stop there.
STOPS = {'start': ('edit-video running', .1, 1), 'scan': ('media-analysis running', 1.5, 1), 'render': ('render running', 6, 3), 'check': ('quality-review running', 1.5, 1)}
# These two stop before any render, in a job that has steadied shots and waits for a storyboard approval.
PLANNED = {'steady': ('media-analysis running', 4, 2), 'board': ('timeline running', 1.5, 2)}


def running(job):
    """Programs still working on this job after it was stopped."""
    seen = subprocess.run(['powershell', '-NoProfile', '-Command', "Get-CimInstance Win32_Process | Where-Object {$_.Name -in 'node.exe','ffmpeg.exe','chrome.exe'} | ForEach-Object {$_.CommandLine}"], capture_output=True, text=True).stdout
    return [x for x in seen.splitlines() if job.parent.name in x]


def go(args, stop=None, parts=None):
    p = subprocess.Popen([sys.executable, '-u', 'scripts/edit.py', *args], env=dict(os.environ, **({'VIDEO_SECTIONS': parts} if parts else {})), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    lines = []
    for line in p.stdout:
        lines.append(line.strip())
        if stop and lines[-1] == stop[0]:
            time.sleep(stop[1])
            p.kill()
            p.wait()
            return lines, True
    p.wait()
    return lines, False


def planned(stage=None):
    """Stop a job while it steadies shots, or while it draws the storyboard, and return what it made."""
    lines, _ = go(['--raw', 'samples/effects', '--brief', f'Recovery check {stage}'])
    job = Path(lines[0])
    brief, state = edit.load(job/'brief.json'), edit.load(job/'state.json')
    edit.save(job/'brief.json', dict(brief, review=True))   # samples normally skip the storyboard
    edit.save(job/'state.json', dict(state, briefHash=edit.digest(job/'brief.json')))
    edit.save(job/'plan.json', sample_effects.plan())
    for i in range(PLANNED[stage][2] if stage else 0):
        _, cut = go(['--resume', str(job)], PLANNED[stage])
        assert cut, f'{stage}: the program finished before it could be stopped'
        time.sleep(1.5)
        assert not running(job), f'{stage}: still running after the stop'
        assert (job/'steady.json').exists() == (stage == 'board') or i, f'{stage}: stopped at the wrong moment'
        assert edit.load(job/'state.json')['status'] == 'running'
        assert not (job/'storyboards.json').exists(), f'{stage}: the storyboard was already finished'
    go(['--resume', str(job)])
    state = edit.load(job/'state.json')
    assert state['status'] == 'awaiting_storyboard_approval' and not list(job.glob('preview-*')), f"{stage}: {state['status']} {state.get('error')}"
    pages = edit.load(job/'storyboards.json')
    assert len(pages) == 1 and len(list(job.glob('storyboard-*.html'))) == 1, f'{stage}: more than one storyboard page'
    clips = {n: gates.read(job/'assets'/n, (90, 160)) for n, m in edit.load(job/'steady.json').items() if m['kind'] == 'video'}
    return pages[0]['rows'], clips, state


def film(stage=None):
    with tempfile.TemporaryDirectory() as parts: return whole_film(stage, parts)   # nothing may be reused from another run


def whole_film(stage, parts):
    lines, cut = go(['--rough', '--mute', '--frames', '40', '--raw', 'samples/clips', '--brief', f'Recovery check {stage}'], STOPS.get(stage), parts)
    job, notes, begun = Path(lines[0]), [], time.time()
    if stage:
        times = STOPS[stage][2]
        for i in range(times):
            assert cut, f'{stage}: the program finished before it could be stopped'
            time.sleep(1.5)
            left = running(job)
            assert not left, f'{stage}: still running after the stop: {left[0][:120]}'
            json.loads((job/'state.json').read_text(encoding='utf8'))
            lines, cut = go(['--resume', str(job)], STOPS[stage] if i+1 < times else None, parts)
    state = edit.load(job/'state.json')
    assert state['status'] == 'technical_pass', f"{stage}: {state['status']} {state.get('error')}"
    return job/state['preview'], state


def main():
    os.chdir(edit.root)
    asked = sys.argv[1:] or [*STOPS, *PLANNED]
    stages, early = [s for s in asked if s in STOPS], [s for s in asked if s in PLANNED]
    bad = 0
    if early:
        with ThreadPoolExecutor(2) as crew:
            want, *jobs = [crew.submit(planned, s) for s in (None, *early)]
            rows, clips, _ = want.result()
            for stage, job in zip(early, jobs):
                try:
                    r, c, state = job.result()
                    assert r == rows, 'the storyboard is different'
                    assert c.keys() == clips.keys() and all(c[k].shape == clips[k].shape and np.abs(c[k].astype(int)-clips[k]).max() == 0 for k in c), 'a steadied shot is different'
                    print(f"{stage}: stopped {PLANNED[stage][2]} time(s), resumed, same storyboard and {len(c)} steadied shots", flush=True)
                except AssertionError as e:
                    bad += 1
                    print(f'{stage}: FAILED. {e}', flush=True)
    if not stages: sys.exit(bad)
    whole, _ = film()
    want = gates.read(whole, (180, 320))
    # Two at a time. Renders wait for each other anyway.
    with ThreadPoolExecutor(2) as crew:
        for stage, job in [(s, crew.submit(film, s)) for s in stages]:
            try:
                out, state = job.result()
                got = gates.read(out, (180, 320))
                assert got.shape == want.shape and np.abs(got.astype(int)-want).max() == 0, 'the film is different'
                print(f"{stage}: stopped {STOPS[stage][2]} time(s), resumed, same film. Failures counted: {len(state['failures'])}, interruptions: {state.get('interrupted', 0)}", flush=True)
            except AssertionError as e:
                bad += 1
                print(f'{stage}: FAILED. {e}', flush=True)
    sys.exit(bad)


if __name__ == '__main__':
    main()
