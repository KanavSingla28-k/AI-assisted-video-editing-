"""The job controller. Every film goes through here."""
import argparse, io, wave, hashlib, json, math, os, shutil, subprocess, sys, time, uuid
from pathlib import Path
from fractions import Fraction
from array import array
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageStat, ImageDraw
import jsonschema
from analyze import run, frame
from runtime_paths import home, root, modules, cli, chrome, ff, fonts
from preferences import preferences, apply_defaults
import analyze
import card, cutouts, directions, drawing, effects, flavour, follow, gates, ideas, intake, listen, original, overlays, parts, sections, sfx, speech, steady, storyboard, typefaces, taste, understand, voice

jobs=home/'workspace/jobs'

roles=dict(zip('brief selects influence listening treatment board joins layout motion type mix timeline render qa'.split(),
 'edit-video media-analysis reference-analysis audio-analysis creative-direction storyboard transitions colour-layout motion-design typography sound-design timeline render quality-review'.split(),strict=True))
def require(test,msg):
    if not test: raise ValueError(msg)
def load(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,data):
    temp=p.with_suffix('.tmp')
    temp.write_text(json.dumps(data,indent=2,allow_nan=False),encoding='utf8')
    temp.replace(p)
def digest(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def check():
    shared=(root/'references').is_dir()
    for n in roles.values():
        # In the shared skill the specialist guides are files in references.
        guide=root/'references'/(n+'.md') if shared else root/'.claude/skills'/n/'SKILL.md'
        if shared and n=='edit-video':continue
        require('# '+n+'\n' in guide.read_text(encoding='utf8'),'Missing guide '+n)
    for p in [cli,chrome,fonts/'georgia.ttf',fonts/'arialbd.ttf']:
        require(p.is_file(),f'Missing {p}')
    for tool in ['ffprobe','ffmpeg']:run(tool,'-version')
    require(shutil.which('node'),'Node missing')
    require(shutil.disk_usage(home).free>512*1024**2,'Low disk space')
    return {n:load(modules/n/'package.json')['version'] for n in ['remotion','react','@remotion/cli']}

def inventory(job,b):
    for src in [b['raw'],*b['references']]:
        p=Path(src)
        require(p.exists() and not p.is_relative_to(job),f'Invalid source {src}')
    cmd=[sys.executable,'scripts/analyze.py','--raw',b['raw'],'--out',str(job)]
    for ref in b['references']: cmd+=['--reference',ref]
    if not b['references']:cmd+=['--no-reference']
    result=subprocess.run(cmd,capture_output=True,text=True,timeout=1800)
    if result.returncode: raise ValueError((result.stdout+result.stderr)[-1500:] or 'No supported media')
    items=load(job/'media.json')
    for ref in b['references']:
        require(any(m['role']=='reference' and Path(m['file']).is_relative_to(ref) for m in items),'Empty reference')
    return items

def stage(job,items):
    public=job/'assets'
    (public/'fonts').mkdir(parents=True,exist_ok=True)
    lettering=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts/SCRIPTBL.TTF'     # calligraphy, only where Office put it
    more=[lettering.with_name(n) for n in ('SCRIPTBL.TTF','impact.ttf','georgiai.ttf')]
    for src in [fonts/'georgia.ttf',fonts/'arialbd.ttf',*(p for p in more if p.is_file()),*map(typefaces.path,typefaces.ALL)]:
        dst=public/'fonts'/src.name
        if not dst.exists():shutil.copyfile(src,dst)
        require(digest(dst)==digest(src),'Font mismatch')
    assets={}
    for m in items:
        src=Path(m['file'])
        require(digest(src)==m['sha256'],f'Source changed: {src}. Start a new version')
        if m['role']!='raw' or 'duplicateOf' in m:continue
        name=src.name
        if name.lower() in {s.lower() for s in assets}:name=m['sha256'][:16]+src.suffix
        dst=public/name
        require(dst.resolve().parent==public.resolve() and not dst.is_symlink(),'Unsafe staging path')
        if not dst.exists():
            # Copied under another name first, so a copy cut short is never taken for the real one.
            part=public/(name+'.part')
            with src.open('rb') as f,part.open('wb') as g:shutil.copyfileobj(f,g)
            part.replace(dst)
        require(digest(dst)==m['sha256'],f'Damaged staged file {name}')
        assets[name]=m
    require(any(x['kind'] in ('video','still') for x in assets.values()),'At least one video or still required')
    return assets

def study(job,assets):
    # Hints for choosing moments. The creative step still has to look and listen.
    out=job/'understanding'
    if any(m['kind']=='video' for m in assets.values()):understand.run(job/'assets',out)
    for x in listen.study(job,assets):print(x,flush=True)
    if any(m['kind']=='video' and stream(m,'audio') for m in assets.values()):speech.run(job/'assets',out/'speech.json')

def catalogue(job):
    # Every media file a timeline may use, by path: the scanned sources and the steadied copies made from them.
    made=load(job/'steady.json') if (job/'steady.json').exists() else {}
    kit=load(job/'bundled.json') if (job/'bundled.json').exists() else {}
    effects_=load(job/'sfx-sounds.json') if (job/'sfx-sounds.json').exists() else {}
    cut=load(job/'cutouts.json') if (job/'cutouts.json').exists() else {}
    loud=load(job/'voice.json') if (job/'voice.json').exists() else {}
    held=load(job/'held.json') if (job/'held.json').exists() else {}
    # Frozen frames of a clip, and pictures drawn over one.
    still=load(job/'drawn/files.json')['files'] if (job/'drawn/files.json').exists() else {}
    still=[dict(kind='still',file=str(job/'drawn/out'/n),sha256=m['sha256'],streams=[],format={}) for n,m in still.items()]
    return {m['file']:m for m in [*load(job/'media.json'),*made.values(),*kit.values(),*effects_.values(),*cut.values(),*loud.values(),*held.values(),*still]}

def approvals(job):
    return load(job/'approvals.json') if (job/'approvals.json').exists() else {}

def approve(job,state,kind,words,version,repairs=False):
    # Record the creator's own words against the exact thing they saw.
    from datetime import datetime,timezone
    given=approvals(job)
    note=dict(words=words.strip(),time=datetime.now(timezone.utc).isoformat())
    require(note['words'],'Quote the approval the creator gave')
    require(load(job/'brief.json').get('review'),'This job has no approval steps')
    require(not repairs or kind=='storyboard' and (job/'plan.json').exists(),'Small repairs are allowed together with a storyboard')
    if kind=='storyboard':
        require(state.get('status')=='awaiting_storyboard_approval','No storyboard is waiting for approval')
        shown=load(job/'storyboards.json')[-1]
        require(version==shown['version'],f"The current storyboard is version {shown['version']}")
        if (job/'plan.json').exists():require(digest(job/'plan.json')==shown['key'],'The plan changed after this storyboard was made. Show the new one first')
        given['storyboard']=dict(note,version=version,key=shown['key'],timelineHash=state['timelineHash'],**(dict(repairs=[]) if repairs else {}))
        try:ideas.away(job)
        except (ValueError,OSError,KeyError) as e:print(f'The unused ideas were not written in the notebook: {e}',flush=True)
    else:
        require(state.get('status')=='technical_pass' and digest(job/state['preview'])==state['encoded'],'No checked preview is waiting for approval')
        qa=load(job/'qa.json') if (job/'qa.json').exists() else {}
        if 'gates' in qa:
            left=gates.viewed(qa,load(job/'creative-review.json') if (job/'creative-review.json').exists() else None,state['encoded'])
            if qa['gates'].get('story'):
                import critique
                left+=critique.left(job,state['encoded'])
                if load(job/'brief.json').get('directed'):
                    import director
                    left+=director.left(job,state['encoded'])
            require(not left,'; '.join(left))
        given['preview']=dict(note,file=state['preview'],sha256=state['encoded'],timelineHash=state['timelineHash'])
    save(job/'approvals.json',given)

def add_references(job,state,files,words):
    # A video or picture they bring after the job has begun. The clips must still be the ones already scanned.
    b=load(job/'brief.json')
    require(words.strip(),"Quote the person's own words")
    require(b['mode']=='guided','Only a guided job can use a reference')
    require(digest(job/'brief.json')==state['briefHash'] and digest(job/'media.json')==state.get('manifest'),'The job was changed by hand')
    require('storyboard' not in approvals(job),'The storyboard is already approved. Reopen it first')
    new=[str(p.resolve()) for p in files]
    names=[Path(x).name.lower() for x in b['references']+new]
    require(all(Path(x).is_file() for x in new) and len(set(names))==len(names),'Each reference must be a file with a name of its own')
    require(not any(Path(x).is_relative_to(b['raw']) or Path(x).is_relative_to(b['source']) for x in new),'That file is among the clips of this film')
    old=load(job/'media.json')
    items=list(old)
    # Only the new files are looked at. The clips and their sheets stay as they are.
    for x in new:
        try:item=analyze.scan(Path(x),'reference',job,None,{m['sha256']:m['file'] for m in old if 'duplicateOf' not in m})
        except (subprocess.SubprocessError,OSError,StopIteration) as e:raise ValueError(f'{Path(x).name} cannot be read as a video or picture') from e
        require('duplicateOf' not in item,f'{Path(x).name} is already in this job')
        require(item['kind'] in ('video','still'),'A reference is a video or a picture')
        items.append(item)
    save(job/'media.json',items)
    save(job/'brief.json',dict(b,references=b['references']+new,added=b.get('added',[])+[dict(files=new,words=words.strip())]))
    state.update(briefHash=digest(job/'brief.json'),manifest=digest(job/'media.json'))
    save(job/'state.json',state)
    for x in items[len(old):]:print('Look at',job/x['sheet'],'and write its card')

def note(job,state,words,version=None):
    # What they asked for between two storyboards. The pages show what changed, and only this says why.
    from datetime import datetime,timezone
    require(words.strip(),"Quote the person's own words")
    shown=load(job/'storyboards.json') if (job/'storyboards.json').exists() else []
    require(version is None or version in [x['version'] for x in shown],'There is no storyboard with that number')
    at=dict(storyboard=version) if version else dict(preview=state['preview']) if state.get('status') in ('technical_pass','gate_failed') else dict(storyboard=shown[-1]['version']) if shown else dict(stage=state.get('stage'))
    with (job/'notes.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(dict(at,words=words.strip(),time=datetime.now(timezone.utc).isoformat()),ensure_ascii=False)+'\n')

def notes(job):
    p=job/'notes.jsonl'
    return [json.loads(x) for x in p.read_text(encoding='utf8').splitlines() if x.strip()] if p.exists() else []

def reopen(job,state,words):
    # Cuts or order must change after approval: keep the evidence and go back to the storyboard.
    given=approvals(job)
    require('storyboard' in given and words.strip(),'Nothing to reopen, or the request was not quoted')
    past=load(job/'approvals-past.json') if (job/'approvals-past.json').exists() else []
    save(job/'approvals-past.json',past+[dict(given,reopenedBecause=words.strip())])
    (job/'approvals.json').unlink()
    state.update(status='reopened',encoded=None,attemptsBefore=state['attempts'])
    for k in ('planHash','timelineHash','preview'):state.pop(k,None)
    save(job/'state.json',state)

def export(job,state,name):
    # Full size, and only from the preview the creator accepted.
    import re
    require(re.fullmatch(r'[\w][\w ()-]*',name),'Use a plain file name')
    ok=approvals(job).get('preview')
    require(ok,'The creator has not approved the preview')
    require(state.get('status')=='technical_pass' and ok['sha256']==state['encoded']==digest(job/ok['file']) and ok['timelineHash']==state['timelineHash']==digest(job/'timeline.json'),'The approved preview is no longer the current one')
    out=home/'output'/(name+'.mp4')
    require(not out.exists(),'That export name is taken')
    t=load(job/'timeline.json')
    items=catalogue(job)
    for n,p in load(job/'sources.json').items():require(digest(job/'assets'/n)==items[p]['sha256'],'Staged media changed: '+n)
    master=job/f"master-{state['attempts']}.mp4"
    if not (master.exists() and (job/'master-qa.json').exists() and load(job/'master-qa.json')['technical']['sha256']==digest(master)):
        part=job/f'master-{uuid.uuid4().hex[:8]}.mp4'
        render(job,t,part,1)
        qa=inspect(part,t,1)
        part.replace(master)
        save(job/'master-qa.json',qa)
    require(gates.loud(load(job/'master-qa.json')) is None,gates.loud(load(job/'master-qa.json')) or '')
    out.parent.mkdir(exist_ok=True)
    with master.open('rb') as i,out.open('xb') as o:shutil.copyfileobj(i,o)
    require(digest(out)==digest(master),'Export copy mismatch')
    print('Exported',out,flush=True)
    try:original.remember()
    except (ValueError,OSError,KeyError,subprocess.SubprocessError) as e:print(f'The film is exported, but was not added to the memory of films: {e}',flush=True)
    import learn
    learn.remind(load(job/'brief.json').get('client'))

def stream(m,kind):
    return next((s for s in m['streams'] if s['codec_type']==kind),None)

def rough(assets,brief):
    # Transparent fallback. No semantic inference from the brief.
    scenes=[]; clips=[]; sound=[]; cursor=0
    for name,m in assets.items():
        if m['kind'] not in ('video','still'):continue
        video=stream(m,'video')
        length=brief['frames'] if m['kind']=='still' else min(brief['frames'],math.floor(float(video.get('duration',m['format']['duration']))*30))
        require(length>0,'Video too short')
        sid='s'+str(len(scenes)+1)
        scenes.append(dict(id=sid,startFrame=cursor,durationFrames=length))
        clip=dict(sceneId=sid,startFrame=cursor,durationFrames=length,file=name)
        clips.append(dict(clip,id=sid+'-video'))
        audio=stream(m,'audio')
        if audio and not brief['mute']:
            count=min(length,int(float(audio.get('duration',m['format']['duration']))*30))
            if count:sound.append(dict(clip,id=sid+'-audio',volume=.8)|{'durationFrames':count})
        cursor+=length
    return dict(selects=clips,influence=[],listening=[dict(file=n,audio=bool(stream(m,'audio'))) for n,m in assets.items()],
        treatment=[dict(style='ordered source openings, hard cuts only'),dict(shots=[dict(sceneId=c['sceneId'],what='The opening of '+c['file'],job='Shows the clip in folder order') for c in clips])],board=scenes,joins=[],layout=[],motion=[],type=[],mix=sound)

def compile_edit(d,project,assets,job,asset_dir=None):
    scenes=[dict(s) for s in d['board']]
    require(scenes and d['selects'],'Missing board or selects')
    ids=[s['id'] for s in scenes]
    for join in d['joins']:
        i=ids.index(join['sceneId'])
        require(i>0 and not {'transitionIn','cutEffect'}&set(scenes[i]),'Invalid join')
        if 'effect' in join:scenes[i]['cutEffect']=join['effect']
        else:scenes[i]['transitionIn']={k:join[k] for k in ('type','overlapFrames',*(('strokes','thickness','seed') if join['type']=='brush' else ()))}
    require('transitionIn' not in scenes[0],'First scene cannot transition in')
    for i,s in enumerate(scenes):
        require(i<2 or s['startFrame']>=scenes[i-2]['startFrame']+scenes[i-2]['durationFrames'],'Triple overlap')
    tracks=[]
    for key,kind in [('selects','visual'),('layout','image'),('motion','graphics'),('type','text'),('mix','audio')]:
        layers=d[key]
        if layers:tracks.append(dict(id=key,kind=kind,layers=layers))
    t=dict(version=1,project=project,scenes=scenes,tracks=tracks,**({'groups':d['groups']} if d.get('groups') else {}))
    schema=load(root/'schemas/timeline.schema.json')
    schema['$defs']['layer']['additionalProperties']=False
    schema['$defs']['layer']['properties'].update(shadow={'type':'boolean'},radius={'type':'number'},align={'enum':['left','center','right']},letterSpacing={'type':'number'},outline={'type':'number','minimum':0,'maximum':20})
    jsonschema.Draft202012Validator(schema).validate(t)
    require(project['width']%4==project['height']%4==0,'Half scale requires dimensions divisible by four')
    require([l['sceneId'] for l in d['selects']]==ids,'Use one ordered primary clip per scene')
    repairs=[]
    for track in tracks:
        kind=track['kind']
        for l in track['layers']:
            for side in ['entrance','exit']:
                preset=l.get(side,{}).get('preset','none')
                if kind=='audio':require(preset in ['fade','none'],'Only audio fades supported')
                if preset=='draw':require(l.get('shape') in ['check','underline','arrow','paint','pen','brush'] or kind=='image' and l.get('strokes'),'Unsupported draw')
            for prop,keys in l.get('keyframes',{}).items():
                require((kind=='audio')==(prop=='volume'),'Invalid keyframe target')
                for k in keys:
                    if prop in ['volume','opacity']:require(0<=k['value']<=(2 if prop=='volume' else 1),'Invalid gain or opacity')
            for f in l.get('files',[]):require(f in assets,f'Asset outside raw manifest: {f}')
            if kind not in ['visual','audio','image']:continue
            m=assets.get(l.get('file'))
            require(m,f"Asset outside raw manifest: {l.get('file')}")
            if kind=='image' and m['kind']!='video' or (kind=='visual' and m['kind']=='still'):
                require(not l.get('sourceStartFrame') and l.get('playbackRate',1)==1,'Cannot trim or retime stills')
                require(m['kind']=='still','Expected still')
                continue
            st=stream(m,'audio' if kind=='audio' else 'video')
            require(st and m['kind']!='still',f"Missing {kind} stream in {l['file']}")
            available=float(st.get('duration',m['format']['duration']))*project['fps']
            rate=l.get('playbackRate',1)
            end=l.get('sourceStartFrame',0)+l['durationFrames']*rate
            if end>available+1e-5:
                require(kind=='audio' and end-available<=1 and len(repairs)<2 and l['durationFrames']>1 and rate==1,'Source overrun '+l['id'])
                l['durationFrames']-=1
                repairs.append(l['id']+' trimmed one rounding frame')
    for l in d['selects']:
        f=storyboard.bare(l,project)
        require(f is None,f"{l['id']}: leaning or turning shows an empty edge at frame {f}. Use a larger scale or lean less")
    save(job/'candidate.json',t)
    js="const errors=require('./scripts/validate-timeline.cjs').validate(require(process.argv[1]),process.argv[2]); if(errors.length)throw Error(errors.join(', '))"
    result=subprocess.run(['node','-e',js,str(job/'candidate.json'),str(asset_dir or job/'assets')],capture_output=True,text=True)
    require(result.returncode==0,result.stderr[:1200])
    return t,repairs

def inspect(path,t,scale=.5):
    p=t['project']
    meta=json.loads(run('ffprobe','-show_streams','-of','json',path))
    v=stream(meta,'video')
    require(v and v['codec_name']=='h264' and int(v['nb_frames'])==p['durationFrames'] and
            Fraction(v['avg_frame_rate'])==p['fps'] and
            (v['width'],v['height'])==(p['width']*scale,p['height']*scale),'Video format or timing mismatch')
    subprocess.run([str(modules/'@remotion/compositor-win32-x64-msvc/ffmpeg.exe'),'-v','error','-xerror','-i',str(path),'-an','-c:v','rawvideo','-f','null','-'],check=True,timeout=600)
    warnings=[]
    stats=dict(frames=int(v['nb_frames']),fps=p['fps'],size=[v['width'],v['height']],sha256=digest(path))
    if any(track['kind']=='audio' for track in t['tracks']):
        a=stream(meta,'audio')
        require(a and a['codec_name'] in ('aac','alac'),'Missing AAC or ALAC audio')
        args=['-i',str(path),'-vn','-ac','1','-ar','16000','-c:a','pcm_s16le','-f','wav','-']
        data=(subprocess.check_output([str(ff),'-v','error',*args])
              if a['codec_name']=='alac' else run('ffmpeg',*args))
        with wave.open(io.BytesIO(data)) as w:
            pcm=array('h',w.readframes(len(data)//2))
        require(abs(len(pcm)/16000-p['durationFrames']/p['fps'])<.12,'Audio duration mismatch')
        stats['peak']=max(map(abs,pcm))/32768
        if stats['peak']<.0001:warnings.append('Silent mix')
        if stats['peak']>.99:warnings.append('Check clipping')
    points={0,p['durationFrames']-1}
    for track in t['tracks']:
        for l in track['layers']:
            a=l['startFrame']; n=l['durationFrames']
            points.update([max(0,a-1),a,a+n//2,a+n-1])
    for s in t['scenes']:
        points.add(s['startFrame']+s.get('transitionIn',{}).get('overlapFrames',0)//2)
    light=effects.shade(t)
    sheet=Image.new('RGB',(720,240*math.ceil(len(points)/6)))
    draw=ImageDraw.Draw(sheet)
    with ThreadPoolExecutor(4) as pool:pics=list(pool.map(lambda f:frame(path,max(0,f/p['fps']-.001)),sorted(points)))
    for i,(f,pic) in enumerate(zip(sorted(points),pics)):
        if ImageStat.Stat(pic.convert('L')).stddev[0]<2 and light[f]>.15:warnings.append(f'Uniform frame {f}')
        pic.thumbnail((119,213))
        x,y=i%6*120,i//6*240
        sheet.paste(pic,(x,y));draw.text((x,y+215),str(f),fill='white')
    sheet.save(path.with_suffix('.jpg'),quality=90)
    return dict(technical=stats,sampled=sorted(points),warnings=warnings,verdict='conditional',gates=gates.check(path,t),pending='Creative and listening review')

def render(job,t,out,scale=.5,assets=None):
    import msvcrt
    save(job/'props.json',dict(timeline=t))
    env=dict(os.environ,NODE_PATH=str(modules),TEMP=str(job),TMP=str(job))
    with out.with_suffix('.log').open('w') as log,(home/'workspace/render.lock').open('a+b') as lock:
        deadline=time.monotonic()+900
        while True:
            try:
                msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
                break
            except OSError:
                if time.monotonic()>=deadline:raise TimeoutError('Render queue busy')
                time.sleep(1)
        return sections.render(t,out.resolve(),scale,Path(assets or job/'assets').resolve(),env,log,check(),chrome)

def advance(job,state):
    def mark(stage,status='running',**kw):
        state.update(stage=stage,status=status,**kw)
        with (job/'events.jsonl').open('a',encoding='utf8') as events:
            events.write(json.dumps(dict(time=round(time.time(),1),stage=stage,status=status,attempt=state['attempts']))+'\n')
        save(job/'state.json',state)
        print(stage,status,flush=True)
    if state.pop('rendering',False):
        # The computer stopped during the render. That is not a failed attempt, so it does not use one up.
        state['interrupted']=state.get('interrupted',0)+1
        require(state['interrupted']<=5,'The render was interrupted five times. Check the computer before trying again')
        state['attemptsBefore']=state.get('attemptsBefore',0)+1
    mark('edit-video',error=None)
    state['tools']=check()
    b=load(job/'brief.json')
    require(digest(job/'brief.json')==state['briefHash'],'Brief changed')
    mark('media-analysis')
    if 'manifest' not in state:
        items=inventory(job,b)
        state['manifest']=digest(job/'media.json')
    require(digest(job/'media.json')==state['manifest'],'Manifest changed')
    items=load(job/'media.json')
    assets=stage(job,items)
    save(job/'sources.json',{k:v['file'] for k,v in assets.items()})
    review=b.get('review',False)
    locked=approvals(job).get('storyboard') if review else state
    if b['mode']=='guided':
        # A request without an idea gets three directions first. One with an idea, and every older job, goes straight on.
        ask=directions.waiting(job,b.get('directions',False)) if review else None
        if ask=='answer':
            state['directions']=directions.offer(job)['file']
            mark('directions','needs_direction')
            return
        if not (job/'plan.json').exists():
            study(job,assets)
            speaking=speech.talking(job/'understanding/speech.json')
            if speaking:print('Somebody talks in',', '.join(speaking)+'. If they talk to the camera, take the talking-head road with the depth-captions skill first'+(', and skip the directions page with directions.py --skip' if ask else ''),flush=True)
            elif ask and b.get('ideas'):print('Judge by meaning whether the request holds an idea for a film. An event, a wish or a look is none. If it does, quote it in brought on the film card. If not, the three ideas on the card go on the directions page and they choose',flush=True)
            elif ask:print('This request holds no idea yet. After moments.json follow the directions skill, or say why not with directions.py --skip',flush=True)
            if b.get('ideas'):print(f'Find the idea with the content-director skill: up to three questions to them, python scripts/ideas.py "{job}" --library "<words>", and the notebook, python scripts/ideas.py --notebook'+(f" --client \"{b['client']}\"" if b.get('client') else ''),flush=True)
            if b.get('original'):print('Before any idea of your own, write the film card, understanding/card.json, with the originality skill, after python scripts/original.py --recent'+(f" --client \"{b['client']}\"" if b.get('client') else '')+'. No storyboard is shown without it',flush=True)
            if b.get('profile'):print(f"This film uses version {b['profile']['version']} of their profile. Read it with python scripts/taste.py {job}",flush=True)
            mark('media-analysis','needs_decisions')
            return
        require(not ask,'This request holds no idea yet. Show directions first, '+('quote their idea in brought on the film card, ' if b.get('ideas') else '')+'or say why not with directions.py --skip')
        plan=load(job/'plan.json')
        if review:
            directions.follows(job,plan)
            flavour.kept(job,plan)
            taste.kept(job,plan)
        require(not locked or not state.get('planHash') or state['planHash']==digest(job/'plan.json'),'Approved storyboard changed. Reopen it with the creator\'s request' if review else 'Locked decisions changed. Start a new version')
        d=plan['decisions']; project=plan['project']
        steady.ramps(plan)
        if plan.get('steady'):
            mark('media-analysis')
            assets.update(steady.run(assets,job/'assets',job/'steady.json',plan['steady']))
            save(job/'sources.json',{k:v['file'] for k,v in assets.items()})
        kit=overlays.bundled(plan,assets,job/'assets',job/'bundled.json')
        if kit:
            assets.update(kit)
            save(job/'sources.json',{k:v['file'] for k,v in assets.items()})
        drawn=drawing.bundled(plan,assets,job/'assets',job)
        if drawn:
            assets.update(drawn)
            save(job/'sources.json',{k:v['file'] for k,v in assets.items()})
        effects_=sfx.bundled(plan,assets,job/'assets',job/'sfx-sounds.json')
        if effects_:
            assets.update(effects_)
            save(job/'sources.json',{k:v['file'] for k,v in assets.items()})
        loud=voice.run(plan,assets,job/'assets',job/'voice.json')
        if loud:
            assets.update(loud)
            save(job/'sources.json',{k:v['file'] for k,v in assets.items()})
        apply_defaults(d,b.get('preferences',{}))
        if review and not locked:card.kept(job,plan)
        d=follow.resolve(d,job/'assets',project)
        d=parts.resolve(d,job)
        d,held=effects.opened(d,assets,job/'assets',project)
        if held:
            assets.update(held)
            save(job/'held.json',{**(load(job/'held.json') if (job/'held.json').exists() else {}),**held})
            save(job/'sources.json',{k:v['file'] for k,v in assets.items()})
        made=cutouts.resolve(d,assets,job/'assets',job/'cutouts.json',project['fps'])
        if made:
            assets.update(made)
            save(job/'sources.json',{k:v['file'] for k,v in assets.items()})
    else:
        d=rough(assets,b)
        project=dict(id='rough',width=1080,height=1920,fps=30,durationFrames=sum(s['durationFrames'] for s in d['board']))
    for key in list(roles)[1:11]:
        mark(roles[key])
        require(isinstance(d.get(key),list) and all(isinstance(x,dict) for x in d[key]),'Expected decision list '+key)
        require(d[key] or key not in ('selects','board','treatment','listening'),'Missing '+key)
        if key=='influence':require(bool(d[key])==bool(b['references']),'Reference mismatch. Say what was taken from each reference in understanding/influence.json or with flavour.py, and make the plan again')
        save(job/(key+'.json'),dict(jobId=job.parent.name,version=job.name,owner=roles[key],status='ready' if d[key] else 'skipped',decisions=d[key],inputs=['brief.json','media.json'],uncertainties=[],blockers=[]))
    mark('timeline')
    d=dict(d,joins=effects.resolve(d,job/'assets',project))
    t,fixes=compile_edit(d,project,assets,job)
    key=digest(job/'candidate.json')
    fixed=False
    if review and locked and 'repairs' in locked:
        import revise
        fixed=bool(locked['repairs'])
        moved=revise.settled(job,state,digest(job/'plan.json'),key)
        if moved:
            locked=moved
            state['timelineHash']=key
    if locked and 'timelineHash' in state:require(key==state['timelineHash'],'Locked edit changed. Start a new version')
    save(job/'timeline.json',t)
    state.update(timelineHash=key,repairs=fixes)
    if b['mode']=='guided':state['planHash']=digest(job/'plan.json')
    if review and not locked:
        # A plan like every other film is refused before sounds and drawings cost any work. The second time, the person decides.
        stop=original.waiting(job,t,key)
        if stop:
            mark('creative-direction','needs_original')
            print(stop+f'\n\nChange the plan, or answer with python scripts/original.py "{job}". Then resume',flush=True)
            return
    if review and b.get('sound') and not locked:
        # The person approves the sounds with the pictures. Jobs that began before this rule only get the reminder below.
        left=sfx.waiting(job,plan)
        if left:
            mark('sound-design','needs_sound')
            print(f'{left}. No storyboard is shown until then. Follow the six steps in the sound-design skill, from python scripts/sfx.py "{job}" --moments to --place, or record why the film needs none with --skip "why"',flush=True)
            return
    if review and not locked and b['mode']=='guided':
        # Drawings written for this film are seen alone before they stand in a storyboard.
        left=parts.waiting(job,plan)
        if left:
            mark('motion-design','needs_part')
            print(left,flush=True)
            return
    if review and not fixed:   # a repair of a few frames is listed with the preview and gets no new page
        text=plan if b['mode']=='guided' else dict(project=project,decisions=d)
        shown=storyboard.build(job,t,text,state.get('planHash') or key)
        state['storyboard']=shown['file']
    if b['planOnly']:
        mark('timeline','planned')
        return
    if review and not (locked and locked['timelineHash']==key):
        # No picture is rendered until the creator approves this storyboard.
        mark('storyboard','awaiting_storyboard_approval',storyboardVersion=shown['version'])
        original.shown(job)
        print(job/shown['file'],flush=True)
        import pace
        import critique, story, director
        for x in pace.tell(job,t)+(critique.tell(job,'stills')+director.tell(job,'stills') if b['mode']=='guided' else []):print(x,flush=True)
        if b['mode']=='guided':
            for x in sfx.tell(job,plan):print(x,flush=True)
        if b.get('holds') and b['mode']=='guided' and not story.mapped(plan):print('This film has no question map. A talking film may carry one too: questions in talk.json, as editorial-decisions explains',flush=True)
        if b.get('shelf') and b['mode']=='guided':
            import references
            for x in references.notes(job,plan,t):print('Ask yourself: '+x,flush=True)
        if b['mode']=='guided' and not b.get('mute') and not b.get('sound') and not (job/'understanding/sfx.json').exists():print(f'Sound effects have not been decided for this film. Before the person sees the storyboard run python scripts/sfx.py {job} --moments and follow the sound-design skill, or say why the film needs none',flush=True)
        if shown['version']>1 and not any(n.get('storyboard')==shown['version']-1 for n in notes(job)):
            print('No words are recorded for this change. If the person asked for it, record them with --resume JOB --note "<their exact words>" --note-for',shown['version']-1,flush=True)
        return
    if (job/'render.json').exists():
        previous=load(job/'render.json')
        if previous['timelineHash']==key and previous['file']==f"preview-{state['attempts']}.mp4":
            state['encoded']=previous['sha256']
    while True:
        out=job/('preview-'+str(state['attempts'])+'.mp4')
        if state.get('encoded') and out.is_file() and digest(out)==state['encoded']:
            mark('quality-review')
            try:
                qa=inspect(out,t)
            except subprocess.CalledProcessError as e:
                raise ValueError('Inspector failed. Check FFmpeg and resume: '+str(e)) from e
            except (ValueError,OSError) as e:
                state['failures'].append(str(e))
                state['encoded']=None
                continue
            stage(job,items)
            if 'gates' in qa:qa['gates']['story']=True   # approval also needs the independent story review
            save(job/'qa.json',qa)
            if qa.get('gates',{}).get('blocked'):
                worst=[g for k in ('gate1','gate2') for g in qa['gates'][k]['defects'] if g['severity']=='serious']
                mark('quality-review','gate_failed',preview=out.name,error='; '.join(f"{g['time']} s: {g['what']}. {g['fix']} ({g['stage']})" for g in worst)[:1600])
                return
            mark('quality-review','technical_pass',preview=out.name)
            import pace
            import critique, director
            if b['mode']=='guided' and 'gates' in qa:
                # The film has passed already, so a measurement that fails is only reported.
                try:heard=listen.after(job,plan,state,qa['gates'])
                except (ValueError,OSError,KeyError) as e:heard=[f'The sound of this preview could not be measured against the music: {e}']
                for x in heard:print(x,flush=True)
            for x in pace.tell(job,t)+(critique.tell(job,'preview')+director.tell(job,'preview') if b['mode']=='guided' else []):print(x,flush=True)
            if b['mode']=='guided':
                for x in sfx.tell(job,plan,state['encoded']):print(x,flush=True)
                if locked and 'repairs' in locked:
                    for x in revise.repairs(job,state['encoded']):print(x,flush=True)
            return
        mark('render')
        require(state['attempts']-state.get('attemptsBefore',0)<2,'Two attempts exhausted. Inspect logs and start corrected version')
        state['attempts']+=1
        out=job/('preview-'+str(state['attempts'])+'.mp4')
        require(not out.exists(),'Output already exists')
        mark('render',rendering=True)
        try:render(job,t,out)
        except (subprocess.SubprocessError,OSError) as e:
            state.pop('rendering')
            state['failures'].append(str(e))
            continue
        state['encoded']=digest(out)
        state.pop('rendering')
        save(job/'render.json',dict(file=out.name,sha256=state['encoded'],timelineHash=key,scale=.5,tools=state['tools']))

def tie_children():
    # If this program is stopped, Windows stops the browser and video tools it started too.
    import ctypes
    from ctypes import wintypes as w
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateJobObjectW.restype=k.GetCurrentProcess.restype=w.HANDLE
    k.SetInformationJobObject.argtypes=[w.HANDLE,ctypes.c_int,ctypes.c_void_p,w.DWORD]
    k.AssignProcessToJobObject.argtypes=[w.HANDLE,w.HANDLE]
    limits=(ctypes.c_byte*144)()                      # JOBOBJECT_EXTENDED_LIMIT_INFORMATION on 64 bit
    ctypes.c_uint32.from_buffer(limits,16).value=0x2000  # kill on close
    group=k.CreateJobObjectW(None,None)
    return bool(group and k.SetInformationJobObject(group,9,limits,144) and k.AssignProcessToJobObject(group,k.GetCurrentProcess()))

def main():
    os.chdir(root)
    tie_children()
    parser=argparse.ArgumentParser()
    parser.add_argument('--resume',type=Path)
    parser.add_argument('--raw',type=Path,default=home/'input/raw')
    parser.add_argument('--reference',action='append',type=Path,default=[])
    parser.add_argument('--brief')
    parser.add_argument('--client',help='use this client\'s saved preferences and none of the creator\'s')
    parser.add_argument('--no-profile',action='store_true',help='make this film without the profile, for a comparison or for somebody else')
    parser.add_argument('--rough',action='store_true')
    parser.add_argument('--frames',type=int,default=60)
    parser.add_argument('--mute',action='store_true')
    parser.add_argument('--plan-only',action='store_true')
    parser.add_argument('--approve',choices=['storyboard','preview'],help='only after the creator said so, with --resume and --words')
    parser.add_argument('--storyboard-version',type=int)
    parser.add_argument('--allow-repairs',action='store_true',help='with --approve storyboard, only when their words allow small repairs')
    parser.add_argument('--reopen',action='store_true',help='return an approved job to the storyboard')
    parser.add_argument('--words',default='',help="the creator's exact words")
    parser.add_argument('--add-reference',action='append',type=Path,default=[],help='a video or picture they bring later, with --resume and --words')
    parser.add_argument('--note',default='',help='their exact notes on the current storyboard or preview, recorded before it changes')
    parser.add_argument('--note-for',type=int,help='the storyboard version the notes were about, when a newer one exists')
    parser.add_argument('--export',metavar='NAME',help='full-size export of the approved preview')
    a=parser.parse_args()
    require(a.resume or not (a.approve or a.reopen or a.export or a.add_reference or a.note),'Name the job with --resume')
    if a.resume:
        job=a.resume.resolve()
        require(job.parent.parent==jobs and job.name=='v001','Invalid job path')
    else:
        require(a.brief and a.frames>0 and not (a.rough and a.reference),'Supply brief, positive frames and use guided mode for references')
        # Phone media becomes working copies first. Dependable media is used as it is.
        try:raw=intake.prepare(a.raw)[0] if a.raw.exists() else a.raw
        except intake.NoMedia:raw=a.raw
        except ValueError as e:sys.exit(str(e))
        review=not a.raw.resolve().is_relative_to(root/'samples')   # only the bundled samples may render without the creator's approval
        try:
            own=taste.take(a.client) if review and not (a.rough or a.no_profile) else None
            import learn
            films,itself=learn.left(a.client) if own else ([],False)
        except (ValueError,OSError,KeyError) as e:sys.exit(f'The profile cannot be read: {e}. Repair it with creator.py, or add --no-profile')
        # What the last film taught belongs in this one.
        if films and itself:sys.exit(f"\"{films[0]['name']}\" has not taught their profile yet. First follow creator-profile, \"After a film\": python scripts/learn.py --show. Then start this film again")
        job=jobs/uuid.uuid4().hex/'v001'
        job.mkdir(parents=True)
        save(job/'brief.json',dict(request=a.brief,preferences=preferences(a.client),**(dict(client=a.client) if a.client else {}),mode='rough' if a.rough else 'guided',raw=str(raw.resolve()),source=str(a.raw.resolve()),references=[str(x.resolve()) for x in a.reference],mute=a.mute,frames=a.frames,planOnly=a.plan_only,directions=not (a.rough or a.reference),
            review=review,sound=review and not (a.rough or a.mute),original=review and not a.rough,holds=review and not a.rough,directed=review and not a.rough,shelf=review and not a.rough,ideas=review and not a.rough,moving=review and not a.rough,**(dict(profile=own) if own else {}),**(dict(noProfile=True) if a.no_profile else {})))
        save(job/'state.json',dict(briefHash=digest(job/'brief.json'),attempts=0,failures=[]))
    print(job,flush=True)
    # OS lock releases even on interruption.
    import msvcrt
    with (job/'job.lock').open('a+b') as lock:
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        state=load(job/'state.json')
        try:
            if a.note:note(job,state,a.note,a.note_for)
            if a.approve:approve(job,state,a.approve,a.words,a.storyboard_version,a.allow_repairs)
            if a.reopen:reopen(job,state,a.words)
            if a.export:export(job,state,a.export)
            if a.add_reference:add_references(job,state,a.add_reference,a.words)
        except (ValueError,OSError,subprocess.SubprocessError) as e:sys.exit(str(e))  # refused, job left as it was
        if a.export or a.reopen or a.add_reference or a.approve=='preview' or a.note and state.get('status')=='technical_pass' or a.note_for:return
        try:advance(job,state)
        except Exception as e:
            state.update(status='blocked',error=str(e)[:1600])
            save(job/'state.json',state)
            sys.exit(state['error'])
if __name__=='__main__':main()
