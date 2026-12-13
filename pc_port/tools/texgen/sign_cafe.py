#!/usr/bin/env python3
"""
texgen/sign_cafe.py - recria o letreiro recortado "CAFE 5to2" (THR1201F, linhas p08/p09/p10, MASK)
com fonte vetorial em vez de ampliar a máscara de 1 bit do PS1.

Cada letra é um componente da máscara original. A fonte é ajustada à caixa desse componente
(mesmo lugar no UV, então nada muda na malha). Em CAFE o neon vira um tubo liso desenhado
a ~2 texels da borda, aceso onde a arte original tinha vermelho; em 5to2 o miolo é a página
ampliada por upscale.py, desfocada para ficar só a variação larga de tom. O contorno usa a mediana da borda das letras na própria
linha de paleta.

Saída: peças em gamedata/hqtex/signs/THR1201F/128_128_191_255.pNN.png e o index.json desse
diretório (esquema de peça de hqtex/interior), lido por mapgen (raiz "signs", antes de "upscaled").

  pc_port/build/texup/venv/bin/python -I pc_port/tools/texgen/sign_cafe.py
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import upscale as U  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PC_PORT = os.path.normpath(os.path.join(HERE, "..", ".."))
BUILD = os.path.join(PC_PORT, "build")
SRC = os.path.join(BUILD, "texup", "src")
UP = os.path.join(BUILD, "gamedata", "hqtex", "upscaled")
OUT = os.path.join(BUILD, "gamedata", "hqtex", "signs")
FONTS = "/System/Library/Fonts/Supplemental/"

TIM = "THR1201F"
ROWS = (8, 9, 10)
RECT = (128, 128, 192, 256)  # x0, y0, x1, y1 exclusivos, texels nativos
S = 4
SS = 4  # supersample da rasterização

# (texto, fonte, índice no .ttc, caixa nativa inclusiva do componente original, tem neon)
GLYPHS = [
    ("C", "SuperClarendon.ttc", 6, (130, 129, 156, 157), True),
    ("A", "SuperClarendon.ttc", 6, (161, 131, 190, 157), True),
    ("F", "SuperClarendon.ttc", 6, (130, 163, 158, 189), True),
    ("E", "SuperClarendon.ttc", 6, (162, 163, 190, 189), True),
    ("5", "Bodoni 72.ttc", 2, (129, 193, 153, 254), False),
    ("to", "Bodoni 72.ttc", 2, (152, 205, 172, 238), False),
    ("2", "Bodoni 72.ttc", 2, (166, 193, 190, 254), False),
]
NEON_INSET = 2.2  # texels nativos da borda até o meio do tubo
NEON_HALF = 0.55


def glyph_mask(text, font, index, box):
    """Cobertura da fonte esticada para a caixa inteira (x1/y1 inclusivos), em (h*S, w*S)."""
    ft = ImageFont.truetype(os.path.join(FONTS, font), 400, index=index)
    l, t, r, b = ft.getbbox(text)
    im = Image.new("L", (r - l + 40, b - t + 40), 0)
    ImageDraw.Draw(im).text((20 - l, 20 - t), text, font=ft, fill=255)
    im = im.crop(im.getbbox())
    w = (box[2] - box[0] + 1) * S
    h = (box[3] - box[1] + 1) * S
    big = im.resize((w * SS, h * SS), Image.LANCZOS)
    return np.asarray(big.resize((w, h), Image.BOX), np.float32) / 255.0


def blur(a, sigma):
    r = max(1, int(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    p = np.pad(a, r, mode="edge")
    p = np.apply_along_axis(lambda v: np.convolve(v, k, mode="valid"), 0, p)
    return np.apply_along_axis(lambda v: np.convolve(v, k, mode="valid"), 1, p)


def inner_distance(cover, R):
    """Distância (px) de cada pixel dentro da letra até o pixel de fora mais próximo, até R."""
    inside = cover >= 0.5
    h, w = inside.shape
    d = np.full((h, w), float(R), np.float32)
    pad = np.pad(inside, R, mode="constant", constant_values=False)
    for dy in range(-R, R + 1):
        for dx in range(-R, R + 1):
            r = float(np.hypot(dx, dy))
            if r == 0 or r > R:
                continue
            out = ~pad[R + dy:R + dy + h, R + dx:R + dx + w]
            d = np.where(inside & out & (r < d), r, d)
    return np.where(inside, d - 0.5, 0.0)


def letters_mask():
    """Cobertura das letras, do tubo de neon e área das letras com neon (só CAFE), em (h*S, w*S)."""
    x0, y0, x1, y1 = RECT
    shape = ((y1 - y0) * S, (x1 - x0) * S)
    m = np.zeros(shape, np.float32)
    neon = np.zeros(shape, np.float32)
    area = np.zeros(shape, bool)
    R = int((NEON_INSET + NEON_HALF + 1) * S)
    for text, font, idx, box, has_neon in GLYPHS:
        g = glyph_mask(text, font, idx, box)
        oy, ox = (box[1] - y0) * S, (box[0] - x0) * S
        sub = m[oy:oy + g.shape[0], ox:ox + g.shape[1]]
        np.maximum(sub, g[:sub.shape[0], :sub.shape[1]], out=sub)
        if has_neon:
            d = inner_distance(g, R) / S
            t = np.clip(1.0 - (np.abs(d - NEON_INSET) - NEON_HALF) * S, 0, 1) * (d > 0)
            nsub = neon[oy:oy + g.shape[0], ox:ox + g.shape[1]]
            np.maximum(nsub, t[:nsub.shape[0], :nsub.shape[1]], out=nsub)
            area[oy:oy + g.shape[0], ox:ox + g.shape[1]] |= (g > 0)[:sub.shape[0], :sub.shape[1]]
    return m, neon, area


def palette_colors(native_rgba):
    x0, y0, x1, y1 = RECT
    reg = native_rgba[y0:y1, x0:x1].astype(np.float32) / 255.0
    inside = reg[:, :, 3] >= 0.5
    er = inside.copy()
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        er &= np.roll(np.roll(inside, dy, 0), dx, 1)
    edge = inside & ~er
    face = np.median(reg[er][:, :3], axis=0)
    rim = np.median(reg[edge][:, :3], axis=0)
    return face, rim


def build_row(row, mask, neon, neon_area):
    x0, y0, x1, y1 = RECT
    native = np.asarray(Image.open(os.path.join(SRC, f"{TIM}.p{row:02d}.png")).convert("RGBA"))
    face, rim = palette_colors(native)
    up = np.asarray(Image.open(os.path.join(UP, f"{TIM}.p{row:02d}", "albedo.png")).convert("RGBA"),
                    np.float32) / 255.0
    up = up[y0 * S:y1 * S, x0 * S:x1 * S]
    # Miolo: a arte ampliada (mantém os tubos de neon), alisada preservando borda para tirar o
    # mosqueado do 4 bits; onde a letra nova passa da antiga, a cor vizinha da própria letra.
    rgb = U.fill_transparent(up[:, :, :3], up[:, :, 3] >= 0.5, iters=48)
    for _ in range(4):
        rgb = U.dedither(rgb, sigma=0.08, mix=1.0)
    # O mosqueado de 4 bits ampliado vira ruído grosso; em 5to2 só a variação larga de tom fica.
    rgb = np.dstack([blur(rgb[:, :, c], 1.5 * S) for c in range(3)])
    # Neon: o vermelho que o PS1 pintou solto dentro da letra vira um tubo contínuo a ~2 texels
    # da borda; o brilho segue onde a arte original tinha vermelho (trecho apagado continua apagado).
    red = np.clip(rgb[:, :, 0] - 0.5 * (rgb[:, :, 1] + rgb[:, :, 2]), 0, 1)
    on = neon > 0.5
    lit = blur(red, 2.0 * S)
    lit = np.clip(lit / max(float(np.percentile(lit[on], 90)), 1e-3), 0.25, 1.0)
    tube = np.median(rgb[red >= np.percentile(red[on], 90)], axis=0)
    t = neon[:, :, None]
    rgb = np.where(neon_area[:, :, None], face * (1 - t) + tube * lit[:, :, None] * t, rgb)
    # Contorno escuro de ~1 texel nativo por dentro da borda da letra, como no original.
    core = np.clip((blur(mask, 0.6 * S) - 0.5) * 2.0 + 0.5, 0, 1)
    core = np.clip((blur(core, 0.35 * S) - 0.75) * 4.0, 0, 1)
    rgb = rgb * core[:, :, None] + rim[None, None, :] * (1 - core[:, :, None])
    out = np.dstack([np.clip(rgb, 0, 1), mask])
    return Image.fromarray((out * 255 + 0.5).astype(np.uint8), "RGBA")


def main():
    mask, neon, neon_area = letters_mask()
    d = os.path.join(OUT, TIM)
    os.makedirs(d, exist_ok=True)
    x0, y0, x1, y1 = RECT
    stem = f"{x0}_{y0}_{x1 - 1}_{y1 - 1}"
    entries = []
    for row in ROWS:
        rel = f"{TIM}/{stem}.p{row:02d}.png"
        build_row(row, mask, neon, neon_area).save(os.path.join(OUT, rel))
        entries.append({"page": f"{TIM}.p{row:02d}", "rect": [x0, y0, x1, y1], "piece": rel,
                        "status": "ok", "source": "sign_cafe.py"})
        print(rel)
    json.dump({"loader": "mapgen hqtex root 'signs' (esquema de peça)", "entries": entries},
              open(os.path.join(OUT, "index.json"), "w"), indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
