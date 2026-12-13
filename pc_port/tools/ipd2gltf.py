#!/usr/bin/env python3
"""
ipd2gltf - export Silent Hill 1 map chunks (.IPD) to glTF binary (.glb).

Pure Python 3 standard library (no numpy / Pillow / Blender needed). Meant as the
first step of replacing world geometry with high-poly art: it gives artists the
ORIGINAL static geometry, instance placement, textures and collision in a form
Blender opens directly, so a replacement can be modelled in place.

    # one chunk, straight from the disc image (the .cue works too)
    python3 -I ipd2gltf.py --disc "Silent Hill (USA).bin" THRFF03 -o out/ --collision

    # a chunk plus its 8 neighbours, one combined .glb, textures also dumped as PNG
    python3 -I ipd2gltf.py --disc "Silent Hill (USA).bin" THRFF03 --neighbors 1 \\
            -o out/ --collision --merge opening_street.glb --png-dir out/tex

    # from an already extracted tree (needs BG/*.IPD, BG/*.PLM, BG/*.TIM)
    python3 -I ipd2gltf.py --tree extracted/ THRFF03 -o out/

Output coordinates (see ipd2gltf.README.md): glTF Y-up, right-handed, 1 unit = 1
original world unit (--scale to change), mapping  gltf = (x, -y, -z)  of the game's
Q23.8 (+Y down) space, so Blender sees the plan view with game +X right and game +Z up
the screen. Chunks are placed at their world cell origin so neighbouring files line up.

Extracted disc data is copyrighted: write the output OUTSIDE the repository.
"""

import argparse
import importlib.util
import json
import math
import os
import re
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
CELL = 40.0            # world units per chunk cell (CHUNK_CELL_SIZE = Q12(40))
Q8 = 256.0
Q12 = 4096.0
IPD_MAGIC = 20
LM_MAGIC = 0x30
LM_VERSION = 6


def _load_sibling(name):
    spec = importlib.util.spec_from_file_location("sh_" + name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_tim2png = _load_sibling("tim2png")


def u16(d, o):
    return d[o] | (d[o + 1] << 8)


def s16(d, o):
    v = d[o] | (d[o + 1] << 8)
    return v - 0x10000 if v & 0x8000 else v


def u32(d, o):
    return d[o] | (d[o + 1] << 8) | (d[o + 2] << 16) | (d[o + 3] << 24)


def s32(d, o):
    v = u32(d, o)
    return v - 0x100000000 if v & 0x80000000 else v


def cstr8(d, o):
    return bytes(d[o:o + 8]).split(b"\0")[0].decode("ascii", "replace")


# --------------------------------------------------------------------------- sources

class DiscSource:
    def __init__(self, path):
        _disc = _load_sibling("sh_disc")
        self.disc = _disc.Disc(path)

    def has(self, rel):
        return rel.upper() in self.disc.entries

    def read(self, rel):
        return self.disc.read(rel)

    def list(self, directory, suffix):
        return [p for p in self.disc.names(directory) if p.upper().endswith(suffix)]


class TreeSource:
    def __init__(self, root):
        self.root = root

    def _find(self, rel):
        d, f = os.path.split(rel)
        base = os.path.join(self.root, d)
        if not os.path.isdir(base):
            return None
        for n in os.listdir(base):
            if n.upper() == f.upper():
                return os.path.join(base, n)
        return None

    def has(self, rel):
        return self._find(rel) is not None

    def read(self, rel):
        p = self._find(rel)
        if p is None:
            raise KeyError(rel)
        with open(p, "rb") as f:
            return f.read()

    def list(self, directory, suffix):
        base = os.path.join(self.root, directory)
        if not os.path.isdir(base):
            return []
        return [directory + "/" + n for n in sorted(os.listdir(base)) if n.upper().endswith(suffix)]


# --------------------------------------------------------------------------- LM parsing

class Mesh:
    __slots__ = ("verts", "prims", "groups", "slot_vertex")


class Model:
    def __init__(self, name, source, vertex_offset, flags, meshes):
        self.name = name
        self.source = source
        self.vertex_offset = vertex_offset
        self.flags = flags
        self.meshes = meshes


def parse_lm(d, base, source_name):
    """Parse an s_LmHeader living at `base` in `d` (all pointers are base-relative)."""
    if base + 20 > len(d) or d[base] != LM_MAGIC:
        raise ValueError("%s: no LM header at 0x%X" % (source_name, base))
    if d[base + 1] != LM_VERSION:
        raise ValueError("%s: LM version %d (expected %d)" % (source_name, d[base + 1], LM_VERSION))
    mat_count = d[base + 3]
    mat_ptr = base + u32(d, base + 4)
    materials = [cstr8(d, mat_ptr + i * 24) for i in range(mat_count)]
    model_count = d[base + 8]
    mhdrs = base + u32(d, base + 0xC)
    models = {}
    order = []
    for m in range(model_count):
        h = mhdrs + m * 16
        name = cstr8(d, h)
        mesh_count = d[h + 8]
        vo = d[h + 9]
        flags = d[h + 11]
        mp = base + u32(d, h + 0xC)
        meshes = []
        for k in range(mesh_count):
            q = mp + k * 24
            pc, vc, nc, uc = d[q], d[q + 1], d[q + 2], d[q + 3]
            pp = base + u32(d, q + 4)
            vxy = base + u32(d, q + 8)
            vz = base + u32(d, q + 0xC)
            np_ = base + u32(d, q + 0x10)
            up = base + u32(d, q + 0x14)
            me = Mesh()
            me.verts = [(s16(d, vxy + i * 4), s16(d, vxy + i * 4 + 2), s16(d, vz + i * 2))
                        for i in range(vc)]
            me.groups = [(struct.unpack_from("<bbb", d, np_ + i * 4), d[np_ + i * 4 + 3])
                         for i in range(nc)]
            # per-vertex normal slots: group g owns the next `count` entries of the
            # vertex-index list at +0x14 (the game shades each slot in place).
            me.slot_vertex = list(d[up:up + uc])
            me.prims = []
            for i in range(pc):
                b = pp + i * 20
                me.prims.append(dict(
                    clut=u16(d, b + 2),
                    flags=u16(d, b + 6),
                    uv=[(d[b + o], d[b + o + 1]) for o in (0, 4, 8, 0xA)],
                    vidx=list(d[b + 0xC:b + 0x10]),
                    nidx=list(d[b + 0x10:b + 0x14]),
                ))
            meshes.append(me)
        mod = Model(name, source_name, vo, flags, meshes)
        models[name] = mod
        order.append(name)
    return materials, models, order


def slot_normals(mesh):
    """slot index -> (nx,ny,nz) unit-ish normal in game space, via the group counts."""
    out = []
    for (n, cnt) in mesh.groups:
        for _ in range(cnt):
            out.append(n)
    return out


# --------------------------------------------------------------------------- IPD parsing

class Chunk:
    pass


def parse_ipd(d, name):
    if d[0] != IPD_MAGIC:
        raise ValueError("%s: not an IPD (magic %d)" % (name, d[0]))
    c = Chunk()
    c.name = name
    c.cell_x = d[2] - 256 if d[2] > 127 else d[2]
    c.cell_z = d[3] - 256 if d[3] > 127 else d[3]
    lm_off = u32(d, 4)
    model_count, buf_count = d[8], d[9]
    info_off, bufs_off = u32(d, 0x14), u32(d, 0x18)
    c.infos = []
    for i in range(model_count):
        b = info_off + i * 16
        c.infos.append((bool(d[b]), cstr8(d, b + 4)))
    c.buffers = []
    for i in range(buf_count):
        b = bufs_off + i * 24
        n_inst, n_bb = d[b], d[b + 1]
        inst_off, bb_off = u32(d, b + 12), u32(d, b + 16)
        insts = []
        for k in range(n_inst):
            o = inst_off + k * 36
            idx = u32(d, o)
            m = [[s16(d, o + 4 + (r * 3 + cc) * 2) for cc in range(3)] for r in range(3)]
            t = (s32(d, o + 24), s32(d, o + 28), s32(d, o + 32))
            insts.append((idx, m, t))
        bbs = []
        for k in range(n_bb):
            o = bb_off + k * 8
            bbs.append((s16(d, o), s16(d, o + 2), s16(d, o + 4), s16(d, o + 6)))
        c.buffers.append(dict(instances=insts, billboards=bbs))
    c.lm_off = lm_off
    c.coll = parse_collision(d)
    return c


def parse_collision(d):
    cb = 0x54
    bf = u32(d, cb + 8)
    nv, ns, nsub, n18 = bf & 255, (bf >> 8) & 255, (bf >> 16) & 255, (bf >> 24) & 255
    vo, so, subo, o18 = (cb + u32(d, cb + o) for o in (0xC, 0x10, 0x14, 0x18))
    col = dict(pos_x=s32(d, cb) / Q8, pos_z=s32(d, cb + 4) / Q8, walls=[], poles=[], surfaces=[])
    verts = [(s16(d, vo + i * 6) / Q8, s16(d, vo + i * 6 + 2) / Q8, s16(d, vo + i * 6 + 4) / Q8)
             for i in range(nv)]
    surfaces = []
    for i in range(ns):
        b = so + i * 12
        fl = u16(d, b + 6)
        surfaces.append(dict(x=s16(d, b) / Q8, h=s16(d, b + 2) / Q8, z=s16(d, b + 4) / Q8,
                             ground=fl & 31, disable=(fl >> 5) & 7,
                             tilt_x=s16(d, b + 8) / Q8, tilt_z=s16(d, b + 10) / Q8))
    col["surfaces"] = surfaces
    for i in range(nsub):
        b = subo + i * 10
        v0, v1, s0, s1 = d[b + 6], d[b + 7], d[b + 8], d[b + 9]
        if v0 < nv and v1 < nv:
            col["walls"].append(dict(a=verts[v0], b=verts[v1], s0=s0, s1=s1,
                                     g0=surfaces[s0]["ground"] if s0 < ns else None,
                                     g1=surfaces[s1]["ground"] if s1 < ns else None))
    for i in range(n18):
        b = o18 + i * 10
        col["poles"].append(dict(x=s16(d, b + 2) / Q8, y=s16(d, b + 4) / Q8, z=s16(d, b + 6) / Q8,
                                 r=u16(d, b + 8) / Q8, ground=u16(d, b) & 31))
    return col


# --------------------------------------------------------------------------- PNG / GLB helpers

def png_bytes(w, h, rgba):
    raw = bytearray()
    stride = w * 4
    for y in range(h):
        raw.append(0)
        raw += rgba[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))


class Gltf:
    """Minimal glTF 2.0 writer (one buffer, embedded PNGs)."""

    def __init__(self):
        self.bin = bytearray()
        self.views, self.accessors, self.images, self.textures = [], [], [], []
        self.materials, self.meshes, self.nodes = [], [], []
        self.samplers = [dict(magFilter=9728, minFilter=9986, wrapS=10497, wrapT=10497)]
        self._img_cache = {}
        self._mat_cache = {}

    def _view(self, data, target=None):
        while len(self.bin) % 4:
            self.bin.append(0)
        v = dict(buffer=0, byteOffset=len(self.bin), byteLength=len(data))
        if target:
            v["target"] = target
        self.bin += data
        self.views.append(v)
        return len(self.views) - 1

    def accessor(self, data, ctype, comp, count, target=None, minmax=None, normalized=False):
        a = dict(bufferView=self._view(data, target), componentType=comp, count=count, type=ctype)
        if minmax:
            a["min"], a["max"] = minmax
        if normalized:
            a["normalized"] = True
        self.accessors.append(a)
        return len(self.accessors) - 1

    def image(self, key, png):
        if key in self._img_cache:
            return self._img_cache[key]
        self.images.append(dict(bufferView=self._view(png), mimeType="image/png", name=key))
        self.textures.append(dict(sampler=0, source=len(self.images) - 1, name=key))
        self._img_cache[key] = len(self.textures) - 1
        return self._img_cache[key]

    def material(self, key, build):
        if key not in self._mat_cache:
            self.materials.append(build())
            self._mat_cache[key] = len(self.materials) - 1
        return self._mat_cache[key]

    def to_glb(self, scene_nodes, extras=None):
        doc = dict(asset=dict(version="2.0", generator="ipd2gltf (sh1pc)"),
                   scene=0, scenes=[dict(nodes=scene_nodes)], nodes=self.nodes,
                   meshes=self.meshes, materials=self.materials, accessors=self.accessors,
                   bufferViews=self.views, buffers=[dict(byteLength=len(self.bin))])
        if self.images:
            doc.update(images=self.images, textures=self.textures, samplers=self.samplers)
        if extras:
            doc["scenes"][0]["extras"] = extras
        js = json.dumps(doc, separators=(",", ":")).encode()
        js += b" " * (-len(js) % 4)
        binb = bytes(self.bin) + b"\0" * (-len(self.bin) % 4)
        total = 12 + 8 + len(js) + 8 + len(binb)
        return (struct.pack("<III", 0x46546C67, 2, total) +
                struct.pack("<II", len(js), 0x4E4F534A) + js +
                struct.pack("<II", len(binb), 0x004E4942) + binb)


# --------------------------------------------------------------------------- geometry build

def vsub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def vcross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def vdot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def vnorm(a):
    ln = math.sqrt(vdot(a, a))
    return (a[0] / ln, a[1] / ln, a[2] / ln) if ln > 1e-9 else (0.0, -1.0, 0.0)


# Fixed pseudo-light used for COLOR_0. The game has NO baked vertex colours in world
# geometry: shade is computed per frame from the stored normals and the live
# g_WorldEnvWork light, so there is nothing "original" to export. This is a stand-in
# (game space, +Y down => "up" is -Y) so the preview is not flat; pass
# --vertex-colors none to omit the attribute.
LIGHT = vnorm((0.35, -1.0, 0.25))


def shade_of(n_game):
    return 0.45 + 0.55 * max(0.0, vdot(n_game, LIGHT))


class Builder:
    def __init__(self, src, opts):
        self.src = src
        self.opts = opts
        self.k = opts.scale
        self.tim_cache = {}
        self.dims = {}
        self.stats = dict(uv_oob_prims=0, missing_tim=0, degenerate_tris=0, winding_agree=0,
                          winding_disagree=0, no_normal=0, slot_mismatch=0, bad_material=0)

    # -- textures
    def tim(self, name):
        if name not in self.tim_cache:
            rel = "BG/%s.TIM" % name
            self.tim_cache[name] = self.src.read(rel) if self.src.has(rel) else None
        return self.tim_cache[name]

    def tim_dims(self, name):
        """(width, height) in texels of a TIM's image block, without decoding it."""
        if name is None:
            return (256, 256)
        if name not in self.dims:
            data = self.tim(name)
            if data is None:
                self.stats["missing_tim"] += 1
                self.dims[name] = (256, 256)
            else:
                flags = u32(data, 4)
                p = 8 + (u32(data, 8) if (flags >> 3) & 1 else 0)
                cw, h = u16(data, p + 8), u16(data, p + 10)
                bpp = flags & 7
                self.dims[name] = ({0: cw * 4, 1: cw * 2, 2: cw}.get(bpp, cw), h)
        return self.dims[name]

    def texture_for(self, g, name, row):
        key = "%s.p%02d" % (name, row)
        data = self.tim(name)
        if data is None:
            return None
        rgba, w, h, rows = _tim2png.decode_tim(data, row)
        png = png_bytes(w, h, rgba)
        if self.opts.png_dir:
            os.makedirs(self.opts.png_dir, exist_ok=True)
            p = os.path.join(self.opts.png_dir, key + ".png")
            if not os.path.exists(p):
                with open(p, "wb") as f:
                    f.write(png)
        return g.image(key, png), w, h

    # -- model -> glTF mesh (shared by all instances)
    def build_mesh(self, g, model, mat_names):
        o = self.opts
        k = self.k
        groups = {}                     # (tim,row,semi) -> dict of arrays
        dim_cache = {}
        for mi, me in enumerate(model.meshes):
            normals_by_slot = slot_normals(me)
            vo = model.vertex_offset
            welded = {}
            for pr in me.prims:
                matidx = (pr["flags"] >> 8) & 0x7F
                semi = bool(pr["flags"] & 0x8000)
                if matidx >= len(mat_names):
                    self.stats["bad_material"] += 1
                    tim, row = None, 0
                else:
                    tim, row = mat_names[matidx], pr["clut"] >> 6
                key = (tim, row, semi)
                grp = groups.setdefault(key, dict(pos=[], nrm=[], uv=[], col=[], idx=[], map={}))
                if key not in dim_cache:
                    dim_cache[key] = self.tim_dims(tim)
                W, H = dim_cache[key]
                uv = pr["uv"]
                if o.uv_edge == "inclusive":
                    minu = min(u for u, _ in uv)
                    maxu = max(u for u, _ in uv)
                    minv = min(v for _, v in uv)
                    maxv = max(v for _, v in uv)
                    uvf = [(u + (1 if (u == maxu and maxu > minu) else 0),
                            v + (1 if (v == maxv and maxv > minv) else 0)) for u, v in uv]
                else:
                    uvf = list(uv)
                if any(u > W or v > H for u, v in uvf):
                    self.stats["uv_oob_prims"] += 1
                corners = []
                for c in range(4):
                    vi = pr["vidx"][c] - vo
                    if vi < 0 or vi >= len(me.verts):
                        vi = max(0, min(len(me.verts) - 1, pr["vidx"][c]))
                    ns = pr["nidx"][c]
                    n = None
                    if ns < len(normals_by_slot):
                        nv = normals_by_slot[ns]
                        n = vnorm((nv[0] / 127.0, nv[1] / 127.0, nv[2] / 127.0))
                        if ns < len(me.slot_vertex) and me.slot_vertex[ns] != pr["vidx"][c]:
                            self.stats["slot_mismatch"] += 1
                    else:
                        self.stats["no_normal"] += 1
                    corners.append((vi, n, uvf[c]))
                # PSX FT4 strip: (0,1,2) and (1,3,2)
                for tri in ((0, 1, 2), (1, 3, 2)):
                    ids = [corners[t] for t in tri]
                    if len({i[0] for i in ids}) < 3:
                        self.stats["degenerate_tris"] += 1
                        continue
                    p3 = [me.verts[i[0]] for i in ids]
                    face = vcross(vsub(p3[1], p3[0]), vsub(p3[2], p3[0]))
                    if vdot(face, face) == 0:
                        self.stats["degenerate_tris"] += 1
                        continue
                    face_n = vnorm(face)
                    ns_ = [i[1] for i in ids if i[1] is not None]
                    if ns_:
                        avg = (sum(n[0] for n in ns_), sum(n[1] for n in ns_), sum(n[2] for n in ns_))
                        if vdot(face_n, avg) >= 0:
                            self.stats["winding_agree"] += 1
                        else:
                            self.stats["winding_disagree"] += 1
                    order = ids if not o.flip_winding else [ids[0], ids[2], ids[1]]
                    for (vi, n, (u, v)) in order:
                        wk = (mi, vi, n, u, v)
                        gi = grp["map"].get(wk)
                        if gi is None:
                            x, y, z = me.verts[vi]
                            pos = (k * x / Q8, -k * y / Q8, -k * z / Q8)
                            nn = n if n is not None else face_n
                            ng = (nn[0], -nn[1], -nn[2])
                            if o.flip_winding:
                                pass
                            grp["pos"].append(pos)
                            grp["nrm"].append(ng)
                            grp["uv"].append((u / W, v / H))
                            s = int(255 * shade_of(nn) + 0.5)
                            grp["col"].append((s, s, s, 255))
                            gi = len(grp["pos"]) - 1
                            grp["map"][wk] = gi
                        grp["idx"].append(gi)
        prims = []
        tri_count = 0
        vert_count = 0
        allpos = [q for grp in groups.values() for q in grp["pos"]]
        self.last_bbox = ([min(q[i] for q in allpos) for i in range(3)],
                          [max(q[i] for q in allpos) for i in range(3)]) if allpos else None
        for key in sorted(groups, key=lambda t: (str(t[0]), t[1], t[2])):
            grp = groups[key]
            if not grp["idx"]:
                continue
            tim, row, semi = key
            n = len(grp["pos"])
            pos = b"".join(struct.pack("<3f", *p) for p in grp["pos"])
            mn = [min(p[i] for p in grp["pos"]) for i in range(3)]
            mx = [max(p[i] for p in grp["pos"]) for i in range(3)]
            attrs = dict(POSITION=g.accessor(pos, "VEC3", 5126, n, 34962, (mn, mx)),
                         NORMAL=g.accessor(b"".join(struct.pack("<3f", *p) for p in grp["nrm"]),
                                           "VEC3", 5126, n, 34962),
                         TEXCOORD_0=g.accessor(b"".join(struct.pack("<2f", *p) for p in grp["uv"]),
                                               "VEC2", 5126, n, 34962))
            if o_vcol(self.opts):
                attrs["COLOR_0"] = g.accessor(b"".join(struct.pack("<4B", *p) for p in grp["col"]),
                                              "VEC4", 5121, n, 34962, normalized=True)
            if n < 65535:
                idxb = struct.pack("<%dH" % len(grp["idx"]), *grp["idx"])
                ictype = 5123
            else:
                idxb = struct.pack("<%dI" % len(grp["idx"]), *grp["idx"])
                ictype = 5125
            ia = g.accessor(idxb, "SCALAR", ictype, len(grp["idx"]), 34963)
            prims.append(dict(attributes=attrs, indices=ia,
                              material=self.material_for(g, tim, row, semi), mode=4))
            tri_count += len(grp["idx"]) // 3
            vert_count += n
        return prims, tri_count, vert_count

    def material_for(self, g, tim, row, semi):
        def build():
            name = ("%s.p%02d" % (tim, row)) if tim else "UNTEXTURED"
            if semi:
                name += "_ST"
            m = dict(name=name, doubleSided=True,
                     pbrMetallicRoughness=dict(metallicFactor=0.0, roughnessFactor=1.0,
                                               baseColorFactor=[1, 1, 1, 0.5 if semi else 1.0]),
                     alphaMode="BLEND" if semi else "MASK")
            if not semi:
                m["alphaCutoff"] = 0.5
            tex = self.texture_for(g, tim, row) if tim else None
            if tex is not None:
                m["pbrMetallicRoughness"]["baseColorTexture"] = dict(index=tex[0])
            else:
                m["pbrMetallicRoughness"]["baseColorFactor"] = [0.7, 0.2, 0.7, 1.0]
                m["alphaMode"] = "OPAQUE"
                m.pop("alphaCutoff", None)
            return m
        return g.material(("m", tim, row, semi), build)


def o_vcol(opts):
    return opts.vertex_colors != "none"


# --------------------------------------------------------------------------- collision meshes

def build_collision(g, chunk, opts):
    col = chunk.coll
    k = opts.scale
    out = []
    mat = g.material(("col",), lambda: dict(
        name="COL_REF", doubleSided=True,
        pbrMetallicRoughness=dict(baseColorFactor=[1.0, 0.15, 0.1, 0.35], metallicFactor=0.0,
                                  roughnessFactor=1.0),
        alphaMode="BLEND"))

    def gl(p):
        return (k * p[0], -k * p[1], -k * p[2])

    # walls: vertical quads from each split-vertex's own y up by wall_height
    pos, idx = [], []
    for w in col["walls"]:
        a, b = w["a"], w["b"]
        if a[0] == b[0] and a[2] == b[2]:
            continue
        h = opts.col_wall_height
        q = [gl(a), gl(b), gl((b[0], b[1] - h, b[2])), gl((a[0], a[1] - h, a[2]))]
        base = len(pos)
        pos += q
        idx += [base, base + 1, base + 2, base, base + 2, base + 3]
    nodes = []
    if pos:
        nodes.append(("COL_%s_walls" % chunk.name, pos, idx, dict(kind="wall_segments",
                                                               count=len(col["walls"]),
                                                               wall_height=opts.col_wall_height)))
    # poles / trunks: ptr_18 vertical cylinders, base at y=0 (chunk ground) up to their y
    pos, idx = [], []
    seg = 12
    for p in col["poles"]:
        r = p["r"]
        if r <= 0:
            continue
        y0, y1 = 0.0, p["y"]
        if abs(y1) < 0.1:
            y1 = -opts.col_wall_height
        base = len(pos)
        for i in range(seg):
            ang = 2 * math.pi * i / seg
            x, z = p["x"] + r * math.cos(ang), p["z"] + r * math.sin(ang)
            pos.append(gl((x, y0, z)))
            pos.append(gl((x, y1, z)))
        for i in range(seg):
            j = (i + 1) % seg
            a0, a1, b0, b1 = base + 2 * i, base + 2 * i + 1, base + 2 * j, base + 2 * j + 1
            idx += [a0, b0, b1, a0, b1, a1]
    if pos:
        nodes.append(("COL_%s_poles" % chunk.name, pos, idx, dict(kind="pole_cylinders",
                                                               count=len(col["poles"]))))
    res = []
    for name, pos, idx, extras in nodes:
        n = len(pos)
        mn = [min(p[i] for p in pos) for i in range(3)]
        mx = [max(p[i] for p in pos) for i in range(3)]
        pa = g.accessor(b"".join(struct.pack("<3f", *p) for p in pos), "VEC3", 5126, n, 34962, (mn, mx))
        ia = g.accessor(struct.pack("<%dH" % len(idx), *idx) if n < 65535
                        else struct.pack("<%dI" % len(idx), *idx),
                        "SCALAR", 5123 if n < 65535 else 5125, len(idx), 34963)
        g.meshes.append(dict(name=name, primitives=[dict(attributes=dict(POSITION=pa), indices=ia,
                                                         material=mat, mode=4)]))
        g.nodes.append(dict(name=name, mesh=len(g.meshes) - 1, extras=extras))
        res.append(len(g.nodes) - 1)
    return res, len(col["walls"]), len(col["poles"])


# --------------------------------------------------------------------------- chunk export

def tag_of(name):
    m = re.match(r"^(.*?)([0-9A-F]{4})$", name)
    return m.group(1) if m else name


def conv_matrix(m, t, k, origin):
    """Game (row-major Q12 R, Q8 T) -> glTF column-major 4x4 via C=diag(1,-1,-1)."""
    c = (1.0, -1.0, -1.0)
    cols = []
    for j in range(3):
        cols += [c[i] * c[j] * m[i][j] / Q12 for i in range(3)] + [0.0]
    cols += [k * c[0] * (t[0] / Q8 + origin[0]), k * c[1] * (t[1] / Q8),
             k * c[2] * (t[2] / Q8 + origin[2]), 1.0]
    return cols


class ChunkResult:
    pass


def export_chunk(src, g, builder, name, opts, mesh_cache, global_cache):
    """Add one chunk's nodes to `g`; returns (root_node_index, report)."""
    raw = src.read("BG/%s.IPD" % name)
    chunk = parse_ipd(raw, name)
    lm_mats, lm_models, _ = parse_lm(raw, chunk.lm_off, name + ".IPD")
    tag = tag_of(name)
    glb_rel = "BG/%s_GLB.PLM" % tag
    if tag not in global_cache:
        if src.has(glb_rel):
            gd = src.read(glb_rel)
            global_cache[tag] = (gd,) + parse_lm(gd, 0, tag + "_GLB.PLM")
        else:
            global_cache[tag] = None
    glob = global_cache[tag]
    origin = (chunk.cell_x * CELL, 0.0, chunk.cell_z * CELL) if opts.origin == "world" else (0.0, 0.0, 0.0)
    report = dict(chunk=name, cell=(chunk.cell_x, chunk.cell_z), models=[], instances=0,
                  billboards=0, missing_models=[], triangles=0, vertices=0)
    root_children = []
    seen_models = {}

    def mesh_for(is_global, mname):
        key = (name if not is_global else tag, is_global, mname)
        if key in mesh_cache:
            return mesh_cache[key]
        if is_global:
            if glob is None or mname not in glob[2]:
                mesh_cache[key] = None
                return None
            model, mats = glob[2][mname], glob[1]
        else:
            if mname not in lm_models:
                mesh_cache[key] = None
                return None
            model, mats = lm_models[mname], lm_mats
        prims, tris, verts = builder.build_mesh(g, model, mats)
        g.meshes.append(dict(name=mname, primitives=prims))
        mesh_cache[key] = (len(g.meshes) - 1, tris, verts, is_global, model, builder.last_bbox)
        return mesh_cache[key]

    counter = {}
    n_inst = 0
    for bi, buf in enumerate(chunk.buffers):
        for slot, (midx, m, t) in enumerate(buf["instances"]):
            if midx >= len(chunk.infos):
                report["missing_models"].append("idx%d" % midx)
                continue
            is_global, mname = chunk.infos[midx]
            ref = mesh_for(is_global, mname)
            if ref is None:
                report["missing_models"].append(mname)
                continue
            counter[mname] = counter.get(mname, 0) + 1
            if mname not in seen_models:
                seen_models[mname] = ref
            g.nodes.append(dict(name="%s__i%d" % (mname, n_inst), mesh=ref[0],
                                matrix=conv_matrix(m, t, opts.scale, origin),
                                extras=dict(model=mname, source="global_plm" if is_global else "ipd",
                                            buffer=bi, slot=slot)))
            root_children.append(len(g.nodes) - 1)
            n_inst += 1
            report["triangles"] += ref[1]
            report["vertices"] += ref[2]
        for bn, (x, y, z, typ) in enumerate(buf["billboards"]):
            g.nodes.append(dict(name="BILLBOARD_t%d__i%d" % (typ, report["billboards"]),
                                translation=[opts.scale * (x / Q8 + origin[0]), -opts.scale * y / Q8,
                                             -opts.scale * (z / Q8 + origin[2])],
                                extras=dict(billboard_type=typ, buffer=bi)))
            root_children.append(len(g.nodes) - 1)
            report["billboards"] += 1
    report["instances"] = n_inst
    for mname, ref in seen_models.items():
        bb = ref[5]
        size = [round((bb[1][0] - bb[0][0]) / opts.scale, 2),      # X extent
                round((bb[1][1] - bb[0][1]) / opts.scale, 2),      # height
                round((bb[1][2] - bb[0][2]) / opts.scale, 2)] if bb else None
        report["models"].append(dict(name=mname, instances=counter[mname],
                                     source="global_plm" if ref[3] else "ipd",
                                     triangles=ref[1], vertices=ref[2], size_xyz_world_units=size))
    report["unique_triangles"] = sum(m["triangles"] for m in report["models"])
    report["unique_vertices"] = sum(m["vertices"] for m in report["models"])
    ncol = (0, 0)
    col_nodes = []
    if opts.collision:
        col_nodes, nw, npol = build_collision(g, chunk, opts)
        for ci in col_nodes:
            g.nodes[ci]["translation"] = [opts.scale * origin[0], 0.0, -opts.scale * origin[2]]
        ncol = (nw, npol)
    report["collision_walls"], report["collision_poles"] = ncol
    report["wall_segments_total"] = len(chunk.coll["walls"])
    report["pole_cylinders_total"] = len(chunk.coll["poles"])
    g.nodes.append(dict(name=name, children=root_children + col_nodes,
                        extras=dict(chunk=name, cell_x=chunk.cell_x, cell_z=chunk.cell_z,
                                    units_per_world_unit=opts.scale)))
    return len(g.nodes) - 1, report, chunk


def export_collision_only(src, name, opts):
    raw = src.read("BG/%s.IPD" % name)
    chunk = parse_ipd(raw, name)
    g = Gltf()
    ids, nw, npol = build_collision(g, chunk, opts)
    origin = (chunk.cell_x * CELL, 0.0, chunk.cell_z * CELL) if opts.origin == "world" else (0, 0, 0)
    for ci in ids:
        g.nodes[ci]["translation"] = [opts.scale * origin[0], 0.0, -opts.scale * origin[2]]
    return g.to_glb(ids)


def finish(g, roots):
    return g.to_glb(roots, extras=dict(generator="ipd2gltf", axis="gltf=(x,-y,-z) of game space"))


def neighbours(src, name, radius):
    m = re.match(r"^(.*?)([0-9A-F]{2})([0-9A-F]{2})$", name)
    if not m:
        return [name]
    tag = m.group(1)

    def s8(h):
        v = int(h, 16)
        return v - 256 if v > 127 else v
    cx, cz = s8(m.group(2)), s8(m.group(3))
    out = []
    for dz in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            n = "%s%02X%02X" % (tag, (cx + dx) & 255, (cz + dz) & 255)
            if src.has("BG/%s.IPD" % n):
                out.append(n)
    return out


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("chunks", nargs="*", help="chunk names, e.g. THRFF03 (extension optional)")
    ap.add_argument("--disc", help="Silent Hill raw .bin / .cue")
    ap.add_argument("--tree", help="extracted tree containing BG/")
    ap.add_argument("-o", "--out", default=".", help="output directory (outside the repo!)")
    ap.add_argument("--neighbors", type=int, default=0, metavar="N",
                    help="also export every existing chunk within N cells (Chebyshev)")
    ap.add_argument("--merge", metavar="FILE.glb",
                    help="also write one combined GLB with all chunks")
    ap.add_argument("--no-per-chunk", action="store_true", help="do not write per-chunk GLBs")
    ap.add_argument("--collision", action="store_true", help="embed COL_* reference nodes in the GLB")
    ap.add_argument("--collision-file", action="store_true",
                    help="also write <chunk>_collision.glb containing only the COL_* nodes")
    ap.add_argument("--col-wall-height", type=float, default=2.5,
                    help="height (world units) of the extruded wall reference quads (default 2.5)")
    ap.add_argument("--scale", type=float, default=1.0, help="glTF units per world unit (default 1)")
    ap.add_argument("--origin", choices=("world", "chunk"), default="world",
                    help="place chunks at their world cell origin (default) or at 0,0,0")
    ap.add_argument("--vertex-colors", choices=("shade", "none"), default="shade",
                    help="COLOR_0: 'shade' = stand-in lighting from the baked normals, or omit")
    ap.add_argument("--uv-edge", choices=("inclusive", "raw"), default="inclusive",
                    help="treat max UV of a quad as the inclusive last texel (default) or use raw")
    ap.add_argument("--flip-winding", action="store_true", help="invert triangle winding")
    ap.add_argument("--png-dir", help="also write each used texture row as PNG here")
    ap.add_argument("--report", metavar="FILE.json", help="write the per-chunk report as JSON")
    ap.add_argument("--models", action="store_true", help="print the per-chunk model table")
    ap.add_argument("--list", action="store_true", help="list chunk names available for the tag and exit")
    opts = ap.parse_args(argv)
    if bool(opts.disc) == bool(opts.tree):
        ap.error("give exactly one of --disc / --tree")
    src = DiscSource(opts.disc) if opts.disc else TreeSource(opts.tree)
    if opts.list:
        for p in src.list("BG", ".IPD"):
            print(p)
        return 0
    names = []
    for c in opts.chunks:
        c = re.sub(r"\.IPD$", "", os.path.basename(c), flags=re.I).upper()
        for n in (neighbours(src, c, opts.neighbors) if opts.neighbors else [c]):
            if n not in names:
                names.append(n)
    if not names:
        ap.error("no chunks given")
    os.makedirs(opts.out, exist_ok=True)
    reports = []
    builder_stats = {}

    mg = Gltf() if opts.merge else None
    mbuilder = Builder(src, opts) if opts.merge else None
    mroots = []
    mesh_cache_m, global_cache = {}, {}
    for n in names:
        if not src.has("BG/%s.IPD" % n):
            print("skip %s: not on disc" % n, file=sys.stderr)
            continue
        if not opts.no_per_chunk:
            g = Gltf()
            b = Builder(src, opts)
            root, rep, _ch = export_chunk(src, g, b, n, opts, {}, global_cache)
            path = os.path.join(opts.out, n + ".glb")
            with open(path, "wb") as f:
                f.write(finish(g, [root]))
            rep["glb"] = path
            rep["glb_bytes"] = os.path.getsize(path)
            rep["materials"] = len(g.materials)
            rep["textures"] = len(g.images)
            rep["builder_stats"] = b.stats
            reports.append(rep)
            print("%s: %d instances of %d models | %d tris / %d verts unique, %d tris / %d verts "
                  "instanced | %d materials, %d textures | collision: %d walls, %d poles -> %s"
                  % (n, rep["instances"], len(rep["models"]), rep["unique_triangles"],
                     rep["unique_vertices"], rep["triangles"], rep["vertices"], rep["materials"],
                     rep["textures"], rep["collision_walls"], rep["collision_poles"], path))
            if opts.models:
                for m in sorted(rep["models"], key=lambda m: m["name"]):
                    print("   %-10s %-10s x%-3d %5d tris  size(x,h,z)=%s"
                          % (m["name"], m["source"], m["instances"], m["triangles"],
                             m["size_xyz_world_units"]))
            if rep["missing_models"]:
                print("   WARNING: %d instance(s) reference models not found: %s"
                      % (len(rep["missing_models"]), sorted(set(rep["missing_models"]))), file=sys.stderr)
        if opts.collision_file:
            path = os.path.join(opts.out, n + "_collision.glb")
            with open(path, "wb") as f:
                f.write(export_collision_only(src, n, opts))
            print("%s: collision reference -> %s" % (n, path))
        if mg is not None:
            root, rep, _ch = export_chunk(src, mg, mbuilder, n, opts, mesh_cache_m, global_cache)
            mroots.append(root)
            if opts.no_per_chunk:
                rep["builder_stats"] = None
                reports.append(rep)
    if mg is not None:
        path = opts.merge if os.path.isabs(opts.merge) else os.path.join(opts.out, opts.merge)
        with open(path, "wb") as f:
            f.write(finish(mg, mroots))
        print("merged %d chunk(s) -> %s (%d bytes)" % (len(mroots), path, os.path.getsize(path)))
    if opts.report:
        with open(opts.report, "w") as f:
            json.dump(reports, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
