#!/usr/bin/env python3
"""
Blender bmesh procedural geometry enhancement for Silent Hill 1 IPD/PLM models.

Operates in glTF coordinate space (Y-up, 1 unit = 1 world unit = 256 Q8 units):
  gltf = (x, -y, -z) / 256

Features:
  - UV-preserving vertex welding (remove_doubles) + quad reconstruction (join_triangles)
  - Strict pinning of open boundary edges (zero cracks between adjacent modules or chunks)
  - Role-aware procedural detail:
      * Architectural edge beveling (buildings, curbs, stairs, awnings, cars, trims)
      * Curved-surface & slender-prop silhouette tessellation (curbs, cars, trunks, poles)
      * Subtle road/ground subdivision with tiny organic undulation on interior vertices
  - Area+angle weighted split normals (flat walls stay flat, bevels/curves shade smoothly)
  - Automatic triangle-budget tiering so every chunk stays within target (<= ~50k tris)
"""

import math
import bmesh
from mathutils import Vector

Q8 = 256.0
EPS = 1e-7


def _vec_len(v):
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def classify_model_role(model_name, bbox_size):
    """Classify model role ('ground', 'tree', 'pole_prop', 'arch') from name + dimensions."""
    nm = model_name.upper()
    sx, sy, sz = bbox_size  # X extent, Y height (glTF Y-up), Z extent
    if nm.startswith("TREE") or nm.startswith("LEAF"):
        return "tree"
    if sy < 0.08 and max(sx, sz) >= 2.0:
        return "ground"
    # Known street props / poles / hydrants / mailboxes / signs / small vertical props
    if nm in ("THR0034", "THR0036", "THR0037", "THR0038", "THR0039", "THR0041", "THR0042"):
        return "pole_prop"
    if max(sx, sz) < 2.2 and sy > 0.35 and (sx > 0.05 and sz > 0.05):
        return "pole_prop"
    return "arch"


def build_raw_bmesh_from_model(model, mat_names, tim_dims_fn, layer_map, layer_list, layer_alpha_modes):
    """
    Build a Blender bmesh from a parsed ipd2gltf Model in glTF Y-up coordinates.
    Returns (bm, uv_layer, bbox_size, tri_count_raw).
    Each face's `material_index` points into `layer_list` (index of composite material).
    """
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    layer_to_idx = {lk: idx for idx, lk in enumerate(layer_list)}

    min_p = [1e9, 1e9, 1e9]
    max_p = [-1e9, -1e9, -1e9]
    tri_raw = 0

    for me in model.meshes:
        vo = model.vertex_offset
        # Create bmesh vertices for this submesh
        bm_verts = []
        for (vx, vy, vz) in me.verts:
            p = (vx / Q8, -vy / Q8, -vz / Q8)
            bm_verts.append(bm.verts.new(p))
            for i in range(3):
                if p[i] < min_p[i]:
                    min_p[i] = p[i]
                if p[i] > max_p[i]:
                    max_p[i] = p[i]

        for pr in me.prims:
            matidx = (pr["flags"] >> 8) & 0x7F
            semi = bool(pr["flags"] & 0x8000)
            if matidx >= len(mat_names):
                continue
            tim = mat_names[matidx]
            row = pr["clut"] >> 6
            lkey = layer_map.get((tim, row, semi))
            if lkey is None:
                continue
            midx = layer_to_idx[lkey]
            W, H = tim_dims_fn(tim)

            uv = pr["uv"]
            minu = min(u for u, _ in uv)
            maxu = max(u for u, _ in uv)
            minv = min(v for _, v in uv)
            maxv = max(v for _, v in uv)
            uvf = [
                (
                    min(1.0, max(0.0, (u + (1 if (u == maxu and maxu > minu) else 0)) / float(W))),
                    min(1.0, max(0.0, (v + (1 if (v == maxv and maxv > minv) else 0)) / float(H))),
                )
                for u, v in uv
            ]

            v_ids = []
            for c in range(4):
                vi = pr["vidx"][c] - vo
                if vi < 0 or vi >= len(bm_verts):
                    vi = max(0, min(len(bm_verts) - 1, pr["vidx"][c]))
                v_ids.append(vi)

            # PSX FT4 quad order: (0, 1, 3, 2) -> triangles (0, 1, 2) and (1, 3, 2)
            # Build exact original quad when 4 distinct coplanar vertices exist (avoids join_triangles winding flips!)
            uniq4 = [v_ids[0], v_ids[1], v_ids[3], v_ids[2]]
            quad_uvs = [uvf[0], uvf[1], uvf[3], uvf[2]]
            made_quad = False
            if len(set(uniq4)) == 4:
                vs4 = [bm_verts[vi] for vi in uniq4]
                n0 = (vs4[1].co - vs4[0].co).cross(vs4[3].co - vs4[0].co)
                n1 = (vs4[2].co - vs4[1].co).cross(vs4[3].co - vs4[1].co)
                if n0.length_squared > 1e-12 and n1.length_squared > 1e-12:
                    n0n = n0.normalized()
                    n1n = n1.normalized()
                    if n0n.dot(n1n) > 0.992:
                        try:
                            face = bm.faces.new(vs4)
                            face.material_index = midx
                            for lp, uvc in zip(face.loops, quad_uvs):
                                lp[uv_layer].uv = uvc
                            tri_raw += 2
                            made_quad = True
                        except ValueError:
                            made_quad = False

            if not made_quad:
                for tri in ((0, 1, 2), (1, 3, 2)):
                    vs = [bm_verts[v_ids[t]] for t in tri]
                    if len({v for v in vs}) < 3:
                        continue
                    e1 = vs[1].co - vs[0].co
                    e2 = vs[2].co - vs[0].co
                    if e1.cross(e2).length_squared < 1e-12:
                        continue
                    try:
                        face = bm.faces.new(vs)
                    except ValueError:
                        dvs = [bm.verts.new(v.co) for v in vs]
                        try:
                            face = bm.faces.new(dvs)
                        except ValueError:
                            continue
                    face.material_index = midx
                    for lp, t in zip(face.loops, tri):
                        lp[uv_layer].uv = uvf[t]
                    tri_raw += 1

    if min_p[0] > max_p[0]:
        bbox_size = (0.0, 0.0, 0.0)
    else:
        bbox_size = (max_p[0] - min_p[0], max_p[1] - min_p[1], max_p[2] - min_p[2])
    return bm, uv_layer, bbox_size, tri_raw


def _fix_bevel_seam_uvs(bevel_faces, uv_layer):
    """
    When bmesh.ops.bevel bridges two faces from different atlas tiles (a UV seam),
    Blender interpolates UVs linearly across unrelated tiles in the 256x256 sheet.
    Detect any bevel face whose UV span is abnormally wide (> 0.14) and snap its UVs
    to the adjacent original face along a shared edge so every beveled corner stays clean.
    """
    bevel_set = set(bevel_faces)
    for bf in bevel_faces:
        if not bf.is_valid or len(bf.loops) < 3:
            continue
        us = [lp[uv_layer].uv.x for lp in bf.loops]
        vs = [lp[uv_layer].uv.y for lp in bf.loops]
        if (max(us) - min(us)) <= 0.025 and (max(vs) - min(vs)) <= 0.025:
            continue
        # Find an adjacent non-bevel face sharing an edge to borrow clean tile UVs
        donor_uvs = None
        for e in bf.edges:
            for nf in e.link_faces:
                if nf not in bevel_set and nf.is_valid:
                    # Collect UVs of the two shared vertices on the donor face
                    uv_by_v = {lp.vert: lp[uv_layer].uv.copy() for lp in nf.loops}
                    v0, v1 = e.verts[0], e.verts[1]
                    if v0 in uv_by_v and v1 in uv_by_v:
                        donor_uvs = (v0, uv_by_v[v0], v1, uv_by_v[v1])
                        break
            if donor_uvs is not None:
                break
        if donor_uvs is not None:
            v0, uv0, v1, uv1 = donor_uvs
            p0, p1 = v0.co, v1.co
            seg = p1 - p0
            seg_len2 = seg.length_squared
            for lp in bf.loops:
                if seg_len2 > 1e-10:
                    t = max(0.0, min(1.0, (lp.vert.co - p0).dot(seg) / seg_len2))
                    lp[uv_layer].uv = uv0.lerp(uv1, t)
                else:
                    lp[uv_layer].uv = uv0.copy()


def enhance_model_bmesh(bm, uv_layer, role, layer_alpha_modes, tier="high"):
    """
    Apply procedural high-poly enhancement in-place to `bm` (glTF Y-up coordinates).
    tier: 'high' | 'medium' | 'light'
    """
    if len(bm.faces) == 0:
        return

    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    # 1) Weld coincident vertices by position (bmesh preserves per-loop UVs & face winding!)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=0.0025)

    bm.normal_update()
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    def face_is_mask(f):
        mi = f.material_index
        return 0 <= mi < len(layer_alpha_modes) and layer_alpha_modes[mi] == "MASK"

    # Identify pinned boundary vertices (any vertex touching an open edge) so seams NEVER drift!
    boundary_verts = set()
    for e in bm.edges:
        if len(e.link_faces) < 2:
            boundary_verts.add(e.verts[0])
            boundary_verts.add(e.verts[1])

    # 2) Role-specific tessellation & beveling
    if role == "ground":
        if tier == "high":
            # Subdivide large ground quads 1 level (cuts=1) for smoother lighting
            long_edges = [e for e in bm.edges if e.calc_length() > 1.25]
            if long_edges:
                try:
                    bmesh.ops.subdivide_edges(
                        bm,
                        edges=long_edges,
                        cuts=1,
                        use_grid_fill=True,
                        use_single_edge=False,
                    )
                except Exception:
                    pass
            # Gentle continuous road micro-undulation ONLY on interior vertices (not boundary!)
            bm.verts.ensure_lookup_table()
            bm.edges.ensure_lookup_table()
            new_boundary = set()
            for e in bm.edges:
                if len(e.link_faces) < 2:
                    new_boundary.add(e.verts[0])
                    new_boundary.add(e.verts[1])
            for v in bm.verts:
                if v in new_boundary:
                    continue
                x, y, z = v.co.x, v.co.y, v.co.z
                dy = 0.004 * math.sin(x * 1.4 + z * 0.9) * math.cos(z * 1.5 - x * 0.7)
                v.co.y += dy

    elif role in ("tree", "pole_prop"):
        smooth_edges = []
        bevel_edges = []
        for e in bm.edges:
            if len(e.link_faces) != 2:
                continue
            f0, f1 = e.link_faces[0], e.link_faces[1]
            if face_is_mask(f0) or face_is_mask(f1) or f0.material_index != f1.material_index:
                continue
            if e.calc_length() < 0.015:
                continue
            ang = e.calc_face_angle(0.0)
            if math.radians(12.0) < ang < math.radians(72.0):
                smooth_edges.append(e)
            elif math.radians(72.0) <= ang < math.radians(145.0):
                if e.verts[0] not in boundary_verts and e.verts[1] not in boundary_verts:
                    bevel_edges.append(e)

        if smooth_edges and tier in ("high", "medium"):
            try:
                bmesh.ops.subdivide_edges(
                    bm,
                    edges=smooth_edges,
                    cuts=1,
                    smooth=0.35 if role == "tree" else 0.25,
                    use_grid_fill=True,
                )
            except Exception:
                pass
        elif bevel_edges:
            segs = 2 if tier == "high" else 1
            try:
                ret = bmesh.ops.bevel(
                    bm,
                    geom=bevel_edges,
                    offset=0.016,
                    offset_type='OFFSET',
                    segments=segs,
                    profile=0.5,
                    affect='EDGES',
                    clamp_overlap=True,
                    harden_normals=False,
                )
                _fix_bevel_seam_uvs(ret.get("faces", []), uv_layer)
            except Exception:
                pass

    else:
        # 'arch' — buildings, sidewalks, curbs, stairs, awnings, merged cars, interiors
        # Step A: Architectural bevel on interior crisp corners (32..145 deg), same material, non-MASK
        bevel_edges = []
        for e in bm.edges:
            if len(e.link_faces) != 2:
                continue
            f0, f1 = e.link_faces[0], e.link_faces[1]
            if face_is_mask(f0) or face_is_mask(f1) or f0.material_index != f1.material_index:
                continue
            if e.verts[0] in boundary_verts or e.verts[1] in boundary_verts:
                continue
            if e.calc_length() < 0.03:
                continue
            ang = e.calc_face_angle(0.0)
            if math.radians(32.0) <= ang <= math.radians(145.0):
                bevel_edges.append(e)

        if bevel_edges:
            segs = 2 if tier == "high" else 1
            try:
                ret = bmesh.ops.bevel(
                    bm,
                    geom=bevel_edges,
                    offset=0.024,
                    offset_type='OFFSET',
                    segments=segs,
                    profile=0.5,
                    affect='EDGES',
                    clamp_overlap=True,
                    harden_normals=False,
                )
                _fix_bevel_seam_uvs(ret.get("faces", []), uv_layer)
            except Exception:
                pass

        # Step B: Subdivide genuinely curved low-poly strips (rounded curbs, car hoods/fenders, arches)
        if tier == "high":
            bm.normal_update()
            bm.edges.ensure_lookup_table()
            bm.verts.ensure_lookup_table()
            cur_boundary = set()
            for e in bm.edges:
                if len(e.link_faces) < 2:
                    cur_boundary.add(e.verts[0])
                    cur_boundary.add(e.verts[1])
            curved_edges = []
            for e in bm.edges:
                if len(e.link_faces) != 2:
                    continue
                if e.verts[0] in cur_boundary or e.verts[1] in cur_boundary:
                    continue
                f0, f1 = e.link_faces[0], e.link_faces[1]
                if face_is_mask(f0) or face_is_mask(f1) or f0.material_index != f1.material_index:
                    continue
                if e.calc_length() < 0.08:
                    continue
                ang = e.calc_face_angle(0.0)
                if math.radians(10.0) < ang < math.radians(48.0):
                    if f0.calc_area() > 0.04 and f1.calc_area() > 0.04:
                        curved_edges.append(e)
            if curved_edges:
                try:
                    bmesh.ops.subdivide_edges(
                        bm,
                        edges=curved_edges,
                        cuts=1,
                        smooth=0.28,
                        use_grid_fill=True,
                    )
                except Exception:
                    pass

    # 3) Triangulate cleanly so every face is a valid triangle
    bm.faces.ensure_lookup_table()
    non_tris = [f for f in bm.faces if len(f.verts) > 3]
    if non_tris:
        bmesh.ops.triangulate(bm, faces=non_tris, quad_method='BEAUTY', ngon_method='EAR_CLIP')

    bm.normal_update()


def extract_weighted_triangles_by_material(bm, uv_layer, smooth_deg=44.0):
    """
    Extract triangulated geometry grouped by material_index with area+angle-weighted
    smooth split normals.

    Returns dict[mat_idx -> (positions_list, normals_list, uvs_list, indices_list)]
    in model-local glTF Y-up coordinates, UVs strictly clamped to [0.0, 1.0].
    """
    bm.faces.ensure_lookup_table()
    bm.verts.ensure_lookup_table()
    bm.normal_update()

    cos_thresh = math.cos(math.radians(smooth_deg))

    # Precompute per-face normal and area (skip degenerate faces)
    face_info = {}
    for f in bm.faces:
        if len(f.verts) != 3:
            continue
        p0, p1, p2 = f.verts[0].co, f.verts[1].co, f.verts[2].co
        cross = (p1 - p0).cross(p2 - p0)
        area2 = cross.length
        if area2 < 1e-10:
            continue
        n = cross / area2
        face_info[f] = (n, area2 * 0.5)

    # Precompute per-vertex incident face list for fast weighted normal lookup
    vert_faces = {}
    for f, info in face_info.items():
        for lp in f.loops:
            vert_faces.setdefault(lp.vert, []).append((f, info[0], info[1]))

    groups = {}
    for f, (fn, farea) in face_info.items():
        mi = f.material_index
        grp = groups.get(mi)
        if grp is None:
            grp = dict(pos=[], nrm=[], uv=[], idx=[], vmap={})
            groups[mi] = grp

        tri_indices = []
        for lp in f.loops:
            v = lp.vert
            # Area-weighted smooth normal across incident faces within smooth_deg
            nx = fn.x * farea
            ny = fn.y * farea
            nz = fn.z * farea
            for (of, on, oarea) in vert_faces[v]:
                if of is f:
                    continue
                if fn.dot(on) >= cos_thresh:
                    # Weight slightly higher by area so large flat walls dominate tiny bevel strips
                    w = oarea * oarea
                    nx += on.x * w
                    ny += on.y * w
                    nz += on.z * w
            nl = math.sqrt(nx * nx + ny * ny + nz * nz)
            if nl > EPS:
                sn = (nx / nl, ny / nl, nz / nl)
            else:
                sn = (fn.x, fn.y, fn.z)

            uv = lp[uv_layer].uv
            u = 0.0 if uv.x < 0.0 else (1.0 if uv.x > 1.0 else float(uv.x))
            vv = 0.0 if uv.y < 0.0 else (1.0 if uv.y > 1.0 else float(uv.y))
            if not (math.isfinite(u) and math.isfinite(vv)):
                u, vv = 0.0, 0.0

            # Quantized dedup key inside material group
            p = v.co
            key = (
                round(p.x, 4), round(p.y, 4), round(p.z, 4),
                round(sn[0], 3), round(sn[1], 3), round(sn[2], 3),
                round(u, 5), round(vv, 5),
            )
            gi = grp["vmap"].get(key)
            if gi is None:
                gi = len(grp["pos"])
                grp["vmap"][key] = gi
                grp["pos"].append((float(p.x), float(p.y), float(p.z)))
                grp["nrm"].append(sn)
                grp["uv"].append((u, vv))
            tri_indices.append(gi)
        grp["idx"].extend(tri_indices)

    out = {}
    for mi, grp in groups.items():
        if grp["idx"]:
            out[mi] = (grp["pos"], grp["nrm"], grp["uv"], grp["idx"])
    return out
