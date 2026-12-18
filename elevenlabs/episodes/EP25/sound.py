"""Original chip score (30 s cut, looping) with hits on each shot change; ElevenLabs is narration only."""
import argparse,importlib.util,json,wave
from pathlib import Path
import numpy as np
_spec=importlib.util.spec_from_file_location('bestiary_mix',Path(__file__).resolve().parents[1]/'EP17'/'sound.py')
_mod=importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_mod); mix=_mod.mix
def main():
    p=argparse.ArgumentParser()
    for key in ('timing','video','voice','output'): p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args(); timing=json.loads(a.timing.read_text()); dur=timing['duration']; rate=48000
    t=np.arange(round(dur*rate))/rate; rng=np.random.default_rng(25)
    c=[x[0] for x in timing['captions']]
    # deep-water pad + plucked minor arpeggio, a step brighter after the insulin twist
    bed=.022*np.sin(2*np.pi*49*t)*(1+.3*np.sin(2*np.pi*.25*t))+.010*np.sin(2*np.pi*98.5*t)
    notes=[147,175,220,262,233,175,196,220]
    for i in range(int(dur*4)):
        z=t-i*.25; env=np.exp(-np.maximum(z,0)*12)*(z>=0)*(z<.25)
        f=notes[i%8]*(1.122 if i*.25>=c[5] else 1)
        bed+=.016*env*np.sign(np.sin(2*np.pi*f*z))
    def hit(at,gain=.14,sweep=(260,-110),noise=.12,decay=10):
        z=t-at; env=np.exp(-np.maximum(z,0)*decay)*(z>=0)*(z<.6)
        return env*(noise*rng.standard_normal(len(t))+gain*np.sin(2*np.pi*(sweep[0]*z+sweep[1]*z*z)))
    def zip_(at,gain=.06):                                   # harpoon "thwip"
        z=t-at; env=np.exp(-np.maximum(z,0)*22)*(z>=0)*(z<.25)
        return gain*env*np.sin(2*np.pi*(900*z+5200*z*z))
    bed+=hit(.03,.08,(240,-100),.05)                  # soft opening pulse (loop landing)
    bed+=zip_(c[1])                                    # strike under "Salah!"
    z=t-c[1]; env=(z>=0)*(z<.32)                    # "SALAH!" buzzer
    bed+=.06*env*np.sign(np.sin(2*np.pi*(150-60*np.clip(z,0,1))*z))
    for k in range(5):                               # X-ray scan beeps
        z=t-(c[2]+.1+k*.22); env=np.exp(-np.maximum(z,0)*30)*(z>=0)*(z<.1)
        bed+=.045*env*np.sin(2*np.pi*1320*z)
    bed+=zip_(c[2]+.4,.05)                           # harpoon fires in the cutaway
    for k in range(6):                               # venom drips through the hollow tooth
        z=t-(c[3]+.15+k*.3); env=np.exp(-np.maximum(z,0)*25)*(z>=0)*(z<.15)
        bed+=.035*env*np.sin(2*np.pi*(700-1500*z)*z)
    bed+=zip_(c[4]+.7,.06)+hit(c[4]+.85,.12,(200,-80),.10,9)  # sting on the hand
    z=t-c[5]; env=np.clip(z/.6,0,1)*(z>=0)*(z<c[6]-c[5]+.05)  # riser into the twist
    bed+=.05*env*np.sin(2*np.pi*(200*z+500*z*z))
    for k in range(8):                               # bubbly insulin cloud
        z=t-(c[6]+.1+k*.18); env=np.exp(-np.maximum(z,0)*18)*(z>=0)*(z<.2)
        bed+=.03*env*np.sin(2*np.pi*(500+90*k+1800*z)*z)
    z=t-c[7]; env=np.clip(z/.3,0,1)*np.exp(-np.maximum(z,0)*.8)*(z>=0)*(z<c[8]-c[7])  # sugar meter draining
    bed+=.035*env*np.sign(np.sin(2*np.pi*(440-260*np.clip(z/1.6,0,1))*z))
    bed+=hit(c[8]+.75,.12,(120,-60),.06,7)           # gulp
    bed+=zip_(c[9]+.5,.06)+hit(c[9]+.85,.08,(160,-60),.05,10)  # harpoon inside the false mouth
    bed+=hit(c[10],.05,(400,-200),.05,18)              # shot-change whoosh
    z=t-(dur-.95); env=np.clip(z/.95,0,1)**2*(z>=0)  # rising whoosh that lands on the opening pulse when it loops
    bed+=.05*env*np.sin(2*np.pi*(180*z+260*z*z))+.02*env*rng.standard_normal(len(t))
    bed*=np.minimum(1,t/.03)*np.minimum(1,np.maximum(0,(dur-t)/.08))
    stereo=np.stack((bed,np.roll(bed,50)),axis=1)
    music=a.video.with_suffix('.wav')
    with wave.open(str(music),'wb') as f:
        f.setparams((2,2,rate,0,'NONE','not compressed')); f.writeframes((np.clip(stereo,-1,1)*32767).astype('<i2').tobytes())
    mix(a.video,music,a.voice,dur,a.output)
if __name__=='__main__': main()
