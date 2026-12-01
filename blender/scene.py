"""Build a 3D Hiroshima: real terrain (AWS Terrain Tiles), satellite ground (Esri/EOX), OSM buildings.
Run: python3 scene.py --frames a b --out dir --res W H --samples N"""
import bpy, json, math, sys, os, random
import numpy as np

args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
def arg(name, n=1, default=None):
    if name in args:
        i = args.index(name); v = args[i + 1:i + 1 + n]; return v if n > 1 else v[0]
    return default
HERE = os.path.dirname(os.path.abspath(__file__))
BLD = arg('--buildings', 1, os.path.join(HERE, 'buildings.json'))
F0, F1 = [int(v) for v in arg('--frames', 2, ['1', '1'])]
OUT = arg('--out', 1, os.path.join(HERE, 'out'))
RW, RH = [int(v) for v in arg('--res', 2, ['960', '540'])]
SAMPLES = int(arg('--samples', 1, '24'))
SHOT = arg('--shot', 1, 'descent')

G = json.load(open(os.path.join(HERE, 'ground.json')))
dem = np.load(os.path.join(HERE, 'dem.npy'))
HYPO = (132.4550, 34.3944)
Z = G['z']; N = 2 ** Z * 256
def merc(lon, lat):
    return (lon + 180) / 360 * N, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * N
PX0, PY0 = merc(*HYPO)
MPP = 156543.03 * math.cos(math.radians(HYPO[1])) / 2 ** Z
def to_xy(px, py): return ((px - PX0) * MPP, -(py - PY0) * MPP)
def h_at(px, py):  # terrain height at mercator px
    gx = (px - G['x0']) / G['gs']; gy = (py - G['y0']) / G['gs']
    gx = min(max(gx, 0), dem.shape[1] - 1.001); gy = min(max(gy, 0), dem.shape[0] - 1.001)
    ix, iy = int(gx), int(gy); a, b = gx - ix, gy - iy
    return (dem[iy, ix] * (1 - a) + dem[iy, ix + 1] * a) * (1 - b) + (dem[iy + 1, ix] * (1 - a) + dem[iy + 1, ix + 1] * a) * b
EXAG = 1.0

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

# ---------- materials ----------
img = bpy.data.images.load(os.path.join(HERE, 'ground.jpg'))
def haze_mix(nt, col_out):
    """aerial perspective: blend toward a soft blue-grey haze with distance from camera"""
    cam = nt.nodes.new('ShaderNodeCameraData')
    mr = nt.nodes.new('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 4000; mr.inputs['From Max'].default_value = 20000
    mr.inputs['To Min'].default_value = 0.0; mr.inputs['To Max'].default_value = 0.42
    nt.links.new(cam.outputs['View Z Depth'], mr.inputs['Value'])
    mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'
    mix.inputs['B'].default_value = (0.62, 0.70, 0.78, 1)
    nt.links.new(mr.outputs['Result'], mix.inputs['Factor']); nt.links.new(col_out, mix.inputs['A'])
    return mix.outputs['Result']
def ground_mat():
    m = bpy.data.materials.new('ground'); m.use_nodes = True; nt = m.node_tree
    bs = nt.nodes['Principled BSDF']; tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = img; tex.interpolation = 'Cubic'
    cc = nt.nodes.new('ShaderNodeHueSaturation'); cc.inputs['Saturation'].default_value = 1.3; cc.inputs['Value'].default_value = 1.0
    nt.links.new(tex.outputs['Color'], cc.inputs['Color'])
    nt.links.new(haze_mix(nt, cc.outputs['Color']), bs.inputs['Base Color'])
    bs.inputs['Roughness'].default_value = 0.9
    return m
def wall_mat():
    m = bpy.data.materials.new('walls'); m.use_nodes = True; nt = m.node_tree
    bs = nt.nodes['Principled BSDF']
    noise = nt.nodes.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value = 0.08
    ramp = nt.nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.elements[0].color = (0.42, 0.41, 0.39, 1); ramp.color_ramp.elements[1].color = (0.70, 0.68, 0.64, 1)
    nt.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    # window rows
    wav = nt.nodes.new('ShaderNodeTexWave'); wav.bands_direction = 'Z'; wav.inputs['Scale'].default_value = 0.11; wav.inputs['Distortion'].default_value = 0
    mul = nt.nodes.new('ShaderNodeMix'); mul.data_type = 'RGBA'; mul.blend_type = 'MULTIPLY'; mul.inputs['Factor'].default_value = 0.35
    nt.links.new(ramp.outputs['Color'], mul.inputs['A']); nt.links.new(wav.outputs['Color'], mul.inputs['B'])
    nt.links.new(haze_mix(nt, mul.outputs['Result']), bs.inputs['Base Color'])
    bs.inputs['Roughness'].default_value = 0.85
    return m
MG, MW = ground_mat(), wall_mat()

# ---------- terrain ----------
gh, gw = dem.shape; st = 1
verts = []; uvs = []
for j in range(0, gh, st):
    for i in range(0, gw, st):
        px = G['x0'] + i * G['gs']; py = G['y0'] + j * G['gs']
        x, y = to_xy(px, py); verts.append((x, y, float(dem[j, i]) * EXAG))
cols = (gw - 1) // st + 1; rows = (gh - 1) // st + 1
faces = [(r * cols + c, r * cols + c + 1, (r + 1) * cols + c + 1, (r + 1) * cols + c) for r in range(rows - 1) for c in range(cols - 1)]
me = bpy.data.meshes.new('terrain'); me.from_pydata(verts, [], faces); me.update()
uvl = me.uv_layers.new(name='UVMap')
uvv = np.zeros((len(verts), 2), np.float32)
for k in range(len(verts)):
    r, c = divmod(k, cols); uvv[k] = ((c * st * G['gs']) / G['W'], 1 - (r * st * G['gs']) / G['H'])
loops = np.zeros(len(me.loops), np.int32); me.loops.foreach_get('vertex_index', loops)
uvl.data.foreach_set('uv', uvv[loops].ravel())
for p in me.polygons: p.use_smooth = True
ter = bpy.data.objects.new('terrain', me); ter.data.materials.append(MG); sc.collection.objects.link(ter)

# ---------- buildings (OSM) ----------
B = json.load(open(BLD))
bv, bf, bmi, buv = [], [], [], []
random.seed(4)
for b in B:
    pts = b['c'][:-1] if b['c'][0] == b['c'][-1] else b['c']
    if len(pts) < 3: continue
    mp = [merc(lo, la) for lo, la in pts]
    xy = [to_xy(*p) for p in mp]
    area = 0.5 * abs(sum(xy[i][0] * xy[(i + 1) % len(xy)][1] - xy[(i + 1) % len(xy)][0] * xy[i][1] for i in range(len(xy))))
    if area < 25: continue
    cx = sum(p[0] for p in mp) / len(mp); cy = sum(p[1] for p in mp) / len(mp)
    g0 = h_at(cx, cy)
    h = b['h'] or (5.5 if area < 90 else 8 if area < 300 else 11 if area < 1500 else 15) * (0.85 + 0.3 * random.random())
    n = len(xy); base = len(bv)
    for (x, y), (px, py) in zip(xy, mp): bv.append((x, y, g0 - 2)); buv.append((0, 0))
    for (x, y), (px, py) in zip(xy, mp): bv.append((x, y, g0 + h)); buv.append(((px - G['x0']) / G['W'], 1 - (py - G['y0']) / G['H']))
    for i in range(n):
        k = (i + 1) % n; bf.append((base + i, base + k, base + n + k, base + n + i)); bmi.append(1)
    bf.append(tuple(base + n + i for i in range(n))); bmi.append(0)
bm = bpy.data.meshes.new('buildings'); bm.from_pydata(bv, [], bf); bm.update()
bm.polygons.foreach_set('material_index', bmi)
ul = bm.uv_layers.new(name='UVMap'); bl = np.zeros(len(bm.loops), np.int32); bm.loops.foreach_get('vertex_index', bl)
ul.data.foreach_set('uv', np.array(buv, np.float32)[bl].ravel())
bo = bpy.data.objects.new('buildings', bm); bo.data.materials.append(MG); bo.data.materials.append(MW); sc.collection.objects.link(bo)
print('buildings', len(bf))

# ---------- light: 6 August 1945, 08:15 local, sun low in the east ----------
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
sky = w.node_tree.nodes.new('ShaderNodeTexSky')
try: sky.sky_type = 'NISHITA'
except Exception: pass
sun_el, sun_az = math.radians(36), math.radians(96)
for attr, val in [('sun_elevation', sun_el), ('sun_rotation', math.radians(90) - sun_az + math.pi), ('altitude', 2000), ('air_density', 1.4), ('dust_density', 2.0)]:
    try: setattr(sky, attr, val)
    except Exception: pass
w.node_tree.links.new(sky.outputs['Color'], w.node_tree.nodes['Background'].inputs['Color'])
w.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.2
sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')); sc.collection.objects.link(sun)
sun.data.energy = 4.2; sun.data.angle = math.radians(0.6); sun.data.color = (1.0, 0.93, 0.82)
sun.rotation_euler = (math.radians(90) - sun_el, 0, math.radians(90) - sun_az + math.radians(90))

# ---------- camera ----------
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.lens = 30; cam.data.clip_end = 60000; cam.data.sensor_width = 36
tgt = bpy.data.objects.new('tgt', None); sc.collection.objects.link(tgt)
tc = cam.constraints.new('TRACK_TO'); tc.target = tgt; tc.track_axis = 'TRACK_NEGATIVE_Z'; tc.up_axis = 'UP_Y'
FPS = 30; sc.render.fps = FPS
KEYS = {
  # (frame, cam xyz, target xyz) in metres from the hypocentre; x east, y north
  'descent': [(1, (5200, -2600, 7200), (700, 150, 0)), (90, (2900, -1700, 3900), (250, 60, 0)), (180, (1300, -900, 1750), (0, 0, 0))],
}[SHOT]
for f, c, tg in KEYS:
    cam.location = c; cam.keyframe_insert('location', frame=f); tgt.location = tg; tgt.keyframe_insert('location', frame=f)
for ob in (cam, tgt):
    for fc in (ob.animation_data.action.fcurves if hasattr(ob.animation_data.action, 'fcurves') else []):
        for kp in fc.keyframe_points: kp.interpolation = 'BEZIER'; kp.easing = 'AUTO'

# ---------- render ----------
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = True
try: sc.cycles.denoiser = 'OPENIMAGEDENOISE'
except Exception: pass
sc.cycles.max_bounces = 3
sc.render.resolution_x, sc.render.resolution_y = RW, RH
sc.render.use_motion_blur = True; sc.render.motion_blur_shutter = 0.5
sc.view_settings.view_transform = 'AgX'
try: sc.view_settings.look = 'AgX - Medium High Contrast'
except Exception: pass
sc.view_settings.exposure = float(arg('--exp', 1, '-1.6'))
sc.render.image_settings.file_format = 'JPEG'; sc.render.image_settings.quality = 92
os.makedirs(OUT, exist_ok=True)
for f in range(F0, F1 + 1):
    sc.frame_set(f); sc.render.filepath = os.path.join(OUT, f'f{f:04d}.jpg')
    bpy.ops.render.render(write_still=True)
    print('rendered', f, flush=True)
