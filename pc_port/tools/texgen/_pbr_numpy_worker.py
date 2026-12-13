#!/usr/bin/env python3
"""
_pbr_numpy_worker.py - Fast vectorized numpy worker invoked by pbr_derive.py
(runs under Blender's bundled Python 3.13 with numpy 2.x, zero extra packages).
"""

import json
import sys
import numpy as np


def box_blur_2d(arr, r, wrap=False):
    """Fast separable box blur of radius r using cumulative sums."""
    if r <= 0:
        return arr.copy()
    k = 2 * r + 1
    mode = "wrap" if wrap else "edge"
    # Horizontal
    p = np.pad(arr, ((0, 0), (r, r)), mode=mode)
    cs = np.cumsum(p, axis=1, dtype=np.float64)
    cs = np.pad(cs, ((0, 0), (1, 0)), mode="constant", constant_values=0.0)
    h = (cs[:, k:] - cs[:, :-k]) / k
    # Vertical
    p = np.pad(h, ((r, r), (0, 0)), mode=mode)
    cs = np.cumsum(p, axis=0, dtype=np.float64)
    cs = np.pad(cs, ((1, 0), (0, 0)), mode="constant", constant_values=0.0)
    out = (cs[k:, :] - cs[:-k, :]) / k
    return out.astype(np.float32)


def scharr_grad(h, step=1, wrap=False):
    """Scharr gradient at given pixel stride."""
    if wrap:
        def shift(a, dy, dx):
            return np.roll(np.roll(a, -dy, axis=0), -dx, axis=1)
    else:
        H, W = h.shape
        def shift(a, dy, dx):
            ys = np.clip(np.arange(H) + dy, 0, H - 1)
            xs = np.clip(np.arange(W) + dx, 0, W - 1)
            return a[np.ix_(ys, xs)]

    tl = shift(h, -step, -step)
    tc = shift(h, -step, 0)
    tr = shift(h, -step, step)
    ml = shift(h, 0, -step)
    mr = shift(h, 0, step)
    bl = shift(h, step, -step)
    bc = shift(h, step, 0)
    br = shift(h, step, step)

    gx = (3.0 * (tr - tl) + 10.0 * (mr - ml) + 3.0 * (br - bl)) / (32.0 * step)
    gy = (3.0 * (bl - tl) + 10.0 * (bc - tc) + 3.0 * (br - tr)) / (32.0 * step)
    return gx.astype(np.float32), gy.astype(np.float32)


def make_seamless_offset(rgb, margin_frac=0.22):
    """Make an image mathematically seamless via half-offset smooth cosine blend
    plus gentle low-frequency brightness flattening to remove tile-edge lighting gradients."""
    H, W, _ = rgb.shape
    # Remove very-low-frequency brightness drift across the patch so opposite edges match in tone
    luma = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]
    low = box_blur_2d(luma, max(8, min(H, W) // 6), wrap=False)
    mean_l = float(np.mean(luma))
    gain = np.clip(mean_l / np.maximum(8.0, low), 0.78, 1.28)
    # Apply 65% of the low-freq flattening so natural variation stays while edge drift disappears
    rgb_eq = np.clip(rgb * (0.35 + 0.65 * gain[..., None]), 0.0, 255.0).astype(np.float32)

    shifted = np.roll(np.roll(rgb_eq, H // 2, axis=0), W // 2, axis=1)
    y = np.linspace(-1.0, 1.0, H, dtype=np.float32)[:, None]
    x = np.linspace(-1.0, 1.0, W, dtype=np.float32)[None, :]
    dx = 1.0 - np.abs(x)
    dy = 1.0 - np.abs(y)
    d = np.minimum(dx, dy)
    lo = 0.02
    hi = lo + margin_frac * 2.4
    t = np.clip((d - lo) / max(1e-5, (hi - lo)), 0.0, 1.0)
    w = 0.5 - 0.5 * np.cos(np.pi * t)
    out = rgb_eq * w[..., None] + shifted * (1.0 - w[..., None])
    return np.clip(out, 0.0, 255.0).astype(np.float32)


MATERIAL_PARAMS = {
    "asphalt":  dict(bump=2.5, r_min=0.72, r_max=0.96, ao_str=0.55),
    "concrete": dict(bump=2.2, r_min=0.70, r_max=0.95, ao_str=0.52),
    "brick":    dict(bump=3.2, r_min=0.74, r_max=0.96, ao_str=0.65),
    "plaster":  dict(bump=2.0, r_min=0.72, r_max=0.95, ao_str=0.48),
    "wood":     dict(bump=2.7, r_min=0.65, r_max=0.92, ao_str=0.58),
    "grass":    dict(bump=2.8, r_min=0.78, r_max=0.98, ao_str=0.60),
    "metal":    dict(bump=2.4, r_min=0.38, r_max=0.88, ao_str=0.52),
    "signs":    dict(bump=1.5, r_min=0.35, r_max=0.82, ao_str=0.42),
    "glass":    dict(bump=1.0, r_min=0.18, r_max=0.72, ao_str=0.35),
    "vehicle":  dict(bump=1.6, r_min=0.30, r_max=0.85, ao_str=0.45),
}


def process(cfg_path):
    with open(cfg_path, "r") as f:
        cfg = json.load(f)

    W, H = cfg["width"], cfg["height"]
    mat_class = cfg["material_class"]
    seamless = bool(cfg["seamless"])
    has_alpha = bool(cfg["has_alpha"])
    calibrate = bool(cfg.get("calibrate_luminance", True))
    params = MATERIAL_PARAMS.get(mat_class, MATERIAL_PARAMS["concrete"])

    ai_rgb = np.fromfile(cfg["ai_rgb_raw"], dtype=np.uint8).reshape(H, W, 3).astype(np.float32)
    orig_rgba = np.fromfile(cfg["orig_rgba_raw"], dtype=np.uint8).reshape(H, W, 4).astype(np.float32)

    orig_alpha = orig_rgba[..., 3]
    opaque_mask = orig_alpha >= 128.0 if has_alpha else np.ones((H, W), dtype=bool)

    # 1. Seamless wrap-around blend if requested (for tileable surfaces)
    if seamless:
        ai_rgb = make_seamless_offset(ai_rgb, margin_frac=0.14)

    # 2. Gentle luminance & color balance calibration against original PS1 texture
    # Keeps game lighting accurate (no blown highlights or crushed blacks).
    orig_luma_map = 0.2126 * orig_rgba[..., 0] + 0.7152 * orig_rgba[..., 1] + 0.0722 * orig_rgba[..., 2]
    ai_luma_map = 0.2126 * ai_rgb[..., 0] + 0.7152 * ai_rgb[..., 1] + 0.0722 * ai_rgb[..., 2]

    orig_mean_luma = float(np.mean(orig_luma_map[opaque_mask])) if np.any(opaque_mask) else 128.0
    ai_mean_luma_before = float(np.mean(ai_luma_map[opaque_mask])) if np.any(opaque_mask) else 128.0

    if calibrate and np.any(opaque_mask) and ai_mean_luma_before > 1.0:
        # Target mean luminance: move 75% toward original mean luminance
        target_luma = ai_mean_luma_before * 0.25 + orig_mean_luma * 0.75
        luma_gain = np.clip(target_luma / ai_mean_luma_before, 0.55, 1.55)
        # Gentle per-channel tint alignment (30% toward original channel ratios)
        orig_ch = np.array([np.mean(orig_rgba[..., c][opaque_mask]) for c in range(3)], dtype=np.float32)
        ai_ch = np.array([np.mean(ai_rgb[..., c][opaque_mask]) for c in range(3)], dtype=np.float32)
        orig_norm = orig_ch / max(1.0, orig_mean_luma)
        ai_norm = ai_ch / max(1.0, ai_mean_luma_before)
        ch_ratio = np.clip(orig_norm / np.maximum(0.15, ai_norm), 0.75, 1.35)
        ch_gain = 1.0 * 0.70 + ch_ratio * 0.30
        ai_rgb = np.clip(ai_rgb * luma_gain * ch_gain[None, None, :], 0.0, 255.0)

    ai_luma_after = 0.2126 * ai_rgb[..., 0] + 0.7152 * ai_rgb[..., 1] + 0.0722 * ai_rgb[..., 2]
    ai_mean_luma_after = float(np.mean(ai_luma_after[opaque_mask])) if np.any(opaque_mask) else 128.0

    # 3. Alpha cutout preservation + edge RGB bleed for clean mipmaps
    if has_alpha:
        # Smoothly tighten alpha around 128 for crisp cutout matching hires_override.c
        alpha_out = np.clip((orig_alpha - 110.0) * (255.0 / 36.0), 0.0, 255.0).astype(np.uint8)
        # Bleed opaque RGB into transparent pixels to prevent black fringe on mipmaps
        bleed = ai_rgb.copy()
        valid = alpha_out >= 128
        for _ in range(4):
            if np.all(valid):
                break
            nb_sum = np.zeros_like(bleed)
            nb_cnt = np.zeros((H, W), dtype=np.float32)
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                sv = np.roll(np.roll(valid, dy, axis=0), dx, axis=1)
                sr = np.roll(np.roll(bleed, dy, axis=0), dx, axis=1)
                nb_sum += sr * sv[..., None]
                nb_cnt += sv.astype(np.float32)
            fill = (~valid) & (nb_cnt > 0)
            bleed[fill] = nb_sum[fill] / nb_cnt[fill, None]
            valid = valid | fill
        albedo_rgba = np.dstack([np.clip(bleed, 0, 255).astype(np.uint8), alpha_out])
    else:
        albedo_rgba = np.dstack([
            np.clip(ai_rgb, 0, 255).astype(np.uint8),
            np.full((H, W), 255, dtype=np.uint8),
        ])

    # 4. Multi-scale height proxy from calibrated albedo luminance
    luma_01 = (ai_luma_after / 255.0).astype(np.float32)
    b1 = box_blur_2d(luma_01, 2, wrap=seamless)
    b2 = box_blur_2d(luma_01, 8, wrap=seamless)
    b3 = box_blur_2d(luma_01, 24, wrap=seamless)

    # Height emphasizes fine grain + medium relief + subtle macro elevation
    height = np.clip(0.35 * luma_01 + 0.35 * b1 + 0.20 * (luma_01 - b2 + 0.5) + 0.10 * b3, 0.0, 1.0)

    # 5. Multi-scale Tangent-Space Normal Map (OpenGL +Y up: X right, Y up, Z out)
    gx1, gy1 = scharr_grad(luma_01, step=1, wrap=seamless)
    gx2, gy2 = scharr_grad(b1, step=3, wrap=seamless)
    gx3, gy3 = scharr_grad(b2, step=8, wrap=seamless)

    bump = params["bump"] * (W / 1024.0)
    nx = -(0.50 * gx1 + 0.35 * gx2 + 0.15 * gx3) * bump * 8.0
    # In image coords +y goes DOWN; OpenGL tangent-space +G goes UP, so dy_up = -dy_img -> normal.y = +gy
    ny = +(0.50 * gy1 + 0.35 * gy2 + 0.15 * gy3) * bump * 8.0
    nz = np.ones_like(nx, dtype=np.float32)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    nx *= inv_len
    ny *= inv_len
    nz *= inv_len

    normal_rgb = np.dstack([
        np.clip((nx * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8),
        np.clip((ny * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8),
        np.clip((nz * 0.5 + 0.5) * 255.0, 128, 255).astype(np.uint8),
    ])

    # 6. Material-calibrated Roughness Map
    # High local texture variance -> rougher; smoother dark damp patches or cleaner glass -> smoother
    local_var = np.sqrt(np.maximum(0.0, box_blur_2d((luma_01 - b1) ** 2, 4, wrap=seamless)))
    var_norm = np.clip(local_var / (np.percentile(local_var, 95) + 1e-5), 0.0, 1.0)
    # Combine luminance & micro-roughness variation
    if mat_class in ("glass", "metal", "vehicle", "signs"):
        # Darker grime/rust or high-variance patches are rougher; cleaner mid/bright surfaces smoother
        rough_t = np.clip(0.55 * var_norm + 0.45 * (1.0 - np.clip(b2 * 1.4, 0.0, 1.0)), 0.0, 1.0)
    else:
        # Porous masonry/asphalt/wood/grass: high micro-grain & dry lighter areas rougher; damp dark stains slightly lower
        rough_t = np.clip(0.50 * var_norm + 0.50 * np.clip(luma_01 * 1.25, 0.0, 1.0), 0.0, 1.0)

    rough_val = params["r_min"] + (params["r_max"] - params["r_min"]) * rough_t
    roughness_l = np.clip(rough_val * 255.0, 0, 255).astype(np.uint8)

    # 7. Multi-scale Cavity Ambient Occlusion Map
    cav1 = np.maximum(0.0, b1 - luma_01)
    cav2 = np.maximum(0.0, b2 - b1)
    cav3 = np.maximum(0.0, b3 - b2)
    cavity = 0.40 * cav1 + 0.35 * cav2 + 0.25 * cav3
    c_scale = max(0.05, float(np.percentile(cavity, 98)))
    ao_val = 1.0 - params["ao_str"] * np.clip(cavity / c_scale, 0.0, 1.0)
    ao_l = np.clip(ao_val * 255.0, 70, 255).astype(np.uint8)

    # 8. QA metrics: structural correlation (64x64) + seamless border continuity
    step_y = max(1, H // 64)
    step_x = max(1, W // 64)
    o64 = orig_luma_map[::step_y, ::step_x].flatten()
    a64 = ai_luma_after[::step_y, ::step_x].flatten()
    if np.std(o64) > 1e-4 and np.std(a64) > 1e-4:
        corr = float(np.corrcoef(o64, a64)[0, 1])
    else:
        corr = 1.0

    edge_h = float(np.mean(np.abs(albedo_rgba[:, 0, :3].astype(np.float32) - albedo_rgba[:, -1, :3].astype(np.float32))))
    edge_v = float(np.mean(np.abs(albedo_rgba[0, :, :3].astype(np.float32) - albedo_rgba[-1, :, :3].astype(np.float32))))

    albedo_rgba.tofile(cfg["out_albedo_raw"])
    normal_rgb.tofile(cfg["out_normal_raw"])
    roughness_l.tofile(cfg["out_roughness_raw"])
    ao_l.tofile(cfg["out_ao_raw"])

    metrics = {
        "orig_mean_luma": round(orig_mean_luma, 2),
        "ai_mean_luma_before": round(ai_mean_luma_before, 2),
        "ai_mean_luma_after": round(ai_mean_luma_after, 2),
        "layout_correlation_64": round(corr, 4),
        "edge_delta_h": round(edge_h, 2),
        "edge_delta_v": round(edge_v, 2),
    }
    with open(cfg["out_metrics_json"], "w") as f:
        json.dump(metrics, f, indent=2)


if __name__ == "__main__":
    process(sys.argv[1])
