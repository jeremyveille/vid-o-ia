"""
render_ghibli_film.py — Studio Ghibli 24fps Animated Feature Renderer (V2 — Fluid Movement Fix)
for L'Abeille Voyageuse (Opening FR + 10 Chapters + Ending FR).

Movement & Animation Fixes (V2):
  1. REAL FLAPPING WINGS: Surgically separates canonical Lili's translucent wings from her
     body/hat/face and pivots them around her shoulder hinge with lively multi-phase bee flutter
     + subtle translucent downstroke blur (100% canonical Lili, zero rigid cutout feel!).
  2. TRUE FACING DIRECTION: Canonical Lili naturally faces RIGHT (sx=+1.0) and flips LEFT
     (sx=-1.0) only when flying right-to-left — NEVER flies backwards!
  3. SILKY 24 FPS ORGANIC FLIGHT PHYSICS (Zero Judder):
     - Smooth 24.000 fps eased S-curve / hover-dart-hover flight trajectories with velocity-coupled
       banking pitch & living buoyant squash-and-stretch.
     - Stepped Japanese cel cadence (12fps on-twos / 8fps on-threes) applied strictly to internal
       expression poses (lip-sync shapes & blinks), eliminating sliding judder against the camera.
     - Removes double-body ghost artifact; adds real sparkling golden pollen slipstream trailing
       directly from Lili's moving coordinates.
  4. CRISP MULTIPLANE 2.5D PARALLAX (Zero Jelly Warp):
     - Eliminates rubbery sine-wave distortion on solid flowers/cottages/trees; pure clean
       Miyazaki multiplane depth parallax + drifting sunbeams, petals, pollen, fireflies & stars.
  5. SILKY SUB-PIXEL ENDING CREDITS SCROLL + clean butterfly choreography (zero face overlap).
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shutdown_guard as sg

sys.path.insert(0, str(sg.PROJECT_DIR / "scripts"))
import render_full_film_2d as base2d

W, H, FPS = 1920, 1080, 24

KF_DIR = sg.GHIBLI_DIR / "keyframes"
DEPTH_DIR = sg.GHIBLI_DIR / "depth_maps"
OST_DIR = sg.GHIBLI_DIR / "audio" / "ost"
CHAPTERS_OUT = sg.GHIBLI_DIR / "chapters_ghibli"
TMP_DIR = sg.GHIBLI_DIR / "_tmp_render"
FINAL_GHIBLI_MP4 = sg.GHIBLI_DIR / "L_Abeille_Voyageuse_Film_Studio_Ghibli_1080p.mp4"

CHAPTERS_OUT.mkdir(parents=True, exist_ok=True)
TMP_DIR.mkdir(parents=True, exist_ok=True)

_GRID_Y, _GRID_X = np.mgrid[0:H, 0:W].astype(np.float32)
_VIGNETTE = (
    1.0
    - 0.20
    * (
        ((_GRID_X / W - 0.5) * 1.45) ** 2
        + ((_GRID_Y / H - 0.5) * 1.35) ** 2
    )
).clip(0.78, 1.0)[:, :, None].astype(np.float32)


# ---------------------------------------------------------------------------
# Helpers: easing, wing-rigged canonical Lili, fonts, Ghibli film grade
# ---------------------------------------------------------------------------

def smoothstep(a: float, b: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - a) / max(1e-6, b - a)))
    return t * t * (3.0 - 2.0 * t)


def smootherstep(x: float) -> float:
    t = max(0.0, min(1.0, x))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def quantize_time(frame_idx: int, step_frames: int) -> float:
    """Quantize internal cel expression clock (lip-sync / blinks) without juddering flight paths."""
    q = (frame_idx // max(1, step_frames)) * max(1, step_frames)
    return q / float(FPS)


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = (
        [
            r"C:\Windows\Fonts\georgiab.ttf",
            r"C:\Windows\Fonts\palab.ttf",
            r"C:\Windows\Fonts\timesbd.ttf",
            r"C:\Windows\Fonts\segoeui.ttf",
        ]
        if bold
        else [
            r"C:\Windows\Fonts\georgia.ttf",
            r"C:\Windows\Fonts\pala.ttf",
            r"C:\Windows\Fonts\times.ttf",
            r"C:\Windows\Fonts\segoeui.ttf",
        ]
    )
    for c in candidates:
        if Path(c).exists():
            return ImageFont.truetype(c, size=size)
    return ImageFont.load_default()


def load_ghibli_plate(kf_id: str, fallback_bg: Path) -> tuple[np.ndarray, np.ndarray]:
    kf_path = KF_DIR / f"{kf_id}.png"
    src = kf_path if kf_path.exists() else fallback_bg
    rgb = base2d.load_rgb_1080p(src)

    depth_path = DEPTH_DIR / f"{kf_id}_depth.png"
    if depth_path.exists():
        d_im = Image.open(depth_path).convert("L").resize((W, H), Image.Resampling.BILINEAR)
        depth = np.array(d_im, dtype=np.float32) / 255.0
    else:
        depth = np.repeat(np.linspace(0.05, 0.95, H, dtype=np.float32)[:, None], W, axis=1)
    return rgb, depth


def multiplane_camera_frame(
    bg: np.ndarray,
    depth: np.ndarray,
    t: float,
    pan_x: float = 0.0,
    pan_y: float = 0.0,
    zoom: float = 1.03,
    breeze_amp: float = 0.0,
) -> np.ndarray:
    """
    Crisp Miyazaki 2.5D Multiplane Depth-Parallax Camera — ZERO rubbery/jelly distortion!
    Distant sky (depth ~0) drifts gently, midground moves naturally, foreground sweeps smoothly.
    Optional micro-breeze (<= 0.7 px) only on distant grass blades when requested.
    """
    inv_z = 1.0 / max(1.001, zoom)
    cx, cy = W * 0.5, H * 0.5

    px = pan_x * (0.24 + 1.05 * depth)
    py = pan_y * (0.24 + 0.95 * depth)

    if breeze_amp > 0.01:
        grass_mask = np.clip((depth - 0.55) / 0.45, 0.0, 1.0)
        sway = np.sin(_GRID_X * 0.009 + t * 1.65) * breeze_amp * grass_mask
    else:
        sway = 0.0

    map_x = (_GRID_X - cx) * inv_z + cx - px + sway
    map_y = (_GRID_Y - cy) * inv_z + cy - py
    return cv2.remap(
        bg,
        map_x.astype(np.float32),
        map_y.astype(np.float32),
        interpolation=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REFLECT_101,
    )


def harmonize_ghibli_cel(rgba: np.ndarray) -> np.ndarray:
    out = rgba.copy()
    rgb = out[:, :, :3]
    rgb = np.clip(rgb * np.array([1.02, 1.00, 0.96], dtype=np.float32), 0.0, 1.0)
    rgb = np.where(rgb > 0.85, 0.85 + (rgb - 0.85) * 0.84, rgb)
    out[:, :, :3] = rgb
    return out


def split_lili_wings(rgba: np.ndarray) -> tuple[np.ndarray, np.ndarray, tuple[float, float]]:
    """
    Surgically separate canonical Lili's translucent wings (left rear side) from her body/hat/face,
    returning (body_rgba, wings_rgba, hinge_xy) so the wings genuinely flap around her shoulder!
    """
    h, w = rgba.shape[:2]
    rgb_u8 = np.clip(rgba[:, :, :3] * 255.0, 0, 255).astype(np.uint8)
    hsv = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2HSV).astype(np.float32)
    a = rgba[:, :, 3]
    val = hsv[:, :, 2] / 255.0
    sat = hsv[:, :, 1] / 255.0
    hue = hsv[:, :, 0]

    # Cool whitish / light-sky translucent wings
    is_cool_bright = (a > 0.06) & (val > 0.68) & ((sat < 0.17) | ((hue > 75) & (hue < 145) & (sat < 0.44)))
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    # Exclude hat, face, flower, backpack, and striped body core
    core = (((xx / w - 0.56) / 0.25) ** 2 + ((yy / h - 0.52) / 0.34) ** 2) < 1.0
    wing_bin = (is_cool_bright & (~core) & (xx / w < 0.38) & (yy / h > 0.04) & (yy / h < 0.72)).astype(np.uint8)
    wing_bin = cv2.morphologyEx(wing_bin, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    wing_bin = cv2.morphologyEx(wing_bin, cv2.MORPH_CLOSE, np.ones((23, 23), np.uint8))

    n, lbl, st, _ = cv2.connectedComponentsWithStats(wing_bin)
    keep = np.zeros_like(wing_bin)
    for i in range(1, n):
        if st[i][4] > 3500:
            keep[lbl == i] = 1

    # Guard strictly against capturing any straw-hat, pink-flower, green-leaf, or brown-backpack pixels!
    non_wing_color = (
        ((hsv[:, :, 0] <= 72) & (sat > 0.16))      # straw yellow, brown, orange, green leaves
        | ((hsv[:, :, 0] >= 140) & (sat > 0.14))   # pink flower petals
        | (val < 0.35)                              # dark backpack/body interior
    ) & (xx / w > 0.18)
    non_wing_guard = cv2.dilate(non_wing_color.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 19))) > 0

    keep_dil = cv2.dilate(keep, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 19)))
    keep_dil[non_wing_guard] = 0
    wing_mask = cv2.GaussianBlur(keep_dil.astype(np.float32), (9, 9), 2.2)
    wing_mask = np.clip(wing_mask, 0.0, 1.0)

    # Pad sprite slightly on left/top so high upstroke wing tips NEVER clip at x=0 or y=0!
    pad_l, pad_t = 120, 100
    rgba_p = cv2.copyMakeBorder(rgba, pad_t, 20, pad_l, 20, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))
    wm_p = cv2.copyMakeBorder(wing_mask, pad_t, 20, pad_l, 20, cv2.BORDER_CONSTANT, value=0.0)

    wings_rgba = rgba_p.copy()
    wings_rgba[:, :, 3] = rgba_p[:, :, 3] * wm_p

    body_rgba = rgba_p.copy()
    body_rgba[:, :, 3] = rgba_p[:, :, 3] * (1.0 - wm_p)

    # Shoulder hinge right where the wings meet Lili's back (under hat brim)
    hinge_xy = (pad_l + w * 0.285, pad_t + h * 0.455)
    return body_rgba, wings_rgba, hinge_xy


def build_wing_rigged_triplet(triplet: tuple[np.ndarray, np.ndarray, np.ndarray]) -> dict:
    """
    Precompute 6 fast wing-flutter poses (upstroke -> mid -> downstroke -> motion-blurred return)
    on top of canonical Lili's body so every frame renders blazingly fast with real beating wings!
    """
    closed, talk, blink = triplet
    b_closed, wings, hinge = split_lili_wings(closed)
    b_talk, _, _ = split_lili_wings(talk)
    b_blink, _, _ = split_lili_wings(blink)

    h, w = wings.shape[:2]
    # 6-phase natural honeybee flutter cycle (angle deg, vertical squash, blur sigma, alpha boost)
    wing_phases = [
        (17.0, 1.04, 0.0, 1.00),   # high upstroke (crisp)
        (6.0, 0.96, 1.6, 0.90),    # fast downstroke mid (subtle motion blur)
        (-18.0, 0.88, 0.8, 0.96),  # full downstroke
        (-24.0, 0.84, 0.0, 1.00),  # bottom turnaround (crisp)
        (-6.0, 0.94, 1.8, 0.88),   # fast upstroke mid (subtle motion blur)
        (11.0, 1.01, 0.8, 0.96),   # rising upstroke
    ]
    warped_wings = []
    hx, hy = hinge
    for ang_deg, sy_w, blur_s, a_mul in wing_phases:
        # Rotate + slight vertical foreshortening around exact shoulder hinge (hx, hy)
        M = cv2.getRotationMatrix2D((hx, hy), ang_deg, 1.0)
        # Apply gentle vertical scale around hinge y
        M[1, 0] *= sy_w
        M[1, 1] *= sy_w
        M[1, 2] = hy - (M[1, 0] * hx + M[1, 1] * hy)
        w_rot = cv2.warpAffine(wings, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
        if blur_s > 0.1:
            w_rot = cv2.GaussianBlur(w_rot, (0, 0), blur_s)
        w_rot[:, :, 3] = np.clip(w_rot[:, :, 3] * a_mul, 0.0, 1.0)
        warped_wings.append(w_rot)

    return {
        "bodies": (b_closed, b_talk, b_blink),
        "wings": warped_wings,
    }


def composite_animated_lili(
    canvas: np.ndarray,
    rig: dict,
    mouth_v: float,
    t: float,
    t_cel: float,
    cx: float,
    cy: float,
    target_w: float,
    angle_deg: float,
    facing: float = 1.0,
    wing_hz: float = 12.0,
    tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
    blink_period: float = 3.5,
) -> None:
    """
    Composite canonical Lili with:
      - Live flapping wings behind her body (12 Hz lively bee flutter)
      - Organic squash-and-stretch breathing synced to her wingbeats
      - Pixel-locked expressions (talk / blink / smile) updated on clean cel beats
      - Guaranteed correct facing direction (+1.0 faces RIGHT, -1.0 faces LEFT)!
    """
    b_closed, b_talk, b_blink = rig["bodies"]
    if mouth_v > 0.26:
        body = b_talk
    elif (t_cel % blink_period) > (blink_period - 0.14):
        body = b_blink
    else:
        body = b_closed

    w_list = rig["wings"]
    w_idx = int(t * wing_hz * len(w_list) * 0.25) % len(w_list)
    wing = w_list[w_idx]

    # Merge wing BEHIND body in sprite space (preserving exact hinge alignment!)
    wa = wing[:, :, 3:4]
    ba = body[:, :, 3:4]
    out_a = np.clip(ba + wa * (1.0 - ba), 0.0, 1.0)
    denom = np.maximum(out_a, 1e-5)
    out_rgb = (body[:, :, :3] * ba + wing[:, :, :3] * wa * (1.0 - ba)) / denom
    merged = np.concatenate([out_rgb, out_a], axis=2)

    # Subtle buoyant squash-and-stretch (3% organic life!)
    bob_phase = math.sin(t * 7.5)
    sy_squash = 1.0 + 0.028 * bob_phase
    sx_squash = 1.0 / math.sqrt(sy_squash)

    # NOTE: angle sign flips when sprite is horizontally mirrored so forward pitch always matches motion!
    eff_angle = angle_deg if facing >= 0 else -angle_deg
    base2d.composite_sprite(
        canvas,
        merged,
        cx,
        cy,
        target_w,
        eff_angle,
        sx_mult=facing * sx_squash,
        sy_mult=sy_squash,
        tint=tint,
    )


def eval_flight_spline(waypoints: list[tuple[float, float, float]], t: float) -> tuple[float, float, float, float]:
    """
    Evaluate a smooth C1-eased organic bee flight path through (time, x, y) waypoints.
    Returns (x, y, vx, vy) in pixels and pixels/sec at exact 24fps time t.
    """
    if t <= waypoints[0][0]:
        return waypoints[0][1], waypoints[0][2], 0.0, 0.0
    if t >= waypoints[-1][0]:
        return waypoints[-1][1], waypoints[-1][2], 0.0, 0.0

    for i in range(len(waypoints) - 1):
        t0, x0, y0 = waypoints[i]
        t1, x1, y1 = waypoints[i + 1]
        if t0 <= t <= t1:
            dt = max(1e-4, t1 - t0)
            u = (t - t0) / dt
            s = smootherstep(u)
            # Derivative of smootherstep: 30 * u^2 * (u - 1)^2 / dt
            ds = (30.0 * u * u * (u - 1.0) * (u - 1.0)) / dt
            x = x0 + (x1 - x0) * s
            y = y0 + (y1 - y0) * s
            vx = (x1 - x0) * ds
            vy = (y1 - y0) * ds
            return x, y, vx, vy
    return waypoints[-1][1], waypoints[-1][2], 0.0, 0.0


def bee_pitch_from_velocity(vx: float, vy: float, t: float, calm: bool = False) -> float:
    """Compute natural organic honeybee banking/pitch angle from flight velocity + buoyant hover sway."""
    # When flying right (vx > 0), nose tilts slightly downward/forward (negative rotation in CV2 CCW)
    forward_speed = abs(vx)
    pitch = -min(11.0, forward_speed * 0.032) + max(-8.0, min(8.0, -vy * 0.045))
    sway = (1.6 if calm else 2.8) * math.sin(t * (2.2 if calm else 3.4))
    return pitch + sway


def draw_pollen_slipstream(canvas: np.ndarray, trail: list[tuple[float, float, float]], t: float) -> None:
    """Draw sparkling golden pollen dust emitted right behind Lili's actual moving path."""
    for idx, (px, py, t_spawn) in enumerate(trail):
        age = t - t_spawn
        if age < 0.0 or age > 1.35:
            continue
        fade = (1.0 - age / 1.35) ** 1.4
        # Gentle organic drift downward & sideways after release
        dx = math.sin(idx * 2.1 + age * 4.5) * 14.0 * age
        dy = 22.0 * age + math.cos(idx * 1.7 + age * 3.8) * 9.0 * age
        x = px + dx
        y = py + dy
        rad = max(2, int(round((5.5 - age * 2.4) * (0.8 + 0.25 * math.sin(idx * 3.3 + t * 9.0)))))
        ix, iy = int(x), int(y)
        rg = rad * 3
        x0, y0 = max(0, ix - rg), max(0, iy - rg)
        x1, y1 = min(W, ix + rg + 1), min(H, iy + rg + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        d2 = ((xx - x) ** 2 + (yy - y) ** 2) / max(1.0, float(rad * rad))
        glow = (np.exp(-d2 * 0.35) * 0.50 + np.exp(-d2 * 2.4) * 0.72) * fade
        canvas[y0:y1, x0:x1] = np.clip(
            canvas[y0:y1, x0:x1] + glow[:, :, None] * np.array([1.0, 0.90, 0.44], dtype=np.float32),
            0.0,
            1.0,
        )


def apply_ghibli_film_grade(
    frame: np.ndarray,
    frame_idx: int,
    mood: str = "spring",
    grain_strength: float = 0.011,
) -> np.ndarray:
    f = frame.astype(np.float32)

    hi = np.clip((f - 0.78) * 2.3, 0.0, 1.0)
    if float(hi.max()) > 0.02:
        small_hi = cv2.resize(hi, (W // 8, H // 8), interpolation=cv2.INTER_AREA)
        bloom = cv2.GaussianBlur(small_hi, (0, 0), 3.0)
        bloom = cv2.resize(bloom, (W, H), interpolation=cv2.INTER_LINEAR)
        f = np.clip(f + bloom * np.array([0.14, 0.12, 0.07], dtype=np.float32), 0.0, 1.0)

    if mood == "dawn":
        f = np.clip(f * np.array([1.04, 1.00, 0.96], dtype=np.float32) + np.array([0.018, 0.01, 0.014], dtype=np.float32), 0.0, 1.0)
    elif mood == "sunset":
        f = np.clip(f * np.array([1.06, 0.98, 0.91], dtype=np.float32) + np.array([0.022, 0.008, 0.0], dtype=np.float32), 0.0, 1.0)
    elif mood == "night":
        f = np.clip(f * np.array([0.93, 0.96, 1.05], dtype=np.float32) + np.array([0.0, 0.006, 0.020], dtype=np.float32), 0.0, 1.0)
    elif mood == "poppy":
        f = np.clip(f * np.array([1.03, 1.00, 0.97], dtype=np.float32) + np.array([0.01, 0.005, 0.008], dtype=np.float32), 0.0, 1.0)
    else:
        f = np.clip(f * np.array([1.015, 1.015, 0.985], dtype=np.float32) + np.array([0.008, 0.008, 0.010], dtype=np.float32), 0.0, 1.0)

    f = f * _VIGNETTE

    if grain_strength > 0:
        rng = np.random.default_rng(100003 + frame_idx * 7919)
        g_small = rng.normal(0.0, grain_strength, size=(H // 3, W // 3, 1)).astype(np.float32)
        g_full = cv2.resize(g_small, (W, H), interpolation=cv2.INTER_LINEAR)[:, :, None]
        f = np.clip(f + g_full, 0.0, 1.0)

    return f


def draw_particles_24fps(
    canvas: np.ndarray,
    t: float,
    kind: str = "pollen",
    count: int = 34,
    seed: int = 42,
) -> None:
    rng = np.random.default_rng(seed)
    xs0 = rng.uniform(0.0, W, count)
    ys0 = rng.uniform(0.0, H, count)
    spds = rng.uniform(12.0, 40.0, count)
    phases = rng.uniform(0.0, 6.283, count)
    sizes = rng.uniform(2.5, 6.8, count)

    for i in range(count):
        if kind == "pollen":
            x = (xs0[i] + t * spds[i] * 0.8 + math.sin(t * 1.2 + phases[i]) * 24.0) % W
            y = (ys0[i] - t * spds[i] * 0.22 + math.cos(t * 1.0 + phases[i]) * 16.0) % H
            alpha = 0.36 + 0.36 * math.sin(t * 2.8 + phases[i])
            col = (1.0, 0.91, 0.50)
            rad = int(max(2, sizes[i]))
        elif kind == "petals":
            x = (xs0[i] + t * spds[i] * 1.35 + math.sin(t * 1.7 + phases[i]) * 38.0) % W
            y = (ys0[i] + t * spds[i] * 0.48 + math.cos(t * 2.0 + phases[i]) * 20.0) % H
            alpha = 0.72
            col = (0.93, 0.22, 0.24)
            rad = int(max(4, sizes[i] * 1.4))
        elif kind == "fireflies":
            x = (xs0[i] + math.sin(t * 0.75 + phases[i]) * 48.0 + t * 7.0) % W
            y = (H * 0.36 + (ys0[i] % (H * 0.60)) + math.cos(t * 1.0 + phases[i]) * 26.0) % H
            alpha = max(0.0, 0.15 + 0.80 * (0.5 + 0.5 * math.sin(t * 2.5 + phases[i])))
            col = (1.0, 0.88, 0.42)
            rad = int(max(3, sizes[i] * 1.2))
        elif kind == "stars":
            x = xs0[i]
            y = ys0[i] * 0.56
            alpha = 0.22 + 0.70 * (0.5 + 0.5 * math.sin(t * 2.2 + phases[i]))
            col = (0.96, 0.98, 1.0)
            rad = int(max(2, sizes[i] * 0.65))
        else:
            continue

        ix, iy = int(x), int(y)
        r_glow = rad * 3
        x0, y0 = max(0, ix - r_glow), max(0, iy - r_glow)
        x1, y1 = min(W, ix + r_glow + 1), min(H, iy + r_glow + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        dist2 = ((xx - x) ** 2 + (yy - y) ** 2) / max(1.0, float(rad * rad))
        if kind == "petals":
            ang = t * 1.7 + phases[i]
            dx = (xx - x) * math.cos(ang) - (yy - y) * math.sin(ang)
            dy = (xx - x) * math.sin(ang) + (yy - y) * math.cos(ang)
            g = np.clip(1.0 - ((dx / (rad * 1.3)) ** 2 + (dy / (rad * 0.72)) ** 2), 0.0, 1.0) ** 0.7
            a_patch = (g * alpha)[:, :, None]
            canvas[y0:y1, x0:x1] = canvas[y0:y1, x0:x1] * (1.0 - a_patch) + np.array(col, dtype=np.float32) * a_patch
        else:
            glow = np.exp(-dist2 * 0.35) * alpha
            core = np.exp(-dist2 * 2.2) * min(1.0, alpha * 1.3)
            patch_col = (glow[:, :, None] * 0.55 + core[:, :, None] * 0.65) * np.array(col, dtype=np.float32)
            canvas[y0:y1, x0:x1] = np.clip(canvas[y0:y1, x0:x1] + patch_col, 0.0, 1.0)


def draw_sunbeams(canvas: np.ndarray, t: float, origin_x: float = 0.14, strength: float = 0.13) -> None:
    dx = _GRID_X / W - origin_x
    dy = _GRID_Y / H + 0.12
    angle = np.arctan2(dy, dx + 1e-4)
    rays = (0.5 + 0.5 * np.sin(angle * 16.0 + t * 0.30)) ** 3
    falloff = np.exp(-((dx * dx + dy * dy) * 1.65))
    beam = (rays * falloff * strength)[:, :, None]
    canvas[:] = np.clip(canvas + beam * np.array([1.0, 0.93, 0.72], dtype=np.float32), 0.0, 1.0)


def draw_lantern_glow(canvas: np.ndarray, lx: float, ly: float, t: float, radius: float = 280.0) -> None:
    pulse = 0.93 + 0.07 * math.sin(t * 3.8)
    r = radius * pulse
    x0, y0 = max(0, int(lx - r)), max(0, int(ly - r))
    x1, y1 = min(W, int(lx + r)), min(H, int(ly + r))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    g = np.exp(-(((xx - lx) ** 2 + (yy - ly) ** 2) / (0.28 * r * r)))[:, :, None]
    canvas[y0:y1, x0:x1] = np.clip(canvas[y0:y1, x0:x1] + g * np.array([0.46, 0.33, 0.11], dtype=np.float32), 0.0, 1.0)


def overlay_pil_rgba(canvas: np.ndarray, overlay_img: Image.Image, opacity: float = 1.0) -> None:
    if opacity <= 0.005:
        return
    arr = np.array(overlay_img, dtype=np.float32) / 255.0
    a = arr[:, :, 3:4] * opacity
    canvas[:] = canvas * (1.0 - a) + arr[:, :, :3] * a


def render_centered_text_layer(lines: list[tuple[str, int, bool, tuple[int, int, int]]], center_y: int, line_gap: int = 18) -> Image.Image:
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(im)
    total_h = 0
    measured = []
    for txt, sz, bold, col in lines:
        fnt = load_font(sz, bold=bold)
        bbox = draw.textbbox((0, 0), txt, font=fnt)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        measured.append((txt, fnt, tw, th, col))
        total_h += th + line_gap
    y = center_y - total_h // 2
    for txt, fnt, tw, th, col in measured:
        x = (W - tw) // 2
        for ox, oy, a in [(-3, 4, 110), (3, 4, 110), (0, 6, 150)]:
            draw.text((x + ox, y + oy), txt, font=fnt, fill=(28, 20, 14, a))
        draw.text((x, y), txt, font=fnt, fill=(*col, 255))
        y += th + line_gap
    return im


def open_ffmpeg_writer(out_mp4: Path, audio_wav: Path) -> subprocess.Popen:
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "pipe:0",
        "-i", str(audio_wav),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
        "-r", str(FPS),
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart",
        str(out_mp4),
    ]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def write_frame(proc: subprocess.Popen, frame_rgb_f32: np.ndarray) -> None:
    u8 = np.clip(frame_rgb_f32 * 255.0 + 0.5, 0, 255).astype(np.uint8)
    proc.stdin.write(u8.tobytes())


def sample_lipsync(chapter_meta: dict, speaker: str, t_sec: float) -> float:
    for seg in chapter_meta["segments"]:
        if seg["speaker"] == speaker and seg["start"] <= t_sec <= seg["end"]:
            env = seg["lipsync_30fps"]
            idx = int((t_sec - seg["start"]) * 30.0)
            if 0 <= idx < len(env):
                return float(env[idx])
    return 0.0


def load_all_actors() -> dict:
    print("[ACTORS] Loading 100% canonical Lili l'abeille with animated wing rigs...", flush=True)
    anime = sg.PROJECT_DIR / "assets" / "anime_2d"
    pilot = sg.PROJECT_DIR / "assets" / "pilot_ch06"

    lili_pollen = tuple(harmonize_ghibli_cel(x) for x in base2d.build_actor_expression_triplet(
        "lili_pollen",
        pilot / "lili_pollen_hd_talk.png",
        pilot / "lili_pollen_edit_closed.png",
        pilot / "lili_pollen_edit_blink.png",
    ))
    lili_fly = tuple(harmonize_ghibli_cel(x) for x in base2d.build_actor_expression_triplet(
        "lili_fly",
        anime / "lili_fly_hd_talk.png",
        anime / "lili_fly_edit_closed.png",
        anime / "lili_fly_edit_blink.png",
    ))
    lili_lantern = tuple(harmonize_ghibli_cel(x) for x in base2d.build_actor_expression_triplet(
        "lili_lantern",
        anime / "lili_lantern_hd_talk.png",
        anime / "lili_lantern_edit_closed.png",
        None,
    ))
    butterfly_purple = tuple(harmonize_ghibli_cel(x) for x in base2d.build_actor_expression_triplet(
        "butterfly_purple",
        anime / "butterfly_purple_hd_talk.png",
        anime / "butterfly_purple_edit_closed.png",
        None,
        mouth_roi_norm=(0.35, 0.35, 0.68, 0.62),
    ))
    butterfly_orange = harmonize_ghibli_cel(base2d.crop_rgba_tight(base2d.load_rgba_f32(anime / "butterfly_orange_hd.png")))
    bee_friend = harmonize_ghibli_cel(base2d.crop_rgba_tight(base2d.load_rgba_f32(anime / "bee_friend_hd.png")))

    return {
        "lili_pollen": build_wing_rigged_triplet(lili_pollen),
        "lili_fly": build_wing_rigged_triplet(lili_fly),
        "lili_lantern": build_wing_rigged_triplet(lili_lantern),
        "butterfly_purple": butterfly_purple,
        "butterfly_orange": butterfly_orange,
        "bee_friend": bee_friend,
    }


def mix_chapter_audio(vo_wav: Path, out_wav: Path, chapter_idx: int) -> None:
    bgm = sg.PROJECT_DIR / "assets" / "audio" / "bgm_meadow.wav"
    if not bgm.exists():
        shutil.copy2(vo_wav, out_wav)
        return
    offset = (chapter_idx - 1) * 14.0
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(vo_wav),
            "-stream_loop", "-1", "-ss", f"{offset:.1f}", "-i", str(bgm),
            "-filter_complex",
            "[0:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,volume=1.08[vo];"
            "[1:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,lowpass=f=7500,volume=0.19[bg];"
            "[vo][bg]amix=inputs=2:duration=first:dropout_transition=1.5,alimiter=limit=0.92[mix]",
            "-map", "[mix]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(out_wav),
        ],
        check=True,
    )


# ---------------------------------------------------------------------------
# 1. Beat-Synced Studio Ghibli French Opening ("Envole-toi, Lili !", 112 BPM)
# ---------------------------------------------------------------------------

def render_opening(actors: dict, opening_wav: Path, out_mp4: Path) -> None:
    dur = float(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(opening_wav)],
            text=True,
        ).strip()
    )
    n_frames = int(round(dur * FPS))
    print(f"[OPENING V2] Rendering fluid 24fps Ghibli Opening ({dur:.2f}s, {n_frames} frames)...", flush=True)

    plates = {
        "dawn": load_ghibli_plate("ghibli_opening_dawn", sg.PROJECT_DIR / "assets" / "bgs" / "bg_02.jpg"),
        "meadow": load_ghibli_plate("ghibli_bg_01", sg.PROJECT_DIR / "assets" / "bgs" / "bg_01.jpg"),
        "hills": load_ghibli_plate("ghibli_bg_02", sg.PROJECT_DIR / "assets" / "bgs" / "bg_02.jpg"),
        "poppies": load_ghibli_plate("ghibli_bg_03", sg.PROJECT_DIR / "assets" / "bgs" / "bg_03.jpg"),
        "garden": load_ghibli_plate("ghibli_bg_05", sg.PROJECT_DIR / "assets" / "bgs" / "bg_05.jpg"),
        "finale": load_ghibli_plate("ghibli_bg_10", sg.PROJECT_DIR / "assets" / "bgs" / "bg_10.jpg"),
    }

    title_overlay = render_centered_text_layer(
        [
            ("L'Abeille Voyageuse", 112, True, (255, 250, 232)),
            ("Un film d'animation poétique", 42, False, (255, 236, 190)),
        ],
        center_y=280,
        line_gap=22,
    )
    author_overlay = render_centered_text_layer(
        [("D'après l'œuvre originale de P. SWILLE.V", 48, False, (255, 248, 228))],
        center_y=925,
        line_gap=14,
    )
    edition_overlay = render_centered_text_layer(
        [("ANJOU ÉDITION", 56, True, (255, 244, 214))],
        center_y=925,
        line_gap=14,
    )

    cuts = [0.0, 8.571, 17.143, 25.714, 34.286, 42.857, dur + 0.5]
    tmp_mp4 = TMP_DIR / "00_opening_tmp.mp4"
    proc = open_ffmpeg_writer(tmp_mp4, opening_wav)

    trail: list[tuple[float, float, float]] = []
    last_shot = -1

    for fi in range(n_frames):
        t = fi / float(FPS)
        t_cel = quantize_time(fi, 2)  # Expressions/blinks on twos, flight silky 24fps!

        if t < cuts[1]:
            shot = 1
            if shot != last_shot:
                trail.clear()
                last_shot = shot
            u = (t - cuts[0]) / (cuts[1] - cuts[0])
            bg, dp = plates["dawn"]
            frame = multiplane_camera_frame(bg, dp, t, pan_x=(u - 0.5) * 32.0, pan_y=-24.0 + u * 40.0, zoom=1.04 + 0.03 * u)
            draw_sunbeams(frame, t, origin_x=0.18, strength=0.16)

            # Lili emerges gracefully from the left tree hollow, hovers briefly to greet dawn, then sweeps right (FACING RIGHT +1.0!)
            wps = [
                (cuts[0], 260.0, 620.0),
                (cuts[0] + 2.6, 780.0, 520.0),
                (cuts[0] + 4.8, 920.0, 560.0),
                (cuts[1], 1780.0, 460.0),
            ]
            lx, ly, vx, vy = eval_flight_spline(wps, t)
            ly += 16.0 * math.sin(t * 4.2)
            if fi % 2 == 0:
                trail.append((lx - 55.0, ly + 25.0, t))
            draw_pollen_slipstream(frame, trail, t)
            composite_animated_lili(frame, actors["lili_fly"], 0.0, t, t_cel, lx, ly, 315.0, bee_pitch_from_velocity(vx, vy, t), facing=1.0, wing_hz=14.0)
            draw_particles_24fps(frame, t, kind="pollen", count=34, seed=101)
            overlay_pil_rgba(frame, title_overlay, smoothstep(1.1, 2.6, t) * (1.0 - smoothstep(7.2, 8.3, t)))
            frame = apply_ghibli_film_grade(frame, fi, mood="dawn")

        elif t < cuts[2]:
            shot = 2
            if shot != last_shot:
                trail.clear()
                last_shot = shot
            u = (t - cuts[1]) / (cuts[2] - cuts[1])
            bg, dp = plates["meadow"]
            frame = multiplane_camera_frame(bg, dp, t, pan_x=-26.0 + u * 52.0, pan_y=6.0, zoom=1.03 + 0.04 * u, breeze_amp=0.6)
            wps = [
                (cuts[1], 460.0, 560.0),
                (cuts[1] + 3.0, 760.0, 480.0),
                (cuts[1] + 6.0, 880.0, 535.0),
                (cuts[2], 1120.0, 495.0),
            ]
            lx, ly, vx, vy = eval_flight_spline(wps, t)
            ly += 18.0 * math.sin(t * 3.5)
            if fi % 2 == 0:
                trail.append((lx - 60.0, ly + 35.0, t))
            draw_pollen_slipstream(frame, trail, t)
            composite_animated_lili(frame, actors["lili_pollen"], 0.0, t, t_cel, lx, ly, 405.0, bee_pitch_from_velocity(vx, vy, t, calm=True), facing=1.0, wing_hz=12.0, blink_period=3.0)
            draw_particles_24fps(frame, t, kind="pollen", count=30, seed=102)
            overlay_pil_rgba(frame, author_overlay, smoothstep(cuts[1] + 0.8, cuts[1] + 2.0, t) * (1.0 - smoothstep(cuts[2] - 1.2, cuts[2] - 0.2, t)))
            frame = apply_ghibli_film_grade(frame, fi, mood="spring")

        elif t < cuts[3]:
            shot = 3
            if shot != last_shot:
                trail.clear()
                last_shot = shot
            u = (t - cuts[2]) / (cuts[3] - cuts[2])
            bg, dp = plates["hills"]
            frame = multiplane_camera_frame(bg, dp, t, pan_x=-44.0 + u * 88.0, pan_y=-10.0 + u * 20.0, zoom=1.04 + 0.04 * u)
            draw_sunbeams(frame, t, origin_x=0.80, strength=0.13)
            wps = [
                (cuts[2], 320.0, 520.0),
                (cuts[2] + 3.2, 860.0, 390.0),
                (cuts[2] + 5.8, 1180.0, 455.0),
                (cuts[3], 1580.0, 380.0),
            ]
            lx, ly, vx, vy = eval_flight_spline(wps, t)
            ly += 15.0 * math.sin(t * 4.4)
            if fi % 2 == 0:
                trail.append((lx - 65.0, ly + 22.0, t))
            draw_pollen_slipstream(frame, trail, t)
            composite_animated_lili(frame, actors["lili_fly"], 0.0, t, t_cel, lx, ly, 355.0, bee_pitch_from_velocity(vx, vy, t), facing=1.0, wing_hz=14.0)
            # Accompanying orange butterfly fluttering gracefully ahead (never overlapping Lili!)
            bx = lx + 250.0 + 30.0 * math.sin(t * 2.4)
            by = ly - 105.0 + 28.0 * math.cos(t * 3.8)
            flap = 0.62 + 0.38 * math.sin(t * 14.0) ** 2
            base2d.composite_sprite(frame, actors["butterfly_orange"], bx, by, 165.0, 7.0 * math.sin(t * 3.6), sx_mult=flap)
            draw_particles_24fps(frame, t, kind="pollen", count=36, seed=103)
            overlay_pil_rgba(frame, edition_overlay, smoothstep(cuts[2] + 0.8, cuts[2] + 2.0, t) * (1.0 - smoothstep(cuts[3] - 1.2, cuts[3] - 0.2, t)))
            frame = apply_ghibli_film_grade(frame, fi, mood="spring")

        elif t < cuts[4]:
            shot = 4
            if shot != last_shot:
                trail.clear()
                last_shot = shot
            u = (t - cuts[3]) / (cuts[4] - cuts[3])
            bg, dp = plates["poppies"]
            frame = multiplane_camera_frame(bg, dp, t, pan_x=42.0 - u * 84.0, pan_y=6.0, zoom=1.04 + 0.04 * u, breeze_amp=0.5)
            # Flying RIGHT-TO-LEFT across the sea of poppies -> facing = -1.0 (FACING LEFT, FORWARD!)
            wps = [
                (cuts[3], 1540.0, 410.0),
                (cuts[3] + 3.0, 1120.0, 350.0),
                (cuts[3] + 5.8, 820.0, 430.0),
                (cuts[4], 440.0, 380.0),
            ]
            lx, ly, vx, vy = eval_flight_spline(wps, t)
            ly += 18.0 * math.sin(t * 4.0)
            if fi % 2 == 0:
                trail.append((lx + 65.0, ly + 30.0, t))
            draw_pollen_slipstream(frame, trail, t)
            composite_animated_lili(frame, actors["lili_pollen"], 0.0, t, t_cel, lx, ly, 365.0, bee_pitch_from_velocity(vx, vy, t), facing=-1.0, wing_hz=13.0)
            draw_particles_24fps(frame, t, kind="petals", count=26, seed=104)
            draw_particles_24fps(frame, t, kind="pollen", count=26, seed=114)
            frame = apply_ghibli_film_grade(frame, fi, mood="poppy")

        elif t < cuts[5]:
            shot = 5
            if shot != last_shot:
                trail.clear()
                last_shot = shot
            u = (t - cuts[4]) / (cuts[5] - cuts[4])
            bg, dp = plates["garden"]
            frame = multiplane_camera_frame(bg, dp, t, pan_x=(u - 0.5) * 28.0, pan_y=-8.0 * u, zoom=1.03 + 0.05 * u)
            draw_sunbeams(frame, t, origin_x=0.20, strength=0.14)
            # Lili hovers gracefully on left FACING RIGHT (+1.0) toward the Wise Old Sunflower!
            lx = 520.0 + 34.0 * math.sin(t * 1.15)
            ly = 475.0 + 20.0 * math.cos(t * 1.85)
            if fi % 3 == 0:
                trail.append((lx - 55.0, ly + 40.0, t))
            draw_pollen_slipstream(frame, trail, t)
            composite_animated_lili(frame, actors["lili_pollen"], 0.0, t, t_cel, lx, ly, 385.0, bee_pitch_from_velocity(0.0, 0.0, t, calm=True), facing=1.0, wing_hz=11.0)
            # Purple butterfly dances in open sunlit sky BETWEEN Lili & Sunflower (ZERO overlap with sunflower's face!)
            bx = 930.0 + 68.0 * math.sin(t * 1.35)
            by = 285.0 + 34.0 * math.sin(t * 2.5)
            flap = 0.60 + 0.40 * math.sin(t * 13.0) ** 2
            base2d.composite_sprite(frame, actors["butterfly_purple"][0], bx, by, 180.0, 6.0 * math.sin(t * 2.4), sx_mult=flap)
            draw_particles_24fps(frame, t, kind="pollen", count=34, seed=105)
            frame = apply_ghibli_film_grade(frame, fi, mood="spring")

        else:
            shot = 6
            if shot != last_shot:
                trail.clear()
                last_shot = shot
            u = max(0.0, min(1.0, (t - cuts[5]) / max(0.5, dur - cuts[5])))
            bg, dp = plates["finale"]
            frame = multiplane_camera_frame(bg, dp, t, pan_x=-20.0 + u * 40.0, pan_y=22.0 - u * 44.0, zoom=1.04 + 0.06 * u, breeze_amp=0.5)
            draw_sunbeams(frame, t, origin_x=0.50, strength=0.18)
            wps = [
                (cuts[5], 640.0, 620.0),
                (cuts[5] + 3.5, 960.0, 440.0),
                (dur, 1280.0, 320.0),
            ]
            lx, ly, vx, vy = eval_flight_spline(wps, t)
            ly += 14.0 * math.sin(t * 4.5)
            if fi % 2 == 0:
                trail.append((lx - 65.0, ly + 28.0, t))
            draw_pollen_slipstream(frame, trail, t)
            composite_animated_lili(frame, actors["lili_fly"], 0.0, t, t_cel, lx, ly, 415.0 * (1.0 - 0.16 * smootherstep(u)), bee_pitch_from_velocity(vx, vy, t), facing=1.0, wing_hz=15.0)
            draw_particles_24fps(frame, t, kind="pollen", count=46, seed=106)
            draw_particles_24fps(frame, t, kind="petals", count=16, seed=116)
            frame = apply_ghibli_film_grade(frame, fi, mood="dawn")

        if t < 0.8:
            frame *= smoothstep(0.0, 0.8, t)
        if t > dur - 1.2:
            frame *= (1.0 - smoothstep(dur - 1.2, dur, t))

        write_frame(proc, frame)

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg failed rendering Opening (rc={rc})")
    shutil.move(str(tmp_mp4), str(out_mp4))
    print(f"[OK] Opening V2 saved -> {out_mp4.name}", flush=True)


# ---------------------------------------------------------------------------
# 2. Studio Ghibli Chapters 1..10 (24fps Fluid Flight + Flapping Wings + Clean Parallax)
# ---------------------------------------------------------------------------

CHAPTER_MOODS = {
    1: ("spring", "pollen", 0.6),
    2: ("spring", "pollen", 0.0),
    3: ("poppy", "petals", 0.0),
    4: ("spring", "pollen", 0.5),
    5: ("spring", "pollen", 0.0),
    6: ("spring", "pollen", 0.0),
    7: ("sunset", "fireflies", 0.5),
    8: ("poppy", "petals", 0.6),
    9: ("night", "stars", 0.4),
    10: ("dawn", "pollen", 0.6),
}


def render_chapter_ghibli(ch_meta: dict, actors: dict, out_mp4: Path) -> None:
    ch_idx = int(ch_meta["index"])
    dur = float(ch_meta["scene_duration"])
    n_frames = int(round(dur * FPS))
    mood, particle_kind, breeze_amp = CHAPTER_MOODS[ch_idx]

    print(f"[CH {ch_idx:02d} V2] Rendering fluid 24fps Studio Ghibli ({ch_meta['title']}, {dur:.2f}s)...", flush=True)

    vo_wav = sg.PROJECT_DIR / ch_meta["vo_wav"]
    mix_wav = TMP_DIR / f"mix_ch_{ch_idx:02d}.wav"
    mix_chapter_audio(vo_wav, mix_wav, ch_idx)

    kf_id = f"ghibli_bg_{ch_idx:02d}"
    fallback_bg = sg.PROJECT_DIR / "assets" / "bgs" / f"bg_{ch_idx:02d}.jpg"
    bg_closed, depth = load_ghibli_plate(kf_id, fallback_bg)

    bg_talk = bg_closed
    open_kf = KF_DIR / f"{kf_id}_open.png"
    if ch_idx in (3, 5, 6) and open_kf.exists():
        if ch_idx == 5:
            talk_raw = base2d.load_rgb_1080p(open_kf)
            talk_aligned = base2d.align_donor_to_base(bg_closed, talk_raw)
            mouth_mask = np.zeros((H, W), dtype=np.float32)
            cv2.ellipse(mouth_mask, (int(W * 0.736), int(H * 0.376)), (54, 34), 0, 0, 360, 1.0, -1)
            mouth_mask = cv2.GaussianBlur(mouth_mask, (31, 31), 8.0)
            bg_talk = base2d.graft_patch_color_matched(bg_closed, talk_aligned, mouth_mask, soften_sigma=0.35)
            top_d = float(np.abs(bg_closed[:120, :, :] - bg_talk[:120, :, :]).mean()) * 255.0
            m_max = float(np.abs(bg_closed - bg_talk).max())
            print(f"  [QA BG ghibli_ch05     ] surgical sunflower mouth locked: top_bg_diff={top_d:.4f}/255, mouth_max={m_max:.3f}", flush=True)
        else:
            roi_map = {
                3: (0.20, 0.48, 0.72, 0.88),
                6: (0.45, 0.46, 0.96, 0.92),
            }
            bg_closed, bg_talk = base2d.build_bg_lipsync_pair(
                f"ghibli_ch{ch_idx:02d}",
                KF_DIR / f"{kf_id}.png",
                open_kf,
                roi_norm=roi_map[ch_idx],
                max_components=4,
            )

    bokeh_bg = base2d.make_bokeh_bg(
        bg_closed,
        crop_norm=(0.06, 0.06, 0.90, 0.90),
        blur_sigma=11.0,
        warm_sun=(0.14, 0.11, 0.04) if mood != "night" else (0.0, 0.0, 0.0),
    )

    lili_key = "lili_lantern" if ch_idx == 9 else ("lili_pollen" if ch_idx in (1, 3, 5, 6, 8) else "lili_fly")
    lili_rig = actors[lili_key]
    night_tint = (0.91, 0.94, 1.06) if mood == "night" else ((1.05, 0.96, 0.88) if mood == "sunset" else (1.0, 1.0, 1.0))

    lili_segs = [s for s in ch_meta["segments"] if s["speaker"] == "lili"]
    cu_start = lili_segs[0]["start"] - 0.35 if lili_segs else -1.0
    cu_end = lili_segs[0]["end"] + 0.55 if lili_segs else -1.0

    # Natural hover-dart-hover organic waypoints per chapter (all moving smoothly at 24fps!)
    if ch_idx in (1, 2, 4, 8, 10):
        flight_wps = [
            (0.0, 320.0, 520.0),
            (dur * 0.28, 720.0, 415.0),
            (dur * 0.50, 820.0, 475.0),   # natural hover-admire beat
            (dur * 0.78, 1260.0, 390.0),
            (dur, 1520.0, 455.0),
        ]
    elif ch_idx == 3:
        flight_wps = [
            (0.0, 300.0, 440.0),
            (dur * 0.35, 760.0, 360.0),
            (dur * 0.65, 1180.0, 410.0),  # hovers admiring the laughing poppies
            (dur, 1460.0, 355.0),
        ]
    elif ch_idx == 7:
        flight_wps = [
            (0.0, 440.0, 480.0),
            (dur * 0.40, 860.0, 420.0),
            (dur * 0.72, 1120.0, 495.0),
            (dur, 1340.0, 460.0),
        ]
    elif ch_idx == 9:
        flight_wps = [
            (0.0, 480.0, 510.0),
            (dur * 0.45, 920.0, 440.0),
            (dur, 1320.0, 490.0),
        ]
    else:
        flight_wps = [(0.0, 420.0, 420.0), (dur, 420.0, 420.0)]

    tmp_mp4 = TMP_DIR / f"ch_{ch_idx:02d}_tmp.mp4"
    proc = open_ffmpeg_writer(tmp_mp4, mix_wav)

    trail: list[tuple[float, float, float]] = []
    was_cu = False

    for fi in range(n_frames):
        t = fi / float(FPS)
        u = t / max(1e-4, dur)
        t_cel = quantize_time(fi, 2)  # Expressions/lip-sync on clean twos!
        t_cel3 = quantize_time(fi, 3)

        lili_mouth = sample_lipsync(ch_meta, "lili", t_cel)
        flower_mouth = max(
            sample_lipsync(ch_meta, "fleurs", t_cel),
            sample_lipsync(ch_meta, "tournesol", t_cel3),
        )
        pap_mouth = sample_lipsync(ch_meta, "papillon", t_cel)

        in_closeup = bool(lili_segs) and (cu_start <= t <= cu_end) and ch_idx not in (5,)
        if in_closeup != was_cu:
            trail.clear()
            was_cu = in_closeup

        if in_closeup:
            # --- INTIMATE GHIBLI BOKEH CLOSE-UP (Smooth hover breathing + live flapping wings + cel lip-sync) ---
            uc = (t - cu_start) / max(0.5, cu_end - cu_start)
            frame = base2d.camera_transform(bokeh_bg, scale=1.03 + 0.025 * uc, pan_x=(uc - 0.5) * 20.0, pan_y=-4.0 * uc)
            if mood in ("spring", "dawn", "poppy"):
                draw_sunbeams(frame, t, origin_x=0.14, strength=0.12)

            lx = W * 0.51 + 10.0 * math.sin(t * 1.45)
            ly = H * 0.54 + 14.0 * math.sin(t * 2.25)
            ang = 2.2 * math.sin(t * 1.6)
            if ch_idx == 9:
                draw_lantern_glow(frame, lx + 125.0, ly + 85.0, t, radius=340.0)
            composite_animated_lili(
                frame, lili_rig, lili_mouth, t, t_cel, lx, ly, 675.0, ang,
                facing=1.0, wing_hz=12.0 if ch_idx != 9 else 9.0, tint=night_tint, blink_period=3.2,
            )
            draw_particles_24fps(frame, t, kind=particle_kind, count=28, seed=300 + ch_idx)
        else:
            # --- WIDE CRISP MULTIPLANE 2.5D SHOT (Smooth 24fps camera + 24fps organic bee flight + flapping wings) ---
            active_bg = bg_talk if (flower_mouth > 0.25 and ch_idx in (3, 5, 6)) else bg_closed
            if ch_idx in (1, 4, 8):
                pan_x, pan_y, zoom = -30.0 + u * 60.0, 5.0 - 10.0 * u, 1.03 + 0.04 * u
            elif ch_idx in (2, 10):
                pan_x, pan_y, zoom = -40.0 + u * 80.0, 10.0 - 20.0 * u, 1.04 + 0.04 * u
            elif ch_idx in (3, 6):
                pan_x, pan_y, zoom = 28.0 - u * 56.0, 3.0, 1.03 + 0.03 * u
            elif ch_idx == 5:
                pan_x, pan_y, zoom = (u - 0.5) * 14.0, -6.0 * u, 1.02 + 0.05 * u
            else:
                pan_x, pan_y, zoom = -20.0 + u * 40.0, -8.0 * u, 1.03 + 0.03 * u

            frame = multiplane_camera_frame(active_bg, depth, t, pan_x=pan_x, pan_y=pan_y, zoom=zoom, breeze_amp=breeze_amp)
            if mood in ("spring", "dawn", "poppy"):
                draw_sunbeams(frame, t, origin_x=0.16 if ch_idx % 2 == 1 else 0.82, strength=0.13)

            is_calm = ch_idx in (5, 7, 8, 9)

            if ch_idx == 5:
                # Lili hovers gently on the left FACING RIGHT (+1.0) listening to Wise Old Sunflower!
                lx = 400.0 + 28.0 * math.sin(t * 1.15)
                ly = 450.0 + 22.0 * math.cos(t * 1.85)
                vx, vy, facing, size = 0.0, 0.0, 1.0, 345.0
            elif ch_idx == 6:
                # Lili hovers gracefully upper-left FACING RIGHT (+1.0) sprinkling golden pollen onto daisies!
                lx = 430.0 + 62.0 * math.sin(t * 1.25)
                ly = 325.0 + 26.0 * math.cos(t * 2.15)
                vx, vy, facing, size = 40.0 * math.cos(t * 1.25), 0.0, 1.0, 340.0
            else:
                lx, ly, vx, vy = eval_flight_spline(flight_wps, t)
                ly += (14.0 if is_calm else 20.0) * math.sin(t * (2.6 if is_calm else 3.8))
                facing = 1.0 if vx >= -5.0 else -1.0
                size = 365.0 if ch_idx != 7 else 345.0

            # Supporting animated cast (all smooth 24fps + flapping!)
            if ch_idx == 1:
                bfx = 1520.0 - smootherstep(u) * 320.0
                bfy = 325.0 + 20.0 * math.sin(t * 3.8)
                base2d.composite_sprite(frame, actors["bee_friend"], bfx, bfy, 190.0, 4.0 * math.sin(t * 3.0), sx_mult=-1.0)
            elif ch_idx == 4:
                bx = 1480.0 - smootherstep(u) * 440.0
                by = 320.0 + 30.0 * math.sin(t * 4.2)
                flap = 0.62 + 0.38 * math.sin(t * 13.5) ** 2
                base2d.composite_sprite(frame, actors["butterfly_orange"], bx, by, 180.0, -5.0 * math.sin(t * 3.2), sx_mult=-flap)
            elif ch_idx == 7:
                # Purple butterfly follows right behind Lili toward the sunset meadow
                bx = lx - 255.0 + 24.0 * math.sin(t * 2.6)
                by = ly - 48.0 + 26.0 * math.cos(t * 3.2)
                flap = 0.60 + 0.40 * math.sin(t * 13.0) ** 2
                b_sp = actors["butterfly_purple"][1] if pap_mouth > 0.25 else actors["butterfly_purple"][0]
                base2d.composite_sprite(frame, b_sp, bx, by, 210.0, 5.0 * math.sin(t * 3.0), sx_mult=flap, tint=night_tint)

            if ch_idx == 9:
                draw_lantern_glow(frame, lx + 78.0, ly + 52.0, t, radius=310.0)

            # Live golden pollen slipstream behind Lili (extra sparkle in Ch06!)
            if fi % (1 if ch_idx == 6 else 2) == 0:
                offset_x = -60.0 if facing >= 0 else 60.0
                trail.append((lx + offset_x, ly + 32.0, t))
            draw_pollen_slipstream(frame, trail, t)

            composite_animated_lili(
                frame, lili_rig, lili_mouth, t, t_cel, lx, ly, size,
                bee_pitch_from_velocity(vx, vy, t, calm=is_calm),
                facing=facing,
                wing_hz=10.5 if is_calm else 13.5,
                tint=night_tint,
                blink_period=3.5,
            )

            draw_particles_24fps(frame, t, kind=particle_kind, count=36, seed=400 + ch_idx)
            if ch_idx == 9:
                draw_particles_24fps(frame, t, kind="fireflies", count=24, seed=909)

        frame = apply_ghibli_film_grade(frame, fi, mood=mood)
        if t < 0.45:
            frame *= smoothstep(0.0, 0.45, t)
        if t > dur - 0.45:
            frame *= (1.0 - smoothstep(dur - 0.45, dur, t))

        write_frame(proc, frame)

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg failed rendering chapter {ch_idx:02d} (rc={rc})")
    shutil.move(str(tmp_mp4), str(out_mp4))
    print(f"[OK] Chapter {ch_idx:02d} V2 saved -> {out_mp4.name}", flush=True)


# ---------------------------------------------------------------------------
# 3. Poetic Studio Ghibli French Ending (Silky Sub-Pixel Scroll + Flapping Lantern Lili)
# ---------------------------------------------------------------------------

def build_ending_credits_strip() -> Image.Image:
    col_w = 880
    entries = [
        ("L'Abeille Voyageuse", 68, True, (255, 246, 214), 26),
        ("Édition Film d'Animation Studio Ghibli", 32, False, (238, 224, 192), 68),

        ("ŒUVRE ORIGINALE", 26, True, (255, 214, 132), 14),
        ("Texte intégral et inédit", 30, False, (235, 232, 226), 10),
        ("P. SWILLE.V", 52, True, (255, 250, 238), 58),

        ("ÉDITEUR", 26, True, (255, 214, 132), 14),
        ("ANJOU ÉDITION", 48, True, (255, 250, 238), 14),
        ("http://anjou-edition-pour-les-nuls.ags49.fr", 26, False, (220, 224, 235), 14),
        ("Dépôt légal du 6 juillet 2020", 26, False, (215, 220, 230), 10),
        ("92 INPI — Courbevoie, France", 26, False, (215, 220, 230), 10),
        ("(Publication destinée à la jeunesse)", 24, False, (200, 206, 220), 64),

        ("MUSIQUE FRANÇAISE ORIGINALE", 26, True, (255, 214, 132), 16),
        ("Opening : « Envole-toi, Lili ! »", 32, False, (255, 248, 230), 14),
        ("Ending : « Sous les étoiles de la prairie »", 32, False, (255, 248, 230), 14),
        ("Composition locale ACE-Step 1.5", 24, False, (205, 210, 224), 60),

        ("DISTRIBUTION VOCALE", 26, True, (255, 214, 132), 16),
        ("La Narratrice  ·  Lili l'Abeille", 30, False, (248, 245, 238), 12),
        ("Le Vieux Tournesol  ·  Les Fleurs  ·  Le Papillon", 30, False, (248, 245, 238), 60),

        ("ANIMATION & RÉALISATION", 26, True, (255, 214, 132), 16),
        ("Peintures gouache 2D & Caméra multiplane 2.5D", 28, False, (242, 240, 234), 12),
        ("Animation cinéma — 24 images par seconde", 28, False, (242, 240, 234), 84),

        ("« Continue de rêver, continue d'explorer,", 34, False, (255, 238, 194), 12),
        ("et garde ton cœur ouvert aux merveilles de la vie. »", 34, False, (255, 238, 194), 68),
        ("— FIN —", 46, True, (255, 248, 222), 40),
    ]
    total_h = 260 + sum(sz + gap + 12 for _, sz, _, _, gap in entries)
    im = Image.new("RGBA", (col_w, total_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(im)
    y = 80
    for txt, sz, bold, col, gap in entries:
        fnt = load_font(sz, bold=bold)
        bbox = draw.textbbox((0, 0), txt, font=fnt)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x = (col_w - tw) // 2
        draw.text((x + 2, y + 3), txt, font=fnt, fill=(10, 12, 24, 175))
        draw.text((x, y), txt, font=fnt, fill=(*col, 255))
        y += th + gap
    return im


def render_ending(actors: dict, ending_wav: Path, out_mp4: Path) -> None:
    dur = float(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(ending_wav)],
            text=True,
        ).strip()
    )
    n_frames = int(round(dur * FPS))
    print(f"[ENDING V2] Rendering silky sub-pixel Ending + lantern Lili ({dur:.2f}s, {n_frames} frames)...", flush=True)

    bg_night, depth_night = load_ghibli_plate("ghibli_bg_09", sg.PROJECT_DIR / "assets" / "bgs" / "bg_09.jpg")
    credits_strip = build_ending_credits_strip()
    c_arr = np.array(credits_strip, dtype=np.float32) / 255.0
    strip_h, strip_w = c_arr.shape[:2]

    scrim = np.clip((_GRID_X / W - 0.42) / 0.16, 0.0, 1.0) * 0.46
    scrim = scrim[:, :, None].astype(np.float32)
    y_fade = np.clip(np.minimum(_GRID_Y / 110.0, (H - _GRID_Y) / 110.0), 0.0, 1.0)[:, :, None].astype(np.float32)

    tmp_mp4 = TMP_DIR / "11_ending_tmp.mp4"
    proc = open_ffmpeg_writer(tmp_mp4, ending_wav)
    x_off = W - strip_w - 70

    for fi in range(n_frames):
        t = fi / float(FPS)
        u = t / max(1e-4, dur)
        t_cel = quantize_time(fi, 3)

        frame = multiplane_camera_frame(bg_night, depth_night, t, pan_x=-14.0 + u * 28.0, pan_y=-10.0 * u, zoom=1.03 + 0.025 * u)

        # Left side: Lili with lantern FACING RIGHT (+1.0) toward the credits, serene 24fps figure-8 hover + soft flapping wings!
        lx = 460.0 + 36.0 * math.sin(t * 0.65)
        ly = 555.0 + 26.0 * math.sin(t * 1.15)
        draw_lantern_glow(frame, lx + 120.0, ly + 65.0, t, radius=360.0)
        composite_animated_lili(
            frame, actors["lili_lantern"], 0.0, t, t_cel, lx, ly, 425.0,
            2.2 * math.sin(t * 0.85), facing=1.0, wing_hz=9.5, tint=(0.94, 0.96, 1.04), blink_period=4.2,
        )

        draw_particles_24fps(frame, t, kind="stars", count=55, seed=911)
        draw_particles_24fps(frame, t, kind="fireflies", count=28, seed=912)

        frame = frame * (1.0 - scrim) + np.array([0.04, 0.05, 0.11], dtype=np.float32) * scrim

        # True sub-pixel bilinear vertical scroll (zero 1px staircase jitter!)
        scroll_u = smoothstep(0.03, 0.94, u)
        start_y = float(H - 60)
        end_y = float(-(strip_h - H // 2 - 90))
        cur_y = start_y + (end_y - start_y) * scroll_u
        M_scr = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, cur_y]], dtype=np.float32)
        vis_strip = cv2.warpAffine(c_arr, M_scr, (strip_w, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
        a = vis_strip[:, :, 3:4] * y_fade[:, x_off : x_off + strip_w, :]
        frame[:, x_off : x_off + strip_w, :] = frame[:, x_off : x_off + strip_w, :] * (1.0 - a) + vis_strip[:, :, :3] * a

        frame = apply_ghibli_film_grade(frame, fi, mood="night")
        if t < 1.0:
            frame *= smoothstep(0.0, 1.0, t)
        if t > dur - 1.8:
            frame *= (1.0 - smoothstep(dur - 1.8, dur, t))

        write_frame(proc, frame)

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg failed rendering Ending (rc={rc})")
    shutil.move(str(tmp_mp4), str(out_mp4))
    print(f"[OK] Ending V2 saved -> {out_mp4.name}", flush=True)


# ---------------------------------------------------------------------------
# Assembly & CLI
# ---------------------------------------------------------------------------

def assemble_full_film(segment_paths: list[Path], out_mp4: Path) -> None:
    concat_txt = TMP_DIR / "concat_ghibli.txt"
    lines = [f"file '{p.as_posix()}'" for p in segment_paths]
    concat_txt.write_text("\n".join(lines), encoding="utf-8")
    tmp_out = TMP_DIR / "full_ghibli_tmp.mp4"
    print(f"[ASSEMBLE] Concatenating {len(segment_paths)} segments into {out_mp4.name}...", flush=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-c:v", "copy", "-c:a", "copy", "-movflags", "+faststart",
            str(tmp_out),
        ],
        check=True,
    )
    shutil.move(str(tmp_out), str(out_mp4))
    print(f"[DONE] Studio Ghibli Master V2 ready: {out_mp4} ({out_mp4.stat().st_size / 1e6:.2f} MB)", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--opening-wav", type=Path, default=OST_DIR / "opening_final_48k.wav")
    parser.add_argument("--ending-wav", type=Path, default=OST_DIR / "ending_final_48k.wav")
    parser.add_argument("--chapters", nargs="*", type=int, default=[], help="Chapter indices (1..10) to render")
    parser.add_argument("--skip-opening", action="store_true")
    parser.add_argument("--skip-ending", action="store_true")
    parser.add_argument("--assemble", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    timings = json.loads((sg.PROJECT_DIR / "scripts" / "timings_multivoice.json").read_text(encoding="utf-8"))
    actors = load_all_actors()

    ckpt = sg.load_checkpoint()
    done_ch = ckpt.get("completed_items", {}).get("chapters_v2", {})

    op_mp4 = CHAPTERS_OUT / "00_opening.mp4"
    if not args.skip_opening:
        if args.force or not op_mp4.exists() or "00_opening" not in done_ch:
            if not sg.ensure_time_for(120, "Render Opening Ghibli V2"):
                return 2
            render_opening(actors, args.opening_wav, op_mp4)
            sg.mark_item_done("chapters_v2", "00_opening", {"file": str(op_mp4), "size_mb": round(op_mp4.stat().st_size / 1e6, 2)})
            sg.update_project_state_ghibli_section("Opening Studio Ghibli V2 (ailes battantes + vol fluide 24fps) rendu")

    target_chapters = args.chapters if args.chapters else list(range(1, 11))
    for ch in timings["chapters"]:
        idx = int(ch["index"])
        if idx not in target_chapters:
            continue
        key = f"ch_{idx:02d}"
        ch_mp4 = CHAPTERS_OUT / f"{key}.mp4"
        if not args.force and ch_mp4.exists() and key in done_ch:
            print(f"[SKIP] {key} V2 already rendered.", flush=True)
            continue
        if not sg.ensure_time_for(90, f"Render Ghibli V2 {key}"):
            return 2
        render_chapter_ghibli(ch, actors, ch_mp4)
        sg.mark_item_done("chapters_v2", key, {"file": str(ch_mp4), "size_mb": round(ch_mp4.stat().st_size / 1e6, 2)})
        sg.update_project_state_ghibli_section(f"Chapitre Ghibli V2 {idx:02d}/10 (mouvements corrigés) rendu")

    ed_mp4 = CHAPTERS_OUT / "11_ending.mp4"
    if not args.skip_ending:
        if args.force or not ed_mp4.exists() or "11_ending" not in done_ch:
            if not sg.ensure_time_for(120, "Render Ending Ghibli V2"):
                return 2
            render_ending(actors, args.ending_wav, ed_mp4)
            sg.mark_item_done("chapters_v2", "11_ending", {"file": str(ed_mp4), "size_mb": round(ed_mp4.stat().st_size / 1e6, 2)})
            sg.update_project_state_ghibli_section("Ending Studio Ghibli V2 (scroll sous-pixel + ailes battantes) rendu")

    if args.assemble:
        ordered = [op_mp4] + [CHAPTERS_OUT / f"ch_{i:02d}.mp4" for i in range(1, 11)] + [ed_mp4]
        missing = [p.name for p in ordered if not p.exists()]
        if missing:
            raise FileNotFoundError(f"Cannot assemble full film, missing segments: {missing}")
        assemble_full_film(ordered, FINAL_GHIBLI_MP4)
        sg.mark_item_done("chapters_v2", "FULL_GHIBLI_MASTER_V2", {"file": str(FINAL_GHIBLI_MP4), "size_mb": round(FINAL_GHIBLI_MP4.stat().st_size / 1e6, 2)})
        sg.update_project_state_ghibli_section(f"FILM COMPLET STUDIO GHIBLI V2 (MOUVEMENTS CORRIGÉS) TERMINÉ ({FINAL_GHIBLI_MP4.stat().st_size / 1e6:.2f} Mo)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
