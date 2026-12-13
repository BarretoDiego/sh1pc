#!/usr/bin/env python3
"""
Download CC0 PBR material textures from Poly Haven (official API + CDN) into a local
non-tracked cache directory, and write pc_port/tools/mapgen/CREDITS.md.

Uses curl from official Poly Haven URLs only (https://api.polyhaven.com / dl.polyhaven.org).
No personal data is sent in requests.
"""

import argparse
import json
import os
import subprocess
import sys

ASSETS = {
    "asphalt":    ("asphalt_02",              "Weathered asphalt road surface micro-detail & PBR maps"),
    "concrete":   ("concrete_floor_worn_001", "Worn sidewalk & concrete slab micro-detail & PBR maps"),
    "brick":      ("brick_wall_001",          "Aged exterior brick wall micro-detail & PBR maps"),
    "wood":       ("wood_planks_dirt",        "Weathered wood planks, fences & siding micro-detail & PBR maps"),
    "grass":      ("sparse_grass",            "Overgrown patchy grass & damp soil micro-detail & PBR maps"),
    "rust_metal": ("rust_coarse_01",          "Weathered/rusted metal, poles, shutters & cars PBR maps"),
    "plaster":    ("damaged_plaster",         "Cracked grimy plaster & stucco walls micro-detail & PBR maps"),
    "roof":       ("grey_roof_tiles",         "Weathered roof tiles & shingles micro-detail & PBR maps"),
}

MAP_PREFS = {
    "diffuse":   ("Diffuse",   ("jpg", "png")),
    "normal":    ("nor_gl",    ("png", "jpg")),
    "roughness": ("Rough",     ("png", "jpg")),
    "ao":        ("AO",        ("png", "jpg")),
}


def curl_json(url):
    out = subprocess.check_output(
        ["curl", "-fsSL", "--max-time", "30", "-A", "sh1pc-mapgen/1.0", url],
        text=True,
    )
    return json.loads(out)


def curl_download(url, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".part"
    subprocess.check_call(
        ["curl", "-fsSL", "--max-time", "60", "-A", "sh1pc-mapgen/1.0", "-o", tmp, url]
    )
    if os.path.getsize(tmp) < 1024:
        os.remove(tmp)
        raise RuntimeError(f"Downloaded file too small: {url}")
    os.replace(tmp, dst)


def pick_map(files_json, key, exts, res="1k"):
    section = files_json.get(key)
    if not isinstance(section, dict):
        return None
    res_block = section.get(res) or section.get("2k") or section.get("4k")
    if not isinstance(res_block, dict):
        return None
    for ext in exts:
        entry = res_block.get(ext)
        if isinstance(entry, dict) and "url" in entry:
            return ext, entry["url"]
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--out",
        default=os.path.normpath(
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "build", "mapgen_pbr_cache")
        ),
        help="Non-tracked cache directory for downloaded CC0 PBR textures",
    )
    ap.add_argument("--res", default="1k", choices=("1k", "2k"), help="Texture resolution (default 1k)")
    ap.add_argument(
        "--credits",
        default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "CREDITS.md"),
        help="Path to write CREDITS.md",
    )
    args = ap.parse_args(argv)
    os.makedirs(args.out, exist_ok=True)

    manifest = {}
    credit_rows = []

    for mat_class, (asset_id, usage) in ASSETS.items():
        info = curl_json(f"https://api.polyhaven.com/info/{asset_id}")
        files = curl_json(f"https://api.polyhaven.com/files/{asset_id}")
        authors = ", ".join(info.get("authors", {}).keys()) or "Poly Haven"
        page_url = f"https://polyhaven.com/a/{asset_id}"

        mat_dir = os.path.join(args.out, mat_class)
        os.makedirs(mat_dir, exist_ok=True)
        entry = {
            "asset_id": asset_id,
            "name": info.get("name", asset_id),
            "authors": authors,
            "license": "CC0 1.0 Universal",
            "page_url": page_url,
            "maps": {},
        }
        urls_for_credits = []
        for slot, (ph_key, exts) in MAP_PREFS.items():
            picked = pick_map(files, ph_key, exts, res=args.res)
            if picked is None:
                continue
            ext, url = picked
            dst = os.path.join(mat_dir, f"{slot}.{ext}")
            if not os.path.exists(dst) or os.path.getsize(dst) < 1024:
                print(f"[fetch_pbr] {mat_class}/{slot} <- {url}")
                curl_download(url, dst)
            else:
                print(f"[fetch_pbr] {mat_class}/{slot} (cached)")
            entry["maps"][slot] = {"path": dst, "url": url}
            urls_for_credits.append((slot, url))

        manifest[mat_class] = entry
        credit_rows.append((mat_class, entry["name"], asset_id, authors, page_url, usage, urls_for_credits))

    manifest_path = os.path.join(args.out, "manifest.json")
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)

    # Write CREDITS.md
    lines = [
        "# Mapgen CC0 PBR Material Credits",
        "",
        "The procedural map-enhancement pipeline (`pc_port/tools/mapgen/`) optionally injects",
        "micro-detail albedo and PBR normal/roughness/AO maps derived from the following",
        "**CC0 1.0 Universal (Public Domain)** textures from [Poly Haven](https://polyhaven.com/).",
        "",
        "Textures are downloaded at generation time via `pc_port/tools/mapgen/fetch_pbr.py` into",
        "a non-git-tracked cache directory (`pc_port/build/mapgen_pbr_cache/`).",
        "",
        "| Material Class | Poly Haven Asset | Author(s) | License | Usage | Source URL |",
        "|---|---|---|---|---|---|",
    ]
    for mat_class, name, asset_id, authors, page_url, usage, _ in credit_rows:
        lines.append(f"| `{mat_class}` | {name} (`{asset_id}`) | {authors} | CC0 1.0 | {usage} | {page_url} |")
    lines += [
        "",
        "## Direct Asset File URLs",
        "",
    ]
    for mat_class, name, asset_id, authors, page_url, _, urls in credit_rows:
        lines.append(f"### `{mat_class}` — {name} (`{asset_id}`)")
        for slot, url in urls:
            lines.append(f"- **{slot}**: {url}")
        lines.append("")

    with open(args.credits, "w") as f:
        f.write("\n".join(lines))
    print(f"[fetch_pbr] Done. Manifest: {manifest_path} | Credits: {args.credits}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
