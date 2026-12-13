#!/usr/bin/env python3
"""
texgen/build_tiles.py - Extract clean seamless tileable exterior material PBR sets
directly from the Nano Banana AI-generated 2048x2048 atlases, apply mathematical
wrap-around seamless blending, derive wrap-aware PBR maps, and render 3x3 tiling QA sheets.
"""

import json
import os
import sys
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pbr_derive

# Each entry: (tile_id, source_atlas_id, crop_box_in_256_coords, material_class, description)
TILE_SPECS = [
    (
        "tile_asphalt",
        "THR0001F.p00",
        (4, 68, 60, 94),
        "asphalt",
        "Seamless weathered aggregate asphalt road surface extracted from AI-restored THR0001F.p00",
    ),
    (
        "tile_sidewalk_concrete",
        "THR0001F.p02",
        (2, 194, 62, 254),
        "concrete",
        "Seamless worn grey concrete sidewalk slabs extracted from AI-restored THR0001F.p02",
    ),
    (
        "tile_grass_moss",
        "THR0001F.p01",
        (2, 130, 62, 190),
        "grass",
        "Seamless dark mossy overgrown Silent Hill grass/turf extracted from AI-restored THR0001F.p01",
    ),
    (
        "tile_brick_grey",
        "THR0003F.p04",
        (164, 4, 252, 92),
        "brick",
        "Seamless weathered cool-grey aged brick wall extracted from AI-restored THR0003F.p04",
    ),
    (
        "tile_wood_fence",
        "THR0001F.p05",
        (164, 132, 252, 176),
        "wood",
        "Seamless weathered brown vertical wooden fence planks extracted from AI-restored THR0001F.p05",
    ),
]


def make_square_patch(im, box_256, target_size=2048):
    """Crop from a 2048x2048 AI atlas (scaled from 256-space coords) and make a clean square tile."""
    sx = im.width / 256.0
    sy = im.height / 256.0
    x0, y0, x1, y1 = [int(round(v * s)) for v, s in zip(box_256, (sx, sy, sx, sy))]
    crop = im.crop((x0, y0, x1, y1)).convert("RGB")
    cw, ch = crop.size
    # If rectangular (e.g., 2:1 sidewalk or grass), tile seamlessly along the short axis
    # rather than stretching aspect ratio!
    if cw > ch * 1.35:
        sq = Image.new("RGB", (cw, cw))
        y = 0
        while y < cw:
            sq.paste(crop, (0, y))
            y += ch
        crop = sq
    elif ch > cw * 1.35:
        sq = Image.new("RGB", (ch, ch))
        x = 0
        while x < ch:
            sq.paste(crop, (x, 0))
            x += cw
        crop = sq
    else:
        side = min(cw, ch)
        crop = crop.crop((0, 0, side, side))
    return crop.resize((target_size, target_size), Image.Resampling.LANCZOS)


def main():
    out_root = sys.argv[1]
    scratch = sys.argv[2]
    qa_dir = os.path.join(scratch, "qa")
    results = []

    for tile_id, src_id, box_256, mat_class, desc in TILE_SPECS:
        ai_path = os.path.join(out_root, src_id, "albedo.png")
        orig_path = os.path.join(scratch, "originals", f"{src_id}.png")
        ai_im = Image.open(ai_path).convert("RGB")
        orig_im = Image.open(orig_path).convert("RGBA")

        ai_patch = make_square_patch(ai_im, box_256, target_size=2048)
        orig_patch = make_square_patch(orig_im, box_256, target_size=256)
        orig_patch_path = os.path.join(scratch, "tile_seeds", f"{tile_id}_orig_patch.png")
        os.makedirs(os.path.dirname(orig_patch_path), exist_ok=True)
        orig_patch.save(orig_patch_path)

        res = pbr_derive.build_pbr_set(
            tex_id=tile_id,
            orig_png_path=orig_patch_path,
            ai_image=ai_patch,
            out_root=out_root,
            qa_dir=qa_dir,
            material_class=mat_class,
            target_w=2048,
            target_h=2048,
            seamless=True,
            calibrate_luminance=False,  # source atlas already luminance-calibrated
        )
        res["source_atlas"] = src_id
        res["source_crop_256"] = list(box_256)
        res["description"] = desc
        res["material_class"] = mat_class
        results.append(res)
        print(f"[tile] {tile_id}: edge_h={res['edge_delta_h']} edge_v={res['edge_delta_v']} tile3x3={res['tile3x3']}")

    with open(os.path.join(scratch, "tiles_summary.json"), "w") as f:
        json.dump(results, f, indent=2)


if __name__ == "__main__":
    main()
