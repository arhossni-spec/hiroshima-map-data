"""Procedural Boeing B-29 Superfortress (real dimensions, metres). Local axes: +X forward, +Y left, +Z up. Origin at wing root centre."""
import bpy, bmesh, math
from mathutils import Vector

def metal(name='alu', col=(0.50, 0.51, 0.52), rough=0.5):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True
    bs = m.node_tree.nodes['Principled BSDF']
    bs.inputs['Base Color'].default_value = (*col, 1); bs.inputs['Metallic'].default_value = 1.0; bs.inputs['Roughness'].default_value = rough
    # panel variation
    nt = m.node_tree; n = nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = 1.6
    mr = nt.nodes.new('ShaderNodeMapRange'); mr.inputs['To Min'].default_value = rough - .08; mr.inputs['To Max'].default_value = rough + .12
    nt.links.new(n.outputs['Fac'], mr.inputs['Value']); nt.links.new(mr.outputs['Result'], bs.inputs['Roughness'])
    return m
def flat(name, col, rough=.6, alpha=1.0, emit=None):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True; bs = m.node_tree.nodes['Principled BSDF']
    bs.inputs['Base Color'].default_value = (*col, 1); bs.inputs['Roughness'].default_value = rough
    if alpha < 1:
        bs.inputs['Alpha'].default_value = alpha
        try: m.surface_render_method = 'BLENDED'
        except Exception: pass
    if emit:
        bs.inputs['Emission Color'].default_value = (*emit[0], 1); bs.inputs['Emission Strength'].default_value = emit[1]
    return m

def loft(bm, stations, nseg=28):
    """stations: list of (x, r_y, r_z, zc). Returns ring vert lists."""
    rings = []
    for stn in stations:
        x, ry, rz, zc = stn[:4]; yc = stn[4] if len(stn) > 4 else 0
        ring = [bm.verts.new((x, yc + ry * math.cos(a), zc + rz * math.sin(a))) for a in [2 * math.pi * k / nseg for k in range(nseg)]]
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for k in range(nseg):
            bm.faces.new((a[k], a[(k + 1) % nseg], b[(k + 1) % nseg], b[k]))
    bm.faces.new(list(reversed(rings[0]))); bm.faces.new(rings[-1])
    return rings

def surface(bm, sections):
    """sections: list of (le_x, y, z, chord, thick). airfoil lens profile, spanwise along list"""
    prof = [(0, 0), (.04, .45), (.15, .5), (.35, .42), (.65, .22), (1, 0), (.65, -.12), (.35, -.25), (.15, -.3), (.04, -.25)]
    rings = []
    for lx, y, z, c, t in sections:
        rings.append([bm.verts.new((lx - u * c, y, z + v * t * 2)) for u, v in prof])
    n = len(prof)
    for a, b in zip(rings, rings[1:]):
        for k in range(n): bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))
    bm.faces.new(rings[0]); bm.faces.new(list(reversed(rings[-1])))

def vsurface(bm, sections):
    """vertical fin: sections (le_x, z, chord, thick)"""
    prof = [(0, 0), (.05, .45), (.25, .5), (.6, .3), (1, 0), (.6, -.3), (.25, -.5), (.05, -.45)]
    rings = [[bm.verts.new((lx - u * c, v * t, z)) for u, v in prof] for lx, z, c, t in sections]
    n = len(prof)
    for a, b in zip(rings, rings[1:]):
        for k in range(n): bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))
    bm.faces.new(rings[0]); bm.faces.new(list(reversed(rings[-1])))

def mkobj(name, bm, mat, parent, coll, smooth=True):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = smooth
    o = bpy.data.objects.new(name, me); o.data.materials.append(mat); coll.objects.link(o); o.parent = parent
    try: o.modifiers.new('ws', 'WEIGHTED_NORMAL')
    except Exception: pass
    return o

def build(name='B29', coll=None, tail_mark=True, props_spin=True, blades=False, gear=False):
    coll = coll or bpy.context.scene.collection
    root = bpy.data.objects.new(name, None); coll.objects.link(root); root.rotation_mode = 'XYZ'
    AL = metal(); GL = flat('glass', (0.05, 0.06, 0.07), .05); BK = flat('black', (0.02, 0.02, 0.02), .5)
    PD = flat('propdisc', (0.1, 0.1, 0.1), .4, alpha=0.07)
    # fuselage: nose at x=+13.5, tail at x=-16.7 (length 30.2)
    N = 13.5
    st = [(N, .05, .05, .2), (N - .25, .7, .7, .1), (N - .8, 1.15, 1.15, .02), (N - 1.8, 1.4, 1.4, 0), (N - 3.2, 1.45, 1.45, 0),
          (-6, 1.45, 1.45, 0), (-10, 1.32, 1.36, .1), (-13, 1.0, 1.1, .35), (-15.5, .55, .7, .6), (-16.7, .2, .3, .75)]
    bm = bmesh.new(); loft(bm, st); fus = mkobj(name + '_fus', bm, AL, root, coll)
    # glazed nose cap
    bm = bmesh.new(); loft(bm, [(N + .02, .05, .05, .2), (N - .3, .74, .74, .1), (N - 1.0, 1.2, 1.2, .02), (N - 1.6, 1.36, 1.36, .01)])
    mkobj(name + '_nose', bm, GL, root, coll)
    # wings: root LE x=+2.6, chord 5.3; tip chord 1.9 at y=21.55, slight LE sweep, 4.5 deg dihedral
    for s in (1, -1):
        bm = bmesh.new(); secs = []
        for k in range(9):
            f = k / 8; y = s * (1.3 + f * 20.25); c = 5.3 + (1.9 - 5.3) * f
            secs.append((2.6 - f * 2.2, y, -.35 + abs(y) * math.tan(math.radians(4.5)), c, .75 + (.22 - .75) * f))
        if s < 0: secs = secs
        surface(bm, secs); mkobj(f'{name}_wing{s}', bm, AL, root, coll)
        # horizontal stabiliser
        bm = bmesh.new(); surface(bm, [(-12.6 - f * 1.4, s * (.8 + f * 7.0), .55, 3.6 + (1.6 - 3.6) * f, .3 + (.1 - .3) * f) for f in [k / 5 for k in range(6)]])
        mkobj(f'{name}_hstab{s}', bm, AL, root, coll)
        # engine nacelles at y = 5.6 and 11.6
        for yy in (5.6, 11.6):
            z0 = -.3 + yy * math.tan(math.radians(4.5)) - .15
            bm = bmesh.new()
            loft(bm, [(x_, a_, b_, c_, s * yy) for x_, a_, b_, c_ in [(6.2, .25, .25, z0), (6.05, .7, .7, z0), (5.3, .78, .78, z0), (2.0, .75, .8, z0 - .05), (-1.0, .5, .55, z0), (-3.0, .15, .2, z0 + .05)]], 20)
            mkobj(f'{name}_nac{s}{yy}', bm, AL, root, coll)
            # spinner + prop disc + blades
            bm = bmesh.new(); loft(bm, [(6.9, .02, .02, z0, s * yy), (6.6, .2, .2, z0, s * yy), (6.2, .26, .26, z0, s * yy)], 14); mkobj(f'{name}_spin{s}{yy}', bm, AL, root, coll)
            bpy.ops.mesh.primitive_circle_add(vertices=48, radius=2.5, fill_type='NGON', location=(0, 0, 0))
            d = bpy.context.active_object; d.name = f'{name}_disc{s}{yy}'
            for c_ in d.users_collection: c_.objects.unlink(d)
            coll.objects.link(d); d.parent = root; d.rotation_euler = (0, math.radians(90), 0); d.location = (6.5, s * yy, z0)
            d.data.materials.append(PD)
            bm = bmesh.new()
            for b_ in range(4):
                a = b_ * math.pi / 2 + .3
                ca, sa = math.cos(a), math.sin(a)
                quad = [(0, .12 * -sa, .12 * ca), (0, 2.5 * ca - .14 * sa, 2.5 * sa + .14 * ca), (0, 2.5 * ca + .14 * sa, 2.5 * sa - .14 * ca), (0, .12 * sa, -.12 * ca)]
                quad = [bm.verts.new((6.45, s * yy + y_, z0 + z_)) for _, y_, z_ in quad]; bm.faces.new(quad)
            bl = mkobj(f'{name}_blades{s}{yy}', bm, BK, root, coll, smooth=False)
            bl.rotation_mode = 'XYZ'; bl.hide_render = not blades
            if props_spin:
                # spin about the nacelle axis via a pivot empty
                piv = bpy.data.objects.new(f'{name}_piv{s}{yy}', None); coll.objects.link(piv); piv.parent = root; piv.location = (6.45, s * yy, z0)
                bl.parent = piv; bl.location = (-6.45, -s * yy, -z0)
                piv['spin'] = 1
    # vertical fin (tall B-29 tail)
    bm = bmesh.new(); vsurface(bm, [(-9.8 - f * 4.6, 1.0 + f * 7.3, 6.6 + (2.2 - 6.6) * f, .45 + (.14 - .45) * f) for f in [k / 6 for k in range(7)]])
    mkobj(name + '_fin', bm, AL, root, coll)
    if tail_mark:  # black circle R marking (6th Bomb Group, used on 6 Aug 1945)
        bpy.ops.mesh.primitive_circle_add(vertices=32, radius=0.85, fill_type='NGON')
        for side in (1, -1):
            o = bpy.context.active_object if side == 1 else o.copy()
            if side == -1: coll.objects.link(o)
            for c_ in list(o.users_collection):
                if c_ != coll: c_.objects.unlink(o)
            o.parent = root; o.rotation_euler = (math.radians(90), 0, 0); o.location = (-14.6, side * .2, 5.0); o.data.materials.clear(); o.data.materials.append(BK)
    # bomb bay doors (forward bay), hinged at fuselage sides, open = rotate
    doors = []
    for s in (1, -1):
        bm = bmesh.new(); v = [bm.verts.new(p) for p in [(5.2, 0, -1.45), (1.2, 0, -1.45), (1.2, s * 1.05, -1.0), (5.2, s * 1.05, -1.0)]]; bm.faces.new(v)
        bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=.04)
        dobj = mkobj(f'{name}_door{s}', bm, AL, root, coll, smooth=False)
        piv = bpy.data.objects.new(f'{name}_doorpiv{s}', None); coll.objects.link(piv); piv.parent = root; piv.location = (3.2, s * 1.05, -1.0)
        dobj.parent = piv; dobj.location = (-3.2, -s * 1.05, 1.0); piv.rotation_mode = 'XYZ'; doors.append((piv, s))
    # gun turrets (blisters) top and belly
    for x, z in [(8.0, 1.45), (-2.0, 1.45), (6.5, -1.45), (-6.5, -1.45)]:
        bpy.ops.mesh.primitive_uv_sphere_add(radius=.55, segments=16, ring_count=8); t_ = bpy.context.active_object
        for c_ in list(t_.users_collection): c_.objects.unlink(t_)
        coll.objects.link(t_); t_.parent = root; t_.location = (x, 0, z); t_.scale = (1.3, 1, .7); t_.data.materials.append(GL)
    # cockpit frame bands on the glazed nose
    for k in range(4):
        bm = bmesh.new(); xx = N - .35 - k * .38; rr = .8 + k * .17
        loft(bm, [(xx + .03, rr + .01, rr + .01, .08), (xx - .03, rr + .02, rr + .02, .07)], 24); mkobj(f'{name}_frame{k}', bm, BK, root, coll)
    if gear:
        TY = flat('tyre', (0.02, 0.02, 0.02), .8)
        for gx, gy, h in [(1.0, 5.6, 4.0), (1.0, -5.6, 4.0), (10.2, 0, 3.9)]:
            bpy.ops.mesh.primitive_cylinder_add(radius=.13, depth=h - .7, location=(gx, gy, -.6 - (h - .7) / 2)); st_ = bpy.context.active_object
            for c_ in list(st_.users_collection): c_.objects.unlink(st_)
            coll.objects.link(st_); st_.parent = root; st_.data.materials.append(AL)
            for dy in (-.45, .45):
                bpy.ops.mesh.primitive_cylinder_add(radius=.72 if gy else .5, depth=.42, location=(gx, gy + dy, -h + (.72 if gy else .5)), rotation=(math.radians(90), 0, 0))
                w_ = bpy.context.active_object
                for c_ in list(w_.users_collection): c_.objects.unlink(w_)
                coll.objects.link(w_); w_.parent = root; w_.data.materials.append(TY)
    root['doors'] = [d.name for d, _ in doors]
    return root, doors

def little_boy(name='LittleBoy', coll=None):
    coll = coll or bpy.context.scene.collection
    OD = flat('olive', (0.16, 0.17, 0.12), .55)
    bm = bmesh.new(); loft(bm, [(1.55, .05, .05, 0), (1.45, .3, .3, 0), (1.2, .36, .36, 0), (-.7, .36, .36, 0), (-1.1, .3, .3, 0), (-1.45, .22, .22, 0)], 24)
    root = bpy.data.objects.new(name, None); coll.objects.link(root); root.rotation_mode = 'XYZ'
    mkobj(name + '_body', bm, OD, root, coll)
    bm = bmesh.new()  # box tail
    for a in (0, math.pi / 2):
        ca, sa = math.cos(a), math.sin(a)
        q = [(-1.0, -.4 * ca, -.4 * sa), (-1.55, -.4 * ca, -.4 * sa), (-1.55, .4 * ca, .4 * sa), (-1.0, .4 * ca, .4 * sa)]
        bm.faces.new([bm.verts.new(p) for p in q])
        q = [(-1.05, -.42 * sa, .42 * ca), (-1.55, -.42 * sa, .42 * ca), (-1.55, .42 * sa, -.42 * ca), (-1.05, .42 * sa, -.42 * ca)]
        bm.faces.new([bm.verts.new(p) for p in q])
    mkobj(name + '_tail', bm, OD, root, coll, smooth=False)
    return root
