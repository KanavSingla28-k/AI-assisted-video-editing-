import argparse, hashlib, io, json, subprocess, math
from pathlib import Path
from PIL import Image, ImageOps, ImageDraw, ImageStat, ImageChops
from runtime_paths import home, root, bin_dir
def run(tool,*args):
    return subprocess.check_output([str(bin_dir/(tool+'.exe')),'-v','error',*map(str,args)],stderr=subprocess.PIPE)
def frame(p,t):
    return Image.open(io.BytesIO(run('ffmpeg','-ss',t,'-i',p,'-frames:v',1,'-f','image2pipe','-c:v','png','-'))).convert('RGB')
def scan(p,role,out,focus,seen):
    with p.open('rb') as f:
        digest=hashlib.file_digest(f,'sha256').hexdigest()
    d=dict(file=str(p),role=role,sha256=digest)
    if digest in seen:
        return dict(d,duplicateOf=seen[digest])
    meta=json.loads(run('ffprobe','-show_entries','format=duration,size:stream=codec_type,codec_name,duration,width,height,avg_frame_rate,channels,sample_rate','-of','json',p))
    d.update(meta)
    if p.suffix.lower() in ['.jpg','.jpeg','.png','.webp']:
        with Image.open(p) as im:
            im=ImageOps.exif_transpose(im).convert('RGB')
        d.update(kind='still',dimensions=im.size,brightness=ImageStat.Stat(im.convert('L')).mean[0])
        times=[0]
    elif not any(s['codec_type']=='video' for s in meta['streams']):
        seen[digest]=str(p)
        return dict(d,kind='audio')
    else:
        d['kind']='video'
        length=float(next(s for s in meta['streams'] if s['codec_type']=='video').get('duration',meta['format']['duration']))
        step=max(.25 if role=='reference' else .5,length/60)
        times=[round(i*step,4) for i in range(math.ceil(length/step)) if i*step<length-.04] or [0]
        if focus and p.name==focus[0]:
            a,b=map(float,focus[1:])
            if not 0<=a<b<=length: raise ValueError('focus outside clip')
            times=sorted(set(times+[round(a+i/10,4) for i in range(math.ceil((b-a)*10)) if a+i/10<length-.03]))
    folder=out/digest[:16]
    folder.mkdir(exist_ok=True)
    sheet=Image.new('RGB',(min(6,len(times))*154,264*math.ceil(len(times)/6)),'#16191c')
    draw=ImageDraw.Draw(sheet)
    prev=None
    samples=d['samples']=[]
    for i,t in enumerate(times):
        pic=im.copy() if d['kind']=='still' else frame(p,t)
        pic.thumbnail((540,960))
        name=f'{t:.4f}.jpg'
        pic.save(folder/name,quality=90)
        grey=pic.convert('L').resize((36,64))
        delta=0 if prev is None else ImageStat.Stat(ImageChops.difference(prev,grey)).mean[0]
        samples.append(dict(seconds=t,image=name,change=round(delta,2)))
        prev=grey
        pic.thumbnail((148,238))
        x,y=i%6*154,i//6*264
        sheet.paste(pic,(x+(154-pic.width)//2,y))
        draw.text((x+6,y+240),f'{t:.2f}s  delta {delta:.1f}',fill='white')
    sheet.save(folder/'sheet.jpg',quality=90)
    d['sheet']=folder.name+'/sheet.jpg'
    d['reviewTimes']=[s['seconds'] for s in sorted(samples[1:],key=lambda s:-s['change'])[:4]]
    seen[digest]=str(p)
    return d
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--raw',type=Path,default=home/'input/raw')
    refs=ap.add_mutually_exclusive_group()
    refs.add_argument('--reference',type=Path,action='append')
    refs.add_argument('--no-reference',action='store_true')
    ap.add_argument('--focus',nargs=3)
    ap.add_argument('--out',type=Path,default=home/'workspace/analysis')
    args=ap.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    records=[]
    seen={}
    references=[] if args.no_reference else args.reference or []
    for role,base in [('raw',args.raw)]+[('reference',v) for v in references]:
        for p in sorted(base.rglob('*')) if base.is_dir() else [base]:
            if p.is_dir() or p.suffix.lower() not in '.mp4 .mov .webm .mkv .png .jpg .jpeg .webp .mp3 .wav .m4a'.split() or args.out.resolve() in p.resolve().parents: continue
            try: item=scan(p.resolve(),role,args.out,args.focus,seen)
            except Exception as e: item=dict(file=str(p),role=role,error=str(e))
            records.append(item)
            print(p.name,item.get('sheet',item.get('error',item.get('kind','duplicate'))),flush=True)
    (args.out/'media.json').write_text(json.dumps(records,indent=2),encoding='utf8')
    if not records or any('error' in r for r in records): raise SystemExit(1)

