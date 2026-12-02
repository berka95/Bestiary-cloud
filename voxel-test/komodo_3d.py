"""BESTIARY style test #2: smooth 3D Komodo dragon (no voxels, no pixel/16-bit look), same EP24 scene and motion as komodo_voxel.py.

Body parts are organic metaball shapes converted to smooth meshes, with procedural scale skin. Habitat: hair-grass savanna,
lontar palms, hazy hills, sea and a physical sky. Rendered with Blender (bpy) Cycles on CPU.

Usage: python komodo_3d.py --out frames [--start 0 --end 149 --step 1] [--scale 1.0] [--samples 32]
"""
import argparse, math, random, time
from pathlib import Path

import bpy
import addon_utils
from mathutils import Vector, Euler

from komodo_voxel import precompute_motion, pose, place_camera, pivot, hsh, col, FPS, DURATION

W, H = 720, 1280  # upscaled to 1080x1920 (Lanczos) by encode.py
GROUND_Z = -8.4

# ---------------------------------------------------------------- materials
MATS = {}


def principled(name, color, rough=.6, spec=.4, emission=0., coat=0.):
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = col(color)
    b.inputs['Roughness'].default_value = rough
    if 'Specular IOR Level' in b.inputs:
        b.inputs['Specular IOR Level'].default_value = spec
    if coat and 'Coat Weight' in b.inputs:
        b.inputs['Coat Weight'].default_value = coat
    if emission:
        b.inputs['Emission Color'].default_value = col(color)
        b.inputs['Emission Strength'].default_value = emission
    MATS[name] = m
    return m


def node(nt, kind, **inputs):
    n = nt.nodes.new(kind)
    for k, v in inputs.items():
        n.inputs[k].default_value = v
    return n


def skin_material(belly=True):
    """Komodo hide: grey-brown with mottling, bead-like scale cells (Voronoi) for colour + bump, paler belly."""
    key = 'skin' if belly else 'skin_limb'
    if key in MATS:
        return MATS[key]
    m = bpy.data.materials.new(key); m.use_nodes = True
    nt = m.node_tree; L = nt.links
    b = nt.nodes['Principled BSDF']
    tc = nt.nodes.new('ShaderNodeTexCoord')
    vor = node(nt, 'ShaderNodeTexVoronoi', Scale=2.6)
    vor.feature = 'DISTANCE_TO_EDGE'
    L.new(tc.outputs['Object'], vor.inputs['Vector'])
    vor2 = node(nt, 'ShaderNodeTexVoronoi', Scale=2.6)
    L.new(tc.outputs['Object'], vor2.inputs['Vector'])
    noise = node(nt, 'ShaderNodeTexNoise', Scale=.35, Detail=4.0)
    L.new(tc.outputs['Object'], noise.inputs['Vector'])
    ramp = nt.nodes.new('ShaderNodeValToRGB')  # mottled base tones
    ramp.color_ramp.elements[0].position = .38; ramp.color_ramp.elements[0].color = col('#3f3a2e')
    ramp.color_ramp.elements[1].position = .66; ramp.color_ramp.elements[1].color = col('#7a705a')
    mid = ramp.color_ramp.elements.new(.52); mid.color = col('#5e5644')
    L.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    # per-scale random tint
    tint = node(nt, 'ShaderNodeMix'); tint.data_type = 'RGBA'; tint.blend_type = 'MULTIPLY'
    L.new(ramp.outputs['Color'], tint.inputs[6])
    tr = nt.nodes.new('ShaderNodeValToRGB')
    tr.color_ramp.elements[0].color = (.72, .72, .72, 1); tr.color_ramp.elements[1].color = (1.08, 1.05, 1.0, 1)
    L.new(vor2.outputs['Color'], tr.inputs['Fac'])
    L.new(tr.outputs['Color'], tint.inputs[7])
    tint.inputs['Factor'].default_value = 1.0
    # darker grooves between scales
    groove = nt.nodes.new('ShaderNodeMapRange')
    groove.inputs['From Min'].default_value = 0.0; groove.inputs['From Max'].default_value = .12
    L.new(vor.outputs['Distance'], groove.inputs['Value'])
    gm = node(nt, 'ShaderNodeMix'); gm.data_type = 'RGBA'; gm.blend_type = 'MULTIPLY'
    L.new(tint.outputs[2], gm.inputs[6])
    gr = nt.nodes.new('ShaderNodeValToRGB')
    gr.color_ramp.elements[0].color = (.45, .43, .4, 1); gr.color_ramp.elements[1].color = (1, 1, 1, 1)
    L.new(groove.outputs['Result'], gr.inputs['Fac'])
    L.new(gr.outputs['Color'], gm.inputs[7]); gm.inputs['Factor'].default_value = 1.0
    # pale belly: object-space Z below the flank
    sep = nt.nodes.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['Object'], sep.inputs[0])
    bz = nt.nodes.new('ShaderNodeMapRange')
    bz.inputs['From Min'].default_value = -1.2; bz.inputs['From Max'].default_value = -2.6
    L.new(sep.outputs['Z'], bz.inputs['Value'])
    bm = node(nt, 'ShaderNodeMix'); bm.data_type = 'RGBA'
    if belly:
        L.new(bz.outputs['Result'], bm.inputs['Factor'])
    L.new(gm.outputs[2], bm.inputs[6]); bm.inputs[7].default_value = col('#857a5e')
    if not belly:
        bm.inputs['Factor'].default_value = 0.0
    L.new(bm.outputs[2], b.inputs['Base Color'])
    bump = node(nt, 'ShaderNodeBump', Strength=.55, Distance=.15)
    L.new(vor.outputs['Distance'], bump.inputs['Height'])
    L.new(bump.outputs['Normal'], b.inputs['Normal'])
    b.inputs['Roughness'].default_value = .62
    if 'Specular IOR Level' in b.inputs:
        b.inputs['Specular IOR Level'].default_value = .35
    MATS[key] = m
    return m


# ---------------------------------------------------------------- organic part builder (metaball -> smooth mesh)
K = 1.14  # metaball ellipsoid of radius 2 reaches ~1.14x its size


def E(x, y, z, a, b, c, neg=False, kind='ELLIPSOID'):
    return dict(co=(x, y, z), size=(a / K, b / K, c / K), neg=neg, kind=kind)


def organic(name, elems, parent, mat, loc=(0, 0, 0), res=.22, smooth_iter=6):
    mb = bpy.data.metaballs.new(name + 'MB')
    mb.resolution = res; mb.render_resolution = res; mb.threshold = .6
    tmp = bpy.data.objects.new(name + 'MB', mb)
    bpy.context.collection.objects.link(tmp)
    for e in elems:
        el = mb.elements.new()
        el.type = e['kind']; el.co = e['co']; el.radius = 2.0
        el.size_x, el.size_y, el.size_z = e['size']
        el.use_negative = e['neg']
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    bpy.data.objects.remove(tmp); bpy.data.metaballs.remove(mb)
    me.name = name
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    ob.parent = parent; ob.location = loc
    me.shade_smooth()
    if smooth_iter:
        sm = ob.modifiers.new('smooth', 'SMOOTH'); sm.factor = .6; sm.iterations = smooth_iter
    return ob


def surface_point(ob, origin, direction):
    """Ray-cast in the object's local space to find its skin (used to seat eyes and teeth)."""
    bpy.context.view_layer.update()
    ok, loc, nrm, _ = ob.ray_cast(Vector(origin), Vector(direction).normalized())
    return (loc, nrm) if ok else (None, None)


def cone(name, parent, base, tip, r, mat, verts=8):
    base, tip = Vector(base), Vector(tip)
    d = tip - base
    me = bpy.data.meshes.new(name)
    axis = d.normalized()
    up = Vector((0, 0, 1)) if abs(axis.z) < .9 else Vector((1, 0, 0))
    u = axis.cross(up).normalized(); v = axis.cross(u)
    vs = [tuple(base + (u * math.cos(a) + v * math.sin(a)) * r) for a in (i / verts * 2 * math.pi for i in range(verts))]
    vs.append(tuple(tip))
    faces = [(i, (i + 1) % verts, verts) for i in range(verts)] + [tuple(range(verts))[::-1]]
    me.from_pydata(vs, [], faces); me.update(); me.materials.append(mat)
    ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob); ob.parent = parent
    return ob


def sphere(name, parent, loc, r, mat, scale=(1, 1, 1), seg=16):
    me = bpy.data.meshes.new(name)
    vs, fs = [], []
    rings = seg // 2
    for i in range(rings + 1):
        th = math.pi * i / rings
        for j in range(seg):
            ph = 2 * math.pi * j / seg
            vs.append((r * math.sin(th) * math.cos(ph) * scale[0], r * math.sin(th) * math.sin(ph) * scale[1], r * math.cos(th) * scale[2]))
    for i in range(rings):
        for j in range(seg):
            a = i * seg + j; b = i * seg + (j + 1) % seg
            fs.append((a, b, b + seg, a + seg))
    me.from_pydata(vs, [], fs); me.update(); me.materials.append(mat); me.shade_smooth()
    ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob)
    ob.parent = parent; ob.location = loc
    return ob


# ---------------------------------------------------------------- komodo
def build_komodo():
    skin = skin_material()
    limb = skin_material(False)
    mouth = principled('mouth', '#b4505a', rough=.28, spec=.6)
    tooth = principled('tooth', '#efe6cc', rough=.35)
    eye = principled('eye', '#2a1a0e', rough=.04, spec=.9, coat=1.0)
    tongue_m = principled('tongue', '#e3bd3a', rough=.3, spec=.6)
    claw = principled('claw', '#1e1a15', rough=.35)
    root = pivot('komodo_root')
    P = {'root': root}
    P['front'] = pivot('body_front', root)
    organic('body_front_m', [E(1.5, 0, .3, 5.0, 5.4, 4.1), E(6.5, 0, .5, 4.6, 4.6, 3.7), E(10.5, 0, .8, 3.6, 3.6, 3.2)], P['front'], skin)
    P['rear'] = pivot('body_rear', root)
    organic('body_rear_m', [E(-2.5, 0, .3, 5.0, 5.4, 4.1), E(-7.5, 0, .2, 4.4, 4.6, 3.6), E(-11.5, 0, .1, 3.4, 3.6, 3.1)], P['rear'], skin)
    neck = pivot('neck', P['front'], (11.5, 0, 0)); P['neck'] = neck
    organic('neck_m', [E(1.0, 0, 1.0, 3.6, 3.3, 3.0), E(4.5, 0, 1.0, 3.2, 2.9, 2.7), E(6.5, 0, .9, 2.4, 2.8, 2.5)], neck, skin)
    head = pivot('head', neck, (6.5, 0, -.5)); P['head'] = head
    flat_below = E(7, 0, -3.2, 12, 6, 3.0, neg=True, kind='CUBE')
    hm = organic('head_m', [E(2.6, 0, 1.5, 3.7, 3.3, 2.6), E(6.6, 0, 1.1, 3.9, 2.7, 2.0), E(9.8, 0, .85, 2.5, 2.1, 1.45), flat_below], head, skin, smooth_iter=3)
    # pink palate under the skull, visible when the jaw drops
    organic('palate_m', [E(5.8, 0, .5, 4.6, 1.5, .35)], head, mouth, smooth_iter=0)
    jaw = pivot('jaw', head, (1, 0, 0)); P['jaw'] = jaw
    flat_above = E(6, 0, 2.95, 12, 6, 3.0, neg=True, kind='CUBE')
    jm = organic('jaw_m', [E(2.2, 0, -1.4, 3.7, 2.9, 1.7), E(6.2, 0, -1.0, 3.8, 2.3, 1.25), E(9.0, 0, -.7, 2.2, 1.7, .9), flat_above], jaw, skin, smooth_iter=3)
    organic('jaw_inner_m', [E(5.2, 0, -.45, 4.0, 1.05, .28)], jaw, mouth, smooth_iter=0)
    # eyes + teeth seated on the actual skin via ray casts
    for s in (1, -1):
        p, n = surface_point(hm, (3.6, s * 8, 2.0), (0, -s, 0))
        if p is not None:
            sphere(f'eye{s}', head, p - n * .18, .74, eye, scale=(1.15, .7, .9))
        for i, x in enumerate([2.4 + k * .72 for k in range(11)]):
            p, n = surface_point(hm, (x, s * 8, .12), (0, -s, 0))
            if p is not None:
                L = .75 - .03 * i
                cone(f'tu{s}_{i}', head, (x, p.y - s * .25, .25), (x + .15, p.y - s * .3, -L), .22, tooth, 6)
            p, n = surface_point(jm, (x - 1, s * 8, -.15), (0, -s, 0))
            if p is not None and i % 2 == 0 and i < 10:
                cone(f'tl{s}_{i}', jaw, (x - 1, p.y - s * .25, -.3), (x - .9, p.y - s * .3, .45), .18, tooth, 6)
        sphere(f'nostril{s}', head, (10.9, s * .85, 1.55), .17, claw)
    # forked tongue (scaled along x by the animation)
    tongue = pivot('tongue', head, (10, 0, .2)); P['tongue'] = tongue
    els = [E(x, 0, 0, .55, .38, .18) for x in [i * .9 for i in range(15)]]
    els += [E(13.2 + k * .55, s * (.25 + k * .22), 0, .32, .16, .13) for s in (-1, 1) for k in range(7)]
    organic('tongue_m', els, tongue, tongue_m, res=.1, smooth_iter=2)
    # tail
    prev, x0 = P['rear'], -11.5
    P['tail'] = []
    for i in range(7):
        r0 = 3.5 * (1 - i / 7) + .5; r1 = 3.5 * (1 - (i + 1) / 7) + .5
        seg = pivot(f'tail{i}', prev, (x0, 0, 0) if i == 0 else (-5, 0, -0.1))
        els = [E(-1.2, 0, .1 - .17 * i, 2.4, r0, r0 * .92), E(-3.8, 0, .0 - .17 * i, 2.4, (r0 + r1) / 2, (r0 + r1) / 2 * .92)]
        if i == 6:
            els.append(E(-6.2, 0, -1.2, 2.2, .6, .6))
        organic(f'tail{i}_m', els, seg, skin)
        P['tail'].append(seg); prev = seg
    # sprawled legs with dark claws
    P['legs'] = {}
    for key, body, lx in (('FL', 'front', 6.5), ('FR', 'front', 6.5), ('RL', 'rear', -7.5), ('RR', 'rear', -7.5)):
        s = 1 if key[1] == 'L' else -1
        p = pivot(f'leg{key}', P[body], (lx, s * 3.5, -.5))
        big = 1.15 if key[0] == 'R' else 1.0
        els = [E(0, s * 1.8, -.3, 2.3 * big, 3.0, 2.0 * big), E(0, s * 4.6, -1.8, 1.8 * big, 2.0, 1.7 * big),
               E(.2, s * 6.0, -4.2, 1.35 * big, 1.4, 2.3), E(.4, s * 6.3, -6.4, 1.15 * big, 1.15, 1.8), E(1.3, s * 6.4, -7.6, 2.0, 1.6, .55)]
        organic(f'leg{key}_m', els, p, limb)
        for c in range(4):
            yy = s * 6.4 + (c - 1.5) * .7
            cone(f'claw{key}{c}', p, (3.0, yy, -7.6), (4.4, yy + (c - 1.5) * .15, -7.95), .2, claw, 6)
        P['legs'][key] = p
    return P


# ---------------------------------------------------------------- environment
def grid_mesh(name, nx, ny, sx, sy, zfun, mat, loc=(0, 0, 0)):
    vs = [((i / nx - .5) * sx, (j / ny - .5) * sy, 0) for j in range(ny + 1) for i in range(nx + 1)]
    vs = [(x + loc[0], y + loc[1], zfun(x + loc[0], y + loc[1])) for x, y, _ in vs]
    fs = [(j * (nx + 1) + i, j * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i) for j in range(ny) for i in range(nx)]
    me = bpy.data.meshes.new(name); me.from_pydata(vs, [], fs); me.update(); me.materials.append(mat); me.shade_smooth()
    ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob)
    return ob


def ground_material():
    m = bpy.data.materials.new('ground'); m.use_nodes = True
    nt = m.node_tree; L = nt.links; b = nt.nodes['Principled BSDF']
    tc = nt.nodes.new('ShaderNodeTexCoord')
    n = node(nt, 'ShaderNodeTexNoise', Scale=.08, Detail=6.0); L.new(tc.outputs['Object'], n.inputs['Vector'])
    r = nt.nodes.new('ShaderNodeValToRGB')
    r.color_ramp.elements[0].position = .42; r.color_ramp.elements[0].color = col('#45361f')
    r.color_ramp.elements[1].position = .62; r.color_ramp.elements[1].color = col('#6e5634')
    L.new(n.outputs['Fac'], r.inputs['Fac']); L.new(r.outputs['Color'], b.inputs['Base Color'])
    fine = node(nt, 'ShaderNodeTexNoise', Scale=2.5, Detail=8.0); L.new(tc.outputs['Object'], fine.inputs['Vector'])
    bump = node(nt, 'ShaderNodeBump', Strength=.4); L.new(fine.outputs['Fac'], bump.inputs['Height']); L.new(bump.outputs['Normal'], b.inputs['Normal'])
    b.inputs['Roughness'].default_value = .95
    return m


def grass_material():
    m = bpy.data.materials.new('grass'); m.use_nodes = True
    nt = m.node_tree; L = nt.links; b = nt.nodes['Principled BSDF']
    hi = nt.nodes.new('ShaderNodeHairInfo')
    r = nt.nodes.new('ShaderNodeValToRGB')
    r.color_ramp.elements[0].color = col('#8a6e2c'); r.color_ramp.elements[1].color = col('#d6b866')
    mid = r.color_ramp.elements.new(.5); mid.color = col('#b8963e')
    L.new(hi.outputs['Random'], r.inputs['Fac'])
    shade = node(nt, 'ShaderNodeMix'); shade.data_type = 'RGBA'; shade.blend_type = 'MULTIPLY'
    L.new(r.outputs['Color'], shade.inputs[6])
    rr = nt.nodes.new('ShaderNodeValToRGB')
    rr.color_ramp.elements[0].color = (.45, .42, .35, 1); rr.color_ramp.elements[1].color = (1.1, 1.08, 1.0, 1)
    L.new(hi.outputs['Intercept'], rr.inputs['Fac']); L.new(rr.outputs['Color'], shade.inputs[7]); shade.inputs['Factor'].default_value = 1
    L.new(shade.outputs[2], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = .7
    return m


def build_environment(rng):
    gz = lambda x, y: GROUND_Z + .6 * math.sin(x * .05) * math.cos(y * .07) + .3 * math.sin((x - y) * .11) - (0 if y < 120 else (y - 120) * .02)
    ground = grid_mesh('ground', 160, 120, 480, 360, gz, ground_material(), loc=(0, 110, 0))
    # grass: hair particles weighted away from the komodo's path and the lens
    vg = ground.vertex_groups.new(name='grass')
    for v in ground.data.vertices:
        x, y = v.co.x, v.co.y
        w = 1.0
        if -75 < x < 50 and -16 < y < 16:  # bare trampled strip where the komodo walks
            w = min(1.0, max(0.0, (y - 10) / 6, (-12 - y) / 4))
        vg.add([v.index], w, 'REPLACE')
    ground.data.materials.append(grass_material())
    ps_mod = ground.modifiers.new('grass', 'PARTICLE_SYSTEM')
    psys = ps_mod.particle_system
    psys.vertex_group_density = 'grass'
    st = psys.settings
    st.type = 'HAIR'; st.count = 45000; st.hair_length = 2.8; st.use_advanced_hair = True
    st.material = 2; st.emit_from = 'FACE'; st.use_emit_random = True
    st.normal_factor = 1.0; st.factor_random = .9; st.use_rotations = True
    st.root_radius = 1.0; st.tip_radius = 0.0; st.radius_scale = .22
    st.length_random = .7 if hasattr(st, 'length_random') else 0
    st.child_type = 'INTERPOLATED'; st.rendered_child_count = 7  # clumped tufts
    st.child_radius = .9; st.clump_factor = .35; st.roughness_1 = .35; st.roughness_endpoint = .25; st.child_length = 1.0
    try:
        st.kink = 'WAVE'; st.kink_amplitude = .25; st.kink_frequency = 1.2
    except Exception:
        pass; st.render_step = 3; st.display_step = 2
    st.use_hair_bspline = True
    psys.seed = 24
    # sea + shore
    sea_m = principled('sea', '#2f7898', rough=.08, spec=.8)
    nt = sea_m.node_tree; b = nt.nodes['Principled BSDF']
    wn = node(nt, 'ShaderNodeTexWave', Scale=.6, Distortion=6.0); wb = node(nt, 'ShaderNodeBump', Strength=.12)
    nt.links.new(wn.outputs['Fac'], wb.inputs['Height']); nt.links.new(wb.outputs['Normal'], b.inputs['Normal'])
    grid_mesh('sea', 4, 4, 1400, 500, lambda x, y: GROUND_Z - 4.5, sea_m, loc=(0, 520, 0))
    # hills: near savanna (olive), far islands (hazy blue)
    hill_n = principled('hill_n', '#7d7a40', rough=.95); hill_f = principled('hill_f', '#93acb6', rough=1.0)
    hills = [((-170, 330), 110, 40, hill_n), ((70, 360), 130, 52, hill_n), ((280, 320), 90, 34, hill_n),
             ((-140, 620), 200, 105, hill_f), ((210, 660), 230, 120, hill_f), ((-420, 580), 170, 90, hill_f), ((480, 560), 180, 80, hill_f)]
    for n_, ((cx, cy), rad, ht, mat) in enumerate(hills):
        def hz(x, y, cx=cx, cy=cy, rad=rad, ht=ht, n_=n_):
            d = math.hypot((x - cx) / rad, (y - cy) / (rad * .55))
            return GROUND_Z - 5 + ht * max(0., 1 - d * d) ** .9 * (1 + .08 * math.sin(x * .09 + n_) * math.cos(y * .07))
        grid_mesh(f'hill{n_}', 48, 30, rad * 2.2, rad * 1.3, hz, mat, loc=(cx, cy, 0))
    # rocks
    rock = principled('rock', '#6a6252', rough=.85)
    for n_, (x, y, s) in enumerate([(-55, 30, 4), (38, 46, 3.5), (70, 12, 2.5), (-20, 70, 5), (95, 60, 4)]):
        ob = sphere(f'rock{n_}', None, (x, y, GROUND_Z + s * .3), s, rock, scale=(1.2, 1.0, .7), seg=12)
        d = ob.modifiers.new('d', 'DISPLACE'); tex = bpy.data.textures.new(f'rt{n_}', 'CLOUDS'); tex.noise_scale = 1.5; d.texture = tex; d.strength = .9


def build_palm(name, loc, height, rng):
    bark = principled('bark', '#4f4030', rough=.9); leaf = principled('leaf', '#3d6a2e', rough=.6)
    base = pivot(name, None, loc)
    lean = rng.uniform(-.06, .06)
    els = [E(lean * z, 0, z, .75, .75, 1.2) for z in [i * 1.6 for i in range(int(height / 1.6) + 1)]]
    organic(name + '_trunk', els, base, bark, res=.25, smooth_iter=2)
    crown = pivot(name + '_crown', base, (lean * height, 0, height)); crown.rotation_mode = 'XYZ'
    sphere(name + '_head', crown, (0, 0, 0), 1.3, bark, scale=(1, 1, .8), seg=10)
    for a in range(13):  # lontar fan leaves on stalks
        ang = a / 13 * 2 * math.pi + rng.uniform(-.2, .2)
        e = rng.uniform(-.5, 1.0)  # leaf elevation: some up, some drooping
        hd = Vector((math.cos(ang), math.sin(ang), 0)); up = Vector((0, 0, 1))
        d = (hd * math.cos(e) + up * math.sin(e)).normalized()
        side = Vector((-math.sin(ang), math.cos(ang), 0))
        nrm = d.cross(side).normalized()
        stalk_end = d * 3.2
        cone(f'{name}_st{a}', crown, (0, 0, 0), tuple(stalk_end), .14, leaf, 5)
        vs = [tuple(stalk_end)]
        fan = 18
        for k in range(fan + 1):
            fa = (k / fan - .5) * 2.6
            rr = 6.0 * (1 - .15 * (k % 2))
            vs.append(tuple(stalk_end + (d * math.cos(fa) + side * math.sin(fa)) * rr + nrm * ((k % 2) * .6 - .8 * abs(math.sin(fa)))))
        fs = [(0, k, k + 1) for k in range(1, fan + 1)]
        me = bpy.data.meshes.new(f'{name}_leaf{a}'); me.from_pydata(vs, [], fs); me.update(); me.materials.append(leaf)
        ob = bpy.data.objects.new(me.name, me); bpy.context.collection.objects.link(ob); ob.parent = crown
    return crown


def build_dust(rng):
    mote = principled('dust', '#fff1c8', emission=3.0)
    motes = []
    for n_ in range(28):
        ob = sphere(f'dust{n_}', None, (0, 0, 0), .09, mote, seg=6)
        motes.append((ob, rng.uniform(-60, 60), rng.uniform(-8, 45), rng.uniform(-6, 14), rng.uniform(0, 6.28)))
    return motes


def animate_env(crowns, motes, t):
    for i, c in enumerate(crowns):
        c.rotation_euler = (math.radians(3) * math.sin(t * 1.1 + i), math.radians(4) * math.sin(t * 1.3 + i * 2), math.radians(3) * math.sin(t * .7 + i))
    for ob, x, y, z, ph in motes:
        ob.location = ((x + 4 * t + 3 * math.sin(t * .9 + ph)) % 120 - 60, y + 2 * math.cos(t * .7 + ph), z + 1.5 * math.sin(t * 1.3 + ph))


def setup_world_and_lights():
    sc = bpy.context.scene
    world = bpy.data.worlds.new('sky'); sc.world = world; world.use_nodes = True
    nt = world.node_tree; bg = nt.nodes['Background']
    sky = nt.nodes.new('ShaderNodeTexSky')
    for t in ('MULTIPLE_SCATTERING', 'NISHITA', 'SINGLE_SCATTERING'):
        try:
            sky.sky_type = t; break
        except Exception:
            pass
    elev, rot = math.radians(22), math.radians(-150 + 180)
    try:
        sky.sun_elevation = elev; sky.sun_rotation = rot; sky.altitude = 200; sky.air_density = 1.4; sky.dust_density = 2.5
        sky.sun_disc = False
    except Exception as e:
        print('sky setup', e)
    nt.links.new(sky.outputs['Color'], bg.inputs['Color'])
    bg.inputs['Strength'].default_value = .22
    sun_d = bpy.data.lights.new('sun', 'SUN'); sun_d.energy = 4.6; sun_d.color = (1.0, .84, .64); sun_d.angle = math.radians(2.5)
    sun = bpy.data.objects.new('sun', sun_d); sc.collection.objects.link(sun)
    sun.rotation_euler = Euler((math.radians(90 - 22 - 20), 0, math.radians(-150)))


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='frames')
    ap.add_argument('--start', type=int, default=0)
    ap.add_argument('--end', type=int, default=int(DURATION * FPS) - 1)
    ap.add_argument('--step', type=int, default=1)
    ap.add_argument('--scale', type=float, default=1.0)
    ap.add_argument('--samples', type=int, default=32)
    args = ap.parse_args()

    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon_utils.enable('cycles')
    rng = random.Random(2424)
    t0 = time.time()
    parts = build_komodo()
    build_environment(rng)
    crowns = [build_palm(f'palm{i}', (x, y, GROUND_Z), h, rng) for i, (x, y, h) in enumerate(
        [(-70, 40, 30), (-30, 62, 36), (20, 52, 28), (62, 70, 34), (100, 38, 26), (-110, 75, 32), (140, 80, 30), (-10, 110, 40), (80, 120, 38)])]
    motes = build_dust(rng)
    setup_world_and_lights()

    sc = bpy.context.scene
    cam_d = bpy.data.cameras.new('cam'); cam_d.lens = 28; cam_d.sensor_fit = 'VERTICAL'; cam_d.sensor_height = 36; cam_d.clip_end = 3000
    cam_d.dof.use_dof = True; cam_d.dof.aperture_fstop = 5.6
    cam = bpy.data.objects.new('cam', cam_d); sc.collection.objects.link(cam); sc.camera = cam
    tgt = pivot('cam_target')
    con = cam.constraints.new('TRACK_TO'); con.target = tgt; con.track_axis = 'TRACK_NEGATIVE_Z'; con.up_axis = 'UP_Y'
    cam_d.dof.focus_object = tgt

    r = sc.render
    r.engine = 'CYCLES'; r.resolution_x, r.resolution_y = W, H
    r.resolution_percentage = int(100 * args.scale); r.fps = FPS
    r.use_persistent_data = True
    r.image_settings.file_format = 'PNG'; r.image_settings.color_mode = 'RGB'
    cy = sc.cycles
    cy.device = 'CPU'; cy.samples = args.samples; cy.use_adaptive_sampling = True; cy.adaptive_threshold = .03
    cy.use_denoising = True
    cy.max_bounces = 4; cy.diffuse_bounces = 2; cy.glossy_bounces = 2; cy.transmission_bounces = 0; cy.transparent_max_bounces = 2
    cy.seed = 7
    try:
        cy.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        pass
    sc.view_settings.view_transform = 'AgX'
    for look in ('AgX - Punchy', 'Punchy', 'AgX - Medium High Contrast'):
        try:
            sc.view_settings.look = look; print('look', look); break
        except Exception:
            pass
    sc.view_settings.exposure = -.1
    print(f'scene built in {time.time() - t0:.1f}s', flush=True)

    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    prev, timings = None, []
    for f, st in enumerate(precompute_motion()):
        pose(parts, st)
        animate_env(crowns, motes, st['t'])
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
