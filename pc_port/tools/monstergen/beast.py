"""Blender em background: criatura original por campo de distância sobre o esqueleto do jogo.

    Blender -b --factory-startup --python-exit-code 1 -P beast.py -- SK.json OUT_DIR \
        [--voxel 0.8] [--tris 60000] [--tex 2048] [--seed 7] [--no-bake]

Saídas em OUT_DIR: <NOME>.glb (formato SH_RIG), albedo/normal/orm PNG e quatro vistas de revisão.
"""

import argparse
import json
from argparse import Namespace
from pathlib import Path
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_rig  # noqa: E402
import designs  # noqa: E402
import openvdb as vdb  # noqa: E402


def game_to_blender(P):
    return np.stack([P[:, 0], -P[:, 2], -P[:, 1]], 1) / 256.0


def blender_to_game(P):
    return np.stack([P[:, 0], -P[:, 2], -P[:, 1]], 1) * 256.0


def build_mesh(body, h, tris, scratch):
    d, lo, h = body.grid(h)
    print("grade", d.shape, "voxel", h)
    # Fundo negativo = fora; sem isso a borda da grade vira uma caixa.
    g = vdb.FloatGrid(-6.0)
    g.copyFromArray(np.clip(-d, -6.0, 6.0))
    g.name = "density"
    g.transform = vdb.createLinearTransform(voxelSize=1.0)
    path = str(scratch / "campo.vdb")
    vdb.write(path, grids=[g])
    bpy.ops.object.volume_import(filepath=path)
    vol = bpy.context.object
    me = bpy.data.meshes.new("corpo")
    ob = bpy.data.objects.new("corpo", me)
    bpy.context.collection.objects.link(ob)
    m = ob.modifiers.new("v", "VOLUME_TO_MESH")
    m.object, m.grid_name, m.threshold, m.resolution_mode = vol, "density", 0.0, "GRID"
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier=m.name)
    bpy.data.objects.remove(vol)
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    co = game_to_blender(lo + co.reshape(-1, 3) * h)
    me.vertices.foreach_set("co", co.ravel())
    me.update()
    print("isosuperfície", len(me.polygons), "faces")
    sm = ob.modifiers.new("s", "SMOOTH")
    sm.factor, sm.iterations = 0.5, 2
    bpy.ops.object.modifier_apply(modifier=sm.name)
    me.calc_loop_triangles()
    cur = len(me.loop_triangles)
    if cur > tris:
        dec = ob.modifiers.new("d", "DECIMATE")
        dec.ratio = tris / cur
        bpy.ops.object.modifier_apply(modifier=dec.name)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.update()
    return ob


def weights_and_mats(ob, body, sigma, smooth_iters):
    me = ob.data
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    P = blender_to_game(co.reshape(-1, 3))
    bones, W, mat = body.classify(P, sigma)
    # Partes duras (dentes, garras, olhos) seguem um osso só; a pele suaviza na vizinhança.
    hard = mat != designs.SKIN
    ev = np.empty(len(me.edges) * 2, np.int64)
    me.edges.foreach_get("vertices", ev)
    ev = ev.reshape(-1, 2)
    for _ in range(smooth_iters):
        acc = W.copy()
        cnt = np.ones(n)
        np.add.at(acc, ev[:, 0], W[ev[:, 1]])
        np.add.at(acc, ev[:, 1], W[ev[:, 0]])
        np.add.at(cnt, ev[:, 0], 1)
        np.add.at(cnt, ev[:, 1], 1)
        Ws = acc / cnt[:, None]
        W = np.where(hard[:, None], W, Ws)
    order = np.argsort(-W, axis=1)[:, :4]
    top = np.take_along_axis(W, order, 1)
    top = np.where(top < 0.03 * top[:, :1], 0, top)
    top /= top.sum(1, keepdims=True)
    wts = [[(bones[order[i, k]], float(top[i, k])) for k in range(4) if top[i, k] > 0] for i in range(n)]
    attr = me.attributes.new("mat", "FLOAT", "POINT")
    attr.data.foreach_set("value", mat.astype(np.float32))
    return wts, mat


def uv_unwrap(ob, margin):
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=margin, area_weight=0.0, scale_to_bounds=True)
    bpy.ops.uv.pack_islands(margin=margin, rotate=True)
    bpy.ops.object.mode_set(mode="OBJECT")


def node(nt, kind, loc, **props):
    n = nt.nodes.new(kind)
    n.location = loc
    for k, v in props.items():
        setattr(n, k, v)
    return n


def material(seed, palette):
    """Couro procedural: manchas, rachaduras, feridas úmidas; osso/garra amarelado; olho escuro."""
    m = bpy.data.materials.new("pele")
    m.use_nodes = True
    nt = m.node_tree
    L = nt.links
    bsdf = nt.nodes["Principled BSDF"]
    tc = node(nt, "ShaderNodeTexCoord", (-1600, 0))
    mapping = node(nt, "ShaderNodeMapping", (-1400, 0))
    mapping.inputs["Location"].default_value = (seed * 1.7, seed * 0.3, seed * 2.1)
    L.new(tc.outputs["Object"], mapping.inputs["Vector"])
    vec = mapping.outputs["Vector"]
    att = node(nt, "ShaderNodeAttribute", (-1400, 400), attribute_name="mat")

    def mask(lo, hi, y):
        a = node(nt, "ShaderNodeMath", (-1150, y), operation="COMPARE")
        a.inputs[1].default_value = (lo + hi) / 2
        a.inputs[2].default_value = (hi - lo) / 2
        L.new(att.outputs["Fac"], a.inputs[0])
        return a.outputs[0]

    m_bone, m_tooth, m_eye = mask(0.5, 1.5, 500), mask(1.5, 2.5, 400), mask(2.5, 3.5, 300)

    big = node(nt, "ShaderNodeTexNoise", (-1150, 100))
    big.inputs["Scale"].default_value, big.inputs["Detail"].default_value = 3.0, 6.0
    L.new(vec, big.inputs["Vector"])
    mott = node(nt, "ShaderNodeTexNoise", (-1150, -150))
    mott.inputs["Scale"].default_value, mott.inputs["Detail"].default_value = 11.0, 8.0
    mott.inputs["Roughness"].default_value = 0.62
    L.new(vec, mott.inputs["Vector"])
    sore = node(nt, "ShaderNodeTexVoronoi", (-1150, -400))
    sore.inputs["Scale"].default_value = 3.0
    sore.inputs["Randomness"].default_value = 1.0
    warp = node(nt, "ShaderNodeVectorMath", (-1300, -400), operation="ADD")
    L.new(vec, warp.inputs[0])
    L.new(mott.outputs["Color"], warp.inputs[1])
    L.new(warp.outputs[0], sore.inputs["Vector"])
    sore_m = node(nt, "ShaderNodeMapRange", (-950, -400))
    sore_m.inputs["From Min"].default_value, sore_m.inputs["From Max"].default_value = 0.2, 0.08
    L.new(sore.outputs["Distance"], sore_m.inputs["Value"])
    crack = node(nt, "ShaderNodeTexVoronoi", (-1150, -650), feature="DISTANCE_TO_EDGE")
    crack.inputs["Scale"].default_value = 26.0
    L.new(warp.outputs[0], crack.inputs["Vector"])
    crack_m = node(nt, "ShaderNodeMapRange", (-950, -650))
    crack_m.inputs["From Min"].default_value, crack_m.inputs["From Max"].default_value = 0.0, 0.06
    L.new(crack.outputs["Distance"], crack_m.inputs["Value"])
    pore = node(nt, "ShaderNodeTexNoise", (-1150, -900))
    pore.inputs["Scale"].default_value, pore.inputs["Detail"].default_value = 140.0, 4.0
    L.new(vec, pore.inputs["Vector"])

    def rgb(c):
        return (*c, 1.0)

    def mix(a, b_, fac, y, blend="MIX"):
        n = node(nt, "ShaderNodeMix", (-700, y), data_type="RGBA", blend_type=blend)
        for sock, v in ((n.inputs[6], a), (n.inputs[7], b_), (n.inputs[0], fac)):
            if isinstance(v, tuple) or isinstance(v, float):
                sock.default_value = v
            else:
                L.new(v, sock)
        return n.outputs[2]

    ramp = node(nt, "ShaderNodeValToRGB", (-950, 100))
    ramp.color_ramp.elements[0].color = rgb(palette["dark"])
    ramp.color_ramp.elements[1].color = rgb(palette["pale"])
    ramp.color_ramp.elements.new(0.5).color = rgb(palette["base"])
    L.new(big.outputs["Fac"], ramp.inputs["Fac"])
    mot_r = node(nt, "ShaderNodeMapRange", (-950, -150))
    mot_r.inputs["From Min"].default_value, mot_r.inputs["From Max"].default_value = 0.45, 0.7
    L.new(mott.outputs["Fac"], mot_r.inputs["Value"])
    skin = mix(ramp.outputs["Color"], rgb(palette["bruise"]), mot_r.outputs["Result"], 100)
    crack_dark = node(nt, "ShaderNodeMath", (-800, -650), operation="SUBTRACT")
    crack_dark.inputs[0].default_value = 1.0
    L.new(crack_m.outputs["Result"], crack_dark.inputs[1])
    crack_f = node(nt, "ShaderNodeMath", (-650, -650), operation="MULTIPLY")
    crack_f.inputs[1].default_value = 0.55
    L.new(crack_dark.outputs[0], crack_f.inputs[0])
    skin = mix(skin, rgb(palette["crack"]), crack_f.outputs[0], 0)
    # Veias: linhas finas onde o ruído cruza 0,5; cicatrizes: faixas claras alongadas.
    vein_n = node(nt, "ShaderNodeTexNoise", (-1150, -1150))
    vein_n.inputs["Scale"].default_value, vein_n.inputs["Detail"].default_value = 7.0, 3.0
    L.new(vec, vein_n.inputs["Vector"])
    vein_d = node(nt, "ShaderNodeMath", (-1000, -1150), operation="SUBTRACT")
    L.new(vein_n.outputs["Fac"], vein_d.inputs[0])
    vein_d.inputs[1].default_value = 0.5
    vein_a = node(nt, "ShaderNodeMath", (-900, -1150), operation="ABSOLUTE")
    L.new(vein_d.outputs[0], vein_a.inputs[0])
    vein_m = node(nt, "ShaderNodeMapRange", (-800, -1150))
    vein_m.inputs["From Min"].default_value, vein_m.inputs["From Max"].default_value = 0.018, 0.0
    L.new(vein_a.outputs[0], vein_m.inputs["Value"])
    vein_f = node(nt, "ShaderNodeMath", (-700, -1150), operation="MULTIPLY")
    L.new(vein_m.outputs["Result"], vein_f.inputs[0])
    L.new(mot_r.outputs["Result"], vein_f.inputs[1])
    skin = mix(skin, rgb(palette["vein"]), vein_f.outputs[0], -50)
    scar = node(nt, "ShaderNodeTexWave", (-1150, -1400), wave_type="BANDS", bands_direction="Z")
    scar.inputs["Scale"].default_value, scar.inputs["Distortion"].default_value = 9.0, 14.0
    scar.inputs["Detail"].default_value = 3.0
    L.new(vec, scar.inputs["Vector"])
    scar_m = node(nt, "ShaderNodeMapRange", (-950, -1400))
    scar_m.inputs["From Min"].default_value, scar_m.inputs["From Max"].default_value = 0.975, 0.995
    L.new(scar.outputs["Fac"], scar_m.inputs["Value"])
    scar_zone = node(nt, "ShaderNodeMapRange", (-950, -1550))
    scar_zone.inputs["From Min"].default_value, scar_zone.inputs["From Max"].default_value = 0.56, 0.66
    L.new(big.outputs["Fac"], scar_zone.inputs["Value"])
    scar_f = node(nt, "ShaderNodeMath", (-800, -1450), operation="MULTIPLY")
    L.new(scar_m.outputs["Result"], scar_f.inputs[0])
    L.new(scar_zone.outputs["Result"], scar_f.inputs[1])
    skin = mix(skin, rgb(palette["scar"]), scar_f.outputs[0], -60)
    skin = mix(skin, rgb(palette["raw"]), sore_m.outputs["Result"], -100)
    # Patas e parte baixa das pernas escurecem com sujeira (altura em metros no objeto).
    sep = node(nt, "ShaderNodeSeparateXYZ", (-1150, 700))
    L.new(tc.outputs["Object"], sep.inputs[0])
    dirt = node(nt, "ShaderNodeMapRange", (-950, 700))
    dirt.inputs["From Min"].default_value, dirt.inputs["From Max"].default_value = 0.28, 0.05
    L.new(sep.outputs["Z"], dirt.inputs["Value"])
    skin = mix(skin, rgb(palette["dirt"]), dirt.outputs["Result"], -150)
    bone_c = mix(rgb(palette["bone_dark"]), rgb(palette["bone"]), big.outputs["Fac"], -200)
    col = mix(skin, bone_c, m_bone, -300)
    col = mix(col, rgb(palette["tooth"]), m_tooth, -400)
    col = mix(col, rgb(palette["eye"]), m_eye, -500)
    L.new(col, bsdf.inputs["Base Color"])

    rough = node(nt, "ShaderNodeMapRange", (-500, -700))
    rough.inputs["To Min"].default_value, rough.inputs["To Max"].default_value = 0.4, 0.72
    L.new(mott.outputs["Fac"], rough.inputs["Value"])
    r = rough.outputs["Result"]
    for msk, val in ((sore_m.outputs["Result"], 0.22), (m_bone, 0.42), (m_tooth, 0.3), (m_eye, 0.06)):
        mm = node(nt, "ShaderNodeMix", (-300, -700), data_type="FLOAT")
        L.new(msk, mm.inputs[0])
        L.new(r, mm.inputs[2])
        mm.inputs[3].default_value = val
        r = mm.outputs[0]
    L.new(r, bsdf.inputs["Roughness"])

    hsum = node(nt, "ShaderNodeMath", (-500, -950), operation="MULTIPLY_ADD")
    L.new(pore.outputs["Fac"], hsum.inputs[0])
    hsum.inputs[1].default_value = 0.5
    L.new(crack_m.outputs["Result"], hsum.inputs[2])
    hsub = node(nt, "ShaderNodeMath", (-350, -950), operation="MULTIPLY_ADD")
    L.new(sore_m.outputs["Result"], hsub.inputs[0])
    hsub.inputs[1].default_value = -0.6
    L.new(hsum.outputs[0], hsub.inputs[2])
    hvein = node(nt, "ShaderNodeMath", (-250, -1100), operation="MULTIPLY_ADD")
    L.new(vein_m.outputs["Result"], hvein.inputs[0])
    hvein.inputs[1].default_value = 0.35
    L.new(hsub.outputs[0], hvein.inputs[2])
    hsub = hvein
    bump = node(nt, "ShaderNodeBump", (-150, -950))
    bump.inputs["Strength"].default_value = 0.8
    bump.inputs["Distance"].default_value = 0.0015
    L.new(hsub.outputs[0], bump.inputs["Height"])
    L.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m


PALETTE = {
    "dark": (0.022, 0.016, 0.013), "base": (0.068, 0.047, 0.036), "pale": (0.15, 0.11, 0.08),
    "bruise": (0.05, 0.022, 0.026), "crack": (0.012, 0.007, 0.006), "raw": (0.17, 0.012, 0.01),
    "bone_dark": (0.12, 0.09, 0.065), "bone": (0.3, 0.245, 0.17), "tooth": (0.42, 0.35, 0.25),
    "eye": (0.02, 0.006, 0.005), "dirt": (0.03, 0.024, 0.019),
    "vein": (0.03, 0.012, 0.02), "scar": (0.14, 0.09, 0.07),
}


def bake(ob, size, out):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    try:
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        scene.cycles.device = "GPU"
    except Exception as e:  # sem GPU: CPU
        print("bake na CPU:", e)
    scene.cycles.samples = 16
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    nt = ob.active_material.node_tree
    res = {}
    for name, kind, extra, samples in (("albedo", "DIFFUSE", {"pass_filter": {"COLOR"}}, 1),
                                       ("normal", "NORMAL", {}, 1),
                                       ("rough", "ROUGHNESS", {}, 1),
                                       ("ao", "AO", {}, 48)):
        img = bpy.data.images.new(name, size, size, float_buffer=False)
        if name != "albedo":
            img.colorspace_settings.name = "Non-Color"
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        nt.nodes.active = tex
        scene.cycles.samples = samples
        bpy.ops.object.bake(type=kind, margin=12, use_clear=True, **extra)
        if name == "normal":
            img.scale(size // 2, size // 2)
        img.filepath_raw = str(out / f"{name}.png")
        img.file_format = "PNG"
        img.save()
        nt.nodes.remove(tex)
        res[name] = img
    px = {k: np.array(res[k].pixels[:]).reshape(size, size, 4) for k in ("ao", "rough")}
    orm = np.zeros((size, size, 4))
    orm[..., 0] = 0.35 + 0.65 * px["ao"][..., 0]
    orm[..., 1] = px["rough"][..., 0]
    orm[..., 3] = 1
    img = bpy.data.images.new("orm", size, size)
    img.colorspace_settings.name = "Non-Color"
    img.pixels[:] = orm.ravel()
    img.scale(size // 2, size // 2)
    img.filepath_raw = str(out / "orm.png")
    img.file_format = "PNG"
    img.save()


def export(ob, sk, wts, out, maps):
    me = ob.data
    me.calc_loop_triangles()
    uvl = me.uv_layers.active.data
    vn = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("normal", vn)
    vn = vn.reshape(-1, 3)
    ids, pos, nrm, uv, w2, idx = {}, [], [], [], [], []
    for tri in me.loop_triangles:
        for li in tri.loops:
            k = me.loops[li].vertex_index
            t = tuple(round(c, 6) for c in uvl[li].uv)
            key = (k, t)
            if key not in ids:
                ids[key] = len(pos)
                c = me.vertices[k].co
                pos.append((c.x, c.z, -c.y))
                n = vn[k]
                nrm.append((n[0], n[2], -n[1]))
                uv.append((t[0], 1 - t[1]))
                w2.append(wts[k])
            idx.append(ids[key])
    joints = sorted({b for w in w2 for b, _ in w})
    if len(joints) > 64:
        raise SystemExit("mais de 64 ossos")
    a = Namespace(name=sk["name"], out=str(out / (sk["name"] + ".glb")), **maps)
    build_rig.write_rig(a, sk, pos, nrm, uv, idx, w2, joints)
    return Path(a.out)


def review(path, body):
    """Vistas fixas do GLB reimportado (o que o motor recebe), luz de estúdio moderada."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 24
    scene.render.resolution_x, scene.render.resolution_y = 960, 720
    scene.world = bpy.data.worlds.new("estudio")
    scene.world.color = (0.05, 0.05, 0.05)
    mesh = next(o for o in scene.objects if o.type == "MESH")
    pts = [mesh.matrix_world @ Vector(p) for p in mesh.bound_box]
    center = sum(pts, Vector()) / 8
    dim = max(mesh.dimensions)
    for direction, power in [((2, -3, 4), 60), ((-3, 1, 2), 25), ((1, 3, 1), 15)]:
        delta = Vector(direction).normalized() * dim * 2
        bpy.ops.object.light_add(type="AREA", location=center + delta)
        light = bpy.context.object
        light.rotation_euler = (-delta).to_track_quat("-Z", "Y").to_euler()
        light.data.energy = power * dim ** 2
        light.data.size = dim * 1.5
    bpy.ops.object.camera_add()
    cam = scene.camera = bpy.context.object
    cam.data.type = "ORTHO"
    head = None
    for b in body.prims:
        if b.mat == designs.TOOTH:
            head = b.a if hasattr(b, "a") else b.c
            break
    views = [("perfil", (1, 0, .04), center, 1.2), ("frente", (0, -1, .08), center, 1.2),
             ("obliqua", (-1, -1, .35), center, 1.2), ("topo", (0, -0.05, 1), center, 1.2)]
    if head is not None:
        hc = Vector(game_to_blender(np.array([head]))[0])
        views.append(("cabeca", (-1, -1.2, .3), hc, 0.25))
    for view, direction, target, zoom in views:
        cam.data.ortho_scale = dim * zoom
        delta = Vector(direction).normalized() * dim * 3
        cam.location = target + delta
        cam.rotation_euler = (-delta).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(Path(path).with_name(view + ".png"))
        bpy.ops.render.render(write_still=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("skeleton", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--voxel", type=float, default=0.8)
    ap.add_argument("--tris", type=int, default=60000)
    ap.add_argument("--tex", type=int, default=2048)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--sigma", type=float, default=2.2)
    ap.add_argument("--no-bake", action="store_true")
    a = ap.parse_args(argv)
    sk = json.loads(a.skeleton.read_text())
    a.out.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    body = designs.DESIGNS[sk["name"]](sk, a.seed)
    ob = build_mesh(body, a.voxel, a.tris, a.out)
    wts, mat = weights_and_mats(ob, body, a.sigma, 3)
    uv_unwrap(ob, 0.003)
    ob.data.materials.append(material(a.seed, getattr(body, "palette", PALETTE)))
    maps = dict(albedo=None, normal=None, orm=None)
    if not a.no_bake:
        bake(ob, a.tex, a.out)
        maps = dict(albedo=str(a.out / "albedo.png"), normal=str(a.out / "normal.png"), orm=str(a.out / "orm.png"))
    bpy.ops.wm.save_as_mainfile(filepath=str(a.out / "criatura.blend"))
    glb = export(ob, sk, wts, a.out, maps)
    print("classes de material:", np.bincount(mat, minlength=4).tolist())
    review(glb, body)


if __name__ == "__main__":
    main()
