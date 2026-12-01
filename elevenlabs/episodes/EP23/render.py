"""Original procedural pixel-art animation for BESTIARY EP23: bombardier beetle vs toad (22-24 s, looping)."""
import argparse, json, math, random, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 270, 480, 30
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
MONO = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf'
GROUND = 352
LOOP = 1.0  # final second pre-rolls the opening so the Short loops seamlessly
rng = random.Random(2323)
STARS = [(rng.randrange(W), rng.randrange(0, 160), rng.random()) for _ in range(40)]
FIREFLIES = [(rng.uniform(0, W), rng.uniform(150, 330), rng.uniform(0, 6.3)) for _ in range(14)]
GRASS_FAR = [(rng.randrange(-20, W + 120), rng.randrange(10, 26)) for _ in range(40)]
GRASS_NEAR = [(rng.randrange(-20, W + 160), rng.randrange(18, 40)) for _ in range(18)]
LEAVES = [(rng.randrange(-20, W + 80), rng.randrange(GROUND + 4, H), rng.choice(['#5b4026', '#6e4b2a', '#47321f', '#7a5a2e'])) for _ in range(70)]
BLOBS = [(rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(4, 11)) for _ in range(26)]


def smooth(x):
    x = max(0., min(1., x)); return x * x * (3 - 2 * x)


def win(t, a, b, fade=.3):
    return smooth((t - a) / fade) * (1 - smooth((t - b) / fade))


def night(d, t, pan):
    for y in range(0, H, 4):
        k = y / H
        d.rectangle((0, y, W, y + 3), fill=(int(10 + 14 * k), int(18 + 26 * k), int(38 + 10 * k)))
    d.ellipse((196 - pan * .05, 46, 236 - pan * .05, 86), fill='#e9e4c4')
    d.ellipse((204 - pan * .05, 50, 240 - pan * .05, 84), fill='#c9c4a4')
    for x, y, p in STARS:
        if math.sin(t * 2 + p * 9) > -.3:
            d.point((int((x - pan * .08) % W), y), fill='#cfd8ff')
    # distant tree line (slow parallax)
    for i in range(12):
        x = (i * 30 - pan * .25) % (W + 60) - 30
        d.polygon([(x - 26, 300), (x, 170 + (i * 37) % 60), (x + 26, 300)], fill='#132a2a')
    for x, h in GRASS_FAR:
        gx = (x - pan * .5) % (W + 140) - 20
        d.line((gx, GROUND, gx + 3 * math.sin(t * 1.4 + x), GROUND - h), fill='#1f4a37', width=2)
    d.rectangle((0, GROUND, W, H), fill='#2e2418')
    for x, y, c in LEAVES:
        lx = (x - pan * .9) % (W + 100) - 20
        d.ellipse((lx - 6, y - 2, lx + 6, y + 2), fill=c)
    for x, y, p in FIREFLIES:
        fx = (x + 10 * math.sin(t * .7 + p) - pan * .6) % W; fy = y + 8 * math.cos(t * .9 + p)
        a = .5 + .5 * math.sin(t * 3 + p * 4)
        if a > .35:
            d.rectangle((fx, fy, fx + 1, fy + 1), fill=(int(180 + 70 * a), int(220 + 30 * a), 90))


def toad(d, t, x, y, s, mouth, squash, eyes_closed, bulge, tongue_to=None):
    """Chunky pixel toad facing right; (x, y) is the belly-on-ground point."""
    sx, sy = s * (1 + .12 * squash), s * (1 - .15 * squash)
    breathe = 1 + .03 * math.sin(t * 4)
    body = (x - 46 * sx, y - 52 * sy * breathe, x + 40 * sx, y)
    d.ellipse((x - 40 * sx, y - 10 * sy, x - 10 * sx, y + 4 * sy), fill='#4d5a2a', outline='#232812')  # hind leg
    d.ellipse(body, fill='#7a7a3a', outline='#2a2a14', width=2)
    for i, (bx, by, r) in enumerate([(-30, -36, 4), (-14, -44, 3), (2, -40, 4), (-22, -22, 3), (-4, -26, 5), (14, -32, 3)]):
        d.ellipse((x + bx * sx - r, y + by * sy - r, x + bx * sx + r, y + by * sy + r), fill='#5e5f2b')
    if bulge > 0:  # swallowed beetle shows as a moving lump
        bx, by = x - 4 * sx, y - 16 * sy
        r = 7 * bulge * s
        d.ellipse((bx - r, by - r * .7, bx + r, by + r * .7), fill='#8a8a44', outline='#2a2a14')
    d.ellipse((x - 8 * sx, y - 18 * sy, x + 34 * sx, y + 2 * sy), fill='#c9b67a')  # pale belly/throat
    head_y = y - 44 * sy
    d.ellipse((x + 6 * sx, head_y - 14 * sy, x + 52 * sx, head_y + 24 * sy), fill='#7a7a3a', outline='#2a2a14', width=2)
    ex, ey = x + 30 * sx, head_y - 8 * sy
    d.ellipse((ex - 8 * s, ey - 8 * s, ex + 8 * s, ey + 6 * s), fill='#6b6a30', outline='#2a2a14')
    if eyes_closed > .5:
        d.line((ex - 6 * s, ey, ex + 6 * s, ey), fill='#1c1c0c', width=2)
    else:
        d.ellipse((ex - 5 * s, ey - 5 * s, ex + 5 * s, ey + 4 * s), fill='#d8a531')
        d.rectangle((ex - 4 * s, ey - 1 * s, ex + 4 * s, ey + 1 * s), fill='#111')
    d.ellipse((x + 16 * sx, head_y + 4 * sy, x + 26 * sx, head_y + 12 * sy), fill='#5e5f2b')  # parotoid gland
    mx, my = x + 50 * sx, head_y + 12 * sy
    gap = 16 * s * mouth
    d.polygon([(x + 18 * sx, my), (mx + 2, my - 2), (mx + 2, my + gap)], fill='#3b1616' if mouth > .05 else '#2a2a14')
    d.line((x + 18 * sx, my, mx + 2, my - 1), fill='#1c1c0c', width=2)
    d.ellipse((x + 22 * sx, y - 10 * sy, x + 44 * sx, y + 2 * sy), fill='#4d5a2a', outline='#232812')  # front leg
    if tongue_to:
        tx, ty = tongue_to
        d.line((mx, my + 2, tx, ty), fill='#d0707a', width=max(2, int(4 * s)))
        d.ellipse((tx - 4, ty - 4, tx + 4, ty + 4), fill='#e08b94')
    return mx, my


def beetle(d, x, y, s, t, walk=0., face=1, spray=0., slime=0.):
    """Pheropsophus-like bombardier beetle: dark elytra with pale yellow bands, orange head/pronotum."""
    f = face
    legs = 3 * math.sin(t * 22) * walk
    for i in (-1, 0, 1):
        lx = x + i * 5 * s
        d.line((lx, y, lx - 3 * s + legs * i, y + 5 * s), fill='#3a2a18', width=max(1, int(s)))
        d.line((lx, y, lx + 3 * s - legs * i, y + 5 * s), fill='#3a2a18', width=max(1, int(s)))
    d.ellipse((x - 9 * s, y - 6 * s, x + 7 * s, y + 4 * s), fill='#1b1712', outline='#0b0906')
    d.rectangle((x - 7 * s, y - 3 * s, x + 4 * s, y - 1 * s), fill='#e3c25a')  # pale band
    d.ellipse((x - 8 * s, y + 0 * s, x - 3 * s, y + 3 * s), fill='#e3c25a')
    d.line((x - 1 * s, y - 6 * s, x - 1 * s, y + 4 * s), fill='#0b0906')
    hx = x + f * 9 * s
    d.ellipse((hx - 4 * s, y - 4 * s, hx + 4 * s, y + 3 * s), fill='#d9822b', outline='#5a2e0e')
    d.line((hx + f * 3 * s, y - 2 * s, hx + f * 9 * s, y - 7 * s), fill='#d9822b', width=1)
    d.line((hx + f * 3 * s, y - 1 * s, hx + f * 10 * s, y - 3 * s), fill='#d9822b', width=1)
    if slime > 0:
        for k in range(4):
            d.ellipse((x - 8 * s + k * 5 * s, y + 3 * s, x - 5 * s + k * 5 * s, y + 6 * s + 2 * slime * s), fill='#b6d8a6')
    if spray > 0:  # hot pulsed spray from the abdomen tip
        tx = x - f * 10 * s
        for k in range(7):
            ph = (t * 9 + k * .37) % 1
            r = (2 + 7 * ph) * s * .5
            px = tx - f * (4 + 26 * ph) * s * .6 + math.sin(k * 3 + t * 20) * 3
            py = y - 2 * s - 10 * ph * s * .5 + math.cos(k * 2) * 4
            col = '#fff7d6' if ph < .3 else ('#ffd36a' if ph < .6 else '#c9b9a0')
            if spray > ph * .8:
                d.ellipse((px - r, py - r, px + r, py + r), fill=col)


def xray(im, t, cx, cy, rad, beetle_spray, shake, heat):
    """Circular cutaway into the toad's stomach."""
    layer = Image.new('RGB', (W, H), (0, 0, 0)); d = ImageDraw.Draw(layer)
    jx = random.Random(int(t * 40)).randint(-2, 2) * shake
    d.rectangle((0, 0, W, H), fill=(int(70 + 60 * heat), 24, 34))
    for bx, by, r in BLOBS:
        px = cx + bx * rad * .9 + 4 * math.sin(t * 2 + r); py = cy + by * rad * .9 + 3 * math.cos(t * 1.7 + r)
        d.ellipse((px - r, py - r, px + r, py + r), fill=(int(120 + 60 * heat), 50, 60))
    d.ellipse((cx - rad * .8, cy + rad * .25, cx + rad * .8, cy + rad * .9), fill='#7b5a2a')  # digestive fluid
    for k in range(10):
        ph = (t * .6 + k * .1) % 1
        d.ellipse((cx - 60 + k * 13, cy + rad * .8 - ph * rad * .6, cx - 56 + k * 13, cy + rad * .8 - ph * rad * .6 + 4), outline='#c9a35a')
    bx = cx + 10 * math.sin(t * .8) + jx; by = cy + 18
    beetle(d, bx, by, 3.2, t, walk=.6, face=1, spray=beetle_spray)
    if beetle_spray > .2:
        pf = ImageFont.truetype(FONT, 18)
        if int(t * 8) % 2 == 0:
            d.text((bx - 70, by - 40), 'POP!', font=pf, fill='#fff4a1', stroke_width=2, stroke_fill='#3b1616')
    mask = Image.new('L', (W, H), 0); ImageDraw.Draw(mask).ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=255)
    im.paste(layer, (0, 0), mask)
    d2 = ImageDraw.Draw(im)
    d2.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), outline='#62dce0', width=3)
    d2.ellipse((cx - rad - 4, cy - rad - 4, cx + rad + 4, cy + rad + 4), outline='#1d5a5c', width=2)


def hud_box(d, x, y, w, h, title, value, col='#62dce0'):
    f = ImageFont.truetype(MONO, 9); big = ImageFont.truetype(FONT, 18)
    d.rectangle((x, y, x + w, y + h), fill='#0b1f26', outline=col)
    d.text((x + 5, y + 3), title, font=f, fill=col)
    d.text((x + w / 2, y + h - 12), value, font=big, anchor='mm', fill='#fff4a1', stroke_width=1, stroke_fill='#0b1f26')


def scene(t, timing):
    dur = timing['duration']; c = [x[0] for x in timing['captions']]
    s_name, s_inside, s_spray, s_vomit, s_out, s_exp, s_long = c[2], c[3], c[4], c[5], c[6], c[7], c[8]
    pan = 18 * t
    im = Image.new('RGB', (W, H)); d = ImageDraw.Draw(im)
    night(d, t, pan)
    tx, ty, ts = 80, GROUND, 1.65
    beetle_home = (212, GROUND - 9)
    shaking = False
    # --- Tongue strike + swallow (opens on action at frame 0) ---
    strike = smooth(t / .12) * (1 - smooth((t - .2) / .2))
    gulp = smooth((t - .35) / .3)
    mouth = 0.; squash = 0.; eyes = 0.; bulge = 0.; tongue = None
    show_beetle = False; bpos = beetle_home; bwalk = 0.; bslime = 0.; bface = -1
    if t < s_name:
        if t < .4:
            mouth = max(strike, .2)
            reach = strike
            mx = tx + 50 * ts; my = ty - 44 * ts * .85 + 12 * ts
            end = (mx + (beetle_home[0] - mx) * reach, my + (beetle_home[1] - my) * reach)
            tongue = end if t < .4 else None
            show_beetle = True; bpos = end if t > .15 else beetle_home
        else:
            eyes = 1. if t < .9 else 0.  # toads blink/retract eyes while swallowing
            bulge = gulp * (1 - smooth((t - 2.5) / 1.)) + .4
            squash = .3 * math.sin(t * 9) * win(t, 2.4, s_name)  # queasy wobble
    elif t < s_vomit:
        bulge = .5
    else:
        heave = win(t, s_vomit, s_vomit + .9, .15)
        squash = heave * (.6 + .4 * math.sin(t * 30))
        mouth = smooth((t - s_vomit - .35) / .15) * (1 - smooth((t - s_vomit - 1.1) / .3))
        eyes = 1. if heave > .3 else 0.
        bulge = .6 * (1 - smooth((t - s_vomit - .4) / .2))
    if t < s_name or t >= s_vomit:
        mx, my = toad(d, t, tx, ty, ts, mouth, squash, eyes, bulge, tongue)
    # --- Ejection arc, landing, walking off alive ---
    if t >= s_vomit:
        fly = (t - (s_vomit + .45)) / .55
        if fly >= 0:
            show_beetle = True; bslime = 1 - smooth((t - s_out - .6) / 1.2)
            if fly < 1:
                bpos = (mx + (beetle_home[0] - mx) * fly, my + (beetle_home[1] - my) * fly - 50 * math.sin(math.pi * fly))
                for k in range(5):
                    d.ellipse((bpos[0] - 12 - k * 6, bpos[1] + k * 3, bpos[0] - 9 - k * 6, bpos[1] + 3 + k * 3), fill='#b6d8a6')
            else:
                walk_t = t - (s_vomit + 1.0)
                shake_off = win(t, s_vomit + 1.0, s_out + .4, .1)
                bwalk = 1 - shake_off
                bface = 1
                bpos = (beetle_home[0] + 14 * math.sin(walk_t * .55), beetle_home[1] + (random.Random(int(t * 30)).randint(-1, 1) if shake_off > .5 else 0))
                bface = 1 if math.cos(walk_t * .55) >= 0 else -1
    if show_beetle:
        beetle(d, bpos[0], bpos[1], 2.1, t, walk=bwalk, face=bface, slime=bslime)
    # --- Inside view: species card, then hot spray ---
    if s_name <= t < s_vomit:
        open_ = smooth((t - s_name) / .35) * (1 - smooth((t - (s_vomit - .25)) / .25))
        toad(d, t, tx, ty, ts, 0, .15 * math.sin(t * 7), 0, .5)
        spray = smooth((t - s_spray) / .2)
        heat = spray
        rad = 6 + 104 * open_
        xray(im, t, 135, 220, rad, spray, 1 if spray > .1 else 0, heat)
        d = ImageDraw.Draw(im)
        shaking = spray > .1 and int(t * 10) % 3 == 0
        f = ImageFont.truetype(MONO, 9)
        if t < s_spray and open_ > .8:
            d.rectangle((44, 92, 226, 120), fill='#0b1f26', outline='#e3c25a')
            d.text((135, 101), 'KUMBANG PENGEBOM', font=f, anchor='mm', fill='#e3c25a')
            d.text((135, 112), 'PHEROPSOPHUS JESSOENSIS', font=f, anchor='mm', fill='#bff3e8')
        if t >= s_spray:
            hud_box(d, 118, 40, 144, 40, 'SEMPROTAN PANAS', '≈ MENDIDIH', '#ff9b5a')
            temp = smooth((t - s_spray) / .8)
            d.rectangle((14, 60, 24, 160), fill='#0b1f26', outline='#ff9b5a')
            d.rectangle((16, 158 - 96 * temp, 22, 158), fill='#ff6b3a')
    # --- Experiment HUDs ---
    if s_vomit + .2 <= t < s_exp:
        hud_box(d, 118, 40, 144, 40, 'KODOK DIUJI', '43% MUNTAH', '#9be37b')
    if t >= s_exp:
        minutes = int(107 * smooth((t - s_exp) / max(.5, (s_long - s_exp) + 1.2)))
        hud_box(d, 118, 40, 144, 40, 'LAMA DI PERUT', f'{minutes} MENIT', '#62dce0')
    f = ImageFont.truetype(MONO, 9)
    d.rectangle((6, 6, 118, 20), fill='#0b1f26', outline='#3c8c8e')
    d.text((10, 9), 'EP23 · BOMBARDIER', font=f, fill='#bff3e8')
    if t < .45 and t > .05:
        shaking = True
    if s_vomit <= t < s_vomit + .9:
        shaking = True
    return im, shaking


def frame(t, timing):
    dur = timing['duration']
    im, shaking = scene(t, timing)
    if t > dur - LOOP:  # crossfade into the pre-roll of frame 0 (t - dur < 0)
        pre, pre_shake = scene(t - dur, timing)
        a = smooth((t - (dur - LOOP)) / (LOOP * .7))
        im = Image.blend(im, pre, a); shaking = pre_shake if a > .5 else shaking
    im = im.resize((1080, 1920), Image.Resampling.NEAREST)
    if shaking:
        shift = random.Random(int(t * 30)).randint(-3, 3)
        if shift:
            im = im.transform(im.size, Image.Transform.AFFINE, (1, 0, shift * 4, 0, 1, 0), fill=1, fillcolor=(10, 18, 38))
    d = ImageDraw.Draw(im)
    cap = next((x[2] for x in timing['captions'] if x[0] <= t < x[1]), None)
    if cap:
        rows = [' '.join(r.split()).upper() for r in cap.split('\n')]
        for i, row in enumerate(rows):
            size = 64; font = ImageFont.truetype(FONT, size)
            while d.textlength(row, font=font) > 900:
                size -= 2; font = ImageFont.truetype(FONT, size)
            d.text((540, 1520 + i * 80), row, font=font, anchor='mm', fill='#fff9e8', stroke_width=6, stroke_fill='#102028')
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
