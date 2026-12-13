#!/usr/bin/env python3
"""
texgen/glb_retex.py - troca imagens embutidas de um GLB sem mexer em malha, UV ou material.

  glb_retex.py list IN.glb                       lista imagens (índice, nome, tamanho, materiais)
  glb_retex.py dump IN.glb OUT_DIR               grava cada imagem como OUT_DIR/<i>.png
  glb_retex.py upscale IN.glb OUT.glb [--min 0] [--max-side 2048] [--model ultrasharp] [--only 2,3]
      sobe 4x (upscale.py) cada imagem PNG com lado < --max-side, limitando a --max-side
  glb_retex.py replace IN.glb OUT.glb i=file.png [j=file2.png ...]

Só PNG embutido via bufferView. O resto do BIN é copiado intacto (alinhado a 4 bytes).
"""

import io
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def read_glb(path):
    d = open(path, "rb").read()
    if d[:4] != b"glTF":
        raise SystemExit(f"{path}: não é GLB")
    off, js, bin_ = 12, None, b""
    while off < len(d):
        ln, typ = struct.unpack_from("<II", d, off)
        ch = d[off + 8:off + 8 + ln]
        if typ == 0x4E4F534A:
            js = json.loads(ch)
        elif typ == 0x004E4942:
            bin_ = ch
        off += 8 + ln
    return js, bin_


def write_glb(path, js, bin_):
    jb = json.dumps(js, separators=(",", ":")).encode()
    jb += b" " * ((-len(jb)) % 4)
    bin_ += b"\0" * ((-len(bin_)) % 4)
    total = 12 + 8 + len(jb) + 8 + len(bin_)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(jb), 0x4E4F534A) + jb)
        f.write(struct.pack("<II", len(bin_), 0x004E4942) + bin_)
    os.replace(tmp, path)


def image_bytes(js, bin_, i):
    bv = js["bufferViews"][js["images"][i]["bufferView"]]
    o = bv.get("byteOffset", 0)
    return bin_[o:o + bv["byteLength"]]


def replace_images(js, bin_, new):
    """new: {image_index: png_bytes}. Reconstrói o BIN mantendo a ordem dos bufferViews."""
    repl_bv = {js["images"][i]["bufferView"]: data for i, data in new.items()}
    out = bytearray()
    for bi, bv in enumerate(js["bufferViews"]):
        o = bv.get("byteOffset", 0)
        data = repl_bv.get(bi, bin_[o:o + bv["byteLength"]])
        out += b"\0" * ((-len(out)) % 4)
        bv["byteOffset"] = len(out)
        bv["byteLength"] = len(data)
        out += data
    js["buffers"][0]["byteLength"] = len(out) + ((-len(out)) % 4)
    for i in new:
        js["images"][i]["mimeType"] = "image/png"
    return js, bytes(out)


def materials_of(js, i):
    names = []
    for m in js.get("materials", []):
        refs = [m.get("pbrMetallicRoughness", {}).get("baseColorTexture", {}).get("index"),
                m.get("normalTexture", {}).get("index"), m.get("occlusionTexture", {}).get("index"),
                m.get("pbrMetallicRoughness", {}).get("metallicRoughnessTexture", {}).get("index")]
        if any(t is not None and js["textures"][t].get("source") == i for t in refs):
            names.append(m.get("name", "?"))
    return names


def main(argv):
    from PIL import Image

    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd, src = argv[0], argv[1]
    js, bin_ = read_glb(src)
    if cmd == "list":
        for i, im in enumerate(js.get("images", [])):
            w, h = Image.open(io.BytesIO(image_bytes(js, bin_, i))).size
            print(i, im.get("name"), f"{w}x{h}", materials_of(js, i))
        return 0
    if cmd == "dump":
        os.makedirs(argv[2], exist_ok=True)
        for i in range(len(js.get("images", []))):
            open(os.path.join(argv[2], f"{i}.png"), "wb").write(image_bytes(js, bin_, i))
        return 0
    if cmd == "replace":
        new = {}
        for a in argv[3:]:
            k, p = a.split("=", 1)
            new[int(k)] = open(p, "rb").read()
        js, bin_ = replace_images(js, bin_, new)
        write_glb(argv[2], js, bin_)
        return 0
    if cmd == "upscale":
        import argparse
        import tempfile

        sys.path.insert(0, HERE)
        import upscale as U

        ap = argparse.ArgumentParser()
        ap.add_argument("out")
        ap.add_argument("--max-side", type=int, default=2048)
        ap.add_argument("--model", default=U.DEFAULT_MODEL)
        ap.add_argument("--only")
        ap.add_argument("--no-dedither", action="store_true")
        a = ap.parse_args(argv[2:])
        only = {int(x) for x in a.only.split(",")} if a.only else None
        new = {}
        with tempfile.TemporaryDirectory() as td:
            for i in range(len(js.get("images", []))):
                if only is not None and i not in only:
                    continue
                data = image_bytes(js, bin_, i)
                im = Image.open(io.BytesIO(data))
                if max(im.size) >= a.max_side:
                    continue
                sp = os.path.join(td, f"{i}.png")
                im.convert("RGBA").save(sp)
                cp = U.cached_upscale(sp, None, a.model, None, not a.no_dedither)
                up = Image.open(cp)
                if max(up.size) > a.max_side:
                    f = a.max_side / max(up.size)
                    up = up.resize((round(up.width * f), round(up.height * f)), Image.LANCZOS)
                if im.mode != "RGBA" and up.mode == "RGBA":
                    up = up.convert("RGB")
                buf = io.BytesIO()
                up.save(buf, "PNG", compress_level=6)
                new[i] = buf.getvalue()
                print(f"image {i}: {im.size} -> {up.size} {materials_of(js, i)}", flush=True)
        js, bin_ = replace_images(js, bin_, new)
        write_glb(a.out, js, bin_)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
