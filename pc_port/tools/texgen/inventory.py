#!/usr/bin/env python3
"""
texgen/inventory.py - Inventory and reference extraction for Silent Hill 1 exterior textures.

Uses pure stdlib (`python3 -I` safe) to read directly from the user's disc image via
pc_port/tools/ipd2gltf.py and tim2png.py, compute world-space surface area across all
THR* exterior chunks (and the THRFF03 spawn neighborhood), and export clean original
reference PNGs into a non-tracked scratch directory.
"""

import argparse
import hashlib
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS_DIR = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, TOOLS_DIR)

import ipd2gltf as ig
import tim2png


# Curated priority exterior textures covering >80% of visible exterior area across THR*
# plus spawn-area hero buildings, street signs, fences, and vehicles.
PRIORITY_ATLASES = [
    # --- Global ground / road / sidewalk / grass / bark / wood fence (THR0001F) ---
    ("THR0001F.p04", "asphalt",   True,  "Weathered cracked asphalt road, curb edges, cast-iron manholes, snowy grime"),
    ("THR0001F.p01", "grass",     True,  "Dark mossy overgrown grass, damp soil, weeds and patchy turf"),
    ("THR0001F.p02", "concrete",  True,  "Worn grey concrete sidewalk slabs, stone curbs, mossy paving"),
    ("THR0001F.p00", "concrete",  True,  "Damp dark concrete, diamond-plate storm drains, cast-iron manholes, curb trim"),
    ("THR0001F.p03", "wood",      False, "Rough dark brown tree trunk bark, mossy weathered timber"),
    ("THR0001F.p05", "wood",      False, "Weathered brown vertical wooden fence planks with damp mossy base"),
    # --- Global building walls: brick, clapboard siding, stairs (THR0002F) ---
    ("THR0002F.p02", "brick",     True,  "Weathered grey-blue brick wall, clapboard siding, exterior steps"),
    ("THR0002F.p04", "wood",      True,  "Weathered blue-teal painted wood clapboard siding and brick foundation"),
    ("THR0002F.p00", "plaster",   True,  "Weathered light-grey painted wood siding, concrete masonry and steps"),
    ("THR0002F.p03", "brick",     True,  "Aged dark red-brown clay brick wall, grimy mortar and stone stairs"),
    ("THR0002F.p01", "brick",     False, "Dark brown-grey weathered brick and aged wood siding"),
    # --- Global windows, doors, shutters, grimy brick/plaster (THR0003F) ---
    ("THR0003F.p13", "brick",     True,  "Warm brown brick, grimy plaster, dirty multi-pane glass windows and wood doors"),
    ("THR0003F.p04", "concrete",  False, "Cool grey brick, grimy concrete, dirty glass windows and doors"),
    ("THR0003F.p09", "glass",     False, "Dirty grimy dusty building glass windows and dark weathered frames"),
    # --- Global street signs, poles, rusted metal, semi-transparent glass (THR0004F) ---
    ("THR0004F.p06", "signs",     False, "Weathered street signs (STOP, ONE WAY, NO PARKING), metal poles and grates"),
    ("THR0004F.p02", "metal",     False, "Heavily rusted red-brown weathered metal, ironwork and shutters"),
    # --- Spawn area (THRFF03 + neighbors) hero storefronts & buildings ---
    ("THRB401F.p00", "concrete",  False, "Mossy stone block building facade, grimy concrete and BACHMAN Rd. sign"),
    ("THR2001F.p00", "plaster",   False, "Grimy weathered stucco/plaster cafe storefront with BACHMAN Rd. / W. FINNEY St. / ALGERNON signs"),
    ("THR8101F.p00", "glass",     False, "Metropol storefront facade, dirty glass windows, BACHMAN Rd. / E. FINNEY St. signs"),
    ("THR5901F.p00", "plaster",   False, "CRABS corner storefront, weathered plaster, doors, dirty windows, W. FINNEY St. / BACHMAN Rd."),
    # --- Vehicles & chain-link fence ---
    ("THR5801F.p12", "vehicle",   False, "Parked weathered sedan bodywork/windows, chain-link fence with NO TRESPASSING, wood fence"),
    ("PTCAR.p00",    "vehicle",   False, "Rusted weathered Silent Hill Police cruiser (TRAFFIC DIV / POLICE / BUFFALO) with broken dirty glass"),
]


def analyze_chunks(disc, chunk_names):
    global_cache = {}
    tex_stats = {}
    for cname in chunk_names:
        raw = disc.read(f"BG/{cname}.IPD")
        ch = ig.parse_ipd(raw, cname)
        lm_mats, lm_models, _ = ig.parse_lm(raw, ch.lm_off, cname + ".IPD")
        tag = ig.tag_of(cname)
        if tag not in global_cache:
            glb_rel = f"BG/{tag}_GLB.PLM"
            global_cache[tag] = ig.parse_lm(disc.read(glb_rel), 0, tag + "_GLB.PLM") if disc.has(glb_rel) else None
        glob = global_cache[tag]
        inst_counts = {}
        for buf in ch.buffers:
            for (midx, m, t) in buf["instances"]:
                if midx < len(ch.infos):
                    k = ch.infos[midx]
                    inst_counts[k] = inst_counts.get(k, 0) + 1
        for (is_g, mname), cnt in inst_counts.items():
            if is_g:
                if glob is None or mname not in glob[1]:
                    continue
                model, mats = glob[1][mname], glob[0]
            else:
                if mname not in lm_models:
                    continue
                model, mats = lm_models[mname], lm_mats
            for me in model.meshes:
                vo = model.vertex_offset
                for pr in me.prims:
                    matidx = (pr["flags"] >> 8) & 0x7F
                    if matidx >= len(mats):
                        continue
                    tim, row = mats[matidx], pr["clut"] >> 6
                    semi = bool(pr["flags"] & 0x8000)
                    pts = []
                    for c in range(4):
                        vi = pr["vidx"][c] - vo
                        if vi < 0 or vi >= len(me.verts):
                            vi = max(0, min(len(me.verts) - 1, pr["vidx"][c]))
                        vx, vy, vz = me.verts[vi]
                        pts.append((vx / 256.0, vy / 256.0, vz / 256.0))
                    area = 0.0
                    for tri in ((0, 1, 2), (1, 3, 2)):
                        a, b, c = pts[tri[0]], pts[tri[1]], pts[tri[2]]
                        cr = ig.vcross(ig.vsub(b, a), ig.vsub(c, a))
                        area += 0.5 * math.sqrt(ig.vdot(cr, cr))
                    key = f"{tim}.p{row:02d}"
                    st = tex_stats.setdefault(key, {
                        "area_m2": 0.0, "quads": 0, "chunks": set(),
                        "models": set(), "semi": False,
                        "u_min": 256, "u_max": 0, "v_min": 256, "v_max": 0,
                    })
                    st["area_m2"] += area * cnt
                    st["quads"] += cnt
                    st["chunks"].add(cname)
                    if len(st["models"]) < 10:
                        st["models"].add(mname)
                    if semi:
                        st["semi"] = True
                    for u, v in pr["uv"]:
                        st["u_min"] = min(st["u_min"], u)
                        st["u_max"] = max(st["u_max"], u)
                        st["v_min"] = min(st["v_min"], v)
                        st["v_max"] = max(st["v_max"], v)
    return tex_stats


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--disc", required=True, help="Path to Silent Hill (USA).bin")
    ap.add_argument("--out", required=True, help="Non-tracked scratch output directory")
    args = ap.parse_args(argv)

    os.makedirs(args.out, exist_ok=True)
    orig_dir = os.path.join(args.out, "originals")
    os.makedirs(orig_dir, exist_ok=True)

    disc = ig.DiscSource(args.disc)
    thr_all = [os.path.basename(p)[:-4] for p in disc.list("BG", ".IPD") if os.path.basename(p).startswith("THR")]
    thr_spawn = ig.neighbours(disc, "THRFF03", 1)

    stats_all = analyze_chunks(disc, thr_all)
    stats_spawn = analyze_chunks(disc, thr_spawn)
    total_all_area = sum(v["area_m2"] for v in stats_all.values())
    total_spawn_area = sum(v["area_m2"] for v in stats_spawn.values())

    records = []
    covered_all = 0.0
    covered_spawn = 0.0
    for tex_id, mat_class, use_quadrants, desc in PRIORITY_ATLASES:
        tim, pstr = tex_id.split(".")
        row = int(pstr[1:])
        rel = f"BG/{tim}.TIM"
        tim_bytes = disc.read(rel)
        rgba, w, h, rows = tim2png.decode_tim(tim_bytes, row)
        png = ig.png_bytes(w, h, rgba)
        orig_path = os.path.join(orig_dir, f"{tex_id}.png")
        with open(orig_path, "wb") as f:
            f.write(png)

        trans_px = sum(1 for i in range(3, len(rgba), 4) if rgba[i] == 0)
        # Mean sRGB luminance of opaque pixels
        lums = []
        for i in range(0, len(rgba), 4):
            if rgba[i + 3] > 0:
                lums.append(0.2126 * rgba[i] + 0.7152 * rgba[i + 1] + 0.0722 * rgba[i + 2])
        mean_luma = round(sum(lums) / max(1, len(lums)), 2)

        sa = stats_all.get(tex_id)
        ss = stats_spawn.get(tex_id)
        if sa:
            covered_all += sa["area_m2"]
        if ss:
            covered_spawn += ss["area_m2"]

        records.append({
            "id": tex_id,
            "tim": tim,
            "clut_row": row,
            "disc_path": rel,
            "material_class": mat_class,
            "use_quadrants_2k": use_quadrants,
            "description": desc,
            "orig_size": [w, h],
            "orig_png_sha256": hashlib.sha256(png).hexdigest(),
            "orig_tim_sha256": hashlib.sha256(tim_bytes).hexdigest(),
            "orig_png_path": orig_path,
            "transparent_pixels": trans_px,
            "has_alpha_cutout": trans_px > 0,
            "orig_mean_luma": mean_luma,
            "thr_all_area_m2": round(sa["area_m2"], 1) if sa else 0.0,
            "thr_all_chunks": len(sa["chunks"]) if sa else 0,
            "spawn_area_m2": round(ss["area_m2"], 1) if ss else 0.0,
            "spawn_chunks": sorted(ss["chunks"]) if ss else [],
            "used_uv_bbox": [sa["u_min"], sa["v_min"], sa["u_max"], sa["v_max"]] if sa else [0, 0, w - 1, h - 1],
            "semi_transparent": bool(sa["semi"]) if sa else False,
        })

    out_manifest = {
        "disc_release": disc.disc.release.id,
        "thr_chunk_count": len(thr_all),
        "spawn_chunks": thr_spawn,
        "thr_total_area_m2": round(total_all_area, 1),
        "priority_covered_all_area_m2": round(covered_all, 1),
        "priority_coverage_all_pct": round(100.0 * covered_all / max(1.0, total_all_area), 1),
        "spawn_total_area_m2": round(total_spawn_area, 1),
        "priority_covered_spawn_area_m2": round(covered_spawn, 1),
        "priority_coverage_spawn_pct": round(100.0 * covered_spawn / max(1.0, total_spawn_area), 1),
        "textures": records,
    }
    manifest_path = os.path.join(args.out, "inventory.json")
    with open(manifest_path, "w") as f:
        json.dump(out_manifest, f, indent=2)
    print(f"Wrote {manifest_path}")
    print(f"Priority set ({len(records)} atlases): covers {out_manifest['priority_coverage_all_pct']}% of all 128 THR chunks ({covered_all:.0f}/{total_all_area:.0f} m2) and {out_manifest['priority_coverage_spawn_pct']}% of spawn area ({covered_spawn:.0f}/{total_spawn_area:.0f} m2)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
