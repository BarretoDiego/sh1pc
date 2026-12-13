#!/usr/bin/env python3
"""Interior AI textures -> loader "piece" replacements.

Input: the work folder of the interior pass (default
pc_port/build/gamedata/hqtex/_interior_work, local data, never versioned):
  orig/<TIM>.pNN.png      disc page decoded with palette row NN (256x256)
  <sheet>.json            {"<TIM>.pNN": [x0, y0, x1, y1], ...} (x1/y1 exclusive),
                          in the cell order of the 4x4 input sheet
  <sheet>.png             4x4 input sheet sent to the image model
  AI output sheet         4x4 sheet returned by the model, same cell order

Output (default pc_port/build/gamedata/hqtex/interior):
  BG/<TIM>/<x0>_<y0>_<x1>_<y1>.pNN.png      colour, x1/y1 INCLUSIVE (loader name)
  BG/<TIM>/<x0>_<y0>_<x1>_<y1>.pNN_n.png    normal map (OpenGL, green up)
  BG/<TIM>/<x0>_<y0>_<x1>_<y1>.pNN_orm.png  R occlusion, G roughness, B metal
  preview/<TIM>.pNN.png                     original page | page with the piece over it
  index.json

The loader (pc_port/src/hires_override.c, "Piece replacements") reads
gamedata/load/BG/<TIM>/<x0>_<y0>_<x1>_<y1>.pNN.png as a texture of its own for
every polygon of palette row NN whose UV box lies inside that texel rectangle,
so only the rectangle is replaced and the rest of the page stays the disc art.
--install copies the BG tree into gamedata/load (backing up anything it would
overwrite) and --uninstall removes exactly what --install put there.

Run with an interpreter that has Pillow and numpy, e.g.
  python3.14 -I pc_port/tools/texgen/interior_compose.py [--install]
"""

import argparse
import json
import math
import shutil
import sys
from pathlib import Path

sys.path.append(str(Path.home() / ".local/lib/python3.14/site-packages"))
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
BUILD = REPO / "pc_port/build"
DEFAULT_WORK = BUILD / "gamedata/hqtex/_interior_work"
DEFAULT_OUT = BUILD / "gamedata/hqtex/interior"
LOAD = BUILD / "gamedata/load"

# name, rects json, input sheet, AI output sheet. Order of the json = cell order.
SHEETS = [
    ("base", "base.json", "base.png", "base-ai.png"),
    ("second", "second.json", "second.png", "exec-710ffcf0-1b4b-4aa6-929f-7d1bbb2b16f6.png"),
    ("more", "more.json", "more.png", "exec-4161526a-e612-4c02-aa7b-a4b7fb15f13b.png"),
]

MIN_CORR = 0.6
# Sigma of the low-frequency transfer, in original texels: shading and colour at
# this scale and above come from the disc page (the game's lighting was tuned on
# it); finer detail comes from the AI cell.
LOWFREQ_SIGMA = 2.5
TOLERANCE = 0.10


def split4(im):
    w, h = im.size
    return [im.crop((i % 4 * w // 4, i // 4 * h // 4, (i % 4 + 1) * w // 4, (i // 4 + 1) * h // 4)) for i in range(16)]


def signature(im):
    a = np.asarray(im.convert("RGB").resize((12, 12), Image.Resampling.BOX), float).ravel()
    a -= a.mean()
    return a / (np.linalg.norm(a) + 1e-6)


def blur(a, sigma):
    """Gaussian approximated by three box passes, per axis, edge-clamped."""
    r = max(1, int(round((math.sqrt(4 * sigma * sigma + 1) - 1) / 2)))
    for axis in (0, 1):
        for _ in range(3):
            pad = [(0, 0)] * a.ndim
            pad[axis] = (r + 1, r)
            c = np.cumsum(np.pad(a, pad, mode="edge"), axis=axis)
            n = a.shape[axis]
            a = (np.take(c, range(2 * r + 1, 2 * r + 1 + n), axis=axis) - np.take(c, range(0, n), axis=axis)) / (2 * r + 1)
    return a


def luma(rgb):
    return rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114


def stats(rgb, mask):
    m = mask > 0
    if not m.any():
        return 0.0, 0.0
    y = luma(rgb)[m]
    s = (rgb.max(-1) - rgb.min(-1))[m]
    return float(y.mean()), float(s.mean())


def compose(orig_page, box, cell, scale):
    x0, y0, x1, y1 = box
    crop = orig_page.crop(box)
    w, h = (x1 - x0) * scale, (y1 - y0) * scale
    ref = np.asarray(crop.convert("RGB").resize((w, h), Image.Resampling.LANCZOS), float) / 255
    alpha = np.asarray(crop.getchannel("A").resize((w, h), Image.Resampling.NEAREST))
    ai = np.asarray(cell.convert("RGB").resize((w, h), Image.Resampling.LANCZOS), float) / 255

    sig = LOWFREQ_SIGMA * scale
    gain = (blur(ref, sig) + 1 / 255) / (blur(ai, sig) + 1 / 255)
    out = np.clip(ai * gain, 0, 1)

    mask = alpha if alpha.min() < 255 else np.full(alpha.shape, 255)
    ly0, sy0 = stats(ref, mask)
    # A grey page stays grey: below ~1/255 of chroma the relative test means nothing.
    for _ in range(3):
        ly, sy = stats(out, mask)
        if abs(sy - sy0) > max(0.8 * TOLERANCE * sy0, 0.002):
            y = luma(out)[..., None]
            out = np.clip(y + (out - y) * (sy0 / max(sy, 1e-6)), 0, 1)
        ly, sy = stats(out, mask)
        if ly0 > 1e-3 and abs(ly / ly0 - 1) > TOLERANCE:
            out = np.clip(out * ly0 / max(ly, 1e-6), 0, 1)
    ly1, sy1 = stats(out, mask)
    rgba = np.dstack([np.round(out * 255).astype(np.uint8), alpha.astype(np.uint8)])
    return rgba, dict(orig_luma=ly0, orig_sat=sy0, ai_luma=stats(ai, mask)[0], ai_sat=stats(ai, mask)[1],
                      luma=ly1, sat=sy1)


def pbr_maps(rgba, scale):
    rgb = rgba[..., :3].astype(float) / 255
    hgt = blur(luma(rgb), max(1.0, scale / 6))
    big = blur(hgt, scale * 1.5)
    gx = np.gradient(hgt, axis=1) * scale
    gy = np.gradient(hgt, axis=0) * scale
    strength = 2.0
    n = np.dstack([-gx * strength, gy * strength, np.ones_like(hgt)])
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    nrm = np.round((n * 0.5 + 0.5) * 255).astype(np.uint8)
    ao = np.clip(1 - np.clip(big - hgt, 0, None) * 4, 0.55, 1)
    detail = np.abs(hgt - big)
    rough = np.clip(0.9 - 0.15 * (hgt - hgt.min()) / (np.ptp(hgt) + 1e-6) + detail * 0.5, 0.6, 1)
    orm = np.dstack([ao, rough, np.zeros_like(ao)])
    orm = np.round(orm * 255).astype(np.uint8)
    nrm_a = np.dstack([nrm, np.full(hgt.shape, 255, np.uint8)])
    orm_a = np.dstack([orm, np.full(hgt.shape, 255, np.uint8)])
    return nrm_a, orm_a


def preview(orig_page, box, rgba, path):
    x0, y0, x1, y1 = box
    big = orig_page.resize((orig_page.width * 2, orig_page.height * 2), Image.Resampling.NEAREST)
    left = big.copy()
    piece = Image.fromarray(rgba, "RGBA").resize(((x1 - x0) * 2, (y1 - y0) * 2), Image.Resampling.LANCZOS)
    big.paste(piece, (x0 * 2, y0 * 2), piece)
    zoom_w = 512
    zoom_h = max(1, round(zoom_w * (y1 - y0) / (x1 - x0)))
    if zoom_h > 768:
        zoom_h, zoom_w = 768, max(1, round(768 * (x1 - x0) / (y1 - y0)))
    zo = orig_page.crop(box).resize((zoom_w, zoom_h), Image.Resampling.NEAREST)
    zn = Image.fromarray(rgba, "RGBA").resize((zoom_w, zoom_h), Image.Resampling.LANCZOS)
    cv = Image.new("RGBA", (1024 + 2 * zoom_w + 24, max(512, zoom_h)), (40, 40, 40, 255))
    cv.paste(left, (0, 0))
    cv.paste(big, (520, 0))
    cv.paste(zo, (1048, 0))
    cv.paste(zn, (1048 + zoom_w + 8, 0))
    cv.convert("RGB").save(path)


def build(args):
    work, out = Path(args.work), Path(args.out)
    entries = []
    for name, rects, inp, ai in SHEETS:
        boxes = json.loads((work / rects).read_text())
        cin = [signature(c) for c in split4(Image.open(work / inp))]
        ai_cells = split4(Image.open(work / ai))
        cout = [signature(c) for c in ai_cells]
        corr = np.array([[float(a @ b) for b in cout] for a in cin])
        for i, (key, box) in enumerate(boxes.items()):
            tim, row = key.split(".p")
            x0, y0, x1, y1 = box
            e = dict(page=key, sheet=name, cell=i, ai_sheet=ai, rect=box,
                     piece=f"BG/{tim}/{x0}_{y0}_{x1 - 1}_{y1 - 1}.p{int(row):02d}.png",
                     orig_size=[x1 - x0, y1 - y0], corr=round(float(corr[i, i]), 3),
                     best_input_cell=int(corr[:, i].argmax()))
            if e["best_input_cell"] != i or corr[i, i] < MIN_CORR or key in args.reject:
                e["status"] = "rejected"
                e["reason"] = ("manual" if key in args.reject else
                               "cell does not match its input (order/content changed)")
                entries.append(e)
                continue
            page = Image.open(work / "orig" / f"{key}.png").convert("RGBA")
            rgba, st = compose(page, tuple(box), ai_cells[i], args.scale)
            dst = out / e["piece"]
            dst.parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray(rgba, "RGBA").save(dst, optimize=True)
            if args.pbr:
                nrm, orm = pbr_maps(rgba, args.scale)
                Image.fromarray(nrm, "RGBA").save(str(dst)[:-4] + "_n.png", optimize=True)
                Image.fromarray(orm, "RGBA").save(str(dst)[:-4] + "_orm.png", optimize=True)
            (out / "preview").mkdir(parents=True, exist_ok=True)
            preview(page, tuple(box), rgba, out / "preview" / f"{key}.png")
            e.update(status="ok", new_size=[rgba.shape[1], rgba.shape[0]], pbr=bool(args.pbr),
                     transparent_texels=int((np.asarray(page.crop(tuple(box)).getchannel("A")) < 128).sum()),
                     **{k: round(v, 4) for k, v in st.items()})
            e["luma_delta_pct"] = round(100 * (st["luma"] / st["orig_luma"] - 1), 2) if st["orig_luma"] else 0
            e["sat_delta_pct"] = round(100 * (st["sat"] / st["orig_sat"] - 1), 2) if st["orig_sat"] else 0
            entries.append(e)
    index = dict(loader="gamedata/load/BG/<TIM>/<x0>_<y0>_<x1>_<y1>.pNN.png (hires_override.c piece replacements)",
                 scale=args.scale, lowfreq_sigma_texels=LOWFREQ_SIGMA, entries=entries)
    (out / "index.json").write_text(json.dumps(index, indent=1))
    ok = [e for e in entries if e["status"] == "ok"]
    print(f"{len(ok)} ok, {len(entries) - len(ok)} rejected -> {out}")
    for e in entries:
        extra = (f"{e['orig_size']}->{e['new_size']} luma {e['luma_delta_pct']:+.1f}% sat {e['sat_delta_pct']:+.1f}%"
                 if e["status"] == "ok" else e["reason"])
        print(f"  {e['status']:8} {e['page']:14} corr {e['corr']:.2f}  {extra}")


def install(args):
    out = Path(args.out)
    manifest = out / "installed.json"
    if manifest.exists():
        sys.exit(f"{manifest} exists: run --uninstall first")
    backup = LOAD / ".interior_backup"
    done = []
    for src in sorted((out / "BG").rglob("*.png")):
        dst = LOAD / src.relative_to(out)
        if dst.exists():
            b = backup / src.relative_to(out)
            b.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(dst, b)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        done.append(str(dst.relative_to(LOAD)))
    manifest.write_text(json.dumps(done, indent=1))
    print(f"installed {len(done)} files under {LOAD}/BG")


def uninstall(args):
    out = Path(args.out)
    manifest = out / "installed.json"
    if not manifest.exists():
        sys.exit("nothing installed")
    backup = LOAD / ".interior_backup"
    for rel in json.loads(manifest.read_text()):
        dst = LOAD / rel
        dst.unlink(missing_ok=True)
        b = backup / rel
        if b.exists():
            shutil.move(b, dst)
        elif dst.parent.exists() and not any(dst.parent.iterdir()):
            dst.parent.rmdir()
    manifest.unlink()
    print("uninstalled")


def make_sheet(args):
    """Next 4x4 input sheet: the 16 pages with the most drawn area and no piece yet
    (or the pages given), each cut to its largest polygon rectangle and stretched
    to a 256x256 cell, as the earlier sheets were."""
    work, out = Path(args.work), Path(args.out)
    rects_path, sheet_path = work / f"{args.make_sheet}.json", work / f"{args.make_sheet}.png"
    if rects_path.exists() or sheet_path.exists():
        sys.exit(f"{rects_path.name} / {sheet_path.name} already exist")
    rows = {}
    for f in ("rows.json", "extra.json"):
        if (work / f).exists():
            rows.update(json.loads((work / f).read_text()))
    done = set()
    if (out / "index.json").exists():
        done = {e["page"] for e in json.loads((out / "index.json").read_text())["entries"] if e["status"] == "ok"}
    pages = args.pages or [k for k in sorted(rows, key=lambda k: -rows[k]["area"]) if k not in done][:16]
    if len(pages) != 16:
        sys.exit(f"a sheet takes 16 pages, got {len(pages)}")
    sheet = Image.new("RGB", (1024, 1024))
    data = {}
    for i, key in enumerate(pages):
        box = rows[key]["rects"][0][:4]
        data[key] = box
        cell = Image.open(work / "orig" / f"{key}.png").convert("RGB").crop(tuple(box))
        sheet.paste(cell.resize((256, 256), Image.Resampling.BICUBIC), (i % 4 * 256, i // 4 * 256))
    sheet.save(sheet_path)
    rects_path.write_text(json.dumps(data))
    print(f"{sheet_path}\n{rects_path}")
    for i, (k, b) in enumerate(data.items()):
        print(f"  cell {i:2} {k:14} {b}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--make-sheet", metavar="NAME", help="write NAME.json + NAME.png (next AI input) and stop")
    ap.add_argument("--pages", nargs="*", default=[], help="with --make-sheet: the 16 pages, in cell order")
    ap.add_argument("--work", default=str(DEFAULT_WORK))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--scale", type=int, default=8, help="output texels per original texel")
    ap.add_argument("--no-pbr", dest="pbr", action="store_false")
    ap.add_argument("--reject", nargs="*", default=[], help="pages to drop after visual review")
    ap.add_argument("--sheet", action="append", default=[], metavar="NAME:RECTS.json:INPUT.png:AI.png",
                    help="extra sheet (paths relative to --work)")
    ap.add_argument("--install", action="store_true", help="copy the result into gamedata/load")
    ap.add_argument("--uninstall", action="store_true", help="remove what --install copied")
    args = ap.parse_args()
    SHEETS.extend(tuple(s.split(":")) for s in args.sheet)
    if args.make_sheet:
        make_sheet(args)
        return
    if args.uninstall:
        uninstall(args)
        return
    build(args)
    if args.install:
        install(args)


if __name__ == "__main__":
    main()
