"""1945 Hiroshima: terrain, regional terrain, 1945 buildings. Local metres, origin at the hypocentre."""
import bpy, json, math, os, random
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
HYPO = (132.4550, 34.3944)
def build(sc, BLD=None, GROUND='ground1945.jpg', REGION='region1945.jpg', HAZE=(0.70, 0.67, 0.60, 1)):
    BLD = BLD or os.path.join(HERE, 'buildings1945.json')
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

    sc = bpy.context.scene

    # ---------- materials ----------
    img = bpy.data.images.load(os.path.join(HERE, GROUND))
    imgR = bpy.data.images.load(os.path.join(HERE, REGION))
    def haze_mix(nt, col_out):
        """aerial perspective: blend toward a soft blue-grey haze with distance from camera"""
        cam = nt.nodes.new('ShaderNodeCameraData')
        mr = nt.nodes.new('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 6000; mr.inputs['From Max'].default_value = 90000
        mr.inputs['To Min'].default_value = 0.0; mr.inputs['To Max'].default_value = 0.35
        nt.links.new(cam.outputs['View Z Depth'], mr.inputs['Value'])
        mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'
        mix.inputs['B'].default_value = HAZE
        nt.links.new(mr.outputs['Result'], mix.inputs['Factor']); nt.links.new(col_out, mix.inputs['A'])
        return mix.outputs['Result']
    def ground_mat(im=None, name='ground'):
        m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
        bs = nt.nodes['Principled BSDF']; tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = im or img; tex.interpolation = 'Cubic'
        cc = nt.nodes.new('ShaderNodeHueSaturation'); cc.inputs['Saturation'].default_value = 1.0; cc.inputs['Value'].default_value = 1.0
        nt.links.new(tex.outputs['Color'], cc.inputs['Color'])
        nt.links.new(haze_mix(nt, cc.outputs['Color']), bs.inputs['Base Color'])
        bs.inputs['Roughness'].default_value = 0.9
        return m
    def wall_mat():
        m = bpy.data.materials.new('walls'); m.use_nodes = True; nt = m.node_tree
        bs = nt.nodes['Principled BSDF']
        noise = nt.nodes.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value = 0.08
        ramp = nt.nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.elements[0].color = (0.30, 0.27, 0.23, 1); ramp.color_ramp.elements[1].color = (0.55, 0.50, 0.43, 1)
        nt.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
        # window rows
        wav = nt.nodes.new('ShaderNodeTexWave'); wav.bands_direction = 'Z'; wav.inputs['Scale'].default_value = 0.11; wav.inputs['Distortion'].default_value = 0
        mul = nt.nodes.new('ShaderNodeMix'); mul.data_type = 'RGBA'; mul.blend_type = 'MULTIPLY'; mul.inputs['Factor'].default_value = 0.15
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
    MT = ground_mat(None, 'terrainfeather'); ntf = MT.node_tree; bsf = ntf.nodes['Principled BSDF']
    uvn = ntf.nodes.new('ShaderNodeUVMap'); sep = ntf.nodes.new('ShaderNodeSeparateXYZ'); ntf.links.new(uvn.outputs['UV'], sep.inputs['Vector'])
    def _edge(sock):
        a1 = ntf.nodes.new('ShaderNodeMath'); a1.operation = 'PINGPONG'; a1.inputs[1].default_value = 0.5; ntf.links.new(sock, a1.inputs[0]); return a1.outputs[0]
    mn = ntf.nodes.new('ShaderNodeMath'); mn.operation = 'MINIMUM'; ntf.links.new(_edge(sep.outputs['X']), mn.inputs[0]); ntf.links.new(_edge(sep.outputs['Y']), mn.inputs[1])
    mrf = ntf.nodes.new('ShaderNodeMapRange'); mrf.inputs['From Min'].default_value = 0.0; mrf.inputs['From Max'].default_value = 0.03
    ntf.links.new(mn.outputs[0], mrf.inputs['Value'])
    il = ntf.nodes.new('ShaderNodeTexImage'); il.image = bpy.data.images.load(os.path.join(HERE, 'inner_land.png')); il.image.colorspace_settings.name = 'Non-Color'; il.extension = 'EXTEND'
    mul = ntf.nodes.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'; ntf.links.new(mrf.outputs['Result'], mul.inputs[0]); ntf.links.new(il.outputs['Color'], mul.inputs[1])
    ntf.links.new(mul.outputs[0], bsf.inputs['Alpha'])
    ter = bpy.data.objects.new('terrain', me); ter.data.materials.append(MT); sc.collection.objects.link(ter)
    ter.location.z = 1.5
    RG = json.load(open(os.path.join(HERE, 'region.json'))); rdem = np.load(os.path.join(HERE, 'region_dem.npy'))
    fz = 2 ** (Z - RG['z'])
    rh, rw = rdem.shape; rv = []; ruv = []
    for j in range(rh):
        for i in range(rw):
            px = (RG['x0'] + i * RG['gs']) * fz; py = (RG['y0'] + j * RG['gs']) * fz
            x, y = to_xy(px, py); zz = float(rdem[j, i])
            if G['x0'] + 700 < px < G['x0'] + G['W'] - 700 and G['y0'] + 700 < py < G['y0'] + G['H'] - 700: zz -= 90
            rv.append((x, y, zz - (x * x + y * y) / (2 * 6371000.0)))
    rfaces = [(r * rw + c, r * rw + c + 1, (r + 1) * rw + c + 1, (r + 1) * rw + c) for r in range(rh - 1) for c in range(rw - 1)]
    rme = bpy.data.meshes.new('region'); rme.from_pydata(rv, [], rfaces); rme.update()
    rul = rme.uv_layers.new(name='UVMap'); ruvv = np.zeros((len(rv), 2), np.float32)
    for k in range(len(rv)):
        rr, cc_ = divmod(k, rw); ruvv[k] = ((cc_ * RG['gs']) / RG['W'], 1 - (rr * RG['gs']) / RG['H'])
    rl = np.zeros(len(rme.loops), np.int32); rme.loops.foreach_get('vertex_index', rl); rul.data.foreach_set('uv', ruvv[rl].ravel())
    for p in rme.polygons: p.use_smooth = True
    RM = ground_mat(imgR, 'region'); ntr = RM.node_tree; bsr = ntr.nodes['Principled BSDF']
    lt = ntr.nodes.new('ShaderNodeTexImage'); lt.image = bpy.data.images.load(os.path.join(HERE, 'region_land.png')); lt.image.colorspace_settings.name = 'Non-Color'; lt.extension = 'EXTEND'
    ntr.links.new(lt.outputs['Color'], bsr.inputs['Alpha'])
    reg = bpy.data.objects.new('region', rme); reg.data.materials.append(RM); sc.collection.objects.link(reg)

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

    return dict(merc=merc, to_xy=to_xy, h_at=h_at)
