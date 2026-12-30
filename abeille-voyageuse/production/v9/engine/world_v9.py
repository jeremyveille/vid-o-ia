"""
world_v9.py — Multi-Plane 2.5D Depth World, Kinetic Camera & Botanical Physics Engine (V9)
for L'Abeille Voyageuse.

Key cinematic upgrades over V8:
  - True multi-plane depth parallax camera (far sky, mid hills/meadow, hero plane,
    and sharp/bokeh foreground plants sweeping across frame at 1.4x–2.6x speed).
  - First-person POV kinetic dive generator between painted poppy blooms for Shot S02.
  - Enhanced elastic hero petal bending (~22 px dip + stem sway + rebound ripple).
  - Local wing-downwash pollen/petal vortex bursts on landing flare & takeoff clap.
  - Organic tired-flower awakening: stem-lift mesh bend + golden energy shimmer wave
    + elastic bloom rise (NO abrupt flat crossfade pop!).
  - Rich animated riverside water reflections & swaying tall reed foreground curtains.
  - Zero artificial radial white streaks; subtle film halation, atmospheric depth haze,
    and fine organic 35mm grain.
"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
V9_DIR = HERE.parent
PROD_DIR = V9_DIR.parent
V8_DIR = PROD_DIR / "v8"
V7_DIR = PROD_DIR / "v7"

for _p in (V8_DIR / "rig", V8_DIR / "motion", V7_DIR):
    if _p.exists() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from living_world_v7 import (  # noqa: E402
    W,
    H,
    FPS,
    SoftCloud,
    alpha_over_rgba,
    apply_cinema_grade,
    crop_1080p,
    detect_river_mask,
    draw_soft_clouds,
    draw_subtle_petals_and_pollen,
    draw_swallows,
    load_depth_map,
    load_rgb_1080p,
    make_soft_bokeh_plate,
    smootherstep,
    smoothstep,
)

_GY, _GX = np.mgrid[0:H, 0:W].astype(np.float32)
_NX = (_GX / float(W)) * 2.0 - 1.0
_NY = (_GY / float(H)) * 2.0 - 1.0
PHI = (1.0 + math.sqrt(5.0)) * 0.5


# ---------------------------------------------------------------------------
# Multi-Plane Depth Camera & Rolling Meadow Wind
# ---------------------------------------------------------------------------

def render_multiplane_camera_v9(
    bg_rgb: np.ndarray,
    depth_map: np.ndarray,
    t: float,
    cam_x: float = 0.0,
    cam_y: float = 0.0,
    zoom: float = 1.05,
    roll_deg: float = 0.0,
    wind_amp_px: float = 3.2,
    sky_cutoff_y: float = 0.34,
    parallax_strength: float = 1.35,
    breath_amp: float = 0.0,
    dof_sigma: float = 0.0,
) -> np.ndarray:
    """
    True depth-weighted multi-plane camera remap with subtle wind gusts,
    optional camera roll, optional rack-focus DOF blur, and organic breathing drift.
    """
    if breath_amp > 0.0:
        cam_x += breath_amp * 8.0 * math.sin(t * 0.92 + 0.4)
        cam_y += breath_amp * 5.0 * math.sin(t * 0.67 * PHI)
        zoom += breath_amp * 0.004 * math.sin(t * 0.53)

    d = np.clip(depth_map, 0.0, 1.0)
    # Nonlinear parallax curve gives much stronger near/far separation than V8
    p_factor = 0.10 + parallax_strength * (d ** 1.35)

    # Organic wind waves strongest in foliage/grass below sky_cutoff_y
    foliage_mask = np.clip((_GY / float(H) - sky_cutoff_y) / max(0.08, 1.0 - sky_cutoff_y), 0.0, 1.0)
    foliage_mask = foliage_mask * foliage_mask * (0.35 + 0.65 * d)
    gust = 0.72 + 0.28 * math.sin(t * 0.85 + 0.6 * math.sin(t * 0.37))
    wx = wind_amp_px * gust * foliage_mask * (
        np.sin(_GX * 0.0055 + _GY * 0.008 - t * 2.15)
        + 0.45 * np.sin(_GX * 0.013 - _GY * 0.004 - t * 3.40 + 1.2)
    )
    wy = (wind_amp_px * 0.32) * gust * foliage_mask * np.cos(_GX * 0.007 + _GY * 0.006 - t * 1.85)

    # Center-relative camera transform with per-pixel depth zoom boost
    local_zoom = zoom + (zoom - 1.0) * (d - 0.35) * 0.55
    local_zoom = np.maximum(1.005, local_zoom)

    cx0 = _GX - W * 0.5
    cy0 = _GY - H * 0.5
    if abs(roll_deg) > 0.02:
        rr = math.radians(roll_deg)
        cr, sr = math.cos(rr), math.sin(rr)
        rx = cx0 * cr - cy0 * sr
        ry = cx0 * sr + cy0 * cr
    else:
        rx, ry = cx0, cy0

    src_x = rx / local_zoom + W * 0.5 - cam_x * p_factor - wx
    src_y = ry / local_zoom + H * 0.5 - cam_y * (0.14 + parallax_strength * 0.65 * d) - wy

    # Clamp inside bounds smoothly to avoid stretched borders or black corners
    src_x = np.clip(src_x, 1.0, W - 2.0).astype(np.float32)
    src_y = np.clip(src_y, 1.0, H - 2.0).astype(np.float32)

    out = cv2.remap(bg_rgb, src_x, src_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
    if dof_sigma >= 0.6:
        out = cv2.GaussianBlur(out, (0, 0), float(dof_sigma))
    return out


def add_directional_sun_haze_v9(
    canvas: np.ndarray,
    sun_xy_norm: tuple[float, float],
    color: tuple[float, float, float] = (1.0, 0.92, 0.72),
    strength: float = 0.08,
    radius_norm: float = 0.75,
) -> None:
    """Soft golden atmospheric sunlight glow without harsh radial streaks."""
    sx, sy = sun_xy_norm[0] * W, sun_xy_norm[1] * H
    rx, ry = max(120.0, radius_norm * W), max(90.0, radius_norm * H)
    d2 = ((_GX - sx) / rx) ** 2 + ((_GY - sy) / ry) ** 2
    glow = (np.exp(-d2 * 1.45) * float(strength))[:, :, None]
    col = np.array(color, dtype=np.float32)[None, None, :]
    canvas[:] = np.clip(canvas + glow * col * (1.0 - canvas * 0.35), 0.0, 1.0)


def add_atmospheric_depth_veil_v9(
    canvas: np.ndarray,
    depth_map: np.ndarray,
    color: tuple[float, float, float] = (0.98, 0.93, 0.80),
    strength: float = 0.14,
) -> None:
    """Subtle Miyazaki aerial perspective haze separating far hills from hero subject."""
    far_w = np.clip((0.55 - depth_map) / 0.55, 0.0, 1.0)
    far_w = (far_w ** 1.6) * float(strength)
    c = np.array(color, dtype=np.float32)[None, None, :]
    canvas[:] = np.clip(canvas * (1.0 - far_w[:, :, None]) + c * far_w[:, :, None], 0.0, 1.0)


# ---------------------------------------------------------------------------
# Painterly Botanical Foreground Extraction (Real Painted Plants!)
# ---------------------------------------------------------------------------

def extract_red_poppy_sprite_v9(
    bg_rgb: np.ndarray,
    box_norm: tuple[float, float, float, float],
    dof_blur: float = 0.0,
    edge_feather_px: int = 8,
    include_stems: bool = False,
) -> np.ndarray:
    """Extract a genuine painted poppy cluster (+ optional green stem/leaves) with clean feathered alpha."""
    ih, iw = bg_rgb.shape[:2]
    x0 = max(0, int(round(box_norm[0] * iw)))
    y0 = max(0, int(round(box_norm[1] * ih)))
    x1 = min(iw, int(round(box_norm[2] * iw)))
    y1 = min(ih, int(round(box_norm[3] * ih)))
    crop = bg_rgb[y0:y1, x0:x1].copy()
    ch, cw = crop.shape[:2]

    r, g, b = crop[:, :, 0], crop[:, :, 1], crop[:, :, 2]
    # Clean red/orange poppy bloom mask only (no messy green stem halos over other faces!)
    red_score = np.clip((r - np.maximum(g, b) * 0.96 - 0.14) * 5.6, 0.0, 1.0)
    near_red = cv2.dilate((red_score > 0.30).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 19)))
    dark_center = np.clip((0.30 - (r + g + b) / 3.0) * 4.5, 0.0, 1.0) * near_red.astype(np.float32)

    alpha = np.maximum(red_score, dark_center * 0.95)
    if include_stems:
        yy = np.linspace(0.0, 1.0, ch, dtype=np.float32)[:, None]
        green_score = np.clip((g - np.maximum(r * 0.90, b * 1.05) - 0.03) * 5.0, 0.0, 1.0)
        green_mask = green_score * np.clip((yy - 0.35) * 2.4, 0.0, 1.0)
        alpha = np.maximum(alpha, green_mask * 0.92)

    # Remove tiny noise speckles & fill small holes
    au8 = (alpha > 0.22).astype(np.uint8) * 255
    au8 = cv2.morphologyEx(au8, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    au8 = cv2.morphologyEx(au8, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    alpha = cv2.GaussianBlur(au8.astype(np.float32) / 255.0, (0, 0), max(1.0, edge_feather_px * 0.45))

    # Soft elliptical crop-border fade so extracted box never shows a flat cut line
    xx = np.linspace(-1.0, 1.0, cw, dtype=np.float32)[None, :]
    yy = np.linspace(-1.0, 1.0, ch, dtype=np.float32)[:, None]
    border_fade = np.clip(1.0 - np.maximum(np.abs(xx) - 0.80, 0.0) / 0.20, 0.0, 1.0)
    border_fade = border_fade * np.clip(1.0 - np.maximum(np.abs(yy) - 0.82, 0.0) / 0.18, 0.0, 1.0)
    alpha *= border_fade

    rgba = np.dstack([crop, np.clip(alpha, 0.0, 1.0)]).astype(np.float32)
    if dof_blur >= 0.6:
        rgba = cv2.GaussianBlur(rgba, (0, 0), float(dof_blur))
    return rgba


def extract_reed_grass_sprite_v9(
    bg_rgb: np.ndarray,
    box_norm: tuple[float, float, float, float],
    dof_blur: float = 0.0,
) -> np.ndarray:
    """Extract painted tall reeds/grass blades (green/golden silhouettes against blue sky/water)."""
    ih, iw = bg_rgb.shape[:2]
    x0 = max(0, int(round(box_norm[0] * iw)))
    y0 = max(0, int(round(box_norm[1] * ih)))
    x1 = min(iw, int(round(box_norm[2] * iw)))
    y1 = min(ih, int(round(box_norm[3] * ih)))
    crop = bg_rgb[y0:y1, x0:x1].copy()
    ch, cw = crop.shape[:2]

    r, g, b = crop[:, :, 0], crop[:, :, 1], crop[:, :, 2]
    # Keep lush green/yellow grass/reeds, reject bright pale blue/cream sky
    green_adv = (g - b * 0.96) + 0.35 * (r - b)
    alpha = np.clip((green_adv - 0.06) * 5.2, 0.0, 1.0)
    alpha = cv2.GaussianBlur(alpha, (0, 0), 1.4)

    xx = np.linspace(-1.0, 1.0, cw, dtype=np.float32)[None, :]
    yy = np.linspace(0.0, 1.0, ch, dtype=np.float32)[:, None]
    fade = np.clip(1.0 - np.maximum(np.abs(xx) - 0.72, 0.0) / 0.28, 0.0, 1.0)
    fade = fade * np.clip(yy / 0.14, 0.0, 1.0)
    alpha *= fade

    rgba = np.dstack([crop, np.clip(alpha, 0.0, 1.0)]).astype(np.float32)
    if dof_blur >= 0.6:
        rgba = cv2.GaussianBlur(rgba, (0, 0), float(dof_blur))
    return rgba


# ---------------------------------------------------------------------------
# First-Person POV Poppy Dive Shot Generator (True Kinetic Speed!)
# ---------------------------------------------------------------------------

def render_pov_poppy_dive_v9(
    bg_meadow: np.ndarray,
    depth_meadow: np.ndarray,
    poppy_sprites: list[np.ndarray],
    t: float,
    u: float,
    hero_target_xy_norm: tuple[float, float] = (0.50, 0.56),
) -> np.ndarray:
    """
    True first-person flying dive (POV) plunging low between towering painted red poppies.
    Background rushes forward with perspective acceleration + radial micro-drift;
    extracted painted poppies whip past left and right edges at exponential depth speed.
    """
    ue = smootherstep(u)
    # Accelerating zoom + gentle swoop banking roll
    zoom = 1.06 + 0.68 * (ue ** 1.18)
    bank_roll = 5.5 * math.sin(u * math.pi * 1.45 - 0.35)
    cam_y = 65.0 - 155.0 * ue + 24.0 * math.sin(u * math.pi * 2.0)
    cam_x = -38.0 * math.sin(u * math.pi * 1.3)

    frame = render_multiplane_camera_v9(
        bg_meadow, depth_meadow, t,
        cam_x=cam_x, cam_y=cam_y, zoom=zoom, roll_deg=bank_roll,
        wind_amp_px=6.5, sky_cutoff_y=0.30, parallax_strength=1.55,
    )

    # Subtle golden light bloom near target horizon
    add_directional_sun_haze_v9(frame, (hero_target_xy_norm[0], 0.24), (1.0, 0.90, 0.64), 0.10, 0.72)

    # Passing painted poppies whipping past BOTH edges in perspective!
    # Each entry: (sprite_idx, start_u, duration_u, side, y_base, max_w)
    corridor = [
        (0, -0.05, 0.48, -1.0, 0.68, 920.0),
        (1,  0.04, 0.52,  1.0, 0.66, 980.0),
        (2,  0.22, 0.46, -1.0, 0.72, 1080.0),
        (0,  0.34, 0.48,  1.0, 0.70, 1040.0),
        (1,  0.50, 0.46, -1.0, 0.64, 1140.0),
        (2,  0.58, 0.48,  1.0, 0.68, 1160.0),
    ]
    for sp_i, u0, ud, side, yb, mw in corridor:
        p = (u - u0) / ud
        if 0.0 <= p <= 1.0:
            # Perspective expansion: slow in distance, explodes past edge at p->1
            zp = p ** 1.85
            cx = W * 0.5 + side * (170.0 + 1060.0 * zp) - cam_x * (0.6 + 1.2 * zp)
            cy = H * (yb - 0.12 * (1.0 - zp) + 0.32 * zp)
            tw = 160.0 + (mw - 160.0) * zp
            # Soft depth blur grows only right before rushing off-screen
            op = smoothstep(0.0, 0.16, p) * (1.0 - smoothstep(0.84, 1.0, p))
            sp = poppy_sprites[sp_i % len(poppy_sprites)]
            # Apply gentle bank tilt to passing flowers
            ang = side * (6.0 * zp) + bank_roll * 0.5
            alpha_over_rgba(frame, sp, cx, cy, tw, angle_deg=ang, opacity=op * 0.94)

    # Radial high-speed pollen streaks rushing past lens!
    rng = np.random.default_rng(902)
    h_ov = frame.copy()
    for i in range(28):
        ang = float(rng.uniform(0.0, math.tau))
        phase0 = float(rng.uniform(0.0, 1.0))
        rp = (phase0 + u * 2.4) % 1.0
        r0 = 0.08 + 0.95 * (rp ** 1.8)
        r1 = r0 + 0.08 * (0.3 + rp)
        x0 = int(round(W * hero_target_xy_norm[0] + math.cos(ang) * r0 * W * 0.55))
        y0 = int(round(H * hero_target_xy_norm[1] + math.sin(ang) * r0 * H * 0.55))
        x1 = int(round(W * hero_target_xy_norm[0] + math.cos(ang) * r1 * W * 0.55))
        y1 = int(round(H * hero_target_xy_norm[1] + math.sin(ang) * r1 * H * 0.55))
        if 0 <= x0 < W and 0 <= y0 < H:
            cv2.line(h_ov, (x0, y0), (x1, y1), (1.0, 0.90, 0.55), 2, cv2.LINE_AA)
    frame[:] = np.clip(frame * 0.80 + h_ov * 0.20, 0.0, 1.0)
    return frame


# ---------------------------------------------------------------------------
# Enhanced Elastic Hero Petal Bend & Wing Downwash Burst
# ---------------------------------------------------------------------------

def apply_hero_petal_bend_v9(
    img: np.ndarray,
    lip_xy: tuple[float, float],
    dip_px: float = 0.0,
    sway_px: float = 0.0,
    radius_x: float = 250.0,
    radius_y: float = 135.0,
) -> np.ndarray:
    """Localized organic elastic depression + stem sway on a hand-painted poppy cup."""
    if abs(dip_px) < 0.08 and abs(sway_px) < 0.08:
        return img
    cx, cy = float(lip_xy[0]), float(lip_xy[1])
    x0 = max(0, int(cx - radius_x * 1.65))
    x1 = min(W, int(cx + radius_x * 1.65))
    y0 = max(0, int(cy - radius_y * 1.80))
    y1 = min(H, int(cy + radius_y * 2.80))
    if x1 <= x0 + 8 or y1 <= y0 + 8:
        return img

    roi = img[y0:y1, x0:x1]
    rh, rw = roi.shape[:2]
    ly, lx = np.mgrid[0:rh, 0:rw].astype(np.float32)
    gx = lx + x0
    gy = ly + y0

    dx = (gx - cx) / max(1.0, radius_x)
    dy = (gy - cy) / max(1.0, radius_y)
    # Wider lobe underneath the flower lip so the stem flexes harmoniously with the cup
    w_cup = np.exp(-(dx * dx * 0.85 + dy * dy * 0.72))
    stem_follow = np.clip((gy - cy) / max(1.0, radius_y * 2.2), 0.0, 1.0)
    w_stem = np.exp(-(dx * dx * 1.5)) * stem_follow * (1.0 - stem_follow * 0.45)

    disp_y = dip_px * (w_cup + 0.35 * w_stem)
    disp_x = sway_px * (w_cup + 0.55 * w_stem)

    mx = np.clip(lx - disp_x, 0.0, rw - 1.0).astype(np.float32)
    my = np.clip(ly - disp_y, 0.0, rh - 1.0).astype(np.float32)
    out = img.copy()
    out[y0:y1, x0:x1] = cv2.remap(roi, mx, my, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
    return out


def draw_downwash_burst_v9(
    canvas: np.ndarray,
    origin_xy: tuple[float, float],
    burst_u: float,
    t: float,
    kind: str = "pollen_and_petals",
    seed: int = 911,
    n_particles: int = 24,
) -> None:
    """
    Physical wing-downwash vortex puff disturbing pollen grains & tiny crimson petals
    outward & slightly upward during braking flare, touchdown, or takeoff wing clap.
    `burst_u` in [0, 1].
    """
    if not (0.0 <= burst_u <= 1.0):
        return
    rng = np.random.default_rng(seed)
    ox, oy = float(origin_xy[0]), float(origin_xy[1])
    fade = smoothstep(0.0, 0.12, burst_u) * (1.0 - smoothstep(0.58, 1.0, burst_u))
    if fade <= 0.01:
        return
    ov = canvas.copy()
    for i in range(n_particles):
        is_petal = (kind == "pollen_and_petals") and (i % 5 == 0)
        side = -1.0 if (i % 2 == 0) else 1.0
        ang = side * float(rng.uniform(0.12, 1.25)) + float(rng.uniform(-0.18, 0.18))
        spd = float(rng.uniform(85.0, 245.0))
        arc_drag = 1.0 - math.exp(-burst_u * 3.4)
        px = int(round(ox + side * abs(math.cos(ang * 0.5)) * spd * arc_drag + float(rng.uniform(-14.0, 14.0))))
        lift_y = -float(rng.uniform(15.0, 95.0)) * arc_drag + 48.0 * (burst_u ** 1.8)
        py = int(round(oy + lift_y + math.sin(t * 6.0 + i) * 6.0 * burst_u))
        if 4 <= px < W - 4 and 4 <= py < H - 4:
            if is_petal:
                sz = int(rng.integers(5, 10))
                cv2.ellipse(ov, (px, py), (sz, max(3, sz // 2)), float(rng.uniform(0, 180) + burst_u * 140), 0, 360, (0.94, 0.24, 0.18), -1, cv2.LINE_AA)
            else:
                rad = int(rng.integers(2, 5))
                cv2.circle(ov, (px, py), rad, (1.0, 0.90, 0.42), -1, cv2.LINE_AA)
                cv2.circle(ov, (px, py), rad + 3, (1.0, 0.85, 0.34), 1, cv2.LINE_AA)
    canvas[:] = np.clip(canvas * (1.0 - fade * 0.72) + ov * (fade * 0.72), 0.0, 1.0)


# ---------------------------------------------------------------------------
# Riverside Water Ripples & Organic Tired-Flower Awakening (NO Pop Crossfade!)
# ---------------------------------------------------------------------------

def detect_riverside_water_mask_v9(bg_rgb: np.ndarray) -> np.ndarray:
    """Detect cool blue/lavender reflective river water in `bg_s15_fleur_rose_*`."""
    r, g, b = bg_rgb[:, :, 0], bg_rgb[:, :, 1], bg_rgb[:, :, 2]
    # Lower half, blue stronger than green/red or high cool luminance
    lower = np.clip((_GY / float(H) - 0.56) / 0.10, 0.0, 1.0)
    cool = np.clip((b - r * 0.96 - 0.03) * 4.5, 0.0, 1.0)
    right_side = np.clip((_GX / float(W) - 0.34) / 0.14, 0.0, 1.0)
    m = lower * cool * right_side
    return cv2.GaussianBlur(m.astype(np.float32), (0, 0), 5.0)


def add_riverside_water_shimmer_v9(canvas: np.ndarray, water_mask: np.ndarray, t: float) -> None:
    """Animate gentle Ghibli flowing ripples & sunlit water glints."""
    if water_mask is None:
        return
    # Horizontal wave sparkle bands drifting slowly downstream
    wave1 = 0.5 + 0.5 * np.sin(_GY * 0.24 - _GX * 0.015 + t * 2.9 + 1.4 * np.sin(_GX * 0.02 + t * 1.1))
    wave2 = 0.5 + 0.5 * np.sin(_GY * 0.42 + _GX * 0.022 - t * 3.7 + 0.8 * np.cos(_GX * 0.03 - t * 1.5))
    sparkle = np.clip((wave1 * wave2 - 0.62) / 0.38, 0.0, 1.0) ** 2.0
    ripple_tint = (sparkle * water_mask * 0.34)[:, :, None]
    col = np.array([1.0, 0.97, 0.86], dtype=np.float32)[None, None, :]
    canvas[:] = np.clip(canvas + ripple_tint * col, 0.0, 1.0)


def warp_drooping_flower_breath_v9(
    bg_rgb: np.ndarray,
    flower_xy: tuple[float, float] = (790.0, 420.0),
    droop_px: float = 0.0,
    sway_px: float = 0.0,
    radius_x: float = 210.0,
    radius_y: float = 240.0,
) -> np.ndarray:
    """Gently animate the drooping pink flower's head & stem sighing in the river breeze."""
    if abs(droop_px) < 0.05 and abs(sway_px) < 0.05:
        return bg_rgb
    cx, cy = float(flower_xy[0]), float(flower_xy[1])
    x0, x1 = max(0, int(cx - radius_x * 1.5)), min(W, int(cx + radius_x * 1.5))
    y0, y1 = max(0, int(cy - radius_y * 1.2)), min(H, int(cy + radius_y * 1.8))
    roi = bg_rgb[y0:y1, x0:x1]
    rh, rw = roi.shape[:2]
    ly, lx = np.mgrid[0:rh, 0:rw].astype(np.float32)
    dx = ((lx + x0) - cx) / max(1.0, radius_x)
    dy = ((ly + y0) - cy) / max(1.0, radius_y)
    w = np.exp(-(dx * dx * 1.15 + dy * dy * 0.72))
    mx = np.clip(lx - sway_px * w, 0.0, rw - 1.0).astype(np.float32)
    my = np.clip(ly - droop_px * w, 0.0, rh - 1.0).astype(np.float32)
    out = bg_rgb.copy()
    out[y0:y1, x0:x1] = cv2.remap(roi, mx, my, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
    return out


def animate_flower_revival_v9(
    tired_rgb: np.ndarray,
    awake_rgb: np.ndarray,
    revival_u: float,
    t: float,
    flower_anchor_xy: tuple[float, float] = (710.0, 520.0),
) -> np.ndarray:
    """
    Organic stem-lift awakening transition from drooping pink bell flower -> blooming upright flower:
    Instead of V8's flat crossfade pop, applies:
      1. Warm golden energy lift rising up the stem.
      2. Slight elastic upward stem stretch on the tired flower before bloom unfurls.
      3. Soft radial golden shimmer mask revealing the awakened bloom petal by petal,
         with a delicate settling overshoot (`+4%` bounce) and warm glowing pollen aura!
    """
    u = max(0.0, min(1.0, revival_u))
    if u <= 0.002:
        return tired_rgb.copy()
    if u >= 0.998:
        return awake_rgb.copy()

    # Elastic upward lift & slight droop recovery on tired plate
    lift_u = smoothstep(0.0, 0.65, u)
    t_warped = warp_drooping_flower_breath_v9(
        tired_rgb,
        flower_xy=(760.0, 415.0),
        droop_px=-52.0 * lift_u,
        sway_px=-22.0 * lift_u,
        radius_x=235.0,
        radius_y=270.0,
    )

    # Slight springy settle downward on awakened bloom as it rises tall
    overshoot = math.exp(-max(0.0, u - 0.35) * 6.0) * math.sin(max(0.0, u - 0.35) * math.pi * 2.8)
    a_warped = warp_drooping_flower_breath_v9(
        awake_rgb,
        flower_xy=(700.0, 290.0),
        droop_px=38.0 * (1.0 - smoothstep(0.18, 0.85, u)) - 14.0 * overshoot * smoothstep(0.25, 0.55, u),
        sway_px=12.0 * (1.0 - smoothstep(0.20, 0.82, u)),
        radius_x=280.0,
        radius_y=300.0,
    )

    # Soft bottom-to-top radial wave mask (stem -> base -> petals)
    cx, cy = float(flower_anchor_xy[0]), float(flower_anchor_xy[1])
    dist = np.sqrt(((_GX - cx) / 360.0) ** 2 + ((_GY - (cy - 120.0 * u)) / 360.0) ** 2)
    wave_front = -0.25 + 1.65 * smootherstep(u)
    local_mask = np.clip((wave_front - dist) / 0.42, 0.0, 1.0)
    # Global subtle lighting warmth lift so sky brightens smoothly with the bloom
    global_u = smoothstep(0.15, 0.92, u)
    blend_m = np.maximum(local_mask, np.full_like(local_mask, global_u * 0.96))[:, :, None]

    out = t_warped * (1.0 - blend_m) + a_warped * blend_m

    # Soft golden shimmer aura right along the unfurling edge (delicate, zero highlight blow!)
    edge_band = np.exp(-((dist - wave_front) / 0.16) ** 2) * math.sin(u * math.pi)
    shimmer = (0.78 + 0.22 * np.sin(_GX * 0.05 + _GY * 0.04 - t * 9.0))
    glow = (edge_band * shimmer * 0.22)[:, :, None]
    out = np.clip(out + glow * np.array([1.0, 0.89, 0.46], dtype=np.float32)[None, None, :], 0.0, 1.0)
    return out


def draw_curved_pollen_stream_v9(
    canvas: np.ndarray,
    start_xy: tuple[float, float],
    target_xy: tuple[float, float],
    u: float,
    t: float,
    n_grains: int = 26,
) -> None:
    """Delicate organic falling arc of glowing golden pollen (NO rigid dotted straight line!)."""
    if not (0.0 <= u <= 1.0):
        return
    sx, sy = float(start_xy[0]), float(start_xy[1])
    tx, ty = float(target_xy[0]), float(target_xy[1])
    fade = smoothstep(0.0, 0.12, u) * (1.0 - smoothstep(0.84, 1.0, u))
    ov = canvas.copy()
    mx = (sx + tx) * 0.5
    my = min(sy, ty) - 52.0  # Gentle parabolic arc upward before drifting softly onto blossom!
    for i in range(n_grains):
        p = ((i / float(n_grains)) + u * 2.15) % 1.0
        px = (1 - p) ** 2 * sx + 2 * (1 - p) * p * mx + p ** 2 * tx
        py = (1 - p) ** 2 * sy + 2 * (1 - p) * p * my + p ** 2 * ty
        # Soft wind curl dispersion
        px += math.sin(t * 4.2 + i * 1.7) * (6.0 + 18.0 * p)
        py += math.cos(t * 3.5 + i * 2.3) * (4.0 + 10.0 * p)
        ix, iy = int(round(px)), int(round(py))
        if 3 <= ix < W - 3 and 3 <= iy < H - 3:
            rad = 2 + (i % 3)
            cv2.circle(ov, (ix, iy), rad + 3, (1.0, 0.86, 0.36), -1, cv2.LINE_AA)
            cv2.circle(ov, (ix, iy), max(1, rad - 1), (1.0, 0.97, 0.72), -1, cv2.LINE_AA)
    canvas[:] = np.clip(canvas * (1.0 - fade * 0.65) + ov * (fade * 0.65), 0.0, 1.0)
