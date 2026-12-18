"""Original procedural pixel-art animation for BESTIARY EP25: geography cone snail (Conus geographus),
venom harpoon and weaponised insulin (30 s cut requested by Berka, looping).

EP24 retention format kept (bet hook, payoff by ~5 s, bonus fact, share prompt, new shot every 2-3 s).
Single change vs EP24: the opening frame already shows predator and prey in motion
(fish hovering over the snail while its siphon and rostrum reach out), instead of a static head close-up.
"""
import argparse, json, math, random, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 270, 480, 30
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
MONO = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf'
SAND = 356
LOOP = .6  # final shot is staged in the opening set-up; only the HUD cross-fades into frame 0
rng = random.Random(2525)
SNOW = [(rng.uniform(0, W), rng.uniform(0, H), rng.uniform(0, 6.3), rng.random()) for _ in range(70)]
BUBBLES = [(rng.uniform(0, W), rng.uniform(0, 1), rng.uniform(.6, 1.4)) for _ in range(14)]
CORALS = [(i * 46 + rng.randrange(-8, 8), rng.randrange(40, 90), rng.choice(['#3d2b5a', '#2b3f5c', '#4a2f4f', '#25485a'])) for i in range(9)]
FAR_CORALS = [(i * 34 + rng.randrange(-6, 6), rng.randrange(30, 70)) for i in range(12)]
WEEDS = [(rng.randrange(-10, W + 60), rng.randrange(18, 40), rng.random()) for _ in range(26)]
PEBBLES = [(rng.randrange(0, W + 200), rng.randrange(SAND + 6, H), rng.choice(['#8a7a5a', '#a89470', '#6e6248', '#c2ae84'])) for _ in range(70)]
NET = [(rng.uniform(0, 1), rng.uniform(-1, 1)) for _ in range(60)]  # tented "net" pattern on the shell
SCHOOL = [(rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(0, 6.3)) for _ in range(7)]
INSULIN = [(rng.uniform(0, 1), rng.uniform(-1, 1), rng.uniform(0, 6.3)) for _ in range(40)]

SHELL, SHELL_D, SHELL_L, NETC, OUT = '#e9c9b0', '#b98a6c', '#fbe6d4', '#7a3f26', '#2a1a14'
FLESH, FLESH_D = '#d9806a', '#9c4a3e'
FONTS = {}


def font(path, size):
    key = (path, size)
    if key not in FONTS:
        FONTS[key] = ImageFont.truetype(path, size)
    return FONTS[key]


def smooth(x):
    x = max(0., min(1., x)); return x * x * (3 - 2 * x)


def lerp(a, b, k):
    return a + (b - a) * k


# ---------------------------------------------------------------- environment
def reef(d, t, pan, depth=0., sand_y=SAND):
    """Night reef: moonlit water column, parallax coral silhouettes, swaying weed, sand, marine snow."""
    for y in range(0, H, 4):
        k = y / H
        d.rectangle((0, y, W, y + 3), fill=(int(lerp(26, 6, k) - 8 * depth), int(lerp(70, 22, k) - 14 * depth), int(lerp(104, 44, k) - 16 * depth)))
    for i in range(4):  # moonlight shafts
        x = (i * 80 + 30 * math.sin(t * .35 + i) - pan * .05) % (W + 80) - 40
        d.polygon([(x, 0), (x + 18, 0), (x + 60, sand_y), (x + 30, sand_y)], fill=(34, 86, 118))
    for x0, h in FAR_CORALS:  # far reef layer
        x = (x0 - pan * .15) % (W + 60) - 30
        d.ellipse((x - 20, sand_y - h - 30, x + 20, sand_y - 10), fill='#123047')
    for x0, h, c in CORALS:  # near coral: branching + boulder silhouettes
        x = (x0 - pan * .4) % (W + 90) - 45
        d.ellipse((x - 26, sand_y - h * .7, x + 26, sand_y + 6), fill=c)
        for b in range(4):
            bx = x - 18 + b * 12; top = sand_y - h * .7 - 10 - 8 * math.sin(b * 2.1 + x0)
            d.line((bx, sand_y - h * .5, bx + 3 * math.sin(t * .8 + b), top), fill=c, width=4)
            d.ellipse((bx - 3, top - 3, bx + 3, top + 3), fill='#e7a0c8' if b % 2 else '#8fe3d0')  # polyp tips glow
    for x0, h, p in WEEDS:
        x = (x0 - pan * .7) % (W + 70) - 10
        sw = 5 * math.sin(t * 1.4 + p * 9)
        d.line((x, sand_y, x + sw * .5, sand_y - h * .5, x + sw, sand_y - h), fill='#2f7a5a', width=2)
    d.rectangle((0, sand_y, W, H), fill='#6a5c42')
    for k in range(6):  # caustic ripples on the sand
        cx = (k * 52 + 20 * math.sin(t * .9 + k) - pan * .9) % (W + 40) - 20
        d.arc((cx - 16, sand_y + 6 + k % 3 * 22, cx + 16, sand_y + 14 + k % 3 * 22), 200, 340, fill='#8f7f5c')
    for x0, y, c in PEBBLES:
        x = (x0 - pan) % (W + 200) - 10
        d.rectangle((x, y, x + 1, y + 1), fill=c)
    marine_snow(d, t)


def marine_snow(d, t, tint=(170, 220, 230)):
    for x, y, p, r in SNOW:
        fx = (x + 8 * math.sin(t * .5 + p)) % W; fy = (y + 10 * t * (.4 + r)) % H
        d.point((fx, fy), fill=tint if r > .4 else (90, 140, 160))
    for x, ph, sp in BUBBLES:
        by = H - ((t * 40 * sp + ph * H) % (H + 20))
        bx = x + 3 * math.sin(t * 3 + ph * 9)
        d.ellipse((bx - 1.5, by - 1.5, bx + 1.5, by + 1.5), outline=(150, 210, 230))


def deep(d, t, tint=(10, 30, 46)):
    """Close-up backdrop: dark blurred reef glow."""
    for y in range(0, H, 4):
        k = y / H
        d.rectangle((0, y, W, y + 3), fill=(int(tint[0] + 30 * (1 - k)), int(tint[1] + 50 * (1 - k)), int(tint[2] + 60 * (1 - k))))
    for i in range(8):
        x = (i * 43 + 12 * math.sin(t * .4 + i)) % W; y = 70 + (i * 61) % 300
        r = 9 + (i * 5) % 12
        d.ellipse((x - r, y - r, x + r, y + r), fill=(tint[0] + 40 + (i % 3) * 18, tint[1] + 60, tint[2] + 70))
    marine_snow(d, t)


# ---------------------------------------------------------------- sprites
def snail(d, t, x, y, s, siphon=1., rostrum=0., gape=0., proboscis=0., harpoon=-1., crawl=0., xray=0., alarm=0., aim=0.):
    """Side-view Conus geographus facing right; (x, y) = foot on the sand.
    rostrum: false mouth extends forward; gape: rostrum flares open like a net/funnel;
    proboscis: thin venom proboscis reaches out; harpoon 0-1: radular tooth travelling down it."""
    def P(px, py):
        return (x + px * s, y + py * s)
    bob = .6 * math.sin(t * 1.5)
    # foot (muscular sole) with crawling ripple
    foot = []
    for i in range(13):
        u = i / 12
        foot.append(P(-44 + 92 * u, -1 - 1.2 * math.sin(u * 9 - t * 6 * crawl) * crawl))
    d.polygon(foot + [P(48, 2), P(-46, 2)], fill=FLESH_D, outline=OUT)
    # shell: wide shoulder at the back (left), narrow anterior end at the front (right)
    shell = [P(-48, -16 + bob), P(-44, -30 + bob), P(-30, -33 + bob), P(-16, -31 + bob), P(36, -14 + bob), P(46, -7 + bob), P(44, -3 + bob), P(-40, -2 + bob)]
    d.polygon(shell, fill=SHELL, outline=OUT, width=2)
    d.polygon([P(-44, -30 + bob), P(-38, -37 + bob), P(-30, -36 + bob), P(-26, -32 + bob)], fill=SHELL_L, outline=OUT)  # low spire
    for u, v in NET:  # brown tented net pattern (the "map" that names the species)
        px = lerp(-40, 38, u); top = lerp(-31, -12, (px + 40) / 78); bot = -3
        py = lerp(top, bot, (v + 1) / 2)
        a, b = P(px, py + bob)
        d.polygon([(a, b - s), (a + 1.2 * s, b + .6 * s), (a - 1.2 * s, b + .6 * s)], fill=NETC)
    for band in (.35, .7):  # two darker spiral bands
        a = P(lerp(-42, 36, band) - 3, -31 + 19 * band + bob); b = P(lerp(-42, 36, band) + 3, -3 + bob)
        d.line((a, b), fill=SHELL_D, width=max(1, int(2 * s)))
    if xray > 0:  # venom bulb + duct visible through the shell
        bx, by = P(-6, -17 + bob)
        r = 6 * s
        d.ellipse((bx - r * 1.5, by - r, bx + r * 1.5, by + r), fill=(int(120 + 90 * xray), 40, int(160 + 80 * xray)), outline='#e6a8ff')
        d.line((bx + r, by, *P(44, -6 + bob)), fill='#e6a8ff', width=max(1, int(s)))
    # siphon: snorkel tube that "smells" the water
    if siphon > 0:
        sw = 3 * math.sin(t * 2.2)
        base = P(42, -8 + bob)
        mid = P(54 + sw * .4, -22 + bob)
        tip = P(58 + sw, -34 * siphon + bob)
        d.line((base, mid, tip), fill=OUT, width=max(3, int(5 * s)))
        d.line((base, mid, tip), fill='#c26a5a', width=max(2, int(3 * s)))
        for k in range(3):
            a, b = P(52 + k * 2 + sw * .5, -14 - k * 7 + bob)
            d.point((a, b), fill='#f0c0a0')
    # rostrum / false mouth
    if rostrum > 0:
        L = 6 + 30 * rostrum
        mouth = 3 + 16 * gape
        top_line = [P(44, -8 + bob), P(44 + L, -6 - mouth + bob)]
        bot_line = [P(44, -2 + bob), P(44 + L, 0 + mouth * .7 + bob)]
        d.polygon(top_line + bot_line[::-1], fill=FLESH, outline=OUT)
        ex, ey = P(44 + L, -3 + bob)
        d.ellipse((ex - 2 * s, ey - mouth * s * .9, ex + 2 * s, ey + mouth * s * .7), fill='#4a1a24', outline=OUT)
        if gape > .2:  # translucent flared lip, like a casting net
            d.arc((ex - 6 * s, ey - mouth * s * 1.1, ex + 8 * s, ey + mouth * s * .9), -80, 80, fill='#f3b0a0', width=max(1, int(s)))
    if proboscis > 0:
        sx_, sy_ = P(46 + (30 * rostrum if rostrum > 0 else 0), -3 + bob)
        L = 44 * s * proboscis
        wav = 2 * math.sin(t * 9)
        ca, sa = math.cos(aim), math.sin(aim)  # aim < 0 tilts the proboscis upward
        ex, ey = sx_ + L * ca, sy_ + L * sa - 4 * s + wav
        d.line((sx_, sy_, sx_ + L * .5 * ca, sy_ + L * .5 * sa + wav, ex, ey), fill='#f1a090', width=max(1, int(1.6 * s)))
        if 0 <= harpoon <= 1:  # hollow, barbed radular tooth shooting down the proboscis
            hx, hy = lerp(sx_, ex, harpoon), lerp(sy_, ey, harpoon)
            def Q(a, b):
                return (hx + (a * ca - b * sa) * s, hy + (a * sa + b * ca) * s)
            d.line((Q(-7, .5), Q(0, 0)), fill='#fff6d8', width=max(1, int(s)))
            d.polygon([Q(0, -1.6), Q(4, 0), Q(0, 1.6)], fill='#fff6d8', outline='#b07a3a')
            d.line((Q(-2, -1.5), Q(-4, -3)), fill='#fff6d8')
    if alarm > 0:
        ax, ay = P(0, -46 + bob)
        d.text((ax, ay), '!', font=font(FONT, int(14 + 6 * alarm)), anchor='mm', fill='#ff5a4a', stroke_width=2, stroke_fill='#200808')


def hollow_tooth(d, t, cx, cy, s):
    """Macro of one hollow, barbed radular tooth (a hypodermic needle-like harpoon) with venom pulsing through."""
    def P(px, py):
        return (cx + px * s, cy + py * s)
    outer = [P(-8, -90), P(8, -90), P(7, 40), P(14, 52), P(3, 50), P(0, 84), P(-3, 50), P(-14, 52), P(-7, 40)]
    d.polygon(outer, fill='#efe6cc', outline='#8c7a5a')
    d.polygon([P(-3.5, -88), P(3.5, -88), P(2.5, 60), P(-2.5, 60)], fill='#2a0f3a')  # hollow channel
    for k in range(10):  # venom pulses travelling down the channel to the tip
        v = (t * .9 + k / 10) % 1
        px, py = P(0, lerp(-86, 60, v))
        r = 1.6 * s
        d.ellipse((px - r, py - r, px + r, py + r), fill='#c070ff' if k % 2 else '#e6a8ff')
    tip = P(0, 84)
    for k in range(3):  # droplets leaving the tip
        v = (t * 1.3 + k / 3) % 1
        d.ellipse((tip[0] - 2, tip[1] + v * 30 - 2, tip[0] + 2, tip[1] + v * 30 + 2), fill='#c070ff')
    d.line((P(-6, -80), P(-5, 30)), fill='#fffaf0', width=max(1, int(s)))  # shine


def fish(d, t, x, y, s, face=1, tilt=0., limp=0., col='#e8d070', stripe='#3a2a20'):
    """Small reef cardinalfish; limp 0-1 slows the tail and rolls the body (hypoglycaemic)."""
    f = face
    wag = math.sin(t * (14 - 11 * limp)) * (1 - .7 * limp)
    ca, sa = math.cos(tilt), math.sin(tilt)
    def P(px, py):
        rx, ry = px * ca - py * sa, px * sa + py * ca
        return (x + f * rx * s, y + ry * s)
    d.polygon([P(-10, 0), P(-17, -6 + 3 * wag), P(-17, 6 + 3 * wag)], fill=col, outline='#1a1410')
    d.polygon([P(-12, 0), P(-4, -6), P(6, -6), P(12, -1), P(12, 1), P(6, 5), P(-4, 5)], fill=col, outline='#1a1410')
    d.line((P(-2, -6), P(-2, 5)), fill=stripe, width=max(1, int(1.4 * s)))
    d.line((P(4, -6), P(6, 4)), fill=stripe, width=max(1, int(s)))
    ex, ey = P(8, -2)
    r = max(1., 1.4 * s)
    d.ellipse((ex - r, ey - r, ex + r, ey + r), fill='#fff8e0')
    if limp < .7:
        d.point((ex, ey), fill='#111')
    else:  # dazed eye
        d.line((ex - r, ey - r, ex + r, ey + r), fill='#111'); d.line((ex - r, ey + r, ex + r, ey - r), fill='#111')


def hand(d, t, x, y, s, flinch=0.):
    """Pixel-art hand reaching down for the shell; flinch pulls it back with a sting mark."""
    y -= 70 * smooth(flinch) * s
    def P(px, py):
        return (x + px * s, y + py * s)
    d.polygon([P(-14, -120), P(14, -120), P(12, -30), P(-12, -30)], fill='#3a6ea5', outline='#14243a')  # sleeve
    d.polygon([P(-12, -32), P(12, -32), P(14, -8), P(-12, -6)], fill='#d6a07a', outline='#5a3422')
    for k in range(4):
        fx = -10 + k * 6.5
        d.rounded_rectangle((*P(fx, -10), *P(fx + 5, 8 - abs(k - 1.5) * 2)), radius=2, fill='#d6a07a', outline='#5a3422')
    d.polygon([P(12, -24), P(20, -16), P(18, -10), P(12, -14)], fill='#d6a07a', outline='#5a3422')
    if flinch > 0:
        mx, my = P(0, 2)
        d.ellipse((mx - 3, my - 3, mx + 3, my + 3), fill='#c42a3a')


# ---------------------------------------------------------------- HUD
def hud_box(d, x, y, w, h, title, value, col='#62dce0', size=16):
    d.rectangle((x, y, x + w, y + h), fill='#08172a', outline=col)
    d.text((x + 5, y + 3), title, font=font(MONO, 9), fill=col)
    while size > 9 and d.textlength(value, font=font(FONT, size)) > w - 10:
        size -= 1
    d.text((x + w / 2, y + h - 11), value, font=font(FONT, size), anchor='mm', fill='#fff4a1', stroke_width=1, stroke_fill='#08172a')


def tag(d, x, y, text, col='#e3c25a'):
    f = font(MONO, 9)
    w = d.textlength(text, font=f) + 10
    d.rectangle((x, y, x + w, y + 14), fill='#08172a', outline=col)
    d.text((x + 5, y + 2), text, font=f, fill=col)


def corner(d, label):
    d.rectangle((6, 6, 140, 20), fill='#08172a', outline='#3c8c8e')
    d.text((10, 9), label, font=font(MONO, 9), fill='#bff3e8')


def meter(d, x, y, level, label, col):
    d.rectangle((x, y, x + 14, y + 114), fill='#08172a', outline=col)
    d.rectangle((x + 3, y + 111 - 108 * level, x + 11, y + 111), fill=col)
    d.text((x + 7, y + 126), '↓', font=font(FONT, 16), anchor='mm', fill=col)
    d.text((x + 7, y - 8), label, font=font(MONO, 9), anchor='mm', fill=col)


# ---------------------------------------------------------------- shots
def scene(t, timing):
    c = [x[0] for x in timing['captions']]
    s_wrong, s_harp, s_hollow, s_kill, s_twist, s_ins, s_sugar, s_eat, s_inside, s_tag = c[1:11]
    im = Image.new('RGB', (W, H)); d = ImageDraw.Draw(im)
    shake = False

    if t < s_wrong:  # SHOT 1 (0 s): predator and prey already in frame, siphon + rostrum reaching
        k = smooth((t + 1) / (s_wrong + 1))  # slow push-in, starts in the loop pre-roll
        if t < s_wrong * .5:  # wide: fish hovering over a "harmless" shell
            reef(d, t, 20 + 10 * t)
            snail(d, t, 104 - 6 * k, SAND + 2, 2.1 + .2 * k, rostrum=.35 + .15 * math.sin(t * 2), proboscis=.25 + .2 * math.sin(t * 3), crawl=.4)
            fish(d, t, 222 + 6 * math.sin(t * 1.7), 292 + 5 * math.sin(t * 2.3), 1.9, face=-1)
        else:  # cut: tight on the shell pattern and the creeping proboscis
            deep(d, t)
            snail(d, t, 70 - 14 * k, 330, 3.0 + .2 * k, rostrum=.45, proboscis=.35 + .2 * math.sin(t * 3))
            fish(d, t, 236, 196 + 4 * math.sin(t * 2.3), 2.2, face=-1)
        hud_box(d, 54, 46, 162, 40, 'TEBAK! KEONG INI...', 'AMAN DIPEGANG?', '#ff9b5a', 16)
        if int(t * 4) % 2 == 0:
            d.text((236, 70), '?', font=font(FONT, 22), fill='#fff4a1', stroke_width=2, stroke_fill='#3b1616')
        corner(d, 'HEWAN BERBAHAYA #2')
    elif t < s_harp:  # SHOT 2: the strike flashes, the guess gets stamped out
        u = t - s_wrong
        reef(d, t, 40 + 14 * t)
        snail(d, t, 86, SAND + 2, 2.1, rostrum=.6, proboscis=min(1., .4 + u * 3), harpoon=min(1., u * 2.5), alarm=1., aim=-.25)
        fish(d, t, 224 - 10 * smooth(u / .4), 312 + 3 * math.sin(t * 9), 1.8, face=-1, tilt=.4 * smooth(u / .4), limp=smooth(u / .5))
        hud_box(d, 54, 46, 162, 40, 'TEBAK! KEONG INI...', 'AMAN DIPEGANG?', '#ff9b5a', 16)
        stamp = smooth(u / .12)
        if stamp > 0:
            r = 30 * (2 - stamp)
            cx_, cy_ = 135, 66
            d.line((cx_ - r, cy_ - r * .6, cx_ + r, cy_ + r * .6), fill='#ff3a3a', width=5)
            d.line((cx_ - r, cy_ + r * .6, cx_ + r, cy_ - r * .6), fill='#ff3a3a', width=5)
            d.text((135, 112), 'SALAH!', font=font(FONT, 26), anchor='mm', fill='#ff5a4a', stroke_width=2, stroke_fill='#2a0a0a')
        shake = u < .35
        corner(d, 'MITOS ✕')
    elif t < s_hollow:  # SHOT 3 (payoff ~4-5 s): X-ray, venom bulb + harpoon tooth fires
        u = t - s_harp
        deep(d, t, (14, 18, 40))
        z = smooth(u / .35)
        fire = ((u - .4) % 1.1) / .45
        snail(d, t, 54 - 20 * z, 300, 2.4 + .5 * z, rostrum=.5, proboscis=.9, harpoon=fire if fire <= 1 else -1, xray=z)
        if u > .45:
            tag(d, 150, 236, 'GIGI HARPUN', '#fff6d8')
            tag(d, 20, 352, 'KANTONG RACUN', '#e6a8ff')
        hud_box(d, 54, 46, 162, 40, 'SENJATA RAHASIA', 'HARPUN BERACUN', '#e6a8ff', 16)
        corner(d, 'SCAN X-RAY')
    elif t < s_kill and t >= s_hollow:  # SHOT 3b: macro of the hollow radular tooth, venom flowing through it
        u = t - s_hollow
        deep(d, t, (20, 14, 36))
        hollow_tooth(d, t, 120 + 3 * math.sin(t * 1.8), 238, 1.45 + .06 * u)
        if u > .4:
            tag(d, 150, 160, 'SALURAN RACUN', '#e6a8ff')
            d.line((168, 174, 124, 210), fill='#e6a8ff')
        hud_box(d, 54, 46, 162, 40, 'GIGI RADULA', 'BERONGGA', '#fff6d8', 18)
        if u > .6:
            tag(d, 150, 300, '= JARUM SUNTIK', '#ffd36a')
        corner(d, 'ZOOM MIKRO')
    elif t < s_twist:  # SHOT 4: a hand picks up the shell in the shallows; sting, recoil
        u = t - s_kill
        reef(d, t, 80 + 10 * u, depth=-.6, sand_y=SAND)
        reach = smooth(u / .7)
        flinch = smooth((u - .85) / .25)
        snail(d, t, 104, SAND + 2, 2.0, rostrum=.4, proboscis=.6 * smooth((u - .6) / .2) * (1 - .6 * flinch), harpoon=smooth((u - .7) / .15) if u < .95 else -1, alarm=flinch, aim=-1.0)
        hand(d, t, 238 - 6 * reach, 110 + 196 * reach, 1.3, flinch)
        shake = .8 < u < 1.05
        if u > .9:
            hud_box(d, 54, 46, 162, 40, 'KASUS FATAL TERCATAT', '36 KORBAN', '#ff6b7a', 18)
            d.text((135, 100), 'hampir semua oleh spesies ini', font=font(MONO, 8), anchor='mm', fill='#ffb0b8')
        corner(d, 'JANGAN DIPEGANG!')
    elif t < s_ins:  # SHOT 5: twist beat - fast push into the false mouth flaring open
        u = t - s_twist
        z = smooth(u / max(.4, s_ins - s_twist))
        deep(d, t, (30, 14, 30))
        snail(d, t, 40 - 150 * z, 320 - 20 * z, 2.4 + 2.2 * z, rostrum=.6 + .4 * z, gape=.3 + .7 * z, proboscis=0)
        for k in range(10):  # speed lines
            a = k * .63 + t * 2
            r0 = 40 + 60 * ((t * 3 + k * .1) % 1)
            d.line((135 + r0 * math.cos(a), 250 + r0 * math.sin(a), 135 + (r0 + 30) * math.cos(a), 250 + (r0 + 30) * math.sin(a)), fill='#fbd6c4')
        tag(d, 98, 112, 'BONUS FAKTA', '#ffd36a')
        corner(d, 'LEBIH GILA LAGI')
    elif t < s_sugar:  # SHOT 6: insulin cloud drifts from the open rostrum into a school
        u = t - s_ins
        reef(d, t, 160 + 12 * u, depth=.4)
        snail(d, t, 64, SAND + 2, 1.9, rostrum=1., gape=.8, proboscis=0)
        for px, py, p in INSULIN:  # purple venom cloud spreading forward
            r = (u * .55 + px) % 1
            cx_ = 136 + 120 * r + 6 * math.sin(t * 2 + p)
            cy_ = 330 - 70 * r + 26 * py * r
            d.rectangle((cx_, cy_, cx_ + 1 + int(2 * (1 - r)), cy_ + 1), fill=(200, 120, 255) if p > 3 else (150, 90, 220))
        for sx_, sy_, p in SCHOOL:
            fish(d, t + p, 196 + 34 * sx_ + 4 * math.sin(t * 1.5 + p), 250 + 26 * sy_, 1.0, face=-1)
        if u > .3:  # insulin icon (6 helix links)
            for k in range(6):
                hx = 186 + k * 9; hy = 150 + 6 * math.sin(t * 4 + k)
                d.ellipse((hx - 4, hy - 4, hx + 4, hy + 4), fill='#2a0f3a', outline='#e6a8ff')
                if k: d.line((hx - 5, hy, hx - 4, hy), fill='#e6a8ff')
            tag(d, 176, 164, 'INSULIN', '#e6a8ff')
        hud_box(d, 54, 46, 162, 40, 'SENJATA KIMIA', 'INSULIN KHUSUS', '#e6a8ff', 16)
        corner(d, 'BERBURU MALAM')
    elif t < s_eat:  # SHOT 7: close-up on dazed fish, blood-sugar meter crashing
        u = t - s_sugar
        deep(d, t, (20, 16, 44))
        lv = smooth((u - .1) / 1.4)
        for k, (sx_, sy_, p) in enumerate(SCHOOL[:4]):
            fish(d, t + p, 140 + 60 * sx_, 250 + 70 * sy_ + 10 * lv, 2.4, face=-1, tilt=(.5 + .3 * k / 4) * lv * math.sin(t * 1.3 + p), limp=lv)
        for px, py, p in INSULIN[:24]:
            d.point(((px * W + 10 * t) % W, (200 + 140 * py + 6 * math.sin(t + p)) % H), fill='#c890ff')
        meter(d, 18, 120, 1 - .8 * lv, 'GULA', '#ff6b7a')
        hud_box(d, 54, 46, 162, 40, 'DUGAAN PENELITI', 'GULA DARAH ANJLOK', '#ff6b7a', 14)
        corner(d, 'EFEK INSULIN')
    elif t >= s_inside and t < s_tag:  # SHOT 8b: X-ray of the swollen false mouth, harpoon strikes the trapped fish
        u = t - s_inside
        deep(d, t, (14, 18, 40))
        z = smooth(u / .35)
        sx_, sy_, sc = -120 - 30 * z, 330, 2.9 + .4 * z
        snail(d, t, sx_, sy_, sc, rostrum=1., gape=.2, proboscis=0, xray=1.)
        cx_ = sx_ + (44 + 30) * sc; cy_ = sy_ - 3 * sc  # centre of the closed rostrum
        rx, ry = 26 * sc * .5, 12 * sc * .5
        d.ellipse((cx_ - rx - 10, cy_ - ry - 6, cx_ + rx + 10, cy_ + ry + 6), outline='#62dce0', width=2)
        fish(d, t, cx_ + 8, cy_ - 2, 1.5, face=-1, tilt=.2, limp=1., col='#9fd8e8', stripe='#2a5a6a')
        fire = smooth((u - .5) / .35)
        hx = lerp(cx_ - rx - 30, cx_ + 2, fire)
        d.line((cx_ - rx - 40, cy_ + 2, hx, cy_ + 2), fill='#f1a090', width=2)
        d.polygon([(hx, cy_ - 2), (hx + 8, cy_ + 2), (hx, cy_ + 6)], fill='#fff6d8', outline='#b07a3a')
        if fire >= 1:
            k = (u * 4) % 1
            d.ellipse((cx_ + 2 - 12 * k, cy_ + 2 - 12 * k, cx_ + 2 + 12 * k, cy_ + 2 + 12 * k), outline='#ff6b7a')
        hud_box(d, 54, 46, 162, 40, 'DI DALAM MULUT', 'BARU DISENGAT', '#62dce0', 16)
        corner(d, 'SCAN X-RAY')
    elif t < s_inside:  # SHOT 8: the net-like false mouth engulfs a fish whole
        u = t - s_eat
        reef(d, t, 220 + 8 * u, depth=.4)
        gulp = smooth((u - .25) / .5)
        if gulp < 1:  # dazed fish drifts into the flared false mouth (drawn first so the lip covers it)
            fx = lerp(250, 236, gulp); fy = lerp(286, 340, gulp)
            fish(d, t, fx, fy, 1.6 * (1 - .5 * gulp), face=-1, tilt=.6, limp=1.)
        snail(d, t, 64, SAND + 2, 2.1, rostrum=1., gape=1. - .6 * smooth((u - .8) / .3), proboscis=0)
        if gulp >= 1:
            d.text((210, 300), 'GLUP!', font=font(FONT, 16), anchor='mm', fill='#fff4a1', stroke_width=2, stroke_fill='#2a0a0a')
        hud_box(d, 54, 46, 162, 40, 'MULUT PALSU', 'DITELAN BULAT', '#e3c25a', 16)
        corner(d, 'BERBURU MALAM')
    else:  # SHOT 9: share prompt staged in the exact SHOT 1 set-up, so the loop seam is invisible
        u = t - s_tag
        tt = t - timing['duration']  # same clock as the loop pre-roll of SHOT 1 (tt -> 0 at the seam)
        k = smooth((tt + 1) / (s_wrong + 1))
        reef(d, t, 20 + 10 * tt)
        snail(d, t, 104 - 6 * k, SAND + 2, 2.1 + .2 * k, rostrum=.35 + .15 * math.sin(t * 2), proboscis=.25 + .2 * math.sin(t * 3), crawl=.4)
        arrive = smooth((u - .3) / max(.5, timing['duration'] - s_tag - 1.3))  # fish swims back to its opening spot
        fish(d, t, lerp(300, 222, arrive) + 6 * math.sin(t * 1.7), 292 + 5 * math.sin(t * 2.3), 1.9, face=-1)
        pop = smooth(u / .2)
        bw, bh = 218 * pop, 46
        d.rectangle((135 - bw / 2, 52, 135 + bw / 2, 52 + bh), fill='#08172a', outline='#9be37b', width=2)
        if pop > .9:
            d.text((135, 66), 'TAG TEMENMU', font=font(FONT, 16), anchor='mm', fill='#9be37b')
            cur = '_' if int(t * 3) % 2 == 0 else ' '
            d.text((135, 86), '@yang_suka_mungut_cangkang' + cur, font=font(MONO, 9), anchor='mm', fill='#fff4a1')
        corner(d, 'HEWAN BERBAHAYA #2')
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
            im = im.transform(im.size, Image.Transform.AFFINE, (1, 0, shift * 4, 0, 1, 0), fill=1, fillcolor=(10, 24, 40))
    d = ImageDraw.Draw(im)
    cap = next((x[2] for x in timing['captions'] if x[0] <= t < x[1]), None)
    if cap:
        rows = [' '.join(r.split()).upper() for r in cap.split('\n')]
        for i, row in enumerate(rows):
            size = 64; f = font(FONT, size)
            while d.textlength(row, font=f) > 900:
                size -= 2; f = font(FONT, size)
            d.text((540, 1560 + i * 80), row, font=f, anchor='mm', fill='#fff9e8', stroke_width=6, stroke_fill='#102028')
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
