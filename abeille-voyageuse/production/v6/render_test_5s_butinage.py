"""
render_test_5s_butinage.py — M3 Gate 1: 5.40s (162f, 1080p30 CFR) Reference Landing & Foraging Test
for L'Abeille Voyageuse V6.

Mandatory 5-Beat Acting Choreography:
  1. 0.00–1.10s (f 0–32)   Discovery & Deceleration: Hermite C2 flight arc (profile_r -> three_quarter_r
                           at wing-flare bank t=0.68s with consistent empty basket & tucked arm_r),
                           head turns & antennae perk ahead of torso, wing-angle flare deceleration.
  2. 1.10–1.90s (f 33–56)  Straightening & Leg Prep: Torso pitches upright, wings shift to hover-brake
                           with directional blur veil, legs/feet extend downward, basket hangs naturally.
  3. 1.90–2.70s (f 57–80)  Touchdown & Petal Flex: Crisp physical foot contact (foot_anchor=True locked
                           onto BendingPoppyFlower landing point), contact shadow tightens, damped petal
                           bend absorbs weight, torso/collar/hat/backpack squash & settle.
  4. 2.70–4.20s (f 81–125) Physical Pollen Harvest into Basket: Two clear full-body & arm transfer arcs:
                           torso leans forward (-22 deg) & arm_r reaches into glowing golden stamen anthers,
                           then sweeps back upright (+5 deg) & swings arm_r down over woven basket rim
                           as golden pollen pours in (basket_fill 0.0 -> 0.5 -> 1.0).
  5. 4.20–5.40s (f 126–161) Straightening & Satisfaction: Torso straightens proudly upright (+8 deg),
                           arm_r retracts cleanly to basket/side, warm head tilt (+9 deg), happy smile +
                           crisp non-ghosting cel blink (2f/2f/3f), antennae & hat flower settle.

Exclusively uses .venv packages (cv2, PIL, numpy, wave, ffmpeg/ffprobe, stdlib).
"""
from __future__ import annotations

import math
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]  # abeille-voyageuse/

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from audio_v6 import (
    AudioLayerSpec,
    export_dialogue_telemetry,
    master_loudnorm_two_pass,
    mix_multilayer_audio,
    synthesize_chime,
    synthesize_petal_rustle,
    synthesize_wing_flutter,
)
from lili_rig_v6 import (
    LiliArticulatedPoseV6,
    LiliRigV6,
    Spring1D,
    hermite_eval,
    natural_blink_curve,
    quantize_acting_clock,
)
from multiplane_v6 import (
    ArticulatedFlower,
    BendingPoppyFlower,
    CutsManifest,
    FPS,
    H,
    LivingSceneStage,
    SecondarySpriteActor,
    W,
    draw_pollen_slipstream,
    load_depth_map,
    load_rgb_1080p,
    load_rgba_f32,
    smootherstep,
)
from pose_library_v6 import PoseBankV6


@dataclass
class DriftingCloud:
    x0: float
    y: float
    width: float
    height: float
    speed_px_s: float
    opacity: float = 0.28
    tint: tuple[float, float, float] = (1.0, 0.98, 0.94)

SCENE_DIR = ROOT / "production" / "scenes" / "test_5s_butinage"
MASTERS_DIR = ROOT / "production" / "masters"
OUT_MP4 = MASTERS_DIR / "Test_Animation_5s_Butinage_1080p30.mp4"

DUR_S = 5.40
N_FRAMES = int(round(DUR_S * FPS))  # 162 frames exact


def _build_painterly_front_petal(pw: int = 620, ph: int = 260) -> np.ndarray:
    """
    Build a lush Studio Ghibli hand-painted crimson-scarlet front poppy petal RGBA
    with scalloped outer silhouette, concave upper bowl notch (revealing the stamen cup),
    delicate radial veins, sunlit upper-edge highlight, and soft cel ink border.
    """
    yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
    nx = (xx - pw * 0.48) / (pw * 0.45)
    ny = (yy - ph * 0.57) / (ph * 0.39)

    scallop = 0.05 * np.sin(nx * 5.0) + 0.025 * np.cos(nx * 9.5)
    bowl_dip = 0.28 * np.exp(-((nx - 0.16) / 0.52) ** 2) * np.clip(-ny + 0.38, 0.0, 1.0)
    dist = nx * nx + (ny + scallop + bowl_dip) ** 2

    alpha = np.clip((1.0 - dist) * 10.0, 0.0, 1.0)
    alpha = cv2.GaussianBlur(alpha, (5, 5), 1.1)

    radial_angle = np.arctan2(ny + 0.35, nx)
    veins = 0.055 * np.sin(radial_angle * 22.0) * np.clip(1.0 - dist * 0.5, 0.2, 1.0)
    depth_grad = np.clip(
        0.68 + 0.36 * np.sqrt(np.clip(dist, 0.0, 1.2))
        - 0.22 * np.exp(-((nx - 0.16) ** 2 + (ny + 0.35) ** 2) * 3.0),
        0.45,
        1.12,
    )
    sun_rim = np.clip(1.0 - abs(dist - 0.86) * 8.0, 0.0, 1.0) * np.clip(0.5 - ny, 0.0, 1.0) * 0.16

    r = np.clip(0.86 * depth_grad + veins * 0.8 + sun_rim, 0.0, 1.0)
    g = np.clip((0.15 + 0.07 * np.clip(dist, 0.0, 1.0)) * depth_grad + veins * 0.25 + sun_rim * 0.7, 0.0, 1.0)
    b = np.clip(0.11 * depth_grad + sun_rim * 0.3, 0.0, 1.0)

    rim_band = np.clip(1.0 - abs(dist - 0.96) * 16.0, 0.0, 1.0) * alpha
    r = r * (1.0 - 0.55 * rim_band) + 0.26 * (0.55 * rim_band)
    g = g * (1.0 - 0.55 * rim_band) + 0.05 * (0.55 * rim_band)
    b = b * (1.0 - 0.55 * rim_band) + 0.05 * (0.55 * rim_band)

    return np.stack([r, g, b, alpha], axis=2).astype(np.float32)


def _painterly_petal_patch(pw: int, ph: int, tilt_rad: float, base_col: tuple[float, float, float]) -> np.ndarray:
    """Create a single organically scalloped, gouache-shaded rear poppy petal RGBA."""
    yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
    cx, cy = pw * 0.5, ph * 0.55
    dx = xx - cx
    dy = yy - cy
    c, s = math.cos(tilt_rad), math.sin(tilt_rad)
    ux = (dx * c + dy * s) / (pw * 0.43)
    uy = (-dx * s + dy * c) / (ph * 0.42)

    ang = np.arctan2(uy, ux)
    scallop = 0.07 * np.sin(ang * 5.0 + 0.4) + 0.03 * np.cos(ang * 9.0)
    dist = ux * ux + (uy + scallop * np.clip(-uy + 0.5, 0.0, 1.0)) ** 2
    alpha = np.clip((1.0 - dist) * 9.0, 0.0, 1.0)
    alpha = cv2.GaussianBlur(alpha, (5, 5), 1.0)

    veins = 0.05 * np.sin(ang * 20.0) * np.clip(1.0 - dist * 0.4, 0.2, 1.0)
    shade = np.clip(0.65 + 0.42 * np.clip(-uy * 0.6 + 0.5, 0.0, 1.0) - 0.24 * np.exp(-((ux) ** 2 + (uy - 0.45) ** 2) * 3.0), 0.42, 1.15)
    rim_hi = np.clip(1.0 - abs(dist - 0.85) * 9.0, 0.0, 1.0) * np.clip(-uy + 0.2, 0.0, 1.0) * 0.14

    r = np.clip(base_col[0] * shade + veins * 0.7 + rim_hi, 0.0, 1.0)
    g = np.clip(base_col[1] * shade + veins * 0.25 + rim_hi * 0.65, 0.0, 1.0)
    b = np.clip(base_col[2] * shade + rim_hi * 0.30, 0.0, 1.0)

    ink = np.clip(1.0 - abs(dist - 0.96) * 15.0, 0.0, 1.0) * alpha
    r = r * (1.0 - 0.50 * ink) + 0.25 * (0.50 * ink)
    g = g * (1.0 - 0.50 * ink) + 0.05 * (0.50 * ink)
    b = b * (1.0 - 0.50 * ink) + 0.05 * (0.50 * ink)
    return np.stack([r, g, b, alpha], axis=2).astype(np.float32)


def _alpha_over(dst: np.ndarray, src: np.ndarray, x0: int, y0: int) -> None:
    dh, dw = dst.shape[:2]
    sh, sw = src.shape[:2]
    cx0, cy0 = max(0, x0), max(0, y0)
    cx1, cy1 = min(dw, x0 + sw), min(dh, y0 + sh)
    if cx1 <= cx0 or cy1 <= cy0:
        return
    sp = src[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0]
    dp = dst[cy0:cy1, cx0:cx1]
    sa = sp[:, :, 3:4]
    da = dp[:, :, 3:4]
    out_a = np.clip(sa + da * (1.0 - sa), 0.0, 1.0)
    denom = np.maximum(out_a, 1e-5)
    dp[:, :, :3] = (sp[:, :, :3] * sa + dp[:, :, :3] * da * (1.0 - sa)) / denom
    dp[:, :, 3:4] = out_a


def _build_painterly_cup_and_stamen_sprite() -> tuple[np.ndarray, tuple[float, float]]:
    """
    Build a rich Ghibli gouache rear poppy cup + velvety dark plum heart + scalloped seed pod
    + organically curved filaments + multi-toned shaded golden pollen anthers (zero flat ovals
    or lollipop sticks!).
    Returns `(sprite_rgba, (stamen_local_x, stamen_local_y))`.
    """
    cw, ch = 540, 290
    spr = np.zeros((ch, cw, 4), dtype=np.float32)

    # 1. Three overlapping gouache rear cup petals
    p_left = _painterly_petal_patch(245, 165, -0.22, (0.76, 0.14, 0.12))
    p_right = _painterly_petal_patch(255, 170, 0.20, (0.82, 0.17, 0.13))
    p_center = _painterly_petal_patch(240, 160, 0.02, (0.88, 0.20, 0.14))
    _alpha_over(spr, p_left, 48, 34)
    _alpha_over(spr, p_right, 232, 28)
    _alpha_over(spr, p_center, 150, 16)

    # 2. Feathered dark plum-burgundy velvety center throat + radial cup shadow
    yy, xx = np.mgrid[0:ch, 0:cw].astype(np.float32)
    scx, scy = 285.0, 134.0
    heart_d = ((xx - scx) / 74.0) ** 2 + ((yy - (scy + 12.0)) / 34.0) ** 2
    heart_a = cv2.GaussianBlur(np.clip((1.0 - heart_d) * 3.8, 0.0, 1.0), (15, 15), 4.0)
    heart_rgb = np.zeros((ch, cw, 3), dtype=np.float32)
    heart_grad = np.clip(1.0 - heart_d * 0.5, 0.4, 1.0)
    heart_rgb[:, :, 0] = 0.17 * heart_grad
    heart_rgb[:, :, 1] = 0.07 * heart_grad
    heart_rgb[:, :, 2] = 0.10 * heart_grad
    heart_rgba = np.concatenate([heart_rgb, heart_a[:, :, None]], axis=2)
    _alpha_over(spr, heart_rgba, 0, 0)

    # 3. Scalloped olive-sage seed pod capsule in middle of cup
    pod_d = ((xx - scx) / 27.0) ** 2 + ((yy - (scy + 2.0)) / 14.0) ** 2
    pod_a = cv2.GaussianBlur(np.clip((1.0 - pod_d) * 5.0, 0.0, 1.0), (5, 5), 1.0)
    pod_ang = np.arctan2(yy - (scy + 2.0), xx - scx)
    pod_rib = 0.06 * np.cos(pod_ang * 10.0)
    pod_shade = np.clip(1.05 - 0.35 * ((yy - (scy - 4.0)) / 16.0), 0.65, 1.15)
    pod_rgb = np.stack([
        np.clip(0.58 * pod_shade + pod_rib, 0.0, 1.0),
        np.clip(0.64 * pod_shade + pod_rib, 0.0, 1.0),
        np.clip(0.24 * pod_shade, 0.0, 1.0),
    ], axis=2)
    _alpha_over(spr, np.concatenate([pod_rgb, pod_a[:, :, None]], axis=2), 0, 0)

    # 4. Curved organic stamen filaments + painterly multi-toned golden pollen clusters
    fil_layer = np.zeros((ch, cw, 4), dtype=np.float32)
    rng = np.random.default_rng(1771)
    anther_pts: list[tuple[float, float, float]] = []
    for k in range(17):
        ang = -2.75 + k * 0.34 + float(rng.uniform(-0.04, 0.04))
        rx = 52.0 + float(rng.uniform(-6.0, 10.0))
        ry = 23.0 + float(rng.uniform(-3.0, 5.0))
        ax = scx + math.cos(ang) * rx
        ay = scy + math.sin(ang) * ry - 4.0
        # Curved quadratic Bezier filament from under pod out to anther
        bx = scx + math.cos(ang) * 18.0
        by = scy + math.sin(ang) * 8.0 + 4.0
        ctrl_x = 0.5 * (bx + ax) + math.sin(ang) * 6.0
        ctrl_y = 0.5 * (by + ay) - 6.0
        pts = []
        for s in range(9):
            u = s / 8.0
            px = (1 - u) ** 2 * bx + 2 * (1 - u) * u * ctrl_x + u ** 2 * ax
            py = (1 - u) ** 2 * by + 2 * (1 - u) * u * ctrl_y + u ** 2 * ay
            pts.append([int(round(px)), int(round(py))])
        cv2.polylines(fil_layer, [np.array(pts, dtype=np.int32).reshape((-1, 1, 2))], False, (0.24, 0.14, 0.14, 0.88), 2, lineType=cv2.LINE_AA)
        anther_pts.append((ax, ay, float(rng.uniform(6.2, 8.8))))

    fil_layer = cv2.GaussianBlur(fil_layer, (3, 3), 0.5)
    _alpha_over(spr, fil_layer, 0, 0)

    # Shaded gouache golden anthers + warm golden pollen dust halo
    anther_layer = np.zeros((ch, cw, 4), dtype=np.float32)
    for ax, ay, rad in anther_pts:
        x0, y0 = max(0, int(ax - rad * 2.2)), max(0, int(ay - rad * 2.2))
        x1, y1 = min(cw, int(ax + rad * 2.2) + 1), min(ch, int(ay + rad * 2.2) + 1)
        yy_a, xx_a = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        d = ((xx_a - ax) / (rad * 1.15)) ** 2 + ((yy_a - ay) / (rad * 0.82)) ** 2
        a = np.clip((1.0 - d) * 3.5, 0.0, 1.0)
        hi = np.clip(1.0 - (((xx_a - (ax - rad * 0.28)) / (rad * 0.55)) ** 2 + ((yy_a - (ay - rad * 0.28)) / (rad * 0.45)) ** 2), 0.0, 1.0)
        sh = np.clip(0.82 - 0.30 * ((yy_a - ay) / max(1.0, rad)), 0.55, 1.05)
        patch = anther_layer[y0:y1, x0:x1]
        rgb = np.stack([
            np.clip(0.98 * sh + 0.08 * hi, 0.0, 1.0),
            np.clip(0.76 * sh + 0.22 * hi, 0.0, 1.0),
            np.clip(0.18 * sh + 0.44 * hi, 0.0, 1.0),
        ], axis=2)
        patch[:, :, :3] = patch[:, :, :3] * (1.0 - a[:, :, None]) + rgb * a[:, :, None]
        patch[:, :, 3] = np.maximum(patch[:, :, 3], a)

    anther_layer = cv2.GaussianBlur(anther_layer, (3, 3), 0.65)
    _alpha_over(spr, anther_layer, 0, 0)
    return spr, (scx, scy)


def _draw_painterly_cup_and_stamen(
    canvas: np.ndarray,
    cup_sprite: np.ndarray,
    stamen_local: tuple[float, float],
    petal_cx: float,
    petal_cy: float,
    petal_w: float,
    bend_px: float,
    pollen_glow: float = 1.0,
) -> tuple[float, float]:
    """Composite the pre-shaded Ghibli gouache rear poppy cup & golden stamen cleanly behind the front bowl lip."""
    target_stamen_x = petal_cx + petal_w * 0.21
    target_stamen_y = petal_cy - 68.0 + bend_px * 0.22
    x0 = int(round(target_stamen_x - stamen_local[0]))
    y0 = int(round(target_stamen_y - stamen_local[1]))

    sh, sw = cup_sprite.shape[:2]
    cx0, cy0 = max(0, x0), max(0, y0)
    cx1, cy1 = min(W, x0 + sw), min(H, y0 + sh)
    if cx1 > cx0 and cy1 > cy0:
        sp = cup_sprite[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0]
        a = sp[:, :, 3:4]
        rgb = np.clip(sp[:, :, :3] * np.array([1.0, min(1.06, 0.96 + 0.04 * pollen_glow), 1.0], dtype=np.float32), 0.0, 1.0)
        canvas[cy0:cy1, cx0:cx1] = canvas[cy0:cy1, cx0:cx1] * (1.0 - a) + rgb * a

    return target_stamen_x, target_stamen_y


def _prepare_clean_pose_bank() -> tuple[PoseBankV6, np.ndarray, np.ndarray, np.ndarray]:
    """
    Load PoseBankV6 and prepare memory-only cleanups (zero edits to M1 disk files!):
      1. Clean stray white daisy-petal border sliver from `three_quarter_r.parts["leg_r"]` if present.
      2. Keep `three_quarter_r` and `profile_r` baskets clean so empty -> full progression stays coherent.
      3. Ensure `arm_r` has zero detached floating pollen crumbs in non-harvest beats (guard in case
         any residual particles exist, while using M1's updated `arm_r.png` directly).
    """
    bank = PoseBankV6()
    tqr = bank.get_orientation("three_quarter_r", "default")
    pr = bank.get_orientation("profile_r", "default")

    leg_r = tqr.parts["leg_r"].copy()
    fade_w = np.ones((leg_r.shape[1],), dtype=np.float32)
    fade_w[484:490] = np.linspace(1.0, 0.0, 6, dtype=np.float32)
    fade_w[490:] = 0.0
    leg_r[:, :, 3] *= fade_w[None, :]
    tqr.parts["leg_r"] = leg_r

    full_basket_tqr = tqr.parts["basket"].copy()
    full_basket_pr = pr.parts["basket"].copy()
    clean_arm_r = tqr.parts["arm_r"].copy()
    # Keep only the main connected arm component (remove any tiny disconnected 2-3px specks)
    arm_mask = (clean_arm_r[:, :, 3] > 0.08).astype(np.uint8)
    n_lbl, lbls, stats, _ = cv2.connectedComponentsWithStats(arm_mask, connectivity=8)
    if n_lbl > 2:
        main_lbl = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        clean_arm_r[:, :, 3] *= (lbls == main_lbl).astype(np.float32)
    return bank, full_basket_tqr, full_basket_pr, clean_arm_r


def _apply_basket_fill_level(full_basket: np.ndarray, fill_level: float) -> np.ndarray:
    """
    Interpolate basket interior cleanly from empty woven bottom (fill=0.0) to full golden pollen
    mound (fill=1.0) strictly inside the basket bowl (below the handle!).
    """
    fill = max(0.0, min(1.0, float(fill_level)))
    if fill >= 0.98:
        return full_basket

    h, w = full_basket.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = 566.0, 792.0
    rx, ry = 56.0, 22.0
    bowl_d = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
    bowl_mask = np.clip((1.0 - bowl_d) * 3.5, 0.0, 1.0)
    r, g, b, a = full_basket[:, :, 0], full_basket[:, :, 1], full_basket[:, :, 2], full_basket[:, :, 3]
    is_gold = np.clip((r - b - 0.18) / 0.25, 0.0, 1.0) * (a > 0.3).astype(np.float32)
    pollen_mask = (bowl_mask * is_gold)[:, :, None]

    empty_rgb = np.stack([
        np.full((h, w), 0.38, dtype=np.float32),
        np.full((h, w), 0.23, dtype=np.float32),
        np.full((h, w), 0.12, dtype=np.float32),
    ], axis=2)

    reveal = np.clip(fill * 1.15 - np.clip(1.0 - (yy - (cy - ry)) / (2.0 * ry), 0.0, 1.0) * (1.0 - fill), 0.0, 1.0)[:, :, None]
    out = full_basket.copy()
    out[:, :, :3] = full_basket[:, :, :3] * (1.0 - pollen_mask * (1.0 - reveal)) + empty_rgb * (pollen_mask * (1.0 - reveal))
    return out


def _apply_paw_pollen_glow(clean_arm_r: np.ndarray, carry_amt: float) -> np.ndarray:
    """Subtly highlight golden pollen grains on Lili's right paw during stamen-to-basket return swing."""
    if carry_amt <= 0.02:
        return clean_arm_r
    out = clean_arm_r.copy()
    h, w = out.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    # Paw tip cluster around (788, 616) in 1024-ref space
    d = ((xx - 788.0) / 14.0) ** 2 + ((yy - 616.0) / 12.0) ** 2
    m = (np.clip((1.0 - d) * 2.2, 0.0, 1.0) * carry_amt)[:, :, None]
    gold = np.array([1.0, 0.85, 0.22], dtype=np.float32)
    out[:, :, :3] = out[:, :, :3] * (1.0 - m * 0.85) + gold * (m * 0.85)
    out[:, :, 3:4] = np.maximum(out[:, :, 3:4], m * 0.90)
    return out


def _build_meadow_plate() -> tuple[np.ndarray, np.ndarray, list[tuple[np.ndarray, float, float, float, float]]]:
    """Load canonical meadow plate (`ghibli_bg_03.png` + `ghibli_bg_03_depth.png`) & soft foreground framing clusters."""
    plate_path = ROOT / "ghibli_film" / "keyframes" / "ghibli_bg_03.png"
    depth_path = ROOT / "ghibli_film" / "depth_maps" / "ghibli_bg_03_depth.png"
    full_rgb = load_rgb_1080p(plate_path)
    full_dp = load_depth_map(depth_path)

    x0, x1 = int(round(W * 0.44)), W
    y0, y1 = int(round(H * 0.04)), int(round(H * 0.60))
    crop_rgb = cv2.resize(full_rgb[y0:y1, x0:x1], (W, H), interpolation=cv2.INTER_CUBIC)
    crop_dp = cv2.resize(full_dp[y0:y1, x0:x1], (W, H), interpolation=cv2.INTER_LINEAR)
    crop_rgb = np.clip(crop_rgb * np.array([1.02, 1.01, 0.99], dtype=np.float32) + 0.008, 0.0, 1.0)

    fg_elems: list[tuple[np.ndarray, float, float, float, float]] = []
    for box_norm, fx, fy, fw, sw_amp in (
        ((0.02, 0.72, 0.22, 0.99), 115.0, 995.0, 310.0, 10.0),
        ((0.79, 0.72, 0.98, 0.99), 1815.0, 990.0, 300.0, -11.0),
    ):
        bx0, by0, bx1, by1 = int(box_norm[0] * W), int(box_norm[1] * H), int(box_norm[2] * W), int(box_norm[3] * H)
        patch = full_rgb[by0:by1, bx0:bx1].copy()
        ph, pw = patch.shape[:2]
        yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
        ell = np.clip(1.0 - (((xx - pw * 0.5) / (pw * 0.46)) ** 2 + ((yy - ph * 0.52) / (ph * 0.46)) ** 2), 0.0, 1.0)
        alpha = cv2.GaussianBlur(np.clip(ell * 1.9, 0.0, 1.0), (0, 0), 10.0) * 0.78
        rgb_b = cv2.GaussianBlur(patch, (0, 0), 9.5)
        fg_elems.append((np.concatenate([rgb_b, alpha[:, :, None]], axis=2), fx, fy, fw, sw_amp))

    return crop_rgb, crop_dp, fg_elems


def _build_audio() -> Path:
    """Synthesize and master 48 kHz stereo PCM audio locked strictly to 5.40s (`-16 LUFS`, `TP <= -1.0 dBTP`)."""
    SCENE_DIR.mkdir(parents=True, exist_ok=True)
    wing_wav = SCENE_DIR / "sfx_wing_flutter.wav"
    touch_wav = SCENE_DIR / "sfx_petal_touch.wav"
    scoop_wav = SCENE_DIR / "sfx_pollen_scoop.wav"
    chime_wav = SCENE_DIR / "sfx_pollen_chime.wav"
    raw_mix = SCENE_DIR / "raw_mix_48k.wav"
    master_wav = SCENE_DIR / "master_48k.wav"

    synthesize_wing_flutter(wing_wav, dur=2.05, wing_hz=136.0)
    synthesize_petal_rustle(touch_wav, dur=0.75)
    synthesize_petal_rustle(scoop_wav, dur=0.65)
    synthesize_chime(chime_wav, variant="magic", dur=2.35)

    bgm_mp3 = ROOT / "assets" / "audio" / "bgm_meadow.mp3"
    breeze_mp3 = ROOT / "assets" / "audio" / "sfx_breeze.mp3"

    layers = [
        AudioLayerSpec(bgm_mp3, delay_s=0.0, offset_s=3.5, duration_s=DUR_S, gain=0.40, loop=True, fade_in_s=0.35, fade_out_s=0.45),
        AudioLayerSpec(breeze_mp3, delay_s=0.0, offset_s=0.0, duration_s=DUR_S, gain=0.22, loop=True, fade_in_s=0.25, fade_out_s=0.40),
        AudioLayerSpec(wing_wav, delay_s=0.0, duration_s=2.00, gain=0.48, fade_in_s=0.10, fade_out_s=0.45),
        AudioLayerSpec(touch_wav, delay_s=1.88, gain=0.58),
        AudioLayerSpec(scoop_wav, delay_s=2.85, gain=0.44),
        AudioLayerSpec(scoop_wav, delay_s=3.58, gain=0.42),
        AudioLayerSpec(chime_wav, delay_s=2.95, duration_s=2.30, gain=0.48, fade_out_s=0.35),
    ]

    mix_multilayer_audio(layers, duration_s=DUR_S, out_wav=raw_mix, duck_bgm_on_voice=False)
    stats = master_loudnorm_two_pass(
        raw_mix,
        master_wav,
        target_i=-16.0,
        target_tp=-1.0,
        exact_duration_s=DUR_S,
    )
    print(f"  [AUDIO] Mastered {master_wav.name}: {stats['output_stats']} (dur={stats['duration_s']:.4f}s)", flush=True)
    export_dialogue_telemetry([], N_FRAMES, fps=FPS, out_path=SCENE_DIR / "dialogue_telemetry.json")
    return master_wav


def main() -> int:
    SCENE_DIR.mkdir(parents=True, exist_ok=True)
    MASTERS_DIR.mkdir(parents=True, exist_ok=True)

    print(f"=== M3 GATE 1 RENDER: Test_Animation_5s_Butinage_1080p30 ({DUR_S:.2f}s, {N_FRAMES}f @ {FPS}fps) ===", flush=True)
    master_wav = _build_audio()

    pose_bank, full_basket_tqr, full_basket_pr, clean_arm_r = _prepare_clean_pose_bank()
    tqr_assets = pose_bank.get_orientation("three_quarter_r", "default")
    pr_assets = pose_bank.get_orientation("profile_r", "default")
    rig = LiliRigV6(pose_bank)

    # Keep profile_r basket empty & consistent across the t=0.68s turn
    pr_assets.parts["basket"] = _apply_basket_fill_level(full_basket_pr, 0.0)

    bg_rgb, dp_map, fg_elems = _build_meadow_plate()
    cup_sprite, stamen_local = _build_painterly_cup_and_stamen_sprite()

    clouds = [
        DriftingCloud(x0=280.0, y=135.0, width=380.0, height=90.0, speed_px_s=18.0, opacity=0.26),
        DriftingCloud(x0=980.0, y=105.0, width=440.0, height=105.0, speed_px_s=14.0, opacity=0.22),
        DriftingCloud(x0=1560.0, y=165.0, width=320.0, height=80.0, speed_px_s=21.0, opacity=0.24),
    ]
    birds = [
        (320.0, 175.0, 42.0, 0.72, 0.2),
        (385.0, 198.0, 38.0, 0.62, 1.5),
        (1340.0, 145.0, 34.0, 0.56, 2.7),
    ]
    mid_flowers = [
        ArticulatedFlower(240.0, 1110.0, stem_height=210.0, corolla_radius=42.0, sway_phase=0.2, sway_freq=1.45, sway_amp_px=12.0, kind="poppy"),
        ArticulatedFlower(420.0, 1125.0, stem_height=165.0, corolla_radius=34.0, sway_phase=1.3, sway_freq=1.70, sway_amp_px=10.0, kind="poppy"),
        ArticulatedFlower(640.0, 1130.0, stem_height=150.0, corolla_radius=31.0, sway_phase=2.4, sway_freq=1.60, sway_amp_px=9.0, kind="poppy"),
        ArticulatedFlower(1490.0, 1120.0, stem_height=220.0, corolla_radius=44.0, sway_phase=0.8, sway_freq=1.50, sway_amp_px=13.0, kind="poppy"),
        ArticulatedFlower(1685.0, 1105.0, stem_height=190.0, corolla_radius=38.0, sway_phase=2.0, sway_freq=1.65, sway_amp_px=11.0, kind="poppy"),
    ]

    bfly_path = ROOT / "assets" / "anime_2d" / "butterfly_orange_hd.png"
    bfly_actor = SecondarySpriteActor(load_rgba_f32(bfly_path)) if bfly_path.exists() else None

    stage = LivingSceneStage(
        bg_rgb=bg_rgb,
        depth_map=dp_map,
        mood="poppy",
        clouds=clouds,
        birds=birds,
        midground_flowers=mid_flowers,
        fg_elements=fg_elems,
    )

    HERO_STEM_X = 1090.0
    HERO_STEM_Y = 1155.0
    HERO_RECEPT_X = 1090.0
    HERO_RECEPT_Y = 815.0
    poppy_hero = BendingPoppyFlower(
        stem_base_x=HERO_STEM_X,
        stem_base_y=HERO_STEM_Y,
        receptacle_x=HERO_RECEPT_X,
        receptacle_y=HERO_RECEPT_Y,
        petal_width=640.0,
        petal_rgba=_build_painterly_front_petal(),
    )

    dt = 1.0 / float(FPS)
    tilt_sp = Spring1D(omega=10.5, zeta=0.58, value=-11.0)
    ant_l_sp = Spring1D(omega=14.0, zeta=0.45, value=-8.0)
    ant_r_sp = Spring1D(omega=14.5, zeta=0.45, value=-9.0)
    hat_dy_sp = Spring1D(omega=15.0, zeta=0.48, value=0.0)
    hat_tilt_sp = Spring1D(omega=12.5, zeta=0.50, value=0.0)
    flower_sp = Spring1D(omega=13.0, zeta=0.42, value=-5.0)
    collar_dy_sp = Spring1D(omega=16.0, zeta=0.52, value=0.0)
    collar_sq_sp = Spring1D(omega=16.0, zeta=0.52, value=1.0)
    pack_dy_sp = Spring1D(omega=13.0, zeta=0.48, value=0.0)
    pack_tilt_sp = Spring1D(omega=11.5, zeta=0.50, value=0.0)
    basket_dy_sp = Spring1D(omega=14.0, zeta=0.44, value=0.0)
    basket_tilt_sp = Spring1D(omega=11.0, zeta=0.46, value=0.0)

    wing_phase = 0.0
    pollen_trail: list[tuple[float, float, float]] = []
    cuts = CutsManifest(fps=FPS, total_frames=N_FRAMES)

    touch_x_nom = HERO_RECEPT_X - 640.0 * 0.04
    touch_y_nom = HERO_RECEPT_Y - 26.0

    flight_keys = [
        (0.00,  210.0, 495.0),
        (0.55,  550.0, 625.0),
        (1.10,  895.0, 685.0),
        (1.55, 1020.0, 745.0),
        (1.90, touch_x_nom, touch_y_nom - 2.0),
    ]

    tmp_mp4 = SCENE_DIR / "test_5s_butinage.tmp.mp4"
    ff_cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(master_wav),
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", str(FPS),
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart",
        str(tmp_mp4),
    ]
    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    prev_foot_x, prev_foot_y = 210.0, 495.0

    for fi in range(N_FRAMES):
        t = fi / float(FPS)
        q_fi = quantize_acting_clock(fi, 2)
        t_act = q_fi / float(FPS)

        cam_u = smootherstep(min(1.0, t / 4.40))
        pan_x = -26.0 + 44.0 * cam_u
        pan_y = -8.0 + 22.0 * cam_u
        zoom = 1.02 + 0.08 * cam_u

        poppy_hero.stem_base_x = HERO_STEM_X - pan_x * 0.90
        poppy_hero.stem_base_y = HERO_STEM_Y - pan_y * 0.70
        poppy_hero.receptacle_x = HERO_RECEPT_X - pan_x * 0.90
        poppy_hero.receptacle_y = HERO_RECEPT_Y - pan_y * 0.70

        if t < 1.90:
            load_w = 0.0
        else:
            u_land = min(1.0, (t - 1.90) / 0.12)
            harvest_shift = 0.12 * math.sin(max(0.0, t - 2.70) * 3.8) if 2.70 <= t < 4.20 else 0.0
            load_w = u_land * (0.95 + harvest_shift)

        bend_px, sway_px = poppy_hero.step_physics(load_w, t, dt=dt)
        poppy_hero.update_pollen_burst(dt=dt)

        frame = stage.render_backdrop(t, pan_x=pan_x, pan_y=pan_y, zoom=zoom, breeze_amp=0.50)

        if bfly_actor is not None:
            bx = 345.0 - pan_x * 0.85 + 65.0 * math.sin(t * 0.95)
            by = 590.0 - pan_y * 0.70 + 38.0 * math.cos(t * 1.45)
            bfly_actor.draw(
                frame, bx, by, target_w=112.0, t=t,
                angle_deg=12.0 * math.cos(t * 0.95),
                facing=1.0 if math.cos(t * 0.95) >= 0 else -1.0,
                flap_hz=4.4,
            )

        geom_now = poppy_hero.geometry_at(bend_px, sway_px)
        land_x, land_y = geom_now["landing_pos"]
        petal_cx, petal_cy = geom_now["petal_center"]

        if t < 1.30:
            shadow_s = 0.0
        elif t < 1.90:
            shadow_s = 0.65 * smootherstep((t - 1.30) / 0.60)
        else:
            shadow_s = 0.65 + 0.35 * min(1.0, (t - 1.90) / 0.14)

        pollen_glow = 1.0 + 0.18 * math.sin(t * 5.0) if 2.70 <= t <= 4.20 else 1.0

        # Draw stem, front bending petal & contact shadow, then painterly Ghibli cup & golden stamen
        poppy_hero.draw_flower_body(
            frame,
            bend_px=bend_px,
            sway_px=sway_px,
            contact_shadow_strength=shadow_s,
            pollen_glow=pollen_glow,
        )
        stamen_x, stamen_y = _draw_painterly_cup_and_stamen(
            frame,
            cup_sprite=cup_sprite,
            stamen_local=stamen_local,
            petal_cx=petal_cx,
            petal_cy=petal_cy,
            petal_w=poppy_hero.petal_width,
            bend_px=bend_px,
            pollen_glow=pollen_glow,
        )

        # --- Determine Orientation & Trajectory (On 1s) + Body Acting (On 2s via t_act) ---
        paw_carry_amt = 0.0
        if t < 1.10:
            # BEAT 1: Discovery & Deceleration (0.00–1.10s)
            u1 = t / 1.10
            fx, fy, vx, vy = hermite_eval(flight_keys, t)
            fx += (land_x - touch_x_nom) * smootherstep(max(0.0, (t - 0.60) / 0.50))
            fy += (land_y - touch_y_nom) * smootherstep(max(0.0, (t - 0.60) / 0.50))

            # Time orientation turn right inside energetic wing-flare bank at t=0.68s
            orientation = "profile_r" if t < 0.68 else "three_quarter_r"
            if orientation == "profile_r":
                fx += 14.0

            scale_px = 330.0 + 90.0 * smootherstep(u1)
            # Wing-flare peak around t=0.68s during deceleration turn
            wing_flare = math.exp(-((t - 0.68) / 0.16) ** 2)
            wing_hz = 6.0 - 1.4 * smootherstep(u1) + 1.2 * wing_flare
            wing_blur = 0.78 - 0.30 * smootherstep(u1) + 0.18 * wing_flare
            squash_y = 1.0 - 0.03 * wing_flare

            u1_act = min(1.0, t_act / 1.10)
            head_tilt = 5.0 * smootherstep(max(0.0, (u1_act - 0.25) / 0.75))
            head_nod = -6.0 * smootherstep(max(0.0, (u1_act - 0.20) / 0.80))
            torso_lean = -12.0 + 4.0 * smootherstep(max(0.0, (u1_act - 0.50) / 0.50))
            torso_sq = 1.0
            # Keep arm_r tucked naturally on basket/side during flight & turn (no jutting arm!)
            arm_l_deg, arm_r_deg = 12.0, -72.0
            arm_l_ext, arm_r_ext = 0.0, -3.6
            leg_l_deg, leg_r_deg = 22.0, 24.0
            leg_l_ext, leg_r_ext = -0.35, -0.35
            basket_target_tilt = -6.0
            basket_target_dy = 0.0
            basket_fill = 0.0
            mouth_viseme = "closed"
            blink_amt = natural_blink_curve(t, [0.48], fps=FPS)
            tilt_target = max(-11.0, min(11.0, -vx * 0.011 + vy * 0.012 + 4.0 * wing_flare))
            ant_target = 10.0 * smootherstep(max(0.0, (u1 - 0.30) / 0.70)) - 6.0

        elif t < 1.90:
            # BEAT 2: Straightening & Leg Prep (1.10–1.90s)
            u2 = (t - 1.10) / 0.80
            u2_act = max(0.0, min(1.0, (t_act - 1.10) / 0.80))
            fx, fy, vx, vy = hermite_eval(flight_keys, t)
            fx += (land_x - touch_x_nom)
            fy += (land_y - touch_y_nom)
            orientation = "three_quarter_r"
            scale_px = 420.0 + 18.0 * smootherstep(u2)
            wing_hz = 4.6 - 1.2 * smootherstep(u2)
            wing_blur = 0.46 - 0.22 * smootherstep(u2)
            squash_y = 1.0 + 0.03 * math.sin(u2 * math.pi)

            torso_lean = -8.0 + 10.0 * smootherstep(u2_act)
            torso_sq = 1.0
            head_tilt = 5.0 - 3.0 * smootherstep(u2_act)
            head_nod = -6.0 + 8.0 * smootherstep(u2_act)
            arm_l_deg, arm_r_deg = 8.0 - 8.0 * u2_act, -72.0 - 2.0 * u2_act
            arm_l_ext, arm_r_ext = 0.0, -3.6
            leg_l_deg = 22.0 - 32.0 * smootherstep(u2_act)
            leg_r_deg = 24.0 - 18.0 * smootherstep(u2_act)
            leg_l_ext = -0.35 + 1.20 * smootherstep(u2_act)
            leg_r_ext = -0.35 + 1.20 * smootherstep(u2_act)
            basket_target_tilt = -5.0 + 7.0 * smootherstep(u2_act)
            basket_target_dy = 0.0
            basket_fill = 0.0
            mouth_viseme = "closed"
            blink_amt = 0.0
            tilt_target = 3.0 * (1.0 - smootherstep(u2))
            ant_target = 6.0 - 4.0 * smootherstep(u2)

        elif t < 2.70:
            # BEAT 3: Touchdown & Petal Flex (1.90–2.70s)
            u3 = (t - 1.90) / 0.80
            u3_act = max(0.0, min(1.0, (t_act - 1.90) / 0.80))
            fx, fy = land_x, land_y
            orientation = "three_quarter_r"
            scale_px = 438.0
            wing_hz = 2.6 * (1.0 - smootherstep(min(1.0, u3 / 0.65)))
            wing_blur = 0.22 * (1.0 - smootherstep(min(1.0, u3 / 0.55)))

            impact_env = math.exp(-u3 * 4.8) * math.sin(u3 * math.pi * 2.4)
            squash_y = 1.0 - 0.11 * max(0.0, math.sin(min(1.0, u3 / 0.35) * math.pi)) + 0.03 * impact_env
            torso_sq = 1.0 - 0.08 * math.exp(-u3 * 5.2) * math.sin(u3 * math.pi * 2.2)

            torso_lean = 2.0 - 4.0 * math.exp(-u3_act * 4.0) * math.sin(u3_act * math.pi * 1.5)
            head_tilt = 2.0 + 3.0 * smootherstep(max(0.0, (u3_act - 0.35) / 0.65))
            head_nod = 2.0 + 4.0 * math.exp(-u3_act * 4.5) * math.sin(u3_act * math.pi)
            arm_l_deg, arm_r_deg = -4.0 * math.sin(u3_act * math.pi), -74.0 + 4.0 * smootherstep(max(0.0, (u3_act - 0.6) / 0.4))
            arm_l_ext, arm_r_ext = 0.0, -3.6 + 0.4 * smootherstep(max(0.0, (u3_act - 0.6) / 0.4))
            leg_l_deg = -10.0 + 10.0 * smootherstep(min(1.0, u3_act / 0.55))
            leg_r_deg = 6.0 - 6.0 * smootherstep(min(1.0, u3_act / 0.55))
            leg_l_ext = 0.85 - 0.95 * smootherstep(min(1.0, u3_act / 0.45))
            leg_r_ext = 0.85 - 0.95 * smootherstep(min(1.0, u3_act / 0.45))
            basket_target_tilt = 6.0 * math.sin(u3 * math.pi * 2.0) * math.exp(-u3 * 3.0)
            basket_target_dy = 0.0
            basket_fill = 0.0
            mouth_viseme = "closed"
            blink_amt = natural_blink_curve(t, [2.42], fps=FPS)
            tilt_target = -2.5 * math.exp(-u3 * 4.0) * math.sin(u3 * 8.0)
            ant_target = 5.0 * math.sin(u3 * 6.5) * math.exp(-u3 * 2.5)

        elif t < 4.20:
            # BEAT 4: Physical Pollen Harvest into Basket (2.70–4.20s)
            # Two complete full-body + arm transfer cycles:
            #   0.00..0.44: lean deeply forward (-22 deg) & reach arm_r into stamen anthers
            #   0.44..0.88: pull upright (+5 deg) & sweep arm_r down over woven basket rim to deposit!
            u4 = (t - 2.70) / 1.50
            u4_act = max(0.0, min(1.0, (t_act - 2.70) / 1.50))
            fx, fy = land_x, land_y
            orientation = "three_quarter_r"
            scale_px = 438.0
            wing_hz = 0.0
            wing_blur = 0.0

            cyc_idx = 0 if u4_act < 0.50 else 1
            cyc_p = (u4_act * 2.0) % 1.0
            if cyc_p < 0.44:
                # Reach into golden stamen
                k = smootherstep(cyc_p / 0.44)
                reach = k
                deposit = 0.0
                paw_carry_amt = max(0.0, (k - 0.65) / 0.35)
            elif cyc_p < 0.88:
                # Sweep back from stamen over woven basket rim
                k = smootherstep((cyc_p - 0.44) / 0.44)
                reach = 1.0 - k
                deposit = k
                paw_carry_amt = 1.0 - max(0.0, (k - 0.60) / 0.40)
            else:
                # Settle / anticipation for next scoop or Beat 5
                k = smootherstep((cyc_p - 0.88) / 0.12)
                reach = 0.0
                deposit = 1.0 - k * 0.6
                paw_carry_amt = 0.0

            squash_y = 0.96 + 0.04 * deposit
            torso_sq = 0.96 + 0.04 * deposit
            # Big unmistakable torso arc: -22 deg forward bow at stamen -> +5 deg upright at basket!
            torso_lean = 3.0 - 25.0 * reach + 3.0 * deposit
            head_tilt = -5.0 * reach + 4.0 * deposit
            head_nod = 2.0 - 9.0 * reach + 5.0 * deposit

            # Big unmistakable arm arc: reaches into stamen (-10 deg, ext=+3.8) -> swings onto basket rim (-74 deg, ext=-3.6)
            arm_r_deg = -70.0 + 60.0 * reach - 4.0 * deposit
            arm_r_ext = -3.2 + 7.0 * reach - 0.4 * deposit
            arm_l_deg = 10.0 * reach - 4.0 * deposit
            arm_l_ext = 0.5 * reach
            leg_l_deg, leg_r_deg = 0.0, 0.0
            leg_l_ext, leg_r_ext = -0.10, -0.10

            # Basket lifts slightly to receive pollen; fill steps 0.0 -> 0.50 -> 1.00 during deposits!
            cyc_cont = (u4 * 2.0) % 1.0
            c_idx_cont = 0 if u4 < 0.50 else 1
            dep_prog = smootherstep(max(0.0, min(1.0, (cyc_cont - 0.48) / 0.36)))
            basket_fill = min(1.0, (0.50 * c_idx_cont) + 0.50 * dep_prog)
            basket_target_tilt = -5.0 * reach + 13.0 * deposit
            basket_target_dy = -14.0 * deposit

            mouth_viseme = "closed"
            blink_amt = natural_blink_curve(t, [3.22], fps=FPS)
            tilt_target = -3.0 * reach + 2.0 * deposit
            ant_target = -5.0 * reach + 3.0 * deposit

            # Emit glowing golden pollen motes lifting off stamen & pouring into basket on return swing
            if fi in (92, 94, 96, 114, 116, 118):
                poppy_hero.emit_pollen_burst(
                    count=9,
                    origin_x=stamen_x,
                    origin_y=stamen_y,
                    target_x=fx + 62.0,
                    target_y=fy - 86.0,
                    seed=fi,
                )

        else:
            # BEAT 5: Straightening & Satisfaction (4.20–5.40s)
            u5 = (t - 4.20) / 1.20
            u5_act = max(0.0, min(1.0, (t_act - 4.20) / 1.20))
            fx, fy = land_x, land_y
            orientation = "three_quarter_r"
            scale_px = 438.0
            wing_hz = 0.0
            wing_blur = 0.0

            rise_u = smootherstep(min(1.0, u5 / 0.48))
            rise_act = smootherstep(min(1.0, u5_act / 0.50))
            squash_y = 0.99 + 0.03 * math.sin(min(1.0, u5 / 0.45) * math.pi)
            torso_sq = 0.99 + 0.02 * math.sin(min(1.0, u5_act / 0.50) * math.pi)
            # Straighten proudly upright (+9.0 deg — clearly distinct from Beat 4 forward lean!)
            torso_lean = 3.0 + 6.0 * rise_act
            head_tilt = 2.0 + 7.0 * smootherstep(min(1.0, u5_act / 0.60))
            head_nod = 3.0 - 7.0 * smootherstep(min(1.0, u5_act / 0.60))
            # Arm retracts cleanly down onto filled basket rim
            arm_l_deg = 4.0
            arm_r_deg = -74.0 + 2.0 * rise_act
            arm_l_ext = 0.0
            arm_r_ext = -3.6
            leg_l_deg, leg_r_deg = 0.0, 0.0
            leg_l_ext, leg_r_ext = -0.10, -0.10
            basket_fill = 1.0
            basket_target_tilt = 4.0 * (1.0 - rise_u) + 1.5 * math.sin(u5 * math.pi)
            basket_target_dy = -6.0 * (1.0 - rise_u)
            mouth_viseme = "closed"
            blink_amt = natural_blink_curve(t, [4.68], fps=FPS)
            tilt_target = 2.0 * rise_u + 1.0 * math.sin(u5 * 2.4)
            ant_target = 4.0 * rise_u + 2.5 * math.sin(u5 * 3.0)

        # Apply clean basket fill & optional Beat 4 paw pollen highlight
        if orientation == "three_quarter_r":
            tqr_assets.parts["basket"] = _apply_basket_fill_level(full_basket_tqr, basket_fill)
            tqr_assets.parts["arm_r"] = _apply_paw_pollen_glow(clean_arm_r, paw_carry_amt)

        if wing_hz > 0.1:
            wing_phase += wing_hz * dt * 2.0 * math.pi
            wf = math.sin(wing_phase)
        else:
            wf = 0.12 * math.sin(t * 2.2)

        wing_up_deg = (-14.0 if t >= 2.20 else 2.0) + wf * (19.0 if t < 1.90 else (8.0 if t < 2.50 else 2.5))
        wing_lo_deg = (-10.0 if t >= 2.20 else 1.0) + wf * (14.0 if t < 1.90 else (6.0 if t < 2.50 else 2.0))

        vy_approx = (fy - prev_foot_y) / dt
        vx_approx = (fx - prev_foot_x) / dt
        prev_foot_x, prev_foot_y = fx, fy

        impact_kick = -14.0 if 57 <= fi <= 61 else 0.0
        body_tilt = tilt_sp.step(tilt_target, dt)
        ant_l_deg = ant_l_sp.step(ant_target - vy_approx * 0.014, dt)
        ant_r_deg = ant_r_sp.step(ant_target * 1.1 - vy_approx * 0.015, dt)
        hat_dy = hat_dy_sp.step(impact_kick * 0.45 - vy_approx * 0.012, dt)
        hat_tilt = hat_tilt_sp.step(-vx_approx * 0.008 + (3.0 if 57 <= fi <= 64 else 0.0), dt)
        flower_sway = flower_sp.step(-vx_approx * 0.015 + 6.0 * math.sin(t * 2.8), dt)
        collar_dy = collar_dy_sp.step(impact_kick * 0.25, dt)
        collar_sq = collar_sq_sp.step(1.0 - (0.05 if 57 <= fi <= 62 else 0.0), dt)
        pack_dy = pack_dy_sp.step(impact_kick * 0.35 - vy_approx * 0.010, dt)
        pack_tilt = pack_tilt_sp.step(-vx_approx * 0.010, dt)
        basket_dy = basket_dy_sp.step(basket_target_dy + impact_kick * 0.40 - vy_approx * 0.012, dt)
        basket_tilt = basket_tilt_sp.step(basket_target_tilt, dt)

        if t < 1.90 and fi % 2 == 0:
            pollen_trail.append((fx - 35.0, fy - 95.0, t))

        pose = LiliArticulatedPoseV6(
            orientation=orientation,
            variant="default",
            scale_px=scale_px,
            facing=1.0,
            frame_idx=fi,
            acting_step_frames=2,
            body_tilt_deg=body_tilt,
            squash_y=squash_y,
            breath=math.sin(t * 2.4),
            torso_lean_deg=torso_lean,
            torso_squash=torso_sq,
            head_tilt_deg=max(-11.0, min(11.0, head_tilt)),
            head_nod_deg=max(-11.0, min(11.0, head_nod)),
            arm_l_deg=arm_l_deg,
            arm_r_deg=arm_r_deg,
            arm_l_extend=arm_l_ext,
            arm_r_extend=arm_r_ext,
            leg_l_deg=leg_l_deg,
            leg_r_deg=leg_r_deg,
            leg_l_extend=leg_l_ext,
            leg_r_extend=leg_r_ext,
            basket_tilt_deg=basket_tilt,
            basket_dy=basket_dy,
            pollen_fill=0.0,
            wing_up_deg=wing_up_deg,
            wing_lo_deg=wing_lo_deg,
            wing_blur=wing_blur,
            ant_l_deg=ant_l_deg,
            ant_r_deg=ant_r_deg,
            hat_bounce_dy=hat_dy,
            hat_tilt_deg=hat_tilt,
            hat_flower_sway_deg=flower_sway,
            collar_squash=collar_sq,
            collar_dy=collar_dy,
            backpack_bounce_dy=pack_dy,
            backpack_tilt_deg=pack_tilt,
            mouth_open=0.0,
            mouth_viseme=mouth_viseme,
            blink_amt=blink_amt,
            eyelid_state="closed_happy",
            rim_strength=0.44,
            bounce_strength=0.46 if t >= 1.85 else 0.16,
            bounce_color=(0.95, 0.32, 0.22),
        )

        tel = rig.composite_onto(frame, pose, fx, fy, foot_anchor=True)

        poppy_hero.draw_pollen_particles(frame)
        if pollen_trail:
            draw_pollen_slipstream(frame, pollen_trail, t)

        frame = stage.render_foreground_and_grade(
            frame,
            frame_idx=fi,
            t=t,
            pan_x=pan_x,
            sunbeam_origin_x=0.14,
            sunbeam_strength=0.065,
            particle_kind="pollen",
            particle_count=28,
            particle_seed=960,
            fg_grass_sway=True,
        )

        cuts.record_subject_frame(
            fi,
            tel,
            active_acting=True,
            petal_contact_roi=geom_now["petal_contact_roi"],
        )

        if fi in (0, 20, 33, 57, 72, 93, 102, 114, 123, 140, 161):
            print(
                f"  [f={fi:03d} t={t:.2f}s ori={orientation}] "
                f"foot={tel['foot_world_pos']} vs land=({land_x:.1f},{land_y:.1f}) | "
                f"hand_r={tel['hand_world_pos']['r']} vs stamen=({stamen_x:.1f},{stamen_y:.1f}) | "
                f"bend={bend_px:.1f}px fill={basket_fill:.2f}",
                flush=True,
            )

        rgb_u8 = np.clip(frame * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
        proc.stdin.write(rgb_u8.tobytes())

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg encode failed with exit code {rc}")

    cuts.write(SCENE_DIR / "cuts.json")
    os.replace(tmp_mp4, OUT_MP4)
    print(f"[DONE] Rendered {OUT_MP4} ({OUT_MP4.stat().st_size / 1e6:.2f} MB)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
