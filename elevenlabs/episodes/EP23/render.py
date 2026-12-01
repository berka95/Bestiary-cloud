"""Original procedural pixel-art animation for BESTIARY EP23 (Volta electric eel), 22-24 s."""
import argparse, json, math, random, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 270, 480, 30
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
MONO = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf'
rng = random.Random(23)
FAR = [(rng.randrange(W), rng.randrange(H), rng.randrange(1, 2)) for _ in range(70)]
NEAR = [(rng.randrange(W), rng.randrange(H), rng.randrange(2, 4)) for _ in range(28)]
STONES = [(rng.randrange(-20, W + 40), rng.randrange(395, 480), rng.randrange(8, 30)) for _ in range(40)]
ROOTS = [(rng.randrange(-10, W + 60), rng.randrange(70, 150)) for _ in range(7)]


def smooth(x):
    x = max(0., min(1., x)); return x * x * (3 - 2 * x)


def win(t, a, b, fade=.35):
    return smooth((t - a) / fade) * (1 - smooth((t - b) / fade))


def bolt(d, x, y, tx, ty, seed, scale=1):
    r = random.Random(seed); p = [(x, y)]
    for j in range(1, 9):
        a = j / 9; p.append((x + (tx - x) * a + r.randint(-9, 9), y + (ty - y) * a + r.randint(-10, 10)))
    p.append((tx, ty))
    for c, w in [('#205965', 9), ('#27b8c7', 5), ('#b9ffff', 2), ('#ffffff', 1)]:
        d.line(p, fill=c, width=max(1, int(w * scale)))


def background(d, t, pan, dark):
    phase = t * .55
    for y in range(0, H, 4):
        k = 1 - .45 * dark
        d.rectangle((0, y, W, y + 3), fill=(int((7 + y * .017) * k), int((39 - y * .038) * k) + 4, int((48 - y * .035) * k) + 6))
    for i in range(6):  # god rays, slow parallax
        x = 20 + i * 52 + 10 * math.sin(phase + i) - pan * .15
        d.polygon([(x, 0), (x + 16, 0), (x - 30, 390), (x - 62, 390)], fill=(10, int(39 - 14 * dark), int(44 - 14 * dark)))
    for x, y, r in FAR:
        px = int((x - pan * .25 + 6 * math.sin(phase + y)) % W); py = int((y - t * 4) % H)
        d.rectangle((px, py, px + r, py + r), fill='#2a5658')
    for x, y in ROOTS:  # flooded-forest roots hanging from above (mid layer)
        bx = (x - pan * .55) % (W + 80) - 40
        for k in range(4):
            pts = [(bx + k * 7 + int(4 * math.sin(phase + j * .7 + k)), j * 12) for j in range(y // 12)]
            d.line(pts, fill='#2b3a2a', width=3)
    for x, y, r in STONES:
        sx = (x - pan * .8) % (W + 60) - 30
        d.ellipse((sx - r, y - r // 3, sx + r, y + r // 3), fill='#233f37', outline='#345448')
    for i in range(20):
        x = (i * 29 + 7 - pan * .8) % (W + 20) - 10
        pts = [(x + int(7 * math.sin(phase * 2 + j * .6 + i)), 474 - j * 9) for j in range(10)]
        d.line(pts, fill='#315f47', width=3)


def eel(d, t, hx, hy, zoom, glow, mouth, fin):
    """Long eel facing right; ripple of the long anal fin under the belly (knifefish trait)."""
    phase = t * 5.5
    pts = []
    for j in range(46):
        a = j / 45
        pts.append((hx - 185 * a * zoom, hy + (10 + 16 * a) * math.sin(a * 6.5 - phase) * a * zoom + 40 * a * a * zoom))
    if fin > 0:  # anal fin runs almost the whole belly; draw rippling fringe
        for j in range(4, 44, 2):
            x, y = pts[j]; a = j / 45
            depth = (5 + 4 * math.sin(j * .9 - t * 14)) * zoom * (1 - a * .5)
            col = '#f6e27a' if fin > .5 and j % 4 == 0 else '#8f7a3e'
            d.line((x, y + 6 * zoom * (1 - a * .6), x - 2, y + 6 * zoom * (1 - a * .6) + depth), fill=col, width=2)
    for j in range(len(pts) - 1, 0, -1):
        a = j / 45; x, y = pts[j]; w = max(3, int((15 - 12 * a) * zoom))
        if glow > .05:
            gw = w + max(1, int(3 * glow))
            d.ellipse((x - gw, y - gw // 2 - 1, x + gw, y + gw // 2 + 1), fill=(30, int(90 + 110 * glow), int(100 + 110 * glow)))
        d.ellipse((x - w, y - w // 2, x + w, y + w // 2), fill='#182c26')
        if w >= 4:
            d.ellipse((x - w + 2, y - w // 2 + 2, x + w - 2, y + w // 2 - 1), fill='#5d5a3a')
            d.line((x - w + 3, y + w // 4, x + w - 3, y + w // 4), fill='#c9824a', width=2)  # orange throat/belly
    hw, hh = 25 * zoom, 13 * zoom
    d.ellipse((hx - hw, hy - hh, hx + hw, hy + hh), fill='#6a6440', outline='#2b2a1c', width=2)
    d.ellipse((hx - hw + 6, hy + 2, hx + hw - 4, hy + hh - 1), fill='#c9824a')
    ex, ey = hx + 9 * zoom, hy - 5 * zoom
    d.ellipse((ex - 2, ey - 2, ex + 3, ey + 3), fill='#171c1e'); d.point((int(ex + 1), int(ey - 1)), fill='white')
    open_ = int(9 * zoom * mouth)
    d.polygon([(hx + hw - 2, hy + 2), (hx + hw + 3, hy + 2 - open_ // 2), (hx + hw + 3, hy + 3 + open_ // 2)], fill='#1a0d0d')
    d.line((hx + 10 * zoom, hy + 5 * zoom, hx + hw, hy + 2), fill='#2b2216', width=2)


def prey(d, x, y, shake, stiff, t):
    if shake: x += random.Random(int(t * 60)).randint(-3, 3) * shake; y += random.Random(int(t * 61)).randint(-3, 3) * shake
    tail = 0 if stiff > .5 else 5 * math.sin(t * 18)
    d.polygon([(x + 9, y), (x + 20, y - 7 + tail), (x + 20, y + 7 + tail)], fill='#a8b6a1')
    d.ellipse((x - 12, y - 6, x + 10, y + 6), fill='#b8d5ce' if stiff < .5 else '#e6f2ee', outline='#536b6b')
    d.line((x - 9, y + 1, x + 6, y + 1), fill='#d24b4b', width=1)
    d.point((int(x - 7), int(y - 1)), fill='#091821')


def hud(d, t, caps, volts, label_amt):
    f = ImageFont.truetype(MONO, 9)
    d.rectangle((6, 6, 112, 20), fill='#0b2326', outline='#3c8c8e')
    d.text((10, 9), 'EP23 · E. VOLTAI', font=f, fill='#bff3e8')
    if volts > 0:
        v = int(860 * volts)
        d.rectangle((150, 6, 264, 34), fill='#0b2326', outline='#62dce0')
        d.text((156, 9), 'TEGANGAN', font=f, fill='#62dce0')
        for j in range(10):
            on = j < int(10 * volts)
            d.rectangle((156 + j * 10, 22, 163 + j * 10, 30), fill=('#fff4a1' if j > 7 else '#62dce0') if on else '#163638')
        big = ImageFont.truetype(FONT, 30)
        d.text((135, 92), f'{v} V', font=big, anchor='mm', fill='#fff4a1', stroke_width=2, stroke_fill='#0b2326')
        if v >= 800:
            d.text((135, 116), '≈4× TEGANGAN STOPKONTAK', font=f, anchor='mm', fill='#bff3e8', stroke_width=1, stroke_fill='#0b2326')
    if label_amt > 0:
        y = int(48 - 20 * (1 - label_amt))
        d.rectangle((40, y, 230, y + 30), fill='#0b2326', outline='#d3b76c')
        d.text((135, y + 9), 'ORDO GYMNOTIFORMES', font=f, anchor='mm', fill='#f6e27a')
        d.text((135, y + 21), 'IKAN PISAU · BUKAN BELUT', font=f, anchor='mm', fill='#bff3e8')


LOOP = 1.0  # final second pre-rolls the opening so the Short loops seamlessly


def scene(t, timing):
    dur = timing['duration']; c = [x[0] for x in timing['captions']]
    # Scene boundaries are the start times of narration cues.
    s_rec, s_not, s_hunt, s_shock, s_freeze, s_strike = c[1], c[3], c[5], c[6], c[7], c[8]
    end_fade = 0.
    hit_open = max(0., 1 - abs(t - .35) / .5)
    hit_hunt = win(t, s_shock + .1, s_freeze + .2, .2)
    volts = smooth((t - s_rec) / 1.6) * (1 - smooth((t - s_not) / .4))
    if t < s_rec:
        volts = smooth(t / .35) * (1 - smooth((t - (s_rec - .2)) / .3))
    label = win(t, s_not + .1, s_hunt - .1)
    pan = 40 * t + 60 * smooth((t - s_not) / 2)
    dark = win(t, s_hunt - .2, s_strike + 1.2, .5)
    im = Image.new('RGB', (W, H)); d = ImageDraw.Draw(im)
    background(d, t, pan, dark)
    # Camera: close & punchy opening, wide during record, side-on fin view, ambush framing for hunt.
    zoom = 1.25 - .2 * smooth((t - s_rec) / .8) + .15 * smooth((t - s_not) / .8) - .1 * smooth((t - s_hunt) / .8)
    hx = 175 + 9 * math.sin(t * 1.1); hy = 230 + 8 * math.cos(t * .9)
    hx -= 25 * win(t, s_not, s_hunt)  # show fin along belly
    hx -= 40 * win(t, s_hunt, s_strike)  # lurk back among roots
    lunge = smooth((t - s_strike) / .35)
    hx += 60 * lunge * (1 - end_fade * .3)
    preyx = 250 - 30 * smooth((t - s_hunt) / 1.4); preyy = hy - 30 + 6 * math.sin(t * 3)
    if t < s_rec:
        preyx, preyy = 232, hy - 34
    mouth = max(lunge * (1 - smooth((t - s_strike - .6) / .3)), hit_open * .4)
    glow = max(hit_open, hit_hunt, .5 * volts * (.5 + .5 * math.sin(t * 14)))
    eel(d, t, hx, hy, zoom, glow, mouth, label)
    show_prey = t < s_rec - .1 or (s_hunt <= t < s_strike + .45)
    if show_prey:
        shake = max(hit_open, hit_hunt)
        stiff = win(t, s_freeze, s_strike + .5, .15)
        if t < s_rec: stiff = smooth((t - .5) / .2)
        if t >= s_strike: preyx = preyx + (hx + 26 - preyx) * lunge; preyy = preyy + (hy - preyy) * lunge
        prey(d, preyx, preyy, shake, stiff, t)
        if shake > .05:
            for i in range(3):
                bolt(d, hx - 18 + i * 8, hy - 6, preyx, preyy + i * 4, int(t * 12) + i * 53)
    if s_strike + .3 < t < s_strike + .9:  # bubbles burst after the gulp
        for i in range(8):
            a = (t - s_strike - .3) / .6
            d.ellipse((hx + 20 + i * 4 - 2, hy - 10 - a * 40 - i * 5, hx + 23 + i * 4, hy - 7 - a * 40 - i * 5), outline='#9ee9ea')
    for x, y, r in NEAR:  # foreground particles, fastest parallax
        px = int((x - pan * 1.4) % W); py = int((y + 10 * math.sin(t + x)) % H)
        d.rectangle((px, py, px + r, py + r), fill='#3f7b7c')
    flash = max(hit_open, hit_hunt * .6) * (.5 + .5 * math.sin(t * 50))
    if flash > .3:
        ov = Image.new('RGB', (W, H), (185, 255, 255)); im = Image.blend(im, ov, min(.35, flash * .3)); d = ImageDraw.Draw(im)
    hud(d, t, c, volts, label)
    return im, (hit_open > .2 or hit_hunt > .2)


def frame(t, timing):
    dur = timing['duration']
    im, shaking = scene(t, timing)
    if t > dur - LOOP:  # crossfade into the pre-roll of frame 0 (t - dur < 0)
        pre, pre_shake = scene(t - dur, timing)
        a = smooth((t - (dur - LOOP)) / (LOOP * .7))
        im = Image.blend(im, pre, a); shaking = pre_shake if a > .5 else shaking
    shift = 0
    if shaking:
        shift = random.Random(int(t * 30)).randint(-3, 3)
    im = im.resize((1080, 1920), Image.Resampling.NEAREST)
    if shift:
        im = im.transform(im.size, Image.Transform.AFFINE, (1, 0, shift * 4, 0, 1, 0), fill=1, fillcolor=(4, 18, 22))
    d = ImageDraw.Draw(im)
    cap = next((x[2] for x in timing['captions'] if x[0] <= t < x[1]), None)
    if cap:
        rows = [' '.join(r.split()).upper() for r in cap.split('\n')]
        for i, row in enumerate(rows):
            size = 64; font = ImageFont.truetype(FONT, size)
            while d.textlength(row, font=font) > 900:
                size -= 2; font = ImageFont.truetype(FONT, size)
            d.text((540, 1290 + i * 80), row, font=font, anchor='mm', fill='#fff9e8', stroke_width=6, stroke_fill='#102028')
    return im


def main():
    p = argparse.ArgumentParser(); p.add_argument('--timing', type=Path, required=True); p.add_argument('--output', type=Path, required=True); a = p.parse_args()
    timing = json.loads(a.timing.read_text())
    proc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pixel_format', 'rgb24', '-video_size', '1080x1920', '-framerate', '30', '-i', '-', '-an', '-c:v', 'libx264', '-threads', '3', '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p', str(a.output)], stdin=subprocess.PIPE)
    try:
        for i in range(round(timing['duration'] * FPS)):
            proc.stdin.write(frame(i / FPS, timing).tobytes())
    finally:
        proc.stdin.close()
        if proc.wait(): raise RuntimeError('FFmpeg failed')


if __name__ == '__main__':
    main()
