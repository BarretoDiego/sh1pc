"""Prepara a malha de controle e o atlas local. Rodar com o Python do texup e -I."""

import argparse
import json
import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "texgen")]
import skeleton
import ipd2gltf
import tim2png
import upscale

ilm_obj = skeleton.ilm_obj


def control(ilm, sk, skip):
    points, owners, faces, refs = [], [], [], {}
    for model in ilm.models:
        if model["name"] in skip:
            continue
        for mesh in model["meshes"]:
            for p in mesh["prims"]:
                face, tex = [], []
                for j in ilm_obj.corner_order(p):
                    ref = p["vref"][j]
                    if ref not in refs:
                        # A junta dona do vértice pode ser de outra parte, inclusive no pescoço.
                        m, k, v = ref
                        src = ilm.models[m]
                        b = ilm_obj.bone_of(src["name"])
                        bone = sk["bones"][b]
                        x, y, z = ilm_obj.bake(bone["R"], bone["T"], src["meshes"][k]["verts"][v])
                        refs[ref] = len(points)
                        points.append([x, -z, -y])
                        owners.append(b)
                    if refs[ref] not in face:
                        face.append(refs[ref])
                        tex.append(p["uv"][j])
                if len(face) >= 3:
                    faces.append([face, tex, ilm_obj.clut_row(p, ilm.materials)])
    return dict(sk=sk, points=points, owners=owners, faces=faces)


def atlas(tim, data, root, detail, size):
    rows = sorted({f[2] for f in data["faces"]})
    cols = math.ceil(math.sqrt(len(rows)))
    cell = size // cols
    pad = 6
    width = cell - 2 * pad
    canvas = Image.new("RGB", (size, size))
    for i, row in enumerate(rows):
        rgba, w, h, _ = tim2png.decode_tim(tim, row)
        src = root / f"p{row}.png"
        dst = root / f"p{row}_4x.png"
        tim2png.write_png_rgba(str(src), w, h, rgba)
        upscale.cached_upscale(str(src), str(dst))
        tile = np.array(Image.open(dst).convert("RGBA"))
        rgb = upscale.fill_transparent(tile[:, :, :3].astype(np.float32), tile[:, :, 3] > 0)
        tile = Image.fromarray(rgb.astype(np.uint8)).resize((width, width), Image.Resampling.LANCZOS)
        x, y = i % cols * cell, i // cols * cell
        canvas.paste(Image.fromarray(np.pad(np.asarray(tile), ((pad, pad), (pad, pad), (0, 0)), mode="edge")), (x, y))
        for face in data["faces"]:
            if face[2] == row:
                face[1] = [((x + pad + (u + .5) * width / w) / size,
                            1 - (y + pad + (v + .5) * width / h) / size) for u, v in face[1]]
    if data["sk"]["name"] == "DOG":
        # Faixa livre abaixo das cinco paletas para dedos, unhas e dentes.
        for i, tone in enumerate(((104, 65, 59), (43, 28, 24), (194, 164, 131))):
            canvas.paste(tone, (i * size // 4, size * 3 // 4, (i + 1) * size // 4, size))
    if detail:
        grain = np.array(Image.open(detail).convert("L").resize(canvas.size), np.float32)
        grain -= upscale.blur(grain, 9.0)
        color = np.asarray(canvas, np.float32) * (1 + np.clip(grain, -50, 50)[:, :, None] / 180)
        canvas = Image.fromarray(np.clip(color, 0, 255).astype(np.uint8))
    canvas.save(root / "base.png")
    # O motor descomprime os três mapas. Reservar 2K para a cor e 1K para o relevo.
    canvas.resize((min(size, 1024),) * 2, Image.Resampling.LANCZOS).save(root / "pbr.png")
    upscale.derive_pbr(str(root / "pbr.png"), .42, .82)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("disc")
    ap.add_argument("model", choices=sorted(ilm_obj.ILM_TO_ANM))
    ap.add_argument("frame", type=int)
    ap.add_argument("out", type=Path)
    ap.add_argument("--detail", type=Path)
    ap.add_argument("--size", type=int, choices=(1024, 2048), default=2048)
    ap.add_argument("--skip", nargs="*", default=[])
    a = ap.parse_args()
    sk = skeleton.build(a.disc, a.model, a.frame)
    if sk["keyframe"] != a.frame:
        ap.error("Quadro fora do ANM")
    disc = ipd2gltf.DiscSource(a.disc)
    ilm = ilm_obj.Ilm(disc.read(f"CHARA/{a.model}.ILM"))
    ilm_obj.resolve_pool(ilm)
    if len(ilm.materials) != 1 or set(a.skip) - {m["name"] for m in ilm.models}:
        ap.error("Material ou lista de variantes incompatível")
    data = control(ilm, sk, a.skip)
    a.out.mkdir(exist_ok=True, parents=True)
    atlas(disc.read("CHARA/" + ilm.materials[0]["name"] + ".TIM"), data, a.out, a.detail, a.size)
    (a.out / "control.json").write_text(json.dumps(data))
    print(a.model, len(data["points"]), "vértices de controle,", len(data["faces"]), "faces")


if __name__ == "__main__":
    main()
