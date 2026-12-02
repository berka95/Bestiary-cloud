"""BESTIARY style test: 3D voxel Komodo dragon (EP24 scene), ~5 s, rendered headless with Blender (bpy) Cycles.

Everything is procedural: the komodo, savanna, palms, sea and dust are built from voxel cubes in code.
Frames render at 540x960 and are upscaled 2x nearest-neighbour by encode.sh so the look stays chunky/retro.

Usage:  python komodo_voxel.py --out frames [--start 0 --end 149] [--scale 1.0] [--samples 24]
"""
import argparse, math, random, time
from pathlib import Path

import bpy
import addon_utils
from mathutils import Vector, Euler

FPS = 30
DURATION = 5.0
W, H = 540, 960

# ---------------------------------------------------------------- palette (sRGB, chunky/retro, EP24 colours)
PAL = {
    'skin': '#6b6250', 'skin_d': '#4b4436', 'skin_l': '#8a7f62', 'belly': '#9a8d6a', 'speck': '#3c372c',
    'speck_l': '#a39674', 'eye': '#e8a63a', 'pupil': '#1a1610', 'mouth': '#b8505c', 'mouth_d': '#8c3442',
    'tooth': '#f2ead2', 'claw': '#2a241c', 'tongue': '#e8c23a', 'tongue_d': '#c49a22',
    'soil': '#7a6230', 'soil_d': '#6a5428', 'grass1': '#a88a3c', 'grass2': '#8c7230', 'grass3': '#c2a24c',
    'grass4': '#b89a44', 'trunk': '#4a3b26', 'leaf': '#3f6b33', 'leaf_l': '#5a8a3e',
    'hill_n': '#9a8c4c', 'hill_f': '#7d8d6a', 'hill_ff': '#a3bcc4', 'sea': '#3f86a8', 'sea_l': '#9fd3e6',
    'sand': '#d8c48a', 'rock': '#6e6656', 'rock_d': '#57503f',
}


def srgb_to_lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def col(name_or_hex):
    h = PAL.get(name_or_hex, name_or_hex).lstrip('#')
    return tuple(srgb_to_lin(int(h[i:i + 2], 16)) for i in (0, 2, 4)) + (1.0,)


def hsh(*a):
    """Deterministic integer hash -> [0, 1)."""
    h = 2166136261
    for v in a:
        h = ((h ^ (int(v) & 0xffffffff)) * 16777619) & 0xffffffff
    h ^= h >> 13; h = (h * 1274126177) & 0xffffffff; h ^= h >> 16
    return h / 4294967296.0


# ---------------------------------------------------------------- voxel mesh builder
FACES = [
    ((1, 0, 0), [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)]),
    ((-1, 0, 0), [(0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)]),
    ((0, 1, 0), [(0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0)]),
    ((0, -1, 0), [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)]),
    ((0, 0, 1), [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]),
    ((0, 0, -1), [(0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)]),
]
MATS = {}


def material(name, emission=0.0, rough=0.82):
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes['Principled BSDF']
    attr = nt.nodes.new('ShaderNodeAttribute'); attr.attribute_name = 'Col'
    nt.links.new(attr.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = rough
    for key in ('Specular IOR Level', 'Specular'):
        if key in bsdf.inputs:
            bsdf.inputs[key].default_value = 0.25
    if emission:
        nt.links.new(attr.outputs['Color'], bsdf.inputs['Emission Color'])
        bsdf.inputs['Emission Strength'].default_value = emission
    MATS[name] = m
    return m


def vox_object(name, vox, size=1.0, parent=None, loc=(0, 0, 0), mat='vox', emission=0.0, rough=0.82):
    """vox: {(i, j, k): rgba_linear}. Voxel (i,j,k) spans [i,i+1]*size in local space. Only exposed faces are built."""
    verts, faces, cols = [], [], []
    for (i, j, k), c in vox.items():
        for (dx, dy, dz), quad in FACES:
            if (i + dx, j + dy, k + dz) in vox:
                continue
            base = len(verts)
            for (qx, qy, qz) in quad:
                verts.append(((i + qx) * size, (j + qy) * size, (k + qz) * size))
            faces.append((base, base + 1, base + 2, base + 3))
            cols.extend([c] * 4)
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    attr = me.color_attributes.new('Col', 'FLOAT_COLOR', 'CORNER')
    flat = [v for c in cols for v in c]
    attr.data.foreach_set('color', flat)
    me.materials.append(material(mat, emission, rough))
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    ob.parent = parent
    ob.location = loc
    return ob


def pivot(name, parent=None, loc=(0, 0, 0)):
    e = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(e)
    e.parent = parent
    e.location = loc
    e.rotation_mode = 'XYZ'
    return e


# ---------------------------------------------------------------- komodo voxel parts
def skin_color(x, y, z, top, belly_z, seed):
    r = hsh(x, y, z, seed)
    if z <= belly_z:
        return col('belly') if r > .25 else col('skin_l')
    base = 'skin_d' if z >= top - 1 else 'skin'
    if r < .10:
        return col('speck')
    if r < .18:
        return col('speck_l')
    if r < .40:
        return col('skin_l' if base == 'skin' else 'skin')
    return col(base)


def ellipsoid_section(vox, x, w, zc, hz, seed, belly_frac=.25):
    top = zc + hz
    belly_z = zc - hz * (1 - belly_frac * 2)
    for y in range(-int(w) - 1, int(w) + 2):
        for z in range(int(zc - hz) - 1, int(zc + hz) + 2):
            yy, zz = y + .5, z + .5
            if (yy / w) ** 2 + ((zz - zc) / hz) ** 2 <= 1.0:
                vox[(x, y, z)] = skin_color(x, y, z, top, belly_z, seed)


def build_komodo():
    root = pivot('komodo_root')
    parts = {'root': root}
    # body: two halves around the mid pivot so the spine can undulate
    for half, xs in (('front', range(0, 12)), ('rear', range(-12, 0))):
        v = {}
        for x in xs:
            a = max(0., 1 - ((x + .5) / 13.5) ** 2)
            w = 2.6 + 3.2 * a
            ellipsoid_section(v, x, w, .4, 2.6 + 2.3 * a, 11 if half == 'front' else 12)
        p = pivot(f'body_{half}', root)
        vox_object(f'body_{half}_mesh', v, parent=p)
        parts[half] = p
    # neck (child of front body)
    v = {}
    for x in range(0, 7):
        u = x / 6
        ellipsoid_section(v, x, 3.2 - .5 * u, .9 + .5 * u, 3.0 - .5 * u, 13)
    neck = pivot('neck', parts['front'], (11.5, 0, 0)); vox_object('neck_mesh', v, parent=neck)
    parts['neck'] = neck
    # head: skull + upper jaw (local x from 0 forward, mouth line at z = 0)
    head = pivot('head', neck, (6.5, 0, -.5)); parts['head'] = head
    v = {}
    for x in range(0, 15):
        u = x / 14
        wu = 3.4 - 1.7 * u
        top = 3.6 - 2.3 * max(0., (x - 4) / 10)
        for y in range(-4, 4):
            yy = y + .5
            if abs(yy) > wu:
                continue
            edge = abs(yy) > wu - 1
            for z in range(0, int(round(top + .2 - .6 * (abs(yy) / wu) ** 2)) + 1):
                if z == 0 and not edge and x <= 12:
                    c = col('mouth') if hsh(x, y) > .3 else col('mouth_d')
                else:
                    c = skin_color(x, y, z, top, -1, 21)
                v[(x, y, z)] = c
        # serrated teeth hanging off the upper jaw (outer row, every other voxel)
        if 2 <= x <= 13 and x % 2 == 0:
            for y in (-int(wu + .5), int(wu + .5) - 1):
                v[(x, y, -1)] = col('tooth')
    for s in (-1, 1):  # eyes + brow ridge
        y = 2 if s > 0 else -3
        v[(4, y, 2)] = col('eye'); v[(5, y, 2)] = col('pupil')
        v[(4, y, 3)] = col('skin_d'); v[(5, y, 3)] = col('skin_d'); v[(3, y, 3)] = col('skin_d')
        ny = 0 if s > 0 else -1
        v[(13, ny, 1)] = col('pupil')  # nostrils
    vox_object('head_mesh', v, parent=head)
    # lower jaw: hinged at the back of the mouth
    jaw = pivot('jaw', head, (1, 0, 0)); parts['jaw'] = jaw
    v = {}
    for x in range(0, 13):
        u = x / 12
        wl = 2.8 - 1.5 * u
        depth = 2.6 - 1.4 * u
        for y in range(-3, 3):
            yy = y + .5
            if abs(yy) > wl:
                continue
            for z in range(-int(round(depth)), 0):
                if z == -1 and abs(yy) < wl - 1:
                    c = col('mouth') if hsh(x, y, 5) > .3 else col('mouth_d')
                elif z == -int(round(depth)):
                    c = col('belly')
                else:
                    c = skin_color(x, y, z, 0, -10, 31)
                v[(x, y, z)] = c
            if 2 <= x <= 11 and x % 2 == 1 and abs(yy) > wl - 1:
                v[(x, y, 0)] = col('tooth')  # lower teeth poke up when the mouth opens
    vox_object('jaw_mesh', v, parent=jaw)
    # forked yellow tongue: scale.x 0 hides it inside the mouth, 1 = fully out
    tongue = pivot('tongue', head, (10, 0, .2)); parts['tongue'] = tongue
    v = {}
    for x in range(0, 13):
        v[(x, -1, 0)] = col('tongue') if x % 3 else col('tongue_d')
    for x in range(13, 18):
        off = 1 + (x - 13) // 2
        v[(x, -1 - off, 0)] = col('tongue'); v[(x, -1 + off, 0)] = col('tongue')
    vox_object('tongue_mesh', v, parent=tongue, loc=(0, .5, -.5))
    # tail: chain of tapering segments, each pivoting at its front end
    prev, x0 = parts['rear'], -11.5
    parts['tail'] = []
    for i in range(7):
        v = {}
        for x in range(-5, 0):
            u = (i * 5 + (-x)) / 35
            r = 3.6 * (1 - u) + .7
            ellipsoid_section(v, x, r, .3 - 1.2 * u, r * .95, 40 + i)
            # dorsal ridge
            v.setdefault((x, -1, int(.3 - 1.2 * u + r * .95)), col('skin_d'))
        seg = pivot(f'tail{i}', prev, (x0, 0, 0) if i == 0 else (-5, 0, -0.1))
        vox_object(f'tail{i}_mesh', v, parent=seg)
        parts['tail'].append(seg)
        prev = seg
    # legs: sprawled; built for the left side (+y) and mirrored for the right
    parts['legs'] = {}
    for key, body, lx in (('FL', 'front', 6.5), ('FR', 'front', 6.5), ('RL', 'rear', -7.5), ('RR', 'rear', -7.5)):
        s = 1 if key[1] == 'L' else -1
        v = {}
        for i in range(0, 5):  # upper limb, outward and slightly down
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    if abs(dx) + abs(dz) < 2 or i < 2:
                        v[(dx, s * i if s > 0 else -i - 1, dz - (i // 3))] = skin_color(dx, i, dz, 1, -9, 51)
        for i in range(0, 6):  # forearm down to the ground
            for dx in (-1, 0, 1):
                for dy in (0, 1):
                    yy = (5 + dy) if s > 0 else (-6 - dy)
                    v[(dx, yy, -2 - i)] = skin_color(dx, dy, i, 9, -9, 52)
        for dx in range(-2, 4):  # foot + dark claws
            for dy in (-1, 0, 1, 2):
                yy = (5 + dy) if s > 0 else (-6 - dy)
                v[(dx, yy, -8)] = col('claw') if dx == 3 and dy % 2 == 0 else skin_color(dx, dy, 8, 9, -9, 53)
        p = pivot(f'leg{key}', parts[body], (lx, s * 3.5, -.5))
        vox_object(f'leg{key}_mesh', v, parent=p)
        parts['legs'][key] = p
    return parts


# ---------------------------------------------------------------- environment
def build_ground(rng):
    """Near savanna: 1-voxel grid with gentle height noise, dry soil and grass carpet."""
    v = {}
    for x in range(-110, 110):
        for y in range(-60, 90):
            n = math.sin(x * .07) * math.cos(y * .09) + .6 * math.sin((x + y) * .13)
            hgt = 0 if n < .55 else 1
            cl = hsh(x // 3, y // 3, 1)
            c = col('soil') if cl > .3 else col('soil_d')
            if hsh(x // 2, y // 2, 2) > .62:
                c = col('grass2') if hsh(x, y, 5) > .4 else col('grass1')
            elif hsh(x, y, 6) > .93:
                c = col('grass4')
            for z in range(-2, hgt):
                v[(x, y, z)] = c
    vox_object('ground', v, loc=(0, 0, -8))
    # far ground (coarse 4-unit voxels) out to the shore
    v = {}
    for x in range(-90, 90):
        for y in range(22, 60):
            hgt = 0 if hsh(x, y, 3) > .2 else 1
            c = col('grass2') if hsh(x, y, 4) > .5 else col('soil')
            if y > 56:
                c = col('sand')
            for z in range(-1, hgt):
                v[(x, y, z)] = c
    vox_object('ground_far', v, size=4, loc=(0, 0, -10))
    # sea strait + glints
    v = {}
    for x in range(-60, 60):
        for y in range(40, 70):
            v[(x, y, 0)] = col('sea') if hsh(x, y, 9) > .08 else col('sea_l')
    vox_object('sea', v, size=6, loc=(0, 0, -11.5), rough=.35)
    # hills: near savanna hills and far bluish islands (atmospheric tint)
    hills = [((-180, 260), 90, 46, 'hill_n', 5), ((60, 300), 120, 60, 'hill_n', 5), ((260, 250), 80, 38, 'hill_n', 5),
             ((-120, 520), 160, 110, 'hill_ff', 10), ((200, 560), 190, 130, 'hill_ff', 10), ((-380, 480), 140, 90, 'hill_ff', 10),
             ((440, 470), 150, 80, 'hill_ff', 10)]
    for n, ((cx, cy), rad, ht, cname, s) in enumerate(hills):
        v = {}
        R = int(rad / s)
        for i in range(-R, R + 1):
            for j in range(-R // 2, R // 2 + 1):
                d = math.hypot(i / R, j / (R / 2))
                if d > 1:
                    continue
                top = int((ht / s) * (1 - d * d) ** .8)
                for k in range(0, top + 1):
                    c = col(cname)
                    if cname == 'hill_n' and hsh(i, j, k, n) > .7:
                        c = col('grass2')
                    if cname == 'hill_ff' and k == top and hsh(i, j, n) > .75:
                        c = col('#b4c8c8')
                    v[(i, j, k)] = c
        vox_object(f'hill{n}', v, size=s, loc=(cx, cy, -14))


def build_palm(name, loc, height, rng):
    base = pivot(name, None, loc)
    v = {}
    lean = rng.uniform(-.08, .08)
    for z in range(0, height):
        xo = int(round(lean * z))
        for dx in (0, 1):
            for dy in (0, 1):
                v[(xo + dx, dy, z)] = col('trunk') if (z + dx) % 4 else col('skin_d')
    vox_object(name + '_trunk', v, parent=base)
    crown = pivot(name + '_crown', base, (lean * height + 1, 1, height))
    v = {}
    for a in range(14):  # lontar fan
        ang = a / 14 * 2 * math.pi
        for r in range(1, 10):
            droop = -int((r / 9) ** 2 * 4)
            x, y = int(round(math.cos(ang) * r)), int(round(math.sin(ang) * r))
            v[(x, y, droop + (1 if r < 4 else 0))] = col('leaf_l') if (r + a) % 3 == 0 else col('leaf')
    vox_object(name + '_leaves', v, parent=crown)
    return crown


def build_grass(rng):
    tufts = []
    for n in range(260):
        x, y = rng.uniform(-100, 100), rng.uniform(-22, 85)
        if (y < 14 and -70 < x < 45) or (y < -10 and -70 < x < 80):  # keep the komodo's path and the lens clear
            continue
        p = pivot(f'tuft{n}', None, (x, y, -8 + 0))
        v = {}
        for b in range(rng.randint(4, 8)):
            ang = rng.uniform(0, 6.28); lean = rng.uniform(.3, .7)
            hgt = rng.randint(2, 6)
            for z in range(hgt):
                bx, by = int(round(math.cos(ang) * lean * z)), int(round(math.sin(ang) * lean * z))
                v[(bx, by, z)] = col('grass2' if z < 2 else ('grass3' if z >= hgt - 2 else 'grass1'))
        vox_object(f'tuft{n}_mesh', v, parent=p, loc=(-.5, -.5, 0))
        tufts.append((p, rng.uniform(0, 6.28)))
    return tufts


def build_rocks(rng):
    for n, (x, y, s) in enumerate([(-55, 30, 5), (38, 46, 4), (70, 12, 3), (-20, 70, 6), (95, 60, 5)]):
        v = {}
        for i in range(-s, s + 1):
            for j in range(-s, s + 1):
                for k in range(0, s + 1):
                    if (i / s) ** 2 + (j / s) ** 2 + (k / (s * .8)) ** 2 <= 1:
                        v[(i, j, k)] = col('rock') if hsh(i, j, k, n) > .3 else col('rock_d')
        vox_object(f'rock{n}', v, loc=(x, y, -8))


def build_dust(rng):
    motes = []
    for n in range(34):
        v = {(0, 0, 0): col('#fff3c4')}
        ob = vox_object(f'dust{n}', v, size=.3, emission=.5, mat='dust')
        motes.append((ob, rng.uniform(-60, 60), rng.uniform(-8, 45), rng.uniform(-6, 14), rng.uniform(0, 6.28)))
    return motes


def setup_world_and_lights():
    sc = bpy.context.scene
    world = bpy.data.worlds.new('sky'); sc.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes['Background']
    tc = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    nt.links.new(tc.outputs['Generated'], sep.inputs[0])
    nt.links.new(sep.outputs['Z'], ramp.inputs['Fac'])
    cr = ramp.color_ramp
    cr.interpolation = 'CONSTANT'  # banded retro sky
    stops = [(0.0, '#f3d09a'), (0.025, '#f0d8b0'), (0.05, '#dcd4c2'), (0.085, '#b8ccd6'), (0.13, '#9cc0de'), (0.19, '#84b0dc'), (0.27, '#6e9fd4')]
    cr.elements[0].position, cr.elements[0].color = stops[0][0], col(stops[0][1])
    cr.elements[1].position, cr.elements[1].color = stops[1][0], col(stops[1][1])
    for p, c in stops[2:]:
        e = cr.elements.new(p); e.color = col(c)
    nt.links.new(ramp.outputs['Color'], bg.inputs['Color'])
    bg.inputs['Strength'].default_value = 1.0
    sun_d = bpy.data.lights.new('sun', 'SUN')
    sun_d.energy = 4.2
    sun_d.color = (1.0, .82, .6)
    sun_d.angle = math.radians(1.5)
    sun = bpy.data.objects.new('sun', sun_d); sc.collection.objects.link(sun)
    sun.rotation_euler = Euler((math.radians(52), 0, math.radians(-150)))
    fill_d = bpy.data.lights.new('fill', 'SUN')
    fill_d.energy = .6; fill_d.color = (.55, .7, 1.0); fill_d.angle = math.radians(20)
    fill = bpy.data.objects.new('fill', fill_d); sc.collection.objects.link(fill)
    fill.rotation_euler = Euler((math.radians(60), 0, math.radians(40)))


# ---------------------------------------------------------------- animation
def smooth(x):
    x = max(0., min(1., x)); return x * x * (3 - 2 * x)


def win(t, a, b, fa=.12, fb=.12):
    return smooth((t - a) / fa) * (1 - smooth((t - b) / fb))


def lerp(a, b, k):
    return a + (b - a) * k


def precompute_motion():
    """Integrate walk speed -> root position/phase so feet and body stay coherent."""
    dt = 1 / FPS
    x, y, phase = -34.0, 2.0, 0.0
    states = []
    n = int(DURATION * FPS)
    for f in range(n):
        t = f / FPS
        speed = 19 * (1 - smooth((t - 1.6) / .9))  # voxels/s, walks then settles
        yaw = -math.radians(38) * smooth((t - .9) / 2.2)  # turns toward the camera
        x += math.cos(yaw) * speed * dt
        y += math.sin(yaw) * speed * dt
        phase += 2 * math.pi * 1.55 * (speed / 19) * dt
        lunge = 7 * smooth((t - 3.62) / .2) - 2.0 * smooth((t - 4.0) / .7) - 2.2 * smooth((t - 3.2) / .35) * (1 - smooth((t - 3.62) / .15))
        states.append(dict(t=t, x=x + math.cos(yaw) * lunge, y=y + math.sin(yaw) * lunge, yaw=yaw, speed=speed / 19, phase=phase))
    return states


def pose(parts, st):
    t, walk, ph = st['t'], st['speed'], st['phase']
    r = parts['root']
    breathe = .25 * math.sin(t * 2.4)
    r.location = (st['x'], st['y'], breathe * .3)
    r.rotation_euler = (0, 0, st['yaw'])
    und = .16 * math.sin(ph) * walk
    parts['front'].rotation_euler = (math.radians(2 * math.sin(ph * 2) * walk), 0, und)
    parts['rear'].rotation_euler = (0, 0, -und)
    # head choreography: look, raise for tongue flicks, pull back, lunge-bite, shake
    flick_head = win(t, 2.1, 3.15, .3, .2)
    pull = win(t, 3.15, 3.66, .18, .06)
    bite = win(t, 3.62, 4.2, .06, .35)
    pitch = -.10 * flick_head - .32 * pull + .10 * bite + .03 * math.sin(t * 3)
    shake = math.radians(7) * math.sin((t - 3.85) * 26) * math.exp(-max(0., t - 3.85) * 4) * (t > 3.85)
    parts['neck'].rotation_euler = (0, pitch * .5, -und * 1.2 + math.radians(8) * win(t, .4, 1.8, .4, .5) + shake)
    parts['head'].rotation_euler = (0, pitch * .7, math.radians(-6) * flick_head + shake * .6)
    # jaw: opens wide on the pull-back, snaps shut at 3.82 s, small chew afterwards
    jaw_open = math.radians(42) * smooth((t - 3.2) / .38) * (1 - smooth((t - 3.70) / .10))
    jaw_open += math.radians(10) * win(t, 4.35, 4.7, .1, .15)
    parts['jaw'].rotation_euler = (0, jaw_open, 0)
    # tongue: two quick flicks while scenting, one more at the end
    ext = 0.
    for a, b, reach in ((2.30, 2.62, 1.0), (2.70, 3.02, 1.0), (4.42, 4.74, .55)):
        if a <= t <= b:
            u = (t - a) / (b - a)
            ext = max(ext, reach * math.sin(u * math.pi) ** .6)
    tg = parts['tongue']
    tg.scale = (max(ext, .001), 1, 1)
    tg.rotation_euler = (math.radians(14) * math.sin(t * 40) * ext, math.radians(-12 + 6 * math.sin(t * 31)) * min(1., ext * 2), math.radians(6) * math.sin(t * 23) * ext)
    # tail: travelling wave, stronger while walking, whip on the bite
    whip = math.radians(18) * math.sin((t - 3.7) * 9) * math.exp(-max(0., t - 3.7) * 2.5) * (t > 3.7)
    for i, seg in enumerate(parts['tail']):
        a = (.05 + .14 * walk) * math.sin(ph - i * .7) + .04 * math.sin(t * 1.7 - i * .5)
        seg.rotation_euler = (0, math.radians(1.5), -a * (1 + i * .15) + whip * (i == 0) * .5)
    # legs: diagonal pairs (FL+RR, FR+RL); brace on the bite
    brace = win(t, 3.5, 4.4, .1, .4)
    for key, off in (('FL', 0), ('RR', 0), ('FR', math.pi), ('RL', math.pi)):
        s = 1 if key[1] == 'L' else -1
        swing = math.radians(28) * math.sin(ph + off) * walk
        lift = math.radians(18) * max(0., math.cos(ph + off)) * walk
        if key[0] == 'F':
            swing += math.radians(10) * brace
        parts['legs'][key].rotation_euler = (s * lift, 0, -swing * s * 0 + swing)


def head_world(parts):
    bpy.context.view_layer.update()
    return parts['head'].matrix_world @ Vector((7, 0, 1))


CAM_KEYS = [  # t, azimuth (deg, around target), distance, height, target blend toward head
    (0.0, -62, 60, 7, .45),
    (1.6, -68, 56, 7.5, .5),
    (2.4, -70, 44, 7, .8),
    (3.15, -64, 40, 8, .9),
    (3.62, -52, 30, 6.5, 1.0),
    (3.9, -50, 27, 6.0, 1.0),
    (5.0, -42, 31, 7.0, 1.0),
]


def cam_at(t):
    for (t0, *a), (t1, *b) in zip(CAM_KEYS, CAM_KEYS[1:]):
        if t0 <= t <= t1:
            k = smooth((t - t0) / (t1 - t0))
            return [lerp(p, q, k) for p, q in zip(a, b)]
    return CAM_KEYS[-1][1:]


def place_camera(cam, target_empty, parts, st, prev):
    t = st['t']
    az, dist, hgt, blend = cam_at(t)
    body = parts['root'].matrix_world.translation
    head = head_world(parts)
    tgt = body.lerp(head, blend) + Vector((0, 0, 1.5))
    if prev is not None:  # critically damped follow so the camera feels hand-operated, not glued
        tgt = prev.lerp(tgt, .35)
    a = math.radians(az)
    pos = tgt + Vector((math.cos(a) * dist, math.sin(a) * dist, hgt))
    kick = math.exp(-max(0., t - 3.82) * 6) * (t > 3.82)
    pos += Vector((math.sin(t * 61) * .9, math.cos(t * 53) * .6, math.sin(t * 47) * .7)) * kick
    cam.location = pos
    target_empty.location = tgt
    return tgt


def animate_env(tufts, crowns, motes, t):
    for ob, ph in tufts:
        ob.rotation_euler = (math.radians(5) * math.sin(t * 2.2 + ph), math.radians(7) * math.sin(t * 1.8 + ph + ob.location.x * .05), 0)
    for i, c in enumerate(crowns):
        c.rotation_euler = (math.radians(3) * math.sin(t * 1.1 + i), math.radians(4) * math.sin(t * 1.3 + i * 2), math.radians(3) * math.sin(t * .7 + i))
    for ob, x, y, z, ph in motes:
        ob.location = ((x + 4 * t + 3 * math.sin(t * .9 + ph)) % 120 - 60, y + 2 * math.cos(t * .7 + ph), z + 1.5 * math.sin(t * 1.3 + ph))


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='frames')
    ap.add_argument('--start', type=int, default=0)
    ap.add_argument('--end', type=int, default=int(DURATION * FPS) - 1)
    ap.add_argument('--step', type=int, default=1)
    ap.add_argument('--scale', type=float, default=1.0)
    ap.add_argument('--samples', type=int, default=24)
    args = ap.parse_args()

    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon_utils.enable('cycles')
    rng = random.Random(2424)
    t0 = time.time()
    parts = build_komodo()
    build_ground(rng)
    build_rocks(rng)
    tufts = build_grass(rng)
    crowns = [build_palm(f'palm{i}', (x, y, -8), h, rng) for i, (x, y, h) in enumerate(
        [(-70, 40, 30), (-30, 62, 36), (20, 52, 28), (62, 70, 34), (100, 38, 26), (-110, 75, 32), (140, 80, 30), (-10, 110, 40), (80, 120, 38)])]
    motes = build_dust(rng)
    setup_world_and_lights()

    sc = bpy.context.scene
    cam_d = bpy.data.cameras.new('cam'); cam_d.lens = 28; cam_d.sensor_fit = 'VERTICAL'; cam_d.sensor_height = 36
    cam_d.clip_end = 3000
    cam = bpy.data.objects.new('cam', cam_d); sc.collection.objects.link(cam); sc.camera = cam
    tgt = pivot('cam_target')
    con = cam.constraints.new('TRACK_TO'); con.target = tgt; con.track_axis = 'TRACK_NEGATIVE_Z'; con.up_axis = 'UP_Y'

    r = sc.render
    r.engine = 'CYCLES'
    r.resolution_x, r.resolution_y = W, H
    r.resolution_percentage = int(100 * args.scale)
    r.fps = FPS
    r.film_transparent = False
    r.use_persistent_data = True
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGB'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = args.samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 3
    sc.cycles.diffuse_bounces = 2
    sc.cycles.glossy_bounces = 1
    sc.cycles.transmission_bounces = 0
    sc.cycles.transparent_max_bounces = 0
    sc.cycles.use_auto_tile = False
    sc.cycles.seed = 7
    try:
        sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        pass
    sc.view_settings.view_transform = 'Standard'
    sc.view_settings.look = 'None'
    sc.view_settings.exposure = 0.15
    print(f'scene built in {time.time() - t0:.1f}s', flush=True)

    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    states = precompute_motion()
    prev = None
    timings = []
    for f, st in enumerate(states):
        pose(parts, st)
        animate_env(tufts, crowns, motes, st['t'])
        prev = place_camera(cam, tgt, parts, st, prev)
        if f < args.start or f > args.end or (f - args.start) % args.step:
            continue
        sc.frame_set(f)
        r.filepath = str((out / f'f{f:04d}.png').resolve())
        ft = time.time()
        bpy.ops.render.render(write_still=True)
        timings.append(time.time() - ft)
        print(f'frame {f} t={st["t"]:.2f}s rendered in {timings[-1]:.2f}s', flush=True)
    if timings:
        print(f'RENDER_STATS frames={len(timings)} total={sum(timings):.1f}s avg={sum(timings) / len(timings):.2f}s/frame', flush=True)


if __name__ == '__main__':
    main()
