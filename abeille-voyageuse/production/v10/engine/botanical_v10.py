"""
botanical_v10.py — Progressive Botanical Awakening & Warm Honey-Gold Pollen Engine (V10)
for L'Abeille Voyageuse.

Fixes EVERY defect caught in V9 (ltx2_tired_awaken & world_v9 S06):
  - ZERO neon chartreuse/green dust -> strictly warm honey-gold pollen (#FFD95A / #FFF5B8).
  - ZERO top-edge stem clipping -> keeps the radiant pink flower framed comfortably.
  - ZERO Lili head clipping inside the flower bell.
  - True 4-stage progressive botanical renaissance:
      1. Warm color saturation recovery on petals & stem.
      2. Smooth upward stem straightening with subtle elastic overshoot.
      3. Progressive petal volume recovery / gentle radial unfolding.
      4. Living breeze sway throughout (never frozen).
"""
from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np

W, H = 1920, 1080
_GY, _GX = np.mgrid[0:H, 0:W].astype(np.float32)


def smoothstep(a: float, b: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - a) / max(1e-6, b - a)))
    return t * t * (3.0 - 2.0 * t)


def smootherstep(x: float) -> float:
    t = max(0.0, min(1.0, x))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def _color_warm_boost(img: np.ndarray, anchor_xy: tuple[float, float], radius_px: float, amount: float) -> np.ndarray:
    """Restore warm healthy sunlit rose tones on the reviving flower without blowing highlights."""
    if amount <= 0.005:
        return img
    cx, cy = anchor_xy
    d2 = ((_GX - cx) / max(60.0, radius_px)) ** 2 + ((_GY - cy) / max(60.0, radius_px)) ** 2
    mask = np.exp(-d2 * 0.9)[:, :, None] * float(amount)
    warm = np.clip(img * np.array([1.07, 1.02, 0.97], dtype=np.float32) + np.array([0.025, 0.012, 0.004], dtype=np.float32), 0.0, 1.0)
    return img * (1.0 - mask) + warm * mask


def _local_mesh_lift_and_inflate(
    img: np.ndarray,
    center_xy: tuple[float, float],
    lift_y_px: float = 0.0,
    sway_x_px: float = 0.0,
    inflate: float = 0.0,
    rx: float = 240.0,
    ry: float = 260.0,
) -> np.ndarray:
    """
    Smooth localized stem lift, gentle horizontal breeze sway, and subtle radial
    petal-volume inflation (`inflate > 0` makes petals open outward gracefully).
    """
    if abs(lift_y_px) < 0.05 and abs(sway_x_px) < 0.05 and abs(inflate) < 0.002:
        return img
    cx, cy = float(center_xy[0]), float(center_xy[1])
    x0, x1 = max(0, int(cx - rx * 1.7)), min(W, int(cx + rx * 1.7))
    y0, y1 = max(0, int(cy - ry * 1.5)), min(H, int(cy + ry * 1.9))
    roi = img[y0:y1, x0:x1]
    rh, rw = roi.shape[:2]
    ly, lx = np.mgrid[0:rh, 0:rw].astype(np.float32)
    dx = (lx + x0) - cx
    dy = (ly + y0) - cy
    ndx = dx / max(1.0, rx)
    ndy = dy / max(1.0, ry)
    w = np.exp(-(ndx * ndx * 0.95 + ndy * ndy * 0.72))

    # Upward stem lift (negative source offset shifts drawn pixels UP)
    disp_x = sway_x_px * w + dx * inflate * 0.22 * w
    disp_y = -lift_y_px * w + dy * inflate * 0.16 * w

    mx = np.clip(lx - disp_x, 0.0, rw - 1.0).astype(np.float32)
    my = np.clip(ly - disp_y, 0.0, rh - 1.0).astype(np.float32)
    out = img.copy()
    out[y0:y1, x0:x1] = cv2.remap(roi, mx, my, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
    return out


def animate_flower_renaissance_v10(
    tired_rgb: np.ndarray,
    awake_rgb: np.ndarray,
    u: float,
    t: float,
    stem_base_xy: tuple[float, float] = (650.0, 620.0),
) -> np.ndarray:
    """
    Smooth 4-stage progressive botanical awakening from drooping pink bell flower
    -> upright radiant blooming pink flower (`u` in [0, 1]).
    NO neon green dust, NO harsh highlight blow, NO top-edge stem clipping!
    """
    uc = max(0.0, min(1.0, float(u)))
    breeze = math.sin(t * 1.45) * 6.0

    # Stage 1: tired flower gently swells with warm life & lifts stem slightly
    lift_tired = 44.0 * smoothstep(0.0, 0.58, uc)
    inflate_tired = 0.22 * smoothstep(0.08, 0.62, uc)
    tired_anim = _local_mesh_lift_and_inflate(
        tired_rgb, (760.0, 420.0),
        lift_y_px=lift_tired, sway_x_px=breeze - 18.0 * smoothstep(0.0, 0.62, uc),
        inflate=inflate_tired, rx=235.0, ry=275.0,
    )
    tired_anim = _color_warm_boost(tired_anim, (760.0, 400.0), 260.0, 0.85 * smoothstep(0.0, 0.55, uc))

    # Stage 2: awakened flower unfolds smoothly downward->upward with subtle spring settle
    unfold_u = smoothstep(0.22, 0.90, uc)
    spring_over = math.exp(-max(0.0, uc - 0.52) * 5.8) * math.sin(max(0.0, uc - 0.52) * math.pi * 2.4)
    awake_anim = _local_mesh_lift_and_inflate(
        awake_rgb, (695.0, 325.0),
        lift_y_px=-34.0 * (1.0 - unfold_u) + 12.0 * spring_over * smoothstep(0.42, 0.72, uc),
        sway_x_px=breeze + 14.0 * (1.0 - unfold_u),
        inflate=-0.22 * (1.0 - smoothstep(0.22, 0.88, uc)),
        rx=285.0, ry=310.0,
    )

    if uc <= 0.14:
        return tired_anim

    # Soft bottom-to-top radial unfurling mask (stem base -> calyx -> petals)
    bx, by = stem_base_xy
    travel_y = by - 315.0 * smootherstep((uc - 0.14) / 0.86)
    dist = np.sqrt(((_GX - bx) / 315.0) ** 2 + ((_GY - travel_y) / 305.0) ** 2)
    wave_r = 0.05 + 1.55 * smootherstep((uc - 0.14) / 0.86)
    local_m = np.clip((wave_r - dist) / 0.45, 0.0, 1.0)
    # Match sky/grass warmth smoothly across the frame
    sky_m = smoothstep(0.25, 0.96, uc)
    blend_m = np.maximum(local_m, np.full_like(local_m, sky_m))[:, :, None]

    out = tired_anim * (1.0 - blend_m) + awake_anim * blend_m

    # Delicate warm honey-gold shimmer motes ONLY (zero green neon, zero blown white!)
    rim = np.exp(-((dist - wave_r) / 0.14) ** 2) * math.sin(max(0.0, min(1.0, (uc - 0.14) / 0.86)) * math.pi)
    glow = (rim * 0.16)[:, :, None]
    out = np.clip(out + glow * np.array([1.0, 0.84, 0.36], dtype=np.float32)[None, None, :], 0.0, 1.0)
    return out


def draw_warm_honey_pollen_arc_v10(
    canvas: np.ndarray,
    start_xy: tuple[float, float],
    target_xy: tuple[float, float],
    u: float,
    t: float,
    n_grains: int = 30,
) -> None:
    """Pure warm honey-gold drifting pollen arc (zero neon green tint!)."""
    if not (0.0 <= u <= 1.0):
        return
    sx, sy = float(start_xy[0]), float(start_xy[1])
    tx, ty = float(target_xy[0]), float(target_xy[1])
    fade = smoothstep(0.0, 0.14, u) * (1.0 - smoothstep(0.84, 1.0, u))
    if fade <= 0.01:
        return
    mx = (sx + tx) * 0.5
    my = min(sy, ty) - 56.0
    ov = canvas.copy()
    for i in range(n_grains):
        p = ((i / float(n_grains)) + u * 1.95) % 1.0
        px = (1 - p) ** 2 * sx + 2 * (1 - p) * p * mx + p ** 2 * tx
        py = (1 - p) ** 2 * sy + 2 * (1 - p) * p * my + p ** 2 * ty
        px += math.sin(t * 3.8 + i * 1.6) * (4.0 + 16.0 * p)
        py += math.cos(t * 3.1 + i * 2.1) * (3.0 + 9.0 * p)
        ix, iy = int(round(px)), int(round(py))
        if 4 <= ix < W - 4 and 4 <= iy < H - 4:
            rad = 2 + (i % 3)
            # Soft warm amber halo + bright honey-cream core
            cv2.circle(ov, (ix, iy), rad + 3, (1.0, 0.78, 0.24), -1, cv2.LINE_AA)
            cv2.circle(ov, (ix, iy), max(1, rad), (1.0, 0.94, 0.62), -1, cv2.LINE_AA)
    canvas[:] = np.clip(canvas * (1.0 - fade * 0.62) + ov * (fade * 0.62), 0.0, 1.0)
