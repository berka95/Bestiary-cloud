"""BESTIARY style test: 2.5D paper-cut Komodo (EP24 scene), ~5 s. No pixel art, no Blender, no ElevenLabs.

A cut-paper diorama shot with a moving camera:
  * every element is a flat paper cut-out with fibre texture, slightly rough hand-cut edges and a lit paper edge
  * 11 paper layers at real depths (sky, islands, sea, hills, palms, grass, subject, foreground, pass-by fronds)
  * each layer casts a soft drop shadow onto the layers behind it
  * the camera path, depth-of-field and beats are shared with the pixel 2.5D test (2.5d-test/komodo_25d.py),
    so the three style tests (voxel, pixel 2.5D, paper-cut) show the same scene
  * the komodo is an articulated paper puppet (body, neck, head, hinged jaw, 4-piece tail, 2-piece legs,
    brass pins at the joints) animated on twos (15 poses/s) like stop-motion, while the camera moves on ones

Usage: python komodo_papercut.py --out out/BESTIARY_PAPERCUT_TEST_EP24_KOMODO.mp4 --preview out/BESTIARY_PAPERCUT_TEST_preview.png
"""
import argparse, importlib.util, math, random, subprocess, time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location('k25', ROOT / '2.5d-test/komodo_25d.py')
k25 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(k25)
smooth, lerp = k25.smooth, k25.lerp

OW, OH, FPS = 1080, 1920, 30
U = OW / k25.W            # output pixels per 2.5D-test screen unit (4.0)
GROUND_Y, Z_SUBJ = k25.GROUND_Y, k25.Z_SUBJ
MONO = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf'


def rgb(h):
    h = h.lstrip('#'); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


# ---------------------------------------------------------------- camera (shared path, scaled to 1080x1920)
class Cam(k25.Cam):
    def s(self, z):
        return super().s(z) * U

    def P(self, X, Y, z):
        x, y = self._p(X, Y, z)
        return (x * U, y * U)

    def _p(self, X, Y, z):
        s = k25.Cam.s(self, z)
        return (k25.W / 2 + (X - self.cx) * s, k25.H / 2 + self.tilt + (Y - self.cy) * s)

    def X_at(self, sx, z):  # world x under screen column sx on layer z
        return self.cx + (sx / U - k25.W / 2) / super().s(z)


# ---------------------------------------------------------------- paper helpers
_rs = np.random.default_rng(77)
_g = _rs.standard_normal((OH // 8 + 2, OW // 8 + 2)).astype(np.float32)
_g = np.asarray(Image.fromarray(((_g - _g.min()) / np.ptp(_g) * 255).astype(np.uint8)).resize((OW, OH), Image.BICUBIC), np.float32) / 255
_fib = _rs.standard_normal((OH, OW)).astype(np.float32)
_fib = np.asarray(Image.fromarray(np.clip(128 + 40 * _fib, 0, 255).astype(np.uint8)).filter(ImageFilter.BoxBlur(1)), np.float32) / 255
PAPER = (0.94 + 0.07 * _g + 0.07 * (_fib - .5)).astype(np.float32)  # mottled fibre texture around 1.0


def nz(x, seed):
    """Smooth deterministic 1-D noise in [-1, 1]."""
    return (math.sin(x * 1.7 + seed * 12.9) * .5 + math.sin(x * 3.1 + seed * 4.3) * .3 + math.sin(x * 7.3 + seed * 1.1) * .2)


def rough(pts, seed, amp=1.0, step=2.5):
    """Densify a closed polygon and push vertices sideways: a hand-cut, slightly wobbly edge (static per shape)."""
    out = []
    n = len(pts)
    acc = 0.
    for i in range(n):
        (ax, ay), (bx, by) = pts[i], pts[(i + 1) % n]
        L = math.hypot(bx - ax, by - ay)
        k = max(1, int(L / step))
        nx, ny = (-(by - ay) / L, (bx - ax) / L) if L else (0, 0)
        for j in range(k):
            u = j / k; acc += L / k
            w = amp * nz(acc * .35, seed)
            out.append((ax + (bx - ax) * u + nx * w, ay + (by - ay) * u + ny * w))
    return out


def ellipse_pts(cx, cy, rx, ry, n=28, a0=0., a1=2 * math.pi):
    return [(cx + rx * math.cos(a0 + (a1 - a0) * i / n), cy + ry * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + (0 if a1 - a0 >= 2 * math.pi else 1))]


def shade(c, k):
    return tuple(int(max(0, min(255, v * k))) for v in c)


# ---------------------------------------------------------------- the paper puppet komodo
SKIN, SKIN_D, SKIN_DD, BELLY = rgb('#76705a'), rgb('#5c5744'), rgb('#45412f'), rgb('#9a9070')
PIN = rgb('#c9a24a')


class Pose:
    """2-D affine helper: build a joint chain with translate/rotate, map local points to screen."""
    def __init__(self, m=(1, 0, 0, 0, 1, 0)):
        self.m = m

    def t(self, x, y):
        a, b, c, d, e, f = self.m
        return Pose((a, b, a * x + b * y + c, d, e, d * x + e * y + f))

    def r(self, deg):
        a, b, c, d, e, f = self.m
        co, si = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        return Pose((a * co + b * si, -a * si + b * co, c, d * co + e * si, -d * si + e * co, f))

    def __call__(self, pts):
        a, b, c, d, e, f = self.m
        return [(a * x + b * y + c, d * x + e * y + f) for x, y in pts]

    def pt(self, x, y):
        return self([(x, y)])[0]


PIECES = {}  # cached rough outlines in local units


def piece(name, pts, seed, amp=.45):
    if name not in PIECES:
        PIECES[name] = rough(pts, seed, amp, 1.6)
    return PIECES[name]


def draw_piece(d, sh, pose, pts, col, scale, lift=1.0):
    """Paper piece with its own small cast shadow on whatever is below it (drawn into the shadow layer sh)."""
    p = pose(pts)
    off = 3.2 * scale * lift / 4
    sh.polygon([(x + off, y + off * 1.3) for x, y in p], fill=95)
    d.polygon(p, fill=col)
    return p


def pin(d, pose, x, y, scale):
    px, py = pose.pt(x, y); r = max(2, .9 * scale / 4)
    d.ellipse((px - r, py - r, px + r, py + r), fill=PIN, outline=shade(PIN, .6))
    d.point((px - r * .3, py - r * .3), fill=(255, 236, 170))


def komodo_puppet(d, sh, t, x0, y0, S, walk, mouth, tongue):
    """S = output pixels per puppet unit. Puppet faces right; (x0, y0) = chest on the ground."""
    ph = 2 * math.pi * 1.55 * min(t, 2.2)
    bob = 1.2 * abs(math.sin(ph)) * walk
    root = Pose((S, 0, x0, 0, S, y0)).t(0, -11 - bob).r(1.5 * math.sin(ph) * walk)
    bite = smooth((t - 3.68) / .1) * (1 - smooth((t - 3.95) / .35))
    hiss = smooth((t - 3.0) / .4) * (1 - smooth((t - 3.7) / .1))

    def leg(name, hip, off, colr, near):
        sw = 24 * math.sin(ph + off) * walk
        lift = max(0., math.sin(ph + off)) * walk
        p1 = root.t(*hip).r(-sw + 18)
        up = piece(name + 'u', [(-3, -2), (3, -2), (4, 11), (-2, 12)], hash(name) % 97)
        draw_piece(d, sh, p1, up, colr, S)
        p2 = p1.t(1, 11).r(-30 + sw * .6 - 25 * lift)
        lo = piece(name + 'l', [(-2.5, -1), (2.5, -1), (3, 9), (9, 10.5), (9, 12.5), (-3, 12.5)], hash(name) % 89 + 3)
        draw_piece(d, sh, p2, lo, colr, S)
        for c in (0, 2.5, 5):  # pale claws
            cx_, cy_ = p2.pt(8.5 + c * .35, 12.2)
            d.line((cx_, cy_, cx_ + 1.6 * S, cy_ + .6 * S), fill=rgb('#e6dcc0'), width=max(2, int(S * .45)))
        if near:
            pin(d, p1, 0, 0, S)

    # far legs (darker paper, behind the body)
    leg('fl', (24, -2), math.pi, SKIN_DD, False)
    leg('fr', (-30, -2), 0, SKIN_DD, False)
    # tail: 4 segments swaying
    tp = root.t(-40, -3)
    widths = [(9, 6.5), (6.5, 4.5), (4.5, 2.6), (2.6, .6)]
    lens = [17, 16, 15, 15]
    tail_pts = []
    for i, ((w0, w1), L) in enumerate(zip(widths, lens)):
        ang = 4 + 9 * math.sin(t * 2.4 - i * .9) * (.4 + .6 * walk) + 8 * bite * (i + 1) / 4
        tp = tp.r(ang)
        seg = piece(f'tail{i}', [(2, -w0), (-L, -w1), (-L - 1, w1), (2, w0)], 40 + i)
        draw_piece(d, sh, tp, seg, SKIN_D if i % 2 else SKIN, S)
        tail_pts.append(tp)
        tp = tp.t(-L, 0)
    for tpp in tail_pts:
        pin(d, tpp, 0, 0, S)
    # body
    body = piece('body', ellipse_pts(-4, -2, 41, 12.5, 40), 7, .6)
    draw_piece(d, sh, root, body, SKIN, S, 1.2)
    belly = piece('belly', ellipse_pts(-4, 5, 33, 4.5, 24, 0, math.pi), 9)
    d.polygon(root(belly), fill=BELLY)
    for i in range(16):  # cut-paper speckles
        sx, sy = -36 + (i * 37) % 70, -10 + (i * 13) % 12
        r_ = 1.4 + (i % 3) * .5
        d.ellipse([*root.pt(sx - r_, sy - r_ * .7), *root.pt(sx + r_, sy + r_ * .7)], fill=SKIN_D if i % 2 else rgb('#8a8266'))
    # neck + head + jaw
    neck_ang = -6 * hiss + 10 * bite - 3 * math.sin(t * 1.3)
    pn = root.t(30, -5).r(neck_ang)
    draw_piece(d, sh, pn, piece('neck', [(-6, -9), (18, -7), (20, 5), (-6, 8)], 21), SKIN, S)
    ph_ = pn.t(17, -1).r(-5 * hiss + 6 * bite)
    jaw_ang = 30 * mouth
    pj = ph_.t(1, 2.5).r(jaw_ang)
    if mouth > .05:  # mouth lining spans exactly from the upper head to the hinged jaw
        d.polygon(ph_([(0, 1), (33, 1.5)]) + pj([(29, 0), (0, 0)]), fill=rgb('#b4505c'))
        for k in range(6):
            tx, ty = ph_.pt(6 + k * 4.6, 2)
            d.polygon([(tx - .9 * S, ty), (tx + .9 * S, ty), (tx, ty + 2.4 * S)], fill=rgb('#f3ecd6'))
    draw_piece(d, sh, pj, piece('jaw', [(-2, -1.5), (30, 0), (31, 2.5), (-2, 5)], 33), SKIN_D, S)
    head = piece('head', [(-4, -8), (12, -10), (26, -7.5), (35, -3.5), (36, 1.5), (0, 3), (-5, 2)], 31)
    draw_piece(d, sh, ph_, head, SKIN, S, 1.3)
    d.polygon(ph_(piece('brow', [(6, -9.5), (18, -9.5), (14, -6.5), (6, -7)], 35)), fill=SKIN_D)
    ex, ey = ph_.pt(12, -5.5); r = 1.8 * S
    d.ellipse((ex - r, ey - r * .8, ex + r, ey + r * .8), fill=rgb('#e3a53c'), outline=SKIN_DD)
    d.rectangle((ex - .3 * S, ey - .7 * r, ex + .3 * S, ey + .7 * r), fill=(20, 18, 14))
    nx, ny = ph_.pt(32, -3); d.ellipse((nx - .6 * S, ny - .4 * S, nx + .6 * S, ny + .4 * S), fill=SKIN_DD)
    if tongue > 0:  # forked yellow paper strip
        L = 16 * tongue
        tq = ph_.t(35, 1.2).r(4 * math.sin(t * 30))
        d.polygon(tq([(0, -.8), (L, -.6), (L, .6), (0, .8)]), fill=rgb('#e8c23a'))
        d.polygon(tq([(L - .5, -.6), (L + 4, -2.6), (L + 3.4, -1.4), (L + .5, .2)]), fill=rgb('#e8c23a'))
        d.polygon(tq([(L - .5, .6), (L + 4, 2.6), (L + 3.4, 1.4), (L + .5, -.2)]), fill=rgb('#e8c23a'))
    pin(d, pn, 0, 0, S); pin(d, ph_, 0, 0, S); pin(d, pj, 0, 0, S)
    # near legs
    leg('nl', (20, 0), 0, SKIN, True)
    leg('nr', (-34, 0), math.pi, SKIN, True)


# ---------------------------------------------------------------- scenery painters (world space, rough edges)
def ground_sheet(d, cam, z, col, seed, amp=3.):
    """A paper ground strip whose top edge is a cut, gently wavy line fixed in world space."""
    pts = []
    for sx in range(-20, OW + 40, 18):
        X = cam.X_at(sx, z)
        Y = GROUND_Y - amp * (1 + nz(X * .03, seed)) - .6 * nz(X * .4, seed + 3)
        pts.append((sx, cam.P(X, Y, z)[1]))
    d.polygon(pts + [(OW + 40, OH + 10), (-20, OH + 10)], fill=col)


def world_poly(d, cam, z, pts, col, seed, amp=1.5):
    d.polygon([cam.P(X, Y, z) for X, Y in rough(pts, seed, amp, max(1.5, 6 / max(.05, cam.s(z) / U)))], fill=col)


def paper_palm(d, cam, x, h, ph, z, t, trunk, leaf, leaf2):
    s = cam.s(z)
    bx, _ = cam.P(x, GROUND_Y, z)
    if bx < -40 * s or bx > OW + 40 * s:
        return
    sway = 2.5 * math.sin(t * 1.2 + ph * 6)
    world_poly(d, cam, z, [(x - 2.4, GROUND_Y + 2), (x + 2.4, GROUND_Y + 2), (x + 1.6 + sway, GROUND_Y - h), (x - 1.6 + sway, GROUND_Y - h)], trunk, int(ph * 99))
    tx, ty = x + sway, GROUND_Y - h
    for a in range(9):
        ang = -math.pi * 1.04 + a * math.pi * 1.08 / 8 + .05 * math.sin(t * 1.8 + a + ph)
        L = 24 + 3 * (a % 2)
        ex, ey = tx + L * math.cos(ang), ty + L * .6 * math.sin(ang) + 8
        nxp, nyp = -math.sin(ang) * 2.6, math.cos(ang) * 2.6
        mx, my = (tx + ex) / 2, (ty + ey) / 2 - 4
        world_poly(d, cam, z, [(tx, ty), (mx + nxp, my + nyp), (ex, ey), (mx - nxp, my - nyp)], leaf if a % 2 else leaf2, a + int(ph * 50), .8)


def L_sky(d, cam, t):
    d.rectangle((0, 0, OW, OH), fill=rgb('#a9cfe0'))
    hz = cam.horizon() * U
    for k, col in enumerate(('#bcd9e2', '#d3e3dc', '#e8e6cf')):  # cut paper sky bands toward the horizon
        y0 = hz - 520 + k * 170
        pts = [(x, y0 + 14 * nz(x * .006 + cam.cx * .002, k + 1)) for x in range(-20, OW + 60, 40)]
        d.polygon(pts + [(OW + 60, OH), (-20, OH)], fill=rgb(col))
    sx, sy = OW / 2 - 290 - cam.cx * .08, hz - 760
    for i in range(14):  # sun rays: slowly turning paper triangles
        a = i * 2 * math.pi / 14 + t * .25
        d.polygon([(sx + 70 * math.cos(a - .1), sy + 70 * math.sin(a - .1)), (sx + 118 * math.cos(a), sy + 118 * math.sin(a)), (sx + 70 * math.cos(a + .1), sy + 70 * math.sin(a + .1))], fill=rgb('#f6cf6a'))
    d.polygon(rough(ellipse_pts(sx, sy, 72, 72, 40), 5, 2.2, 8), fill=rgb('#f4c04e'))
    d.polygon(rough(ellipse_pts(sx, sy, 54, 54, 36), 6, 1.6, 8), fill=rgb('#f9dc84'))
    return (sx, sy)


CLOUDS = [(-560, 210, 1.0), (40, 300, .8), (520, 170, 1.15), (1040, 260, .9)]


def L_clouds(d, cam, t):
    hz = cam.horizon() * U
    for i, (x, y, k) in enumerate(CLOUDS):
        cx = (x + 18 * t - cam.cx * .5) % (OW + 700) - 350
        cy = hz - 360 - y * .9
        blobs = [(-70, 10, 60, 34), (-10, -12, 66, 46), (60, 6, 58, 36), (8, 18, 110, 26)]
        for bx, by, rx, ry in blobs:
            d.polygon(rough(ellipse_pts(cx + bx * k, cy + by * k, rx * k, ry * k, 26), i * 7 + bx, 2.5, 10), fill=rgb('#fbf7ec'))


def L_islands(d, cam, t):
    z = 140
    for i, (x, w, h) in enumerate(((-5200, 3400, 900), (-1200, 4200, 1300), (3400, 3600, 1050), (7400, 3000, 800))):
        world_poly(d, cam, z, ellipse_pts(x, GROUND_Y + 40, w / 2, h, 30, math.pi, 2 * math.pi), rgb('#7ea4b3'), 60 + i, 30)


def L_sea(d, cam, t):
    z = 90
    ground_sheet(d, cam, z, rgb('#4f93ad'), 3, 2)
    for k in range(14):
        x = -2800 + k * 420 + 80 * math.sin(t * .9 + k)
        px, py = cam.P(x, GROUND_Y + 50 + (k % 3) * 70, z)
        d.polygon(rough([(px, py), (px + 46, py - 4), (px + 92, py)], k, 1.2, 6), fill=rgb('#a6d5e4'))


def L_hills_far(d, cam, t):
    z = 48
    for i in range(9):
        x = -1900 + i * 560 + 120 * (i % 2)
        world_poly(d, cam, z, ellipse_pts(x, GROUND_Y + 10, 240, 220 + 70 * (i % 3), 26, math.pi, 2 * math.pi), rgb('#8b9a72'), 80 + i, 14)
    ground_sheet(d, cam, z, rgb('#a19a63'), 4, 12)


def L_hills_near(d, cam, t):
    z = 26
    for i in range(8):
        x = -900 + i * 260
        world_poly(d, cam, z, ellipse_pts(x, GROUND_Y + 6, 210, 120 + 40 * ((i + 1) % 3), 24, math.pi, 2 * math.pi), rgb('#b09f56'), 90 + i, 8)
    ground_sheet(d, cam, z, rgb('#ab9148'), 5, 6)
    for x, h, ph in k25.PALMS_BACK[::2]:
        paper_palm(d, cam, x * 2.4, h * 1.3, ph, z, t, rgb('#6c5b40'), rgb('#6a8a55'), rgb('#5c7c4a'))


def L_palms(d, cam, t):
    z = 14
    ground_sheet(d, cam, z, rgb('#9c823c'), 6, 4)
    for x, h, ph in k25.PALMS_BACK:
        paper_palm(d, cam, x, h, ph, z, t, rgb('#57452c'), rgb('#4b7a3c'), rgb('#3e6a33'))


def grass_tuft(d, cam, x, z, h, t, p, cols):
    for k in range(4):
        sw = 2.5 * math.sin(t * 2 + p * 9 + k)
        bx = x + (k - 1.5) * 2.2
        world_poly(d, cam, z, [(bx - 1.1, GROUND_Y + 1), (bx + 1.1, GROUND_Y + 1), (bx + sw + (k - 1.5) * 2, GROUND_Y - h * (.7 + .1 * k))], cols[k % len(cols)], int(p * 77) + k, .3)


def L_grass_mid(d, cam, t):
    z = 8.5
    ground_sheet(d, cam, z, rgb('#937733'), 7, 3)
    for x, h, ph in k25.PALMS_MID:
        paper_palm(d, cam, x, h, ph, z, t, rgb('#4e3d26'), rgb('#41703a'), rgb('#355f2e'))
    for x, h, p in k25.GRASS_MID[::3]:
        px, _ = cam.P(x, GROUND_Y, z)
        if -40 < px < OW + 40:
            grass_tuft(d, cam, x, z, h, t, p, (rgb('#c4a24a'), rgb('#b08e3c')))


def L_subject(d, cam, t, contact):
    z = Z_SUBJ
    ground_sheet(d, cam, z, rgb('#86692f'), 8, 2.5)
    for X, r in k25.ROCKS:
        world_poly(d, cam, z, ellipse_pts(X, GROUND_Y + 1, r, r * .8, 18, math.pi, 2 * math.pi), rgb('#7d7563'), int(X), .8)
        world_poly(d, cam, z, ellipse_pts(X - r * .2, GROUND_Y - r * .35, r * .45, r * .25, 12), rgb('#958d78'), int(X) + 1, .3)
    tp = math.floor(t * 15) / 15  # puppet animated on twos
    x = k25.kx(tp) + k25.komodo_state(tp)[3]
    cd = ImageDraw.Draw(contact)
    a, b = cam.P(x - 64, GROUND_Y - 3, z), cam.P(x + 90, GROUND_Y + 8, z)
    cd.ellipse((a[0] + 30, a[1], b[0] + 40, b[1]), fill=120)


def L_front_grass(d, cam, t):
    z = 3.6
    if z - cam.cz < .35:
        return
    ground_sheet(d, cam, z + .01, rgb('#735a28'), 9, 1.5)
    for x, h, p in k25.GRASS_FRONT[::2]:
        px, _ = cam.P(x, GROUND_Y, z)
        if -60 < px < OW + 60:
            grass_tuft(d, cam, x, z, h, t, p, (rgb('#d1ae52'), rgb('#b9973f'), rgb('#e0bf62')))


def L_passby(d, cam, t, x, z, kind, size, seed):
    if kind == 'grass':
        for k in range(5):
            bx = x + (k - 2) * 5
            sw = 5 * math.sin(t * 2 + seed * 9 + k)
            world_poly(d, cam, z, [(bx - 2.2, GROUND_Y + 10), (bx + 2.2, GROUND_Y + 10), (bx + sw + (k - 2) * 4, GROUND_Y + 10 - size * (.8 + .1 * k))], (rgb('#40521f'), rgb('#33451a'), rgb('#4a5e26'))[k % 3], k + int(seed * 40), .3)
    else:
        hx, hy = x, GROUND_Y - 150
        for a in range(9):
            ang = math.pi * .2 + a * math.pi * .6 / 8 + .06 * math.sin(t * 1.8 + a + seed)
            L = size * (.8 + .2 * (a % 2))
            ex, ey = hx + L * math.cos(ang), hy + L * math.sin(ang)
            nxp, nyp = -math.sin(ang) * 3.4, math.cos(ang) * 3.4
            mx, my = (hx + ex) / 2, (hy + ey) / 2 - 5
            world_poly(d, cam, z, [(hx, hy), (mx + nxp, my + nyp), (ex, ey), (mx - nxp, my - nyp)], rgb('#3c6a34') if a % 2 else rgb('#2f5a2a'), a + int(seed * 60), .35)


# ---------------------------------------------------------------- compositing
def fast_blur(arr, r):
    """Gaussian-ish blur of an HxWxC float array by downsample -> blur -> upsample (r in output pixels)."""
    if r < 1:
        return arr
    f = 4 if r > 6 else 2
    ch = arr.shape[2]
    outs = []
    for c in range(ch):
        im = Image.fromarray(np.clip(arr[..., c], 0, 255).astype(np.uint8)).resize((OW // f, OH // f), Image.BILINEAR)
        im = im.filter(ImageFilter.GaussianBlur(r / f)).resize((OW, OH), Image.BILINEAR)
        outs.append(np.asarray(im, np.float32))
    return np.stack(outs, -1)


def paper_finish(lay, cam, z, t, shade_on=True, tex_shift=(0, 0)):
    """Fibre texture, lit cut edge, cloud shadow, slight depth fade. Returns float RGBA array."""
    a = np.asarray(lay, np.float32).copy()
    m = a[..., 3] > 0
    tex = np.roll(PAPER, tex_shift, (0, 1))
    a[..., :3] *= tex[..., None]
    up = np.zeros_like(m); up[3:, 3:] = m[:-3, :-3]
    edge = m & ~up  # top-left cut edge catches the light
    a[..., :3][edge] = a[..., :3][edge] * .55 + np.array([255, 246, 226], np.float32) * .45
    if shade_on:
        X = cam.cx + (np.arange(OW, dtype=np.float32) / U - k25.W / 2) / k25.Cam.s(cam, z)
        light = .8 + .2 * k25.cloud_shadow(X, t)
        a[..., :3] *= light[None, :, None]
    dpt = z - cam.cz
    h = .55 * (1 - math.exp(-max(0., dpt - 4) / 60))  # gentle paper-diorama haze
    a[..., :3] = a[..., :3] * (1 - h) + np.array([226, 222, 204], np.float32) * h
    return a


def comp(canvas, a, cam, z, shadow=True):
    """Drop shadow of this sheet on the canvas behind it, then DOF blur, then over-composite."""
    dpt = z - cam.cz
    df = Z_SUBJ - cam.cz
    coc = min(22., 7. * abs(1 - df / dpt))  # output pixels
    if shadow:
        al = a[..., 3:4]
        off = (int(10 + 10 / max(.4, dpt)), int(14 + 14 / max(.4, dpt)))
        shd = np.zeros_like(al); shd[off[1]:, off[0]:] = al[:-off[1], :-off[0]]
        shd = fast_blur(shd, 14 + coc)[..., 0:1] / 255
        canvas[..., :3] *= 1 - .38 * shd
    if coc >= 1:
        pre = a.copy(); pre[..., :3] *= a[..., 3:4] / 255
        pre = fast_blur(pre, coc)
        al = pre[..., 3:4] / 255
        canvas[..., :3] = canvas[..., :3] * (1 - al) + pre[..., :3]
    else:
        al = a[..., 3:4] / 255
        canvas[..., :3] = canvas[..., :3] * (1 - al) + a[..., :3] * al
    return canvas


def new_layer():
    im = Image.new('RGBA', (OW, OH)); return im, ImageDraw.Draw(im)


def render(t):
    cam = Cam(t)
    im, d = new_layer(); L_sky(d, cam, t)
    canvas = paper_finish(im, cam, 1e4, t, shade_on=False)[..., :3].copy()
    canvas = np.concatenate([canvas, np.full((OH, OW, 1), 255, np.float32)], -1)
    im, d = new_layer(); L_clouds(d, cam, t)
    canvas = comp(canvas, paper_finish(im, cam, 400, t, False, (0, int(-cam.cx * .5) % OW)), cam, 400)
    for z, painter in ((140, L_islands), (90, L_sea), (48, L_hills_far), (26, L_hills_near), (14, L_palms), (8.5, L_grass_mid)):
        im, d = new_layer(); painter(d, cam, t)
        shift = int(-cam.cx * cam.s(z)) % OW
        canvas = comp(canvas, paper_finish(im, cam, z, t, z < 60, (0, shift)), cam, z)
    # subject sheet: ground + rocks, contact shadow, then the puppet with per-piece shadows
    im, d = new_layer(); contact = Image.new('L', (OW, OH), 0)
    L_subject(d, cam, t, contact)
    shift = int(-cam.cx * cam.s(Z_SUBJ)) % OW
    a = paper_finish(im, cam, Z_SUBJ, t, True, (0, shift))
    cs = np.asarray(contact.filter(ImageFilter.GaussianBlur(14)), np.float32)[..., None] / 255
    canvas = comp(canvas, a, cam, Z_SUBJ, shadow=False)
    canvas[..., :3] *= 1 - .42 * cs  # contact shadow on the ground sheet
    # the puppet: separate sheet, its pieces shadow each other
    pim, pd = new_layer(); psh = Image.new('L', (OW, OH), 0)
    tp = math.floor(t * 15) / 15
    walk, mouth, tongue, lunge = k25.komodo_state(tp)
    x = k25.kx(tp) + lunge
    gx, gy = cam.P(x, GROUND_Y + 2, Z_SUBJ)
    komodo_puppet(pd, ImageDraw.Draw(psh), tp, gx, gy, cam.s(Z_SUBJ) * 1.7, walk, mouth, tongue)
    pa = paper_finish(pim, cam, Z_SUBJ, t, True, (int(gy) % OH, int(gx) % OW))
    ps = np.asarray(psh.filter(ImageFilter.GaussianBlur(3)), np.float32)[..., None] / 255
    pa[..., :3] *= 1 - .45 * ps  # piece-on-piece shadows (only where a piece lies under another)
    canvas = comp(canvas, pa, cam, Z_SUBJ, shadow=True)
    # bite: paper confetti dust puff
    if 3.8 < t < 4.4:
        u = (t - 3.8) / .6
        hx, hy = cam.P(k25.kx(t) + 1.7 * 82, GROUND_Y - 6, Z_SUBJ)
        dm, dd = new_layer()
        for k in range(12):
            ang = k * .52; r = (10 + 120 * u) * cam.s(Z_SUBJ) / U
            px, py = hx + r * math.cos(ang), hy + r * math.sin(ang) * .45 - 40 * u
            q = 10 * (1 - u) + 3
            dd.polygon(rough([(px - q, py), (px, py - q * .7), (px + q, py), (px, py + q * .7)], k, 1, 4), fill=(226, 206, 150, int(255 * (1 - u))))
        canvas = comp(canvas, paper_finish(dm, cam, Z_SUBJ, t, False), cam, Z_SUBJ, shadow=False)
    im, d = new_layer(); L_front_grass(d, cam, t)
    if 3.6 - cam.cz > .35:
        canvas = comp(canvas, paper_finish(im, cam, 3.6, t, True, (0, int(-cam.cx * cam.s(3.6)) % OW)), cam, 3.6)
    for x, z, kind, size, seed in sorted(k25.PASSBY, key=lambda e: -e[1]):
        dz = z - cam.cz
        if dz < .3 or dz > 6:
            continue
        im, d = new_layer(); L_passby(d, cam, t, x, z, kind, size, seed)
        a = paper_finish(im, cam, z, t, True, (0, int(-cam.cx * cam.s(z)) % OW))
        if dz < .7:
            a[..., 3] *= (dz - .3) / .4
        canvas = comp(canvas, a, cam, z)
    c = canvas[..., :3]
    if 3.78 < t < 3.98:
        c += 40 * (1 - (t - 3.78) / .2)
    yy, xx = np.mgrid[0:OH, 0:OW].astype(np.float32)
    v = ((xx - OW / 2) / (OW * .65)) ** 2 + ((yy - OH * .48) / (OH * .65)) ** 2
    c *= (1 - .3 * np.clip(v - .3, 0, 1))[..., None]
    return Image.fromarray(np.clip(c, 0, 255).astype(np.uint8))


def hud(im):
    d = ImageDraw.Draw(im)
    d.rectangle((20, 24, 470, 58), fill=(18, 26, 32), outline=(64, 132, 150), width=2)
    d.text((32, 28), 'TES GAYA: PAPER-CUT 2.5D', font=ImageFont.truetype(MONO, 22), fill=(176, 232, 236))
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True); ap.add_argument('--preview'); ap.add_argument('--frames', type=int, default=int(k25.DURATION * FPS))
    args = ap.parse_args()
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    wav = out.with_suffix('.sfx.wav'); k25.sfx(args.frames / FPS, wav)
    enc = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{OW}x{OH}', '-r', str(FPS), '-i', '-',
                            '-i', str(wav), '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-profile:v', 'high', '-preset', 'slow', '-crf', '17',
                            '-pix_fmt', 'yuv420p', '-r', str(FPS), '-c:a', 'aac', '-b:a', '192k', '-ar', str(k25.SR), '-shortest', '-movflags', '+faststart', str(out)],
                           stdin=subprocess.PIPE)
    picks, t0 = [], time.time()
    pick_at = {0, 36, 66, 98, 114, 140}
    for i in range(args.frames):
        big = hud(render(i / FPS))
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
