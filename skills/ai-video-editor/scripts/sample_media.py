"""Original animated travel posters and a 120 BPM test score."""
from PIL import Image,ImageDraw
import math, random, subprocess,wave
from array import array
from runtime_paths import ff,root
base=root/'samples'
palettes=[
 ('#354b82','#ffb081','#ffedbc','#bd6471','#753d61','#342847','#201c39'),
 ('#0b6373','#fdd7a3','#fff9d7','#59ab9f','#148084','#094f63','#06304a'),
 ('#271948','#fa665d','#ffcc70','#994671','#633363','#321e52','#151732')]
def art(k,f):
    rng=random.Random(18+k)
    c=palettes[k]
    im=Image.new('RGB',(540,960))
    d=ImageDraw.Draw(im)
    def rgb(s):return bytes.fromhex(s[1:])
    for y in range(960):
        t=1-abs(y-539)/540
        a=rgb(c[0] if y<540 else c[5])
        b=rgb(c[1] if y<540 else c[3])
        d.line((0,y,540,y),fill=tuple(int(m+(n-m)*t) for m,n in zip(a,b)))
    x=[376,165,270][k]
    y=368-f*.44+40*k
    d.ellipse((x-107,y-107,x+107,y+107),fill=c[2])
    for i in range(90):
        a=rng.randrange(540);b=rng.randrange(220)
        if k==2:d.point((a,b),fill=c[2])
    for i in range(3):
        line=[]
        for a in range(541):
            t=a+f*(i+1)*.48
            b=438+i*48+65*math.sin(.009*t+k+i*3)+20*math.sin(.026*t+i)+7*math.sin(.096*t)+2*math.sin(.33*t)
            line.append((a,min(539,b)))
        d.polygon([(0,540),*line,(540,540)],fill=c[3+i])
    for i in range(500):
        a=rng.randrange(540)+7*math.sin(i+f*.08)
        b=rng.randrange(541,960)
        w=rng.randrange(1,22)*(b/600)
        d.line((a,b,a+w,b),fill=c[2] if abs(a-x)<rng.random()*90 else c[rng.choice([3,4,5])],width=1+int(b>750))
    a=78+f*1.65+64*k;b=682+3*math.sin(f*.13)
    d.polygon([(a-55,b),(a+54,b),(a+37,b+14),(a-38,b+14)],fill=c[6])
    d.polygon([(a,b-105),(a-44,b-6),(a,b-6)],fill=c[2])
    d.polygon([(a+5,b-82),(a+40,b-6),(a+5,b-6)],fill=c[1])
    for i in range(5):
        a=120+f*1.15+i*32;b=275+18*math.sin(i)
        h=6*math.sin(i+f*.28)
        d.line((a-9,b+h,a,b+3,a+9,b+h),fill=c[6],width=2)
    for i in range(2):
        d.polygon([(0,960),(0,755+85*i),*( (a,815+68*i+52*math.sin((a+f*(1+i)*1.3)*.009+i+2*k)) for a in range(541)),(540,960)],fill=c[5+i])
    return im
def generate():
    for sub in ['stills','clips','mix']:(base/sub).mkdir(exist_ok=True,parents=True)
    for k in range(3):
        art(k,24).save(base/'stills'/f'coast-{k}.png')
        target=base/'clips'/f'sail-{k}.mp4'
        with subprocess.Popen([str(ff),'-v','error','-y','-f','rawvideo','-pixel_format','rgb24','-s','540x960','-r','30','-i','pipe:0','-c:v','libx264','-pix_fmt','yuv420p','-crf','16',str(target)],stdin=subprocess.PIPE) as proc:
            for f in range(90):proc.stdin.write(art(k,f).tobytes())
            proc.stdin.close()
            if proc.wait():raise RuntimeError('Sample encoding failed')
    rate=48000
    pcm=array('h')
    for n in range(rate*6):
        beat,t=divmod(n,rate//2)
        t/=rate
        hz=[293.66,440,587.33,659.25,493.88,440,369.99,440,293.66,440,587.33,880][beat]
        a=2*math.pi*t
        tone=.32*math.sin(a*hz)*math.exp(-7*t)+.17*math.sin(a*hz/2)*math.exp(-5*t)
        kick=.44*math.sin(a*(110-120*t))*math.exp(-28*t)
        pcm.append(int(30000*(tone+kick)*min(1,t*800,(.5-t)*80)))
    with wave.open(str(base/'mix/pulse.wav'),'wb') as w:
        w.setparams((1,2,rate,0,'NONE','NONE'));w.writeframes(pcm.tobytes())
    import shutil
    for src in [base/'stills/coast-1.png',base/'clips/sail-0.mp4',base/'clips/sail-2.mp4']:
        shutil.copyfile(src,base/'mix'/src.name)
if __name__=='__main__':generate()
