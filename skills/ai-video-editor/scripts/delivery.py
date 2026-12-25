"""Write a conventional playback copy without replacing the verified master."""
import argparse, json, subprocess, uuid, array, math
from pathlib import Path
from runtime_paths import ff,probe,root
from edit import digest,save,require

def verify(p):
    meta=json.loads(subprocess.check_output([str(probe),'-v','error','-show_streams','-of','json',str(p)]))
    v=next(s for s in meta['streams'] if s['codec_type']=='video')
    a=next((s for s in meta['streams'] if s['codec_type']=='audio'),None)
    subprocess.run([str(ff),'-v','error','-xerror','-i',str(p),'-f','null','-'],check=True)
    return dict(sha256=digest(p),video=v['codec_name'],profile=v['profile'],pixelFormat=v['pix_fmt'],width=v['width'],height=v['height'],frames=int(v['nb_frames']),fps=v['avg_frame_rate'],audio=a and a['codec_name'])
def lag(p):
    # Measure a known sample only. Never shift arbitrary creator recordings.
    def decode(path):
        return array.array('f',subprocess.check_output([str(ff),'-v','error','-i',str(path),'-vn','-ac','1','-ar','48000','-t','0.25','-f','f32le','-']))
    ref=decode(root/'samples/mix/pulse.wav')
    dest=decode(p)
    def correlation(offset):
        x=ref[:4800:12];y=dest[offset:offset+4800:12]
        return sum(a*b for a,b in zip(x,y))/max(1e-9,math.sqrt(sum(a*a for a in x)*sum(b*b for b in y)))
    best=max(range(0,4801,8),key=correlation)
    best=max(range(max(0,best-8),best+9),key=correlation)
    require(correlation(best)>.95,'Score differs from Pulse. No automatic shift applied.')
    return best
def sync(p):
    def decode(*args):
        return subprocess.check_output([str(ff),'-v','error','-i',str(p),*args,'-'])
    pcm=array.array('f',decode('-vn','-ar','48000','-ac','1','-f','f32le'))
    pixels=decode('-an','-vf','scale=36:64','-pix_fmt','rgb24','-f','rawvideo')
    n=36*64*3
    require(len(pixels)==180*n,'Expected six-second Pulse sample')
    def delta(i):
        return sum(abs(a-b) for a,b in zip(pixels[(i-1)*n:i*n],pixels[i*n:(i+1)*n]))/n
    cuts=[]
    for i in [30,60,75,90,120,135,150]:
        peak=max(range(-2,3),key=lambda k:delta(i+k))
        wave=pcm[i*1600-2400:i*1600+2400]
        k=max(range(len(wave)),key=lambda j:abs(wave[j]))
        require(peak==0 and abs(k-2400)<1600 and abs(wave[k])>.05,'Beat or cut displaced at '+str(i))
        cuts.append(dict(frame=i,peakOffsetMs=round((k-2400)/48,2),visualDelta=round(delta(i),1)))
    return cuts
def deliver(source,dest,pulse=False):
    before=verify(source)
    offset=lag(source) if pulse else 0
    filters=['-af',f'atrim=start_sample={offset}:end_sample={offset+288000},asetpts=PTS-STARTPTS'] if pulse else []
    subprocess.run([str(ff),'-v','error','-n','-i',str(source),'-map','0:v:0','-map','0:a:0?',*filters,'-vf','scale=in_range=auto:out_range=tv,format=yuv420p','-color_range','tv','-c:v','libx264','-crf','17','-preset','fast','-profile:v','high','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-movflags','+faststart',str(dest)],check=True)
    result=verify(dest)
    require(all(before[k]==result[k] for k in ['width','height','frames','fps']) and bool(before['audio'])==bool(result['audio']),'Playback copy mismatch')
    result['derivedFrom']=before['sha256']
    if pulse:
        result.update(shiftSamples=offset,residualSamples=lag(dest),beats=sync(dest))
        require(result['residualSamples']<=48,'Residual lag exceeds one millisecond')
    save(dest.with_suffix('.json'),result)
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('source',type=Path)
    p.add_argument('--pulse',action='store_true')
    a=p.parse_args()
    dest=a.source.with_name(a.source.stem+'-play-'+uuid.uuid4().hex[:6]+'.mp4')
    print(dest,deliver(a.source,dest,a.pulse))
