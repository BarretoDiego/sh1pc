#!/usr/bin/env python3
"""
Procedural texture compositing, tile-aware 4x upscaling, PS1 de-dithering,
material classification, and CC0 PBR detail/map synthesis for sh1pc mapgen.

Runs inside Blender's Python (uses numpy + bpy.data.images for reading CC0 JPG/PNGs)
or standalone Python with numpy + Pillow. Writes compact glTF-ready PNG bytes:
  - baseColor (RGBA if MASK else RGB, sRGB)
  - normal    (RGB tangent-space OpenGL +Y, linear)
  - orm       (RGB: R=Occlusion, G=Roughness, B=Metallic, linear)
"""

import hashlib
import json
import math
import os
import struct
import zlib
import numpy as np


# --------------------------------------------------------------------------- PNG encode/decode

def encode_png(arr_u8, compress_level=4):
    """Fast vectorized PNG encoder supporting HxWx3 (RGB) or HxWx4 (RGBA) uint8 arrays."""
    h, w, c = arr_u8.shape
    color_type = 6 if c == 4 else 2
    # Use PNG Sub filter (type 1) in vectorized numpy for ~30% smaller files at minimal CPU cost
    rows = np.ascontiguousarray(arr_u8).reshape(h, w * c)
    sub = np.empty_like(rows)
    sub[:, :c] = rows[:, :c]
    sub[:, c:] = (rows[:, c:].astype(np.int16) - rows[:, :-c].astype(np.int16)) & 0xFF
    filtered = np.empty((h, 1 + w * c), dtype=np.uint8)
    filtered[:, 0] = 1  # Sub filter
    filtered[:, 1:] = sub

    def chunk(tag, data):
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", w, h, 8, color_type, 0, 0, 0)
    idat = zlib.compress(filtered.tobytes(), compress_level)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def load_image_float(path):
    """Load JPG/PNG as exact raw [0..1] float32 HxWx4 top-to-bottom (no hidden sRGB->Linear gamma)."""
    try:
        import bpy
        img = bpy.data.images.load(path, check_existing=False)
        # Crucial: 'Non-Color' prevents Blender from applying sRGB->Linear (^2.2) to normal/roughness/AO/sRGB pixels!
        try:
            img.colorspace_settings.name = "Non-Color"
        except Exception:
            pass
        w, h = img.size[0], img.size[1]
        buf = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(buf)
        bpy.data.images.remove(img)
        # Blender pixels are bottom-to-top
        arr = buf.reshape(h, w, 4)[::-1].copy()
        return arr
    except ImportError:
        from PIL import Image
        im = Image.open(path).convert("RGBA")
        return np.asarray(im, dtype=np.float32) / 255.0


# --------------------------------------------------------------------------- Fast numpy filters

def _box_blur_1d(arr, radius, axis):
    if radius <= 0:
        return arr
    pad_w = [(0, 0)] * arr.ndim
    pad_w[axis] = (radius, radius)
    p = np.pad(arr, pad_w, mode="edge")
    # Prefix sum along axis
    cs = np.cumsum(p, axis=axis, dtype=np.float64)
    k = 2 * radius + 1
    sl_hi = [slice(None)] * arr.ndim
    sl_lo = [slice(None)] * arr.ndim
    n = arr.shape[axis]
    sl_hi[axis] = slice(k, k + n)
    sl_lo[axis] = slice(0, n)
    # Prepend zero slice for clean indexing
    z_shape = list(p.shape)
    z_shape[axis] = 1
    cs = np.concatenate([np.zeros(z_shape, dtype=np.float64), cs], axis=axis)
    out = (cs[tuple(sl_hi)] - cs[tuple(sl_lo)]) / float(k)
    return out.astype(np.float32)


def fast_blur(arr, radius):
    """Separable 2-pass box blur (close approximation to Gaussian), O(N) regardless of radius."""
    if radius <= 0:
        return arr
    out = _box_blur_1d(_box_blur_1d(arr, radius, 0), radius, 1)
    out = _box_blur_1d(_box_blur_1d(out, max(1, radius // 2), 0), max(1, radius // 2), 1)
    return out


def bilateral_dedither(rgb, range_sigma=0.075):
    """3x3 edge-preserving bilateral filter to remove PS1 4-bit stipple dithering without blurring edges."""
    h, w, c = rgb.shape
    p = np.pad(rgb, ((1, 1), (1, 1), (0, 0)), mode="edge")
    acc = np.zeros_like(rgb)
    wsum = np.zeros((h, w, 1), dtype=np.float32)
    inv_2sr2 = 1.0 / (2.0 * range_sigma * range_sigma)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            sw = 1.0 if (dx == 0 and dy == 0) else (0.72 if (dx == 0 or dy == 0) else 0.50)
            nb = p[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
            diff = nb - rgb
            dist2 = (diff * diff).sum(axis=2, keepdims=True)
            wt = sw * np.exp(-dist2 * inv_2sr2)
            acc += nb * wt
            wsum += wt
    return acc / np.maximum(wsum, 1e-6)


def _lanczos_kernel_1d(in_len, out_len, a=3):
    """Build sparse-ish dense 1D Lanczos-a resampling matrix (out_len x in_len)."""
    scale = in_len / float(out_len)
    centers = (np.arange(out_len, dtype=np.float64) + 0.5) * scale - 0.5
    xs = np.arange(in_len, dtype=np.float64)[None, :] - centers[:, None]
    ax = np.abs(xs)
    w = np.where(ax < 1e-8, 1.0, np.where(ax < a, np.sinc(xs) * np.sinc(xs / a), 0.0))
    w /= np.maximum(w.sum(axis=1, keepdims=True), 1e-12)
    return w.astype(np.float32)


_LANCZOS_CACHE = {}


def lanczos_resize(img, out_h, out_w, a=3):
    """Separable Lanczos-a resize for HxWxC float32 array."""
    h, w = img.shape[:2]
    if h == out_h and w == out_w:
        return img.copy()
    ky = _LANCZOS_CACHE.get((h, out_h, a))
    if ky is None:
        ky = _lanczos_kernel_1d(h, out_h, a)
        _LANCZOS_CACHE[(h, out_h, a)] = ky
    kx = _LANCZOS_CACHE.get((w, out_w, a))
    if kx is None:
        kx = _lanczos_kernel_1d(w, out_w, a)
        _LANCZOS_CACHE[(w, out_w, a)] = kx
    # Vertical: (out_h, h) @ (h, w, c) -> (out_h, w, c)
    tmp = np.einsum("ij,jkl->ikl", ky, img, optimize=True)
    # Horizontal: (out_w, w) @ (out_h, w, c) -> (out_h, out_w, c)
    out = np.einsum("ij,kjl->kil", kx, tmp, optimize=True)
    return out


def dilate_rgb_into_transparent(rgb, alpha, iters=4):
    """Fill RGB inside transparent pixels from nearest opaque neighbors to prevent dark cutout fringes."""
    out = rgb.copy()
    mask = alpha > 0.5
    if mask.all() or not mask.any():
        return out
    for _ in range(iters):
        p_rgb = np.pad(out, ((1, 1), (1, 1), (0, 0)), mode="edge")
        p_m = np.pad(mask.astype(np.float32), ((1, 1), (1, 1)), mode="edge")
        acc = np.zeros_like(out)
        cnt = np.zeros(mask.shape, dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            m_nb = p_m[1 + dy:1 + dy + out.shape[0], 1 + dx:1 + dx + out.shape[1]]
            acc += p_rgb[1 + dy:1 + dy + out.shape[0], 1 + dx:1 + dx + out.shape[1]] * m_nb[:, :, None]
            cnt += m_nb
        fill = (~mask) & (cnt > 0)
        if not fill.any():
            break
        out[fill] = acc[fill] / cnt[fill, None]
        mask = mask | fill
    return out


def sobel_gradients(luma, step=1):
    p = np.pad(luma, ((step, step), (step, step)), mode="edge")
    h, w = luma.shape
    tl = p[0:h, 0:w]
    tc = p[0:h, step:step + w]
    tr = p[0:h, 2 * step:2 * step + w]
    ml = p[step:step + h, 0:w]
    mr = p[step:step + h, 2 * step:2 * step + w]
    bl = p[2 * step:2 * step + h, 0:w]
    bc = p[2 * step:2 * step + h, step:step + w]
    br = p[2 * step:2 * step + h, 2 * step:2 * step + w]
    gx = (tr + 2.0 * mr + br) - (tl + 2.0 * ml + bl)
    gy = (bl + 2.0 * bc + br) - (tl + 2.0 * tc + tr)
    return gx * 0.25, gy * 0.25


# --------------------------------------------------------------------------- CC0 PBR Library

class PbrLibrary:
    """Loads downloaded Poly Haven CC0 PBR textures and precomputes high-pass detail + PBR arrays."""

    def __init__(self, cache_dir, target_size=1024):
        self.cache_dir = cache_dir
        self.target_size = target_size
        self.materials = {}
        manifest_path = os.path.join(cache_dir, "manifest.json") if cache_dir else None
        if not manifest_path or not os.path.exists(manifest_path):
            return
        with open(manifest_path, "r") as f:
            manifest = json.load(f)
        for cls_name, entry in manifest.items():
            maps = entry.get("maps", {})
            mat = {}
            if "diffuse" in maps and os.path.exists(maps["diffuse"]["path"]):
                diff = load_image_float(maps["diffuse"]["path"])[:, :, :3]
                if diff.shape[0] != target_size or diff.shape[1] != target_size:
                    diff = np.clip(lanczos_resize(diff, target_size, target_size, a=2), 0.0, 1.0)
                # Extract FINE micro-grain high-pass (small radius = surface pores/grit without macro brick/plank grids!)
                low = fast_blur(diff, max(3, target_size // 220))
                l_diff = 0.299 * diff[:, :, 0] + 0.587 * diff[:, :, 1] + 0.114 * diff[:, :, 2]
                l_low = 0.299 * low[:, :, 0] + 0.587 * low[:, :, 1] + 0.114 * low[:, :, 2]
                hp_luma = np.clip((l_diff + 0.08) / (l_low + 0.08), 0.78, 1.24)
                hp_rgb = np.clip((diff + 0.08) / (low + 0.08), 0.82, 1.20)
                mat["highpass"] = (0.78 * hp_luma[:, :, None] + 0.22 * hp_rgb).astype(np.float32)
                mat["diffuse"] = diff
            if "normal" in maps and os.path.exists(maps["normal"]["path"]):
                nor = load_image_float(maps["normal"]["path"])[:, :, :3]
                if nor.shape[0] != target_size or nor.shape[1] != target_size:
                    nor = np.clip(lanczos_resize(nor, target_size, target_size, a=2), 0.0, 1.0)
                # Decode tangent-space normal [-1, 1] and extract high-frequency micro-normal
                # (subtract low-frequency macro grooves like fake brick mortar/plank gaps)
                nv = nor * 2.0 - 1.0
                if cls_name in ("brick", "wood", "roof"):
                    nv_low = fast_blur(nv[:, :, :2], max(4, target_size // 160))
                    nv[:, :, :2] = (nv[:, :, :2] - nv_low) * 0.75
                nlen = np.sqrt(np.maximum((nv * nv).sum(axis=2, keepdims=True), 1e-8))
                mat["normal"] = (nv / nlen).astype(np.float32)
            if "roughness" in maps and os.path.exists(maps["roughness"]["path"]):
                rgh = load_image_float(maps["roughness"]["path"])[:, :, 0]
                if rgh.shape[0] != target_size or rgh.shape[1] != target_size:
                    rgh = np.clip(lanczos_resize(rgh[:, :, None], target_size, target_size, a=2)[:, :, 0], 0.0, 1.0)
                mat["roughness"] = rgh.astype(np.float32)
            if "ao" in maps and os.path.exists(maps["ao"]["path"]):
                ao = load_image_float(maps["ao"]["path"])[:, :, 0]
                if ao.shape[0] != target_size or ao.shape[1] != target_size:
                    ao = np.clip(lanczos_resize(ao[:, :, None], target_size, target_size, a=2)[:, :, 0], 0.0, 1.0)
                mat["ao"] = ao.astype(np.float32)
            if mat:
                self.materials[cls_name] = mat

    def sample_tiled(self, cls_name, h, w, y0, x0, tile_repeat=2):
        """Sample a tileable PBR material at offset (y0, x0) for region (h, w)."""
        mat = self.materials.get(cls_name)
        if not mat:
            return None
        sz = self.target_size
        # Map output coordinates with frequency scaling (tile_repeat gives realistic world texel density)
        ys = ((np.arange(h) + y0) * tile_repeat) % sz
        xs = ((np.arange(w) + x0) * tile_repeat) % sz
        out = {}
        for k in ("highpass", "normal", "roughness", "ao"):
            if k in mat:
                out[k] = mat[k][np.ix_(ys, xs)]
        return out


# --------------------------------------------------------------------------- Tile classification

def classify_island(rgb, alpha, up_ratio):
    """
    Classify a texture island into one of the CC0 PBR classes or 'detail_preserve'.
    Returns (class_name, confidence, detail_strength, tile_repeat, roughness_bias, metallic_base).
    """
    valid = alpha > 0.5
    alpha_cutout_frac = 1.0 - float(valid.mean())
    if alpha_cutout_frac > 0.03 or not valid.any():
        # Cutouts: fences, foliage, grates, broken windows — preserve original silhouette strictly
        # Still check if it's greenish foliage for subtle normal/roughness
        if valid.any():
            px = rgb[valid]
            r, g, b = px[:, 0].mean(), px[:, 1].mean(), px[:, 2].mean()
            if g > r * 1.04 and g > b * 1.06:
                return ("grass", 0.25, 0.15, 3, 0.85, 0.0)
        return ("detail_preserve", 0.0, 0.0, 2, 0.72, 0.0)

    px = rgb[valid]
    r, g, b = px[:, 0], px[:, 1], px[:, 2]
    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin
    sat = np.where(cmax > 1e-4, delta / np.maximum(cmax, 1e-4), 0.0)
    val = cmax

    mean_v = float(val.mean())
    mean_s = float(sat.mean())
    std_v = float(val.std())

    # Hue on saturated pixels
    sat_mask = sat > 0.10
    if sat_mask.any():
        rs, gs, bs = r[sat_mask], g[sat_mask], b[sat_mask]
        cm, dn = cmax[sat_mask], np.maximum(delta[sat_mask], 1e-5)
        hue = np.where(
            cm == rs, ((gs - bs) / dn) % 6.0,
            np.where(cm == gs, ((bs - rs) / dn) + 2.0, ((rs - gs) / dn) + 4.0)
        ) / 6.0
        mean_h = float(np.median(hue))
    else:
        mean_h = 0.0

    # Gradient / directional anisotropy analysis
    luma = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
    gx, gy = sobel_gradients(luma, step=1)
    ex = float(np.abs(gx).mean())
    ey = float(np.abs(gy).mean())
    edge_hi = float((np.hypot(gx, gy) > 0.22).mean())

    # High-contrast graphic signs / text / windows / manholes -> preserve clean detail
    if edge_hi > 0.18 or std_v > 0.24:
        return ("detail_preserve", 0.15, 0.10, 2, 0.65, 0.05)

    # Horizontal ground surfaces
    if up_ratio >= 0.60:
        if mean_s > 0.13 and 0.15 <= mean_h <= 0.48:
            return ("grass", 0.65, 0.45, 2, 0.88, 0.0)
        if mean_v < 0.34 and mean_s < 0.22:
            return ("asphalt", 0.72, 0.48, 2, 0.72, 0.0)
        if mean_s < 0.24:
            return ("concrete", 0.68, 0.42, 2, 0.82, 0.0)
        return ("asphalt", 0.50, 0.32, 2, 0.76, 0.0)

    # Sloped / roof surfaces
    if 0.22 <= up_ratio < 0.60 and mean_v < 0.45:
        return ("roof", 0.45, 0.28, 1, 0.80, 0.0)

    # Vertical walls & props
    # Greenish foliage / hedge walls
    if mean_s > 0.16 and 0.17 <= mean_h <= 0.46:
        return ("grass", 0.55, 0.36, 2, 0.88, 0.0)

    # Reddish/terracotta/warm brick or strong horizontal mortar courses
    if (0.0 <= mean_h <= 0.09 or mean_h >= 0.93) and mean_s > 0.16 and ey > ex * 0.95:
        return ("brick", 0.52, 0.28, 1, 0.86, 0.0)
    if ey > ex * 1.25 and mean_v < 0.55:
        return ("brick", 0.42, 0.24, 1, 0.85, 0.0)

    # Rusty metal / dark weathered metal (shutters, cars, doors, industrial)
    if (0.02 <= mean_h <= 0.11 and mean_s > 0.28 and mean_v < 0.42):
        return ("rust_metal", 0.58, 0.36, 2, 0.65, 0.32)

    # Vertical wood planks / siding
    if ex > ey * 1.25 or (0.05 <= mean_h <= 0.15 and mean_s > 0.16):
        return ("wood", 0.48, 0.26, 1, 0.80, 0.0)

    # Default vertical architectural surface: weathered plaster or concrete
    if mean_v > 0.38 and mean_s < 0.20:
        return ("plaster", 0.58, 0.35, 2, 0.86, 0.0)
    return ("concrete", 0.52, 0.30, 2, 0.84, 0.0)


# --------------------------------------------------------------------------- AI HQ Texture Index (hqtex)

class HqTexIndex:
    """
    Consumes AI-generated 2K/4K textures from pc_port/build/gamedata/hqtex/{exterior,interior}/
    (via index.json and/or direct <TIM>.p<RR>.png / <TIM>.png files), preserving exact
    original UV layout. Falls back cleanly when a texture is not yet generated.
    """

    def __init__(self, roots=None, max_size=2048):
        self.roots = [r for r in (roots or []) if r and os.path.isdir(r)]
        self.max_size = max_size
        self.by_key = {}     # ("TIMNAME", row_or_None) -> dict(albedo=path, normal=..., roughness=..., ao=...)
        self.pieces = {}     # ("TIMNAME", row_or_None) -> list of dict(rect=(x0,y0,x1,y1), albedo=..., normal=..., orm=...)
        self._img_cache = {}
        for root in self.roots:
            self._scan_root(root)

    def _register(self, tim, row, entry):
        key = (tim.upper(), row)
        if key not in self.by_key and entry.get("albedo") and os.path.isfile(entry["albedo"]):
            self.by_key[key] = entry

    def _register_piece(self, tim, row, rect, entry):
        key = (tim.upper(), row)
        if entry.get("albedo") and os.path.isfile(entry["albedo"]):
            self.pieces.setdefault(key, []).append(dict(rect=tuple(rect), **entry))

    @staticmethod
    def _parse_stem(stem):
        """Parse 'THR0001F.p00' -> ('THR0001F', 0), 'THR0001F' -> ('THR0001F', None)."""
        s = stem
        if s.lower().endswith(".png"):
            s = s[:-4]
        if ".p" in s.lower():
            idx = s.lower().rfind(".p")
            tim = s[:idx].upper()
            rstr = s[idx + 2:]
            if rstr.isdigit():
                return tim, int(rstr)
        return s.upper(), None

    def _resolve_path(self, root, rel):
        if not rel:
            return None
        p = rel if os.path.isabs(rel) else os.path.join(root, rel)
        return p if os.path.isfile(p) else None

    def _scan_root(self, root):
        # 1) Read index.json if present (supports both dict and list schemas)
        idx_path = os.path.join(root, "index.json")
        if os.path.isfile(idx_path):
            try:
                with open(idx_path, "r") as f:
                    data = json.load(f)
                items = []
                if isinstance(data, dict):
                    if isinstance(data.get("textures"), (list, dict)):
                        src = data["textures"]
                        items = list(src.items()) if isinstance(src, dict) else [(None, x) for x in src]
                    elif isinstance(data.get("entries"), (list, dict)):
                        src = data["entries"]
                        items = list(src.items()) if isinstance(src, dict) else [(None, x) for x in src]
                    else:
                        items = list(data.items())
                elif isinstance(data, list):
                    items = [(None, x) for x in data]

                for k, v in items:
                    if isinstance(v, str):
                        tim, row = self._parse_stem(k or os.path.basename(v))
                        p = self._resolve_path(root, v)
                        if p:
                            self._register(tim, row, {"albedo": p})
                    elif isinstance(v, dict):
                        if v.get("status") and v.get("status") != "ok":
                            continue
                        # Interior piece replacement schema: {"page": "SU1FT1.p01", "rect": [x0,y0,x1,y1], "piece": "BG/..."}
                        if "piece" in v and "rect" in v and "page" in v:
                            p_a = self._resolve_path(root, v["piece"])
                            if not p_a:
                                # Also try gamedata/load/<piece>
                                p_a = self._resolve_path(os.path.join(os.path.dirname(os.path.dirname(root)), "load"), v["piece"])
                            if p_a:
                                tim, row = self._parse_stem(v["page"])
                                stem_no_ext = p_a[:-4] if p_a.lower().endswith(".png") else p_a
                                entry = {"albedo": p_a}
                                if os.path.isfile(stem_no_ext + "_n.png"):
                                    entry["normal"] = stem_no_ext + "_n.png"
                                if os.path.isfile(stem_no_ext + "_orm.png"):
                                    entry["orm"] = stem_no_ext + "_orm.png"
                                self._register_piece(tim, row, v["rect"], entry)
                            continue
                        rel_a = v.get("albedo") or v.get("file") or v.get("path") or v.get("png") or v.get("output")
                        if not rel_a:
                            continue
                        p_a = self._resolve_path(root, rel_a)
                        if not p_a:
                            continue
                        tim = v.get("tim")
                        row = v.get("row") if "row" in v else v.get("clut")
                        if tim is None:
                            tim, parsed_row = self._parse_stem(k or v.get("key") or v.get("name") or os.path.basename(p_a))
                            if row is None:
                                row = parsed_row
                        if row is not None:
                            try:
                                row = int(row)
                            except (ValueError, TypeError):
                                row = None
                        entry = {"albedo": p_a}
                        for mk in ("normal", "roughness", "ao", "orm"):
                            mp = self._resolve_path(root, v.get(mk))
                            if mp:
                                entry[mk] = mp
                        self._register(str(tim), row, entry)
            except Exception as e:
                print(f"[hqtex] warning: could not parse {idx_path}: {e}")

        # 2) Discover subdirectories named <TIM>.p<RR>/ or <TIM>/ containing albedo.png (+ normal/roughness/ao/orm.png)
        for fn in sorted(os.listdir(root)):
            full = os.path.join(root, fn)
            if os.path.isdir(full):
                if fn.startswith("_") or fn.startswith("tile_"):
                    continue
                albedo_p = None
                for cand in ("albedo.png", "basecolor.png", "diffuse.png", fn + ".png"):
                    cp = os.path.join(full, cand)
                    if os.path.isfile(cp):
                        albedo_p = cp
                        break
                if not albedo_p:
                    continue
                tim, row = self._parse_stem(fn)
                entry = {"albedo": albedo_p}
                for mk, cands in (
                    ("normal", ("normal.png", "nor_gl.png")),
                    ("roughness", ("roughness.png", "rough.png")),
                    ("ao", ("ao.png", "occlusion.png")),
                    ("orm", ("orm.png",)),
                ):
                    for cand in cands:
                        cp = os.path.join(full, cand)
                        if os.path.isfile(cp):
                            entry[mk] = cp
                            break
                self._register(tim, row, entry)
                continue

            # 3) Also discover direct PNG files matching <TIM>.p<RR>.png or <TIM>.png
            if not fn.lower().endswith(".png"):
                continue
            low = fn.lower()
            if any(low.endswith(suf) for suf in ("_normal.png", "_roughness.png", "_ao.png", "_orm.png", ".normal.png", ".orm.png")):
                continue
            tim, row = self._parse_stem(fn)
            self._register(tim, row, {"albedo": full})

    def lookup(self, tim_name, row):
        t = tim_name.upper()
        return self.by_key.get((t, row)) or self.by_key.get((t, None))

    def lookup_pieces(self, tim_name, row):
        t = tim_name.upper()
        return self.pieces.get((t, row), [])

    def load_rgba(self, path, target_h, target_w):
        key = (path, target_h, target_w)
        if key not in self._img_cache:
            arr = load_image_float(path)
            if arr.shape[0] != target_h or arr.shape[1] != target_w:
                arr = np.clip(lanczos_resize(arr, target_h, target_w, a=2), 0.0, 1.0)
            self._img_cache[key] = arr
        return self._img_cache[key]

    def __len__(self):
        return len(self.by_key) + sum(len(v) for v in self.pieces.values())


# --------------------------------------------------------------------------- CLUT layer planning & synthesis

class UnionFind:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra


def build_uv_islands(w, h, prim_boxes, block=32):
    """
    Partition a WxH TIM sheet into seamless UV islands aligned to `block`x`block` (32x32) cells,
    merging adjacent cells whenever any primitive UV box spans across their shared border.
    Returns list of (x0, y0, x1, y1) bounding boxes covering all cells.
    """
    nx = max(1, (w + block - 1) // block)
    ny = max(1, (h + block - 1) // block)
    uf = UnionFind(nx * ny)

    for (u0, v0, u1, v1) in prim_boxes:
        # Shrink inward by 1.5px so exact-border inclusive UVs (e.g. 0..32) don't spuriously merge neighbors
        iu0 = max(0, min(w - 1, int(math.floor(u0 + 1.5))))
        iv0 = max(0, min(h - 1, int(math.floor(v0 + 1.5))))
        iu1 = max(iu0, min(w - 1, int(math.ceil(u1 - 1.5))))
        iv1 = max(iv0, min(h - 1, int(math.ceil(v1 - 1.5))))
        cx0, cx1 = iu0 // block, iu1 // block
        cy0, cy1 = iv0 // block, iv1 // block
        root = cy0 * nx + cx0
        for cy in range(cy0, cy1 + 1):
            for cx in range(cx0, cx1 + 1):
                uf.union(root, cy * nx + cx)

    groups = {}
    for cy in range(ny):
        for cx in range(nx):
            r = uf.find(cy * nx + cx)
            x0, y0 = cx * block, cy * block
            x1, y1 = min(w, (cx + 1) * block), min(h, (cy + 1) * block)
            if r not in groups:
                groups[r] = [x0, y0, x1, y1]
            else:
                g = groups[r]
                g[0] = min(g[0], x0)
                g[1] = min(g[1], y0)
                g[2] = max(g[2], x1)
                g[3] = max(g[3], y1)
    return [tuple(v) for v in groups.values()]


class TextureSynthesizer:
    """
    Composites non-overlapping CLUT rows per TIM, upscales tile-by-tile (4x),
    de-dithers PS1 quantization, injects CC0 PBR micro-detail, and outputs
    cached (albedo_png, normal_png, orm_png, alpha_mode) tuples.
    """

    def __init__(self, tim2png_mod, pbr_lib=None, hqtex=None, scale=4, disk_cache_dir=None):
        self.tim2png = tim2png_mod
        self.pbr = pbr_lib
        self.hqtex = hqtex
        self.scale = scale
        self.disk_cache_dir = disk_cache_dir
        if disk_cache_dir:
            os.makedirs(disk_cache_dir, exist_ok=True)
        self._tim_decode_cache = {}
        self._layer_mem_cache = {}

    def decode_row(self, tim_name, tim_bytes, row):
        key = (tim_name, row)
        if key not in self._tim_decode_cache:
            rgba_bytes, w, h, _rows = self.tim2png.decode_tim(tim_bytes, row)
            arr = np.frombuffer(rgba_bytes, dtype=np.uint8).reshape(h, w, 4)
            self._tim_decode_cache[key] = (arr, w, h)
        return self._tim_decode_cache[key]

    def plan_layers_for_chunk(self, tim_getter, usage_by_tim):
        """
        usage_by_tim: dict[tim_name -> dict[(row, semi) -> list of (u0, v0, u1, v1, up_weight)]]
        Returns:
          layer_map: dict[(tim_name, row, semi) -> layer_key]
          layer_specs: dict[layer_key -> dict(tim, alpha_mode, rows_boxes, w, h)]
        """
        layer_map = {}
        layer_specs = {}

        for tim_name, row_dict in sorted(usage_by_tim.items()):
            tim_bytes = tim_getter(tim_name)
            if tim_bytes is None:
                continue
            # Determine per-(row, semi) alpha mode & occupied pixel mask
            by_mode = {"OPAQUE": [], "MASK": []}
            w_tim = h_tim = 256
            for (row, semi), entries in sorted(row_dict.items()):
                arr, w_tim, h_tim = self.decode_row(tim_name, tim_bytes, row)
                mask = np.zeros((h_tim, w_tim), dtype=bool)
                has_trans = False
                for (u0, v0, u1, v1, _upw) in entries:
                    x0 = max(0, min(w_tim - 1, int(math.floor(u0))))
                    y0 = max(0, min(h_tim - 1, int(math.floor(v0))))
                    x1 = max(x0 + 1, min(w_tim, int(math.ceil(u1))))
                    y1 = max(y0 + 1, min(h_tim, int(math.ceil(v1))))
                    mask[y0:y1, x0:x1] = True
                    if not has_trans and (arr[y0:y1, x0:x1, 3] < 128).any():
                        has_trans = True
                # Strictly OPAQUE or MASK per HANDOFF.md contract
                amode = "MASK" if has_trans else "OPAQUE"
                by_mode[amode].append((row, semi, entries, mask))

            for amode, items in by_mode.items():
                if not items:
                    continue
                # Greedy non-overlapping layer packing (largest area first)
                items.sort(key=lambda it: -int(it[3].sum()))
                layers = []  # list of (occ_mask, list of (row, semi, entries, mask))
                for item in items:
                    row, semi, entries, rmask = item
                    placed = False
                    for l_occ, l_items in layers:
                        if not (l_occ & rmask).any():
                            l_occ |= rmask
                            l_items.append(item)
                            placed = True
                            break
                    if not placed:
                        layers.append((rmask.copy(), [item]))

                for li, (l_occ, l_items) in enumerate(layers):
                    row_sig = "_".join(f"r{it[0]:02d}" for it in sorted(l_items, key=lambda x: x[0]))
                    # Deterministic signature so identical TIM+CLUT composites share cache across chunks!
                    lkey = f"{tim_name}__{amode}__{row_sig}"
                    for (row, semi, _entries, _rmask) in l_items:
                        layer_map[(tim_name, row, semi)] = lkey
                    if lkey not in layer_specs:
                        layer_specs[lkey] = dict(
                            tim=tim_name,
                            alpha_mode=amode,
                            items=l_items,
                            w=w_tim,
                            h=h_tim,
                        )
        return layer_map, layer_specs

    def synthesize_layer(self, lkey, spec, tim_getter):
        """
        Return dict(albedo_png, normal_png, orm_png, alpha_mode, classes, hqtex_rows) for a composite layer.
        Consumes AI-generated textures from self.hqtex whenever available, falling back cleanly
        to tile-aware 4x upscaling + CC0 PBR detail transfer.
        """
        if lkey in self._layer_mem_cache:
            return self._layer_mem_cache[lkey]

        # Check which CLUT rows in this layer have external AI textures (full sheets OR interior pieces) in hqtex
        hq_matches = {}
        hq_pieces = {}
        hq_sig_parts = []
        if self.hqtex is not None and len(self.hqtex) > 0:
            for (row, _semi, _entries, _rmask) in spec["items"]:
                hit = self.hqtex.lookup(spec["tim"], row)
                if hit:
                    hq_matches[row] = hit
                    st = os.stat(hit["albedo"])
                    hq_sig_parts.append(f"{row}:{os.path.basename(hit['albedo'])}:{st.st_size}:{int(st.st_mtime)}")
                pcs = self.hqtex.lookup_pieces(spec["tim"], row)
                if pcs:
                    hq_pieces[row] = pcs
                    for pc in pcs:
                        st = os.stat(pc["albedo"])
                        hq_sig_parts.append(f"pc{row}:{pc['rect']}:{st.st_size}:{int(st.st_mtime)}")

        hq_sig = "|".join(sorted(hq_sig_parts))
        cache_tag = hashlib.sha1(f"{lkey}|s{self.scale}|v6|{hq_sig}".encode()).hexdigest()[:16]
        disk_base = os.path.join(self.disk_cache_dir, f"{spec['tim']}_{cache_tag}") if self.disk_cache_dir else None
        if disk_base and os.path.exists(disk_base + ".albedo.png") and os.path.exists(disk_base + ".normal.png") and os.path.exists(disk_base + ".orm.png"):
            res = dict(
                albedo_png=open(disk_base + ".albedo.png", "rb").read(),
                normal_png=open(disk_base + ".normal.png", "rb").read(),
                orm_png=open(disk_base + ".orm.png", "rb").read(),
                alpha_mode=spec["alpha_mode"],
                classes=[],
                hqtex_rows=len(hq_matches) + len(hq_pieces),
            )
            self._layer_mem_cache[lkey] = res
            return res

        tim_bytes = tim_getter(spec["tim"])
        w, h = spec["w"], spec["h"]
        amode = spec["alpha_mode"]

        # 1) Composite base 256x256 RGBA canvas from assigned CLUT rows
        # Only paint pixels owned by each CLUT row, then dilate into unused pixels so
        # wrong-CLUT noise never bleeds into mipmaps or tile edges.
        base_row = spec["items"][0][0]
        base_arr, _, _ = self.decode_row(spec["tim"], tim_bytes, base_row)
        canvas = base_arr.copy()
        occ_all = np.zeros((h, w), dtype=bool)
        all_boxes = []
        up_grid_sum = np.zeros((h, w), dtype=np.float32)
        up_grid_cnt = np.zeros((h, w), dtype=np.float32)

        for (row, _semi, entries, rmask) in spec["items"]:
            arr, _, _ = self.decode_row(spec["tim"], tim_bytes, row)
            canvas[rmask] = arr[rmask]
            occ_all |= rmask
            for (u0, v0, u1, v1, upw) in entries:
                all_boxes.append((u0, v0, u1, v1))
                x0 = max(0, min(w - 1, int(math.floor(u0))))
                y0 = max(0, min(h - 1, int(math.floor(v0))))
                x1 = max(x0 + 1, min(w, int(math.ceil(u1))))
                y1 = max(y0 + 1, min(h, int(math.ceil(v1))))
                up_grid_sum[y0:y1, x0:x1] += upw
                up_grid_cnt[y0:y1, x0:x1] += 1.0

        rgba_f = canvas.astype(np.float32) / 255.0
        if amode == "OPAQUE":
            rgba_f[:, :, 3] = 1.0
        if occ_all.any() and not occ_all.all():
            rgba_f[:, :, :3] = dilate_rgb_into_transparent(rgba_f[:, :, :3], occ_all.astype(np.float32), iters=8)

        # 2) Build seamless UV islands (block=32) so unrelated tiles never bleed into each other
        islands = build_uv_islands(w, h, all_boxes, block=32)
        # If AI hqtex textures exist for this layer, bump output up to min(2048, max_size) to keep crisp AI detail
        sc = self.scale
        if hq_matches and self.hqtex is not None:
            sc = max(sc, min(8, self.hqtex.max_size // max(w, h)))
        oh, ow = h * sc, w * sc

        out_rgb = np.zeros((oh, ow, 3), dtype=np.float32)
        out_a = np.ones((oh, ow), dtype=np.float32)
        out_nor = np.zeros((oh, ow, 3), dtype=np.float32)
        out_nor[:, :, 2] = 1.0
        out_orm = np.zeros((oh, ow, 3), dtype=np.float32)
        out_orm[:, :, 0] = 1.0  # AO
        out_orm[:, :, 1] = 0.80  # Roughness
        out_orm[:, :, 2] = 0.0  # Metallic
        used_classes = []

        for (x0, y0, x1, y1) in islands:
            sub_rgb = rgba_f[y0:y1, x0:x1, :3]
            sub_a = rgba_f[y0:y1, x0:x1, 3]
            ih, iw = sub_rgb.shape[:2]
            o_ih, o_iw = ih * sc, iw * sc
            oy0, ox0 = y0 * sc, x0 * sc

            # Dilate RGB into alpha=0 before filtering so cutouts never bleed dark fringes
            if amode == "MASK" and (sub_a < 0.5).any():
                sub_rgb_clean = dilate_rgb_into_transparent(sub_rgb, sub_a, iters=4)
            else:
                sub_rgb_clean = sub_rgb

            # Edge-preserving PS1 de-dither at native resolution
            dedith = bilateral_dedither(sub_rgb_clean, range_sigma=0.075)
            # Blend 75% de-dithered + 25% original to retain micro texture character
            src_rgb = 0.75 * dedith + 0.25 * sub_rgb_clean

            # Pad by 4px with edge clamping before Lanczos-3 upscale (zero cross-tile bleed)
            pad = 4
            padded = np.pad(src_rgb, ((pad, pad), (pad, pad), (0, 0)), mode="edge")
            up_pad = lanczos_resize(padded, (ih + 2 * pad) * sc, (iw + 2 * pad) * sc, a=3)
            up_rgb = np.clip(up_pad[pad * sc:(ih + pad) * sc, pad * sc:(iw + pad) * sc], 0.0, 1.0)

            # Multi-scale unsharp mask for crisp detail (clamped to avoid halos)
            blur_s = fast_blur(up_rgb, max(1, sc // 2))
            sharp = np.clip(up_rgb + 0.42 * (up_rgb - blur_s), 0.0, 1.0)

            # Alpha upscale with crisp threshold sharpening
            if amode == "MASK":
                a_pad = np.pad(sub_a[:, :, None], ((pad, pad), (pad, pad), (0, 0)), mode="edge")
                a_up = lanczos_resize(a_pad, (ih + 2 * pad) * sc, (iw + 2 * pad) * sc, a=2)
                a_crop = a_up[pad * sc:(ih + pad) * sc, pad * sc:(iw + pad) * sc, 0]
                up_a = np.clip((a_crop - 0.5) * 3.0 + 0.5, 0.0, 1.0)
            else:
                up_a = np.ones((o_ih, o_iw), dtype=np.float32)

            # Orientation statistics for this island
            cnt_sum = float(up_grid_cnt[y0:y1, x0:x1].sum())
            up_ratio = float(up_grid_sum[y0:y1, x0:x1].sum() / cnt_sum) if cnt_sum > 0 else 0.0

            cls_name, conf, det_str, trep, rgh_bias, met_base = classify_island(sub_rgb, sub_a, up_ratio)
            used_classes.append(cls_name)

            # Derive SH1 height-based normal & cavity AO from upscaled luminance
            luma = 0.299 * sharp[:, :, 0] + 0.587 * sharp[:, :, 1] + 0.114 * sharp[:, :, 2]
            gx1, gy1 = sobel_gradients(luma, step=1)
            gx3, gy3 = sobel_gradients(fast_blur(luma[:, :, None], 2)[:, :, 0], step=2)
            # Tangent-space OpenGL (+Y up): -gx, +gy (since image Y goes down, +gy points up in GL UV)
            sh_nx = -(gx1 * 1.65 + gx3 * 1.15)
            sh_ny = +(gy1 * 1.65 + gy3 * 1.15)
            sh_nz = np.ones_like(sh_nx)
            inv_l = 1.0 / np.sqrt(sh_nx * sh_nx + sh_ny * sh_ny + sh_nz * sh_nz)
            n_sh = np.stack([sh_nx * inv_l, sh_ny * inv_l, sh_nz * inv_l], axis=2)

            # Edge-protection mask so CC0 micro-grain doesn't blur original cracks/text/lines
            edge_mag = np.hypot(gx1, gy1)
            edge_guard = np.exp(-edge_mag * 5.5)[:, :, None]

            # Local crevice AO from upscaled SH1 luminance valleys
            l_macro = fast_blur(luma[:, :, None], max(3, sc * 2))[:, :, 0]
            ao_sh = np.clip(1.0 - np.maximum(0.0, l_macro - luma) * 1.65, 0.52, 1.0)

            # Default PBR maps before CC0 blending
            final_rgb = sharp
            final_nor = n_sh
            final_ao = ao_sh
            # Damp/grime wetness variation: darker grime slightly smoother, bright dust rougher
            final_rgh = np.clip(rgh_bias + (luma - 0.35) * 0.22, 0.32, 0.96)
            final_met = np.full((o_ih, o_iw), met_base, dtype=np.float32)

            # Inject CC0 Poly Haven PBR micro-detail & maps when confidently classified
            if self.pbr is not None and conf > 0.15 and cls_name in self.pbr.materials:
                pbr_s = self.pbr.sample_tiled(cls_name, o_ih, o_iw, oy0, ox0, tile_repeat=trep)
                if pbr_s:
                    if "highpass" in pbr_s and det_str > 0.0:
                        hp = pbr_s["highpass"]
                        final_rgb = np.clip(final_rgb * (1.0 + conf * det_str * edge_guard * (hp - 1.0)), 0.0, 1.0)
                    if "normal" in pbr_s:
                        npbr = pbr_s["normal"]
                        # Whiteout normal blending (preserves both SH1 macro relief and CC0 micro grain)
                        w_n = conf * 0.65 * edge_guard[:, :, 0]
                        bx = n_sh[:, :, 0] + npbr[:, :, 0] * w_n
                        by = n_sh[:, :, 1] + npbr[:, :, 1] * w_n
                        bz = np.maximum(0.05, n_sh[:, :, 2] * npbr[:, :, 2])
                        bl = np.sqrt(bx * bx + by * by + bz * bz)
                        final_nor = np.stack([bx / bl, by / bl, bz / bl], axis=2)
                    if "roughness" in pbr_s:
                        pr = pbr_s["roughness"]
                        final_rgh = np.clip((1.0 - conf * 0.65) * final_rgh + (conf * 0.65) * pr, 0.28, 0.98)
                    if "ao" in pbr_s:
                        pao = pbr_s["ao"]
                        final_ao = np.clip(ao_sh * (1.0 - conf * 0.45 + conf * 0.45 * pao), 0.40, 1.0)
                    if met_base > 0.0:
                        # Rust patches are matte/dielectric, cleaner metal patches more metallic
                        final_met = np.clip(met_base * (1.15 - final_rgh), 0.0, 0.65)

            # Bake subtle 16% crevice AO into baseColor so non-PBR shader path also gains immediate depth
            final_rgb = np.clip(final_rgb * (0.84 + 0.16 * final_ao[:, :, None]), 0.0, 1.0)

            out_rgb[oy0:oy0 + o_ih, ox0:ox0 + o_iw] = final_rgb
            out_a[oy0:oy0 + o_ih, ox0:ox0 + o_iw] = up_a
            out_nor[oy0:oy0 + o_ih, ox0:ox0 + o_iw] = final_nor
            out_orm[oy0:oy0 + o_ih, ox0:ox0 + o_iw, 0] = final_ao
            out_orm[oy0:oy0 + o_ih, ox0:ox0 + o_iw, 1] = final_rgh
            out_orm[oy0:oy0 + o_ih, ox0:ox0 + o_iw, 2] = final_met

        # 3) Overlay AI-generated HQ textures (from hqtex/) onto their exact row UV masks (no duplication!)
        if hq_matches and self.hqtex is not None:
            for (row, _semi, _entries, rmask) in spec["items"]:
                hit = hq_matches.get(row)
                if not hit:
                    continue
                hq_rgba = self.hqtex.load_rgba(hit["albedo"], oh, ow)
                # Expand native rmask (h, w) to (oh, ow) via Kronecker/repeat
                hi_mask = np.repeat(np.repeat(rmask, sc, axis=0), sc, axis=1)
                out_rgb[hi_mask] = hq_rgba[:, :, :3][hi_mask]
                if amode == "MASK":
                    out_a[hi_mask] = hq_rgba[:, :, 3][hi_mask]
                # Use companion normal/orm if provided, else derive crisp normal + AO from the AI texture
                if "normal" in hit:
                    hn = self.hqtex.load_rgba(hit["normal"], oh, ow)[:, :, :3] * 2.0 - 1.0
                    out_nor[hi_mask] = hn[hi_mask]
                else:
                    hluma = 0.299 * hq_rgba[:, :, 0] + 0.587 * hq_rgba[:, :, 1] + 0.114 * hq_rgba[:, :, 2]
                    hgx1, hgy1 = sobel_gradients(hluma, step=1)
                    hgx3, hgy3 = sobel_gradients(fast_blur(hluma[:, :, None], 2)[:, :, 0], step=2)
                    hnx = -(hgx1 * 1.45 + hgx3 * 0.95)
                    hny = +(hgy1 * 1.45 + hgy3 * 0.95)
                    hnz = np.ones_like(hnx)
                    hinv = 1.0 / np.sqrt(hnx * hnx + hny * hny + hnz * hnz)
                    hnor = np.stack([hnx * hinv, hny * hinv, hnz * hinv], axis=2)
                    out_nor[hi_mask] = hnor[hi_mask]
                if "orm" in hit:
                    horm = self.hqtex.load_rgba(hit["orm"], oh, ow)[:, :, :3]
                    out_orm[hi_mask] = horm[hi_mask]
                else:
                    if "ao" in hit:
                        out_orm[:, :, 0][hi_mask] = self.hqtex.load_rgba(hit["ao"], oh, ow)[:, :, 0][hi_mask]
                    if "roughness" in hit:
                        out_orm[:, :, 1][hi_mask] = self.hqtex.load_rgba(hit["roughness"], oh, ow)[:, :, 0][hi_mask]
                used_classes.append("hqtex_ai")

        # 3b) Overlay AI-generated interior piece replacements (rect = [x0, y0, x1, y1] in native texels)
        if hq_pieces and self.hqtex is not None:
            for (row, _semi, _entries, rmask) in spec["items"]:
                for pc in hq_pieces.get(row, []):
                    rx0, ry0, rx1, ry1 = pc["rect"]
                    ox0, oy0 = max(0, rx0 * sc), max(0, ry0 * sc)
                    ox1, oy1 = min(ow, rx1 * sc), min(oh, ry1 * sc)
                    ph, pw = oy1 - oy0, ox1 - ox0
                    if ph <= 0 or pw <= 0:
                        continue
                    pc_rgba = self.hqtex.load_rgba(pc["albedo"], ph, pw)
                    out_rgb[oy0:oy1, ox0:ox1] = pc_rgba[:, :, :3]
                    if amode == "MASK":
                        out_a[oy0:oy1, ox0:ox1] = pc_rgba[:, :, 3]
                    if "normal" in pc:
                        pn = self.hqtex.load_rgba(pc["normal"], ph, pw)[:, :, :3] * 2.0 - 1.0
                        pnl = np.sqrt(np.maximum((pn * pn).sum(axis=2, keepdims=True), 1e-8))
                        out_nor[oy0:oy1, ox0:ox1] = pn / pnl
                    if "orm" in pc:
                        out_orm[oy0:oy1, ox0:ox1] = self.hqtex.load_rgba(pc["orm"], ph, pw)[:, :, :3]
                    used_classes.append("hqtex_interior_piece")

        # Encode compact PNGs: full-res albedo (1024/2048), half-res normal + ORM (512) for fast loading & compact GLBs
        if amode == "MASK":
            rgba_u8 = np.empty((oh, ow, 4), dtype=np.uint8)
            rgba_u8[:, :, :3] = np.clip(out_rgb * 255.0 + 0.5, 0, 255).astype(np.uint8)
            rgba_u8[:, :, 3] = np.clip(out_a * 255.0 + 0.5, 0, 255).astype(np.uint8)
            albedo_png = encode_png(rgba_u8, compress_level=6)
        else:
            rgb_u8 = np.clip(out_rgb * 255.0 + 0.5, 0, 255).astype(np.uint8)
            albedo_png = encode_png(rgb_u8, compress_level=6)

        if oh >= 1024 and ow >= 1024:
            # 2x2 box downsample for compact 512x512 secondary PBR maps (renormalize normals!)
            nor_half = 0.25 * (
                out_nor[0::2, 0::2] + out_nor[0::2, 1::2] + out_nor[1::2, 0::2] + out_nor[1::2, 1::2]
            )
            nl = np.sqrt(np.maximum((nor_half * nor_half).sum(axis=2, keepdims=True), 1e-8))
            nor_half /= nl
            orm_half = 0.25 * (
                out_orm[0::2, 0::2] + out_orm[0::2, 1::2] + out_orm[1::2, 0::2] + out_orm[1::2, 1::2]
            )
        else:
            nor_half = out_nor
            orm_half = out_orm

        nor_u8 = np.clip((nor_half * 0.5 + 0.5) * 255.0 + 0.5, 0, 255).astype(np.uint8)
        normal_png = encode_png(nor_u8, compress_level=6)

        orm_u8 = np.clip(orm_half * 255.0 + 0.5, 0, 255).astype(np.uint8)
        orm_png = encode_png(orm_u8, compress_level=6)

        res = dict(
            albedo_png=albedo_png,
            normal_png=normal_png,
            orm_png=orm_png,
            alpha_mode=amode,
            classes=sorted(set(used_classes)),
            hqtex_rows=len(hq_matches) + len(hq_pieces),
        )
        if disk_base:
            pid = os.getpid()
            for ext, payload in ((".albedo.png", albedo_png), (".normal.png", normal_png), (".orm.png", orm_png)):
                dst = disk_base + ext
                tmp = f"{dst}.tmp.{pid}"
                with open(tmp, "wb") as f:
                    f.write(payload)
                os.replace(tmp, dst)
        self._layer_mem_cache[lkey] = res
        return res
