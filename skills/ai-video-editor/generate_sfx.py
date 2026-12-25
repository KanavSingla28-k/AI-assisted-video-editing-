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
