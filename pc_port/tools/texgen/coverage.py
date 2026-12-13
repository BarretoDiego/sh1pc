#!/usr/bin/env python3
"""
texgen/coverage.py - quanto da área de polígonos de cada chunk (IPD) usa textura nova × original.

Percorre todos os BG/*.IPD do disco (mesma contagem de instâncias que inventory.py), soma a área
mundial por (chunk, <TIM>.pNN) e classifica cada página pela fonte que o mapgen embute no GLB:
  ai        atlas IA de hqtex/exterior (página inteira)
  piece     peça IA de hqtex/interior (só o retângulo; o resto da página conta como a fonte seguinte)
  upscaled  upscale local por rede (hqtex/upscaled, tools/texgen/upscale.py)
  original  sem nada acima (mapgen: Lanczos 4x + de-dither)
Chunk sem BG/<IPD>.glb instalado conta tudo como original (o motor desenha o stock).
Página upscaled só conta se o GLB instalado é mais novo que o albedo (senão o GLB
ainda embute a versão antiga).

  python3 -I pc_port/tools/texgen/coverage.py            -> pc_port/tools/texgen/coverage.json
  python3 -I pc_port/tools/texgen/coverage.py --survey-out <scratch>/survey_all.json
      grava também as regiões UV por página de todos os mapas (entrada de upscale.py --pages)

Mapas: map0..map7 não têm lista de chunks no disco; o JSON agrupa por tag do IPD (THR, SC, HP...),
que é como os mapas carregam (Ipd_MapFileInfoSet mapTag). A rua do café (map2_s00) é a tag THR.
"""

import argparse
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, ".."))
PC_PORT = os.path.normpath(os.path.join(TOOLS, ".."))
GAMEDATA = os.path.join(PC_PORT, "build", "gamedata")
sys.path.insert(0, TOOLS)

import ipd2gltf as ig  # noqa: E402


def survey(disc):
    glob_cache = {}
    per_chunk = {}
    rects = {}
    for p in disc.list("BG", ".IPD"):
        cname = os.path.basename(p)[:-4].upper()
        try:
            raw = disc.read(f"BG/{cname}.IPD")
            ch = ig.parse_ipd(raw, cname)
            lm_mats, lm_models, _ = ig.parse_lm(raw, ch.lm_off, cname + ".IPD")
        except Exception:
            continue
        tag = ig.tag_of(cname)
        if tag not in glob_cache:
            rel = f"BG/{tag}_GLB.PLM"
            try:
                glob_cache[tag] = ig.parse_lm(disc.read(rel), 0, tag + "_GLB.PLM") if disc.has(rel) else None
            except Exception:
                glob_cache[tag] = None
        glob = glob_cache[tag]
        counts = {}
        for buf in ch.buffers:
            for (midx, _m, _t) in buf["instances"]:
                if midx < len(ch.infos):
                    counts[ch.infos[midx]] = counts.get(ch.infos[midx], 0) + 1
        areas = per_chunk.setdefault(cname, {})
        for (is_g, mname), cnt in counts.items():
            if is_g:
                if glob is None or mname not in glob[1]:
                    continue
                model, mats = glob[1][mname], glob[0]
            else:
                if mname not in lm_models:
                    continue
                model, mats = lm_models[mname], lm_mats
            for me in model.meshes:
                for pr in me.prims:
                    mi = (pr["flags"] >> 8) & 0x7F
                    if mi >= len(mats) or not me.verts:
                        continue
                    pts = []
                    for c in range(4):
                        vi = pr["vidx"][c] - model.vertex_offset
                        if vi < 0 or vi >= len(me.verts):
                            vi = max(0, min(len(me.verts) - 1, pr["vidx"][c]))
                        x, y, z = me.verts[vi]
                        pts.append((x / 256.0, y / 256.0, z / 256.0))
                    area = 0.0
                    for a, b, c in ((0, 1, 2), (1, 3, 2)):
                        cr = ig.vcross(ig.vsub(pts[b], pts[a]), ig.vsub(pts[c], pts[a]))
                        area += 0.5 * math.sqrt(ig.vdot(cr, cr))
                    key = f"{mats[mi]}.p{pr['clut'] >> 6:02d}"
                    us = [u for u, _ in pr["uv"]]
                    vs = [v for _, v in pr["uv"]]
                    rk = (min(us), min(vs), max(us), max(vs))
                    for r in (areas.setdefault(key, {}), rects.setdefault(key, {})):
                        r[rk] = r.get(rk, 0.0) + area * cnt
    return per_chunk, rects


def sources():
    hq = os.path.join(GAMEDATA, "hqtex")
    ai, up, pieces = set(), {}, {}
    ext = os.path.join(hq, "exterior")
    for d in (os.listdir(ext) if os.path.isdir(ext) else []):
        if not d.startswith(("_", "tile_")) and os.path.isfile(os.path.join(ext, d, "albedo.png")):
            ai.add(d.upper())
    upd = os.path.join(hq, "upscaled")
    for d in (os.listdir(upd) if os.path.isdir(upd) else []):
        f = os.path.join(upd, d, "albedo.png")
        if os.path.isfile(f):
            up[d.upper()] = os.path.getmtime(f)
    idx = os.path.join(hq, "interior", "index.json")
    if os.path.isfile(idx):
        data = json.load(open(idx))
        items = data.get("entries", data) if isinstance(data, dict) else data
        items = items.values() if isinstance(items, dict) else items
        for v in items:
            if isinstance(v, dict) and v.get("status", "ok") == "ok" and "page" in v and "rect" in v:
                pieces.setdefault(v["page"].upper(), []).append(v["rect"])
    return ai, up, pieces


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--disc", default=os.path.join(GAMEDATA, "Silent Hill (USA).bin"))
    ap.add_argument("--out", default=os.path.join(HERE, "coverage.json"))
    ap.add_argument("--survey-out")
    a = ap.parse_args(argv)

    disc = ig.DiscSource(a.disc)
    per_chunk, rects = survey(disc)
    ai, up, pieces = sources()
    glb_dir = os.path.join(GAMEDATA, "load", "BG")

    chunks = {}
    tags = {}
    for cname, areas in sorted(per_chunk.items()):
        glb = os.path.join(glb_dir, cname + ".glb")
        has_glb = os.path.isfile(glb)
        glb_t = os.path.getmtime(glb) if has_glb else 0
        acc = {"ai": 0.0, "piece": 0.0, "upscaled": 0.0, "original": 0.0}
        for key, rr in areas.items():
            area = sum(rr.values())
            k = key.upper()
            if not has_glb:
                acc["original"] += area
                continue
            rest = "ai" if k in ai else "upscaled" if up.get(k, 1e20) <= glb_t else "original"
            if k in pieces and rest != "ai":
                pr = pieces[k]
                in_piece = sum(ar for (u0, v0, u1, v1), ar in rr.items()
                               if any(u0 >= p[0] and v0 >= p[1] and u1 <= p[2] + 1 and v1 <= p[3] + 1 for p in pr))
                acc["piece"] += in_piece
                acc[rest] += area - in_piece
            else:
                acc[rest] += area
        total = sum(acc.values())
        new = total - acc["original"]
        chunks[cname] = {
            "glb": has_glb, "area_m2": round(total, 2),
            "pct_new": round(100.0 * new / total, 1) if total else 0.0,
            **{f"pct_{s}": round(100.0 * v / total, 1) if total else 0.0 for s, v in acc.items()},
        }
        t = tags.setdefault(ig.tag_of(cname), {"chunks": 0, "area_m2": 0.0, **{s: 0.0 for s in acc}})
        t["chunks"] += 1
        t["area_m2"] += total
        for s, v in acc.items():
            t[s] += v
    by_tag = {}
    for tag, t in sorted(tags.items()):
        tot = t["area_m2"] or 1.0
        by_tag[tag] = {"chunks": t["chunks"], "area_m2": round(t["area_m2"], 1),
                       "pct_new": round(100.0 * (tot - t["original"]) / tot, 1),
                       **{f"pct_{s}": round(100.0 * t[s] / tot, 1) for s in ("ai", "piece", "upscaled", "original")}}
    all_area = sum(t["area_m2"] for t in tags.values()) or 1.0
    all_orig = sum(t["original"] for t in tags.values())
    out = {
        "how": "pc_port/tools/texgen/coverage.py; área mundial (m²) de polígonos por fonte de textura embutida no GLB",
        "total": {"chunks": len(chunks), "area_m2": round(all_area, 1),
                  "pct_new": round(100.0 * (all_area - all_orig) / all_area, 1)},
        "by_tag": by_tag,
        "chunks": chunks,
    }
    with open(a.out, "w") as f:
        json.dump(out, f, indent=1)
    if a.survey_out:
        pages = {}
        for key, rr in rects.items():
            pages[key] = {"area": round(sum(rr.values()), 3),
                          "rects": [[*k, round(v, 3)] for k, v in sorted(rr.items(), key=lambda kv: -kv[1])]}
        with open(a.survey_out, "w") as f:
            json.dump({"pages": pages}, f)
    print(json.dumps(out["total"]), file=sys.stderr)
    for tag, t in by_tag.items():
        print(f"{tag:5s} {t['chunks']:4d} chunks {t['area_m2']:10.1f} m2  novo {t['pct_new']:5.1f}%"
              f"  (ai {t['pct_ai']}%, peça {t['pct_piece']}%, upscale {t['pct_upscaled']}%)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
