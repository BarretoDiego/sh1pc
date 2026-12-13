"""Fit each weapon GLB into the frame of the PLM the game holds in Harry's right hand.

The UNQ GLBs are authored for the inventory carousel (long axis +X, glTF +Y up).
The held PLMs live in the local frame of HarryBone_RightHand. This script finds,
per weapon, the similarity transform GLB(game frame) -> PLM local frame, prints the
C table used by pc_world_item.c and renders three orthographic overlays
(PLM wire in red over the fitted GLB) as review evidence.

    /Applications/Blender.app/Contents/MacOS/Blender -b -P held_fit.py -- \
        --plm-dir <extracted ITEM dir> --glb-dir pc_port/build/gamedata/load/ITEM \
        --out pc_port/build/gamedata/qa/itens2/held_fit

The PLM dir must come from tools/sh_disc.py extract (untrusted data, own folder).
"""
import argparse
import importlib.util
import json
import math
import os
import struct
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.kdtree import KDTree

HERE = os.path.dirname(os.path.abspath(__file__))
# Centre of the stock grip in the local frame of HarryBone_RightHand (Q8), measured
# by the PEGADA agent on the PSX animation; every held PLM starts next to it.
HAND = np.array([0.8, -2.4, 22.1])

# name, PLM, item id, mode. "fit": ICP against the PLM. "slide": the PLM is only the
# box of the slide/receiver (the rest was baked into the PSX hand), so the GLB is
# placed by convention (muzzle +Z, grip toward +Y, grip on the hand) at real size.
WEAPONS = [
    ("KitchenKnife", "KNIFE", 0x80, "UNQ80", "fit"),
    ("SteelPipe", "PIPE", 0x81, "UNQ81", "fit"),
    ("Hammer", "HAMMER", 0x84, "UNQ82", "fit"),
    ("Chainsaw", "CSAW", 0x85, "UNQ83", "fit"),
    ("Axe", "AXE", 0x87, "UNQ84", "fit"),
    ("RockDrill", "DRILL", 0x82, "UNQ85", "fit"),
    ("Katana", "KATANA", 0x86, "UNQ86", "fit"),
    ("Handgun", "HANDGUN", 0xA0, "UNQA0", "slide"),
    ("HuntingRifle", "RIFLE", 0xA1, "UNQA1", "fit"),
    ("Shotgun", "SHOTGUN", 0xA2, "UNQA2", "slide"),
    ("HyperBlaster", "HPRGUN", 0xA3, "UNQA3", "fit"),
]
# Pickups lying in the world: LM name, IPD cell holding it, item id, GLB. Fitted in
# the LM's own model frame. Only LM names used by a single pickup are listed.
WORLD = [
    ("KNIFE_HI", "THRFF06", 0x80, "UNQ80"),
    ("IRONPIPE", "THRFA03", 0x81, "UNQ81"),
    ("HAMMER_H", "HU03FF", 0x84, "UNQ82"),
    ("CHAINSAW", "THRFDFD", 0x85, "UNQ83"),
    ("DRILL_NE", "THR0508", 0x82, "UNQ85"),
    ("KATANA1_", "ERFC01", 0x86, "UNQ86"),
    ("GUN_HIDE", "SU0001", 0xA2, "UNQA2"),
    ("SHOTGUN_", "ERFE00", 0xA2, "UNQA2"),
    ("MAL5_21_", "SPU0203", 0xA1, "UNQA1"),
    ("AIDKIT_N", "BG_ITEM.PLM", 0x21, "UNQ20"),
    ("DRINK_NE", "BG_ITEM.PLM", 0x20, "UNQ21"),
    ("AMPULE_N", "BG_ITEM.PLM", 0x22, "UNQ22"),
    ("BULLET_N", "BG_ITEM.PLM", 0xC0, "UNQC0"),
    ("SHELL_NE", "BG_ITEM.PLM", 0xC1, "UNQC1"),
    ("SHOT_NEA", "BG_ITEM.PLM", 0xC2, "UNQC2"),
    ("GAS_HIDE", "ERFB00", 0xE2, "UNQE2"),
]
# "slide" weapons: glTF x of the rear and front of the slide/receiver and y of its top,
# taken from equipment.py; the rear-top edge goes on the PLM box's rear-top edge. Length
# is either the PLM box (the PSX slide is the whole visible gun top) or real size in Q8.
SLIDE = {"HANDGUN": dict(rear=-.64, front=.86, top=.45, length=None),
         "SHOTGUN": dict(rear=-.465, front=.105, top=.222, length=250.0)}


def load_ipd2gltf():
    path = os.path.normpath(os.path.join(HERE, "..", "ipd2gltf.py"))
    spec = importlib.util.spec_from_file_location("ipd2gltf", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def plm_tris(ipd, path, only=None):
    data = open(path, "rb").read()
    base = ipd.parse_ipd(data, os.path.basename(path)).lm_off if path.upper().endswith(".IPD") else 0
    _, models, order = ipd.parse_lm(data, base, os.path.basename(path))
    verts, tris = [], []
    for name in order:
        if only and name != only:
            continue
        for me in models[name].meshes:
            base = len(verts)
            verts += me.verts
            for pr in me.prims:
                v = pr["vidx"]
                for a, b, c in ((v[0], v[1], v[2]), (v[1], v[3], v[2])):
                    if len({a, b, c}) == 3 and max(a, b, c) < len(me.verts):
                        tris.append((base + a, base + b, base + c))
    verts = np.array(verts, float)
    if only:
        # Some pickups (HAMMER_H, KATANA1_) carry a room-sized quad besides the
        # weapon; it is not part of the silhouette the GLB has to match.
        d = np.linalg.norm(verts - np.median(verts, 0), axis=1)
        far = d > 3 * np.percentile(d, 75)
        tris = [t for t in tris if not far[list(t)].any()]
    return verts, tris


def glb_mesh(path):
    b = open(path, "rb").read()
    n = struct.unpack_from("<I", b, 12)[0]
    j = json.loads(b[20:20 + n])
    binoff = 20 + n + 8
    prim = j["meshes"][0]["primitives"][0]

    def acc(i, comps, fmt):
        a = j["accessors"][i]
        bv = j["bufferViews"][a["bufferView"]]
        off = binoff + bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        return np.frombuffer(b, dtype=fmt, count=a["count"] * comps, offset=off).reshape(-1, comps)

    pos = acc(prim["attributes"]["POSITION"], 3, "<f4").astype(float)
    ia = j["accessors"][prim["indices"]]
    idx = acc(prim["indices"], 1, {5123: "<u2", 5125: "<u4"}[ia["componentType"]]).reshape(-1, 3)
    # Same conversion as pc_world_mesh.c: game = (x, -y, -z) * 256.
    return pos * np.array([256.0, -256.0, -256.0]), idx


def sample(verts, tris, n, rng):
    t = np.array(tris)
    a, b, c = verts[t[:, 0]], verts[t[:, 1]], verts[t[:, 2]]
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    pick = rng.choice(len(t), n, p=area / area.sum())
    u, v = rng.random(n), rng.random(n)
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    return a[pick] + u[:, None] * (b[pick] - a[pick]) + v[:, None] * (c[pick] - a[pick])


def tree(points):
    kd = KDTree(len(points))
    for i, p in enumerate(points):
        kd.insert(Vector(p), i)
    kd.balance()
    return kd


def nearest(kd, points):
    out = np.empty(len(points), int)
    dist = np.empty(len(points))
    for i, p in enumerate(points):
        _, j, d = kd.find(Vector(p))
        out[i], dist[i] = j, d
    return out, dist


def umeyama(src, dst):
    ms, md = src.mean(0), dst.mean(0)
    s, d = src - ms, dst - md
    u, sig, vt = np.linalg.svd(d.T @ s / len(src))
    e = np.eye(3)
    if np.linalg.det(u) * np.linalg.det(vt) < 0:
        e[2, 2] = -1
    r = u @ e @ vt
    scale = np.trace(np.diag(sig) @ e) / (s ** 2).sum(1).mean()
    return r, scale, md - scale * r @ ms


def icp(src, dst, r, s, t, iters=60):
    kd_dst = tree(dst)
    for _ in range(iters):
        cur = (s * (r @ src.T)).T + t
        j, _ = nearest(kd_dst, cur)
        kd_cur = tree(cur)
        k, _ = nearest(kd_cur, dst)
        r, s, t = umeyama(np.vstack([src, src[k]]), np.vstack([dst[j], dst]))
    cur = (s * (r @ src.T)).T + t
    d1 = nearest(kd_dst, cur)[1].mean()
    d2 = nearest(tree(cur), dst)[1].mean()
    return r, s, t, (d1 + d2) / 2


def proper_rotations():
    out = []
    for perm in ((0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)):
        for sx in (1, -1):
            for sy in (1, -1):
                for sz in (1, -1):
                    m = np.zeros((3, 3))
                    for row, (col, sg) in enumerate(zip(perm, (sx, sy, sz))):
                        m[row, col] = sg
                    if np.linalg.det(m) > 0:
                        out.append(m)
    return out


def pca(points):
    c = points - points.mean(0)
    w, v = np.linalg.eigh(c.T @ c)
    v = v[:, np.argsort(w)[::-1]]
    if np.linalg.det(v) < 0:
        v[:, 2] *= -1
    return v


def fit(src, dst):
    best = None
    ps, pd = pca(src), pca(dst)
    for flip in proper_rotations():
        r = pd @ flip @ ps.T
        s = np.ptp(dst, 0).max() / np.ptp(src, 0).max()
        t = dst.mean(0) - s * r @ src.mean(0)
        cand = icp(src, dst, r, s, t)
        if best is None or cand[3] < best[3]:
            best = cand
    return best


def snap(src, dst, r, s, t, limit=15.0):
    # Box-like pickups let ICP settle a few degrees off axis; the game lays them square.
    best = max(proper_rotations(), key=lambda q: np.trace(q.T @ r))
    angle = math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(best.T @ r) - 1) / 2))))
    if angle > limit:
        return r, s, t
    kd = tree(dst)
    for _ in range(30):
        rs = (best @ src.T).T
        j, _ = nearest(kd, (s * rs) + t)
        k, _ = nearest(tree((s * rs) + t), dst)
        a = np.vstack([rs, rs[k]])
        b = np.vstack([dst[j], dst])
        am, bm = a.mean(0), b.mean(0)
        s = ((a - am) * (b - bm)).sum() / ((a - am) ** 2).sum()
        t = bm - s * am
    return best, s, t


def slide_pose(glb, plm, name):
    # Muzzle (game +X) to local +Z, gun top (game -Y) to local -Y, side to side.
    r = np.array([[0.0, 0.0, -1.0], [0.0, 1.0, 0.0], [1.0, 0.0, 0.0]])
    k = SLIDE[name]
    length = k["length"] or np.ptp(plm[:, 2])
    s = length / (np.ptp(glb[:, 0]) if k["length"] else (k["front"] - k["rear"]) * 256.0)
    anchor = np.array([k["rear"] * 256.0, -k["top"] * 256.0, 0.0])
    target = np.array([(plm[:, 0].min() + plm[:, 0].max()) / 2, plm[:, 1].min(), plm[:, 2].min()])
    return r, s, target - s * r @ anchor


def render(name, plm_v, plm_t, glb_v, glb_t, out):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "OBJECT"
    scene.render.resolution_x, scene.render.resolution_y = 520, 520
    scene.render.film_transparent = False
    scene.world = bpy.data.worlds.new("w")
    scene.world.color = (0.12, 0.13, 0.15)

    def obj(label, v, t, color):
        me = bpy.data.meshes.new(label)
        me.from_pydata([tuple(p) for p in v], [], [tuple(int(i) for i in f) for f in t])
        ob = bpy.data.objects.new(label, me)
        ob.color = color
        scene.collection.objects.link(ob)
        return ob

    obj("glb", glb_v, glb_t, (0.75, 0.72, 0.65, 1))
    wire = obj("plm", plm_v, plm_t, (1, 0.1, 0.1, 1))
    wire.display_type = "WIRE"
    wire.show_in_front = True
    mod = wire.modifiers.new("w", "WIREFRAME")
    lo, hi = np.minimum(plm_v.min(0), glb_v.min(0)), np.maximum(plm_v.max(0), glb_v.max(0))
    mod.thickness = max(0.6, 0.004 * (hi - lo).max())
    hand = bpy.data.objects.new("hand", bpy.data.meshes.new("hand"))
    scene.collection.objects.link(hand)
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=max(1.5, 0.02 * (hi - lo).max()))
    bm.to_mesh(hand.data)
    hand.location = Vector(HAND)
    hand.color = (0.1, 0.9, 0.2, 1)
    hand.show_in_front = True
    center = (lo + hi) / 2
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = (hi - lo).max() * 1.15
    paths = []
    # Game frame is Y-down; views are labelled by the local axes they show.
    for label, right, up in (("XY", (1, 0, 0), (0, -1, 0)), ("ZY", (0, 0, 1), (0, -1, 0)),
                             ("XZ", (1, 0, 0), (0, 0, 1))):
        d = (hi - lo).max() * 3
        r, u = Vector(right), Vector(up)
        back = r.cross(u)
        cam.matrix_world = Matrix((
            (r.x, u.x, back.x, center[0] + back.x * d),
            (r.y, u.y, back.y, center[1] + back.y * d),
            (r.z, u.z, back.z, center[2] + back.z * d),
            (0, 0, 0, 1)))
        cam.data.clip_end = d * 4
        p = os.path.join(out, "%s_%s.png" % (name, label))
        scene.render.filepath = p
        bpy.ops.render.render(write_still=True)
        paths.append(p)
    return paths


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--plm-dir", required=True)
    ap.add_argument("--glb-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default="")
    ap.add_argument("--bg-dir", default="")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    ipd = load_ipd2gltf()
    rng = np.random.default_rng(1)
    rows = {}
    for label, plm, item, unq, mode in WEAPONS:
        if a.only and plm not in a.only.split(","):
            continue
        pv, pt = plm_tris(ipd, os.path.join(a.plm_dir, plm + ".PLM"))
        gv, gt = glb_mesh(os.path.join(a.glb_dir, unq + ".glb"))
        if mode == "fit":
            r, s, t, err = fit(sample(gv, gt, 900, rng), sample(pv, pt, 900, rng))
        else:
            r, s, t = slide_pose(gv, pv, plm)
            err = float("nan")
        placed = (s * (r @ gv.T)).T + t
        rows[plm] = dict(item=item, unq=unq, mode=mode, r=r.tolist(), s=s, t=t.tolist(), err=err,
                         glb_min=gv.min(0).tolist(), glb_max=gv.max(0).tolist(),
                         placed_min=placed.min(0).tolist(), placed_max=placed.max(0).tolist(),
                         plm_min=pv.min(0).tolist(), plm_max=pv.max(0).tolist(),
                         renders=render(plm, pv, pt, placed, gt, a.out))
        print("%-8s %s err=%.2f s=%.4f t=%s" % (plm, unq, err, s, np.round(t, 1)), flush=True)
    world = {}
    for lm, cell, item, unq in WORLD if a.bg_dir else []:
        if a.only and lm not in a.only.split(","):
            continue
        pv, pt = plm_tris(ipd, os.path.join(a.bg_dir, cell if "." in cell else cell + ".IPD"), lm)
        used = sorted({i for t in pt for i in t})
        remap = {o: n for n, o in enumerate(used)}
        pv, pt = pv[used], [tuple(remap[i] for i in t) for t in pt]
        gv, gt = glb_mesh(os.path.join(a.glb_dir, unq + ".glb"))
        src, dst = sample(gv, gt, 900, rng), sample(pv, pt, 900, rng)
        r, s, t, err = fit(src, dst)
        r, s, t = snap(src, dst, r, s, t)
        placed = (s * (r @ gv.T)).T + t
        world[lm] = dict(item=item, unq=unq, r=r.tolist(), s=s, t=t.tolist(), err=err,
                         renders=render(lm, pv, pt, placed, gt, a.out))
        print("%-8s %s err=%.2f s=%.4f t=%s size=%s" % (lm, unq, err, s, np.round(t, 1), np.ptp(pv, 0)),
              flush=True)
    with open(os.path.join(a.out, "held_fit.json" if rows else "world_fit.json"), "w") as f:
        json.dump(rows or world, f, indent=1)


main()
