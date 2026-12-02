"""Volumetric mushroom cloud sprites (Blender Cycles). Units: km. Usage: python3 cloud.py OUTDIR frames.json
frames.json: [[frame_index, tau_seconds, yaw_degrees], ...]"""
import sys, json, math, random
import bpy
out, spec = sys.argv[-2], json.load(open(sys.argv[-1]))
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
RES = int(__import__('os').environ.get('CLOUD_RES', 720)); ORTHO = 20.0; ELEV = float(__import__('os').environ.get('CLOUD_ELEV', 34))

# ---------- puff field
rnd = random.Random(11)
P = []
for i in range(900): P.append(('cap', rnd.uniform(0, 2 * math.pi), rnd.uniform(-math.pi, math.pi), rnd.uniform(.7, 1.15), rnd.uniform(.16, .30), rnd.random()))
for i in range(260): P.append(('dome', rnd.uniform(0, 2 * math.pi), rnd.uniform(0, 1), rnd.uniform(0, 1), rnd.uniform(.20, .34), rnd.random()))
for i in range(320): P.append(('stem', rnd.uniform(0, 2 * math.pi), rnd.random(), rnd.uniform(0, 1), rnd.uniform(.14, .26), rnd.random()))
for i in range(420): P.append(('base', rnd.uniform(0, 2 * math.pi), rnd.uniform(.55, 1.08), rnd.random(), rnd.uniform(.12, .24), rnd.random()))

def field(tau):
    Hc = .5 + 7.2 * (1 - math.exp(-tau / 3.0)); Rc = .35 + 2.6 * (1 - math.exp(-tau / 2.6))
    stemH = max(0., Hc - Rc * .35); pts = []
    for k, a, b, c, s, j in P:
        if k == 'cap':
            ph = b + tau * .35                          # toroidal roll
            ring = Rc * .70 * c; tube = Rc * .42
            r_ = ring + tube * .55 * math.cos(ph)
            x, y, z = r_ * math.cos(a), r_ * math.sin(a), Hc + tube * .5 * math.sin(ph)
            rad = Rc * s
        elif k == 'dome':
            rr = Rc * .75 * math.sqrt(b)
            x, y = rr * math.cos(a), rr * math.sin(a); z = Hc + Rc * .12 + Rc * .18 * (1 - b) * c; rad = Rc * s
        elif k == 'stem':
            if stemH < .3: continue
            zz = (b + tau * .06) % 1.0
            w = (.22 + .25 * zz) * (.5 + .5 * min(1, tau / 3)) * Rc / 2.0
            x, y, z = w * c * math.cos(a), w * c * math.sin(a), zz * stemH
            rad = (.18 + .22 * zz) * (.6 + .4 * min(1, tau / 3)) * s / .2
        else:
            if tau < .6: continue
            Rb = 3.2 * (1 - math.exp(-(tau - .6) / 2.8)) * b
            x, y, z = Rb * math.cos(a), Rb * math.sin(a), .1 + .15 * c
            rad = (.2 + .3 * min(1, (tau - .6) / 4)) * s / .18
        pts.append((x, y, z, rad, 1 if k == 'base' else 0))
    return pts, Hc, Rc

# ---------- geometry: points -> volume
def make_obj(name):
    me = bpy.data.meshes.new(name); ob = bpy.data.objects.new(name, me); sc.collection.objects.link(ob)
    gn = ob.modifiers.new('gn', 'NODES'); ng = bpy.data.node_groups.new(name + 'G', 'GeometryNodeTree')
    ng.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    gi = ng.nodes.new('NodeGroupInput'); go = ng.nodes.new('NodeGroupOutput')
    m2p = ng.nodes.new('GeometryNodeMeshToPoints')
    rad = ng.nodes.new('GeometryNodeInputNamedAttribute'); rad.data_type = 'FLOAT'; rad.inputs['Name'].default_value = 'rad'
    p2v = ng.nodes.new('GeometryNodePointsToVolume')
    p2v.inputs['Density'].default_value = 1.0
    try: p2v.resolution_mode = 'VOXEL_SIZE'
    except Exception: pass
    for nm in ('Voxel Size',):
        if nm in p2v.inputs: p2v.inputs[nm].default_value = .045
    if 'Resolution Mode' in p2v.inputs:
        p2v.inputs['Resolution Mode'].default_value = 'Size'
    ng.links.new(gi.outputs[0], m2p.inputs['Mesh']); ng.links.new(m2p.outputs['Points'], p2v.inputs['Points'])
    ng.links.new(rad.outputs['Attribute'], p2v.inputs['Radius']); ng.links.new(p2v.outputs['Volume'], go.inputs[0])
    gn.node_group = ng
    return ob, me

def vol_mat(name, col, dens, aniso=.35):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
    for n in list(nt.nodes): nt.nodes.remove(n)
    o = nt.nodes.new('ShaderNodeOutputMaterial'); pv = nt.nodes.new('ShaderNodeVolumePrincipled')
    tc = nt.nodes.new('ShaderNodeTexCoord'); nz = nt.nodes.new('ShaderNodeTexNoise'); nz.noise_dimensions = '4D'
    nz.inputs['Scale'].default_value = 1.6; nz.inputs['Detail'].default_value = 10; nz.inputs['Roughness'].default_value = .62
    nz2 = nt.nodes.new('ShaderNodeTexNoise'); nz2.noise_dimensions = '4D'; nz2.inputs['Scale'].default_value = 5.5; nz2.inputs['Detail'].default_value = 6
    mix = nt.nodes.new('ShaderNodeMath'); mix.operation = 'MULTIPLY_ADD'; mix.inputs[1].default_value = .35
    mr = nt.nodes.new('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = .42; mr.inputs['From Max'].default_value = .78
    va = nt.nodes.new('ShaderNodeAttribute'); va.attribute_name = 'density'; va.attribute_type = 'GEOMETRY'
    mul = nt.nodes.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'
    mul2 = nt.nodes.new('ShaderNodeMath'); mul2.operation = 'MULTIPLY'; mul2.inputs[1].default_value = dens
    W = nt.nodes.new('ShaderNodeValue'); W.name = 'W'
    for n_ in (nz, nz2): nt.links.new(tc.outputs['Object'], n_.inputs['Vector']); nt.links.new(W.outputs[0], n_.inputs['W'])
    nt.links.new(nz2.outputs['Fac'], mix.inputs[0]); nt.links.new(nz.outputs['Fac'], mix.inputs[2])
    nt.links.new(mix.outputs[0], mr.inputs['Value'])
    nt.links.new(mr.outputs['Result'], mul.inputs[0]); nt.links.new(va.outputs['Fac'], mul.inputs[1])
    nt.links.new(mul.outputs[0], mul2.inputs[0]); nt.links.new(mul2.outputs[0], pv.inputs['Density'])
    pv.inputs['Color'].default_value = (*col, 1); pv.inputs['Anisotropy'].default_value = aniso
    # emission: fire glow strongest low in the cloud
    sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(tc.outputs['Object'], sep.inputs[0])
    H = nt.nodes.new('ShaderNodeValue'); H.name = 'H'
    dv = nt.nodes.new('ShaderNodeMath'); dv.operation = 'DIVIDE'; nt.links.new(sep.outputs['Z'], dv.inputs[0]); nt.links.new(H.outputs[0], dv.inputs[1])
    inv = nt.nodes.new('ShaderNodeMapRange'); inv.inputs['From Min'].default_value = 0; inv.inputs['From Max'].default_value = 1.1
    inv.inputs['To Min'].default_value = 1; inv.inputs['To Max'].default_value = 0; nt.links.new(dv.outputs[0], inv.inputs['Value'])
    E = nt.nodes.new('ShaderNodeValue'); E.name = 'E'
    em = nt.nodes.new('ShaderNodeMath'); em.operation = 'MULTIPLY'; nt.links.new(inv.outputs['Result'], em.inputs[0]); nt.links.new(E.outputs[0], em.inputs[1])
    em2 = nt.nodes.new('ShaderNodeMath'); em2.operation = 'MULTIPLY'; nt.links.new(em.outputs[0], em2.inputs[0]); nt.links.new(mul.outputs[0], em2.inputs[1])
    nt.links.new(em2.outputs[0], pv.inputs['Emission Strength'])
    pv.inputs['Emission Color'].default_value = (1.0, .45, .12, 1)
    nt.links.new(pv.outputs[0], o.inputs['Volume'])
    return m

cap, cme = make_obj('Cloud'); base, bme = make_obj('Base')
mc = vol_mat('mc', (.95, .91, .86), 9.0); mb = vol_mat('mb', (.72, .64, .55), 5.0, .2)
cap.data.materials.append(mc) if hasattr(cap.data, 'materials') else None
for ob, m in ((cap, mc), (base, mb)):
    ob.data.materials.clear(); ob.data.materials.append(m)
    gn = ob.modifiers['gn'].node_group
    sm = gn.nodes.new('GeometryNodeSetMaterial'); sm.inputs['Material'].default_value = m
    p2v = [n for n in gn.nodes if n.bl_idname == 'GeometryNodePointsToVolume'][0]; go = [n for n in gn.nodes if n.bl_idname == 'NodeGroupOutput'][0]
    gn.links.new(p2v.outputs['Volume'], sm.inputs['Geometry']); gn.links.new(sm.outputs['Geometry'], go.inputs[0])

# shadow catcher ground
# lighting: morning sun from the east, sky fill
sun = bpy.data.lights.new('sun', 'SUN'); sun.energy = 7.5; sun.angle = math.radians(1)
so = bpy.data.objects.new('sun', sun); sc.collection.objects.link(so)
az, el = math.radians(95), math.radians(32)
d = (-math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), -math.sin(el))   # light travel dir
import mathutils
so.rotation_euler = mathutils.Vector(d).to_track_quat('-Z', 'Y').to_euler()
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
w.node_tree.nodes['Background'].inputs['Color'].default_value = (.55, .62, .72, 1); w.node_tree.nodes['Background'].inputs['Strength'].default_value = .32
# camera
cam = bpy.data.cameras.new('cam'); cam.type = 'ORTHO'; cam.ortho_scale = ORTHO; cam.clip_end = 500
co = bpy.data.objects.new('cam', cam); sc.collection.objects.link(co); sc.camera = co
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = int(__import__('os').environ.get('CLOUD_SPP', 24))
sc.cycles.use_denoising = True; sc.cycles.volume_step_rate = 2.0; sc.cycles.volume_max_steps = 256
sc.cycles.max_bounces = 4; sc.cycles.volume_bounces = 1; sc.cycles.transparent_max_bounces = 8
sc.render.film_transparent = True; sc.render.resolution_x = sc.render.resolution_y = RES
sc.view_settings.view_transform = 'AgX'
try: sc.view_settings.look = 'AgX - Medium High Contrast'
except Exception as ex: print('look', ex)
sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'
from bpy_extras.object_utils import world_to_camera_view
meta = {}
for fi, tau, yaw in spec:
    pts, Hc, Rc = field(tau)
    for ob, me, flag in ((cap, cme, 0), (base, bme, 1)):
        sel = [p for p in pts if p[4] == flag] or [(0, 0, -50, .01, flag)]
        me.clear_geometry(); me.vertices.add(len(sel)); me.vertices.foreach_set('co', [c for p in sel for c in p[:3]])
        a = me.attributes.get('rad') or me.attributes.new('rad', 'FLOAT', 'POINT'); a.data.foreach_set('value', [p[3] for p in sel])
        me.update()
    fire = math.exp(-tau / 1.2)
    for m, k_ in ((mc, 1.0), (mb, .06)):
        m.node_tree.nodes['W'].outputs[0].default_value = tau * .12
        m.node_tree.nodes['H'].outputs[0].default_value = max(Hc, .5)
        m.node_tree.nodes['E'].outputs[0].default_value = k_ * (420 * fire + 3.0 * math.exp(-tau / 5))
    y = math.radians(yaw); fwd = mathutils.Vector((math.sin(y), math.cos(y), 0))
    tgt = mathutils.Vector((0, 0, 4.2)); e = math.radians(ELEV)
    co.location = tgt - fwd * math.cos(e) * 100 + mathutils.Vector((0, 0, math.sin(e) * 100))
    co.rotation_euler = (tgt - co.location).to_track_quat('-Z', 'Y').to_euler()
    bpy.context.view_layer.update()
    g = world_to_camera_view(sc, co, mathutils.Vector((0, 0, 0)))
    meta[fi] = [g.x, 1 - g.y]
    sc.render.filepath = f'{out}/c{fi:04d}.png'
    bpy.ops.render.render(write_still=True)
json.dump({'ortho_km': ORTHO, 'res': RES, 'elev': ELEV, 'ground': meta}, open(f'{out}/meta_{spec[0][0]:04d}.json', 'w'))
