"""Original chip score (22-24 s), tongue snap, spray pops and vomit hit; ElevenLabs is narration only."""
import argparse,importlib.util,json,wave
from pathlib import Path
import numpy as np
_spec=importlib.util.spec_from_file_location('bestiary_mix',Path(__file__).resolve().parents[1]/'EP17'/'sound.py')
_mod=importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_mod); mix=_mod.mix
def main():
    p=argparse.ArgumentParser()
    for key in ('timing','video','voice','output'): p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args(); timing=json.loads(a.timing.read_text()); dur=timing['duration']; rate=48000
    t=np.arange(round(dur*rate))/rate; rng=np.random.default_rng(23)
    bed=.025*np.sin(2*np.pi*55*t)+.015*np.sin(2*np.pi*110*t)
    for i in range(int(dur*2)):
        z=t-i*.5; env=np.exp(-np.maximum(z,0)*9)*(z>=0)*(z<.5)
        bed+=.023*env*np.sin(2*np.pi*[165,196,220,147][i%4]*z)
    c=[x[0] for x in timing['captions']]
    for k in range(int((c[5]-c[4])*9)):  # pulsed pops of the beetle's hot spray
        z=t-(c[4]+.1+k/9); env=np.exp(-np.maximum(z,0)*40)*(z>=0)*(z<.12)
        bed+=.10*env*rng.standard_normal(len(t))
    for pivot in (.06,c[2],c[5]+.4):
        z=t-pivot; env=np.exp(-np.maximum(z,0)*10)*(z>=0)*(z<.65)
        bed+=env*(.16*rng.standard_normal(len(t))+.12*np.sin(2*np.pi*(230*z-90*z*z)))
    z=t-(dur-.95); env=np.clip(z/.95,0,1)**2*(z>=0)  # rising whoosh that resolves into the opening tongue snap on loop
    bed+=.06*env*np.sin(2*np.pi*(180*z+260*z*z))+.02*env*rng.standard_normal(len(t))
    bed*=np.minimum(1,t/.03)*np.minimum(1,np.maximum(0,(dur-t)/.08))
    stereo=np.stack((bed,np.roll(bed,50)),axis=1)
    music=a.video.with_suffix('.wav')
    with wave.open(str(music),'wb') as f:
        f.setparams((2,2,rate,0,'NONE','not compressed')); f.writeframes((np.clip(stereo,-1,1)*32767).astype('<i2').tobytes())
    mix(a.video,music,a.voice,dur,a.output)
if __name__=='__main__': main()
