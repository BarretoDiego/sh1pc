#!/usr/bin/env python3
"""
texgen/pbr_derive.py - Assemble AI-generated exterior textures into standardized 2K PBR sets:
  <out_dir>/<tex_id>/{albedo,normal,roughness,ao}.png

Features:
- Supports either single-image AI output OR 2x2 stitched quadrant outputs (native 2048x2048!).
- Gently calibrates mean luminance and color balance against the original PS1 TIM PNG so
  Silent Hill's calibrated fog/flashlight lighting does not blow out or crush blacks.
- Preserves exact PS1 1-bit TIM transparency as a crisp 8-bit PNG alpha channel with RGB bleed
  (compatible with hires_override.c's `discard alpha < 0.5` and glTF MASK materials).
- Applies seamless wrap-around edge blending for tileable materials and renders a 3x3 tiling
  verification PNG in the QA scratch directory.
- Derives multi-scale OpenGL (+Y) normal map, material-calibrated roughness, and cavity AO via
  Blender's bundled Python + numpy (no extra packages needed).
- Renders a side-by-side QA comparison strip (Orig vs Albedo vs Normal vs Roughness vs AO).
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
WORKER = os.path.join(HERE, "_pbr_numpy_worker.py")
BLENDER_PY = "/Applications/Blender.app/Contents/Resources/5.1/python/bin/python3.13"


def stitch_quadrants(q00, q10, q01, q11, target_size):
    half = target_size // 2
    canvas = Image.new("RGB", (target_size, target_size))
    for path, pos in [(q00, (0, 0)), (q10, (half, 0)), (q01, (0, half)), (q11, (half, half))]:
        im = Image.open(path).convert("RGB")
        if im.size != (half, half):
            im = im.resize((half, half), Image.Resampling.LANCZOS)
        canvas.paste(im, pos)
    return canvas


def build_pbr_set(
    tex_id,
    orig_png_path,
    ai_image,
    out_root,
    qa_dir,
    material_class="concrete",
    target_w=2048,
    target_h=2048,
    seamless=False,
    calibrate_luminance=True,
):
    orig = Image.open(orig_png_path).convert("RGBA")
    # Detect whether original TIM had any transparent pixels
    alpha_band = orig.getchannel("A")
    a_min, _ = alpha_band.getextrema()
    has_alpha = a_min < 255

    ai_rgb = ai_image.convert("RGB")
    if ai_rgb.size != (target_w, target_h):
        ai_rgb = ai_rgb.resize((target_w, target_h), Image.Resampling.LANCZOS)

    orig_resized = orig.resize((target_w, target_h), Image.Resampling.BICUBIC)

    out_dir = os.path.join(out_root, tex_id)
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(qa_dir, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="texgen_pbr_") as tmp:
        ai_raw = os.path.join(tmp, "ai.raw")
        orig_raw = os.path.join(tmp, "orig.raw")
        out_alb = os.path.join(tmp, "alb.raw")
        out_nrm = os.path.join(tmp, "nrm.raw")
        out_rgh = os.path.join(tmp, "rgh.raw")
        out_ao = os.path.join(tmp, "ao.raw")
        metrics_json = os.path.join(tmp, "metrics.json")
        cfg_json = os.path.join(tmp, "cfg.json")

        with open(ai_raw, "wb") as f:
            f.write(ai_rgb.tobytes())
        with open(orig_raw, "wb") as f:
            f.write(orig_resized.tobytes())

        cfg = {
            "width": target_w,
            "height": target_h,
            "material_class": material_class,
            "seamless": seamless,
            "has_alpha": has_alpha,
            "calibrate_luminance": calibrate_luminance,
            "ai_rgb_raw": ai_raw,
            "orig_rgba_raw": orig_raw,
            "out_albedo_raw": out_alb,
            "out_normal_raw": out_nrm,
            "out_roughness_raw": out_rgh,
            "out_ao_raw": out_ao,
            "out_metrics_json": metrics_json,
        }
        with open(cfg_json, "w") as f:
            json.dump(cfg, f)

        subprocess.check_call([BLENDER_PY, WORKER, cfg_json])

        with open(out_alb, "rb") as f:
            alb_im = Image.frombytes("RGBA", (target_w, target_h), f.read())
        with open(out_nrm, "rb") as f:
            nrm_im = Image.frombytes("RGB", (target_w, target_h), f.read())
        with open(out_rgh, "rb") as f:
            rgh_im = Image.frombytes("L", (target_w, target_h), f.read())
        with open(out_ao, "rb") as f:
            ao_im = Image.frombytes("L", (target_w, target_h), f.read())
        with open(metrics_json, "r") as f:
            metrics = json.load(f)

    alb_path = os.path.join(out_dir, "albedo.png")
    nrm_path = os.path.join(out_dir, "normal.png")
    rgh_path = os.path.join(out_dir, "roughness.png")
    ao_path = os.path.join(out_dir, "ao.png")

    # Save PNGs (if opaque, save RGB or RGBA; keep RGBA when alpha cutout exists)
    if has_alpha:
        alb_im.save(alb_path, compress_level=6)
    else:
        alb_im.convert("RGB").save(alb_path, compress_level=6)
    nrm_im.save(nrm_path, compress_level=6)
    rgh_im.save(rgh_path, compress_level=6)
    ao_im.save(ao_path, compress_level=6)

    # Side-by-side QA strip (512px tall panels)
    ph = 512
    pw = int(round(ph * (target_w / target_h)))
    pad = 24
    strip = Image.new("RGB", (pw * 5, ph + pad), (18, 18, 22))
    draw = ImageDraw.Draw(strip)
    panels = [
        ("ORIG (nearest)", orig.convert("RGB").resize((pw, ph), Image.Resampling.NEAREST)),
        (f"AI ALBEDO ({target_w}x{target_h})", alb_im.convert("RGB").resize((pw, ph), Image.Resampling.LANCZOS)),
        ("NORMAL (+Y)", nrm_im.resize((pw, ph), Image.Resampling.LANCZOS)),
        ("ROUGHNESS", rgh_im.convert("RGB").resize((pw, ph), Image.Resampling.LANCZOS)),
        ("AO", ao_im.convert("RGB").resize((pw, ph), Image.Resampling.LANCZOS)),
    ]
    for i, (label, pim) in enumerate(panels):
        strip.paste(pim, (i * pw, pad))
        draw.text((i * pw + 6, 4), f"{tex_id} | {label}", fill=(240, 235, 130))
    qa_strip_path = os.path.join(qa_dir, f"{tex_id}_qa.png")
    strip.save(qa_strip_path)

    tile3x3_path = None
    if seamless:
        cell = 512
        t = alb_im.convert("RGB").resize((cell, cell), Image.Resampling.LANCZOS)
        grid = Image.new("RGB", (cell * 3, cell * 3))
        for r in range(3):
            for c in range(3):
                grid.paste(t, (c * cell, r * cell))
        tile3x3_path = os.path.join(qa_dir, f"{tex_id}_tile3x3.png")
        grid.save(tile3x3_path)

    metrics.update({
        "id": tex_id,
        "has_alpha": has_alpha,
        "seamless": seamless,
        "output_size": [target_w, target_h],
        "albedo": alb_path,
        "normal": nrm_path,
        "roughness": rgh_path,
        "ao": ao_path,
        "qa_strip": qa_strip_path,
        "tile3x3": tile3x3_path,
    })
    return metrics


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--id", required=True)
    ap.add_argument("--orig", required=True)
    ap.add_argument("--ai", help="Single AI image path")
    ap.add_argument("--quads", nargs=4, metavar=("Q00", "Q10", "Q01", "Q11"), help="4 quadrant AI images")
    ap.add_argument("--out-root", required=True)
    ap.add_argument("--qa-dir", required=True)
    ap.add_argument("--material", default="concrete")
    ap.add_argument("--width", type=int, default=2048)
    ap.add_argument("--height", type=int, default=2048)
    ap.add_argument("--seamless", action="store_true")
    ap.add_argument("--no-calibrate", action="store_true")
    args = ap.parse_args(argv)

    if args.quads:
        ai_im = stitch_quadrants(*args.quads, target_size=args.width)
    elif args.ai:
        ai_im = Image.open(args.ai)
    else:
        ap.error("provide either --ai or --quads")

    res = build_pbr_set(
        tex_id=args.id,
        orig_png_path=args.orig,
        ai_image=ai_im,
        out_root=args.out_root,
        qa_dir=args.qa_dir,
        material_class=args.material,
        target_w=args.width,
        target_h=args.height,
        seamless=args.seamless,
        calibrate_luminance=not args.no_calibrate,
    )
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
