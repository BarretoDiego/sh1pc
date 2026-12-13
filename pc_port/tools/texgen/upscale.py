#!/usr/bin/env python3
"""
texgen/upscale.py - upscale local 4x de páginas de textura PS1 com rede neural (MPS no Apple Silicon).

Pipeline por página RGBA (alfa 0 = texel transparente do TIM):
  1. RGB dos texels transparentes preenchido pelo vizinho opaco (sem franja escura).
  2. De-dither: bilateral 3x3 na resolução nativa (remove o pontilhado de CLUT 4 bits sem borrar bordas).
  3. Rede 4x (spandrel: ESRGAN/RRDB, SRVGG, SwinIR...) por região de uso (ilha UV) com borda
     replicada, para não sangrar tiles vizinhos da mesma página.
  4. Alfa reconstruído à parte: campo suave (bicúbico + blur + smoothstep em 0,5) -> contorno liso
     em vez de degraus no alpha-test.
Saída: PNG RGBA 4x. Cache em disco por hash (PNG de origem + parâmetros + modelo).

Rodar com o Python da venv (pc_port/build/texup/venv/bin/python -I ...).

  upscale.py page.png out.png [--model x4plus] [--regions regions.json]
  upscale.py --batch in_dir out_dir           (todo *.png; regiões opcionais em in_dir/regions.json)
  upscale.py --pbr out.png                     (deriva out_n.png e out_orm.png)
"""

import argparse
import hashlib
import io
import json
import struct
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
PC_PORT = os.path.normpath(os.path.join(HERE, "..", ".."))
TEXUP = os.path.join(PC_PORT, "build", "texup")
MODELS_DIR = os.path.join(TEXUP, "models_dl")
CACHE_DIR = os.path.join(TEXUP, "cache")

MODELS = {
    "x4plus": ("RealESRGAN_x4plus.pth", "4fa0d38905f75ac06eb49a7951b426670021be3018265fd191d2125df9d682f1"),
    "anime6b": ("RealESRGAN_x4plus_anime_6B.pth", "f872d837d3c90ed2e05227bed711af5671a6fd1c9f7d7e91c911a61f155e99da"),
    "general": ("realesr-general-x4v3.pth", "8dc7edb9ac80ccdc30c3a5dca6616509367f05fbc184ad95b731f05bece96292"),
    "ultrasharp": ("4x-UltraSharp.pth", "a5812231fc936b42af08a5edba784195495d303d5b3248c24489ef0c4021fe01"),
    "swinir": ("003_realSR_BSRGAN_DFO_s64w8_SwinIR-M_x4_GAN.pth", "b9afb61e65e04eb7f8aba5095d070bbe9af28df76acd0c9405aeb33b814bcfc6"),
}
DEFAULT_MODEL = "ultrasharp"
VERSION = "u4"

_loaded = {}


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def load_model(name):
    if name in _loaded:
        return _loaded[name]
    import torch
    import spandrel

    fn, want = MODELS[name]
    path = os.path.join(MODELS_DIR, fn)
    if _sha256_file(path) != want:
        raise SystemExit(f"hash do modelo {fn} não confere; baixe de novo")
    sd = torch.load(path, map_location="cpu", weights_only=True)
    for k in ("params_ema", "params", "state_dict"):
        if isinstance(sd, dict) and k in sd and isinstance(sd[k], dict):
            sd = sd[k]
            break
    desc = spandrel.ModelLoader().load_from_state_dict(sd)
    dev = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    desc.model.eval().to(dev)
    _loaded[name] = (desc, dev)
    return desc, dev


def nn_upscale(rgb_f, model):
    """rgb_f HxWx3 float [0,1] -> (H*s)x(W*s)x3 float."""
    import torch

    desc, dev = load_model(model)
    t = torch.from_numpy(np.ascontiguousarray(rgb_f.transpose(2, 0, 1)))[None].float().to(dev)
    h, w = rgb_f.shape[:2]
    mult = getattr(desc, "size_requirements", None)
    m = (mult.multiple_of if mult else 1) or 1
    ph, pw = (-h) % max(m, 8), (-w) % max(m, 8)
    if ph or pw:
        t = torch.nn.functional.pad(t, (0, pw, 0, ph), mode="replicate")
    with torch.no_grad():
        out = desc.model(t)
    s = desc.scale
    out = out[0, :, : h * s, : w * s].clamp(0, 1).float().cpu().numpy().transpose(1, 2, 0)
    return out, s


def fill_transparent(rgb, opaque, iters=64):
    out = rgb.copy()
    m = opaque.copy()
    if m.all() or not m.any():
        return out
    h, w = m.shape
    for _ in range(iters):
        pr = np.pad(out, ((1, 1), (1, 1), (0, 0)), mode="edge")
        pm = np.pad(m.astype(np.float32), 1, mode="edge")
        acc = np.zeros_like(out)
        cnt = np.zeros((h, w), np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            mm = pm[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
            acc += pr[1 + dy:1 + dy + h, 1 + dx:1 + dx + w] * mm[:, :, None]
            cnt += mm
        f = (~m) & (cnt > 0)
        if not f.any():
            break
        out[f] = acc[f] / cnt[f, None]
        m |= f
    return out


def dedither(rgb, sigma=0.06, mix=0.8):
    h, w, _ = rgb.shape
    p = np.pad(rgb, ((1, 1), (1, 1), (0, 0)), mode="edge")
    acc = np.zeros_like(rgb)
    ws = np.zeros((h, w, 1), np.float32)
    k = 1.0 / (2 * sigma * sigma)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            sw = 1.0 if dx == dy == 0 else (0.7 if dx == 0 or dy == 0 else 0.5)
            nb = p[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
            d2 = ((nb - rgb) ** 2).sum(2, keepdims=True)
            wt = sw * np.exp(-d2 * k)
            acc += nb * wt
            ws += wt
    return mix * (acc / ws) + (1 - mix) * rgb


def _gauss1d(sigma):
    r = max(1, int(round(sigma * 3)))
    x = np.arange(-r, r + 1, dtype=np.float32)
    g = np.exp(-x * x / (2 * sigma * sigma))
    return g / g.sum()


def blur(a, sigma):
    g = _gauss1d(sigma)
    r = len(g) // 2
    p = np.pad(a, ((r, r), (0, 0)), mode="edge")
    a = sum(g[i] * p[i:i + a.shape[0]] for i in range(len(g)))
    p = np.pad(a, ((0, 0), (r, r)), mode="edge")
    return sum(g[i] * p[:, i:i + a.shape[1]] for i in range(len(g)))


def smooth_alpha(alpha, s):
    """alpha HxW em {0,1} -> (H*s)x(W*s) com contorno liso: bicúbico + blur ~0,7 texel + smoothstep."""
    im = Image.fromarray((alpha * 255).astype(np.uint8))
    up = np.asarray(im.resize((alpha.shape[1] * s, alpha.shape[0] * s), Image.BICUBIC), np.float32) / 255.0
    up = blur(up, 0.7 * s)
    e0, e1 = 0.38, 0.62
    t = np.clip((up - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def upscale_rgba(rgba_u8, model=DEFAULT_MODEL, regions=None, dedither_on=True, pad=8):
    rgba = rgba_u8.astype(np.float32) / 255.0
    h, w = rgba.shape[:2]
    opaque = rgba[:, :, 3] >= 0.5
    rgb = fill_transparent(rgba[:, :, :3], opaque)
    if dedither_on:
        rgb = dedither(rgb)
    if regions:
        s = 4
        out = np.asarray(Image.fromarray((rgb * 255 + 0.5).astype(np.uint8)).resize((w * s, h * s), Image.BICUBIC), np.float32) / 255.0
    else:
        out, s = nn_upscale(rgb, model)
    for (x0, y0, x1, y1) in regions or []:
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(w, x1), min(h, y1)
        if x1 - x0 < 2 or y1 - y0 < 2:
            continue
        sub = np.pad(rgb[y0:y1, x0:x1], ((pad, pad), (pad, pad), (0, 0)), mode="edge")
        up, _ = nn_upscale(sub, model)
        out[y0 * s:y1 * s, x0 * s:x1 * s] = up[pad * s:(pad + y1 - y0) * s, pad * s:(pad + x1 - x0) * s]
    res = np.empty((h * s, w * s, 4), np.float32)
    res[:, :, :3] = out
    res[:, :, 3] = 1.0 if opaque.all() else smooth_alpha(opaque.astype(np.float32), s)
    return np.clip(res * 255 + 0.5, 0, 255).astype(np.uint8)


def merge_regions(rects, w, h):
    """Retângulos [x0,y0,x1,y1,...] (x1/y1 exclusivos ou inclusivos) -> ilhas disjuntas por sobreposição."""
    boxes = []
    for r in rects:
        x0, y0, x1, y1 = (int(v) for v in r[:4])
        boxes.append([max(0, x0), max(0, y0), min(w, x1 + 1), min(h, y1 + 1)])
    changed = True
    while changed:
        changed = False
        out = []
        for b in boxes:
            for o in out:
                if b[0] < o[2] and o[0] < b[2] and b[1] < o[3] and o[1] < b[3]:
                    o[:] = [min(o[0], b[0]), min(o[1], b[1]), max(o[2], b[2]), max(o[3], b[3])]
                    changed = True
                    break
            else:
                out.append(list(b))
        boxes = out
    return [tuple(b) for b in boxes]


def cached_upscale(src_png, dst_png, model=DEFAULT_MODEL, regions=None, dedither_on=True):
    data = open(src_png, "rb").read()
    rgba = np.asarray(Image.open(io.BytesIO(data)).convert("RGBA"))
    regs = merge_regions(regions, rgba.shape[1], rgba.shape[0]) if regions else []
    key = hashlib.sha256(
        data + json.dumps([VERSION, model, sorted(regs), dedither_on]).encode()
    ).hexdigest()[:24]
    cpath = os.path.join(CACHE_DIR, key + ".png")
    if not os.path.isfile(cpath):
        os.makedirs(CACHE_DIR, exist_ok=True)
        out = upscale_rgba(rgba, model, regs, dedither_on)
        if out[:, :, 3].min() == 255:
            Image.fromarray(out[:, :, :3]).save(cpath + ".tmp.png", optimize=False, compress_level=6)
        else:
            Image.fromarray(out).save(cpath + ".tmp.png", optimize=False, compress_level=6)
        os.replace(cpath + ".tmp.png", cpath)
    if dst_png:
        os.makedirs(os.path.dirname(os.path.abspath(dst_png)), exist_ok=True)
        with open(cpath, "rb") as f, open(dst_png + ".tmp", "wb") as g:
            g.write(f.read())
        os.replace(dst_png + ".tmp", dst_png)
    return cpath


def derive_pbr(png_path, rough_lo=0.55, rough_hi=0.95):
    """_n (OpenGL, verde +Y) e _orm (R=AO, G=rugosidade, B=metal 0) da luminância da própria textura."""
    im = np.asarray(Image.open(png_path).convert("RGBA"), np.float32) / 255.0
    luma = im[:, :, 0] * 0.299 + im[:, :, 1] * 0.587 + im[:, :, 2] * 0.114
    hgt = blur(luma, 1.2)
    gx = np.zeros_like(hgt)
    gy = np.zeros_like(hgt)
    gx[:, 1:-1] = hgt[:, 2:] - hgt[:, :-2]
    gy[1:-1, :] = hgt[2:, :] - hgt[:-2, :]
    k = 6.0
    nx, ny, nz = -gx * k, gy * k, np.ones_like(gx)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    n = np.stack([nx * inv, ny * inv, nz * inv], 2) * 0.5 + 0.5
    cav = np.clip(1.0 - np.maximum(0.0, blur(luma, 6.0) - luma) * 2.0, 0.45, 1.0)
    rough = rough_hi - (rough_hi - rough_lo) * np.clip(luma * 1.4, 0, 1) * 0.5
    orm = np.stack([cav, rough, np.zeros_like(cav)], 2)
    stem = png_path[:-4]
    Image.fromarray(np.clip(n * 255 + 0.5, 0, 255).astype(np.uint8)).save(stem + "_n.png")
    Image.fromarray(np.clip(orm * 255 + 0.5, 0, 255).astype(np.uint8)).save(stem + "_orm.png")


def build_pages(survey_path, out_root, model, only=None, min_area=0.0):
    """Páginas <TIM>.pNN do survey (regiões reais de uso) -> out_root/<TIM>.pNN/albedo.png, lidas do disco."""
    sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..")))
    import ipd2gltf as ig
    import tim2png

    disc = ig.DiscSource(os.path.join(PC_PORT, "build", "gamedata", "Silent Hill (USA).bin"))
    pages = json.load(open(survey_path))["pages"]
    keys = sorted(pages, key=lambda k: -pages[k].get("area", 0.0))
    if only:
        want = {o.upper() for o in only}
        keys = [k for k in keys if k.upper() in want or k.split(".p")[0].upper() in want]
    keys = [k for k in keys if pages[k].get("area", 0.0) >= min_area]
    tmp = os.path.join(TEXUP, "src")
    os.makedirs(tmp, exist_ok=True)
    tim_cache = {}
    for i, k in enumerate(keys, 1):
        tim, row = k.rsplit(".p", 1)
        if tim not in tim_cache:
            rel = f"BG/{tim}.TIM"
            tim_cache.clear()
            tim_cache[tim] = disc.read(rel) if disc.has(rel) else None
        data = tim_cache[tim]
        if data is None:
            continue
        rgba, w, h, _ = tim2png.decode_tim(data, int(row))
        src = os.path.join(tmp, k + ".png")
        tim2png.write_png_rgba(src, w, h, rgba)
        dst = os.path.join(out_root, k, "albedo.png")
        cached_upscale(src, dst, model, pages[k].get("rects"))
        print(f"[{i}/{len(keys)}] {k} {pages[k].get('area', 0):.1f} m2", flush=True)


def tim_rows(disc_path, out_dir, model, dedither_on=True, rows=None):
    """Todas as linhas de CLUT de um TIM do disco -> out_dir/<NOME>.TIM.pNN.png.

    É o override por linha de paleta de fsqueue_3.c (PostLoadTim): serve para TIMs de VRAM fixa
    que o motor desenha por prims PSX, como TIM/BG_ETC.TIM (galhos das árvores em billboard)."""
    sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..")))
    import ipd2gltf as ig
    import tim2png

    disc = ig.DiscSource(os.path.join(PC_PORT, "build", "gamedata", "Silent Hill (USA).bin"))
    data = disc.read(disc_path)
    name = os.path.basename(disc_path)
    n_rows = struct.unpack_from("<IHHHH", data, 8)[4] if struct.unpack_from("<I", data, 4)[0] & 8 else 1
    tmp = os.path.join(TEXUP, "src")
    os.makedirs(tmp, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)
    out = []
    for r in (rows if rows is not None else range(n_rows)):
        rgba, w, h, _ = tim2png.decode_tim(data, r)
        src = os.path.join(tmp, f"{name}.p{r:02d}.png")
        tim2png.write_png_rgba(src, w, h, rgba)
        dst = os.path.join(out_dir, f"{name}.p{r:02d}.png")
        cached_upscale(src, dst, model, None, dedither_on)
        out.append(dst)
    return out


def install_pieces(up_root, load_bg, only=None, manifest=None):
    """hqtex/upscaled/<TIM>.pNN/albedo.png -> load_bg/<TIM>/0_0_<w-1>_<h-1>.pNN.png (peça de página inteira).

    Cobre o que o motor ainda desenha pelo caminho PS1 (sprites, chunks sem GLB, world_mesh = 0).
    Peça menor já instalada no mesmo TIM vence (hires_override.c, menor retângulo que contém o polígono).
    Não sobrescreve arquivo existente que não esteja no manifesto."""
    man = json.load(open(manifest)) if manifest and os.path.isfile(manifest) else []
    mine = set(man)
    want = {o.upper() for o in only} if only else None
    n = 0
    for d in sorted(os.listdir(up_root)):
        src = os.path.join(up_root, d, "albedo.png")
        if ".p" not in d or not os.path.isfile(src):
            continue
        tim, row = d.rsplit(".p", 1)
        if want and tim.upper() not in want and d.upper() not in want:
            continue
        w, h = Image.open(src).size
        rel = f"{tim}/0_0_{w // 4 - 1}_{h // 4 - 1}.p{row}.png"
        dst = os.path.join(load_bg, rel)
        if os.path.exists(dst) and rel not in mine:
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(src, "rb") as f, open(dst + ".tmp", "wb") as g:
            g.write(f.read())
        os.replace(dst + ".tmp", dst)
        mine.add(rel)
        n += 1
    if manifest:
        json.dump(sorted(mine), open(manifest, "w"), indent=0)
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", nargs="?")
    ap.add_argument("dst", nargs="?")
    ap.add_argument("--model", default=DEFAULT_MODEL, choices=sorted(MODELS))
    ap.add_argument("--regions", help="JSON: lista [x0,y0,x1,y1] ou {arquivo: lista}")
    ap.add_argument("--no-dedither", action="store_true")
    ap.add_argument("--batch", nargs=2, metavar=("IN_DIR", "OUT_DIR"))
    ap.add_argument("--pbr", metavar="PNG", help="só deriva _n/_orm deste PNG")
    ap.add_argument("--pages", nargs=2, metavar=("SURVEY_JSON", "OUT_ROOT"),
                    help="sobe todas as páginas do survey (ex.: hqtex/_exterior_work/survey.json hqtex/upscaled)")
    ap.add_argument("--only", nargs="*", help="com --pages: só estes TIMs ou páginas")
    ap.add_argument("--min-area", type=float, default=0.0)
    ap.add_argument("--install-pieces", nargs=2, metavar=("UP_ROOT", "LOAD_BG"),
                    help="instala peças de página inteira (com --only para limitar a TIMs)")
    ap.add_argument("--manifest", help="com --install-pieces: JSON dos arquivos instalados (para remover depois)")
    ap.add_argument("--tim-rows", nargs=2, metavar=("DISC_TIM", "OUT_DIR"),
                    help="sobe cada linha de CLUT de um TIM do disco (ex.: TIM/BG_ETC.TIM) para OUT_DIR/<NOME>.TIM.pNN.png")
    a = ap.parse_args(argv)
    if a.tim_rows:
        for f in tim_rows(a.tim_rows[0], a.tim_rows[1], a.model, not a.no_dedither):
            print(f)
        return 0
    if a.install_pieces:
        print(install_pieces(a.install_pieces[0], a.install_pieces[1], a.only, a.manifest), "peças")
        return 0
    if a.pages:
        build_pages(a.pages[0], a.pages[1], a.model, a.only, a.min_area)
        return 0
    if a.pbr:
        derive_pbr(a.pbr)
        return 0
    regs = json.load(open(a.regions)) if a.regions else None
    if a.batch:
        src_dir, out_dir = a.batch
        for fn in sorted(os.listdir(src_dir)):
            if not fn.lower().endswith(".png"):
                continue
            r = regs.get(fn) if isinstance(regs, dict) else regs
            cached_upscale(os.path.join(src_dir, fn), os.path.join(out_dir, fn), a.model, r, not a.no_dedither)
            print(fn, flush=True)
        return 0
    if not (a.src and a.dst):
        ap.error("informe src e dst, ou --batch")
    cached_upscale(a.src, a.dst, a.model, regs, not a.no_dedither)
    return 0


if __name__ == "__main__":
    sys.exit(main())
