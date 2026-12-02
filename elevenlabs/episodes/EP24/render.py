"""Original procedural pixel-art animation for BESTIARY EP24: Komodo dragon venom and iron-tipped teeth (22-24 s, looping).

New retention format: bet hook at 0 s, payoff by ~5 s, bonus fact, share prompt, a new shot every 2-3 s.
"""
import argparse, json, math, random, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 270, 480, 30
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
MONO = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf'
GROUND = 338
LOOP = 1.0  # final second pre-rolls the opening so the Short loops seamlessly
rng = random.Random(2424)
GRASS = [(rng.randrange(-20, W + 200), rng.randrange(6, 20), rng.random()) for _ in range(90)]
TUFTS = [(rng.randrange(-20, W + 240), rng.randrange(GROUND + 4, H), rng.choice(['#a88a3c', '#8c7230', '#c2a24c', '#6f5a26'])) for _ in range(80)]
PALMS = [(i * 58 + rng.randrange(-10, 10), rng.randrange(150, 200)) for i in range(8)]
DUST = [(rng.uniform(0, W), rng.uniform(120, 340), rng.uniform(0, 6.3)) for _ in range(22)]
SCALES = [(rng.uniform(-1, 1), rng.uniform(-1, 1)) for _ in range(46)]
BACTERIA = [(rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(0, 6.3)) for _ in range(14)]

SKIN, SKIN_D, SKIN_L, OUT = '#6b6250', '#4b4436', '#8a7f62', '#221e16'
TONGUE = '#e8c23a'
FONTS = {}


def font(path, size):
    key = (path, size)
    if key not in FONTS:
        FONTS[key] = ImageFont.truetype(path, size)
    return FONTS[key]


def smooth(x):
    x = max(0., min(1., x)); return x * x * (3 - 2 * x)


def win(t, a, b, fade=.25):
    return smooth((t - a) / fade) * (1 - smooth((t - b) / fade))


def lerp(a, b, k):
    return a + (b - a) * k


# ---------------------------------------------------------------- environments
def savanna(d, t, pan, warm=0.):
    """Komodo island: dry golden savanna, lontar palms, hills and sea (parallax)."""
    for y in range(0, 260, 4):
        k = y / 260
        d.rectangle((0, y, W, y + 3), fill=(int(lerp(120, 240, k) + 40 * warm), int(lerp(176, 200, k) - 30 * warm), int(lerp(224, 170, k) - 60 * warm)))
    sx = 60 - pan * .03
    d.ellipse((sx - 16, 60, sx + 16, 92), fill='#fff1b8')
    for i in range(6):  # far hills
        x = (i * 70 - pan * .12) % (W + 140) - 70
        d.ellipse((x - 70, 190, x + 90, 300), fill='#7d8d6a')
    d.rectangle((0, 232, W, 250), fill='#3f86a8')  # strait between islands
    for k in range(5):
        wx = (k * 61 - pan * .2 + 20 * math.sin(t + k)) % W
        d.line((wx, 238 + k % 3 * 4, wx + 10, 238 + k % 3 * 4), fill='#9fd3e6')
    for i in range(7):  # near hills
        x = (i * 52 - pan * .25) % (W + 104) - 52
        d.ellipse((x - 60, 236, x + 70, 330), fill='#9a8c4c')
    for px, ph in PALMS:  # lontar palms
        x = (px - pan * .45) % (W + 120) - 40
        sway = 2 * math.sin(t * 1.3 + px)
        d.line((x, GROUND - 6, x + sway, ph), fill='#4a3b26', width=3)
        for a in range(9):
            ang = -math.pi + a * math.pi / 8
            d.line((x + sway, ph, x + sway + 18 * math.cos(ang), ph + 12 * math.sin(ang) + 6), fill='#3f6b33', width=2)
    for x, h, p in GRASS:
        gx = (x - pan * .7) % (W + 220) - 20
        d.line((gx, GROUND, gx + 3 * math.sin(t * 2 + p * 9), GROUND - h), fill='#b89a44', width=2)
    d.rectangle((0, GROUND, W, H), fill='#7a6230')
    for x, y, c in TUFTS:
        lx = (x - pan) % (W + 260) - 20
        d.line((lx, y, lx + 2, y - 5), fill=c, width=2)
    for x, y, p in DUST:
        fx = (x + 12 * math.sin(t * .6 + p) - pan * .5) % W; fy = y + 6 * math.cos(t * .8 + p)
        d.point((fx, fy), fill='#fff3c4')


def bokeh(d, t, tint=(52, 40, 22)):
    """Close-up background: blurred savanna light."""
    for y in range(0, H, 4):
        k = y / H
        d.rectangle((0, y, W, y + 3), fill=(int(tint[0] + 120 * (1 - k)), int(tint[1] + 110 * (1 - k)), int(tint[2] + 60 * (1 - k))))
    for i in range(9):
        x = (i * 41 + 14 * math.sin(t * .5 + i)) % W; y = 60 + (i * 53) % 240
        r = 10 + (i * 7) % 14
        d.ellipse((x - r, y - r, x + r, y + r), fill=(int(tint[0] + 150), int(tint[1] + 130), int(tint[2] + 60)))
    for x, y, p in DUST:  # drifting pollen/dust keeps close-ups alive
        fx = (x + 22 * t + 6 * math.sin(t * 1.7 + p)) % W; fy = (y * 1.3 - 14 * t) % H
        d.rectangle((fx, fy, fx + 1, fy + 1), fill=(int(tint[0] + 190), int(tint[1] + 170), int(tint[2] + 110)))


# ---------------------------------------------------------------- sprites
def komodo(d, t, x, y, s, walk=0., mouth=0., tongue=0., face=1, tail_sway=1.):
    """Side-view Varanus komodoensis; (x, y) = chest on the ground line."""
    f = face
    ph = t * 6 * walk
    y = y - 7 * s  # body carried above the sprawled legs
    def P(px, py):
        return (x + f * px * s, y + py * s)
    # tail (tapering, swaying)
    pts_top, pts_bot = [], []
    for i in range(11):
        u = i / 10
        tx = -38 - 60 * u
        ty = -8 + 6 * u + 5 * math.sin(t * 2 * tail_sway + u * 3) * u
        th = 7 * (1 - u) + .6
        pts_top.append(P(tx, ty - th)); pts_bot.append(P(tx, ty + th))
    d.polygon(pts_top + pts_bot[::-1], fill=SKIN_D, outline=OUT)
    # far legs
    for lx, off in ((24, math.pi), (-30, 0)):
        sw = 5 * math.sin(ph + off) * walk
        d.line([P(lx, -6), P(lx + sw - 4, 6), P(lx + sw, 13)], fill=OUT, width=max(2, int(3 * s)))
    # body
    d.ellipse([P(-44, -20), P(34, 4)] if f > 0 else [P(34, -20), P(-44, 4)], fill=SKIN, outline=OUT, width=2)
    for sx_, sy_ in SCALES:  # speckled scale texture
        px, py = P(-4 + 34 * sx_, -8 + 7 * sy_)
        d.point((px, py), fill=SKIN_L if sx_ * sy_ > 0 else SKIN_D)
    d.line([P(-40, -2), P(30, -2)], fill=SKIN_L, width=1)  # belly fold
    # neck + head (long, flat)
    hx0 = 34
    head = [P(hx0 - 8, -18), P(hx0 + 18, -20), P(hx0 + 40, -16), P(hx0 + 46, -12), P(hx0 + 44, -8 - 1),
            P(hx0 + 14, -6), P(hx0 - 4, -2)]
    d.polygon(head, fill=SKIN, outline=OUT)
    jaw_drop = 7 * mouth
    if mouth > .05:
        d.polygon([P(hx0 + 14, -8), P(hx0 + 44, -9), P(hx0 + 40, -9 + jaw_drop), P(hx0 + 12, -4 + jaw_drop * .3)], fill='#b0545c')
        for k in range(5):
            tx_, ty_ = P(hx0 + 18 + k * 5, -9)
            d.line((tx_, ty_, tx_, ty_ + 2 * s), fill='#f1ead2')
    d.polygon([P(hx0 + 8, -6), P(hx0 + 42, -9 + jaw_drop), P(hx0 + 40, -6 + jaw_drop), P(hx0 + 6, 0)], fill=SKIN_D, outline=OUT)
    ex, ey = P(hx0 + 24, -15)
    d.rectangle((ex - s, ey - s, ex + s, ey + s * .6), fill='#e0a43a')
    d.point((ex, ey), fill='#111')
    if tongue > 0:  # forked yellow tongue flick
        mx, my = P(hx0 + 46, -9 + jaw_drop * .4)
        L = 16 * s * tongue
        d.line((mx, my, mx + f * L, my + 1), fill=TONGUE, width=max(1, int(s)))
        d.line((mx + f * L, my + 1, mx + f * (L + 4 * s), my - 2 * s), fill=TONGUE)
        d.line((mx + f * L, my + 1, mx + f * (L + 4 * s), my + 3 * s), fill=TONGUE)
    # near legs with claws
    for lx, off in ((20, 0), (-34, math.pi)):
        sw = 5 * math.sin(ph + off) * walk
        lift = max(0, math.sin(ph + off)) * 3 * walk
        knee, foot = P(lx + sw * .5 + 5, 5 - lift), P(lx + sw + 7, 13 - lift)
        d.line([P(lx, -8), knee, foot], fill=OUT, width=max(4, int(5 * s)))
        d.line([P(lx, -8), knee, foot], fill=SKIN, width=max(2, int(3 * s)))
        for c in (-2, 0, 2):
            fx, fy = foot
            d.line((fx, fy, fx + f * (3 + c) * s * .6, fy + 1.5 * s), fill='#e8dcc0')


def deer(d, t, x, y, s, run=0., wobble=0., face=1, wound=0.):
    """Timor deer (Rusa timorensis), a main prey of Komodo dragons."""
    f = face
    ph = t * 14 * run
    def P(px, py):
        return (x + f * px * s, y + py * s)
    bob = 2 * abs(math.sin(ph)) * run
    for lx, off in ((12, 0), (-14, math.pi / 2), (10, math.pi), (-12, 3 * math.pi / 2)):
        sw = 6 * math.sin(ph + off) * run + wobble * math.sin(t * 6 + lx)
        d.line([P(lx, -22 - bob), P(lx + sw * .6, -10), P(lx + sw, 0)], fill='#5a3a1c', width=max(2, int(2 * s)))
    d.ellipse([P(-22, -40 - bob), P(20, -20 - bob)] if f > 0 else [P(20, -40 - bob), P(-22, -20 - bob)], fill='#9a6a36', outline='#3a2410', width=2)
    d.polygon([P(12, -36 - bob), P(22, -56 - bob), P(28, -54 - bob), P(20, -30 - bob)], fill='#9a6a36', outline='#3a2410')
    d.ellipse([P(18, -62 - bob), P(34, -52 - bob)] if f > 0 else [P(34, -62 - bob), P(18, -52 - bob)], fill='#a8763e', outline='#3a2410')
    for a in (-1, 1):  # rusa antlers
        bx, by = P(22, -62 - bob)
        d.line((bx, by, bx + f * (a * 3 - 2) * s, by - 12 * s), fill='#d9c79a', width=2)
        d.line((bx + f * (a * 3 - 2) * s * .5, by - 7 * s, bx + f * (a * 3 + 3) * s, by - 10 * s), fill='#d9c79a')
    ex, ey = P(28, -58 - bob)
    d.point((ex, ey), fill='#111')
    d.polygon([P(-22, -38 - bob), P(-28, -34 - bob), P(-22, -32 - bob)], fill='#e8dcc0')  # tail
    if wound > 0:
        wx, wy = P(-8, -12)
        d.rectangle((wx - 2, wy - 2, wx + 2, wy + 2), fill='#a21d2b')
        for k in range(int(4 * wound)):  # slow drip that will not clot
            ph2 = (t * 1.4 + k * .27) % 1
            d.rectangle((wx - 1, wy + 3 + ph2 * 12, wx, wy + 4 + ph2 * 12), fill='#c42a3a')


def head_closeup(d, t, cx, cy, s, mouth=0., tongue=0., drool=1., xray=0., iron=0., glands=0.):
    """Big right-facing Komodo head used for close-up shots (same palette as the side sprite)."""
    cy = cy + 2.2 * math.sin(t * 2.6)  # breathing bob
    def P(px, py):
        return (cx + px * s, cy + py * s)
    jaw = 26 * mouth
    # throat / neck folds
    d.polygon([P(-80, -30), P(-30, -40), P(-10, 30 + jaw * .4), P(-90, 50)], fill=SKIN_D, outline=OUT)
    for k in range(4):
        d.arc([P(-70 + k * 12, -6), P(-50 + k * 12, 40)], 200, 300, fill=OUT, width=1)
    # mouth interior
    if mouth > .03:
        d.polygon([P(-24, 0), P(70, -2), P(66, jaw), P(-20, 8 + jaw * .3)], fill='#7c2f38')
        d.polygon([P(-10, 4), P(56, 2), P(52, jaw - 2), P(-6, 8 + jaw * .3)], fill='#b0545c')
    # upper jaw / skull
    d.polygon([P(-40, -40), P(10, -46), P(56, -34), P(80, -16), P(80, -4), P(70, 0), P(-24, 2), P(-40, -6)], fill=SKIN, outline=OUT, width=2)
    for sx_, sy_ in SCALES[:30]:
        px, py = P(10 + 50 * sx_, -22 + 14 * sy_)
        d.rectangle((px, py, px + 1, py + 1), fill=SKIN_L if sx_ > sy_ else SKIN_D)
    # teeth: recurved, serrated; iron-orange edges appear in the bonus act
    for k in range(10):
        tx_, ty_ = P(-14 + k * 8.2, 0)
        tip = (tx_ - 2 * s, ty_ + 7 * s)
        d.polygon([(tx_ - 2.5 * s, ty_), (tx_ + 2.5 * s, ty_), tip], fill='#efe8d2', outline='#8c8370')
        if iron > 0:
            d.line((tx_ + 1.5 * s, ty_ + 1 * s, tip[0], tip[1]), fill=(int(lerp(239, 214, iron)), int(lerp(232, 110, iron)), int(lerp(210, 38, iron))), width=2)
    # lower jaw
    lj = [P(-30, 6 + jaw * .3), P(68, jaw - 2), P(72, jaw + 4), P(60, jaw + 12), P(-26, 26 + jaw * .4)]
    d.polygon(lj, fill=SKIN_D, outline=OUT, width=2)
    for k in range(6):
        tx_, ty_ = P(-4 + k * 11, jaw * (k / 6) + 4 - 2)
        d.polygon([(tx_ - 2 * s, ty_ + 2 * s), (tx_ + 2 * s, ty_ + 2 * s), (tx_ + 1 * s, ty_ - 4 * s * min(1, mouth * 3))], fill='#efe8d2')
    if xray > 0:  # cutaway: venom glands along the lower jaw
        cut = [P(-26, 8 + jaw * .3), P(66, jaw), P(58, jaw + 10), P(-22, 22 + jaw * .4)]
        d.polygon(cut, fill='#17323a', outline='#62dce0')
        scan = (t * 1.6) % 1
        sxl = lerp(-26, 66, scan)
        d.line([P(sxl, 4 + jaw * .3 * (1 - scan) + jaw * scan * .9), P(sxl, 24 + jaw * .5)], fill='#9ff7ff', width=1)
        for k in range(5):  # compartmentalised glands (Fry et al. 2009 MRI)
            gx, gy = P(-12 + k * 15, 14 + jaw * (k / 5) * .8)
            glow = .6 + .4 * math.sin(t * 6 + k)
            r = (4 + glands * 2) * s * .8
            d.ellipse((gx - r * 1.4, gy - r, gx + r * 1.4, gy + r), fill=(int(150 + 80 * glow * glands), int(60 + 40 * glow), int(200 + 50 * glow * glands)), outline='#2a0f3a')
            for j in range(2):
                dx = (t * 2 + j * .5 + k * .3) % 1
                d.point((gx + r * 1.4 + dx * 10, gy - 2 + dx * 5), fill='#e6a8ff')
    # eye + nostril
    ex, ey = P(14, -30)
    d.ellipse((ex - 5 * s, ey - 4 * s, ex + 5 * s, ey + 4 * s), fill='#3c3426', outline=OUT)
    d.ellipse((ex - 3 * s, ey - 2.5 * s, ex + 3 * s, ey + 2.5 * s), fill='#e0a43a')
    d.rectangle((ex - .6 * s, ey - 2 * s, ex + .6 * s, ey + 2 * s), fill='#111')
    nx, ny = P(66, -18)
    d.ellipse((nx - 2 * s, ny - 1 * s, nx + 2 * s, ny + 1 * s), fill=OUT)
    if tongue > 0:
        mx, my = P(74, jaw * .5)
        L = 46 * s * tongue
        wav = 3 * math.sin(t * 30)
        d.line((mx, my, mx + L * .5, my + wav, mx + L, my), fill=TONGUE, width=max(2, int(3 * s)))
        d.line((mx + L, my, mx + L + 9 * s, my - 6 * s), fill=TONGUE, width=max(1, int(2 * s)))
        d.line((mx + L, my, mx + L + 9 * s, my + 6 * s), fill=TONGUE, width=max(1, int(2 * s)))
    if drool > 0 and mouth > .2:
        for k, dx in enumerate((10, 34, 52)):
            sx_, sy_ = P(dx, 2)
            ln = (6 + 10 * (.5 + .5 * math.sin(t * 2 + k))) * s * drool * mouth
            d.line((sx_, sy_, sx_ + 1, sy_ + ln), fill='#d9eef0', width=1)
            d.ellipse((sx_ - 1.5, sy_ + ln - 1, sx_ + 2.5, sy_ + ln + 3), fill='#d9eef0')


def big_tooth(d, t, cx, cy, s, iron):
    """Macro view of one recurved serrated tooth; iron coating on serrations and tip."""
    def P(px, py):
        return (cx + px * s, cy + py * s)
    d.rectangle([P(-60, -80), P(60, -56)], fill='#b0545c')  # gum
    outline = [P(-30, -56), P(34, -56), P(26, -10), P(10, 40), P(-6, 78), P(-10, 40), P(-22, -10)]
    d.polygon(outline, fill='#efe8d2', outline='#8c8370')
    d.polygon([P(-12, -50), P(-2, -50), P(-8, 30), P(-12, 10)], fill='#fffaf0')  # enamel shine
    col = (int(lerp(239, 214, iron)), int(lerp(232, 110, iron)), int(lerp(210, 38, iron)))
    # serrations along the rear (right) edge, then tip
    edge = [(34, -56), (26, -10), (10, 40), (-6, 78)]
    for i in range(len(edge) - 1):
        (ax, ay), (bx, by) = edge[i], edge[i + 1]
        for k in range(6):
            u = k / 6
            px, py = P(lerp(ax, bx, u), lerp(ay, by, u))
            d.polygon([(px, py), (px + 4 * s, py + 1.5 * s), (px, py + 3.5 * s)], fill=col, outline='#7a3a12' if iron > .5 else '#8c8370')
        d.line([P(ax, ay), P(bx, by)], fill=col, width=max(2, int(2 * s)))
    tip = P(-6, 78)
    d.polygon([P(-10, 56), P(-1, 58), tip], fill=col)
    if iron > .4:  # glint travelling down the coated edge
        g = (t * 1.2) % 1
        gx, gy = P(lerp(34, -6, g), lerp(-56, 78, g))
        d.line((gx - 6, gy, gx + 6, gy), fill='#fff8e0'); d.line((gx, gy - 6, gx, gy + 6), fill='#fff8e0')


# ---------------------------------------------------------------- HUD
def hud_box(d, x, y, w, h, title, value, col='#62dce0', size=16):
    d.rectangle((x, y, x + w, y + h), fill='#0b1f26', outline=col)
    d.text((x + 5, y + 3), title, font=font(MONO, 9), fill=col)
    while size > 9 and d.textlength(value, font=font(FONT, size)) > w - 10:
        size -= 1
    d.text((x + w / 2, y + h - 11), value, font=font(FONT, size), anchor='mm', fill='#fff4a1', stroke_width=1, stroke_fill='#0b1f26')


def tag(d, x, y, text, col='#e3c25a'):
    f = font(MONO, 9)
    w = d.textlength(text, font=f) + 10
    d.rectangle((x, y, x + w, y + 14), fill='#0b1f26', outline=col)
    d.text((x + 5, y + 2), text, font=f, fill=col)


def corner(d, label):
    d.rectangle((6, 6, 132, 20), fill='#0b1f26', outline='#3c8c8e')
    d.text((10, 9), label, font=font(MONO, 9), fill='#bff3e8')


# ---------------------------------------------------------------- shots
def scene(t, timing):
    c = [x[0] for x in timing['captions']]
    dur = timing['duration']
    s_wrong, s_gland, s_blood, s_bp, s_twist, s_iron, s_sharp, s_tag = c[1:9]
    im = Image.new('RGB', (W, H)); d = ImageDraw.Draw(im)
    shake = False

    if t < s_wrong:  # SHOT 1 (0 s): jaws open at the camera + the bet
        k = smooth((t + 1) / (s_wrong + 1))  # slow push-in, starts in the loop pre-roll
        bokeh(d, t)
        mouth = .55 + .25 * math.sin(t * 2.2)
        flick = max(0., math.sin(t * 5.5)) ** 2
        if t < s_wrong * .5:  # medium close-up
            head_closeup(d, t, 104 - 10 * k, 236, 1.75 + .2 * k, mouth=mouth, tongue=flick)
        else:  # cut: tight on the teeth and drool
            head_closeup(d, t, 40 - 12 * k, 222, 2.6 + .2 * k, mouth=mouth, tongue=flick)
        hud_box(d, 54, 46, 162, 40, 'TEBAK! GIGITAN MAUT KARENA...', 'BAKTERI?', '#ff9b5a', 18)
        if int(t * 4) % 2 == 0:
            d.text((236, 70), '?', font=font(FONT, 22), fill='#fff4a1', stroke_width=2, stroke_fill='#3b1616')
        corner(d, 'HEWAN INDONESIA #1')
    elif t < s_gland:  # SHOT 2: wide savanna, the myth gets stamped out
        u = t - s_wrong
        savanna(d, t, 30 + 22 * t)
        komodo(d, t, 118, GROUND - 4, 1.7, walk=.0, mouth=.2, tongue=win(t, s_wrong, s_wrong + .5, .1))
        hud_box(d, 54, 46, 162, 40, 'TEBAK! GIGITAN MAUT KARENA...', 'BAKTERI?', '#ff9b5a', 18)
        stamp = smooth(u / .12)
        if stamp > 0:
            r = 30 * (2 - stamp)
            cx_, cy_ = 135, 66
            d.line((cx_ - r, cy_ - r * .6, cx_ + r, cy_ + r * .6), fill='#ff3a3a', width=5)
            d.line((cx_ - r, cy_ + r * .6, cx_ + r, cy_ - r * .6), fill='#ff3a3a', width=5)
            d.text((135, 112), 'SALAH!', font=font(FONT, 26), anchor='mm', fill='#ff5a4a', stroke_width=2, stroke_fill='#2a0a0a')
        shake = u < .35
        corner(d, 'MITOS ✕')
    elif t < s_blood:  # SHOT 3 (payoff ~4-5 s): X-ray of the lower jaw, venom glands
        u = t - s_gland
        bokeh(d, t, (24, 30, 40))
        z = smooth(u / .35)
        head_closeup(d, t, 72 - 22 * z, 230, 1.6 + .35 * z, mouth=.35, tongue=0, drool=.4, xray=z, glands=smooth((u - .3) / .5))
        if u > .45:
            tag(d, 90, 318, 'KELENJAR BISA', '#e6a8ff')
            d.line((130, 316, 130, 292), fill='#e6a8ff', width=1)
        hud_box(d, 54, 46, 162, 40, 'TEMUAN PENELITI', 'BISA, BUKAN BAKTERI', '#e6a8ff', 13)
        corner(d, 'SCAN RAHANG')
    elif t < s_bp:  # SHOT 4: bite on a Timor deer, blood will not clot
        u = t - s_blood
        savanna(d, t, 60 + 40 * u, warm=.2)
        lunge = smooth(u / .25) * (1 - smooth((u - .55) / .3))
        dx = 168 + 60 * smooth((u - .5) / 1.6)
        deer(d, t, dx, GROUND, 1.45, run=smooth((u - .45) / .2), face=1, wound=smooth((u - .4) / .3))
        komodo(d, t, 40 + 36 * lunge, GROUND - 4, 1.5, walk=.3, mouth=lunge, tongue=0)
        shake = .15 < u < .45
        if u > .5:
            hud_box(d, 54, 46, 162, 40, 'EFEK BISA', 'DARAH SULIT MEMBEKU', '#ff6b7a', 13)
        corner(d, 'SABANA KOMODO')
    elif t < s_twist:  # SHOT 5: the prey weakens; dragon follows, tongue tasting the air
        u = t - s_bp
        savanna(d, t, 140 + 14 * u, warm=.35)
        deer(d, t, 214, GROUND, 1.35, run=max(0., .4 - u * .3), wobble=1.5 * smooth(u / 1.2), face=1, wound=1.)
        komodo(d, t, 62 + 12 * u, GROUND - 4, 1.5, walk=.6, tongue=max(0., math.sin(t * 6)) ** 2)
        lvl = 1 - .7 * smooth((u - .2) / 1.1)
        d.rectangle((16, 56, 30, 170), fill='#0b1f26', outline='#ff6b7a')
        d.rectangle((19, 167 - 108 * lvl, 27, 167), fill='#ff6b7a')
        d.text((23, 182), '↓', font=font(FONT, 16), anchor='mm', fill='#ff6b7a')
        hud_box(d, 54, 46, 162, 40, 'TEKANAN DARAH MANGSA', 'ANJLOK', '#ff6b7a', 18)
        corner(d, 'SABANA KOMODO')
    elif t < s_iron:  # SHOT 6: twist beat - fast push into the open mouth
        u = t - s_twist
        z = smooth(u / max(.4, s_iron - s_twist))
        bokeh(d, t, (60, 30, 18))
        head_closeup(d, t, 90 - 120 * z, 236 - 30 * z, 1.75 + 2.0 * z, mouth=.5 + .3 * z, tongue=0, drool=.6, iron=0.)
        for k in range(10):  # speed lines
            a = k * .63 + t * 2
            r0 = 40 + 60 * ((t * 3 + k * .1) % 1)
            d.line((135 + r0 * math.cos(a), 240 + r0 * math.sin(a), 135 + (r0 + 30) * math.cos(a), 240 + (r0 + 30) * math.sin(a)), fill='#fff1c4')
        tag(d, 98, 112, 'BONUS FAKTA', '#ffd36a')
        corner(d, 'LEBIH GILA LAGI')
    elif t < s_sharp:  # SHOT 7: macro tooth, iron coating revealed
        u = t - s_iron
        bokeh(d, t, (40, 16, 18))
        coat = smooth((u - .15) / .5)
        big_tooth(d, t, 135 + 4 * math.sin(t * 2), 226 + 3 * math.sin(t * 2.6), 1.8 + .12 * u, coat)  # slow macro push-in
        if coat > .5:
            d.rectangle((196, 250, 246, 300), fill='#0b1f26', outline='#ff9b5a', width=2)
            d.text((200, 253), '26', font=font(MONO, 9), fill='#ff9b5a')
            d.text((221, 277), 'Fe', font=font(FONT, 24), anchor='mm', fill='#ffd36a')
            d.text((221, 294), 'BESI', font=font(MONO, 9), anchor='mm', fill='#ff9b5a')
        hud_box(d, 54, 46, 162, 40, 'MIKROSKOP GIGI', 'LAPISAN BESI', '#ff9b5a', 18)
        corner(d, 'ZOOM 100×')
    elif t < s_tag:  # SHOT 8: tearing feed seen side-on, magnifier on the edge
        u = t - s_sharp
        if u >= (s_tag - s_sharp) * .5:  # cut: low close-up, coated teeth catch the light
            v = u - (s_tag - s_sharp) * .5
            bokeh(d, t, (70, 36, 18))
            head_closeup(d, t, 70 - 10 * smooth(v / 1.5), 236, 2.0, mouth=.6, tongue=0, drool=.5, iron=1.)
            hud_box(d, 54, 46, 162, 40, 'DUGAAN PENELITI', 'GERIGI TETAP TAJAM', '#e3c25a', 13)
            corner(d, 'HEWAN INDONESIA #1')
            return im, shake
        savanna(d, t, 220 + 26 * u, warm=.5)
        tug = math.sin(u * 7) * smooth(u / .3)
        komodo(d, t, 96 - 6 * tug, GROUND - 4, 1.6, walk=0, mouth=.3 + .2 * abs(tug), tongue=0)
        lx, ly, lr = 192, 186, 46  # magnifier
        lens = Image.new('RGB', (W, H)); ld = ImageDraw.Draw(lens)
        bokeh(ld, t, (40, 16, 18)); big_tooth(ld, t, lx - 6, ly - 28, .9, 1.)
        mask = Image.new('L', (W, H), 0); ImageDraw.Draw(mask).ellipse((lx - lr, ly - lr, lx + lr, ly + lr), fill=255)
        im.paste(lens, (0, 0), mask); d = ImageDraw.Draw(im)
        d.ellipse((lx - lr, ly - lr, lx + lr, ly + lr), outline='#e3c25a', width=3)
        d.line((lx - lr * .7, ly + lr * .7, lx - lr * 1.2, ly + lr * 1.2), fill='#e3c25a', width=4)
        hud_box(d, 20, 46, 162, 40, 'DUGAAN PENELITI', 'GERIGI TETAP TAJAM', '#e3c25a', 13)
        corner(d, 'HEWAN INDONESIA #1')
    else:  # SHOT 9: share prompt - the dragon turns to the viewer, then loops to SHOT 1
        u = t - s_tag
        bokeh(d, t, (60, 34, 20))
        k = smooth(u / 1.2)
        head_closeup(d, t, 130 - 30 * k, 236, 1.1 + .65 * k, mouth=.2 + .35 * k, tongue=max(0., math.sin(t * 5.5)) ** 2 * k, drool=k)
        pop = smooth(u / .2)
        bw, bh = 210 * pop, 46
        d.rectangle((135 - bw / 2, 52, 135 + bw / 2, 52 + bh), fill='#0b1f26', outline='#9be37b', width=2)
        if pop > .9:
            d.text((135, 66), 'TAG TEMENMU', font=font(FONT, 16), anchor='mm', fill='#9be37b')
            cur = '_' if int(t * 3) % 2 == 0 else ' '
            d.text((135, 86), '@yang_ngaku_berani' + cur, font=font(MONO, 11), anchor='mm', fill='#fff4a1')
        corner(d, 'HEWAN INDONESIA #1')
    return im, shake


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
            im = im.transform(im.size, Image.Transform.AFFINE, (1, 0, shift * 4, 0, 1, 0), fill=1, fillcolor=(40, 30, 18))
    d = ImageDraw.Draw(im)
    cap = next((x[2] for x in timing['captions'] if x[0] <= t < x[1]), None)
    if cap:
        rows = [' '.join(r.split()).upper() for r in cap.split('\n')]
        for i, row in enumerate(rows):
            size = 64; f = font(FONT, size)
            while d.textlength(row, font=f) > 900:
                size -= 2; f = font(FONT, size)
            d.text((540, 1520 + i * 80), row, font=f, anchor='mm', fill='#fff9e8', stroke_width=6, stroke_fill='#102028')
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
