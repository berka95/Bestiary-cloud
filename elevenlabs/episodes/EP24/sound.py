"""Original chip score (22-24 s) with a hit on every shot change; ElevenLabs is narration only."""
import argparse,importlib.util,json,wave
from pathlib import Path
import numpy as np
_spec=importlib.util.spec_from_file_location('bestiary_mix',Path(__file__).resolve().parents[1]/'EP17'/'sound.py')
_mod=importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_mod); mix=_mod.mix
def main():
    p=argparse.ArgumentParser()
    for key in ('timing','video','voice','output'): p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args(); timing=json.loads(a.timing.read_text()); dur=timing['duration']; rate=48000
    t=np.arange(round(dur*rate))/rate; rng=np.random.default_rng(24)
    c=[x[0] for x in timing['captions']]
    # driving pulse bass + arpeggio, a step brighter after the bonus-fact twist
    bed=.024*np.sin(2*np.pi*55*t)+.014*np.sign(np.sin(2*np.pi*110*t))*.5
    notes=[165,196,247,220,147,196,175,220]
    for i in range(int(dur*4)):
        z=t-i*.25; env=np.exp(-np.maximum(z,0)*14)*(z>=0)*(z<.25)
        f=notes[i%8]*(1.122 if i*.25>=c[5] else 1)
        bed+=.018*env*np.sign(np.sin(2*np.pi*f*z))
    def hit(at,gain=.14,sweep=(260,-110),noise=.12,decay=10):
        z=t-at; env=np.exp(-np.maximum(z,0)*decay)*(z>=0)*(z<.6)
        return env*(noise*rng.standard_normal(len(t))+gain*np.sin(2*np.pi*(sweep[0]*z+sweep[1]*z*z)))
    bed+=hit(.03,.12,(320,-140),.08)                  # opening jaw snap
    z=t-c[1]; env=(z>=0)*(z<.32)                    # "SALAH!" buzzer
    bed+=.06*env*np.sign(np.sin(2*np.pi*(150-60*np.clip(z,0,1))*z))
    for k in range(6):                               # scan beeps on the X-ray
        z=t-(c[2]+.1+k*.22); env=np.exp(-np.maximum(z,0)*30)*(z>=0)*(z<.1)
        bed+=.05*env*np.sin(2*np.pi*1320*z)
    bed+=hit(c[3]+.2,.16,(200,-80),.16,9)            # bite on the deer
    bed+=hit(c[4],.08,(180,-160),.04,6)              # pressure drop
    z=t-c[5]; env=np.clip(z/.6,0,1)*(z>=0)*(z<c[6]-c[5]+.05)  # riser into the twist
    bed+=.05*env*np.sin(2*np.pi*(200*z+500*z*z))
    for k,fr in enumerate((2093,2637,3136)):         # metallic "iron" ting
        z=t-(c[6]+.15+k*.04); env=np.exp(-np.maximum(z,0)*5)*(z>=0)
        bed+=.035*env*np.sin(2*np.pi*fr*z)
    mid=(c[7]+c[8])/2
    for at in (c[7],mid,c[8]): bed+=hit(at,.05,(400,-200),.05,18)  # shot-change whooshes
    z=t-(dur-.95); env=np.clip(z/.95,0,1)**2*(z>=0)  # rising whoosh that lands on the opening snap when it loops
    bed+=.05*env*np.sin(2*np.pi*(180*z+260*z*z))+.02*env*rng.standard_normal(len(t))
    bed*=np.minimum(1,t/.03)*np.minimum(1,np.maximum(0,(dur-t)/.08))
    stereo=np.stack((bed,np.roll(bed,50)),axis=1)
    music=a.video.with_suffix('.wav')
    with wave.open(str(music),'wb') as f:
        f.setparams((2,2,rate,0,'NONE','not compressed')); f.writeframes((np.clip(stereo,-1,1)*32767).astype('<i2').tobytes())
    mix(a.video,music,a.voice,dur,a.output)
if __name__=='__main__': main()
