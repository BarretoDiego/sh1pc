#!/usr/bin/env python3
"""
sh1pc procedural high-quality map generator (Blender headless script).

Reads Silent Hill 1 .IPD/.PLM/.TIM straight from the disc image via ipd2gltf + sh_disc,
enhances geometry in Blender bmesh (welding, quad reconstruction, architectural bevels,
curved/prop tessellation, weighted angle-aware split normals, boundary pinning),
composites non-overlapping CLUT rows per TIM, consumes AI 2K/4K textures from hqtex/
when available (falling back to tile-aware 4x Lanczos + bilateral de-dither + CC0 Poly Haven
PBR micro-detail & normal/roughness/AO synthesis), merges per material to minimize draws,
preserves COL_* and BILLBOARD_* nodes, and outputs glTF 2.0 .glb chunks to
pc_port/build/gamedata/load/BG/<CHUNK>.glb.

Usage:
  /Applications/Blender.app/Contents/MacOS/Blender -b -P pc_port/tools/mapgen/build_map.py -- \\
      --disc "pc_port/build/gamedata/Silent Hill (USA).bin" \\
      --out pc_port/build/gamedata/load/BG \\
      THRFF03 --neighbors 1
"""

import argparse
import collections
import importlib.util
import json
import math
import os
import re
import struct
import sys
import time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS_DIR = os.path.normpath(os.path.join(HERE, ".."))
REPO_PC_PORT = os.path.normpath(os.path.join(HERE, "..", ".."))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import ipd2gltf as ig
import textures as texmod
import geometry as geomod


# --------------------------------------------------------------------------- glTF 2.0 PBR Writer

class PbrGltf(ig.Gltf):
    """Extends ipd2gltf.Gltf with linear/mipmap PBR sampling and PBR normal/ORM textures."""

    def __init__(self):
        super().__init__()
        # LINEAR magFilter (9729), LINEAR_MIPMAP_LINEAR minFilter (9987), CLAMP_TO_EDGE (33071)
        self.samplers = [dict(magFilter=9729, minFilter=9987, wrapS=33071, wrapT=33071)]

    def add_pbr_material(self, name, albedo_png, normal_png, orm_png, alpha_mode):
        idx_albedo = self.image(name + "_albedo", albedo_png)
        idx_normal = self.image(name + "_normal", normal_png)
        idx_orm = self.image(name + "_orm", orm_png)

        mat = dict(
            name=name,
            doubleSided=True,
            pbrMetallicRoughness=dict(
                baseColorFactor=[1.0, 1.0, 1.0, 1.0],
                baseColorTexture=dict(index=idx_albedo),
                metallicFactor=1.0,
                roughnessFactor=1.0,
                metallicRoughnessTexture=dict(index=idx_orm),
            ),
            normalTexture=dict(index=idx_normal, scale=1.0),
            occlusionTexture=dict(index=idx_orm, strength=0.85),
            alphaMode=alpha_mode,
        )
        if alpha_mode == "MASK":
            mat["alphaCutoff"] = 0.5
        self.materials.append(mat)
        return len(self.materials) - 1


def validate_glb_bytes(glb_bytes, max_bytes=60 * 1024 * 1024):
    """Lightweight glTF 2.0 binary structural validator matching pc_world_mesh.c requirements."""
    if len(glb_bytes) < 28:
        return False, "file too small"
    if len(glb_bytes) > max_bytes:
        return False, f"file exceeds {max_bytes // (1024 * 1024)} MB ({len(glb_bytes)} bytes)"
    magic, ver, total = struct.unpack_from("<III", glb_bytes, 0)
    if magic != 0x46546C67 or ver != 2 or total != len(glb_bytes):
        return False, "bad GLB header"
    js_len, js_type = struct.unpack_from("<II", glb_bytes, 12)
    if js_type != 0x4E4F534A:
        return False, "missing JSON chunk"
    doc = json.loads(glb_bytes[20:20 + js_len].decode("utf-8"))
    bin_off = 20 + js_len
    bin_len, bin_type = struct.unpack_from("<II", glb_bytes, bin_off)
    if bin_type != 0x004E4942:
        return False, "missing BIN chunk"

    bviews = doc.get("bufferViews", [])
    for bv in bviews:
        if bv["byteOffset"] + bv["byteLength"] > bin_len:
            return False, "bufferView out of bounds"

    # Check non-COL geometry limits matching pc_world_mesh.c
    total_verts = 0
    total_tris = 0
    units = 0
    accessors = doc.get("accessors", [])
    meshes = doc.get("meshes", [])
    for node in doc.get("nodes", []):
        if "mesh" not in node:
            continue
        nname = node.get("name", "")
        mesh = meshes[node["mesh"]]
        mname = mesh.get("name", "")
        if nname.startswith("COL_") or mname.startswith("COL_"):
            continue
        for pr in mesh.get("primitives", []):
            if pr.get("mode", 4) != 4:
                return False, "non-TRIANGLES primitive"
            attrs = pr.get("attributes", {})
            for req in ("POSITION", "NORMAL", "TEXCOORD_0"):
                if req not in attrs:
                    return False, f"missing {req}"
            pa = accessors[attrs["POSITION"]]
            if "min" not in pa or "max" not in pa:
                return False, "POSITION missing min/max"
            total_verts += pa["count"]
            if "indices" in pr:
                ic = accessors[pr["indices"]]["count"]
                if ic % 3 != 0:
                    return False, "indices not multiple of 3"
                total_tris += ic // 3
            else:
                total_tris += pa["count"] // 3
            units += 1

    if units == 0 or total_tris == 0:
        return False, "no triangle geometry"
    if total_verts > 1_000_000 or total_tris > 1_000_000:
        return False, f"exceeds 1M cap (verts={total_verts}, tris={total_tris})"
    for m in doc.get("materials", []):
        if m.get("name") == "COL_REF":
            continue
        if m.get("alphaMode", "OPAQUE") not in ("OPAQUE", "MASK"):
            return False, f"unsupported alphaMode {m.get('alphaMode')}"
    return True, "ok"


# --------------------------------------------------------------------------- Chunk Builder

class MapChunkBuilder:
    def __init__(self, src, tex_synth, target_tris=48000, include_collision=True):
        self.src = src
        self.tex_synth = tex_synth
        self.target_tris = target_tris
        self.include_collision = include_collision
        self.tim_cache = {}
        self.dims_cache = {}
        self.global_cache = {}

    def get_tim(self, name):
        if name not in self.tim_cache:
            rel = f"BG/{name}.TIM"
            self.tim_cache[name] = self.src.read(rel) if self.src.has(rel) else None
        return self.tim_cache[name]

    def tim_dims(self, name):
        if name is None:
            return (256, 256)
        if name not in self.dims_cache:
            data = self.get_tim(name)
            if data is None:
                self.dims_cache[name] = (256, 256)
            else:
                flags = ig.u32(data, 4)
                p = 8 + (ig.u32(data, 8) if (flags >> 3) & 1 else 0)
                cw, h = ig.u16(data, p + 8), ig.u16(data, p + 10)
                bpp = flags & 7
                self.dims_cache[name] = ({0: cw * 4, 1: cw * 2, 2: cw}.get(bpp, cw), h)
        return self.dims_cache[name]

    def get_global_plm(self, tag):
        if tag not in self.global_cache:
            rel = f"BG/{tag}_GLB.PLM"
            if self.src.has(rel):
                gd = self.src.read(rel)
                self.global_cache[tag] = (gd,) + ig.parse_lm(gd, 0, f"{tag}_GLB.PLM")
            else:
                self.global_cache[tag] = None
        return self.global_cache[tag]

    def build_chunk(self, chunk_name, out_path):
        t0 = time.perf_counter()
        raw = self.src.read(f"BG/{chunk_name}.IPD")
        chunk = ig.parse_ipd(raw, chunk_name)
        lm_mats, lm_models, _ = ig.parse_lm(raw, chunk.lm_off, chunk_name + ".IPD")
        tag = ig.tag_of(chunk_name)
        glob = self.get_global_plm(tag)
        origin = (chunk.cell_x * ig.CELL, 0.0, chunk.cell_z * ig.CELL)

        # 1) Gather all placed instances and compute per-TIM UV usage + world face orientation
        instances = []  # (is_global, mname, model, mats, mat_cols, det)
        usage_by_tim = collections.defaultdict(lambda: collections.defaultdict(list))
        raw_tris_total = 0
        raw_mat_combos = set()
        missing_models = []

        for bi, buf in enumerate(chunk.buffers):
            for slot, (midx, m, t) in enumerate(buf["instances"]):
                if midx >= len(chunk.infos):
                    missing_models.append(f"idx{midx}")
                    continue
                is_global, mname = chunk.infos[midx]
                if is_global:
                    if glob is None or mname not in glob[2]:
                        missing_models.append(mname)
                        continue
                    model, mats = glob[2][mname], glob[1]
                else:
                    if mname not in lm_models:
                        missing_models.append(mname)
                        continue
                    model, mats = lm_models[mname], lm_mats

                cols = ig.conv_matrix(m, t, 1.0, origin)
                # 3x3 rotation matrix in glTF space (column-major)
                r00, r10, r20 = cols[0], cols[1], cols[2]
                r01, r11, r21 = cols[4], cols[5], cols[6]
                r02, r12, r22 = cols[8], cols[9], cols[10]
                det = (
                    r00 * (r11 * r22 - r12 * r21)
                    - r01 * (r10 * r22 - r12 * r20)
                    + r02 * (r10 * r21 - r11 * r20)
                )
                instances.append((is_global, mname, model, mats, cols, det))

                # Collect primitive UV boxes and world-up normal ratio for texture planning
                for me in model.meshes:
                    vo = model.vertex_offset
                    for pr in me.prims:
                        matidx = (pr["flags"] >> 8) & 0x7F
                        semi = bool(pr["flags"] & 0x8000)
                        if matidx >= len(mats):
                            continue
                        tim = mats[matidx]
                        row = pr["clut"] >> 6
                        raw_mat_combos.add((tim, row, semi))
                        us = [u for u, _ in pr["uv"]]
                        vs = [v for _, v in pr["uv"]]
                        u0, u1 = min(us), max(us)
                        v0, v1 = min(vs), max(vs)
                        if u1 > u0:
                            u1 += 1
                        if v1 > v0:
                            v1 += 1
                        # Approximate face world-Y normal to distinguish ground vs wall
                        vi0 = max(0, min(len(me.verts) - 1, pr["vidx"][0] - vo))
                        vi1 = max(0, min(len(me.verts) - 1, pr["vidx"][1] - vo))
                        vi2 = max(0, min(len(me.verts) - 1, pr["vidx"][2] - vo))
                        p0 = me.verts[vi0]
                        p1 = me.verts[vi1]
                        p2 = me.verts[vi2]
                        # glTF local vectors
                        e1 = ((p1[0] - p0[0]) / ig.Q8, -(p1[1] - p0[1]) / ig.Q8, -(p1[2] - p0[2]) / ig.Q8)
                        e2 = ((p2[0] - p0[0]) / ig.Q8, -(p2[1] - p0[1]) / ig.Q8, -(p2[2] - p0[2]) / ig.Q8)
                        nx = e1[1] * e2[2] - e1[2] * e2[1]
                        ny = e1[2] * e2[0] - e1[0] * e2[2]
                        nz = e1[0] * e2[1] - e1[1] * e2[0]
                        nl = math.sqrt(nx * nx + ny * ny + nz * nz)
                        if nl > 1e-8:
                            wny = abs(r10 * nx + r11 * ny + r12 * nz) / nl
                            up_w = 1.0 if wny > 0.68 else 0.0
                        else:
                            up_w = 0.0
                        usage_by_tim[tim][(row, semi)].append((u0, v0, u1, v1, up_w))
                        raw_tris_total += 2

        if not instances:
            return dict(
                chunk=chunk_name, status="empty", raw_tris=0, final_tris=0,
                final_verts=0, materials=0, draws=0, bytes=0, elapsed_s=round(time.perf_counter() - t0, 2),
                note="IPD has 0 placed model instances",
            )

        # 2) Plan non-overlapping CLUT composite layers per TIM
        layer_map, layer_specs = self.tex_synth.plan_layers_for_chunk(self.get_tim, usage_by_tim)
        layer_list = sorted(layer_specs.keys())
        layer_alpha_modes = [layer_specs[lk]["alpha_mode"] for lk in layer_list]

        # Select geometry enhancement tier based on raw triangle budget so we hit <= ~50k tris
        if raw_tris_total > 12000:
            tier = "light"
        elif raw_tris_total > 6500:
            tier = "medium"
        else:
            tier = "high"

        # 3) Enhance each unique model ONCE in Blender bmesh
        enhanced_models = {}  # (is_global, mname) -> dict[mat_idx -> (pos, nrm, uv, idx)]
        for (is_global, mname, model, mats, _cols, _det) in instances:
            mkey = (is_global, mname)
            if mkey in enhanced_models:
                continue
            bm, uv_layer, bbox_size, _traw = geomod.build_raw_bmesh_from_model(
                model, mats, self.tim_dims, layer_map, layer_list, layer_alpha_modes
            )
            role = geomod.classify_model_role(mname, bbox_size)
            geomod.enhance_model_bmesh(bm, uv_layer, role, layer_alpha_modes, tier=tier)
            smooth_deg = 60.0 if role in ("tree", "pole_prop") else 44.0
            extracted = geomod.extract_weighted_triangles_by_material(bm, uv_layer, smooth_deg=smooth_deg)
            bm.free()
            enhanced_models[mkey] = extracted

        # Check projected instanced triangle count; if > target_tris * 1.15, re-run in lighter tier
        proj_tris = 0
        for (is_global, mname, _model, _mats, _cols, _det) in instances:
            for (_pos, _nrm, _uv, idx) in enhanced_models[(is_global, mname)].values():
                proj_tris += len(idx) // 3
        if proj_tris > int(self.target_tris * 1.15) and tier == "high":
            tier = "medium"
            enhanced_models.clear()
            for (is_global, mname, model, mats, _cols, _det) in instances:
                mkey = (is_global, mname)
                if mkey in enhanced_models:
                    continue
                bm, uv_layer, bbox_size, _traw = geomod.build_raw_bmesh_from_model(
                    model, mats, self.tim_dims, layer_map, layer_list, layer_alpha_modes
                )
                role = geomod.classify_model_role(mname, bbox_size)
                geomod.enhance_model_bmesh(bm, uv_layer, role, layer_alpha_modes, tier=tier)
                smooth_deg = 60.0 if role in ("tree", "pole_prop") else 44.0
                extracted = geomod.extract_weighted_triangles_by_material(bm, uv_layer, smooth_deg=smooth_deg)
                bm.free()
                enhanced_models[mkey] = extracted

        # 4) Transform all instances into world glTF coords and merge per material (1 draw per material!)
        merged = {mi: dict(pos=[], nrm=[], uv=[], idx=[], vcount=0) for mi in range(len(layer_list))}
        for (is_global, mname, _model, _mats, cols, det) in instances:
            ext = enhanced_models[(is_global, mname)]
            r00, r10, r20 = cols[0], cols[1], cols[2]
            r01, r11, r21 = cols[4], cols[5], cols[6]
            r02, r12, r22 = cols[8], cols[9], cols[10]
            tx, ty, tz = cols[12], cols[13], cols[14]
            flip = det < 0.0

            for mi, (pos_l, nrm_l, uv_l, idx_l) in ext.items():
                dst = merged[mi]
                base = dst["vcount"]
                # Vectorized numpy transform for speed
                P = np.asarray(pos_l, dtype=np.float32)
                N = np.asarray(nrm_l, dtype=np.float32)
                R = np.array([[r00, r01, r02], [r10, r11, r12], [r20, r21, r22]], dtype=np.float32)
                T = np.array([tx, ty, tz], dtype=np.float32)
                PW = P @ R.T + T
                NW = N @ R.T
                if flip:
                    NW = -NW
                nl = np.sqrt(np.maximum((NW * NW).sum(axis=1, keepdims=True), 1e-12))
                NW /= nl

                dst["pos"].append(PW)
                dst["nrm"].append(NW)
                dst["uv"].append(np.asarray(uv_l, dtype=np.float32))
                ia = np.asarray(idx_l, dtype=np.uint32) + base
                if flip:
                    ia = ia.reshape(-1, 3)[:, [0, 2, 1]].reshape(-1)
                dst["idx"].append(ia)
                dst["vcount"] += int(PW.shape[0])

        # 5) Synthesize PBR textures for used layers & assemble glTF 2.0 GLB
        g = PbrGltf()
        root_children = []
        total_tris = 0
        total_verts = 0
        used_materials = 0
        hqtex_rows_used = 0
        mat_classes = set()

        for mi, lkey in enumerate(layer_list):
            dst = merged[mi]
            if not dst["pos"]:
                continue
            P = np.concatenate(dst["pos"], axis=0).astype("<f4", copy=False)
            N = np.concatenate(dst["nrm"], axis=0).astype("<f4", copy=False)
            UV = np.clip(np.concatenate(dst["uv"], axis=0), 0.0, 1.0).astype("<f4", copy=False)
            I = np.concatenate(dst["idx"], axis=0)

            nverts = int(P.shape[0])
            nidx = int(I.shape[0])
            if nverts == 0 or nidx < 3:
                continue

            tex_pack = self.tex_synth.synthesize_layer(lkey, layer_specs[lkey], self.get_tim)
            mat_id = g.add_pbr_material(
                lkey,
                tex_pack["albedo_png"],
                tex_pack["normal_png"],
                tex_pack["orm_png"],
                tex_pack["alpha_mode"],
            )
            hqtex_rows_used += tex_pack.get("hqtex_rows", 0)
            mat_classes.update(tex_pack.get("classes", []))

            pmin = [float(x) for x in P.min(axis=0)]
            pmax = [float(x) for x in P.max(axis=0)]
            attrs = dict(
                POSITION=g.accessor(P.tobytes(), "VEC3", 5126, nverts, 34962, (pmin, pmax)),
                NORMAL=g.accessor(N.tobytes(), "VEC3", 5126, nverts, 34962),
                TEXCOORD_0=g.accessor(UV.tobytes(), "VEC2", 5126, nverts, 34962),
            )
            if nverts < 65535:
                ia_bytes = I.astype("<u2").tobytes()
                ictype = 5123
            else:
                ia_bytes = I.astype("<u4").tobytes()
                ictype = 5125
            ia_acc = g.accessor(ia_bytes, "SCALAR", ictype, nidx, 34963)

            mesh_name = f"MAT_{lkey}"
            g.meshes.append(dict(
                name=mesh_name,
                primitives=[dict(attributes=attrs, indices=ia_acc, material=mat_id, mode=4)],
            ))
            g.nodes.append(dict(name=mesh_name, mesh=len(g.meshes) - 1))
            root_children.append(len(g.nodes) - 1)
            total_tris += nidx // 3
            total_verts += nverts
            used_materials += 1

        # 6) Preserve BILLBOARD_t<type>__i<N> empty nodes verbatim (preserves stock sprites)
        bb_count = 0
        for bi, buf in enumerate(chunk.buffers):
            for (x, y, z, typ) in buf["billboards"]:
                g.nodes.append(dict(
                    name=f"BILLBOARD_t{typ}__i{bb_count}",
                    translation=[x / ig.Q8 + origin[0], -y / ig.Q8, -(z / ig.Q8 + origin[2])],
                    extras=dict(billboard_type=typ, buffer=bi),
                ))
                root_children.append(len(g.nodes) - 1)
                bb_count += 1

        # 7) Preserve COL_* collision reference nodes intact (skipped automatically by pc_world_mesh.c)
        col_walls = col_poles = 0
        if self.include_collision:
            col_opts = argparse.Namespace(scale=1.0, col_wall_height=2.5)
            col_nodes, col_walls, col_poles = ig.build_collision(g, chunk, col_opts)
            for ci in col_nodes:
                g.nodes[ci]["translation"] = [origin[0], 0.0, -origin[2]]
            root_children.extend(col_nodes)

        g.nodes.append(dict(
            name=chunk_name,
            children=root_children,
            extras=dict(
                chunk=chunk_name,
                cell_x=chunk.cell_x,
                cell_z=chunk.cell_z,
                generator="sh1pc-mapgen",
                tier=tier,
            ),
        ))
        root_idx = len(g.nodes) - 1
        glb_bytes = g.to_glb([root_idx], extras=dict(generator="sh1pc-mapgen", axis="gltf=(x,-y,-z)/256"))

        ok, why = validate_glb_bytes(glb_bytes)
        if not ok:
            return dict(
                chunk=chunk_name, status="rejected", reason=why,
                raw_tris=raw_tris_total, final_tris=total_tris, final_verts=total_verts,
                materials=used_materials, raw_materials=len(raw_mat_combos), draws=used_materials,
                bytes=len(glb_bytes), elapsed_s=round(time.perf_counter() - t0, 2),
            )

        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        tmp_path = out_path + ".tmp"
        with open(tmp_path, "wb") as f:
            f.write(glb_bytes)
        os.replace(tmp_path, out_path)

        return dict(
            chunk=chunk_name,
            tag=tag,
            status="ok",
            tier=tier,
            raw_tris=raw_tris_total,
            final_tris=total_tris,
            final_verts=total_verts,
            raw_materials=len(raw_mat_combos),
            materials=used_materials,
            draws=used_materials,
            billboards=bb_count,
            col_walls=col_walls,
            col_poles=col_poles,
            hqtex_rows=hqtex_rows_used,
            classes=sorted(mat_classes),
            bytes=len(glb_bytes),
            missing_models=sorted(set(missing_models)),
            elapsed_s=round(time.perf_counter() - t0, 2),
        )


# --------------------------------------------------------------------------- CLI

def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("chunks", nargs="*", help="Chunk names (e.g. THRFF03)")
    ap.add_argument("--disc", default=os.path.join(REPO_PC_PORT, "build", "gamedata", "Silent Hill (USA).bin"))
    ap.add_argument("--out", default=os.path.join(REPO_PC_PORT, "build", "gamedata", "load", "BG"))
    ap.add_argument("--pbr-cache", default=os.path.join(REPO_PC_PORT, "build", "mapgen_pbr_cache"))
    ap.add_argument("--tex-cache", default=os.path.join(REPO_PC_PORT, "build", "mapgen_tex_cache"))
    ap.add_argument("--hqtex-dir", default=os.path.join(REPO_PC_PORT, "build", "gamedata", "hqtex"))
    ap.add_argument("--neighbors", type=int, default=0)
    ap.add_argument("--tag", help="Export all chunks matching tag (e.g. THR, SPR, RSR)")
    ap.add_argument("--all", action="store_true", help="Export all IPD chunks on disc")
    ap.add_argument("--tex-scale", type=int, default=4, choices=(2, 4))
    ap.add_argument("--hqtex-max-size", type=int, default=1024, choices=(1024, 2048))
    ap.add_argument("--target-tris", type=int, default=48000)
    ap.add_argument("--shard", help="Optional shard 'I/N' (0-based worker index / total workers)")
    ap.add_argument("--skip-existing", action="store_true")
    ap.add_argument("--report-json", help="Write per-chunk stats JSON here")
    return ap.parse_args(argv)


def main():
    args = parse_args()
    src = ig.DiscSource(args.disc)

    names = []
    if args.all:
        names = [os.path.basename(p)[:-4].upper() for p in src.list("BG", ".IPD")]
    elif args.tag:
        t = args.tag.upper()
        for p in src.list("BG", ".IPD"):
            nm = os.path.basename(p)[:-4].upper()
            if ig.tag_of(nm) == t:
                names.append(nm)
    else:
        for c in args.chunks:
            c = re.sub(r"\.IPD$", "", os.path.basename(c), flags=re.I).upper()
            for n in (ig.neighbours(src, c, args.neighbors) if args.neighbors else [c]):
                if n not in names:
                    names.append(n)

    if not names:
        print("[mapgen] No chunks specified.", file=sys.stderr)
        return 1

    if args.shard:
        wi, wn = (int(x) for x in args.shard.split("/"))
        names = [n for idx, n in enumerate(names) if idx % wn == wi]

    # Load CC0 PBR library & AI hqtex index
    pbr_lib = texmod.PbrLibrary(args.pbr_cache, target_size=256 * args.tex_scale) if os.path.isdir(args.pbr_cache) else None
    hq_roots = []
    if args.hqtex_dir and os.path.isdir(args.hqtex_dir):
        for sub in ("exterior", "interior", "signs", "upscaled"):
            p = os.path.join(args.hqtex_dir, sub)
            if os.path.isdir(p):
                hq_roots.append(p)
        hq_roots.append(args.hqtex_dir)
    hqtex = texmod.HqTexIndex(hq_roots, max_size=args.hqtex_max_size)

    print(
        f"[mapgen] Starting {len(names)} chunk(s) | tex_scale={args.tex_scale}x | "
        f"PBR classes={len(pbr_lib.materials) if pbr_lib else 0} | hqtex entries={len(hqtex)}",
        flush=True,
    )

    synth = texmod.TextureSynthesizer(
        ig._tim2png, pbr_lib=pbr_lib, hqtex=hqtex, scale=args.tex_scale, disk_cache_dir=args.tex_cache
    )
    builder = MapChunkBuilder(src, synth, target_tris=args.target_tris, include_collision=True)

    results = []
    t_all = time.perf_counter()
    for idx, cname in enumerate(names, 1):
        out_path = os.path.join(args.out, f"{cname}.glb")
        if args.skip_existing and os.path.isfile(out_path) and os.path.getsize(out_path) > 1024:
            continue
        try:
            rep = builder.build_chunk(cname, out_path)
        except Exception as e:
            import traceback
            traceback.print_exc()
            rep = dict(chunk=cname, status="error", reason=str(e), raw_tris=0, final_tris=0, bytes=0)
        results.append(rep)
        if rep["status"] == "ok":
            print(
                f"[{idx:3d}/{len(names)}] {cname:8s} OK ({rep['tier']:6s}) | "
                f"tris {rep['raw_tris']:5d}->{rep['final_tris']:6d} | "
                f"mats {rep['raw_materials']:2d}->{rep['materials']:2d} | "
                f"{rep['bytes'] / (1024 * 1024):5.2f} MB | {rep['elapsed_s']:4.2f}s",
                flush=True,
            )
        else:
            print(
                f"[{idx:3d}/{len(names)}] {cname:8s} {rep['status'].upper()}: {rep.get('reason') or rep.get('note')}",
                flush=True,
            )

    if args.report_json:
        os.makedirs(os.path.dirname(os.path.abspath(args.report_json)), exist_ok=True)
        with open(args.report_json, "w") as f:
            json.dump(results, f, indent=2)

    ok_n = sum(1 for r in results if r["status"] == "ok")
    print(f"[mapgen] Finished {ok_n}/{len(results)} OK in {time.perf_counter() - t_all:.1f}s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
