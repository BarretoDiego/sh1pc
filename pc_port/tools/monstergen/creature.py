"""Blender (background) generator of an ORIGINAL creature body on a game skeleton.

    blender -b --factory-startup --python-exit-code 1 -P creature.py -- \
        SKELETON.json OUTDIR [--seed N] [--tris 40000] [--tex 2048] [--style husk|pale|rust]

The shape follows only the joints in SKELETON.json (skeleton.py): a skin
modifier along every drawn bone, fused by a voxel remesh and roughened with
procedural displacement. It is our own design, not the game's model or art.
Writes OUTDIR/mesh.glb (static, rest pose, UVs), OUTDIR/albedo.png,
OUTDIR/normal.png, OUTDIR/orm.png (R AO, G roughness, B metal) and previews.
"""

import json
import math
import os
import random
import sys

import bpy
import bmesh
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
SKEL, OUT = argv[0], argv[1]
opt = {"--seed": "1", "--tris": "40000", "--tex": "2048", "--style": "husk", "--girth": "1.0"}
i = 2
while i < len(argv):
    opt[argv[i]] = argv[i + 1]
    i += 2
SEED = int(opt["--seed"])
TRIS = int(opt["--tris"])
TEX = int(opt["--tex"])
STYLE = opt["--style"]
GIRTH = float(opt["--girth"])
random.seed(SEED)
os.makedirs(OUT, exist_ok=True)

STYLES = {
    # crust, sinew, crevice, roughness range
    "husk": ((0.20, 0.17, 0.15), (0.36, 0.12, 0.10), (0.05, 0.02, 0.02), (0.55, 0.9)),
    "pale": ((0.55, 0.50, 0.46), (0.45, 0.25, 0.24), (0.10, 0.06, 0.06), (0.35, 0.8)),
    "rust": ((0.30, 0.16, 0.08), (0.42, 0.20, 0.10), (0.06, 0.03, 0.02), (0.45, 0.85)),
}


def game_to_blender(p):
    # game (x, y down, z) / 256 -> glTF (x, -y, z) -> Blender Z up (x, -z, y)
    return Vector((p[0] / 256.0, -p[2] / 256.0, -p[1] / 256.0))


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rigshape  # noqa: E402


def skeleton_graph(sk):
    """Skin-modifier graph from rigshape's capsules: joint, middle and tip of
    every drawn bone, and each child's joint tied to the nearest of its
    parent's three. Radii are the capsules' own, in metres."""
    caps = rigshape.capsules(sk)
    verts, rad, edges, seg = [], [], [], {}

    def vid(p, r):
        for k, v in enumerate(verts):
            if (v - p).length < 0.01:
                rad[k] = max(rad[k], r)
                return k
        verts.append(p.copy())
        rad.append(r)
        return len(verts) - 1

    for i, (a, b, ra, rb, par, kids) in caps.items():
        A, B = game_to_blender(a), game_to_blender(b)
        ia = vid(A, ra / 256.0)
        if (B - A).length > 0.012:
            im = vid((A + B) * 0.5, (ra + rb) / 512.0)
            ib = vid(B, rb / 256.0)
            edges += [(ia, im), (im, ib)]
            seg[i] = [ia, im, ib]
        else:
            seg[i] = [ia]
    roots = []
    for i, cap in caps.items():
        par = cap[4]
        if par is None or par not in seg:
            roots.append(i)
            continue
        a = seg[i][0]
        best = min(seg[par], key=lambda k: (verts[k] - verts[a]).length)
        if best != a:
            edges.append((best, a))
    for i in roots[1:]:
        if seg[roots[0]][0] != seg[i][0]:
            edges.append((seg[roots[0]][0], seg[i][0]))
    edges = sorted({tuple(sorted(e)) for e in edges if e[0] != e[1]})
    return verts, edges, rad


def build_body(sk):
    verts, edges, rad = skeleton_graph(sk)
    me = bpy.data.meshes.new("body")
    me.from_pydata([tuple(v) for v in verts], edges, [])
    ob = bpy.data.objects.new("body", me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    sk_mod = ob.modifiers.new("skin", "SKIN")
    sk_mod.branch_smoothing = 0.6
    sk_mod.use_smooth_shade = True
    lay = me.skin_vertices[0].data
    for k, sv in enumerate(lay):
        r = rad[k] * GIRTH * random.uniform(0.92, 1.1)
        sv.radius = (r, r * random.uniform(0.8, 1.05))
    lay[0].use_root = True
    sub = ob.modifiers.new("sub", "SUBSURF")
    sub.levels = 2
    bpy.ops.object.modifier_apply(modifier="skin")
    bpy.ops.object.modifier_apply(modifier="sub")
    rm = ob.modifiers.new("remesh", "REMESH")
    rm.mode = "VOXEL"
    rm.voxel_size = 0.0055
    rm.adaptivity = 0.0
    bpy.ops.object.modifier_apply(modifier="remesh")
    # Two scales of displacement: knotted lumps and a fine crust.
    for name, ttype, size, strength in (("lumps", "VORONOI", 0.09, 0.012), ("crust", "CLOUDS", 0.025, 0.004)):
        tex = bpy.data.textures.new(name, ttype)
        tex.noise_scale = size
        if ttype == "VORONOI":
            tex.distance_metric = "DISTANCE"
        d = ob.modifiers.new(name, "DISPLACE")
        d.texture = tex
        d.texture_coords = "OBJECT"
        d.strength = strength
        d.mid_level = 0.5
        bpy.ops.object.modifier_apply(modifier=name)
    bm = bmesh.new()
    bm.from_mesh(me)
    seen, islands = set(), []
    for v in bm.verts:
        if v.index in seen:
            continue
        stack, isl = [v], []
        seen.add(v.index)
        while stack:
            x = stack.pop()
            isl.append(x)
            for e in x.link_edges:
                o = e.other_vert(x)
                if o.index not in seen:
                    seen.add(o.index)
                    stack.append(o)
        islands.append(isl)
    biggest = max(len(i) for i in islands)
    drop = [v for isl in islands if len(isl) < biggest * 0.02 for v in isl]
    bmesh.ops.delete(bm, geom=drop, context="VERTS")
    bm.to_mesh(me)
    bm.free()
    sm = ob.modifiers.new("smooth", "SMOOTH")
    sm.factor = 0.5
    sm.iterations = 2
    bpy.ops.object.modifier_apply(modifier="smooth")
    tris = sum(len(p.vertices) - 2 for p in me.polygons)
    if tris > TRIS:
        dc = ob.modifiers.new("dec", "DECIMATE")
        dc.ratio = TRIS / tris
        bpy.ops.object.modifier_apply(modifier="dec")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.quads_convert_to_tris()
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.004)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.shade_smooth()
    return ob


def material(ob):
    crust, sinew, crevice, rr = STYLES[STYLE]
    mat = bpy.data.materials.new("creature")
    mat.use_nodes = True
    nt = mat.node_tree
    N, L = nt.nodes, nt.links
    for n in list(N):
        N.remove(n)
    out = N.new("ShaderNodeOutputMaterial")
    bsdf = N.new("ShaderNodeBsdfPrincipled")
    coord = N.new("ShaderNodeTexCoord")
    vor = N.new("ShaderNodeTexVoronoi"); vor.inputs["Scale"].default_value = 38.0
    vor.feature = "DISTANCE_TO_EDGE"
    noi = N.new("ShaderNodeTexNoise"); noi.inputs["Scale"].default_value = 22.0
    noi.inputs["Detail"].default_value = 12.0
    fine = N.new("ShaderNodeTexNoise"); fine.inputs["Scale"].default_value = 140.0
    fine.inputs["Detail"].default_value = 6.0
    for t in (vor, noi, fine):
        L.new(coord.outputs["Object"], t.inputs["Vector"])
    edge = N.new("ShaderNodeMapRange")
    edge.inputs["From Min"].default_value = 0.0
    edge.inputs["From Max"].default_value = 0.08
    L.new(vor.outputs["Distance"], edge.inputs["Value"])
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = crevice + (1,)
    ramp.color_ramp.elements[1].color = crust + (1,)
    e = ramp.color_ramp.elements.new(0.35); e.color = sinew + (1,)
    L.new(edge.outputs["Result"], ramp.inputs["Fac"])
    mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 0.35
    L.new(ramp.outputs["Color"], mix.inputs["A"])
    L.new(noi.outputs["Color"], mix.inputs["B"])
    L.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    rough = N.new("ShaderNodeMapRange")
    rough.inputs["To Min"].default_value = rr[0]
    rough.inputs["To Max"].default_value = rr[1]
    L.new(fine.outputs["Fac"], rough.inputs["Value"])
    L.new(rough.outputs["Result"], bsdf.inputs["Roughness"])
    hmix = N.new("ShaderNodeMath"); hmix.operation = "ADD"
    L.new(edge.outputs["Result"], hmix.inputs[0])
    L.new(fine.outputs["Fac"], hmix.inputs[1])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.6
    bump.inputs["Distance"].default_value = 0.004
    L.new(hmix.outputs["Value"], bump.inputs["Height"])
    L.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    L.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    ob.data.materials.append(mat)
    return mat, ramp, mix, rough, bsdf, out


def bake(ob, mat, nodes):
    ramp, mix, rough, bsdf, out = nodes
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 8
    sc.cycles.use_denoising = False
    try:
        sc.cycles.device = "GPU"
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
    except Exception:
        sc.cycles.device = "CPU"
    nt = mat.node_tree
    img_node = nt.nodes.new("ShaderNodeTexImage")
    nt.nodes.active = img_node
    em = nt.nodes.new("ShaderNodeEmission")

    def target(name, color):
        img = bpy.data.images.new(name, TEX, TEX, alpha=False, float_buffer=False)
        img.colorspace_settings.name = "sRGB" if color else "Non-Color"
        img_node.image = img
        return img

    def save(img, fn):
        img.filepath_raw = os.path.join(OUT, fn)
        img.file_format = "PNG"
        img.save()

    sc.render.bake.margin = 8
    # Albedo: the colour network through an emission shader, no lighting in it.
    a = target("albedo", True)
    nt.links.new(mix.outputs["Result"], em.inputs["Color"])
    link = nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    bpy.ops.object.bake(type="EMIT")
    save(a, "albedo.png")
    r = target("rough", False)
    nt.links.new(rough.outputs["Result"], em.inputs["Color"])
    bpy.ops.object.bake(type="EMIT")
    save(r, "rough.png")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    n = target("normal", False)
    sc.render.bake.normal_space = "TANGENT"
    bpy.ops.object.bake(type="NORMAL")
    save(n, "normal.png")
    o = target("ao", False)
    sc.cycles.samples = 32
    bpy.ops.object.bake(type="AO")
    save(o, "ao.png")
    nt.nodes.remove(img_node)
    nt.nodes.remove(em)


def pack_orm():
    from_img = {}
    for fn in ("ao.png", "rough.png"):
        im = bpy.data.images.load(os.path.join(OUT, fn))
        from_img[fn] = list(im.pixels)
    ao, ro = from_img["ao.png"], from_img["rough.png"]
    px = [0.0] * len(ao)
    for k in range(0, len(ao), 4):
        px[k] = 0.35 + 0.65 * ao[k]
        px[k + 1] = ro[k]
        px[k + 2] = 0.0
        px[k + 3] = 1.0
    img = bpy.data.images.new("orm", TEX, TEX, alpha=False)
    img.colorspace_settings.name = "Non-Color"
    img.pixels = px
    img.filepath_raw = os.path.join(OUT, "orm.png")
    img.file_format = "PNG"
    img.save()


def previews(ob):
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in [
        e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items] else "BLENDER_EEVEE"
    sc.render.resolution_x, sc.render.resolution_y = 900, 700
    world = bpy.data.worlds.new("w"); sc.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.08, 0.08, 0.09, 1)
    mat = ob.data.materials[0]
    nt = mat.node_tree
    bsdf = [n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"][0]
    for n in [n for n in nt.nodes if n.type != "OUTPUT_MATERIAL" and n != bsdf]:
        nt.nodes.remove(n)
    def tex(fn, color, sock):
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(os.path.join(OUT, fn))
        t.image.colorspace_settings.name = "sRGB" if color else "Non-Color"
        return t
    a = tex("albedo.png", True, None)
    nt.links.new(a.outputs["Color"], bsdf.inputs["Base Color"])
    nm = tex("normal.png", False, None)
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(nm.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 3.0
    sun.rotation_euler = (math.radians(50), 0, math.radians(30))
    sc.collection.objects.link(sun)
    bb = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    ctr = sum(bb, Vector()) / 8
    rad = max((c - ctr).length for c in bb)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    for k, yaw in enumerate((30, 120, 210, 300)):
        a = math.radians(yaw)
        cam.location = ctr + Vector((math.cos(a), math.sin(a), 0.45)).normalized() * rad * 2.6
        d = ctr - cam.location
        cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(OUT, "preview_%d.png" % k)
        bpy.ops.render.render(write_still=True)


def main():
    sk = json.load(open(SKEL))
    clear()
    ob = build_body(sk)
    mat, *nodes = material(ob)
    bake(ob, mat, nodes)
    pack_orm()
    ob.data.materials.clear()
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "mesh.glb"), use_selection=True,
                              export_format="GLB", export_materials="NONE", export_normals=True,
                              export_texcoords=True, export_apply=True)
    mat2 = bpy.data.materials.new("preview"); mat2.use_nodes = True
    ob.data.materials.append(mat2)
    previews(ob)
    tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    print("CREATURE %s: %d verts %d tris" % (sk["name"], len(ob.data.vertices), tris))


main()
