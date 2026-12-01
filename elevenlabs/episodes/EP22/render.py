"""Render an animated, pixel-art parrotfish cocoon episode for BESTIARY EP22."""
import argparse
import json
import math
import random
import subprocess
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 270, 480, 30
INK = (227, 243, 231)
MINT = (139, 238, 215)
GOLD = (255, 224, 154)
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
BOLD = str(FONT_DIR / "DejaVuSansCondensed-Bold.ttf")
MONO = str(FONT_DIR / "DejaVuSansMono-Bold.ttf")
RNG = random.Random(2212)
DUST = [(RNG.randrange(W), RNG.randrange(90, 470), RNG.random()) for _ in range(120)]


def ease(t, a, b):
    x = max(0.0, min(1.0, (t-a)/(b-a)))
    return x*x*(3-2*x)


def background(t, cam):
    im = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(im)
    for y in range(0, H, 3):
        q = y/H
        c = (int(3+5*q), int(16+34*q), int(31+35*q))
        d.rectangle((0,y,W,y+2), fill=c)
    # distant reef and shafts of moonlit water
    for j in range(4):
        x = (j*91 - int(cam*.28)) % (W+80) - 40
        d.polygon([(x-15,220),(x-9,170+j%2*22),(x+1,160+j%2*20),
                   (x+10,180),(x+15,230)], fill=(12,46,53))
        d.line((x+1,171,x+5,210), fill=(20,64,67), width=2)
    for k in range(3):
        x = 24+k*112-int(cam*.1)
        d.polygon([(x,40),(x+22,43),(x-24,292),(x-43,290)], fill=(12,43,55))
    # foreground reef shelf slides at a different rate
    scroll = int(cam*.62)
    d.polygon([(-20,341),(25,326),(52,335),(78,319),(110,333),(143,320),
               (171,337),(203,324),(243,334),(290,321),(290,500),(-20,500)],
              fill=(29,67,63))
    for j in range(7):
        x = (j*53-scroll) % (W+36)-18
        y = 333 + int(3*math.sin(t*1.3+j))
        col = ((38,111,87),(76,151,103),(40,108,119))[j%3]
        for side in (-1,1):
            sway = int(4*math.sin(t*1.6+j+side))
            d.line([(x,y),(x+side*5+sway,y-13),(x+side*9+sway,y-27-j%3*5)],
                   fill=col, width=2)
            d.line((x+side*5+sway,y-13,x+side*12+sway,y-18), fill=col)
    for x,y,k in DUST:
        xx=(x+int(t*(4+4*k))-int(cam*.35))%(W+4)-2
        yy=y+int(2*math.sin(t*1.5+k*8))
        v=int(38+30*k)
        d.point((xx,yy), fill=(v//2,v,v+9))
    return im


def parrotfish(d, t, x, y, scale=1.0):
    # Body and fins are drawn in a compact 16-bit side view; all landmarks breathe with the swimming cycle.
    bob = 2*math.sin(t*4.4)
    tail = 7*math.sin(t*7.2)
    fin = 3*math.sin(t*10.0)
    def p(a,b): return (int(x+a*scale), int(y+(b+bob)*scale))
    def poly(points, fill, outline=None):
        d.polygon([p(a,b) for a,b in points], fill=fill, outline=outline)
    def line(points, fill, width=1):
        d.line([p(a,b) for a,b in points], fill=fill, width=max(1,int(width*scale)))
    # fins
    poly([(-27,-2),(-39,-13-tail*.3),(-43,-10+tail),(-40,0),(-43,10+tail),(-38,14),(-27,6)],(44,94,87),(13,42,48))
    line([(-37,-9),(-39,0),(-37,10)],(105,173,134))
    poly([(-22,-9),(-11,-19-fin),(4,-20-fin),(11,-9)],(57,135,112),(19,66,69))
    poly([(-17,8),(-5,15+fin),(7,22+fin),(1,7)],(48,119,109),(18,59,66))
    # colorful body
    poly([(-30,-4),(-24,-12),(-9,-16),(8,-14),(21,-8),(30,-2),(29,8),(18,14),(1,16),(-16,13),(-29,6)],
         (45,129,121),(8,48,61))
    poly([(-25,0),(-13,-9),(2,-10),(18,-4),(25,1),(12,6),(-7,7)],(84,168,128))
    poly([(-24,5),(-11,8),(6,9),(20,5),(15,12),(1,15),(-15,12)],(34,98,100))
    # scale marks
    for i in range(5):
        xx=-14+i*6
        line([(xx,-5),(xx+2,-2)],(145,207,149))
    # head, parrot-like beak, eye
    poly([(18,-8),(29,-5),(35,-1),(34,4),(27,7),(19,6)],(241,185,104),(74,70,56))
    line([(29,1),(35,2),(32,5),(27,4)],(57,55,54))
    ex,ey=p(22,-5)
    d.ellipse((ex-2,ey-2,ex+2,ey+2),fill=(8,29,37),outline=(252,233,171))
    d.point((ex-1,ey-1),fill=(255,255,216))
    # pectoral fin cycles back and forth
    poly([(7,1),(14,3),(9,10+fin),(2,8)],(61,145,135),(22,71,76))
    line([(7,3),(7,8+fin)],(132,205,154))


def parasitic_isopod(d,x,y,t,fade=1):
    if fade<=0: return
    # Tiny gnathiid shape, intentionally stylized as a visible study illustration.
    c=(int(143*fade),int(113*fade),int(100*fade))
    d.ellipse((x-3,y-2,x+4,y+2),fill=c,outline=(45,55,58))
    d.point((x+3,y-1),fill=(235,194,148))
    for side in (-1,1):
        for j in range(3):
            sway=int(2*math.sin(t*12+j+side))
            d.line((x+side*1,y+side*1,x+side*(4+j),y+side*(3+j%2)+sway),fill=c)


def overlay(t, timing, cue_index):
    im=Image.new("RGBA",(W,H),(0,0,0,0)); d=ImageDraw.Draw(im)
    d.rectangle((17,48,253,69),fill=(4,24,29,235))
    d.rectangle((17,48,19,69),fill=MINT+(255,))
    d.text((25,53),"BESTIARY 16-BIT",font=font(MONO,9),fill=INK)
    d.text((247,53),"EP22",font=font(MONO,9),fill=GOLD,anchor="ra")
    d.rectangle((17,71,253,72),fill=(66,117,117,180))
    d.rectangle((17,71,17+int(236*t/timing["duration"]),72),fill=(142,231,205,235))
    labels=["KANTONG LENDIR?!","DIBUAT SENDIRI","IKAN KAKATUA","CHLORURUS SORDIDUS",
            "MALAM HARI","MEMBUNGKUS TUBUH","SELUBUNG LENDIR","UJI ILMIAH",
            "GNATHIID","TANPA SELUBUNG","LEBIH SERING DISERANG","PELINDUNG MALAM"]
    label=labels[min(cue_index,len(labels)-1)]
    font_label=font(MONO,8)
    d.rectangle((17,88,253,106),fill=(5,28,32,206))
    d.rectangle((17,88,19,106),fill=MINT+(255,))
    d.text((25,93),label,font=font_label,fill=INK)
    if t < .95:
        hook="TIDUR DALAM LENDIR?!"
        d.text((135,125),hook,font=font(BOLD,17),fill=GOLD,anchor="ma",stroke_width=1,stroke_fill=(3,13,18))
    caption=timing["captions"][cue_index][2]
    rows=caption.splitlines(); top=337 if len(rows)>1 else 346
    d.rectangle((17,top,253,top+(42 if len(rows)>1 else 25)),fill=(2,13,20,238))
    d.rectangle((17,top,19,top+(42 if len(rows)>1 else 25)),fill=MINT+(255,))
    y=top+5
    for row in rows:
        d.text((135,y),row,font=font(BOLD,13),fill=(255,250,232),anchor="ma",stroke_width=1,stroke_fill=(1,8,13))
        y+=16
    return im


@lru_cache(maxsize=128)
def font(path,size): return ImageFont.truetype(path,size)


def frame(t,timing,factor):
    cues=timing["captions"]
    idx=max(0,next((i for i,row in enumerate(cues) if row[0]<=t),0))
    for j,row in enumerate(cues):
        if row[0]<=t< (cues[j+1][0] if j+1<len(cues) else timing["duration"]):
            idx=j;break
    cam=t*3.3+12*math.sin(t*.4)
    im=background(t,cam).convert("RGBA")
    d=ImageDraw.Draw(im)
    # A cocoon is already visible in the opening frame; its strands tighten over the first seconds.
    form=.48+.52*ease(t,.1,3.2)
    fishx=136+4*math.sin(t*.43)
    fishy=248+3*math.sin(t*.8)
    if t<1.3:
        # immediate shimmering cocoon motion makes the opening frame visibly alive
        form=.63+.18*math.sin(t*6)
    # transparent cocoon silhouette, glints and moving strands
    cx,cy=fishx,fishy
    rx,ry=57*form,38*form
    for k in range(5):
        wob=2*math.sin(t*2+k*.9)
        box=(int(cx-rx+k*1.5),int(cy-ry+wob),int(cx+rx-k*1.5),int(cy+ry-wob))
        col=(104,225,219,105-k*12)
        d.ellipse(box,outline=col,width=1)
    for j in range(11):
        a=t*1.4+j*2*math.pi/11
        px=cx+math.cos(a)*rx*.84; py=cy+math.sin(a)*ry*.8
        d.rectangle((int(px-1),int(py-1),int(px+1),int(py+1)),fill=(198,255,236,210))
    for j in range(6):
        x=24+j*46-int(t*14)%46
        y=130+(j*41)%186+int(4*math.sin(t*2+j))
        r=1+j%2
        d.ellipse((x-r,y-r,x+r,y+r),outline=(113,216,211,140))
    # Fish swims inside the moving cocoon
    parrotfish(d,t,fishx,fishy,1.2)
    # Stylized gnathiids appear later; cocoon association is shown without implying perfect immunity.
    show=ease(t,8.0,9.3)
    isopod_x=214-int(49*ease(t,8.3,12.2))
    isopod_y=230+int(11*math.sin(t*2.4))
    parasitic_isopod(d,isopod_x,isopod_y,t,show)
    if t>=9.4 and t<16:
        d.line((isopod_x-8,isopod_y-13,isopod_x+8,isopod_y-13),fill=(255,224,154),width=1)
        d.line((isopod_x,isopod_y-17,isopod_x,isopod_y-9),fill=(255,224,154),width=1)
    if 14<=t<19:
        # comparison cue: unprotected fish on the right draws more parasite marks
        ghost=1-ease(t,18,19)
        d.ellipse((207,276,219,284),fill=(42,112,99),outline=(11,51,56))
        parasitic_isopod(d,218,274,t,ghost)
        parasitic_isopod(d,205,284,t+1,ghost)
    # foreground reef silhouette travels separately from distant water
    d=ImageDraw.Draw(im)
    for j in range(3):
        x=(j*105-int(cam*.8))%(W+100)-45
        d.ellipse((x,320,x+53,353),fill=(37,81,72))
    im.alpha_composite(overlay(t,timing,idx))
    if factor!=1: im=im.resize((W*factor,H*factor),Image.Resampling.NEAREST)
    return im.convert("RGB")


def render(timing,output,factor=4):
    proc=subprocess.Popen(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","rawvideo",
      "-pixel_format","rgb24","-video_size",f"{W*factor}x{H*factor}","-framerate",str(FPS),"-i","-",
      "-an","-c:v","libx264","-threads","3","-preset","veryfast","-crf","16",
      "-pix_fmt","yuv420p","-movflags","+faststart","-color_primaries","bt709",
      "-color_trc","bt709","-colorspace","bt709",str(output)],stdin=subprocess.PIPE)
    try:
        for n in range(round(timing["duration"]*FPS)):
            proc.stdin.write(frame(n/FPS,timing,factor).tobytes())
    finally:
        proc.stdin.close()
        if proc.wait()!=0: raise RuntimeError("FFmpeg failed to encode EP22 video")


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--timing",type=Path,required=True)
    ap.add_argument("--output",type=Path,required=True)
    ap.add_argument("--size",type=int,choices=(1,2,4),default=4)
    args=ap.parse_args()
    render(json.loads(args.timing.read_text()),args.output,args.size)
