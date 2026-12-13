#!/usr/bin/env python3
"""
hud/hud_tim_upscale.py - versões em alta resolução dos TIMs de UI de tela cheia que nenhum mod HD cobre
(título, logos, TIPS, "to be continued", créditos, avisos de memory card...).

Lê o TIM direto do disco, decodifica como o jogo (tim2png.decode_tim), amplia 4x com a rede neural do
texgen/upscale.py (modelo "general": bordas limpas de texto/logo sem o ruído do "ultrasharp") e grava
PNG em <gamedata>/load/TIM|1ST/<NOME>.png, o nome que hires_override.c procura.

Rodar com o Python da venv do upscaler:
  pc_port/build/texup/venv/bin/python -I pc_port/tools/hud/hud_tim_upscale.py \
      --disc "pc_port/build/gamedata/Silent Hill (USA).bin" --out <gamedata>/load [--only TITLE_E,KONAMI]
  ... --uninstall      remove só o que este script gravou

Nada extraído/gerado vai para caminho versionado: --out deve apontar para pc_port/build/gamedata/load
ou para um sandbox.
"""

import argparse
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, "texgen"))

# (pasta no disco/load, nome, fator extra de largura)
# TITLE*: a página é 320x480 mas o jogo a mostra em 4:3 (pixels 2:1), então a largura recebe 2x a mais
# para a imagem final ter pixels quadrados e continuar nítida em 4K.
# Texto sem serifa pequeno sobre preto/transparente (avisos de cartao, brilho, JP): a rede neural ondula as
# letras e tinge o branco (print: qa/hud2/brt_cmp3.png). Para ele vale bicubica + curva de contraste, que
# mantem a forma do glifo e deixa a borda lisa em qualquer resolucao. TIPS e CONTINUE (serifa fina) ficam
# com a rede: la o traco fino sai continuo, e a curva engrossa e quebra os fios (work/curve_cmp.png).
TEXT_FACTOR = 6
TEXT_NAMES = {
    "NO_MEMCD", "NO_MCD_E", "NO_BLOCK", "NO_BLK_E", "OP_BRT", "OP_BRT_E", "OPTION2", "SCENE2",
}
CURVE_LO, CURVE_HI = 0.08, 0.80

ITEMS = (
    [("TIM", "TITLE_E", 2), ("TIM", "TITLE", 2)]
    + [("1ST", n, 1) for n in ("KONAMI", "KONAMI2", "NO_MEMCD", "NO_MCD_E", "NO_BLOCK", "NO_BLK_E")]
    + [("TIM", n, 1) for n in ("CONTINUE", "COMESOON", "COMING2", "OP_BRT", "OP_BRT_E", "OPTION2", "STILL", "SCENE2")]
    + [("TIM", "TIPS_%s%02d" % (L, i), 1) for L in "EJ" for i in range(1, 16)]
)


def text_upscale(src_png, dst_png, factor=TEXT_FACTOR):
    """Bicubica no premultiplicado + smoothstep: letra lisa, preta de fundo continua preta."""
    import numpy as np
    from PIL import Image

    im = Image.open(src_png).convert("RGBA")
    a = np.asarray(im, dtype=np.float32) / 255.0
    pm = np.dstack([a[..., :3] * a[..., 3:4], a[..., 3]])
    big = []
    for c in range(4):
        ch = Image.fromarray(pm[..., c], mode="F").resize((im.width * factor, im.height * factor), Image.BICUBIC)
        big.append(np.asarray(ch))
    big = np.clip(np.dstack(big), 0.0, 1.0)
    t = np.clip((big - CURVE_LO) / (CURVE_HI - CURVE_LO), 0.0, 1.0)
    out = t * t * (3.0 - 2.0 * t)
    rgb, al = out[..., :3], out[..., 3:4]
    # o fundo opaco do TIM (CONTINUE/TIPS/SCENE2) tem alpha 1 em tudo; o transparente fica transparente
    Image.fromarray((np.dstack([rgb, al]) * 255.0 + 0.5).astype(np.uint8), "RGBA").save(dst_png, compress_level=6)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--disc", required=True)
    ap.add_argument("--out", required=True, help="pasta load/ de destino (contém TIM/ e 1ST/)")
    ap.add_argument("--model", default="general")
    ap.add_argument("--only", help="lista separada por vírgula de nomes")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--neural-only", action="store_true", help="ignora o caminho de texto (reproduz a versao antiga)")
    a = ap.parse_args()

    only = {s.strip().upper() for s in a.only.split(",")} if a.only else None
    items = [it for it in ITEMS if not only or it[1] in only]

    if a.uninstall:
        for d, n, _ in items:
            p = os.path.join(a.out, d, n + ".png")
            if os.path.isfile(p):
                os.remove(p)
                print("removido", p)
        return

    import tim2png
    import upscale
    from PIL import Image
    from sh_disc import Disc

    disc = Disc(a.disc)
    tmp = tempfile.mkdtemp(prefix="hud_tim_")
    for d, n, wx in items:
        rel = "%s/%s.TIM" % (d, n)
        try:
            data = disc.read(rel)
        except KeyError:
            print("fora do disco:", rel)
            continue
        rgba, w, h, rows = tim2png.decode_tim(data, 0)
        if rows > 1:
            print("pulado (%d linhas de paleta, precisa de tratamento próprio): %s" % (rows, rel))
            continue
        src = os.path.join(tmp, n + ".png")
        tim2png.write_png_rgba(src, w, h, rgba)
        dst = os.path.join(a.out, d, n + ".png")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if n in TEXT_NAMES and not a.neural_only:
            text_upscale(src, dst + ".tmp.png")
            os.replace(dst + ".tmp.png", dst)
            print("%-22s %dx%d -> %dx%d (texto)" % (rel, w, h, w * TEXT_FACTOR, h * TEXT_FACTOR), flush=True)
            continue
        cached = upscale.cached_upscale(src, None, a.model)
        im = Image.open(cached)
        if wx > 1:
            im = im.resize((im.width * wx, im.height), Image.LANCZOS)
        im.save(dst + ".tmp.png", compress_level=6)
        os.replace(dst + ".tmp.png", dst)
        print("%-22s %dx%d -> %dx%d" % (rel, w, h, im.width, im.height), flush=True)


if __name__ == "__main__":
    main()
