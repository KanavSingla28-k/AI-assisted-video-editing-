"""Versioned video review. Run from the repository root."""
import argparse, copy, hashlib, json, os, re, shutil, subprocess, sys, uuid, msvcrt
from datetime import datetime, timezone
from pathlib import Path
import edit
from edit import require, load, save, digest, root
from preferences import everything, preferences, remember

from runtime_paths import home, ff
reviews=home/'workspace/reviews'
def execute(*args):
    return subprocess.check_output([str(ff),'-v','error','-nostdin',*map(str,args)],timeout=900)

def ranges(t,locks):
    scenes={s['id']:s for s in t['scenes']}
    require(set(locks)<=scenes.keys(),'Unknown protected scene')
    spans=[]
    for s in sorted((scenes[k] for k in locks),key=lambda s:s['startFrame']):
        a=s['startFrame']; b=a+s['durationFrames']
        if spans and a<=spans[-1][1]:spans[-1][1]=max(spans[-1][1],b)
        else:spans.append([a,b])
    return spans

def fingerprints(p,t,spans):
    # Hash each native YUV frame and the corresponding stereo PCM interval.
    fps=t['project']['fps']
    meta=json.loads(execute_probe(p))
    v=edit.stream(meta,'video')
    a=edit.stream(meta,'audio')
    require(v['pix_fmt'] in ('yuvj420p','yuv420p'),'Unsupported pixel format')
    if a:require(a['channels']==2 and a['sample_rate']=='48000','Expected stereo 48 kHz')
    keys=[]
    for start,end in spans:
        frames=execute('-i',p,'-an','-vf',f'trim=start_frame={start}:end_frame={end},setpts=PTS-STARTPTS',
            '-fps_mode','passthrough','-f','framehash','-hash','sha256','-').decode().splitlines()
        hashes=[line.split(',')[-1].strip() for line in frames if not line.startswith('#')]
        require(len(hashes)==end-start,'Missing frames in protected interval')
        pcm=None
        if a:
            lo,hi=round(start*48000/fps),round(end*48000/fps)
            data=execute('-i',p,'-vn','-af',f'atrim=start_sample={lo}:end_sample={hi}','-f','s16le','-')
            require(len(data)==(hi-lo)*4,'Missing protected audio')
            pcm=hashlib.sha256(data).hexdigest()
        keys.append(dict(start=start,end=end,frames=hashes,pcm=pcm,format=[v['width'],v['height'],v.get('color_range')]))
    return keys

def execute_probe(p):
    return subprocess.check_output([str(ff.with_name('ffprobe.exe')),'-v','error','-show_streams','-of','json',str(p)])

def restore(parent,candidate,out,t,spans,video,audio,has_audio):
    # Rebuild only a mismatched stream. Input 0 is the approved parent.
    fps=t['project']['fps']
    bounds=sorted({0,t['project']['durationFrames'],*(x for span in spans for x in span)})
    filters=[]; args=[]
    for typ,repair in [('v',video),('a',audio)]:
        if typ=='a' and not has_audio:continue
        if not repair:
            args+=['-map','1:'+typ,'-c:'+typ,'copy']
            continue
        parts=[]
        for i,(l,r) in enumerate(zip(bounds,bounds[1:])):
            source=0 if any(a<=l<b for a,b in spans) else 1
            expr=(f'trim=start_frame={l}:end_frame={r},setpts=PTS-STARTPTS' if typ=='v' else
                  f'aformat=sample_fmts=s16,atrim=start_sample={round(l*48000/fps)}:end_sample={round(r*48000/fps)},asetpts=PTS-STARTPTS')
            label=f'[{typ}{i}]'
            filters.append(f'[{source}:{typ}]{expr}'+label)
            parts.append(label)
        filters.append(''.join(parts)+f'concat=n={len(parts)}:v={int(typ=="v")}:a={int(typ=="a")}[{typ}out]')
        args+=['-map',f'[{typ}out]']
        args+=['-c:v','libx264','-qp','0','-preset','veryfast','-pix_fmt','yuvj420p','-color_range','pc','-r',str(fps)] if typ=='v' else ['-c:a','alac']
    execute('-i',parent,'-i',candidate,'-filter_complex',';'.join(filters),*args,'-movflags','+faststart',out)

def protect(parent,candidate,out,t,locks):
    spans=ranges(t,locks)
    expected=fingerprints(parent,t,spans) if spans else []
    actual=fingerprints(candidate,t,spans) if spans else []
    video=any(x['frames']!=y['frames'] for x,y in zip(expected,actual))
    audio=any(x['pcm']!=y['pcm'] for x,y in zip(expected,actual))
    if video or audio:
        restore(parent,candidate,out,t,spans,video,audio,expected[0]['pcm'] is not None)
        actual=fingerprints(out,t,spans)
    else:shutil.copyfile(candidate,out)
    require(expected==actual,'Protected media mismatch. Version not published')
    return dict(verified=expected,restoredVideo=video,restoredAudio=audio,parent=digest(parent),output=digest(out))

def layers(t):
    return {l['id']:(tr['kind'],l) for tr in t['tracks'] for l in tr['layers']}

def feedback(t,text):
    changes=[]; locks=[]
    for clause in re.split(r'\s*(?:,|;|\band\b)\s*',text.strip().rstrip('.'),flags=re.I):
        s=clause.strip().lower()
        if s in ('change the font','change font'):
            titles=[l for kind,l in layers(t).values() if kind=='text']
            require(len(titles)==1,'Specify the title ID and font')
            changes.append(dict(id=titles[0]['id'],set={'font':'sans' if titles[0].get('font')=='serif' else 'serif'}))
            continue
        m=re.fullmatch(r'remove (?:the )?(first|second|third) pop-?up',s)
        if m:
            pops=sorted([l for kind,l in layers(t).values() if l.get('entrance',{}).get('preset')=='pop'],key=lambda l:l['startFrame'])
            i=['first','second','third'].index(m[1])
            require(i<len(pops) and sum(x['startFrame']==pops[i]['startFrame'] for x in pops)==1,'Specify pop-up layer ID')
            changes.append(dict(id=pops[i]['id'],remove=True))
            continue
        if s=='make the transition smoother':
            joins=[scene for scene in t['scenes'] if scene.get('transitionIn')]
            require(len(joins)==1 and joins[0]['transitionIn']['type']=='wipe','Specify the incoming scene and desired transition')
            changes.append(dict(transition=joins[0]['id'],type='dissolve'))
            continue
        m=re.fullmatch(r'(?:keep|protect|lock) (?:the )?(?:scene )?([\w-]+)(?: exactly)?(?: unchanged| the same)?',s)
        if m:
            k=m[1]
            locks.append({'ending':t['scenes'][-1]['id'],'opening':t['scenes'][0]['id']}.get(k,k))
            continue
        m=re.fullmatch(r'(?:change|set) (?:the )?([\w-]+) (font|volume|color|size) to (.+)',s)
        if m:
            key={'size':'fontSize'}.get(m[2],m[2])
            value=float(m[3]) if key in ['volume','fontSize'] else m[3]
            changes.append(dict(id=m[1],set={key:value}))
            continue
        m=re.fullmatch(r'remove (?:the )?([\w-]+)',s)
        if m:changes.append(dict(id=m[1],remove=True));continue
        m=re.fullmatch(r'(?:make|turn) (?:the )?([\w-]+) (\d+)% quieter',s)
        if m:
            k=m[1]
            if k=='music':
                ids=[i for i,(kind,l) in layers(t).items() if kind=='audio' and l['file'].lower().endswith('.mp3')]
                require(len(ids)==1,'Specify the music layer ID')
                k=ids[0]
            require(k in layers(t),'Unknown sound')
            changes.append(dict(id=k,set={'volume':layers(t)[k][1].get('volume',1)*(1-int(m[2])/100)}))
            continue
        raise ValueError('Specify the exact target and value for: '+clause)
    return changes,locks

def revise(t,changes,locks):
    out=copy.deepcopy(t)
    spans=ranges(t,locks)
    fields={'text':{'font','fontSize','color','text','align','letterSpacing','outline','shadow'},
        'visual':{'filter','objectFit'},'audio':{'volume','file','sourceStartFrame'},
        'image':{'file','shadow','radius'},'graphics':{'shape','color','background','strokes','thickness'}}
    require(changes,'No revision requested')
    for op in changes:
        if 'transition' in op:
            require(set(op)=={'transition','type'} and op['type'] in ('wipe','dissolve'),'Invalid transition')
            scene=next((s for s in out['scenes'] if s['id']==op['transition']),None)
            require(scene and scene.get('transitionIn'),'Need an existing overlap')
            start=scene['startFrame']
            require(not any(start<b and start+scene['transitionIn']['overlapFrames']>a for a,b in spans),'Touches approved transition')
            scene['transitionIn']['type']=op['type']
            continue
        k=op['id']
        require(k in layers(out),'Unknown layer '+k)
        kind,l=layers(out)[k]
        before=copy.deepcopy(l)
        if op.get('remove') is True:
            require(kind!='visual' and set(op)=={'id','remove'},'Cannot remove primary footage or combine operations')
            for tr in out['tracks']:
                tr['layers']=[x for x in tr['layers'] if x['id']!=k]
        else:
            require(set(op)=={'id','set'} and isinstance(op['set'],dict),'Invalid patch')
            allowed=fields[kind]|{'entrance','exit','keyframes','startFrame','durationFrames'}
            if kind!='audio':allowed|={'x','y','opacity'}
            if kind not in ['visual','audio']:allowed|={'width','height'}
            require(op['set'].keys()<=allowed,'Unsupported field for '+k)
            if 'volume' in op['set']:require('volume' not in l.get('keyframes',{}) or 'keyframes' in op['set'],'Edit volume envelope explicitly')
            l.update(op['set'])
        for layer in [before,l]:
            require(not any(layer['startFrame']<b and layer['startFrame']+layer['durationFrames']>a for a,b in spans),'Touches approved interval: '+k)
    out['tracks']=[track for track in out['tracks'] if track['layers']]
    require(t!=out,'No effective changes')
    return out

def catalog(folder):
    return {p.relative_to(folder).as_posix():digest(p) for p in folder.rglob('*') if p.is_file()}

def validate(folder,t,assets):
    names=dict(visual='selects',image='layout',graphics='motion',text='type',audio='mix')
    d={key:[] for key in names.values()}
    for track in t['tracks']:d[names[track['kind']]].extend(track['layers'])
    d.update(board=t['scenes'],joins=[],groups=t.get('groups',[]))
    for key in ('selects','layout','mix'):
        for l in d[key]:require(l['file'] in assets,'Unknown staged asset')
    # Validator resolves against the original staged assets.
    result,repairs=edit.compile_edit(copy.deepcopy(d),t['project'],assets,folder,folder.parent/'assets')
    require(not repairs and result==t,'Revision needs an explicit timeline correction')

def version(base,h,v):
    require(v in h['versions'],'Unknown version')
    p=base/v; rec=h['versions'][v]
    for f,key in [('preview.mp4','preview'),('timeline.json','timeline')]:
        require(digest(p/f)==rec[key],'Damaged version '+v)
    return load(p/'timeline.json')

def create(base,job):
    require(job.parent.parent==edit.jobs,'Use an existing Phase 5 job')
    s=load(job/'state.json')
    require(s['status']=='technical_pass','Require a verified preview')
    src=job/s['preview']
    require(digest(src)==s['encoded'] and digest(job/'timeline.json')==s['timelineHash'],'Job changed')
    require(digest(job/'media.json')==s['manifest'],'Manifest changed')
    items=edit.catalogue(job)
    assets={n:items[p] for n,p in load(job/'sources.json').items()}
    for k,m in assets.items():
        require(m['role'] in ('raw','steadied','bundled','cutout') and digest(job/'assets'/k)==m['sha256'],'Source mismatch')
    shutil.copytree(job/'assets',base/'assets')
    if (job/'parts').is_dir():shutil.copytree(job/'parts',base/'parts',ignore=shutil.ignore_patterns('work-*','frames'))
    p=base/'v001';p.mkdir()
    shutil.copyfile(src,p/'preview.mp4')
    shutil.copyfile(job/'timeline.json',p/'timeline.json')
    shutil.copyfile(job/'qa.json',p/'qa.json')
    return dict(selected='v001',assets=assets,hashes=catalog(base/'assets'),versions={'v001':dict(parent=None,accepted=edit.approvals(job).get('preview'),locks=[],preview=s['encoded'],timeline=s['timelineHash'],changes=[])},events=[])

def build(base,h,v,hd=False):
    t=version(base,h,v)
    if not hd:return base/v/'preview.mp4'
    dest=base/'masters'/v
    out=dest/'master.mp4'
    if (dest/'qa.json').exists():
        require(load(dest/'qa.json')['technical']['sha256']==digest(out) and
                load(dest/'props.json')['timeline']==t,'Invalid master cache')
        return out
    rec=h['versions'][v]
    parent=build(base,h,rec['parent'],True) if rec['parent'] and rec['inherited'] else None
    dest.mkdir(exist_ok=True,parents=True)
    attempt=dest/(uuid.uuid4().hex+'.mp4')
    edit.render(dest,t,attempt,1,base/'assets')
    if out.exists():out.rename(dest/(uuid.uuid4().hex+'-incomplete.mp4'))
    if parent:
        save(dest/'proof.json',protect(parent,attempt,out,t,rec['inherited']))
    else:shutil.copyfile(attempt,out)
    save(dest/'qa.json',edit.inspect(out,t,1))
    return out

def change(base,h,v,text,ops):
    t=version(base,h,v)
    if ops is None:ops,extra=feedback(t,text)
    else:extra=[]
    locks=sorted(set(h['versions'][v]['locks']+extra))
    new=revise(t,ops,locks)
    dest=base/('pending-'+uuid.uuid4().hex);dest.mkdir()
    validate(dest,new,h['assets'])
    save(dest/'timeline.json',new)
    candidate=dest/'candidate.mp4';out=dest/'preview.mp4'
    edit.render(dest,new,candidate,.5,base/'assets')
    proof=protect(base/v/'preview.mp4',candidate,out,new,locks)
    save(dest/'proof.json',proof)
    save(dest/'qa.json',edit.inspect(out,new))
    seq=len(h['versions'])+1
    while (base/f'v{seq:03d}').exists():seq+=1
    n=f'v{seq:03d}'
    dest.rename(base/n)
    h['versions'][n]=dict(parent=v,locks=locks,inherited=locks,changes=ops,feedback=text,preview=proof['output'],timeline=digest(base/n/'timeline.json'))
    h['selected']=n
    return n

def main():
    os.chdir(root)
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['init','history','approve','accept','revise','select','export','preferences','remember','forget'])
    p.add_argument('name',nargs='?')
    p.add_argument('--job',type=Path)
    p.add_argument('--version')
    p.add_argument('--scenes',nargs='+')
    p.add_argument('--feedback')
    p.add_argument('--patch',type=Path)
    p.add_argument('--hd',action='store_true')
    p.add_argument('--as',dest='title',help='file name for a full-size export, without .mp4')
    p.add_argument('--value')
    p.add_argument('--approved',action='store_true')
    p.add_argument('--client',help='preferences of one client, kept apart from the creator\'s own')
    p.add_argument('--all',action='store_true',help='with preferences: list everyone. With forget: every choice of that person')
    a=p.parse_args()
    if a.action=='preferences':return everything() if a.all else preferences(a.client)
    if a.action in ['remember','forget']:
        require(a.name!='flavour' or a.action=='forget','A look is saved with flavour.py --keep')
        value=None if a.action=='forget' else a.value if a.name=='font' else float(a.value)
        require(a.action=='forget' or value is not None,'Missing value')
        require(bool(a.name)!=(a.action=='forget' and a.all),'Name one preference, or use forget --all')
        return remember(a.name,value,a.approved,a.client)
    require(a.name and re.fullmatch('[A-Za-z0-9_-]+',a.name),'Specify a safe project name')
    base=reviews/a.name
    require(base.resolve().parent==reviews.resolve(),'Unsafe path')
    if a.action=='init':base.mkdir(parents=True,exist_ok=True)
    with (base/'review.lock').open('a+b') as f:
        msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        index=base/'history.json'
        if a.action=='init':
            require(not index.exists() and a.job,'Specify job and fresh review name')
            h=create(base,a.job.resolve())
        else:h=load(index)
        v=a.version or h['selected']
        t=version(base,h,v)
        rec=h['versions'][v]
        if a.action=='history':
            return dict(selected=h['selected'],versions=h['versions'],events=h['events'],scenes=t['scenes'],layers=list(layers(t)))
        require(catalog(base/'assets')==h['hashes'],'Staged assets changed')
        if a.action=='approve':
            require(a.scenes,'Specify scenes')
            ranges(t,a.scenes)
            rec['locks']=sorted(set(rec['locks']+a.scenes))
        if a.action=='accept':
            # The creator approves this whole preview, in their own words.
            require((a.feedback or '').strip(),'Quote the approval with --feedback')
            rec['accepted']=dict(words=a.feedback.strip(),sha256=rec['preview'],timelineHash=rec['timeline'],time=datetime.now(timezone.utc).isoformat())
        if a.action=='revise':
            v=change(base,h,v,a.feedback or '',load(a.patch) if a.patch else None)
        if a.action=='select':h['selected']=v
        result=base/v/'preview.mp4'
        if a.action=='export':
            ok=rec.get('accepted') or {}
            require(not a.hd or ok.get('sha256')==rec['preview'],'The creator has not approved this preview. Use accept after they do')
            require(not a.title or a.hd,'Only a full-size export gets its own name')
            require(not a.title or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _-]*',a.title),'Use letters, numbers, spaces, - and _ in the name')
            result=home/'output'/((a.title or a.name+'-'+v+'-'+uuid.uuid4().hex[:10])+'.mp4')
            require(not result.exists(),f'{result.name} already exists. Choose another name')
            src=build(base,h,v,a.hd)
            result.parent.mkdir(exist_ok=True)
            with src.open('rb') as i,result.open('xb') as o:shutil.copyfileobj(i,o)
            require(digest(result)==digest(src),'Export copy mismatch')
        h['events'].append(dict(time=datetime.now(timezone.utc).isoformat(),action=a.action,version=v,file=str(result),locks=h['versions'][v]['locks']))
        save(index,h)
        if a.action=='export' and a.hd:
            import learn
            learn.remind(preview=h['versions']['v001']['preview'],out=sys.stderr)
        return dict(version=v,selected=h['selected'],file=str(result),locks=h['versions'][v]['locks'])
if __name__=='__main__':
    print(json.dumps(main(),indent=2))

