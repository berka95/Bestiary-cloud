"""Original underwater chip score, bubbles, and synchronized VO mix for EP22."""
import argparse
import importlib.util
import json
import math
import wave
from pathlib import Path
import numpy as np

BASE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("bestiary_mix",BASE.parent/"EP17"/"sound.py")
mix=importlib.util.module_from_spec(spec); spec.loader.exec_module(mix)
RATE=48000

def main():
    p=argparse.ArgumentParser()
    for n in ("timing","video","voice","output"): p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args(); timing=json.loads(a.timing.read_text()); duration=timing["duration"]
    t=np.arange(round(RATE*duration))/RATE; audio=np.zeros(len(t),dtype=np.float64)
    audio += .011*np.sin(2*np.pi*55*t)*(0.76+0.24*np.sin(2*np.pi*t/duration*3))
    audio += .004*np.sin(2*np.pi*82*t+0.3*np.sin(2*np.pi*.21*t))
    beat=duration/48
    def note(start,freq,length,gain,fall=5):
        i=round(start*RATE); n=min(round(length*RATE),len(t)-i)
        if n<=0:return
        q=np.arange(n)/RATE; env=np.minimum(1,q*90)*np.exp(-fall*q/length)
        audio[i:i+n]+=gain*env*(np.sin(2*np.pi*freq*q)+.22*np.sin(6*np.pi*freq*q))
    scale=(55,58,62,65,62,58,53,58)
    for i in range(48):
        note((i+.12)*beat,440*2**((scale[i%8]-69)/12),beat*1.35,.020)
        if i%4==0: note((i+.12)*beat,110,.48,.016,3)
    starts=[row[0] for row in timing["captions"]]
    # soft bubble plips at the opening and on the experimental reveal
    for j,(when,f) in enumerate(((.14,530),(1.0,710),(starts[7]+.15,620),(starts[10]+.12,790),(duration-.6,880))):
        note(when,f,.17,.035,8)
    audio*=np.clip(t/.09,0,1)*np.clip((duration-t)/.25,0,1)
    bed=a.video.with_suffix(".wav")
    with wave.open(str(bed),"wb") as w:
        w.setparams((2,2,RATE,0,"NONE","not compressed"))
        pcm=np.rint(np.clip(audio,-1,1)*32767).astype("<i2")
        w.writeframes(np.repeat(pcm[:,None],2,axis=1).tobytes())
    mix.mix(a.video,bed,a.voice,duration,a.output)

if __name__=="__main__": main()
