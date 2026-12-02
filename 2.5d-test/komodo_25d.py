"""BESTIARY style test: 2.5D pixel art Komodo (EP24 scene), ~5 s, rendered with PIL + numpy (no Blender, no ElevenLabs).

Same 16-bit sprite as EP24 (imported from elevenlabs/episodes/EP24/render.py), but staged as a layered diorama:
  * 11 depth layers (sky, islands, sea, hills, palms, grass, subject, foreground, pass-by fronds) placed at real depths
  * a pinhole camera that trucks, cranes and dollies through the layers, so near layers move/grow faster than far ones
  * foreground grass and lontar fronds that sweep past the lens during the dolly moves
  * depth-of-field: each layer is blurred by its circle of confusion against the focus plane (the komodo)
  * dynamic light: moving cloud shadows across the ground, sun rim-light on the sprite, a contact shadow, light shafts
  * atmospheric haze that thickens with distance

Beats match the voxel test: walk 0-2.2 s, tongue flicks 2.3/2.7 s, hiss 3.2 s, bite snap 3.8 s, flick 4.42 s.
Every layer is drawn at the native 270x480 pixel grid (vector shapes re-drawn at each camera scale, so pixels stay square)
and the final frame is upscaled 4x nearest-neighbour to 1080x1920, like EP24.

Usage: python komodo_25d.py --out out/BESTIARY_25D_TEST_EP24_KOMODO.mp4 --preview out/BESTIARY_25D_TEST_preview.png
"""
import argparse, importlib.util, json, math, random, subprocess, time, wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('ep24', ROOT / 'elevenlabs/episodes/EP24/render.py')
ep24 = importlib.util.module_from_spec(spec); spec.loader.exec_module(ep24)
komodo, smooth, lerp = ep24.komodo, ep24.smooth, ep24.lerp

W, H, FPS, SR = 270, 480, 30, 48000
DURATION = 5.0
F = 5.0            # focal length: an object at z=5 is drawn 1:1 when the camera sits at z=0
Z_SUBJ = 5.0       # komodo plane (focus plane)
GROUND_Y = 98.0    # world ground height (screen y grows downward)
HAZE = np.array([236, 212, 168], np.float32)
MONO = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf'
rng = random.Random(2525)


def hexrgb(h):
    h = h.lstrip('#'); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


# ---------------------------------------------------------------- choreography
def kx(t):
    """Komodo chest x (world units at the subject plane): walks, then settles."""
    return -62 + 36 * min(t, 2.0) + 6 * smooth((t - 2.0) / .4)


def komodo_state(t):
    walk = 1 - smooth((t - 1.95) / .3)
    mouth = smooth((t - 3.05) / .35) * (1 - smooth((t - 3.74) / .07))  # hiss open, snap shut at ~3.8 s
    mouth += .18 * max(0., math.sin((t - 3.95) * 9)) * smooth((t - 3.9) / .1) * (1 - smooth((t - 4.4) / .2))  # chew
    tongue = 0.
    for a, b in ((2.22, 2.52), (2.62, 2.92), (4.32, 4.70)):
        if a <= t <= b:
            tongue = max(tongue, math.sin(math.pi * (t - a) / (b - a)))
    lunge = 10 * smooth((t - 3.68) / .1) * (1 - smooth((t - 3.95) / .35))
    return walk, mouth, tongue, lunge


# camera keys: t, cx, cy, cz, tilt   (cx/cy are world units; cz is depth; tilt shifts the horizon on screen)
def cam_keys():
    head = lambda t: kx(t) + 1.7 * 76
    return [
        (0.0, kx(0) + 20, -40, -1.4, -20),
        (2.0, kx(2.0) + 30, -30, -0.2, -18),    # slow truck + dolly-in through the grass
        (3.0, head(3.0) - 30, 34, 2.05, -4),    # crane down and push in close to the head
        (3.7, head(3.7) - 26, 36, 2.2, -4),
        (3.9, head(3.9) - 22, 36, 2.5, -2),     # punch-in on the bite
        (5.0, kx(5.0) + 20, -36, -1.1, -20),    # pull back out through the fronds
    ]


KEYS = cam_keys()


def camera(t):
    for (t0, *a), (t1, *b) in zip(KEYS, KEYS[1:]):
        if t0 <= t <= t1:
            k = smooth((t - t0) / (t1 - t0))
            c = [lerp(x, y, k) for x, y in zip(a, b)]
            break
    else:
        c = list(KEYS[-1][1:])
    # hand-held drift + bite shake
    c[0] += 1.2 * math.sin(t * 1.7); c[1] += .9 * math.sin(t * 2.3 + 1)
    if 3.78 < t < 4.1:
        r = random.Random(int(t * 30)); amp = 3 * (1 - (t - 3.78) / .32)
        c[0] += r.uniform(-amp, amp); c[1] += r.uniform(-amp, amp)
    return c


class Cam:
    def __init__(self, t):
        self.cx, self.cy, self.cz, self.tilt = camera(t)

    def s(self, z):
        return F / (z - self.cz)

    def P(self, X, Y, z):
        s = self.s(z)
        return (W / 2 + (X - self.cx) * s, H / 2 + self.tilt + (Y - self.cy) * s)

    def horizon(self):
        return H / 2 + self.tilt


# ---------------------------------------------------------------- static scene data
PALMS_BACK = [(x, rng.uniform(95, 125), rng.random()) for x in range(-520, 620, 70)]
PALMS_MID = [(x + rng.uniform(-20, 20), rng.uniform(110, 140), rng.random()) for x in (-300, -150, 170, 300)]
GRASS_MID = [(rng.uniform(-400, 500), rng.uniform(8, 20), rng.random()) for _ in range(140)]
GRASS_FRONT = [(rng.uniform(-260, 340), rng.uniform(12, 26), rng.random()) for _ in range(46)]
ROCKS = [(-150, 14), (-104, 9), (240, 12), (300, 18)]
DUST = [(rng.uniform(-200, 300), rng.uniform(-60, 95), rng.uniform(3.2, 9), rng.random() * 6.3) for _ in range(48)]
# objects the dolly passes through: (x, z, kind, size, seed)
PASSBY = [(-84, -.7, 'frond', 60, .7), (66, .6, 'frond', 55, .3), (108, 1.3, 'grass', 100, .9), (78, 1.1, 'frond', 50, .2),
          (170, 1.8, 'grass', 80, .6)]
CLOUDS = [(rng.uniform(0, 1), rng.uniform(30, 120), rng.uniform(30, 60)) for _ in range(5)]


def cloud_shadow(X, t):
    """Fraction of sunlight reaching ground x (two soft cloud shadows drifting right)."""
    s = np.ones_like(X, dtype=np.float32)
    for c0, w, d in ((-260, 110, .42), (-620, 140, .38)):
        c = c0 + 95 * t
        u = np.clip(1 - np.abs(X - c) / w, 0, 1)
        s -= d * (u * u * (3 - 2 * u))
    return s


# ---------------------------------------------------------------- layer painters (draw in world space via cam)
def ground_strip(d, cam, z, col, tufts=None, t=0.):
    gy = cam.P(0, GROUND_Y, z)[1]
    d.rectangle((0, gy, W, H), fill=col)
    if tufts:
        s = cam.s(z)
        for x, h, p, c in tufts:
            px, py = cam.P(x, GROUND_Y + h * .1, z)
            if -4 < px < W + 4:
                d.line((px, py, px + 1 * s, py - 4 * s), fill=c, width=max(1, int(1.4 * s)))
    return gy


def palm(d, cam, x, h, ph, z, t, trunk='#4a3b26', leaf='#3f6b33', leaf_l='#5a8a3e'):
    s = cam.s(z)
    bx, by = cam.P(x, GROUND_Y, z)
    if bx < -60 * s or bx > W + 60 * s:
        return
    sway = 3 * math.sin(t * 1.3 + ph * 6)
    tx, ty = cam.P(x + sway, GROUND_Y - h, z)
    d.line((bx, by, (bx + tx) / 2 + 2 * s, (by + ty) / 2, tx, ty), fill=trunk, width=max(1, int(4 * s)))
    for a in range(11):
        ang = -math.pi * 1.05 + a * math.pi * 1.1 / 10 + .05 * math.sin(t * 2 + a + ph)
        L = (22 + 4 * (a % 2)) * s
        ex, ey = tx + L * math.cos(ang), ty + L * .55 * math.sin(ang) + 9 * s
        d.line((tx, ty, (tx + ex) / 2, ty + (ey - ty) * .25 - 3 * s, ex, ey), fill=leaf if a % 3 else leaf_l, width=max(1, int(3 * s)))


def L_sky(d, cam, t):
    hz = cam.horizon()
    for y in range(0, H, 4):  # banded 16-bit sky, ends in a hazy band at the horizon
        k = min(1, max(0, y / max(1, hz + 10)))
        d.rectangle((0, y, W, y + 3), fill=(int(lerp(104, 246, k ** 1.4)), int(lerp(164, 214, k ** 1.4)), int(lerp(222, 168, k ** 1.2))))
    sx, sy = W / 2 - 70 - cam.cx * .02, hz - 112
    for r, c in ((19, (255, 236, 178)), (14, (255, 244, 204)), (9, (255, 252, 232))):
        d.ellipse((sx - r, sy - r, sx + r, sy + r), fill=c)
    for u, y, w in CLOUDS:  # slow far clouds
        cx = (u * (W + 160) + 6 * t - cam.cx * .03) % (W + 160) - 80
        cy = hz - 60 - y
        for k in range(4):
            d.ellipse((cx + k * w * .25 - w * .3, cy - 6 - (k % 2) * 4, cx + k * w * .25 + w * .3, cy + 6), fill=(250, 244, 226))
    return sx, sy


def L_islands(d, cam, t):  # z=140: Rinca/Flores silhouettes across the strait
    z = 140
    for x, w, h in ((-5200, 3400, 900), (-1200, 4200, 1300), (3400, 3600, 1050), (7400, 3000, 800)):
        a, b = cam.P(x - w / 2, GROUND_Y - h, z), cam.P(x + w / 2, GROUND_Y + h, z)
        d.ellipse((a[0], a[1], b[0], b[1]), fill='#6f97a8')


def L_sea(d, cam, t):  # z=90: the strait as a ground band
    z = 90
    gy = ground_strip(d, cam, z, '#3f86a8')
    s = cam.s(z)
    for k in range(18):
        x = -3000 + k * 380 + 60 * math.sin(t * .8 + k)
        px, py = cam.P(x, GROUND_Y + 40 + (k % 3) * 60, z)
        d.line((px, py, px + 6, py), fill='#9fd3e6')


def L_hills_far(d, cam, t):  # z=48
    z = 48
    for i in range(9):
        x = -1900 + i * 560 + 120 * (i % 2)
        a, b = cam.P(x - 230, GROUND_Y - 200 - 70 * (i % 3), z), cam.P(x + 230, GROUND_Y + 150, z)
        d.ellipse((a[0], a[1], b[0], b[1]), fill='#7d8d6a')
    ground_strip(d, cam, z, '#8f8752')


def L_hills_near(d, cam, t):  # z=26
    z = 26
    for i in range(8):
        x = -900 + i * 260
        a, b = cam.P(x - 200, GROUND_Y - 120 - 40 * ((i + 1) % 3), z), cam.P(x + 220, GROUND_Y + 60, z)
        d.ellipse((a[0], a[1], b[0], b[1]), fill='#9a8c4c')
    ground_strip(d, cam, z, '#9a8240')
    for x, h, ph in PALMS_BACK[::2]:
        palm(d, cam, x * 2.4, h * 1.3, ph, z, t, trunk='#5a4a32', leaf='#56744a', leaf_l='#678456')


def L_palms(d, cam, t):  # z=14
    z = 14
    ground_strip(d, cam, z, '#8c7230')
    for x, h, ph in PALMS_BACK:
        palm(d, cam, x, h, ph, z, t)


def L_grass_mid(d, cam, t):  # z=8.5
    z = 8.5
    ground_strip(d, cam, z, '#836a2e')
    for x, h, ph in PALMS_MID:
        palm(d, cam, x, h, ph, z, t)
    s = cam.s(z)
    for x, h, p in GRASS_MID:
        px, py = cam.P(x, GROUND_Y, z)
        if -6 < px < W + 6:
            d.line((px, py, px + (2 + 3 * math.sin(t * 2 + p * 9)) * s, py - h * s), fill='#b89a44', width=max(1, int(1.6 * s)))


def L_subject(d, cam, t, shadow_img):
    """Ground at the komodo plane, rocks, contact shadow (drawn into shadow_img) and the sprite itself."""
    z = Z_SUBJ
    s = cam.s(z)
    gy = ground_strip(d, cam, z, '#7a6230')
    for i in range(70):  # soil speckle so the ground reads as texture while the camera moves
        X = -300 + (i * 37) % 640; dY = (i * 13) % 9
        px, py = cam.P(X, GROUND_Y + dY, z)
        if -4 < px < W + 4:
            d.rectangle((px, py, px + max(1, s * 1.5), py + max(1, s * .6)), fill='#8a7038' if i % 2 else '#6a5428')
    for X, r in ROCKS:
        a, b = cam.P(X - r, GROUND_Y - r * .8, z), cam.P(X + r, GROUND_Y + 2, z)
        d.ellipse((a[0], a[1], b[0], b[1]), fill='#6e6656', outline='#3c372c')
        d.ellipse((a[0] + (b[0] - a[0]) * .2, a[1] + 1, a[0] + (b[0] - a[0]) * .55, a[1] + (b[1] - a[1]) * .35), fill='#8a8270')
    walk, mouth, tongue, lunge = komodo_state(t)
    x = kx(t) + lunge
    # contact shadow, cast to the right/down from a low sun on the left
    sd = ImageDraw.Draw(shadow_img)
    a, b = cam.P(x - 70, GROUND_Y - 4, z), cam.P(x + 96, GROUND_Y + 9, z)
    sd.ellipse((a[0] + 6 * s, a[1], b[0] + 10 * s, b[1]), fill=110)
    tail0, tail1 = cam.P(x - 160, GROUND_Y - 1, z), cam.P(x - 60, GROUND_Y + 6, z)
    sd.ellipse((tail0[0] + 6 * s, tail0[1], tail1[0] + 6 * s, tail1[1]), fill=80)
    px, py = cam.P(x, GROUND_Y + 4, z)
    return (px, py, s * 1.7, walk, mouth, tongue)


def L_front_grass(d, cam, t):  # z=3.6, just in front of the focus plane
    z = 3.6
    if z - cam.cz < .35:
        return
    s = cam.s(z)
    for i in range(90):  # near soil texture: pebbles and dry tufts in front of the subject
        X = -260 + (i * 53) % 620; dY = 8 + (i * 7) % 30
        px, py = cam.P(X, GROUND_Y + dY, z)
        if -6 < px < W + 6:
            if i % 3:
                d.rectangle((px, py, px + max(1, 2 * s), py + max(1, s)), fill='#8e7436' if i % 2 else '#62502a')
            else:
                d.line((px, py, px + s, py - 5 * s), fill='#b89a44', width=max(1, int(s)))
    for x, h, p in GRASS_FRONT:
        px, py = cam.P(x, GROUND_Y + 6, z)
        if -10 < px < W + 10:
            for k in range(3):
                d.line((px + k * 2 * s, py, px + (k * 2 + 3 + 2 * math.sin(t * 2.2 + p * 7 + k)) * s, py - (h - k * 4) * s), fill=('#c2a24c', '#a88a3c', '#d4b45a')[k], width=max(1, int(1.6 * s)))


def L_passby(d, cam, t, x, z, kind, size, seed):
    s = cam.s(z)
    if kind == 'grass':
        bx, by = cam.P(x, GROUND_Y + 8, z)
        size *= 1.25
        for k in range(7):
            sw = (6 + 3 * math.sin(t * 2 + seed * 9 + k)) * (k - 3) * .5
            tx, ty = cam.P(x + sw + (k - 3) * 3, GROUND_Y + 8 - size * (.65 + .35 * ((k * 37 + int(seed * 10)) % 5) / 4), z)
            d.polygon([(bx + (k - 3) * 4 * s, by), (bx + (k - 3) * 4 * s + 7 * s, by), (tx, ty)], fill=('#3d3418', '#52441e', '#2e2812')[k % 3])  # backlit silhouette
    else:  # lontar frond hanging into frame from above
        hx, hy = cam.P(x, GROUND_Y - 150, z)
        for a in range(9):
            ang = math.pi * .2 + a * math.pi * .6 / 8 + .06 * math.sin(t * 1.8 + a + seed)
            L = size * s * (.8 + .2 * (a % 2))
            ex, ey = hx + L * math.cos(ang), hy + L * math.sin(ang)
            d.line((hx, hy, (hx + ex) / 2, (hy + ey) / 2 - 6 * s, ex, ey), fill='#3f6b33' if a % 2 else '#2f5a28', width=max(1, int(4 * s)))


# ---------------------------------------------------------------- compositing
def premul_blur(layer, r):
    if r < .35:
        return layer
    a = np.asarray(layer, np.float32)
    rgb = a[..., :3] * a[..., 3:4] / 255
    rgb_i = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r))
    al_i = layer.getchannel('A').filter(ImageFilter.GaussianBlur(r))
    rgb = np.asarray(rgb_i, np.float32); al = np.asarray(al_i, np.float32)
    out = np.zeros((H, W, 4), np.float32)
    nz = al > 0
    out[..., :3][nz] = np.clip(rgb[nz] * 255 / al[nz][:, None], 0, 255)
    out[..., 3] = al
    return Image.fromarray(out.astype(np.uint8), 'RGBA')


def grade_layer(layer, cam, z, t, shade=True):
    """Apply haze, cloud shadows (per screen column) and depth-of-field blur to one layer."""
    d = z - cam.cz
    a = np.asarray(layer, np.float32).copy()
    if shade:
        X = cam.cx + (np.arange(W, dtype=np.float32) - W / 2) / cam.s(z)
        light = .78 + .22 * cloud_shadow(X, t)  # 1 = full sun
        a[..., :3] *= light[None, :, None]
    h = 1 - math.exp(-max(0., d - 3.5) / 55)
    a[..., :3] = a[..., :3] * (1 - h) + HAZE * h
    layer = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGBA')
    df = Z_SUBJ - cam.cz
    coc = min(5., 1.9 * abs(1 - df / d))
    return premul_blur(layer, coc), coc


def rim_light(sprite, cam, t, x_world):
    """Warm sun rim on edges facing the upper-left sun; strength follows the cloud shadow."""
    a = np.asarray(sprite, np.float32).copy()
    m = a[..., 3] > 128
    nb = np.zeros_like(m); nb[1:, 1:] = m[:-1, :-1]
    nb2 = np.zeros_like(m); nb2[2:, 2:] = m[:-2, :-2]
    edge = m & ~nb; edge2 = m & ~nb2 & ~edge
    sun = float(cloud_shadow(np.array([x_world], np.float32), t)[0])
    warm = np.array([255, 214, 140], np.float32)
    a[..., :3][edge] = a[..., :3][edge] * (1 - .65 * sun) + warm * .65 * sun
    a[..., :3][edge2] = a[..., :3][edge2] * (1 - .25 * sun) + warm * .25 * sun
    # whole-body light level (in/out of cloud shadow) + cool bounce from below
    a[..., :3][m] *= (.72 + .28 * sun)
    ys = np.arange(H, dtype=np.float32)[:, None].repeat(W, 1)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGBA')


def light_shafts(sun, t):
    m = Image.new('L', (W, H), 0); d = ImageDraw.Draw(m)
    sx, sy = sun
    for k in range(7):
        ang = .35 + k * .2 + .04 * math.sin(t * .7 + k)
        w = .035 + .02 * (k % 3)
        L = 900
        d.polygon([(sx, sy), (sx + L * math.cos(ang - w), sy + L * math.sin(ang - w)), (sx + L * math.cos(ang + w), sy + L * math.sin(ang + w))], fill=60 + 20 * (k % 2))
    return np.asarray(m.filter(ImageFilter.GaussianBlur(5)), np.float32) / 255


def render(t):
    cam = Cam(t)
    canvas = Image.new('RGBA', (W, H))
    sky = Image.new('RGBA', (W, H)); sun = L_sky(ImageDraw.Draw(sky), cam, t)
    canvas.alpha_composite(sky)
    for z, painter in ((140, L_islands), (90, L_sea), (48, L_hills_far), (26, L_hills_near), (14, L_palms), (8.5, L_grass_mid)):
        lay = Image.new('RGBA', (W, H)); painter(ImageDraw.Draw(lay), cam, t)
        lay, _ = grade_layer(lay, cam, z, t, shade=z < 60)
        canvas.alpha_composite(lay)
        if z == 26:  # light shafts sit in the haze behind the near savanna
            sh = light_shafts(sun, t)
            c = np.asarray(canvas, np.float32)
            c[..., :3] += sh[..., None] * np.array([90, 70, 30], np.float32)
            canvas = Image.fromarray(np.clip(c, 0, 255).astype(np.uint8), 'RGBA')
    # dust motes far behind the subject
    # subject plane
    lay = Image.new('RGBA', (W, H)); shadow = Image.new('L', (W, H), 0)
    px, py, ks, walk, mouth, tongue = L_subject(ImageDraw.Draw(lay), cam, t, shadow)
    lay, _ = grade_layer(lay, cam, Z_SUBJ, t)
    sh = np.asarray(shadow.filter(ImageFilter.GaussianBlur(1.2)), np.float32)[..., None] / 255
    X = cam.cx + (np.arange(W, dtype=np.float32) - W / 2) / cam.s(Z_SUBJ)
    sh = sh * cloud_shadow(X, t)[None, :, None]  # contact shadow fades inside a cloud shadow
    la = np.asarray(lay, np.float32).copy(); la[..., :3] *= 1 - .55 * sh
    canvas.alpha_composite(Image.fromarray(la.astype(np.uint8), 'RGBA'))
    sprite = Image.new('RGBA', (W, H))
    komodo(ImageDraw.Draw(sprite), t, px, py, ks, walk=walk, mouth=mouth, tongue=tongue, face=1)
    sprite = rim_light(sprite, cam, t, kx(t) + 40)
    canvas.alpha_composite(sprite)
    # bite dust puff
    if 3.8 < t < 4.4:
        dd = ImageDraw.Draw(canvas); u = (t - 3.8) / .6
        hx, hy = cam.P(kx(t) + 1.7 * 82, GROUND_Y - 6, Z_SUBJ)
        for k in range(10):
            a = k * .63; r = (4 + 26 * u) * cam.s(Z_SUBJ)
            c = int(255 * (1 - u))
            dd.rectangle((hx + r * math.cos(a), hy + r * math.sin(a) * .4, hx + r * math.cos(a) + 2, hy + r * math.sin(a) * .4 + 2), fill=(236, 214, 160, c))
    # dust motes at several depths, catching the sun
    mote = Image.new('RGBA', (W, H)); md = ImageDraw.Draw(mote)
    for x, y, z, p in DUST:
        if z - cam.cz < .4:
            continue
        mx, my = cam.P(x + 8 * math.sin(t * .7 + p), y + 5 * math.cos(t * .9 + p) - 4 * t, z)
        r = max(.6, cam.s(z) * .7)
        tw = 150 + 100 * max(0., math.sin(t * 3 + p * 5))
        md.rectangle((mx, my, mx + r, my + r), fill=(255, 244, 200, int(tw)))
    canvas.alpha_composite(mote)
    # foreground: front grass, then pass-by elements sorted far->near
    for z, fn in ((3.6, L_front_grass),):
        lay = Image.new('RGBA', (W, H)); fn(ImageDraw.Draw(lay), cam, t)
        if z - cam.cz > .35:
            lay, _ = grade_layer(lay, cam, z, t)
            canvas.alpha_composite(lay)
    for x, z, kind, size, seed in sorted(PASSBY, key=lambda e: -e[1]):
        dz = z - cam.cz
        if dz < .3 or dz > 6:
            continue
        lay = Image.new('RGBA', (W, H)); L_passby(ImageDraw.Draw(lay), cam, t, x, z, kind, size, seed)
        lay, _ = grade_layer(lay, cam, z, t)
        if dz < .7:  # fade as it slips past the lens
            a = np.asarray(lay).copy(); a[..., 3] = (a[..., 3] * ((dz - .3) / .4)).astype(np.uint8); lay = Image.fromarray(a, 'RGBA')
        canvas.alpha_composite(lay)
    # bite flash + vignette + warm grade
    c = np.asarray(canvas.convert('RGB'), np.float32)
    if 3.78 < t < 3.98:
        c += 60 * (1 - (t - 3.78) / .2)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    v = ((xx - W / 2) / (W * .62)) ** 2 + ((yy - H * .48) / (H * .62)) ** 2
    c *= (1 - .38 * np.clip(v - .25, 0, 1))[..., None]
    c = c * np.array([1.03, 1.0, .95], np.float32)
    return Image.fromarray(np.clip(c, 0, 255).astype(np.uint8))


# ---------------------------------------------------------------- audio (procedural; no ElevenLabs)
def sfx(duration, out_wav):
    n = int(duration * SR); t = np.arange(n) / SR
    r = np.random.default_rng(25)
    a = np.zeros(n)
    wind = np.convolve(r.standard_normal(n), np.ones(400) / 400, 'same')
    a += .06 * wind / (np.abs(wind).max() + 1e-9) * (.7 + .3 * np.sin(t * 1.3))

    def add(at, sig):
        i = int(at * SR); j = min(n, i + len(sig)); a[i:j] += sig[:j - i]

    for k in range(7):  # footsteps
        st = .12 + k * .3
        if st > 2.1:
            break
        tt = np.arange(int(.18 * SR)) / SR
        add(st, .33 * np.sin(2 * np.pi * 62 * tt) * np.exp(-tt * 28) + .05 * r.standard_normal(len(tt)) * np.exp(-tt * 60))
    for st, ln in ((2.22, .30), (2.62, .30), (4.32, .38)):  # tongue flicks
        tt = np.arange(int(ln * SR)) / SR
        add(st, .07 * np.diff(r.standard_normal(len(tt) + 1)) * np.sin(np.pi * tt / ln) ** 2)
    for st, ln in ((2.05, .9), (4.0, 1.0)):  # whoosh as the camera dollies past the grass/fronds
        tt = np.arange(int(ln * SR)) / SR
        nz = np.convolve(r.standard_normal(len(tt)), np.ones(30) / 30, 'same')
        add(st, .5 * nz * np.sin(np.pi * tt / ln) ** 2)
    tt = np.arange(int(.6 * SR)) / SR  # hiss as the jaws open
    add(3.1, .12 * r.standard_normal(len(tt)) * np.minimum(1, tt * 6) * np.exp(-tt * 3))
    tt = np.arange(int(.3 * SR)) / SR  # bite snap + thud
    add(3.78, .7 * r.standard_normal(len(tt)) * np.exp(-tt * 70) + .55 * np.sin(2 * np.pi * 85 * tt) * np.exp(-tt * 14))
    a = np.tanh(a * 1.4) * .8
    pcm = (np.stack([a, a], 1) * 32767).astype(np.int16)
    with wave.open(str(out_wav), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())


def hud(im):
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(MONO, 22)
    d.rectangle((20, 24, 412, 58), fill=(18, 26, 32), outline=(64, 132, 150), width=2)
    d.text((32, 28), 'TES GAYA: PIXEL 2.5D', font=f, fill=(176, 232, 236))
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True); ap.add_argument('--preview'); ap.add_argument('--frames', type=int, default=int(DURATION * FPS))
    args = ap.parse_args()
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    wav = out.with_suffix('.sfx.wav'); sfx(args.frames / FPS, wav)
    enc = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '1080x1920', '-r', str(FPS), '-i', '-',
                            '-i', str(wav), '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-profile:v', 'high', '-preset', 'slow', '-crf', '16',
                            '-pix_fmt', 'yuv420p', '-r', str(FPS), '-c:a', 'aac', '-b:a', '192k', '-ar', str(SR), '-shortest', '-movflags', '+faststart', str(out)],
                           stdin=subprocess.PIPE)
    picks, t0 = [], time.time()
    pick_at = {0, 36, 66, 98, 114, 140}
    for i in range(args.frames):
        big = hud(render(i / FPS).resize((1080, 1920), Image.NEAREST))
        enc.stdin.write(big.tobytes())
        if i in pick_at:
            picks.append((i, big.copy()))
        if i % 30 == 0:
            print(f'frame {i}/{args.frames} {time.time() - t0:.1f}s', flush=True)
    enc.stdin.close(); enc.wait()
    wav.unlink(missing_ok=True)
    if enc.returncode:
        raise SystemExit('ffmpeg failed')
    print(f'RENDER_STATS frames={args.frames} seconds={time.time() - t0:.1f}')
    if args.preview and picks:
        tw, th = 360, 640
        sheet = Image.new('RGB', (tw * len(picks), th + 40), (16, 18, 22)); d = ImageDraw.Draw(sheet)
        f = ImageFont.truetype(MONO, 22)
        for k, (i, im) in enumerate(picks):
            sheet.paste(im.resize((tw, th), Image.LANCZOS), (k * tw, 40))
            d.text((k * tw + 10, 8), f'{i / FPS:.1f} s', font=f, fill=(240, 240, 240))
        sheet.save(args.preview)


if __name__ == '__main__':
    main()
