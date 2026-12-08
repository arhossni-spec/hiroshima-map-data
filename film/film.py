"""Hiroshima, 6 August 1945. One Blender world per shot, real terrain, procedural B-29s.
python3 film.py --shot s1 --frames a b [--res W H] [--samples N] [--out dir] [--only f,f,f]"""
import bpy, json, math, sys, os, random
import numpy as np
from mathutils import Vector, Euler, Matrix
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
args = sys.argv[1:]
def arg(name, n=1, default=None):
    if name in args:
        i = args.index(name); v = args[i + 1:i + 1 + n]; return v if n > 1 else v[0]
    return default
SHOT = arg('--shot', 1, 's1')
F0, F1 = [int(v) for v in arg('--frames', 2, ['1', '1'])]
ONLY = [int(v) for v in arg('--only', 1, '').split(',') if v]
RW, RH = [int(v) for v in arg('--res', 2, ['960', '540'])]
SAMPLES = int(arg('--samples', 1, '24'))
OUT = arg('--out', 1, os.path.join(HERE, 'out', SHOT))
FPS = 30; G0 = 9.81

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.render.fps = FPS
import b29

# ---------------------------------------------------------------- helpers
def sm(x): x = min(1, max(0, x)); return x * x * x * (x * (6 * x - 15) + 10)   # smootherstep, zero accel at ends
def lerp(a, b, t): return a + (b - a) * t
def vlerp(a, b, t): return Vector(a).lerp(Vector(b), t)
def catmull(P, u):
    """uniform Catmull-Rom through points P at u in [0,1]"""
    P = [Vector(p) for p in P]; n = len(P) - 1
    s = min(max(u, 0), 1) * n; i = min(int(s), n - 1); t = s - i
    p0 = P[max(i - 1, 0)]; p1 = P[i]; p2 = P[i + 1]; p3 = P[min(i + 2, n)]
    if i == 0: p0 = p1 - (p2 - p1)
    if i + 1 == n: p3 = p2 + (p2 - p1)
    t2, t3 = t * t, t * t * t
    return 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)
class Path:
    """arc-length parametrised spline: pos(s_metres)"""
    def __init__(self, P, n=4000):
        self.P = P; us = np.linspace(0, 1, n); pts = [catmull(P, u) for u in us]
        d = [0.0]
        for a, b in zip(pts, pts[1:]): d.append(d[-1] + (b - a).length)
        self.us, self.d, self.L = us, np.array(d), d[-1]
    def at(self, s):
        u = float(np.interp(min(max(s, 0), self.L), self.d, self.us)); return catmull(self.P, u)
def look_rot(eye, target, roll=0.0):
    q = (Vector(target) - Vector(eye)).to_track_quat('-Z', 'Y')
    if roll: q = q @ Euler((0, 0, roll)).to_quaternion()
    return q.to_euler()

def key_obj(obj, f, loc, rot):
    obj.location = loc; obj.rotation_euler = rot
    obj.keyframe_insert('location', frame=f); obj.keyframe_insert('rotation_euler', frame=f)
def linearize():
    for ob in bpy.data.objects:
        ad = ob.animation_data
        if not ad or not ad.action: continue
        try: fcs = ad.action.fcurves
        except Exception:
            fcs = [fc for layer in ad.action.layers for strip in layer.strips for cb in strip.channelbags for fc in cb.fcurves]
        for fc in fcs:
            for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'

def fly(obj, path_fn, frames, bank_gain=1.0, max_bank=60, pitch_extra=None, roll_extra=None, max_roll_rate=None):
    """key an aircraft along pos(t) (t in seconds) with heading from velocity and bank from turn rate"""
    obj.rotation_mode = 'XYZ'; prev_yaw = None; prev_bank = None
    for f in frames:
        t = f / FPS; dt = 1 / FPS
        p0, p1, p2 = path_fn(t - dt), path_fn(t), path_fn(t + dt)
        v = (p2 - p0) / (2 * dt); sp = max(v.length, 1e-3)
        yaw = math.atan2(v.y, v.x); pitch = math.atan2(v.z, math.hypot(v.x, v.y))
        h_ = 0.4   # yaw rate over a wide window: float noise on a 1/30 s step made the wings flick +-5 deg every frame
        q0, q1, q2 = path_fn(t - h_), p1, path_fn(t + h_)
        va = (q1 - q0) / h_; vb = (q2 - q1) / h_
        yr = math.atan2(va.x * vb.y - va.y * vb.x, va.dot(vb)) / h_
        bank = -math.atan(sp * yr / G0) * bank_gain; bank = max(-math.radians(max_bank), min(math.radians(max_bank), bank))
        if roll_extra: bank += roll_extra(t)
        if max_roll_rate and prev_bank is not None:
            lim = math.radians(max_roll_rate) / FPS; bank = max(prev_bank - lim, min(prev_bank + lim, bank))
        prev_bank = bank
        pe = pitch_extra(t) if pitch_extra else 0
        if prev_yaw is not None:
            while yaw - prev_yaw > math.pi: yaw -= 2 * math.pi
            while yaw - prev_yaw < -math.pi: yaw += 2 * math.pi
        prev_yaw = yaw
        key_obj(obj, f, p1, Euler((bank, -(pitch + pe), yaw), 'XYZ'))

def spin_props(root, frames):
    for ob in bpy.data.objects:
        if ob.parent == root and ob.get('spin'):
            ob.rotation_mode = 'XYZ'
            for f in frames: ob.rotation_euler = (f * 1.9, 0, 0); ob.keyframe_insert('rotation_euler', frame=f)

def world_sky(sun_el, sun_az, strength=0.25, air=1.0, dust=1.0, sun_energy=4.2, sun_col=(1, .93, .82)):
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
    sky = w.node_tree.nodes.new('ShaderNodeTexSky')
    try: sky.sky_type = 'NISHITA'
    except Exception: pass
    for a, v in [('sun_elevation', math.radians(sun_el)), ('sun_rotation', math.radians(270 - sun_az)), ('altitude', 1500), ('air_density', air), ('dust_density', dust), ('sun_disc', True)]:
        try: setattr(sky, a, v)
        except Exception: pass
    w.node_tree.links.new(sky.outputs['Color'], w.node_tree.nodes['Background'].inputs['Color'])
    w.node_tree.nodes['Background'].inputs['Strength'].default_value = strength
    sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')); sc.collection.objects.link(sun)
    sun.data.energy = sun_energy; sun.data.angle = math.radians(0.6); sun.data.color = sun_col
    sun.rotation_euler = (math.radians(90 - sun_el), 0, math.radians(180 - sun_az))
    return sun

def world_night():
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
    nt = w.node_tree; bg = nt.nodes['Background']
    # dark gradient sky with faint stars
    tc = nt.nodes.new('ShaderNodeTexCoord'); vor = nt.nodes.new('ShaderNodeTexVoronoi'); vor.inputs['Scale'].default_value = 420
    nt.links.new(tc.outputs['Generated'], vor.inputs['Vector'])
    ramp = nt.nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.elements[0].position = 0.0; ramp.color_ramp.elements[1].position = 0.035
    ramp.color_ramp.elements[0].color = (1.6, 1.6, 1.8, 1); ramp.color_ramp.elements[1].color = (0.010, 0.018, 0.04, 1)
    nt.links.new(vor.outputs['Distance'], ramp.inputs['Fac'])
    nt.links.new(ramp.outputs['Color'], bg.inputs['Color']); bg.inputs['Strength'].default_value = 1.0
    moon = bpy.data.objects.new('moon', bpy.data.lights.new('moon', 'SUN')); sc.collection.objects.link(moon)
    moon.data.energy = 0.55; moon.data.color = (0.55, 0.68, 1.0); moon.rotation_euler = (math.radians(52), 0, math.radians(-25))

def mat_ocean(name='ocean', deep=(0.006, 0.02, 0.04), scale=0.004, bumpk=0.25):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; bs = nt.nodes['Principled BSDF']
    bs.inputs['Base Color'].default_value = (*deep, 1); bs.inputs['Roughness'].default_value = 0.07
    try: bs.inputs['Specular IOR Level'].default_value = 0.5
    except Exception: pass
    tc = nt.nodes.new('ShaderNodeTexCoord'); n = nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = scale * 1000; n.inputs['Detail'].default_value = 8
    mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (0.001, 0.001, 0.001)
    nt.links.new(tc.outputs['Object'], mp.inputs['Vector']); nt.links.new(mp.outputs['Vector'], n.inputs['Vector'])
    bump = nt.nodes.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = bumpk
    nt.links.new(n.outputs['Fac'], bump.inputs['Height']); nt.links.new(bump.outputs['Normal'], bs.inputs['Normal'])
    return m
def add_plane(name, size, z, mat):
    bpy.ops.mesh.primitive_plane_add(size=size, location=(0, 0, z)); o = bpy.context.active_object; o.name = name
    o.data.materials.append(mat); return o

def mat_clouds(name='clouds', scale=2.2e-4, cover=0.42, dens=1.0, tint=(1, 1, 1), sharp=0.12):
    """flat cumulus deck: noise mask -> mix(transparent, translucent white)"""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
    for nd in list(nt.nodes): nt.nodes.remove(nd)
    out = nt.nodes.new('ShaderNodeOutputMaterial'); tc = nt.nodes.new('ShaderNodeTexCoord')
    n = nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = 1.0; n.inputs['Detail'].default_value = 12; n.inputs['Roughness'].default_value = 0.62
    mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (scale, scale, scale)
    nt.links.new(tc.outputs['Object'], mp.inputs['Vector']); nt.links.new(mp.outputs['Vector'], n.inputs['Vector'])
    ramp = nt.nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.elements[0].position = cover; ramp.color_ramp.elements[1].position = cover + sharp
    ramp.color_ramp.elements[0].color = (0, 0, 0, 1); ramp.color_ramp.elements[1].color = (dens, dens, dens, 1)
    nt.links.new(n.outputs['Fac'], ramp.inputs['Fac'])
    tr = nt.nodes.new('ShaderNodeBsdfTransparent'); df = nt.nodes.new('ShaderNodeBsdfPrincipled')
    df.inputs['Base Color'].default_value = (*tint, 1); df.inputs['Roughness'].default_value = 1
    try:
        df.inputs['Subsurface Weight'].default_value = 0.3
    except Exception: pass
    mix = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(ramp.outputs['Color'], mix.inputs['Fac']); nt.links.new(tr.outputs[0], mix.inputs[1]); nt.links.new(df.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs['Surface'])
    # bump from the same noise for puffy tops
    bump = nt.nodes.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.6
    nt.links.new(n.outputs['Fac'], bump.inputs['Height']); nt.links.new(bump.outputs['Normal'], df.inputs['Normal'])
    try: m.surface_render_method = 'DITHERED'
    except Exception: pass
    return m
def cloud_deck(z, size=300000, layers=3, **kw):
    for k in range(layers):
        add_plane(f'cl{k}', size, z + k * 120, mat_clouds(f'cl{k}', **kw))

# ---------------------------------------------------------------- islands from real data
def island(prefix, origin_lonlat, night=False, darken=1.0):
    meta = {m['name']: m for m in json.load(open(os.path.join(HERE, 'data', 'islands.json')))}
    ms, md = meta[prefix + '_sat_z15'], meta[prefix + '_dem_z12']
    sat = os.path.join(HERE, 'data', prefix + '_sat_z15.png')
    demimg = np.asarray(Image.open(os.path.join(HERE, 'data', prefix + '_dem_z12.png')).convert('RGB')).astype(np.float64)
    dem = demimg[..., 0] * 256 + demimg[..., 1] + demimg[..., 2] / 256 - 32768
    from scipy.ndimage import median_filter
    dem = median_filter(np.clip(dem, -5, 400), size=3)
    if prefix == 'iwo': dem = np.clip(dem, -5, 175)
    lon0, lat0 = origin_lonlat; Z = 15; N = 2 ** Z * 256
    def merc(lon, lat): return (lon + 180) / 360 * N, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * N
    PX0, PY0 = merc(lon0, lat0); MPP = 156543.03 * math.cos(math.radians(lat0)) / 2 ** Z
    def to_xy(px, py): return ((px - PX0) * MPP, -(py - PY0) * MPP)
    sx0, sy0 = ms['tile_x0'] * 256, ms['tile_y0'] * 256; SW, SH = ms['tiles_w'] * 256, ms['tiles_h'] * 256
    dx0, dy0 = md['tile_x0'] * 256 * 8, md['tile_y0'] * 256 * 8   # in z15 px
    step = 8  # z15 px per vertex (one DEM sample)
    cols = SW // step + 1; rows = SH // step + 1
    verts, uvs = [], []
    for j in range(rows):
        for i in range(cols):
            px, py = sx0 + i * step, sy0 + j * step
            gx = (px - dx0) / 8; gy = (py - dy0) / 8
            gx = min(max(gx, 0), dem.shape[1] - 1.001); gy = min(max(gy, 0), dem.shape[0] - 1.001)
            ix, iy = int(gx), int(gy); a, b = gx - ix, gy - iy
            h = (dem[iy, ix] * (1 - a) + dem[iy, ix + 1] * a) * (1 - b) + (dem[iy + 1, ix] * (1 - a) + dem[iy + 1, ix + 1] * a) * b
            x, y = to_xy(px, py); verts.append((x, y, max(h, -1.0))); uvs.append((i * step / SW, 1 - j * step / SH))
    faces = [(r * cols + c, r * cols + c + 1, (r + 1) * cols + c + 1, (r + 1) * cols + c) for r in range(rows - 1) for c in range(cols - 1)]
    me = bpy.data.meshes.new(prefix); me.from_pydata(verts, [], faces); me.update()
    uvl = me.uv_layers.new(name='UVMap'); loops = np.zeros(len(me.loops), np.int32); me.loops.foreach_get('vertex_index', loops)
    uvl.data.foreach_set('uv', np.array(uvs, np.float32)[loops].ravel())
    for p in me.polygons: p.use_smooth = True
    m = bpy.data.materials.new(prefix + 'm'); m.use_nodes = True; nt = m.node_tree; bs = nt.nodes['Principled BSDF']
    tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = bpy.data.images.load(sat); tex.interpolation = 'Cubic'; tex.extension = 'EXTEND'
    hs = nt.nodes.new('ShaderNodeHueSaturation'); hs.inputs['Value'].default_value = darken; hs.inputs['Saturation'].default_value = 0.85
    nt.links.new(tex.outputs['Color'], hs.inputs['Color']); nt.links.new(hs.outputs['Color'], bs.inputs['Base Color']); bs.inputs['Roughness'].default_value = 0.85
    tex.image.alpha_mode = 'STRAIGHT'
    mr = nt.nodes.new('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 0.25; mr.inputs['From Max'].default_value = 0.75
    nt.links.new(tex.outputs['Alpha'], mr.inputs['Value']); nt.links.new(mr.outputs['Result'], bs.inputs['Alpha'])
    o = bpy.data.objects.new(prefix, me); o.data.materials.append(m); sc.collection.objects.link(o); o.location.z = 0.5
    return dict(merc=merc, to_xy=to_xy, MPP=MPP)

def emissive(name, col, strength):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
    for nd in list(nt.nodes): nt.nodes.remove(nd)
    e = nt.nodes.new('ShaderNodeEmission'); e.inputs['Color'].default_value = (*col, 1); e.inputs['Strength'].default_value = strength
    o = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(e.outputs[0], o.inputs['Surface']); return m

def plane_lights(root, landing=True, strength=1.0):
    """navigation lights + landing lights parented to a B-29"""
    for nm, col, loc in [('navR', (1, .05, .03), (1.3, -21.6, 1.3)), ('navG', (.05, 1, .2), (1.3, 21.6, 1.3)), ('tailW', (1, 1, 1), (-16.8, 0, .8))]:
        bpy.ops.mesh.primitive_uv_sphere_add(radius=.22, location=(0, 0, 0)); s = bpy.context.active_object; s.name = root.name + nm
        s.data.materials.append(emissive(nm, col, 60 * strength)); s.parent = root; s.location = loc
    if landing:
        for y in (7.0, -7.0):
            L = bpy.data.lights.new(root.name + 'land', 'SPOT'); L.energy = 2.5e6 * strength; L.spot_size = math.radians(28); L.spot_blend = .6; L.color = (1, .92, .78)
            lo = bpy.data.objects.new(root.name + 'land', L); sc.collection.objects.link(lo); lo.parent = root; lo.location = (3.0, y, -.4)
            lo.rotation_euler = (0, math.radians(-90 - 6), 0)
            bpy.ops.mesh.primitive_uv_sphere_add(radius=.3); s = bpy.context.active_object; s.data.materials.append(emissive('landbulb', (1, .95, .85), 400 * strength)); s.parent = root; s.location = (3.05, y, -.4)

def camera(lens=35):
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.sensor_width = 36; cam.data.lens = lens; cam.data.clip_start = 0.5; cam.data.clip_end = 600000; cam.rotation_mode = 'XYZ'
    return cam

# ---------------------------------------------------------------- shots
frames = list(range(F0, F1 + 1))
EXP = 0.0; LOOK = 'AgX - Medium High Contrast'

if SHOT == 's1':
    # TINIAN, NORTH FIELD, RUNWAY ABLE, 02:45. Takeoff roll east, lift-off, climb out over the cliffs.
    world_night()
    W = island('tinian', (145.546875 + (1870 * 360 / 2 ** 23), 15.0), darken=0.55)
    # runway axis from the 1945 runway A (z15 px in the mosaic): (1870,878) -> (2425,892)
    meta = {m['name']: m for m in json.load(open(os.path.join(HERE, 'data', 'islands.json')))}
    ms = meta['tinian_sat_z15']; ox, oy = ms['tile_x0'] * 256, ms['tile_y0'] * 256
    A = Vector((*W['to_xy'](ox + 1870, oy + 878), 0)); B = Vector((*W['to_xy'](ox + 2425, oy + 892), 0))
    # find terrain height under runway: sample island mesh by ray cast later; runway sits on a plateau ~ 55 m
    bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get()
    def ground(p):
        hit, loc, *_ = sc.ray_cast(dg, Vector((p.x, p.y, 2000)), Vector((0, 0, -1)))
        return loc.z if hit else 0.0
    zA, zB = ground(A), ground(B); A.z, B.z = zA, zB
    d = (B - A); d.z = 0; Lr = d.length; dh = d.normalized(); side = Vector((-dh.y, dh.x, 0))
    # coral runway strip, 60 m wide, plus edge lights every 60 m
    rm = bpy.data.materials.new('coral'); rm.use_nodes = True; rm.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (.16, .155, .14, 1)
    rm.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = .95
    # runway profile: sampled every 10 m, heavily smoothed, cubic -> no kinks (kinks made the plane pitch and the camera bob jitter)
    from scipy.ndimage import gaussian_filter1d as _gf
    from scipy.interpolate import CubicSpline as _CS
    _ss = np.arange(-300, Lr + 310, 10.0)
    _zz = np.array([ground(A + dh * max(-300, min(s_, Lr + 300))) for s_ in _ss]) + .8
    _zs = _gf(_zz, 12, mode='nearest'); _prof = _CS(_ss, _zs)
    _gs = {int(k): float(v) for k, v in zip(range(len(_ss)), _zs)}
    def ground_s(s):
        return float(_prof(min(max(s, -300), Lr + 300)))
    sv, sf = [], []
    nseg = int((Lr + 240) // 20)
    for i in range(nseg + 1):
        ss = -120 + i * 20
        for sd in (-31, 31): sv.append(tuple(A + dh * ss + side * sd + Vector((0, 0, ground_s(ss) - A.z + .35 - .8))))
    for i in range(nseg): sf.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
    sme = bpy.data.meshes.new('strip'); sme.from_pydata(sv, [], sf); sme.update(); so = bpy.data.objects.new('strip', sme); so.data.materials.append(rm); sc.collection.objects.link(so)
    LM = emissive('rwlight', (1, .78, .45), 90)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=.5, segments=10, ring_count=6); proto = bpy.context.active_object; proto.data.materials.append(LM)
    k = 0
    for s_ in np.arange(-60, Lr + 60, 60):
        for sd in (-31, 31):
            o = proto.copy(); sc.collection.objects.link(o); o.location = A + dh * s_ + side * sd; o.location.z = ground_s(s_) + .2; k += 1
    for sd in np.arange(-30, 31, 7.5):   # threshold bars
        for end, col in ((A - dh * 62, (0.2, 1, .3)), (B + dh * 62, (1, .1, .05))):
            o = proto.copy(); o.data = proto.data.copy(); o.data.materials[0] = emissive('thr', col, 90); sc.collection.objects.link(o); o.location = end + side * sd + Vector((0, 0, 2))
    proto.location = (0, 0, -999)
    for k_ in range(int(Lr // 20) + 1): ground_s(k_ * 20)
    print('GROUND', zA, zB, [round(_gs[k], 1) for k in sorted(_gs)][::10], 'cam', ground(A + dh * Lr * .5 - side * 58), flush=True)
    eg, doors = b29.build('EnolaGay', blades=False, gear=True); plane_lights(eg, landing=True)
    # timing: rolling at 40 m/s, rotate at 2.8 s, lift-off 3.3 s, climb 3 deg -> 6 deg, gear-up feel
    s_start = Lr * 0.42; v0, a_roll = 38.0, 2.4
    def pos(t):
        s = s_start + v0 * t + 0.5 * a_roll * t * t
        z = ground_s(s) + 4.0
        tl = 2.6
        if t > tl:
            u = t - tl; z += 0.5 * 4.0 * u * u if u < 2.0 else 8.0 + 8.0 * (u - 2.0)
        return A + dh * s + Vector((0, 0, z - A.z))
    def pitch_x(t):  # rotation: nose up before the climb
        return math.radians(5) * sm((t - 1.9) / 0.8) - math.radians(1.0) * sm((t - 4.5) / 1.5)
    fly(eg, pos, [f for f in range(F0 - 1, F1 + 2)], bank_gain=0.0, pitch_extra=lambda t: -pitch_x(t))
    spin_props(eg, frames)
    cam = camera(42)
    for f in frames:
        t = f / FPS
        # camera: low, 260 m off the runway's south side near the east end, slow lateral dolly east and rise
        # tracking car alongside: 48 m off the left wing, slightly ahead, low; it slows after lift-off so the bomber climbs away
        pv = pos(t); s_cam = s_start + v0 * t + 0.5 * a_roll * min(t, 3.6) ** 2 + (a_roll * 3.6) * max(0, t - 3.6) - 9.0 * max(0, t - 3.6) ** 2 * 0.5
        eye = A + dh * (s_cam + 55) - side * 92 + Vector((0, 0, 0)); eye.z = ground_s(s_cam + 55) + 7.2 + 16 * sm((t - 3.5) / 3)
        tgt = pv + dh * 4 + Vector((0, 0, 1.5))
        r = look_rot(eye, tgt); key_obj(cam, f, eye, r)
    EXP = 0.9; LOOK = 'AgX - Medium High Contrast'

elif SHOT == 's2':
    # IWO JIMA, ~05:55, rendezvous at dawn. Formation passes over the island heading for Japan (330 deg) at ~2,800 m.
    world_sky(sun_el=4.0, sun_az=72, strength=0.35, air=1.6, dust=2.2, sun_energy=3.2, sun_col=(1, .72, .45))
    W = island('iwo', (141.2899, 24.7516))   # origin: Mount Suribachi
    add_plane('ocean', 600000, -2.5, mat_ocean())
    cloud_deck(1300, layers=1, cover=0.58, scale=4.5e-4, tint=(1, .9, .8), sharp=0.05)
    HDG = math.radians(90 - 330); fwd = Vector((math.cos(HDG), math.sin(HDG), 0)); rgt = Vector((fwd.y, -fwd.x, 0))
    V = 96.0; ALT = 2800
    start = Vector((2500, -2600, 0)) - fwd * 0   # passes just east of Suribachi
    def lead(t): return start + fwd * (V * (t - 4)) + Vector((0, 0, ALT))
    eg, _ = b29.build('EnolaGay'); ga, _ = b29.build('GreatArtiste', tail_mark=True); ne, _ = b29.build('NecessaryEvil', tail_mark=True)
    fly(eg, lead, range(F0 - 1, F1 + 2))
    fly(ga, lambda t: lead(t) - fwd * 55 + rgt * 48 + Vector((0, 0, 8 + 2 * math.sin(t * .7))), range(F0 - 1, F1 + 2))
    fly(ne, lambda t: lead(t) - fwd * 110 - rgt * 52 + Vector((0, 0, -6 + 2 * math.sin(t * .5 + 1))), range(F0 - 1, F1 + 2))
    for p in (eg, ga, ne): spin_props(p, frames)
    cam = camera(40)
    for f in frames:
        t = f / FPS; u = sm(t / 8)
        eye = lead(t) - fwd * lerp(230, 170, u) - rgt * lerp(95, 60, u) + Vector((0, 0, lerp(70, 45, u)))
        tgt = lead(t) - fwd * 40 + fwd * lerp(60, 160, u) + Vector((0, 0, lerp(-70, -40, u)))
        key_obj(cam, f, eye, look_rot(eye, tgt))
    EXP = 0.2

elif SHOT in ('s3', 's4', 's5', 's6', 'd1'):
    import city
    if SHOT == 'd1':
        C = city.build(sc, BLD=os.path.join(HERE, 'nobuild.json'), GROUND='ground_col.jpg', REGION='region_col.jpg', HAZE=(0.60, 0.67, 0.76, 1))
    else:
        C = city.build(sc)
    sun = world_sky(sun_el=34, sun_az=97, strength=0.2, air=1.2, dust=1.6); EXP = -3.0
    # Aioi Bridge aim point, bomb run heading 264 deg, release 08:15:17 at 9,470 m, 43 s fall to 600 m
    AIM = Vector((*C['to_xy'](*C['merc'](132.4528, 34.3955)), 0))
    HDG = math.radians(90 - 264); fwd = Vector((math.cos(HDG), math.sin(HDG), 0)); rgt = Vector((fwd.y, -fwd.x, 0))
    V = 147.0; ALT = 9470.0; TFALL = 43.0
    # bomb forward travel with drag ~ 4.6 km -> release point east of the aim
    REL = AIM - fwd * 4600 + Vector((0, 0, ALT))
    R_E = 6371000.0
    # outer Japan (z8) and a curved sea, so the horizon from 9,470 m is the real one ~350 km away
    dem8 = np.load(os.path.join(HERE, 'data', 'japan_dem_z8.npy')); H8, W8 = dem8.shape; st8 = 4
    RG = json.load(open(os.path.join(HERE, 'region.json')))
    v8, uv8 = [], []
    cols8, rows8 = W8 // st8 + 1, H8 // st8 + 1
    for j in range(rows8):
        for i in range(cols8):
            jj, ii = min(j * st8, H8 - 1), min(i * st8, W8 - 1)
            px, py = (219 * 256 + ii) * 128, (99 * 256 + jj) * 128
            x, y = C['to_xy'](px, py); z = max(float(dem8[jj, ii]), -30.0) - (x * x + y * y) / (2 * R_E)
            rx, ry = px / 16, py / 16   # z11 px
            if RG['x0'] + 40 < rx < RG['x0'] + RG['W'] - 40 and RG['y0'] + 40 < ry < RG['y0'] + RG['H'] - 40: z -= 400
            v8.append((x, y, z)); uv8.append((ii / W8, 1 - jj / H8))
    f8 = [(r * cols8 + c, r * cols8 + c + 1, (r + 1) * cols8 + c + 1, (r + 1) * cols8 + c) for r in range(rows8 - 1) for c in range(cols8 - 1)]
    me8 = bpy.data.meshes.new('japan'); me8.from_pydata(v8, [], f8); me8.update()
    ul8 = me8.uv_layers.new(name='UVMap'); lp = np.zeros(len(me8.loops), np.int32); me8.loops.foreach_get('vertex_index', lp); ul8.data.foreach_set('uv', np.array(uv8, np.float32)[lp].ravel())
    for p_ in me8.polygons: p_.use_smooth = True
    mj = bpy.data.materials.new('japan'); mj.use_nodes = True; nt = mj.node_tree; bs = nt.nodes['Principled BSDF']
    tx = nt.nodes.new('ShaderNodeTexImage'); tx.image = bpy.data.images.load(os.path.join(HERE, 'data', 'japan_col_z8.png' if SHOT == 'd1' else 'japan1945_z8.png')); tx.image.alpha_mode = 'STRAIGHT'; tx.interpolation = 'Cubic'
    nt.links.new(tx.outputs['Color'], bs.inputs['Base Color']); nt.links.new(tx.outputs['Alpha'], bs.inputs['Alpha']); bs.inputs['Roughness'].default_value = .9
    oj = bpy.data.objects.new('japan', me8); oj.data.materials.append(mj); sc.collection.objects.link(oj)
    # curved sea
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=400, y_subdivisions=400, size=1400000); sea = bpy.context.active_object
    for v_ in sea.data.vertices: v_.co.z = -2.0 - (v_.co.x ** 2 + v_.co.y ** 2) / (2 * R_E)
    sea.data.materials.append(mat_ocean('sea', deep=(0.022, 0.024, 0.026), scale=0.002, bumpk=0.08)); sea.data.materials[0].node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.32
    for p_ in sea.data.polygons: p_.use_smooth = True
    if os.environ.get('NOJAPAN'): bpy.data.objects.remove(oj)
    if not os.environ.get('NOCLOUD'):
        if SHOT == 'd1': cloud_deck(2600, layers=1, cover=0.68, scale=3.0e-4, dens=0.9, sharp=0.06, size=140000)   # under 3/10 over the city (Straight Flush)
        else: cloud_deck(2600, layers=1, cover=0.70, scale=2.4e-4, dens=0.95, sharp=0.04, size=140000)
    if SHOT == 's3':
        # approach: formation 30 km out, camera above and behind, the city and the bay ahead
        T_REL = 20.0   # seconds (shot time) when release would occur
        def lead(t): return REL - fwd * V * (T_REL - t)
        eg, _ = b29.build('EnolaGay'); ga, _ = b29.build('GreatArtiste'); ne, _ = b29.build('NecessaryEvil')
        fly(eg, lead, range(F0 - 1, F1 + 2))
        fly(ga, lambda t: lead(t) - fwd * 90 + rgt * 70 + Vector((0, 0, 15)), range(F0 - 1, F1 + 2))
        fly(ne, lambda t: lead(t) - fwd * 420 - rgt * 120 + Vector((0, 0, -20)), range(F0 - 1, F1 + 2))
        for p in (eg, ga, ne): spin_props(p, frames)
        cam = camera(38)
        for f in frames:
            t = f / FPS; u = sm(t / 8)
            eye = lead(t) - fwd * lerp(240, 150, u) + rgt * lerp(-90, -50, u) + Vector((0, 0, lerp(105, 55, u)))
            tgt = lead(t) + fwd * lerp(2600, 5200, u) + Vector((0, 0, -lerp(1500, 2600, u)))
            key_obj(cam, f, eye, look_rot(eye, tgt))
    elif SHOT == 's4':
        # the drop: doors open, bomb away at 2.0 s, Enola Gay lurches up and rolls into the 155 deg diving right turn
        TR = 2.0
        # integrate the 155 deg right turn: bank in over 2.5 s to a 1,600 m radius, slight descent
        _tr = {}
        def _build_turn():
            dt = 1 / 240; t = -2.0; p = REL + fwd * V * (t - TR); psi = HDG; z = REL.z; out = []
            while t < 12:
                w = (V / 1600.0) * sm((t - (TR + 1.0)) / 2.5)
                psi -= w * dt
                if t > TR: z += (9 * (sm((t + dt - TR) / .6) - sm((t - TR) / .6))) - 10 * sm((t - TR - 1.5) / 2) * dt
                p = p + Vector((math.cos(psi), math.sin(psi), 0)) * V * dt; p.z = z
                out.append((t, p.copy())); t += dt
            return out
        TURN = _build_turn()
        def lead(t):
            i = min(max(int((t + 2.0) * 240), 0), len(TURN) - 1); return TURN[i][1].copy()
        eg, doors = b29.build('EnolaGay')
        fly(eg, lead, range(F0 - 1, F1 + 2), bank_gain=1.0, max_bank=60, max_roll_rate=30)
        spin_props(eg, frames)
        for piv, s_ in doors:
            piv.rotation_mode = 'XYZ'
            for f in frames:
                t = f / FPS; a = math.radians(85) * sm((t - 0.2) / 0.9) * (1 - sm((t - 3.5) / 1.0))
                piv.rotation_euler = (s_ * a, 0, 0); piv.keyframe_insert('rotation_euler', frame=f)
        lb = b29.little_boy()
        lb.rotation_mode = 'XYZ'
        for f in frames:
            t = f / FPS
            if t < TR:   # in the bay
                M = eg.matrix_world.copy() if False else None
            u = max(0, t - TR)
            p = REL + fwd * (V * (t - TR) - 0.5 * 0.9 * u * u) + Vector((0, 0, -0.5 * G0 * u * u - 1.6))
            if t < TR: p = lead(t) + fwd * 3.2 + Vector((0, 0, -1.6))
            pitch = math.radians(2 + 22 * sm(u / 4.0))
            key_obj(lb, f, p, Euler((0, pitch, HDG), 'XYZ'))
        # The Great Artiste behind, releasing three instrument canisters on parachutes at 2.0 s
        ga, _ = b29.build('GreatArtiste')
        fly(ga, lambda t: lead(min(t, TR)) + fwd * V * max(0, t - TR) - fwd * 220 + rgt * 120 + Vector((0, 0, 25)) if t < TR + 1.4 else
            lead(TR) + fwd * V * (t - TR) - fwd * 220 + rgt * (120 - 160 * sm((t - TR - 1.4) / 3)) + Vector((0, 0, 25)), range(F0 - 1, F1 + 2))
        spin_props(ga, frames)
        WH = b29.flat('chute', (.85, .82, .74), .9)
        for k in range(3):
            bpy.ops.mesh.primitive_uv_sphere_add(radius=4.5, segments=16, ring_count=8); ch = bpy.context.active_object; ch.scale = (1, 1, .45); ch.data.materials.append(WH)
            for f in frames:
                t = f / FPS; u = max(0, t - TR - .2 - .25 * k)
                base = lead(TR) - fwd * 220 + rgt * 120 + Vector((0, 0, 20)) + fwd * V * (t - TR) * math.exp(-u * 0.9) * (1 if t > TR else 1)
                p = (lead(min(t, TR)) - fwd * 220 + rgt * 120 + Vector((0, 0, 18))) + fwd * V * (1 - math.exp(-u * 1.2)) / 1.2 + Vector((0, 0, -8 * u)) + rgt * (k - 1) * 18
                ch.location = p if t > TR + .2 + .25 * k else Vector((0, 0, -9999)); ch.keyframe_insert('location', frame=f)
        cam = camera(20)
        def bombp(t):
            u = max(0, t - TR); return REL + fwd * (V * (t - TR) - 0.5 * 0.9 * u * u) + Vector((0, 0, -0.5 * G0 * u * u - 1.6))
        for f in frames:
            t = f / FPS
            # high chase: above and slightly behind-left on the bomb-run line, looking steeply down past the bomber at the city
            base = REL + fwd * V * (t - TR)
            eye = base - fwd * 58 - rgt * 22 + Vector((0, 0, 72 + 10 * sm((t - 3) / 5)))
            w = sm((t - TR - 0.6) / 3.0)
            tg = (lead(t) + fwd * 40 + Vector((0, 0, -70))).lerp(bombp(t) + Vector((0, 0, -60)), w * 0.85)
            key_obj(cam, f, eye, look_rot(eye, tg))
    elif SHOT == 's5':
        # the fall: camera rides above and behind Little Boy, the city opens below (screen time compresses 43 s)
        lb = b29.little_boy(); lb.rotation_mode = 'XYZ'
        def bomb(tau):   # real fall seconds: 8,870 m in 43 s, ~4.6 km forward travel
            u = min(max(tau, 0), 43.0) / 43.0
            return REL + fwd * 4600 * (1 - (1 - u) ** 1.8) + Vector((0, 0, -8870 * u ** 1.45))
        def tau_of(t): return 41.0 * sm(t / 7.0) ** 0.85
        for f in frames:
            t = f / FPS; tau = tau_of(t); p = bomb(tau)
            v = bomb(tau + .05) - bomb(tau - .05)
            pitch = -math.atan2(v.z, max(1e-3, v.x * fwd.x + v.y * fwd.y))
            key_obj(lb, f, p, Euler((math.sin(t * 1.3) * .03, pitch, HDG), 'XYZ'))
        cam = camera(35)
        for f in frames:
            t = f / FPS; tau = tau_of(t); p = bomb(tau)
            # ride with the bomb, then let it go: the camera brakes and the bomb drops away toward the city
            tc = tau
            pc = bomb(tc)
            eye = pc - fwd * 9 + rgt * 2.5 + Vector((0, 0, 6))
            tgt = p + fwd * 1 + Vector((0, 0, -1.5))
            key_obj(cam, f, eye, look_rot(eye, tgt))
    elif SHOT == 'd1':
        # ONE continuous shot: ride beside the Enola Gay, bomb away, the bomber rolls into its 155 deg escape turn and leaves frame,
        # the camera lets the plane go and stays with Little Boy as it falls toward the city (43 s compressed into ~6 s)
        TR = 1.6
        T1 = TR + 0.8; TE = 7.7
        def phys(t):   # seconds since release, real time first, then a long speed ramp
            if t <= T1: return t - TR
            x = (t - T1) / (TE - T1); return (T1 - TR) + (t - T1) + 24.0 * min(x, 1.2) ** 2.4
        # bomb fall with drag, solved to 8,870 m in 43 s and ~4.6 km forward throw
        _ts = np.linspace(0, 45, 4501); dt_ = _ts[1]
        vt = 330.0; kq = G0 / vt ** 2; vz = 0.0; z = 0.0; Z_ = []
        for _ in _ts: Z_.append(z); vz += (G0 - kq * vz * vz) * dt_; z += vz * dt_
        Z_ = np.array(Z_); Z_ *= 8870.0 / np.interp(43.0, _ts, Z_)
        cdr = 0.0185; X_ = 147.0 / cdr * (1 - np.exp(-cdr * _ts)); X_ *= 4600.0 / np.interp(43.0, _ts, X_)
        def bombp(tau):
            if tau <= 0: return lead_raw(tau) + Vector((0, 0, -1.8)) + fwd * 2.5
            return lead_raw(0.0) + fwd * (2.5 + float(np.interp(tau, _ts, X_))) + Vector((0, 0, -1.8 - float(np.interp(tau, _ts, Z_))))   # continuous with the in-bay position (was a 2.5 m jump at release)
        _turn = {}
        def _build_turn():
            dt = 1 / 120; t = -3.0; p = REL - fwd * V * 3.0; psi = HDG; z = REL.z; out = []
            while t < 50:
                w = (V / 1600.0) * sm((t - 0.8) / 2.5)
                psi -= w * dt
                if t > 0: z += (6 * (sm((t + dt) / 1.6) - sm(t / 1.6))) - 10 * sm((t - 1.5) / 2) * dt   # softer lift after release: the 0.6 s lurch nodded the nose 10 deg
                p = p + Vector((math.cos(psi), math.sin(psi), 0)) * V * dt; p.z = z
                out.append(p.copy()); t += dt
            return out
        TURN = _build_turn()
        def lead_raw(tau):   # interpolate between path samples: the old int index snapped the bomber up to 0.75 m per frame (visible jitter)
            x = min(max((tau + 3.0) * 120, 0.0), len(TURN) - 1.001); i = int(x); a = x - i
            return TURN[i].lerp(TURN[i + 1], a)
        def lead(t): return lead_raw(phys(t))
        eg, doors = b29.build('EnolaGay')
        fly(eg, lead, range(F0 - 1, F1 + 2), bank_gain=1.0, max_bank=60, max_roll_rate=30)
        spin_props(eg, frames)
        for piv, s_ in doors:
            piv.rotation_mode = 'XYZ'
            for f in frames:
                t = f / FPS; a = math.radians(85) * sm((t - 0.1) / 0.8) * (1 - sm((t - 3.0) / 1.0))
                piv.rotation_euler = (s_ * a, 0, 0); piv.keyframe_insert('rotation_euler', frame=f)
        ga, _ = b29.build('GreatArtiste')
        fly(ga, lambda t: lead_raw(min(phys(t), 0.0)) + fwd * V * max(0, phys(t)) - fwd * 260 + rgt * 150 + Vector((0, 0, 30)) - rgt * 400 * sm((phys(t) - 1.0) / 6.0), range(F0 - 1, F1 + 2))
        spin_props(ga, frames)
        lb = b29.little_boy(); lb.rotation_mode = 'XYZ'
        for f in frames:
            t = f / FPS; tau = phys(t); p = bombp(tau)
            if tau <= 0:
                pitch = 0.0
            else:
                v = bombp(tau + .05) - bombp(max(tau - .05, 1e-3))
                pitch = -math.atan2(v.z, max(1e-3, v.x * fwd.x + v.y * fwd.y))
            wob = .04 * math.sin(t * 3.1) * sm(tau / 1.5)
            key_obj(lb, f, p, Euler((wob, pitch, HDG), 'XYZ'))
        cam = camera(30)
        AIMG = AIM + Vector((0, 0, 0)); EYES = []; TGS = []; BPS = []
        for f in frames:
            t = f / FPS; tau = phys(t)
            # A: chase beside the bomber, looking down past it toward the city ahead
            pa = lead_raw(min(tau, 0.25))
            eyeA = pa - fwd * 62 - rgt * 30 + Vector((0, 0, 24)) + fwd * V * max(0, tau - 0.25)
            tgA = lead_raw(min(tau, 0.25)) + fwd * 120 + rgt * 8 + Vector((0, 0, -62)) + fwd * V * max(0, tau - 0.25)
            # B: let the bomber go; ride behind and above Little Boy, slowly losing ground so the city opens up below it
            bp = bombp(tau)
            lag = 1.0 + 0.9 * sm((t - 3.0) / 4.7)
            back = (bp - AIMG).normalized()
            Db = 12 + 14 * sm((t - 3.0) / 4.7); eyeB = bp + back * Db - rgt * Db * .55 + fwd * Db * .25
            tgB = bp + (AIMG - bp).normalized() * Db * .4
            w = sm((t - TR - 0.15) / 2.4)
            eye = eyeA.lerp(eyeB, w); tg = tgA.lerp(tgB, w)
            cam.data.lens = 32 + 4 * sm((t - 3.5) / 4.0); cam.data.keyframe_insert('lens', frame=f)
            EYES.append(eye - bp); TGS.append(tg - bp); BPS.append(bp.copy())
        # smooth the camera offset from the bomb (gaussian, 4 frames) so the A to B hand-off has no kinks
        from scipy.ndimage import gaussian_filter1d as _g
        _E = _g(np.array([list(v) for v in EYES]), 4, axis=0, mode='nearest'); _T = _g(np.array([list(v) for v in TGS]), 4, axis=0, mode='nearest')
        for k, f in enumerate(frames):
            e_ = BPS[k] + Vector(_E[k]); key_obj(cam, f, e_, look_rot(e_, BPS[k] + Vector(_T[k])))
        EXP = -3.0
    elif SHOT == 's6':
        # 40 s after release: behind the Enola Gay, already turned to 059 deg, looking back past the tail at the city
        Rr = 1600.0
        c = REL + fwd * V * 1.2 + rgt * Rr
        HD2 = math.radians(90 - (264 + 155)); f2 = Vector((math.cos(HD2), math.sin(HD2), 0))
        exitp = c + Vector((math.cos(HD2 + math.pi / 2), math.sin(HD2 + math.pi / 2), 0)) * 0
        P0 = REL + fwd * V * 1.2 + rgt * 2 * Rr * 0.9 + f2 * V * 18 + Vector((0, 0, -300))
        def lead(t): return P0 + f2 * V * t
        eg, _ = b29.build('EnolaGay'); fly(eg, lead, range(F0 - 1, F1 + 2)); spin_props(eg, frames)
        ga, _ = b29.build('GreatArtiste'); fly(ga, lambda t: lead(t) - f2 * 500 + Vector((-f2.y, f2.x, 0)) * 200 + Vector((0, 0, 60)), range(F0 - 1, F1 + 2)); spin_props(ga, frames)
        cam = camera(28)
        GZ = Vector((*C['to_xy'](*C['merc'](132.4550, 34.3944)), 600))
        for f in frames:
            t = f / FPS
            eye = lead(t) + f2 * 95 + Vector((-f2.y, f2.x, 0)) * 30 + Vector((0, 0, 62))
            d1 = (lead(t) - eye).normalized(); d2 = (GZ - eye).normalized()
            tgt = eye + (d1 + d2 * 1.2).normalized() * 1000
            key_obj(cam, f, eye, look_rot(eye, tgt))

linearize()
if os.environ.get('DBG'):
    for f in (ONLY or [F0]):
        sc.frame_set(f); print('DBG', f, [tuple(round(v,1) for v in o.matrix_world.translation) for o in bpy.data.objects if o.name in ('EnolaGay','cam')], flush=True)
# ---------------------------------------------------------------- render
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = SAMPLES; sc.cycles.use_denoising = True
try: sc.cycles.denoiser = 'OPENIMAGEDENOISE'
except Exception: pass
sc.cycles.max_bounces = 4; sc.cycles.transparent_max_bounces = 16
sc.render.resolution_x, sc.render.resolution_y = RW, RH
sc.render.use_motion_blur = True; sc.render.motion_blur_shutter = 0.35
sc.view_settings.view_transform = 'AgX'
try: sc.view_settings.look = LOOK
except Exception: pass
sc.view_settings.exposure = float(arg('--exp', 1, str(EXP)))
sc.render.image_settings.file_format = 'JPEG'; sc.render.image_settings.quality = 92
os.makedirs(OUT, exist_ok=True)
if os.environ.get('DUMP'):
    import json as _j; out = []
    for f in frames:
        sc.frame_set(f); c = sc.camera.matrix_world; e = bpy.data.objects.get('EnolaGay')
        out.append([list(c.translation), list(c.to_euler()), list(e.matrix_world.translation) if e else None, list(e.matrix_world.to_euler()) if e else None])
    _j.dump(out, open(os.environ['DUMP'], 'w')); sys.exit(0)
for f in (ONLY or frames):
    sc.frame_set(f); sc.render.filepath = os.path.join(OUT, f'f{f:04d}.jpg')
    bpy.ops.render.render(write_still=True); print('rendered', SHOT, f, flush=True)
