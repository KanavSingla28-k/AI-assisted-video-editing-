import math, random, struct, wave
from pathlib import Path

random.seed(12)
RATE=44100
OUT=Path(__file__).parent/'public'

def write(name, seconds, sample):
    with wave.open(str(OUT/name),'wb') as file:
        file.setnchannels(1); file.setsampwidth(2); file.setframerate(RATE)
        file.writeframes(b''.join(struct.pack('<h',int(max(-1,min(1,sample(i/RATE)))*32767)) for i in range(int(seconds*RATE))))

write('pop.wav',.28,lambda t: .46*math.sin(2*math.pi*(470*t+350*t*t))*math.exp(-22*t))
write('impact.wav',.5,lambda t: (.45*math.sin(2*math.pi*(95*t-65*t*t))+.17*(random.random()*2-1))*math.exp(-12*t))

# Air rushing past: noise through a band that opens and closes, loudest a little after the middle.
state=[0.0,0.0]
def air(t):
    at=t/.4
    tone=2*math.sin(math.pi*(500+3200*math.sin(math.pi*at)**2)/RATE)
    state[0]+=tone*state[1]
    state[1]+=tone*((random.random()*2-1)-state[0]-.7*state[1])
    return .32*state[1]*math.sin(math.pi*at**1.3)**2
write('swoosh.wav',.4,air)
write('click.wav',.07,lambda t: (.5*math.sin(2*math.pi*2100*t)+.3*math.sin(2*math.pi*3400*t))*math.exp(-95*t)*min(1,t*2500))
# Short held steps of two harsh tones with gaps between them, softened at each end so nothing cracks.
steps=[(random.choice((180,240,620,910,1400)),random.random()>.3) for _ in range(10)]
def broken(t):
    pitch,on=steps[min(9,int(t/.03))]
    inside=(t%.03)/.03
    return .26*on*math.copysign(1,math.sin(2*math.pi*pitch*t))*min(1,12*inside,12*(1-inside))*(1-t/.3)**.5
write('glitch.wav',.3,broken)
# A blade: air that rushes up, a bite at a tenth of a second, then many thin, uneven steel tones and a scrape that die at once.
# Six versions were compared with a listening program. Fewer, purer tones sounded like a triangle.
steel=random.Random(41)
wind,edge=[0.0,0.0],[0.0,0.0]
tones=[(1870+steel.random()*7200,steel.random()*2*math.pi,8+steel.random()*22) for _ in range(26)]
def blade(t):
    u,noise=t-.11,steel.random()*2-1
    k=2*math.sin(math.pi*(700+5000*(min(1,t/.11)**2 if u<0 else math.exp(-9*u)))/RATE)
    wind[0]+=k*wind[1]
    wind[1]+=k*(noise-wind[0]-.7*wind[1])
    k=2*math.sin(math.pi*6200/RATE)
    edge[0]+=k*edge[1]
    edge[1]+=k*(noise-edge[0]-.35*edge[1])
    air=.4*wind[1]*(min(1,t/.11)**2.2 if u<0 else math.exp(-11*u))
    hit=0 if u<0 else .45*min(1,u*900)*sum(math.sin(2*math.pi*f*u*(1-.05*u)+p)*math.exp(-d*u) for f,p,d in tones)/7+.5*edge[1]*math.exp(-20*u)
    return LOUD*(air+hit)*min(1,(.7-t)*20)
LOUD=0.367   # so that its loudest instant is .62
write('slash.wav',.7,blade)
