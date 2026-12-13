"""Blender em background. Subdivide a malha local, interpola a pele e confere o GLB reimportado."""

from argparse import Namespace
import json
from math import cos, exp, pi, sin
from pathlib import Path
import sys

import bpy
import bmesh
from mathutils import Vector
from mathutils.noise import noise

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_rig


def body(data):
    me = bpy.data.meshes.new("Controle")
    me.from_pydata(data["points"], [], [f[0] for f in data["faces"]])
    if me.validate():
        raise ValueError("Topologia inválida na origem")
    uv = me.uv_layers.new()
    for loop, coord in zip(uv.data, (t for f in data["faces"] for t in f[1]), strict=True):
        loop.uv = coord
    ob = bpy.data.objects.new(data["sk"]["name"], me)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    for b in sorted(set(data["owners"])):
        ob.vertex_groups.new(name=str(b)).add([i for i, k in enumerate(data["owners"]) if k == b], 1, "REPLACE")
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    if data["sk"]["name"] == "BIRD":
        # Preservar a ponta externa sem criar uma aresta dura na dobra do cotovelo.
        crease = bm.verts.layers.float.new("crease_vert")
        for v in bm.verts:
            if abs(v.co.x) > 325:
                v[crease] = .78
    bm.to_mesh(me)
    bm.free()
    sub = ob.modifiers.new("Anatomia", "SUBSURF")
    sub.levels = 3 if len(me.polygons) < 300 else 2
    sub.uv_smooth = "NONE"
    bpy.ops.object.modifier_apply(modifier=sub.name)
    return ob


def sculpt(ob, sk):
    me = ob.data
    points = []
    for v in me.vertices:
        x, y, z = v.co
        n = v.normal
        p = v.co.copy()
        if sk["name"] == "DOG" and sk["keyframe"] == 133:
            skull = max(0, min(1, (-y - 85) / 34))
            p.x += (x + 15) * .21 * skull
            p.z += (z - 128) * .07 * skull
            p.y += (y + 105) * .12 * skull
            # A caixa torácica precisa manter volume quando o peito gira contra o quadril.
            ribs = exp(-((y + 7) / 47) ** 2 - ((z - 151) / 34) ** 2)
            p.x += (x + 11) * ribs * (.16 + .042 * sin(.46 * y + .14 * z))
            p.z += 3.5 * exp(-((y + 48) / 27) ** 2 - ((z - 182) / 23) ** 2)
            p += n * (2.2 * exp(-((y + 87) / 25) ** 2) + 1.7 * exp(-((z - 61) / 36) ** 2))
            p += n * (.85 * noise(v.co / 12) + .31 * noise(v.co / 3))
        elif sk["name"] == "BIRD" and sk["keyframe"] == 73:
            span = abs(x)
            membrane = max(0, min(1, (span - 58) / 70))
            chord = y + .12 * x
            fold = sin(.103 * span + .04 * chord)
            p.y += membrane * (5.5 * fold + 3 * noise(v.co / 28)) * max(0, min(1, (chord + 20) / 48))
            p.z += membrane * (3 * fold + 6 * exp(-((chord + 63) / 16)**2))
            p += n * ((1 - membrane) * (1.3 + noise(v.co / 12)) + .36 * noise(v.co / 4))
        elif sk["name"] == "COC":
            shell = exp(-((y - 42) / 35) ** 2)
            p += n * shell * (1.3 * sin(.52 * y) + .55 * noise(v.co / 3))
        elif sk["name"] == "JACK":
            # O apoio dos braços na corrida exige volume no ombro e no antebraço.
            muscle = sum(g.weight for g in v.groups if ob.vertex_groups[g.group].name in {"4","5","7","8","10","13"})
            p += n * (muscle * (3.6 + 1.5 * noise(v.co / 15)) + .68 * noise(v.co / 5))
        points.append(p / 256)
    for v, p in zip(me.vertices, points):
        v.co = p
    me.update()


def dog_details(ob):
    # Os volumes pequenos precisam acompanhar a mandíbula e as patas sem influência do tronco.
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    uv = bm.loops.layers.uv.active
    deform = bm.verts.layers.deform.verify()
    groups = {int(g.name): g.index for g in ob.vertex_groups}

    def sweep(bone, tone, sections):
        rings = []
        for x, y, z, width, depth in sections:
            ring = []
            for i in range(16):
                a = i * pi / 8
                v = bm.verts.new((x / 256, -y / 256, z / 256))
                v.co.x += width * cos(a) / 256
                if bone in (4, 5) and tone == 2:
                    v.co.y += depth * sin(a) / 256
                else:
                    v.co.z += depth * sin(a) / 256
                v[deform][groups[bone]] = 1
                ring.append(v)
            rings.append(ring)
        for j, (r, s) in enumerate(zip(rings, rings[1:])):
            for i in range(16):
                k = (i + 1) % 16
                f = bm.faces.new((r[i], r[k], s[k], s[i]))
                for loop, u, v in zip(f.loops, (i, i+1, i+1, i), (j, j, j+1, j+1)):
                    loop[uv].uv = ((tone + .1 + .8 * u / 16) / 4, .04 + .2 * v / (len(rings)-1))
        for r in (rings[0], rings[-1]):
            for loop in bm.faces.new(r).loops:
                loop[uv].uv = ((tone + .5) / 4, .13)

    for b, x, y, z in [(9, 7, 32, 9), (13, -40, 63, 8), (18, -27, -123, 8), (22, 12, -175, 10)]:
        sweep(b, 0, [(x, y+d, z+h, w, r) for d,h,w,r in
                     [(-14,6,2,2), (-10,4,6,5), (-4,1,9,7), (2,0,10,6), (7,-1,8,4), (10,-1,4,2)]])
        for i in (-1, 0, 1):
            a, t = x + i * 6, y - abs(i) * 2
            sweep(b, 0, [(a,t+d,z+h,w,r) for d,h,w,r in
                         [(1,0,2,2), (5,0,3.7,5), (10,-1,3.5,4.3), (13,-2,2.3,2.6), (14,-2,.5,.5)]])
            sweep(b, 1, [(a,t+11,z-1,1.6,2), (a,t+15,z-2,1.2,1.3), (a,t+18,z-5,.15,.18)])
    sweep(4, 1, [(-14,155,107,4,4), (-14,159,104,7,6), (-14,164,102,7,5), (-14,167,101,5,3), (-14,168,101,2,1)])
    for side in (-1, 1):
        for i in range(6):
            x, y, z = -15 + side*(8-i*.65), 141+i*3.4, 119-i*3.25
            length = 8 if i == 4 else 4.5
            sweep(4, 2, [(x,y,z,1.7,1.8), (x,y-1,z-3,1.45,1.5), (x,y-3,z-length-3,.12,.14)])
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()


def chitin(ob, sk):
    # As lâminas de uma face das patas encolhem na subdivisão. Uma bainha oval
    # sobre cada segmento mantém a articulação fechada durante a passada.
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    uv = bm.loops.layers.uv.active
    deform = bm.verts.layers.deform.verify()
    groups = {int(g.name): g.index for g in ob.vertex_groups}

    def point(p):
        return Vector((p[0], -p[2], -p[1])) / 256

    bones = sk["bones"]
    for i in [3, 4, 5, 6, 7, 8, *range(14, 26)]:
        a = point(bones[i]["T"])
        end = i in (5, 8) or (i >= 14 and i % 2)
        b = a.lerp(point(bones[i]["centroid"]), 1.85) if end else point(bones[i+1]["T"])
        axis = (b - a).normalized()
        side = axis.orthogonal().normalized()
        up = side.cross(axis)
        rings = []
        for t, radius in [(-.045,.6), (0,1), (.08,1.18), (.24,.94), (.62,.8), (.88,.62),
                          (.97,.32 if end else .89), (1.03,.04 if end else .54)]:
            ring = []
            for j in range(12):
                angle = j * pi / 6
                normal = side * cos(angle) + up * (.78 * sin(angle))
                v = bm.verts.new(a.lerp(b, t) + normal * (radius * (2.3 if end else 3.1) / 256))
                v[deform][groups[i]] = 1
                ring.append(v)
            rings.append(ring)
        for j, (r, s) in enumerate(zip(rings, rings[1:])):
            for k in range(12):
                h = (k + 1) % 12
                face = bm.faces.new((r[k], r[h], s[h], s[k]))
                for loop, u, v in zip(face.loops, (k,k+1,k+1,k), (j,j,j+1,j+1)):
                    loop[uv].uv = (.16 + .004*u, .03 + .02*v)
        for r in (rings[0], rings[-1]):
            for loop in bm.faces.new(r).loops:
                loop[uv].uv = (.18, .06)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()


def export(ob, sk, root):
    me = ob.data
    me.calc_loop_triangles()
    indices, pos, normals, uv, weights, ids = [], [], [], [], [], {}
    for tri in me.loop_triangles:
        if tri.area < 1e-11:
            continue
        for i in tri.loops:
            k = me.loops[i].vertex_index
            t = tuple(me.uv_layers.active.data[i].uv)
            key = k, t
            if key not in ids:
                ids[key] = len(pos)
                v = me.vertices[k]
                pos.append((v.co.x, v.co.z, -v.co.y))
                normals.append((v.normal.x, v.normal.z, -v.normal.y))
                uv.append((t[0], 1 - t[1]))
                ws = sorted(((g.weight, int(ob.vertex_groups[g.group].name)) for g in v.groups
                             if g.weight > .0001), reverse=True)[:4]
                if not ws:
                    raise ValueError(f"Vértice {k} sem peso")
                total = sum(w for w, b in ws)
                weights.append([(b, w / total) for w, b in ws])
            indices.append(ids[key])
    joints = sorted({b for ws in weights for b, w in ws})
    if len(joints) > 64 or max(joints) >= 64:
        raise ValueError("Rig excede limite de ossos")
    a = Namespace(name=sk["name"], out=str(root / (sk["name"] + ".glb")),
                  albedo=root / "base.png", normal=root / "pbr_n.png", orm=root / "pbr_orm.png")
    build_rig.write_rig(a, sk, pos, normals, uv, indices, weights, joints)
    return a.out


def review(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 4
    scene.render.resolution_x = 720
    scene.render.resolution_y = 540
    scene.render.resolution_percentage = 100
    scene.world = bpy.data.worlds.new("Estúdio")
    scene.world.color = (.28, .28, .28)
    mesh = next(o for o in scene.objects if o.type == "MESH")
    center = sum((mesh.matrix_world @ Vector(p) for p in mesh.bound_box), Vector()) / 8
    dim = max(mesh.dimensions)
    for direction, power in [((2, -3, 4), 350), ((-3, 1, 2), 200), ((1, 3, 1), 100)]:
        delta = Vector(direction).normalized() * dim * 2
        bpy.ops.object.light_add(type="AREA", location=center + delta)
        light = bpy.context.object
        light.rotation_euler = (-delta).to_track_quat("-Z", "Y").to_euler()
        light.data.energy = power * dim ** 2
        light.data.size = dim * 1.5
    bpy.ops.object.camera_add()
    cam = scene.camera = bpy.context.object
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = dim * 1.55
    for view, direction in [("perfil", (1, 0, .04)), ("frente", (0, -1, .08)),
                            ("costas", (0, 1, .06)), ("obliqua", (-1, -1, .35))]:
        delta = Vector(direction).normalized() * dim * 3
        cam.location = center + delta
        cam.rotation_euler = (-delta).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(Path(path).with_name(view + ".png"))
        bpy.ops.render.render(write_still=True)


def main():
    root = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    data = json.loads((root / "control.json").read_text())
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ob = body(data)
    sculpt(ob, data["sk"])
    if ob.name == "DOG" and data["sk"]["keyframe"] == 133:
        dog_details(ob)
    if ob.name == "COC":
        chitin(ob, data["sk"])
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "escultura.blend"))
    review(export(ob, data["sk"], root))


if __name__ == "__main__":
    main()
