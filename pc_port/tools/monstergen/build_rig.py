#!/usr/bin/env python3
"""Bind a static mesh, modelled at a character's rest frame, to the game's own
skeleton and write the SH_RIG glTF the engine loads (pc_skin_chara.c).

    python3 -I build_rig.py SKELETON.json MESH.glb OUT.glb \
        [--albedo A.png] [--normal N.png] [--orm ORM.png] [--name LABEL]

SKELETON.json comes from skeleton.py; MESH.glb is one triangle mesh in glTF
metres (Y up) posed exactly like that skeleton (creature.py writes one, or
model your own over the rig template). Joints are named SH_BONE_<nn>, one per
bone the game draws, with inverse bind matrices that are the exact inverse of
the game's rest matrices, so the engine needs no retargeting: each vertex
rides its bones with the original PSX animation.

Weights: every vertex goes to its nearest bone segment and blends with that
bone's parent, children and siblings by distance, so joints bend smoothly.
"""

import argparse
import json
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rigshape  # noqa: E402

Q12 = 4096.0
UNITS = 256.0


def read_glb(path):
    d = open(path, "rb").read()
    magic, ver, total = struct.unpack_from("<III", d, 0)
    if magic != 0x46546C67:
        raise SystemExit("%s is not a GLB" % path)
    off, js, binb = 12, None, b""
    while off < total:
        ln, typ = struct.unpack_from("<II", d, off)
        chunk = d[off + 8:off + 8 + ln]
        if typ == 0x4E4F534A:
            js = json.loads(chunk)
        elif typ == 0x004E4942:
            binb = chunk
        off += 8 + ln
    return js, binb


def accessor(js, binb, idx):
    a = js["accessors"][idx]
    v = js["bufferViews"][a["bufferView"]]
    ncomp = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}[a["type"]]
    fmt = {5126: "f", 5125: "I", 5123: "H", 5121: "B"}[a["componentType"]]
    size = struct.calcsize(fmt)
    stride = v.get("byteStride", size * ncomp)
    base = v.get("byteOffset", 0) + a.get("byteOffset", 0)
    out = []
    for i in range(a["count"]):
        vals = struct.unpack_from("<%d%s" % (ncomp, fmt), binb, base + i * stride)
        out.append(vals if ncomp > 1 else vals[0])
    return out


def load_mesh(path):
    js, binb = read_glb(path)
    prim = js["meshes"][0]["primitives"][0]
    at = prim["attributes"]
    pos = accessor(js, binb, at["POSITION"])
    nrm = accessor(js, binb, at["NORMAL"]) if "NORMAL" in at else [(0, 1, 0)] * len(pos)
    uv = accessor(js, binb, at["TEXCOORD_0"]) if "TEXCOORD_0" in at else [(0, 0)] * len(pos)
    idx = accessor(js, binb, prim["indices"]) if "indices" in prim else list(range(len(pos)))
    node = next((n for n in js.get("nodes", []) if n.get("mesh") == 0), {})
    if any(k in node for k in ("matrix", "rotation", "scale")) or any(abs(x) > 1e-6 for x in node.get("translation", [0, 0, 0])):
        raise SystemExit("%s: the mesh node carries a transform; apply it before export" % path)
    return pos, nrm, uv, idx


# ---- skeleton --------------------------------------------------------------

def mat_inv3(R):
    a, b, c, d, e, f, g, h, i = R
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    return [(e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det,
            (f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det,
            (d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det]


def mul3(A, B):
    return [sum(A[r * 3 + k] * B[k * 3 + c] for k in range(3)) for r in range(3) for c in range(3)]


def mulv(A, v):
    return [A[r * 3] * v[0] + A[r * 3 + 1] * v[1] + A[r * 3 + 2] * v[2] for r in range(3)]


def orthonormal(R):
    """Nearest rotation (a few Newton polar iterations): node TRS must not skew."""
    M = list(R)
    for _ in range(12):
        inv = mat_inv3(M)
        invT = [inv[c * 3 + r] for r in range(3) for c in range(3)]
        M = [(M[k] + invT[k]) * 0.5 for k in range(9)]
    return M


def quat(R):
    m00, m01, m02, m10, m11, m12, m20, m21, m22 = R
    tr = m00 + m11 + m22
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        return [(m21 - m12) / s, (m02 - m20) / s, (m10 - m01) / s, 0.25 * s]
    if m00 > m11 and m00 > m22:
        s = math.sqrt(1.0 + m00 - m11 - m22) * 2
        return [0.25 * s, (m01 + m10) / s, (m02 + m20) / s, (m21 - m12) / s]
    if m11 > m22:
        s = math.sqrt(1.0 + m11 - m00 - m22) * 2
        return [(m01 + m10) / s, 0.25 * s, (m12 + m21) / s, (m02 - m20) / s]
    s = math.sqrt(1.0 + m22 - m00 - m11) * 2
    return [(m02 + m20) / s, (m12 + m21) / s, 0.25 * s, (m10 - m01) / s]


F = [1, 0, 0, 0, -1, 0, 0, 0, 1]


def game_rest(b):
    return [x / Q12 for x in b["R"]], [float(x) for x in b["T"]]


def to_gltf_pos(p):
    return [p[0] / UNITS, -p[1] / UNITS, p[2] / UNITS]


def to_game_pos(p):
    return [p[0] * UNITS, -p[1] * UNITS, p[2] * UNITS]


def ibm_of(b):
    """C^-1 * inverse(game rest) * C, C = UNITS * F: glTF point -> game bone-local / UNITS, mirrored back."""
    R, T = game_rest(b)
    Ri = mat_inv3(R)
    t = mulv(Ri, T)
    # game local = Ri * (p_game - T);  p_game = UNITS * F * p_gltf;  ibm returns F * local / UNITS
    M3 = mul3(F, mul3(Ri, F))
    tt = [-t[0] / UNITS, t[1] / UNITS, -t[2] / UNITS]
    # column-major 4x4
    return [M3[0], M3[3], M3[6], 0, M3[1], M3[4], M3[7], 0, M3[2], M3[5], M3[8], 0, tt[0], tt[1], tt[2], 1]


def weights(sk, pos, falloff):
    """Nearest capsule by distance over its radius, blended with the bones
    that meet it (parent, children, siblings)."""
    caps = rigshape.capsules(sk)
    drawn = list(caps)
    near = {}
    for i, c in caps.items():
        n = set(c[5])
        p = c[4]
        if p is not None and p in caps:
            n.add(p)
            n.update(k for k in caps[p][5] if k != i)
        else:
            n.update(k for k, cc in caps.items() if (cc[4] is None or cc[4] not in caps) and k != i)
        near[i] = n
    out = []
    for p in pos:
        g = to_game_pos(p)
        ratio = {b: rigshape.capsule_ratio(caps[b], g) for b in drawn}
        best = min(ratio, key=ratio.get)
        rmin = max(ratio[best], 0.25)
        ws = []
        for b in [best] + sorted(near[best]):
            w = (rmin / max(ratio[b], 1e-3)) ** falloff
            if w > 0.04:
                ws.append((w, b))
        ws.sort(reverse=True)
        ws = ws[:4]
        s = sum(w for w, _ in ws)
        out.append([(b, w / s) for w, b in ws])
    return out, drawn


# ---- glTF ------------------------------------------------------------------

class Writer:
    def __init__(self):
        self.bin = bytearray()
        self.views, self.accs = [], []

    def view(self, data, target=None):
        while len(self.bin) % 4:
            self.bin.append(0)
        v = {"buffer": 0, "byteOffset": len(self.bin), "byteLength": len(data)}
        if target:
            v["target"] = target
        self.bin += data
        self.views.append(v)
        return len(self.views) - 1

    def acc(self, fmt, ncomp, comp, typ, rows, target=None, minmax=False):
        data = b"".join(struct.pack("<%d%s" % (ncomp, fmt), *r) if ncomp > 1 else struct.pack("<" + fmt, r)
                        for r in rows)
        a = {"bufferView": self.view(data, target), "componentType": comp, "count": len(rows), "type": typ}
        if minmax:
            a["min"] = [min(r[k] for r in rows) for k in range(ncomp)]
            a["max"] = [max(r[k] for r in rows) for k in range(ncomp)]
        self.accs.append(a)
        return len(self.accs) - 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("skeleton")
    ap.add_argument("mesh")
    ap.add_argument("out")
    ap.add_argument("--albedo")
    ap.add_argument("--normal")
    ap.add_argument("--orm")
    ap.add_argument("--name", default="")
    ap.add_argument("--falloff", type=float, default=6.0)
    a = ap.parse_args()

    sk = json.load(open(a.skeleton))
    pos, nrm, uv, idx = load_mesh(a.mesh)
    wts, drawn = weights(sk, pos, a.falloff)
    write_rig(a, sk, pos, nrm, uv, idx, wts, drawn)


def write_rig(a, sk, pos, nrm, uv, idx, wts, drawn):
    """Também aceita pesos interpolados da malha de controle, sem reprojetá-los."""
    jidx = {b: k for k, b in enumerate(drawn)}

    bones = sk["bones"]
    W = Writer()
    nodes = []
    # One node per game bone, in its parent's frame; joints are the drawn ones.
    world = {b["index"]: game_rest(b) for b in bones}
    for b in bones:
        R, T = world[b["index"]]
        p = b["parent"]
        if 0 <= p < len(bones) and p != b["index"]:
            PR, PT = world[p]
            PRi = mat_inv3(PR)
            LR = mul3(PRi, R)
            LT = mulv(PRi, [T[k] - PT[k] for k in range(3)])
        else:
            LR, LT = R, T
        Rg = orthonormal(mul3(F, mul3(LR, F)))
        nodes.append({"name": "SH_BONE_%02d" % b["index"], "translation": to_gltf_pos(LT),
                      "rotation": quat(Rg), "children": []})
    roots = []
    for b in bones:
        p = b["parent"]
        if 0 <= p < len(bones) and p != b["index"]:
            nodes[p]["children"].append(b["index"])
        else:
            roots.append(b["index"])
    for n in nodes:
        if not n["children"]:
            del n["children"]

    joints = [b for b in drawn]
    ibm = W.acc("f", 16, 5126, "MAT4", [tuple(ibm_of(bones[b])) for b in joints])
    jrows, wrows = [], []
    for vw in wts:
        j = [jidx[b] for b, _ in vw] + [0] * (4 - len(vw))
        w = [x for _, x in vw] + [0.0] * (4 - len(vw))
        jrows.append(tuple(j))
        wrows.append(tuple(w))
    attrs = {"POSITION": W.acc("f", 3, 5126, "VEC3", [tuple(p) for p in pos], 34962, True),
             "NORMAL": W.acc("f", 3, 5126, "VEC3", [tuple(n) for n in nrm], 34962),
             "TEXCOORD_0": W.acc("f", 2, 5126, "VEC2", [tuple(t) for t in uv], 34962),
             "JOINTS_0": W.acc("H", 4, 5123, "VEC4", jrows, 34962),
             "WEIGHTS_0": W.acc("f", 4, 5126, "VEC4", wrows, 34962)}
    ind = W.acc("I", 1, 5125, "SCALAR", idx, 34963)

    images, textures = [], []

    def tex(path):
        if path is None:
            return None
        for k, im in enumerate(images):
            if im["name"] == os.path.basename(path):
                return k
        images.append({"bufferView": W.view(open(path, "rb").read()), "mimeType": "image/png",
                       "name": os.path.basename(path)})
        textures.append({"sampler": 0, "source": len(images) - 1})
        return len(textures) - 1

    mat = {"name": "creature", "pbrMetallicRoughness": {"metallicFactor": 1.0, "roughnessFactor": 1.0}}
    t = tex(a.albedo)
    if t is not None:
        mat["pbrMetallicRoughness"]["baseColorTexture"] = {"index": t}
    t = tex(a.normal)
    if t is not None:
        mat["normalTexture"] = {"index": t}
    t = tex(a.orm)
    if t is not None:
        mat["pbrMetallicRoughness"]["metallicRoughnessTexture"] = {"index": t}
        mat["occlusionTexture"] = {"index": t}

    mesh_node = len(nodes)
    nodes.append({"name": "body", "mesh": 0, "skin": 0})
    rig_node = len(nodes)
    nodes.append({"name": "SH_RIG", "extras": {"skeleton": sk["name"], "anm": sk["anm"],
                                               "keyframe": sk["keyframe"], "label": a.name}})
    doc = {"asset": {"version": "2.0", "generator": "sh1pc monstergen build_rig"},
           "scene": 0, "scenes": [{"nodes": roots + [mesh_node, rig_node]}], "nodes": nodes,
           "skins": [{"joints": joints, "inverseBindMatrices": ibm, "skeleton": roots[0]}],
           "meshes": [{"name": "body", "primitives": [{"attributes": attrs, "indices": ind, "material": 0,
                                                       "mode": 4}]}],
           "materials": [mat], "accessors": W.accs, "bufferViews": W.views,
           "buffers": [{"byteLength": len(W.bin)}]}
    if images:
        doc.update(images=images, textures=textures,
                   samplers=[{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}])
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    binb = bytes(W.bin) + b"\0" * (-len(W.bin) % 4)
    glb = (struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(binb)) +
           struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(binb), 0x004E4942) + binb)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    open(a.out, "wb").write(glb)
    used = {}
    for vw in wts:
        used[vw[0][0]] = used.get(vw[0][0], 0) + 1
    print("%s: %d verts, %d tris, %d joints; dominant verts per bone %s; %.1f MB" % (
        a.out, len(pos), len(idx) // 3, len(joints), dict(sorted(used.items())), len(glb) / 1e6))


if __name__ == "__main__":
    main()
