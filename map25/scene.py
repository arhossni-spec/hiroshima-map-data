"""2.5D documentary map film: Tinian -> Iwo Jima -> Hiroshima, one continuous smooth camera. Units: km (web-mercator, equator scale).
python3 scene.py --frames A B [--res W H] [--samples N] [--out dir] [--only f,f]"""
import bpy, json, math, os, sys
import numpy as np
from mathutils import Vector, Euler
HERE = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
def arg(n, k=1, d=None):
    if n in args:
        i = args.index(n); v = args[i + 1:i + 1 + k]; return v if k > 1 else v[0]
    return d
F0, F1 = [int(v) for v in arg('--frames', 2, ['0', '0'])]
ONLY = [int(v) for v in arg('--only', 1, '').split(',') if v]
RW, RH = [int(v) for v in arg('--res', 2, ['960', '540'])]
SAMPLES = int(arg('--samples', 1, '24')); OUT = arg('--out', 1, os.path.join(HERE, 'out'))
FPS = 30; DUR = 42.0; NF = int(DUR * FPS)
K = 40075.016 / 256.0; EXAG = 1.6
def ll(lon, lat):
    mx = (lon + 180) / 360 * 256; my = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 256
    return Vector((mx * K, -my * K, 0.0))
def sm(x): x = min(1.0, max(0.0, x)); return x * x * x * (x * (6 * x - 15) + 10)
def lerp(a, b, t): return a + (b - a) * t
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.render.fps = FPS
L = json.load(open(os.path.join(HERE, 'layers.json')))

# ------------------------------------------------------------------ map layers
def layer(name, h, hz, hX0, hY0, step, tex, zoff, feather, hole=None):
    rows, cols = h.shape; s = 2.0 ** hz
    xs = (hX0 + np.arange(cols) * step) / s * K; ys = -(hY0 + np.arange(rows) * step) / s * K
    X, Y = np.meshgrid(xs, ys); Z = np.maximum(h, 0) / 1000.0 * EXAG + zoff
    if hole is not None:
        x0_, y0_, x1_, y1_ = hole; inside = (X > x0_) & (X < x1_) & (Y > y0_) & (Y < y1_); Z = np.where(inside, Z - 3.0, Z)
    verts = np.stack([X, Y, Z], -1).reshape(-1, 3)
    i = np.arange(rows - 1)[:, None] * cols + np.arange(cols - 1)[None, :]
    faces = np.stack([i, i + 1, i + 1 + cols, i + cols], -1).reshape(-1, 4)
    me = bpy.data.meshes.new(name); me.vertices.add(len(verts)); me.vertices.foreach_set('co', verts.ravel())
    me.loops.add(faces.size); me.loops.foreach_set('vertex_index', faces.ravel())
    me.polygons.add(len(faces)); me.polygons.foreach_set('loop_start', np.arange(0, faces.size, 4)); me.polygons.foreach_set('loop_total', np.full(len(faces), 4))
    me.update(); me.polygons.foreach_set('use_smooth', np.ones(len(faces), bool))
    u = (np.arange(cols) / (cols - 1))[None, :].repeat(rows, 0); v = 1 - (np.arange(rows) / (rows - 1))[:, None].repeat(cols, 1)
    uv = np.stack([u, v], -1).reshape(-1, 2)
    ul = me.uv_layers.new(name='UVMap'); lp = np.zeros(len(me.loops), np.int32); me.loops.foreach_get('vertex_index', lp)
    ul.data.foreach_set('uv', uv[lp].astype(np.float32).ravel())
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; bs = nt.nodes['Principled BSDF']
    tx = nt.nodes.new('ShaderNodeTexImage'); tx.image = bpy.data.images.load(os.path.join(HERE, tex)); tx.interpolation = 'Cubic'; tx.extension = 'EXTEND'
    nt.links.new(tx.outputs['Color'], bs.inputs['Base Color']); bs.inputs['Roughness'].default_value = 1.0
    try: bs.inputs['Specular IOR Level'].default_value = 0.0
    except Exception: pass
    nt.links.new(tx.outputs['Color'], bs.inputs['Emission Color']); bs.inputs['Emission Strength'].default_value = 0.42
    if feather > 0:
        uvn = nt.nodes.new('ShaderNodeUVMap'); sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(uvn.outputs['UV'], sep.inputs['Vector'])
        def edge(sock):
            a1 = nt.nodes.new('ShaderNodeMath'); a1.operation = 'PINGPONG'; a1.inputs[1].default_value = 0.5; nt.links.new(sock, a1.inputs[0]); return a1.outputs[0]
        mn = nt.nodes.new('ShaderNodeMath'); mn.operation = 'MINIMUM'; nt.links.new(edge(sep.outputs['X']), mn.inputs[0]); nt.links.new(edge(sep.outputs['Y']), mn.inputs[1])
        mr = nt.nodes.new('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 0.0; mr.inputs['From Max'].default_value = feather
        nt.links.new(mn.outputs[0], mr.inputs['Value']); nt.links.new(mr.outputs['Result'], bs.inputs['Alpha'])
    o = bpy.data.objects.new(name, me); o.data.materials.append(m); sc.collection.objects.link(o); return o
def sub(a, k): return a[::k, ::k]
def ext(l, hz, step, rows, cols, m=0.12):
    s_ = 2.0 ** hz; xa = l['hX0'] / s_ * K; xb = (l['hX0'] + cols * step) / s_ * K; ya = -(l['hY0'] + rows * step) / s_ * K; yb = -l['hY0'] / s_ * K
    dx, dy = (xb - xa) * m, (yb - ya) * m; return (xa + dx, ya + dy, xb - dx, yb - dy)
_h1 = np.load(os.path.join(HERE, 'L1_h.npy')); _h2 = np.load(os.path.join(HERE, 'L2_h.npy'))
HOLE1 = ext(L['L1'], 7, 1, *_h1.shape); HOLE2 = ext(L['L2'], 11, 4, *_h2.shape)
l0 = L['L0']; layer('L0', sub(np.load(os.path.join(HERE, 'L0_h.npy')), 2), 6, l0['hX0'], l0['hY0'], 2, 'L0.jpg', 0.0, 0.05, HOLE1)
l1 = L['L1']; layer('L1', np.load(os.path.join(HERE, 'L1_h.npy')), 7, l1['hX0'], l1['hY0'], 1, 'L1.jpg', 0.02, 0.06, HOLE2)
l2 = L['L2']; layer('L2', np.load(os.path.join(HERE, 'L2_h.npy')), 11, l2['hX0'], l2['hY0'], 4, 'L2.jpg', 0.04, 0.06)
# endless ocean around the Pacific layer
bpy.ops.mesh.primitive_plane_add(size=40000, location=(ll(135, 25).x, ll(135, 25).y, -0.05)); oc = bpy.context.active_object
mo = bpy.data.materials.new('ocean'); mo.use_nodes = True; ntm = mo.node_tree
for nd in list(ntm.nodes): ntm.nodes.remove(nd)
em = ntm.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (0.0045, 0.0095, 0.019, 1); em.inputs['Strength'].default_value = 1.0
om = ntm.nodes.new('ShaderNodeOutputMaterial'); ntm.links.new(em.outputs[0], om.inputs['Surface']); oc.data.materials.append(mo)

# ------------------------------------------------------------------ light + world
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
w.node_tree.nodes['Background'].inputs['Color'].default_value = (0.75, 0.78, 0.82, 1); w.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.35
sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')); sc.collection.objects.link(sun)
sun.data.energy = 2.2; sun.data.angle = math.radians(4); sun.rotation_euler = (math.radians(38), 0, math.radians(135))   # from the north-west

# ------------------------------------------------------------------ route and timing
TIN = (145.635, 15.07); IWO = (141.32, 24.78); HYP = (132.4550, 34.3944); AIM = (132.4528, 34.3955)
ROUTE = [TIN, (144.2, 18.6), IWO, (139.0, 28.4), (135.6, 31.9), (134.05, 33.6), (133.30, 34.32), (132.78, 34.39), AIM]
P = [ll(*p) for p in ROUTE]
def catmull(Pts, u):
    n = len(Pts) - 1; s = min(max(u, 0), 1) * n; i = min(int(s), n - 1); t = s - i
    p1, p2 = Pts[i], Pts[i + 1]; p0 = Pts[i - 1] if i > 0 else p1 - (p2 - p1); p3 = Pts[i + 2] if i + 2 <= n else p2 + (p2 - p1)
    t2, t3 = t * t, t * t * t
    return 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)
us = np.linspace(0, 1, 20001); pts = [catmull(P, u) for u in us]
cum = np.concatenate([[0], np.cumsum([(b - a).length for a, b in zip(pts, pts[1:])])]); RL = cum[-1]
def at_s(s):
    u = float(np.interp(min(max(s, 0), RL), cum, us)); return catmull(P, u)
s_iwo = float(np.interp(0, [0], [0]))
def nearest_s(pt):
    d = [((p - pt).length) for p in pts[::20]]; return cum[::20][int(np.argmin(d))]
S_IWO = nearest_s(P[2])
T_TAKE, T_REL, T_FLASH = 2.0, 30.0, 35.0
# camera distance (km) keyed in time; plane ground speed follows it so the plane keeps a steady screen speed
DK = [(0, 4300), (3, 3800), (8, 2600), (12, 2300), (17, 1900), (21, 1100), (24.5, 380), (27, 110), (29.5, 34), (32, 24), (36, 21), (DUR, 22)]
TILT = [(0, 8), (8, 14), (17, 22), (24, 38), (28, 50), (32, 54), (DUR, 56)]
def keyed(kk, t):
    xs = [k[0] for k in kk]; ys = [k[1] for k in kk]; return float(np.interp(t, xs, ys))
tt = np.arange(NF + 60) / FPS
from scipy.ndimage import gaussian_filter1d
Dlog = gaussian_filter1d(np.array([math.log(keyed(DK, t)) for t in tt]), 1.0 * FPS, mode='nearest'); D = np.exp(Dlog)
TL = gaussian_filter1d(np.array([keyed(TILT, t) for t in tt]), 1.0 * FPS, mode='nearest')
# plane progress: speed ~ D^0.9, eased take-off, arrives at the end of the route exactly at T_REL
speed = np.array([sm((t - T_TAKE) / 2.5) * (D[i] ** 0.9) if t <= T_REL else 0 for i, t in enumerate(tt)])
s_arr = np.cumsum(speed) / FPS; s_arr *= RL / s_arr[int(T_REL * FPS)]; s_arr = np.minimum(s_arr, RL)
# after release: 155 deg diving right turn away from the city (stylised scale: planes are icons)
def plane_pos(fi, lag=0.0, side=0.0):
    fi = min(max(fi, 0), len(tt) - 1); t = tt[fi]
    if t <= T_REL:
        s = max(0.0, s_arr[fi] - lag)
        p = at_s(s); p2 = at_s(min(RL, s + max(0.5, 0.01 * D[fi])))
        fwd = (p2 - p).normalized() if (p2 - p).length > 1e-6 else Vector((-1, 0, 0))
        return p + Vector((-fwd.y, fwd.x, 0)) * side, fwd
    # turn: constant screen-scale speed, heading rotates 155 deg to the right over 3 s
    p = at_s(RL); fwd0 = (at_s(RL) - at_s(RL - 1.0)).normalized(); v = 1.2   # km per second of screen time at this zoom
    q = Vector(p); hd = math.atan2(fwd0.y, fwd0.x); dt = 1 / FPS; tcur = T_REL
    while tcur < t:
        rate = math.radians(155) / 3.0 * sm((tcur - T_REL - .4) / .8)
        if tcur - T_REL > 3.4: rate = 0
        hd -= rate * dt; q += Vector((math.cos(hd), math.sin(hd), 0)) * v * dt; tcur += dt
    fwd = Vector((math.cos(hd), math.sin(hd), 0))
    return q + Vector((-fwd.y, fwd.x, 0)) * side, fwd

# ------------------------------------------------------------------ aircraft icons (procedural B-29, flat white)
sys.path.insert(0, HERE); import b29
def iconize(root):
    W_ = bpy.data.materials.get('icon') or bpy.data.materials.new('icon')
    W_.use_nodes = True; bb = W_.node_tree.nodes['Principled BSDF']; bb.inputs['Base Color'].default_value = (0.92, 0.92, 0.9, 1); bb.inputs['Roughness'].default_value = .6
    bb.inputs['Emission Color'].default_value = (1, 1, 1, 1); bb.inputs['Emission Strength'].default_value = 0.25
    OL = bpy.data.materials.get('outline')
    if not OL:
        OL = bpy.data.materials.new('outline'); OL.use_nodes = True; nto = OL.node_tree
        for nd in list(nto.nodes): nto.nodes.remove(nd)
        geo = nto.nodes.new('ShaderNodeNewGeometry'); tr = nto.nodes.new('ShaderNodeBsdfTransparent'); emo = nto.nodes.new('ShaderNodeEmission')
        emo.inputs['Color'].default_value = (0.02, 0.025, 0.03, 1); mx = nto.nodes.new('ShaderNodeMixShader'); ou = nto.nodes.new('ShaderNodeOutputMaterial')
        nto.links.new(geo.outputs['Backfacing'], mx.inputs['Fac']); nto.links.new(tr.outputs[0], mx.inputs[1]); nto.links.new(emo.outputs[0], mx.inputs[2]); nto.links.new(mx.outputs[0], ou.inputs['Surface'])
    for o in bpy.data.objects:
        if o.parent == root or (o.parent and o.parent.parent == root):
            if o.type == 'MESH':
                o.data.materials.clear(); o.data.materials.append(W_); o.data.materials.append(OL)
                try: o.cycles.use_motion_blur = False
                except Exception: pass
            if o.type in ('FONT',) or 'disc' in o.name or 'blades' in o.name or 'frame' in o.name or 'tailglass' in o.name: o.hide_render = True
eg, _ = b29.build('EnolaGay', tail_mark=False); ga, _ = b29.build('GreatArtiste', tail_mark=False); ne, _ = b29.build('NecessaryEvil', tail_mark=False)
for r in (eg, ga, ne): iconize(r)
DK_ = bpy.data.materials.new('halo'); DK_.use_nodes = True; ntd = DK_.node_tree
for nd in list(ntd.nodes): ntd.nodes.remove(nd)
eh = ntd.nodes.new('ShaderNodeEmission'); eh.inputs['Color'].default_value = (0.03, 0.035, 0.045, 1); eh.inputs['Strength'].default_value = 1.0
oh = ntd.nodes.new('ShaderNodeOutputMaterial'); ntd.links.new(eh.outputs[0], oh.inputs['Surface'])
for r in (eg, ga, ne):
    halo = bpy.data.objects.new(r.name + '_halo', None); sc.collection.objects.link(halo); halo.parent = r; halo.scale = (1.09, 1.09, 0.6); halo.location = (0.2, 0, 0)
    for o in list(bpy.data.objects):
        if o.parent == r and o.type == 'MESH' and not o.hide_render:
            d_ = o.copy(); d_.data = o.data.copy(); sc.collection.objects.link(d_); d_.parent = halo
            d_.data.materials.clear(); d_.data.materials.append(DK_); d_.modifiers.clear()
            try: d_.cycles.use_motion_blur = False
            except Exception: pass
for o in list(bpy.data.objects):
    if o.type == 'FONT': o.hide_render = True
lb = b29.little_boy()

# route line (draws itself behind the Enola Gay)
cu = bpy.data.curves.new('route', 'CURVE'); cu.dimensions = '3D'; spl = cu.splines.new('POLY')
RS = np.linspace(0, RL, 1500); spl.points.add(len(RS) - 1)
for i, s in enumerate(RS):
    p = at_s(s); spl.points[i].co = (p.x, p.y, 2.4, 1)
cu.bevel_depth = 3.0; cu.bevel_resolution = 2; cu.use_fill_caps = True
ro = bpy.data.objects.new('route', cu); sc.collection.objects.link(ro); ro.visible_shadow = False
mr_ = bpy.data.materials.new('route'); mr_.use_nodes = True; rb = mr_.node_tree.nodes['Principled BSDF']
rb.inputs['Base Color'].default_value = (0.86, 0.22, 0.12, 1); rb.inputs['Emission Color'].default_value = (0.95, 0.3, 0.15, 1); rb.inputs['Emission Strength'].default_value = 1.4
cu.materials.append(mr_)

# blast: flash sphere + shock ring + 1.6 km ring of total destruction
hyp = ll(*HYP)
bpy.ops.mesh.primitive_uv_sphere_add(radius=1, segments=48, ring_count=24, location=(hyp.x, hyp.y, 0.6 * EXAG)); fb = bpy.context.active_object
mf = bpy.data.materials.new('fire'); mf.use_nodes = True; fbn = mf.node_tree.nodes['Principled BSDF']
fbn.inputs['Base Color'].default_value = (1, .85, .6, 1); fbn.inputs['Emission Color'].default_value = (1, .82, .55, 1); fbn.inputs['Emission Strength'].default_value = 40; fb.data.materials.append(mf)
def ring(name, r, w_, col, strength):
    bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=w_, major_segments=128, minor_segments=8, location=(hyp.x, hyp.y, 0.3)); o = bpy.context.active_object; o.name = name; o.scale.z = 0.15
    m = bpy.data.materials.new(name); m.use_nodes = True; bn = m.node_tree.nodes['Principled BSDF']
    bn.inputs['Base Color'].default_value = (*col, 1); bn.inputs['Emission Color'].default_value = (*col, 1); bn.inputs['Emission Strength'].default_value = strength
    o.data.materials.append(m); return o
shock = ring('shock', 1.0, 0.035, (1, .9, .75), 6)
zone = ring('zone', 1.6, 0.03, (0.9, 0.25, 0.12), 2.5)
# scorch disc that darkens the city after the flash
bpy.ops.mesh.primitive_circle_add(vertices=96, radius=1.0, fill_type='TRIFAN', location=(hyp.x, hyp.y, 0.45)); sd = bpy.context.active_object
ms = bpy.data.materials.new('scorch'); ms.use_nodes = True; sbn = ms.node_tree.nodes['Principled BSDF']
sbn.inputs['Base Color'].default_value = (0.08, 0.05, 0.04, 1); sbn.inputs['Roughness'].default_value = 1
gr = ms.node_tree.nodes.new('ShaderNodeTexGradient'); gr.gradient_type = 'SPHERICAL'
cr = ms.node_tree.nodes.new('ShaderNodeValToRGB'); cr.color_ramp.elements[0].color = (0, 0, 0, 1); cr.color_ramp.elements[1].color = (1, 1, 1, 1); cr.color_ramp.elements[1].position = 0.6
tc = ms.node_tree.nodes.new('ShaderNodeTexCoord'); ms.node_tree.links.new(tc.outputs['Object'], gr.inputs['Vector']); ms.node_tree.links.new(gr.outputs['Fac'], cr.inputs['Fac'])
mul = ms.node_tree.nodes.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'; mul.inputs[1].default_value = 0.0
ms.node_tree.links.new(cr.outputs['Color'], mul.inputs[0]); ms.node_tree.links.new(mul.outputs[0], sbn.inputs['Alpha']); sd.data.materials.append(ms)

# ------------------------------------------------------------------ camera
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.lens = 35; cam.data.sensor_width = 36; cam.data.clip_start = 0.05; cam.data.clip_end = 30000; cam.rotation_mode = 'XYZ'
# look target: the Enola Gay, smoothed; after release it eases onto the hypocentre
tgt = []
for fi in range(len(tt)):
    t = tt[fi]; pp, _ = plane_pos(fi)
    w_ = sm((t - (T_REL - 6)) / 5.0)
    q = pp.lerp(hyp, w_)
    # wide views frame a little ahead of the aircraft
    ahead = plane_pos(min(fi + int(2.5 * FPS), int(T_REL * FPS)))[0] if t < T_REL else hyp
    q = q.lerp(ahead, 0.35 * (1 - w_))
    tgt.append((q.x, q.y))
tgt = np.array(tgt); tgt[:, 0] = gaussian_filter1d(tgt[:, 0], 1.2 * FPS, mode='nearest'); tgt[:, 1] = gaussian_filter1d(tgt[:, 1], 1.2 * FPS, mode='nearest')
HEAD = gaussian_filter1d(np.array([keyed([(0, 0), (20, 0), (28, -12), (DUR, -22)], t) for t in tt]), 1.0 * FPS, mode='nearest')
def cam_at(fi):
    d = D[fi]; th = math.radians(TL[fi]); hd = math.radians(HEAD[fi])
    T = Vector((tgt[fi, 0], tgt[fi, 1], 0.0))
    back = Vector((math.sin(hd), -math.cos(hd), 0))   # camera sits south of the target (north is up), rotated by heading
    eye = T + back * d * math.sin(th) + Vector((0, 0, d * math.cos(th)))
    return eye, T
def key(o, f, loc, rot=None, scale=None):
    o.location = loc; o.keyframe_insert('location', frame=f)
    if rot is not None: o.rotation_euler = rot; o.keyframe_insert('rotation_euler', frame=f)
    if scale is not None: o.scale = scale; o.keyframe_insert('scale', frame=f)
frames = list(range(max(0, F0 - 1), min(NF, F1 + 2)))
labels = {}
for f in frames:
    t = f / FPS; eye, T = cam_at(f)
    key(cam, f, eye, (T - eye).to_track_quat('-Z', 'Y').to_euler())
    sz = 0.055 * D[f] / 43.0     # icon scale: wingspan ~ 3% of the view
    alt = 0.05 * D[f]
    for obj, lag, side, born in [(eg, 0, 0, 0), (ga, 1.1, 1.0, 0.35), (ne, 2.2, -1.0, 0.7)]:
        j = sm((s_arr[f] - S_IWO * 0.75) / (S_IWO * 0.35))           # escorts close into formation by Iwo Jima
        wsp = 0.055 * D[f]
        lagk = lag * wsp * (1 + (1 - j) * 2) if obj is not eg else 0
        sidek = side * wsp * (1.0 + (1 - j) * 1.5) if obj is not eg else 0
        if obj is eg: pp, fw = plane_pos(f)
        else: pp, fw = plane_pos(f, lag=lagk * 1.0, side=sidek)
        if t > T_REL and obj is not eg:
            pe, fe = plane_pos(f); pp = pe - fe * lagk + Vector((-fe.y, fe.x, 0)) * sidek; fw = fe
        hd = math.atan2(fw.y, fw.x)
        # bank from heading rate (smooth: wide window)
        _, f2 = plane_pos(min(f + 6, len(tt) - 1), 0, 0); _, f1 = plane_pos(max(f - 6, 0), 0, 0)
        dh = math.atan2(f1.x * f2.y - f1.y * f2.x, f1.dot(f2))
        bank = max(-1.0, min(1.0, -dh * 2.2))
        vis = 1.0 if (obj is eg or t > born + T_TAKE) else 0.0
        key(obj, f, pp + Vector((0, 0, alt)), Euler((bank, 0, hd), 'XYZ'), (sz * vis, sz * vis, sz * vis))
    # bomb: hidden until release, falls to 600 m over 4.6 s of screen time
    pe, fe = plane_pos(min(f, int(T_REL * FPS)))
    u = max(0.0, min(1.0, (t - T_REL) / (T_FLASH - T_REL)))
    bp = pe.lerp(hyp, sm(u) ** 0.8); bp.z = alt * (1 - u ** 1.6) + 0.6 * EXAG * u ** 1.6
    bs_ = sz * 3.0 if T_REL < t < T_FLASH else 0
    key(lb, f, bp, Euler((0, math.radians(10 + 70 * u), math.atan2(fe.y, fe.x)), 'XYZ'), (bs_, bs_, bs_))
    # route line: drawn up to the plane, thickness follows the zoom
    cu.bevel_factor_end = float(min(1.0, s_arr[min(f, int(T_REL * FPS))] / RL)); cu.keyframe_insert('bevel_factor_end', frame=f)
    cu.bevel_depth = 0.0018 * D[f]; cu.keyframe_insert('bevel_depth', frame=f)
    mr_.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = 1.4 * (1 - sm((t - T_REL - 1) / 2.0))
    mr_.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].keyframe_insert('default_value', frame=f)
    # blast
    a = t - T_FLASH
    fr = 0 if a < 0 else 0.15 + 0.35 * sm(a / 0.4) - 0.3 * sm((a - 0.5) / 2.0)
    key(fb, f, fb.location, None, (fr, fr, fr))
    fbn.inputs['Emission Strength'].default_value = 0 if a < 0 else 60 * math.exp(-a * 1.1) + 3; fbn.inputs['Emission Strength'].keyframe_insert('default_value', frame=f)
    rr = 0.01 if a < 0 else 0.2 + 4.5 * sm(a / 3.5)
    key(shock, f, shock.location, None, (rr, rr, 0.15))
    shock.data.materials[0].node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = 0 if a < 0 else 8 * (1 - sm(a / 3.5))
    shock.data.materials[0].node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].keyframe_insert('default_value', frame=f)
    zs = 0.01 if a < 1.0 else 1.0
    key(zone, f, zone.location, None, (zs * (0.6 + 0.4 * sm((a - 1) / 1.2)),) * 2 + (0.15,))
    zone.data.materials[0].node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = 0 if a < 1 else 2.5 * sm((a - 1) / 1.0)
    zone.data.materials[0].node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].keyframe_insert('default_value', frame=f)
    mul.inputs[1].default_value = 0 if a < 0.2 else 0.85 * sm((a - 0.2) / 2.0); mul.inputs[1].keyframe_insert('default_value', frame=f)
    key(sd, f, sd.location, None, (2.2, 2.2, 1))
    # label anchors for the 2D overlay
    from bpy_extras.object_utils import world_to_camera_view
    sc.frame_set(f) if False else None
    labels[f] = dict(t=t, D=D[f])
# linear keys (all motion is already smooth per frame)
for ob in list(bpy.data.objects) + [cu] + list(bpy.data.materials):
    ad = getattr(ob, 'animation_data', None) or (ob.node_tree.animation_data if hasattr(ob, 'node_tree') and ob.node_tree else None)
    if not ad or not ad.action: continue
    try: fcs = ad.action.fcurves
    except Exception: fcs = [fc for layer_ in ad.action.layers for strip in layer_.strips for cb in strip.channelbags for fc in cb.fcurves]
    for fc in fcs:
        for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
for m in bpy.data.materials:
    if m.node_tree and m.node_tree.animation_data and m.node_tree.animation_data.action:
        a_ = m.node_tree.animation_data.action
        try: fcs = a_.fcurves
        except Exception: fcs = [fc for layer_ in a_.layers for strip in layer_.strips for cb in strip.channelbags for fc in cb.fcurves]
        for fc in fcs:
            for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'

# ------------------------------------------------------------------ render
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = SAMPLES; sc.cycles.use_denoising = True
sc.cycles.max_bounces = 3; sc.cycles.transparent_max_bounces = 12
sc.render.resolution_x, sc.render.resolution_y = RW, RH
sc.render.use_motion_blur = True; sc.render.motion_blur_shutter = 0.4
sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'; sc.view_settings.exposure = 0.0
sc.render.image_settings.file_format = 'JPEG'; sc.render.image_settings.quality = 93
os.makedirs(OUT, exist_ok=True)
from bpy_extras.object_utils import world_to_camera_view
ANCH = {'TINIAN': TIN, 'IWO JIMA': IWO, 'JAPAN': (136.3, 36.6), 'KOREA': (127.6, 36.6), 'CHINA': (121.2, 33.8), 'HIROSHIMA': HYP}
out_lab = {}
for f in (ONLY or range(F0, F1 + 1)):
    sc.frame_set(f)
    out_lab[f] = {n: list(world_to_camera_view(sc, cam, ll(*p) + Vector((0, 0, 0.3)))) for n, p in ANCH.items()}
    out_lab[f]['_eg'] = list(world_to_camera_view(sc, cam, eg.matrix_world.translation))
    sc.render.filepath = os.path.join(OUT, f'f{f:04d}.jpg'); bpy.ops.render.render(write_still=True); print('rendered', f, flush=True)
    json.dump(out_lab, open(os.path.join(OUT, f'labels_{F0:04d}.json'), 'w'))
