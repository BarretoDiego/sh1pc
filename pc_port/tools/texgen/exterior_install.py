#!/usr/bin/env python3
"""Exterior AI atlases (hqtex/exterior/<TIM>.pNN/) -> loader "piece" replacements.

Input (local data, never versioned):
  pc_port/build/gamedata/hqtex/exterior/index.json
  pc_port/build/gamedata/hqtex/exterior/<TIM>.pNN/{albedo,normal,roughness,ao}.png   2048x2048
  the disc image (gamedata/Silent Hill (USA).bin) for the real UV use of the THR* chunks

Output (default pc_port/build/gamedata/hqtex/exterior_pieces):
  BG/<TIM>/<x0>_<y0>_<x1>_<y1>.pNN.png      colour, x1/y1 INCLUSIVE (loader name)
  BG/<TIM>/<x0>_<y0>_<x1>_<y1>.pNN_n.png    normal map (OpenGL, green up)
  BG/<TIM>/<x0>_<y0>_<x1>_<y1>.pNN_orm.png  R occlusion, G roughness, B 0
  preview/<TIM>.pNN.png                     per page: whole page, then every region original | new
  index.json                                regions kept / dropped, correlation, luma/sat delta

Same loader scheme as interior_compose.py (pc_port/src/hires_override.c,
"Piece replacements": piece_parse 3135, HiresOverride_PieceLookup 3304): a
polygon of palette row NN whose UV box lies inside the rectangle is drawn from
the piece, everything else keeps the disc art. The colour step is
interior_compose.compose (low-frequency transfer from the disc page, so the
game's lighting stays calibrated; luminance and saturation within +-10%; alpha
= TIM alpha). The normal / roughness / ao maps are not derived again: they are
cut from the exterior agent's derived maps (normal -> _n, ao + roughness -> _orm).

The tile_* sets of hqtex/exterior are seamless materials for the map agent
(mapgen / GLB). They are not pages of the disc, have no UV rectangle and are
NOT installed as pieces.

  python3.14 -I pc_port/tools/texgen/exterior_install.py              # build
  python3.14 -I pc_port/tools/texgen/exterior_install.py --dry-run    # report only
  python3.14 -I pc_port/tools/texgen/exterior_install.py --install
  python3.14 -I pc_port/tools/texgen/exterior_install.py --uninstall
"""

import argparse
import collections
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import interior_compose as ic  # noqa: E402  (also makes numpy / Pillow importable)

np, Image = ic.np, ic.Image
sys.path.insert(0, str(HERE.parent))
import ipd2gltf as ig  # noqa: E402

BUILD = ic.BUILD
GAMEDATA = BUILD / "gamedata"
LOAD = ic.LOAD
EXT_IN = GAMEDATA / "hqtex/exterior"
WORK = GAMEDATA / "hqtex/_exterior_work"
OUT = GAMEDATA / "hqtex/exterior_pieces"
INTERIOR_MANIFEST = GAMEDATA / "hqtex/interior/installed.json"
DEFAULT_DISC = GAMEDATA / "Silent Hill (USA).bin"
BACKUP = LOAD / ".exterior_backup"

# Structural agreement between a region of the disc page and the same region of
# the AI atlas: Pearson correlation of the luminance after averaging both to
# CORR_BLOCK x CORR_BLOCK texel cells (64x64 for a whole page, the exterior
# agent's own "layout_correlation_64"). Below it the AI moved things around and
# the region keeps the disc art.
MIN_CORR = 0.60
CORR_BLOCK = 4
MIN_SIDE = 8            # texels; a smaller region has no structure to compare
PIECE_MAX = 192         # PIECE_MAX in hires_override.c


# --------------------------------------------------------------------------- survey

def survey(disc_path, work):
    """Per page (TIM.pNN) of every THR* chunk: drawn area and the UV box of every polygon."""
    cache = work / "survey.json"
    if cache.exists():
        return json.loads(cache.read_text())
    disc = ig.DiscSource(str(disc_path))
    names = sorted(Path(p).name[:-4] for p in disc.list("BG", ".IPD") if Path(p).name.startswith("THR"))
    glb = {n for n in names if (LOAD / "BG" / f"{n}.glb").exists()}
    pages = {}
    glb_cache = {}
    for cname in names:
        raw = disc.read(f"BG/{cname}.IPD")
        ch = ig.parse_ipd(raw, cname)
        lm_mats, lm_models, _ = ig.parse_lm(raw, ch.lm_off, cname + ".IPD")
        tag = ig.tag_of(cname)
        if tag not in glb_cache:
            rel = f"BG/{tag}_GLB.PLM"
            glb_cache[tag] = ig.parse_lm(disc.read(rel), 0, rel) if disc.has(rel) else None
        glob = glb_cache[tag]
        counts = collections.Counter()
        for buf in ch.buffers:
            for midx, _m, _t in buf["instances"]:
                if midx < len(ch.infos):
                    counts[ch.infos[midx]] += 1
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
                vo = model.vertex_offset
                for pr in me.prims:
                    midx = (pr["flags"] >> 8) & 0x7F
                    if midx >= len(mats):
                        continue
                    key = f"{mats[midx]}.p{pr['clut'] >> 6:02d}"
                    pts = []
                    for c in range(4):
                        vi = pr["vidx"][c] - vo
                        if vi < 0 or vi >= len(me.verts):
                            vi = max(0, min(len(me.verts) - 1, pr["vidx"][c]))
                        pts.append(tuple(v / 256.0 for v in me.verts[vi]))
                    area = 0.0
                    for a, b, c in ((0, 1, 2), (1, 3, 2)):
                        cr = ig.vcross(ig.vsub(pts[b], pts[a]), ig.vsub(pts[c], pts[a]))
                        area += 0.5 * ig.vdot(cr, cr) ** 0.5
                    us, vs = zip(*pr["uv"])
                    rect = (min(us), min(vs), max(us), max(vs))
                    pg = pages.setdefault(key, dict(area=0.0, area_glb=0.0, chunks=set(), rects=collections.Counter()))
                    pg["area"] += area * cnt
                    if cname in glb:
                        pg["area_glb"] += area * cnt
                    pg["chunks"].add(cname)
                    pg["rects"][rect] += area * cnt
    out = dict(chunks=len(names), chunks_with_glb=len(glb),
               total_area=round(sum(p["area"] for p in pages.values()), 1), pages={})
    for key, pg in pages.items():
        out["pages"][key] = dict(area=round(pg["area"], 2), area_glb=round(pg["area_glb"], 2),
                                 chunks=sorted(pg["chunks"]),
                                 rects=[[*r, round(a, 3)] for r, a in pg["rects"].most_common()])
    work.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(out))
    return out


def decode_page(disc_path, work, key):
    path = work / "orig" / f"{key}.png"
    if not path.exists():
        disc = ig.DiscSource(str(disc_path))
        tim, row = key.split(".p")
        rgba, w, h, _ = ig._tim2png.decode_tim(disc.read(f"BG/{tim}.TIM"), int(row))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(ig.png_bytes(w, h, rgba))
    return Image.open(path).convert("RGBA")


# --------------------------------------------------------------------------- regions

def components(rects):
    """Group polygon UV boxes that overlap; each group's bounding box is one region."""
    n = len(rects)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(n):
        for j in range(i + 1, n):
            a, b = rects[i], rects[j]
            if a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]:
                parent[find(i)] = find(j)
    groups = collections.defaultdict(list)
    for i in range(n):
        groups[find(i)].append(rects[i])
    out = []
    for g in groups.values():
        out.append(dict(box=(min(r[0] for r in g), min(r[1] for r in g), max(r[2] for r in g), max(r[3] for r in g)),
                        area=sum(r[4] for r in g), rects=g))
    return sorted(out, key=lambda c: -c["area"])


def correlation(page, ai_rgb, box, scale):
    """Pearson correlation of block-averaged luminance, disc page vs AI atlas, over opaque texels."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if min(w, h) < MIN_SIDE:
        return None
    blk = CORR_BLOCK if min(w, h) >= 4 * CORR_BLOCK else 2
    gw, gh = w // blk, h // blk
    ref = page.crop(box)
    ai = ai_rgb.crop((x0 * scale, y0 * scale, x1 * scale, y1 * scale))
    mask = np.asarray(ref.getchannel("A").resize((gw, gh), Image.Resampling.BOX), float) > 127
    a = ic.luma(np.asarray(ref.convert("RGB").resize((gw, gh), Image.Resampling.BOX), float))
    b = ic.luma(np.asarray(ai.resize((gw, gh), Image.Resampling.BOX), float))
    a, b = a[mask], b[mask]
    if a.size < 16 or a.std() < 1e-3 or b.std() < 1e-3:
        return None
    return float(np.corrcoef(a, b)[0, 1])


def covered_area(rects, kept):
    """Drawn area of the polygons whose UV box lies inside a kept region (what the loader will swap)."""
    return round(sum(r[4] for r in rects if any(
        r[0] >= k["box"][0] and r[1] >= k["box"][1] and r[2] <= k["box"][2] and r[3] <= k["box"][3] for k in kept)), 1)


def pick_regions(page, ai_rgb, pg, scale):
    """Regions of a page that are kept, and the ones dropped (with the reason)."""
    comps = components([tuple(r) for r in pg["rects"]])
    kept, dropped = [], []

    def consider(box, area, parent_failed):
        c = correlation(page, ai_rgb, (box[0], box[1], box[2] + 1, box[3] + 1), scale)
        rec = dict(box=list(box), area_m2=round(area, 1), corr=None if c is None else round(c, 3))
        if min(box[2] - box[0], box[3] - box[1]) + 1 < MIN_SIDE:
            rec["reason"] = f"side < {MIN_SIDE} texels: a strip or a solid-colour polygon, nothing to restore"
        elif c is None:
            if parent_failed:
                rec["reason"] = "flat region inside a rejected one"
            else:
                kept.append(rec)
                return True
        elif c >= MIN_CORR:
            kept.append(rec)
            return True
        else:
            rec["reason"] = f"correlation {c:.2f} < {MIN_CORR}: AI layout differs from the disc page"
        dropped.append(rec)
        return False

    for comp in comps:
        if consider(comp["box"], comp["area"], False) or len(comp["rects"]) == 1:
            continue
        dropped.pop()  # the parent: its parts get their own verdict
        merged = collections.OrderedDict()
        for r in comp["rects"]:
            merged[tuple(r[:4])] = merged.get(tuple(r[:4]), 0.0) + r[4]
        for box, area in merged.items():
            consider(box, area, True)

    def inside(a, b):
        return a is not b and a["box"][0] >= b["box"][0] and a["box"][1] >= b["box"][1] and \
            a["box"][2] <= b["box"][2] and a["box"][3] <= b["box"][3]

    # Both would be cut from the same atlas, so the smaller one adds nothing.
    kept = [r for r in kept if not any(inside(r, o) for o in kept)]
    return kept, dropped


# --------------------------------------------------------------------------- compose

def load_maps(tid):
    d = EXT_IN / tid
    return {m: Image.open(d / f"{m}.png") for m in ("albedo", "normal", "roughness", "ao")}


def make_piece(page, maps, box, scale):
    """box: inclusive rectangle in page texels. Returns colour, normal, orm (RGBA arrays) and stats."""
    x0, y0, x1, y1 = box
    ex = (x0, y0, x1 + 1, y1 + 1)
    big = tuple(v * scale for v in ex)
    rgba, st = ic.compose(page, ex, maps["albedo"].convert("RGB").crop(big), scale)
    nrm = np.asarray(maps["normal"].convert("RGB").crop(big))
    ao = np.asarray(maps["ao"].convert("L").crop(big))
    rough = np.asarray(maps["roughness"].convert("L").crop(big))
    full = np.full(ao.shape, 255, np.uint8)
    return (rgba, np.dstack([nrm, full]), np.dstack([ao, rough, np.zeros_like(ao), full]), st)


def piece_name(tim, row, box):
    x0, y0, x1, y1 = box
    return f"BG/{tim}/{x0}_{y0}_{x1}_{y1}.p{row:02d}.png"


def contact_sheet(page, pieces, path):
    """Whole page original | with the pieces, then every region original | new."""
    cell = 256
    newpage = page.copy()
    for box, rgba in pieces:
        x0, y0, x1, y1 = box
        im = Image.fromarray(rgba, "RGBA")
        small = im.resize((x1 - x0 + 1, y1 - y0 + 1), Image.Resampling.BOX)
        newpage.paste(small, (x0, y0), small)
    top = [page.resize((512, 512), Image.Resampling.NEAREST), newpage.resize((512, 512), Image.Resampling.NEAREST)]
    rows = [(box, page.crop((box[0], box[1], box[2] + 1, box[3] + 1)), Image.fromarray(rgba, "RGBA"))
            for box, rgba in pieces]
    cols = 2
    h = 512 + (len(rows) + cols - 1) // cols * (cell + 6) + 6
    cv = Image.new("RGB", (1024 + 8, max(h, 520)), (40, 40, 40))
    cv.paste(top[0].convert("RGB"), (0, 0))
    cv.paste(top[1].convert("RGB"), (520, 0))
    for i, (box, o, n) in enumerate(rows):
        s = min(cell / o.width, cell / o.height)
        size = (max(1, round(o.width * s)), max(1, round(o.height * s)))
        x = (i % cols) * 520
        y = 520 + (i // cols) * (cell + 6)
        cv.paste(o.resize(size, Image.Resampling.NEAREST).convert("RGB"), (x, y))
        cv.paste(n.resize(size, Image.Resampling.LANCZOS).convert("RGB"), (x + 258, y))
    path.parent.mkdir(parents=True, exist_ok=True)
    cv.save(path)


def build(args):
    index = json.loads((EXT_IN / "index.json").read_text())
    atlases = {k: v for k, v in index["textures"].items() if v["kind"] == "ps1_atlas"}
    sv = survey(args.disc, WORK)
    out = Path(args.out)
    entries, pages_out = [], {}
    for tid, tx in atlases.items():
        tim, row = tid.split(".p")
        row = int(row)
        page = decode_page(args.disc, WORK, tid)
        scale = tx["new_size"][0] // page.width
        if page.size != tuple(tx["original"]["orig_size"]) or tx["new_size"][0] != scale * page.width:
            sys.exit(f"{tid}: size mismatch (page {page.size}, atlas {tx['new_size']})")
        maps = load_maps(tid)
        pg = sv["pages"][tid]
        kept, dropped = pick_regions(page, maps["albedo"].convert("RGB"), pg, scale)
        kept = sorted(kept, key=lambda r: -r["area_m2"])[:PIECE_MAX]
        pieces, stats = [], []
        for rec in kept:
            box = tuple(rec["box"])
            rgba, nrm, orm, st = make_piece(page, maps, box, scale)
            name = piece_name(tim, row, box)
            rec.update(piece=name, new_size=[rgba.shape[1], rgba.shape[0]],
                       orig_size=[box[2] - box[0] + 1, box[3] - box[1] + 1],
                       transparent_texels=int((np.asarray(page.crop((box[0], box[1], box[2] + 1, box[3] + 1))
                                                          .getchannel("A")) < 128).sum()),
                       luma_delta_pct=round(100 * (st["luma"] / st["orig_luma"] - 1), 2) if st["orig_luma"] else 0,
                       sat_delta_pct=round(100 * (st["sat"] / st["orig_sat"] - 1), 2) if st["orig_sat"] else 0)
            pieces.append((box, rgba))
            stats.append((rec, nrm, orm, rgba, name))
        pages_out[tid] = dict(area_m2=pg["area"], area_in_glb_chunks_m2=pg["area_glb"], kept=kept, dropped=dropped,
                              kept_area_m2=covered_area(pg["rects"], kept))
        print(f"{tid:13} area {pg['area']:8.1f} m2  kept {len(kept):3} ({pages_out[tid]['kept_area_m2']:8.1f} m2)  "
              f"dropped {len(dropped)}")
        for rec in kept:
            print(f"    keep {rec['box']} {rec['orig_size']}->{rec['new_size']} corr {rec['corr']} "
                  f"luma {rec['luma_delta_pct']:+.1f}% sat {rec['sat_delta_pct']:+.1f}%")
        for rec in dropped:
            print(f"    drop {rec['box']} {rec['area_m2']} m2: {rec['reason']}")
        if args.dry_run:
            continue
        for rec, nrm, orm, rgba, name in stats:
            dst = out / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray(rgba, "RGBA").save(dst, optimize=True)
            Image.fromarray(nrm, "RGBA").save(str(dst)[:-4] + "_n.png", optimize=True)
            Image.fromarray(orm, "RGBA").save(str(dst)[:-4] + "_orm.png", optimize=True)
        contact_sheet(page, pieces, out / "preview" / f"{tid}.png")
        entries.extend(r["piece"] for r in kept)
    thr_total = sv["total_area"]
    covered = sum(p["kept_area_m2"] for p in pages_out.values())
    summary = dict(thr_total_area_m2=thr_total, covered_area_m2=round(covered, 1),
                   covered_pct=round(100 * covered / thr_total, 1), pieces=len(entries),
                   chunks=sv["chunks"], chunks_with_glb=sv["chunks_with_glb"], min_corr=MIN_CORR)
    print(json.dumps(summary))
    if not args.dry_run:
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.json").write_text(json.dumps(dict(
            loader="gamedata/load/BG/<TIM>/<x0>_<y0>_<x1>_<y1>.pNN.png (hires_override.c piece replacements)",
            summary=summary, pages=pages_out), indent=1))


# --------------------------------------------------------------------------- install

LOADER_NAME = re.compile(r"^BG/[A-Za-z0-9_]+/\d+_\d+_\d+_\d+\.p\d\d(_n|_orm)?\.png$")


def loader_ok(rel):
    """The name test of piece_parse() (hires_override.c:3135-3166) plus the _n / _orm companions."""
    m = re.match(r"^BG/[A-Za-z0-9_]+/(\d+)_(\d+)_(\d+)_(\d+)\.p(\d\d)(?:_n|_orm)?\.png$", rel)
    if not m:
        return False
    x0, y0, x1, y1, row = map(int, m.groups())
    return 0 <= x0 <= x1 < 1024 and 0 <= y0 <= y1 < 1024 and row < 16


def install(args):
    out = Path(args.out)
    manifest = out / "installed.json"
    if manifest.exists():
        sys.exit(f"{manifest} exists: run --uninstall first")
    if not (out / "BG").exists():
        sys.exit(f"{out}/BG missing: build first")
    interior = set(json.loads(INTERIOR_MANIFEST.read_text())) if INTERIOR_MANIFEST.exists() else set()
    files = sorted(out.joinpath("BG").rglob("*.png"))
    bad = [f for f in files if not loader_ok(str(f.relative_to(out)))]
    if bad:
        sys.exit(f"names the loader would not read: {bad[:3]}")
    clash = [f for f in files if str(f.relative_to(out)) in interior]
    if clash:
        sys.exit(f"would overwrite interior pieces: {clash[:3]}")
    if args.dry_run:
        over = [f for f in files if (LOAD / f.relative_to(out)).exists()]
        print(f"would install {len(files)} files under {LOAD}/BG ({len(over)} would be backed up first)")
        return
    done = []
    for src in files:
        dst = LOAD / src.relative_to(out)
        if dst.exists():
            b = BACKUP / src.relative_to(out)
            b.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(dst, b)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        done.append(str(dst.relative_to(LOAD)))
    manifest.write_text(json.dumps(done, indent=1))
    print(f"installed {len(done)} files under {LOAD}/BG")


def uninstall(args):
    manifest = Path(args.out) / "installed.json"
    if not manifest.exists():
        sys.exit("nothing installed")
    rels = json.loads(manifest.read_text())
    if args.dry_run:
        print(f"would remove {len(rels)} files from {LOAD} (restoring any backup in {BACKUP})")
        return
    for rel in rels:
        dst = LOAD / rel
        dst.unlink(missing_ok=True)
        b = BACKUP / rel
        if b.exists():
            shutil.move(b, dst)
        elif dst.parent.exists() and not any(dst.parent.iterdir()):
            dst.parent.rmdir()
    manifest.unlink()
    print(f"uninstalled {len(rels)} files")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--disc", default=str(DEFAULT_DISC))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--install", action="store_true", help="copy the built BG/ tree into gamedata/load (backs up what it overwrites)")
    ap.add_argument("--uninstall", action="store_true", help="remove exactly what --install copied, restore backups")
    ap.add_argument("--dry-run", action="store_true", help="report only: nothing is written")
    args = ap.parse_args()
    if args.uninstall:
        uninstall(args)
    elif args.install:
        install(args)
    else:
        build(args)


if __name__ == "__main__":
    main()
