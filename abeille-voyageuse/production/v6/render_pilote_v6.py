"""
render_pilote_v6.py — M4 Gate 2: Pilote Coquelicots V6 (35.00s, 1050 frames, 1080p30 CFR)
for L'Abeille Voyageuse.

7 Living Multiplane Plans (0.00s -> 35.00s):
  1. 01_depart         (0.00–4.00s, f 0..119)    : Hive cottage departure, takeoff anticipation + wing flare,
                                                   living dawn meadow with birds, bee_friend, swaying grass.
  2. 02_decouverte     (4.00–9.00s, f 120..269)  : Flight over golden hills & shimmering river toward poppy crest,
                                                   drifting clouds, butterfly_orange, emerging poppies (0.90s dissolve).
  3. 03_emerveillement (9.00–13.00s, f 270..389) : Close-up macro reaction ("Oh…!"), independent head tilt,
                                                   antenna perk, authentic cel wonder eyes + lip-sync gasp, drifting petals.
  4. 04_immersion      (13.00–18.00s, f 390..539): Slalom arc flight through tall living multiplane poppy stems
                                                   (fg/mid/bg swaying layers, bee_friend, butterfly_orange, smooth
                                                   three_quarter_r / profile_r / three_quarter_l turns).
  5. 05_rencontre      (18.00–25.00s, f 540..749): Two-voice dialogue with laughing painterly poppies,
                                                   non-destructive lip-sync (lag <= 1f, silent < 5% open),
                                                   expressive gestures, rock-steady camera (0 jitter).
  6. 06_butinage       (25.00–31.00s, f 750..929): Full Gate-1-validated landing (foot_anchor=True onto painterly
                                                   BendingPoppyFlower), elastic petal flex, two physical arm-to-basket
                                                   pollen harvest arcs (fill 0.0 -> 1.0), golden pollen lift-off,
                                                   and upright satisfaction.
  7. 07_contemplation  (31.00–35.00s, f 930..1049): Takeoff into warm sunset/rainbow horizon with living meadow
                                                   breathing for final ~1.2s hold (0 static freeze!).

Outputs (all M4 exclusive):
  - abeille-voyageuse/production/masters/Pilote_Coquelicots_7Plans_1080p30_V6.mp4 (with clean entry/exit fades)
  - abeille-voyageuse/production/scenes/pilote_coquelicots_v6/cuts.json
  - abeille-voyageuse/production/scenes/pilote_coquelicots_v6/dialogue_telemetry.json
  - abeille-voyageuse/production/scenes/pilote_coquelicots_v6/handoff/
      * sc_05_raw.mp4 (Plans 1–4, f 0..539 = 18.00s, CRF 10 un-faded)
      * sc_06_raw.mp4 (Plans 5–7, f 540..1049 = 17.00s, CRF 10 un-faded trailing end)
      * stem_bgm_v6.wav, stem_vo_lili_v6.wav, stem_vo_fleurs_v6.wav, stem_sfx_amb_v6.wav (48kHz 16-bit PCM)
      * handoff_timings.json

Exclusively uses .venv packages (cv2, PIL, numpy, wave, ffmpeg/ffprobe, stdlib).
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]  # abeille-voyageuse/
REPO = ROOT.parent

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from audio_v6 import (
    SR_48K,
    export_dialogue_telemetry,
    get_audio_duration_s,
    hysteresis_gate,
    load_smooth_amp,
    master_loudnorm_two_pass,
    mix_multilayer_audio,
    pad_or_trim_samples,
    read_wav_f32,
    synthesize_chime,
    synthesize_petal_rustle,
    synthesize_wing_flutter,
    write_wav_pcm16,
    AudioLayerSpec,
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
    DriftingCloud,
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
    smoothstep,
)
from pose_library_v6 import PoseBankV6

SCENE_DIR = ROOT / "production" / "scenes" / "pilote_coquelicots_v6"
HANDOFF_DIR = SCENE_DIR / "handoff"
TMP_DIR = SCENE_DIR / "_tmp"
MASTERS_DIR = ROOT / "production" / "masters"
OUT_MASTER_MP4 = MASTERS_DIR / "Pilote_Coquelicots_7Plans_1080p30_V6.mp4"

V4_AUDIO_DIR = ROOT / "production" / "scenes" / "pilote_coquelicots_v4" / "audio"
OH_GASP_WAV = V4_AUDIO_DIR / "lili_oh_gasp_qwen3_48k.wav"
LILI_POPPIES_WAV = REPO / "tts-audio-suite-studio" / "outputs_abeille_voyageuse" / "02_lili_coquelicots_emerveillement_qwen3_vd.wav"
FLEURS_WAV = V4_AUDIO_DIR / "fleurs_bienvenue_48k.wav"

DUR_S = 35.0
N_FRAMES = int(round(DUR_S * FPS))  # 1050 frames exact
SPLIT_FRAME = 540  # Plans 1–4 = 0..539 (18.00s), Plans 5–7 = 540..1049 (17.00s)

SHOTS = [
    ("01_depart",         0.00,  4.00,   0,  120),
    ("02_decouverte",     4.00,  9.00, 120,  270),
    ("03_emerveillement", 9.00, 13.00, 270,  390),
    ("04_immersion",     13.00, 18.00, 390,  540),
    ("05_rencontre",     18.00, 25.00, 540,  750),
    ("06_butinage",      25.00, 31.00, 750,  930),
    ("07_contemplation", 31.00, 35.00, 930, 1050),
]

OH_GASP_T = 10.15
LILI_LINE_T = 18.70
FLEURS_LINE_T = 21.55


# ---------------------------------------------------------------------------
# Painterly Poppy Cup & Pose Cleanup Helpers (aligned with Gate 1)
# ---------------------------------------------------------------------------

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


def _build_painterly_front_petal(pw: int = 620, ph: int = 260) -> np.ndarray:
    yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
    nx = (xx - pw * 0.48) / (pw * 0.45)
    ny = (yy - ph * 0.57) / (ph * 0.39)

    scallop = 0.05 * np.sin(nx * 5.0) + 0.025 * np.cos(nx * 9.5)
    bowl_dip = 0.28 * np.exp(-((nx - 0.16) / 0.52) ** 2) * np.clip(-ny + 0.38, 0.0, 1.0)
    dist = nx * nx + (ny + scallop + bowl_dip) ** 2

    alpha = cv2.GaussianBlur(np.clip((1.0 - dist) * 10.0, 0.0, 1.0), (5, 5), 1.1)
    radial_angle = np.arctan2(ny + 0.35, nx)
    veins = 0.055 * np.sin(radial_angle * 22.0) * np.clip(1.0 - dist * 0.5, 0.2, 1.0)
    depth_grad = np.clip(
        0.68 + 0.36 * np.sqrt(np.clip(dist, 0.0, 1.2))
        - 0.22 * np.exp(-((nx - 0.16) ** 2 + (ny + 0.35) ** 2) * 3.0),
        0.45, 1.12,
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
    yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
    cx, cy = pw * 0.5, ph * 0.55
    dx, dy = xx - cx, yy - cy
    c, s = math.cos(tilt_rad), math.sin(tilt_rad)
    ux = (dx * c + dy * s) / (pw * 0.43)
    uy = (-dx * s + dy * c) / (ph * 0.42)

    ang = np.arctan2(uy, ux)
    scallop = 0.07 * np.sin(ang * 5.0 + 0.4) + 0.03 * np.cos(ang * 9.0)
    dist = ux * ux + (uy + scallop * np.clip(-uy + 0.5, 0.0, 1.0)) ** 2
    alpha = cv2.GaussianBlur(np.clip((1.0 - dist) * 9.0, 0.0, 1.0), (5, 5), 1.0)

    veins = 0.05 * np.sin(ang * 20.0) * np.clip(1.0 - dist * 0.4, 0.2, 1.0)
    shade = np.clip(
        0.65 + 0.42 * np.clip(-uy * 0.6 + 0.5, 0.0, 1.0) - 0.24 * np.exp(-((ux) ** 2 + (uy - 0.45) ** 2) * 3.0),
        0.42, 1.15,
    )
    rim_hi = np.clip(1.0 - abs(dist - 0.85) * 9.0, 0.0, 1.0) * np.clip(-uy + 0.2, 0.0, 1.0) * 0.14

    r = np.clip(base_col[0] * shade + veins * 0.7 + rim_hi, 0.0, 1.0)
    g = np.clip(base_col[1] * shade + veins * 0.25 + rim_hi * 0.65, 0.0, 1.0)
    b = np.clip(base_col[2] * shade + rim_hi * 0.30, 0.0, 1.0)

    ink = np.clip(1.0 - abs(dist - 0.96) * 15.0, 0.0, 1.0) * alpha
    r = r * (1.0 - 0.50 * ink) + 0.25 * (0.50 * ink)
    g = g * (1.0 - 0.50 * ink) + 0.05 * (0.50 * ink)
    b = b * (1.0 - 0.50 * ink) + 0.05 * (0.50 * ink)
    return np.stack([r, g, b, alpha], axis=2).astype(np.float32)


def _build_painterly_cup_and_stamen_sprite() -> tuple[np.ndarray, tuple[float, float]]:
    cw, ch = 540, 290
    spr = np.zeros((ch, cw, 4), dtype=np.float32)

    _alpha_over(spr, _painterly_petal_patch(245, 165, -0.22, (0.76, 0.14, 0.12)), 48, 34)
    _alpha_over(spr, _painterly_petal_patch(255, 170, 0.20, (0.82, 0.17, 0.13)), 232, 28)
    _alpha_over(spr, _painterly_petal_patch(240, 160, 0.02, (0.88, 0.20, 0.14)), 150, 16)

    yy, xx = np.mgrid[0:ch, 0:cw].astype(np.float32)
    scx, scy = 285.0, 134.0
    heart_d = ((xx - scx) / 74.0) ** 2 + ((yy - (scy + 12.0)) / 34.0) ** 2
    heart_a = cv2.GaussianBlur(np.clip((1.0 - heart_d) * 3.8, 0.0, 1.0), (15, 15), 4.0)
    heart_grad = np.clip(1.0 - heart_d * 0.5, 0.4, 1.0)
    heart_rgba = np.stack([0.17 * heart_grad, 0.07 * heart_grad, 0.10 * heart_grad, heart_a], axis=2)
    _alpha_over(spr, heart_rgba, 0, 0)

    pod_d = ((xx - scx) / 27.0) ** 2 + ((yy - (scy + 2.0)) / 14.0) ** 2
    pod_a = cv2.GaussianBlur(np.clip((1.0 - pod_d) * 5.0, 0.0, 1.0), (5, 5), 1.0)
    pod_ang = np.arctan2(yy - (scy + 2.0), xx - scx)
    pod_rib = 0.06 * np.cos(pod_ang * 10.0)
    pod_shade = np.clip(1.05 - 0.35 * ((yy - (scy - 4.0)) / 16.0), 0.65, 1.15)
    pod_rgba = np.stack([
        np.clip(0.58 * pod_shade + pod_rib, 0.0, 1.0),
        np.clip(0.64 * pod_shade + pod_rib, 0.0, 1.0),
        np.clip(0.24 * pod_shade, 0.0, 1.0),
        pod_a,
    ], axis=2)
    _alpha_over(spr, pod_rgba, 0, 0)

    fil_layer = np.zeros((ch, cw, 4), dtype=np.float32)
    rng = np.random.default_rng(1771)
    anther_pts: list[tuple[float, float, float]] = []
    for k in range(17):
        ang = -2.75 + k * 0.34 + float(rng.uniform(-0.04, 0.04))
        rx = 52.0 + float(rng.uniform(-6.0, 10.0))
        ry = 23.0 + float(rng.uniform(-3.0, 5.0))
        ax = scx + math.cos(ang) * rx
        ay = scy + math.sin(ang) * ry - 4.0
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


def _prepare_clean_pose_bank() -> tuple[PoseBankV6, dict[str, np.ndarray], np.ndarray]:
    """
    Load PoseBankV6 and prepare memory-only cleanups (zero edits to M1 disk files!):
      - Remove tiny white sliver on `three_quarter_r.parts["leg_r"]`
      - Store full-basket RGBA templates per orientation so empty -> full progression stays consistent
      - Clean any tiny disconnected speck on `three_quarter_r.parts["arm_r"]`
    """
    bank = PoseBankV6()
    full_baskets: dict[str, np.ndarray] = {}
    for oname in ("front", "three_quarter_r", "three_quarter_l", "profile_r", "profile_l", "three_quarter_back_r", "high_angle", "low_angle"):
        assets = bank.get_orientation(oname, "default")
        full_baskets[oname] = assets.parts["basket"].copy()

    tqr = bank.get_orientation("three_quarter_r", "default")
    leg_r = tqr.parts["leg_r"].copy()
    fade_w = np.ones((leg_r.shape[1],), dtype=np.float32)
    fade_w[484:490] = np.linspace(1.0, 0.0, 6, dtype=np.float32)
    fade_w[490:] = 0.0
    leg_r[:, :, 3] *= fade_w[None, :]
    tqr.parts["leg_r"] = leg_r

    clean_arm_r = tqr.parts["arm_r"].copy()
    arm_mask = (clean_arm_r[:, :, 3] > 0.08).astype(np.uint8)
    n_lbl, lbls, stats, _ = cv2.connectedComponentsWithStats(arm_mask, connectivity=8)
    if n_lbl > 2:
        main_lbl = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        clean_arm_r[:, :, 3] *= (lbls == main_lbl).astype(np.float32)
    tqr.parts["arm_r"] = clean_arm_r
    return bank, full_baskets, clean_arm_r


def _apply_basket_fill_level(full_basket: np.ndarray, fill_level: float) -> np.ndarray:
    fill = max(0.0, min(1.0, float(fill_level)))
    if fill >= 0.98:
        return full_basket

    h, w = full_basket.shape[:2]
    ys, xs = np.where(full_basket[:, :, 3] > 0.25)
    if len(ys) == 0:
        return full_basket
    bx0, by0, bx1, by1 = int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
    cx = 0.5 * (bx0 + bx1)
    cy = by0 + (by1 - by0) * 0.42
    rx = max(12.0, (bx1 - bx0) * 0.42)
    ry = max(8.0, (by1 - by0) * 0.20)

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    bowl_d = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
    bowl_mask = np.clip((1.0 - bowl_d) * 3.5, 0.0, 1.0)
    r, g, b, a = full_basket[:, :, 0], full_basket[:, :, 1], full_basket[:, :, 2], full_basket[:, :, 3]
    is_gold = np.clip((r - b - 0.16) / 0.24, 0.0, 1.0) * (a > 0.3).astype(np.float32)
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
    if carry_amt <= 0.02:
        return clean_arm_r
    out = clean_arm_r.copy()
    h, w = out.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = ((xx - 788.0) / 14.0) ** 2 + ((yy - 616.0) / 12.0) ** 2
    m = (np.clip((1.0 - d) * 2.2, 0.0, 1.0) * carry_amt)[:, :, None]
    gold = np.array([1.0, 0.85, 0.22], dtype=np.float32)
    out[:, :, :3] = out[:, :, :3] * (1.0 - m * 0.85) + gold * (m * 0.85)
    out[:, :, 3:4] = np.maximum(out[:, :, 3:4], m * 0.90)
    return out


# ---------------------------------------------------------------------------
# Background & Lip-Sync Pair Helpers (zero external script side-effects)
# ---------------------------------------------------------------------------

def _align_donor_to_base(base_rgb: np.ndarray, donor_rgb: np.ndarray) -> np.ndarray:
    gb = cv2.cvtColor((np.clip(base_rgb, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    gd = cv2.cvtColor((np.clip(donor_rgb, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    (dx, dy), _ = cv2.phaseCorrelate(gd, gb)
    if abs(dx) < 10.0 and abs(dy) < 10.0:
        h, w = base_rgb.shape[:2]
        M = np.array([[1.0, 0.0, dx], [0.0, 1.0, dy]], dtype=np.float32)
        return cv2.warpAffine(donor_rgb, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
    return donor_rgb


def _graft_patch_color_matched(base: np.ndarray, donor: np.ndarray, mask: np.ndarray, soften_sigma: float = 0.4) -> np.ndarray:
    m2d = mask[:, :, 0] if mask.ndim == 3 else mask
    core = (m2d > 0.25).astype(np.uint8)
    ring_outer = cv2.dilate(core, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (41, 41)))
    ring_inner = cv2.dilate(core, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    ring = (ring_outer > 0) & (ring_inner == 0)

    donor_soft = cv2.GaussianBlur(donor, (0, 0), soften_sigma) if soften_sigma > 0 else donor.copy()
    matched = donor_soft.copy()
    if int(ring.sum()) >= 50:
        for ch in range(3):
            b_vals = base[:, :, ch][ring]
            d_vals = donor_soft[:, :, ch][ring]
            b_mean, b_std = float(b_vals.mean()), float(b_vals.std()) + 1e-5
            d_mean, d_std = float(d_vals.mean()), float(d_vals.std()) + 1e-5
            gain = max(0.70, min(1.28, b_std / d_std))
            matched[:, :, ch] = np.clip((donor_soft[:, :, ch] - d_mean) * gain + b_mean, 0.0, 1.0)
    m3 = m2d[:, :, None]
    return base * (1.0 - m3) + matched * m3


def _build_poppy_lipsync_pair(bg_path: Path, talk_path: Path) -> tuple[np.ndarray, np.ndarray]:
    base = load_rgb_1080p(bg_path)
    talk_raw = load_rgb_1080p(talk_path)
    talk_aligned = _align_donor_to_base(base, talk_raw)

    roi_norm = (0.20, 0.48, 0.72, 0.88)
    x0, y0, x1, y1 = int(W * roi_norm[0]), int(H * roi_norm[1]), int(W * roi_norm[2]), int(H * roi_norm[3])
    b_sub = base[y0:y1, x0:x1]
    t_sub = talk_aligned[y0:y1, x0:x1]
    t_match = t_sub.copy()
    for ch in range(3):
        bm, bs = float(b_sub[:, :, ch].mean()), float(b_sub[:, :, ch].std()) + 1e-5
        tm, ts = float(t_sub[:, :, ch].mean()), float(t_sub[:, :, ch].std()) + 1e-5
        t_match[:, :, ch] = np.clip((t_sub[:, :, ch] - tm) * (bs / ts) + bm, 0.0, 1.0)

    d_roi = np.abs(b_sub - t_match).mean(axis=2)
    thresh = max(0.10, float(np.percentile(d_roi, 96.5)))
    m_bin = (d_roi > thresh).astype(np.uint8)
    m_bin = cv2.morphologyEx(m_bin, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    m_bin = cv2.morphologyEx(m_bin, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    n, lbl, st, _ = cv2.connectedComponentsWithStats(m_bin)
    comps = sorted([(int(st[i][4]), i) for i in range(1, n) if st[i][4] > 220], reverse=True)[:4]

    mask = np.zeros((H, W), dtype=np.float32)
    for _, ci in comps:
        mask[y0:y1, x0:x1][lbl == ci] = 1.0

    if comps:
        mask = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (29, 29)))
        mask = cv2.GaussianBlur(mask, (25, 25), 7.0)
        mask = np.clip(mask, 0.0, 1.0)
        talk_locked = _graft_patch_color_matched(base, talk_aligned, mask, soften_sigma=0.4)
    else:
        talk_locked = base.copy()
    return base, talk_locked


def _make_bokeh_bg(bg: np.ndarray, crop_norm: tuple[float, float, float, float], blur_sigma: float = 11.0,
                   warm_sun: tuple[float, float, float] = (0.14, 0.10, 0.03)) -> np.ndarray:
    x0, y0, x1, y1 = int(W * crop_norm[0]), int(H * crop_norm[1]), int(W * crop_norm[2]), int(H * crop_norm[3])
    crop = bg[y0:y1, x0:x1]
    out = cv2.resize(crop, (W, H), interpolation=cv2.INTER_CUBIC)
    out = cv2.GaussianBlur(out, (0, 0), blur_sigma)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    sun = np.exp(-(((xx / W - 0.16) ** 2) / 0.24 + ((yy / H - 0.12) ** 2) / 0.28))[:, :, None]
    return np.clip(out + sun * np.array(warm_sun, dtype=np.float32), 0.0, 1.0)


def _extract_painterly_fg_poppy(bg_rgb: np.ndarray, box_norm: tuple[float, float, float, float], blur: float = 10.5) -> np.ndarray:
    x0, y0, x1, y1 = int(box_norm[0] * W), int(box_norm[1] * H), int(box_norm[2] * W), int(box_norm[3] * H)
    patch = bg_rgb[y0:y1, x0:x1].copy()
    ph, pw = patch.shape[:2]
    r, g, b = patch[:, :, 0], patch[:, :, 1], patch[:, :, 2]
    red_score = np.clip((r - np.maximum(g, b) - 0.14) / 0.25, 0.0, 1.0)
    yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
    ell = np.clip(1.0 - (((xx - pw * 0.5) / (pw * 0.44)) ** 2 + ((yy - ph * 0.5) / (ph * 0.44)) ** 2), 0.0, 1.0)
    alpha = cv2.GaussianBlur(red_score * np.clip(ell * 2.4, 0.0, 1.0), (0, 0), 5.0)
    rgb_b = cv2.GaussianBlur(np.clip(patch * 1.06 + np.array([0.05, 0.01, 0.0], dtype=np.float32), 0.0, 1.0), (0, 0), blur)
    alpha_b = cv2.GaussianBlur(alpha, (0, 0), blur * 0.85) * 0.84
    return np.concatenate([rgb_b, alpha_b[:, :, None]], axis=2)


# ---------------------------------------------------------------------------
# V6 Audio Stems & Mastering (48 kHz 16-bit PCM + Two-Pass Loudnorm)
# ---------------------------------------------------------------------------

def _build_pilot_v6_audio_and_stems() -> dict[str, Any]:
    HANDOFF_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)

    # Synthesize contextual foley (matching Gate 1 landing/foraging + flight beats)
    wing_takeoff = TMP_DIR / "wing_takeoff.wav"
    wing_cruise = TMP_DIR / "wing_cruise.wav"
    wing_slalom = TMP_DIR / "wing_slalom.wav"
    wing_land = TMP_DIR / "wing_land.wav"
    wing_exit = TMP_DIR / "wing_exit.wav"
    petal_touch = TMP_DIR / "petal_touch.wav"
    petal_scoop = TMP_DIR / "petal_scoop.wav"
    chime_reveal = TMP_DIR / "chime_reveal.wav"
    chime_pollen = TMP_DIR / "chime_pollen.wav"

    synthesize_wing_flutter(wing_takeoff, dur=2.6, wing_hz=138.0)
    synthesize_wing_flutter(wing_cruise, dur=4.4, wing_hz=132.0)
    synthesize_wing_flutter(wing_slalom, dur=4.6, wing_hz=136.0)
    synthesize_wing_flutter(wing_land, dur=2.1, wing_hz=130.0)
    synthesize_wing_flutter(wing_exit, dur=2.9, wing_hz=140.0)
    synthesize_petal_rustle(petal_touch, dur=0.75)
    synthesize_petal_rustle(petal_scoop, dur=0.65)
    synthesize_chime(chime_reveal, variant="magic", dur=2.8)
    synthesize_chime(chime_pollen, variant="magic", dur=2.6)

    bgm_src = ROOT / "assets" / "audio" / "bgm_meadow.mp3"
    breeze_src = ROOT / "assets" / "audio" / "sfx_breeze.mp3"

    stem_bgm = HANDOFF_DIR / "stem_bgm_v6.wav"
    stem_vo_lili = HANDOFF_DIR / "stem_vo_lili_v6.wav"
    stem_vo_fleurs = HANDOFF_DIR / "stem_vo_fleurs_v6.wav"
    stem_sfx_amb = HANDOFF_DIR / "stem_sfx_amb_v6.wav"
    raw_mix = TMP_DIR / "pilot_v6_raw_mix.wav"
    master_wav = TMP_DIR / "pilot_v6_master_48k.wav"

    # 1. stem_vo_lili_v6.wav
    lili_dur = get_audio_duration_s(LILI_POPPIES_WAV)
    oh_dur = get_audio_duration_s(OH_GASP_WAV)
    mix_multilayer_audio(
        [
            AudioLayerSpec(OH_GASP_WAV, delay_s=OH_GASP_T, gain=0.92, fade_in_s=0.015, fade_out_s=0.08, is_voice=True),
            AudioLayerSpec(LILI_POPPIES_WAV, delay_s=LILI_LINE_T, gain=1.08, fade_in_s=0.02, fade_out_s=0.08, is_voice=True),
        ],
        duration_s=DUR_S,
        out_wav=stem_vo_lili,
        duck_bgm_on_voice=False,
    )

    # 2. stem_vo_fleurs_v6.wav
    fleurs_dur = min(3.65, get_audio_duration_s(FLEURS_WAV))
    mix_multilayer_audio(
        [
            AudioLayerSpec(FLEURS_WAV, delay_s=FLEURS_LINE_T, duration_s=fleurs_dur, gain=1.00, fade_in_s=0.02, fade_out_s=0.35, is_voice=True),
        ],
        duration_s=DUR_S,
        out_wav=stem_vo_fleurs,
        duck_bgm_on_voice=False,
    )

    # 3. stem_sfx_amb_v6.wav (living breeze + modulated wing flutters + Gate 1 petal flex/scoop + chimes)
    mix_multilayer_audio(
        [
            AudioLayerSpec(breeze_src, delay_s=0.0, offset_s=0.0, duration_s=DUR_S, gain=0.22, loop=True, fade_in_s=0.40, fade_out_s=0.60),
            AudioLayerSpec(wing_takeoff, delay_s=1.10, gain=0.40),
            AudioLayerSpec(wing_cruise, delay_s=4.20, gain=0.34),
            AudioLayerSpec(wing_slalom, delay_s=13.10, gain=0.36),
            AudioLayerSpec(wing_land, delay_s=25.00, gain=0.44),
            AudioLayerSpec(wing_exit, delay_s=30.95, gain=0.42),
            AudioLayerSpec(petal_touch, delay_s=26.90, gain=0.62),
            AudioLayerSpec(petal_scoop, delay_s=27.95, gain=0.46),
            AudioLayerSpec(petal_scoop, delay_s=28.75, gain=0.46),
            AudioLayerSpec(chime_reveal, delay_s=5.65, gain=0.46, fade_out_s=0.40),
            AudioLayerSpec(chime_pollen, delay_s=28.00, gain=0.50, fade_out_s=0.40),
        ],
        duration_s=DUR_S,
        out_wav=stem_sfx_amb,
        duck_bgm_on_voice=False,
    )

    # 4. stem_bgm_v6.wav (smooth BGM bed with voice ducking baked in via voice stems)
    mix_multilayer_audio(
        [
            AudioLayerSpec(bgm_src, delay_s=0.0, offset_s=8.0, duration_s=DUR_S, gain=0.42, loop=True, fade_in_s=0.60, fade_out_s=1.00),
            AudioLayerSpec(stem_vo_lili, delay_s=0.0, gain=0.0001, is_voice=True),  # trigger envelope only
            AudioLayerSpec(stem_vo_fleurs, delay_s=0.0, gain=0.0001, is_voice=True),
        ],
        duration_s=DUR_S,
        out_wav=stem_bgm,
        duck_bgm_on_voice=False,
    )
    # Apply explicit smooth voice-ducking onto stem_bgm_v6.wav directly
    bgm_arr, _ = read_wav_f32(stem_bgm, SR_48K)
    vl_arr, _ = read_wav_f32(stem_vo_lili, SR_48K)
    vf_arr, _ = read_wav_f32(stem_vo_fleurs, SR_48K)
    voice_sum = np.abs((vl_arr + vf_arr).mean(axis=1))
    win = int(0.18 * SR_48K)
    env = np.convolve(voice_sum, np.ones(win, dtype=np.float32) / float(win), mode="same")
    duck = np.where(env > 0.012, 0.56, 1.0).astype(np.float32)
    duck = np.convolve(duck, np.ones(win, dtype=np.float32) / float(win), mode="same")
    bgm_arr *= np.clip(duck, 0.56, 1.0)[:, None]
    write_wav_pcm16(stem_bgm, pad_or_trim_samples(bgm_arr, int(round(DUR_S * SR_48K))), SR_48K)

    # Full combined mix -> 2-pass loudnorm (-16.0 LUFS, TP <= -1.0 dBTP)
    mix_multilayer_audio(
        [
            AudioLayerSpec(stem_bgm, delay_s=0.0, gain=0.98),
            AudioLayerSpec(stem_sfx_amb, delay_s=0.0, gain=0.95),
            AudioLayerSpec(stem_vo_lili, delay_s=0.0, gain=1.08, is_voice=True),
            AudioLayerSpec(stem_vo_fleurs, delay_s=0.0, gain=1.02, is_voice=True),
        ],
        duration_s=DUR_S,
        out_wav=raw_mix,
        duck_bgm_on_voice=False,
    )
    stats = master_loudnorm_two_pass(raw_mix, master_wav, target_i=-16.0, target_tp=-1.0, exact_duration_s=DUR_S)
    print(f"  [AUDIO] Mastered {master_wav.name}: {stats['output_stats']} (dur={stats['duration_s']:.4f}s)", flush=True)

    # Export split 18.00s & 17.00s audio WAVs for sc_05_raw / sc_06_raw handoff clips
    master_arr, _ = read_wav_f32(master_wav, SR_48K)
    split_s = int(round((SPLIT_FRAME / float(FPS)) * SR_48K))
    wav_sc05 = TMP_DIR / "sc05_audio_48k.wav"
    wav_sc06 = TMP_DIR / "sc06_audio_48k.wav"
    write_wav_pcm16(wav_sc05, master_arr[:split_s], SR_48K)
    write_wav_pcm16(wav_sc06, master_arr[split_s:], SR_48K)

    # Lili dialogue telemetry (aligned strictly with stem_vo_lili_v6.wav for QA lip-sync check)
    lili_tracks = [
        {"speaker": "Lili", "wav_path": OH_GASP_WAV, "start_s": OH_GASP_T, "end_s": OH_GASP_T + oh_dur, "viseme_open": "gasp"},
        {"speaker": "Lili", "wav_path": LILI_POPPIES_WAV, "start_s": LILI_LINE_T, "end_s": LILI_LINE_T + lili_dur, "viseme_open": "talk"},
    ]
    diag_tel = export_dialogue_telemetry(
        lili_tracks,
        total_frames=N_FRAMES,
        fps=FPS,
        out_path=SCENE_DIR / "dialogue_telemetry.json",
        hi=0.22,
        lo=0.10,
        min_hold=2,
    )

    # Per-frame smoothed mouth amplitude + hysteresis gate for rendering
    # Note: zero alpha lag at speech onset so lag_frames <= 1!
    lili_amp_full = load_smooth_amp(stem_vo_lili, N_FRAMES, fps=FPS, alpha=0.22)
    lili_gate_full = hysteresis_gate(lili_amp_full, hi=0.20, lo=0.09, min_hold=2)
    for fi in range(N_FRAMES):
        in_oh = int(round(OH_GASP_T * FPS)) <= fi <= int(round((OH_GASP_T + oh_dur) * FPS))
        in_li = int(round(LILI_LINE_T * FPS)) <= fi <= int(round((LILI_LINE_T + lili_dur) * FPS))
        if not (in_oh or in_li):
            lili_amp_full[fi] = 0.0
            lili_gate_full[fi] = False
        diag_tel["frames"][fi]["rms"] = round(float(lili_amp_full[fi]), 4)
        diag_tel["frames"][fi]["gate_open"] = bool(lili_gate_full[fi])
        diag_tel["frames"][fi]["viseme"] = ("gasp" if in_oh else "talk") if lili_gate_full[fi] else "closed"
        diag_tel["frames"][fi]["speaker"] = "Lili" if lili_gate_full[fi] else ""

    tmp_dt = SCENE_DIR / "dialogue_telemetry.json.tmp"
    tmp_dt.write_text(json.dumps(diag_tel, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_dt, SCENE_DIR / "dialogue_telemetry.json")

    fleurs_amp = load_smooth_amp(FLEURS_WAV, int(math.ceil(4.3 * FPS)), fps=FPS, alpha=0.45)
    fleurs_gate = hysteresis_gate(fleurs_amp, hi=0.26, lo=0.13, min_hold=5)

    return {
        "master_wav": master_wav,
        "wav_sc05": wav_sc05,
        "wav_sc06": wav_sc06,
        "lili_amp": lili_amp_full,
        "lili_gate": lili_gate_full,
        "fleurs_gate": fleurs_gate,
        "oh_end_s": OH_GASP_T + oh_dur,
        "lili_end_s": LILI_LINE_T + lili_dur,
        "fleurs_end_s": FLEURS_LINE_T + fleurs_dur,
        "loudness_stats": stats["output_stats"],
    }


def _open_ffmpeg_pipe(out_mp4: Path, wav_path: Path, crf: int = 16) -> subprocess.Popen:
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(wav_path),
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", str(crf), "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", str(FPS),
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart",
        str(out_mp4),
    ]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


# ---------------------------------------------------------------------------
# Main 7-Plan Render
# ---------------------------------------------------------------------------

def main() -> int:
    SCENE_DIR.mkdir(parents=True, exist_ok=True)
    HANDOFF_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    MASTERS_DIR.mkdir(parents=True, exist_ok=True)

    print(f"=== M4 GATE 2 RENDER: Pilote_Coquelicots_7Plans_1080p30_V6 ({DUR_S:.2f}s, {N_FRAMES}f @ {FPS}fps) ===", flush=True)
    audio_info = _build_pilot_v6_audio_and_stems()

    pose_bank, full_baskets, clean_arm_r = _prepare_clean_pose_bank()
    rig = LiliRigV6(pose_bank)

    # Load painted Studio Ghibli backdrops + depth maps
    kf_dir = ROOT / "ghibli_film" / "keyframes"
    dp_dir = ROOT / "ghibli_film" / "depth_maps"

    bg_dawn = load_rgb_1080p(kf_dir / "ghibli_opening_dawn.png")
    dp_dawn = load_depth_map(dp_dir / "ghibli_opening_dawn_depth.png")

    x0_h, x1_h = int(round(W * 0.36)), W
    y0_h, y1_h = int(round(H * 0.04)), int(round(H * 0.96))
    bg_hills_raw = load_rgb_1080p(kf_dir / "ghibli_bg_02.png")
    dp_hills_raw = load_depth_map(dp_dir / "ghibli_bg_02_depth.png")
    bg_hills = np.clip(
        cv2.resize(bg_hills_raw[y0_h:y1_h, x0_h:x1_h], (W, H), interpolation=cv2.INTER_CUBIC)
        * np.array([1.06, 1.05, 1.01], dtype=np.float32) + 0.012,
        0.0, 1.0,
    )
    dp_hills = cv2.resize(dp_hills_raw[y0_h:y1_h, x0_h:x1_h], (W, H), interpolation=cv2.INTER_LINEAR)

    bg_pop_closed, bg_pop_talk = _build_poppy_lipsync_pair(
        kf_dir / "ghibli_bg_03.png",
        kf_dir / "ghibli_bg_03_open.png",
    )
    dp_pop = load_depth_map(dp_dir / "ghibli_bg_03_depth.png")

    bg_bokeh_wonder = _make_bokeh_bg(bg_pop_closed, (0.12, 0.14, 0.88, 0.88), blur_sigma=12.5, warm_sun=(0.16, 0.11, 0.04))
    bg_ocean = cv2.resize(bg_pop_closed[int(H * 0.16):int(H * 0.88), int(W * 0.30):int(W * 0.98)], (W, H), interpolation=cv2.INTER_CUBIC)
    dp_ocean = cv2.resize(dp_pop[int(H * 0.16):int(H * 0.88), int(W * 0.30):int(W * 0.98)], (W, H), interpolation=cv2.INTER_LINEAR)

    # Plan 6 harvest backdrop (crisp sunlit poppy field matching Gate 1)
    x0h, x1h = int(round(W * 0.44)), W
    y0h, y1h = int(round(H * 0.04)), int(round(H * 0.60))
    bg_harvest = np.clip(cv2.resize(bg_pop_closed[y0h:y1h, x0h:x1h], (W, H), interpolation=cv2.INTER_CUBIC) * np.array([1.02, 1.01, 0.99], dtype=np.float32) + 0.008, 0.0, 1.0)
    dp_harvest = cv2.resize(dp_pop[y0h:y1h, x0h:x1h], (W, H), interpolation=cv2.INTER_LINEAR)

    bg_horizon = load_rgb_1080p(kf_dir / "ghibli_bg_08.png")
    dp_horizon = load_depth_map(dp_dir / "ghibli_bg_08_depth.png")

    # Secondary living sprites
    bee_friend = SecondarySpriteActor(load_rgba_f32(ROOT / "assets" / "anime_2d" / "bee_friend_hd.png"))
    bfly_orange = SecondarySpriteActor(load_rgba_f32(ROOT / "assets" / "anime_2d" / "butterfly_orange_hd.png"))

    fg_poppy_l = _extract_painterly_fg_poppy(bg_pop_closed, (0.04, 0.45, 0.32, 0.95), blur=11.0)
    fg_poppy_r = _extract_painterly_fg_poppy(bg_pop_closed, (0.64, 0.48, 0.98, 0.98), blur=9.5)
    fg_poppy_m = _extract_painterly_fg_poppy(bg_pop_closed, (0.36, 0.44, 0.62, 0.90), blur=7.0)

    clouds_day = [
        DriftingCloud(x0=240.0, y=125.0, width=390.0, height=92.0, speed_px_s=19.0, opacity=0.26),
        DriftingCloud(x0=960.0, y=102.0, width=450.0, height=104.0, speed_px_s=14.5, opacity=0.22),
        DriftingCloud(x0=1540.0, y=158.0, width=340.0, height=84.0, speed_px_s=22.0, opacity=0.24),
    ]
    clouds_sunset = [
        DriftingCloud(x0=220.0, y=130.0, width=400.0, height=95.0, speed_px_s=17.0, opacity=0.28, tint=(1.0, 0.92, 0.78)),
        DriftingCloud(x0=1020.0, y=110.0, width=440.0, height=102.0, speed_px_s=13.5, opacity=0.24, tint=(1.0, 0.89, 0.74)),
        DriftingCloud(x0=1610.0, y=150.0, width=330.0, height=82.0, speed_px_s=20.0, opacity=0.25, tint=(1.0, 0.90, 0.76)),
    ]
    birds_dawn = [(410.0, 165.0, 38.0, 0.70, 0.2), (465.0, 188.0, 35.0, 0.58, 1.4), (1380.0, 138.0, 32.0, 0.55, 2.6)]
    birds_day = [(290.0, 155.0, 42.0, 0.72, 0.3), (355.0, 178.0, 38.0, 0.62, 1.5), (1410.0, 142.0, 34.0, 0.56, 2.8)]

    # Build 7 living stages
    stage_p1 = LivingSceneStage(
        bg_dawn, dp_dawn, mood="dawn", water_kind="river", clouds=clouds_day, birds=birds_dawn,
        midground_flowers=[
            ArticulatedFlower(260.0, 1085.0, stem_height=195.0, corolla_radius=36.0, petal_color=(0.86, 0.24, 0.20), sway_phase=0.3, sway_amp_px=12.0, kind="poppy"),
            ArticulatedFlower(1680.0, 1095.0, stem_height=205.0, corolla_radius=38.0, petal_color=(0.94, 0.93, 0.88), sway_phase=1.7, sway_amp_px=11.0, kind="daisy"),
        ],
    )
    stage_p2_hills = LivingSceneStage(
        bg_hills, dp_hills, mood="spring", water_kind="river", clouds=clouds_day, birds=birds_day,
        midground_flowers=[
            ArticulatedFlower(310.0, 1095.0, stem_height=180.0, corolla_radius=34.0, petal_color=(0.88, 0.25, 0.20), sway_phase=0.5, sway_amp_px=11.0, kind="poppy"),
            ArticulatedFlower(1640.0, 1100.0, stem_height=190.0, corolla_radius=36.0, petal_color=(0.86, 0.22, 0.19), sway_phase=1.8, sway_amp_px=12.0, kind="poppy"),
        ],
    )
    stage_p2_poppy = LivingSceneStage(
        bg_pop_closed, dp_pop, mood="poppy", clouds=clouds_day, birds=birds_day,
        midground_flowers=[
            ArticulatedFlower(220.0, 1105.0, stem_height=210.0, corolla_radius=42.0, sway_phase=0.4, sway_amp_px=13.0, kind="poppy"),
            ArticulatedFlower(1690.0, 1100.0, stem_height=215.0, corolla_radius=42.0, sway_phase=1.6, sway_amp_px=12.0, kind="poppy"),
        ],
        fg_elements=[(fg_poppy_l, 145.0, H - 85.0, 440.0, 11.0), (fg_poppy_r, W - 125.0, H - 70.0, 415.0, -10.0)],
    )
    stage_p3 = LivingSceneStage(
        bg_bokeh_wonder, None, mood="poppy", clouds=clouds_day, birds=birds_day,
        midground_flowers=[
            ArticulatedFlower(210.0, 1110.0, stem_height=240.0, corolla_radius=48.0, sway_phase=0.6, sway_amp_px=14.0, kind="poppy"),
            ArticulatedFlower(1710.0, 1105.0, stem_height=250.0, corolla_radius=50.0, sway_phase=1.9, sway_amp_px=14.0, kind="poppy"),
        ],
    )
    stage_p4 = LivingSceneStage(
        bg_ocean, dp_ocean, mood="poppy", clouds=clouds_day, birds=birds_day,
        midground_flowers=[
            ArticulatedFlower(360.0, 1110.0, stem_height=265.0, corolla_radius=48.0, sway_phase=0.2, sway_amp_px=15.0, kind="poppy"),
            ArticulatedFlower(890.0, 1120.0, stem_height=240.0, corolla_radius=42.0, sway_phase=1.4, sway_amp_px=14.0, kind="poppy"),
            ArticulatedFlower(1460.0, 1110.0, stem_height=275.0, corolla_radius=48.0, sway_phase=2.5, sway_amp_px=16.0, kind="poppy"),
        ],
    )
    stage_p5 = LivingSceneStage(
        bg_pop_closed, dp_pop, mood="poppy", clouds=clouds_day, birds=birds_day,
        midground_flowers=[
            ArticulatedFlower(185.0, 1110.0, stem_height=210.0, corolla_radius=40.0, sway_phase=0.4, sway_amp_px=11.0, kind="poppy"),
            ArticulatedFlower(1735.0, 1105.0, stem_height=220.0, corolla_radius=42.0, sway_phase=1.8, sway_amp_px=12.0, kind="poppy"),
        ],
    )
    stage_p6 = LivingSceneStage(
        bg_harvest, dp_harvest, mood="poppy", clouds=clouds_day, birds=birds_day,
        midground_flowers=[
            ArticulatedFlower(240.0, 1110.0, stem_height=210.0, corolla_radius=42.0, sway_phase=0.2, sway_amp_px=12.0, kind="poppy"),
            ArticulatedFlower(420.0, 1125.0, stem_height=165.0, corolla_radius=34.0, sway_phase=1.3, sway_amp_px=10.0, kind="poppy"),
            ArticulatedFlower(640.0, 1130.0, stem_height=150.0, corolla_radius=31.0, sway_phase=2.4, sway_amp_px=9.0, kind="poppy"),
            ArticulatedFlower(1490.0, 1120.0, stem_height=220.0, corolla_radius=44.0, sway_phase=0.8, sway_amp_px=13.0, kind="poppy"),
            ArticulatedFlower(1685.0, 1105.0, stem_height=190.0, corolla_radius=38.0, sway_phase=2.0, sway_amp_px=11.0, kind="poppy"),
        ],
    )
    stage_p7 = LivingSceneStage(
        bg_horizon, dp_horizon, mood="sunset", clouds=clouds_sunset, birds=birds_dawn,
        midground_flowers=[
            ArticulatedFlower(250.0, 1105.0, stem_height=220.0, corolla_radius=44.0, sway_phase=0.5, sway_amp_px=13.0, kind="poppy"),
            ArticulatedFlower(1580.0, 1110.0, stem_height=230.0, corolla_radius=45.0, sway_phase=1.7, sway_amp_px=14.0, kind="poppy"),
        ],
    )

    # Gate 1 Hero BendingPoppyFlower + painterly cup & stamen for Plan 6
    HERO_STEM_X, HERO_STEM_Y = 1090.0, 1155.0
    HERO_RECEPT_X, HERO_RECEPT_Y = 1090.0, 815.0
    poppy_hero = BendingPoppyFlower(
        stem_base_x=HERO_STEM_X,
        stem_base_y=HERO_STEM_Y,
        receptacle_x=HERO_RECEPT_X,
        receptacle_y=HERO_RECEPT_Y,
        petal_width=640.0,
        petal_rgba=_build_painterly_front_petal(),
    )
    cup_sprite, stamen_local = _build_painterly_cup_and_stamen_sprite()
    touch_x_nom = HERO_RECEPT_X - 640.0 * 0.04
    touch_y_nom = HERO_RECEPT_Y - 26.0

    # Hermite C2 keyframe paths for each flying/landing shot
    p1_keys = [(0.00, 505.0, 520.0), (0.85, 495.0, 535.0), (1.45, 535.0, 505.0), (2.35, 920.0, 395.0), (3.25, 1380.0, 340.0), (4.00, 1740.0, 295.0)]
    p2a_keys = [(4.00, 220.0, 480.0), (5.25, 840.0, 390.0), (6.55, 1520.0, 420.0)]
    p2b_keys = [(5.55, 220.0, 385.0), (7.30, 680.0, 345.0), (9.00, 1120.0, 395.0)]
    p4_keys = [(13.00, 240.0, 540.0), (14.20, 740.0, 370.0), (15.25, 1020.0, 575.0), (16.05, 860.0, 480.0), (17.05, 1320.0, 395.0), (18.00, 1660.0, 455.0)]
    p6_keys = [(25.00, 230.0, 495.0), (25.60, 580.0, 620.0), (26.15, 895.0, 685.0), (26.60, 1020.0, 745.0), (26.95, touch_x_nom, touch_y_nom - 2.0)]
    p7_keys = [(31.00, 960.0, 635.0), (32.00, 1260.0, 470.0), (33.10, 1740.0, 295.0), (34.10, 2210.0, 195.0)]

    # Spring physics state
    dt = 1.0 / float(FPS)
    tilt_sp = Spring1D(omega=10.0, zeta=0.58, value=0.0)
    ant_l_sp = Spring1D(omega=13.5, zeta=0.46, value=0.0)
    ant_r_sp = Spring1D(omega=14.0, zeta=0.46, value=0.0)
    hat_dy_sp = Spring1D(omega=14.5, zeta=0.48, value=0.0)
    hat_tilt_sp = Spring1D(omega=12.0, zeta=0.50, value=0.0)
    flower_sp = Spring1D(omega=12.5, zeta=0.44, value=0.0)
    collar_dy_sp = Spring1D(omega=15.5, zeta=0.52, value=0.0)
    collar_sq_sp = Spring1D(omega=15.5, zeta=0.52, value=1.0)
    pack_dy_sp = Spring1D(omega=13.0, zeta=0.48, value=0.0)
    pack_tilt_sp = Spring1D(omega=11.5, zeta=0.50, value=0.0)
    basket_dy_sp = Spring1D(omega=14.0, zeta=0.44, value=0.0)
    basket_tilt_sp = Spring1D(omega=11.0, zeta=0.46, value=0.0)

    wing_phase = 0.0
    pollen_trail: list[tuple[float, float, float]] = []
    prev_shot = -1
    prev_lx, prev_ly = 505.0, 520.0

    # Cuts manifest
    cuts = CutsManifest(fps=FPS, total_frames=N_FRAMES)
    for sname, s0, s1, f0, f1 in SHOTS:
        if f0 > 0:
            cuts.add_hard_cut(f0)
        cuts.add_scene_boundary(sname, f0, f1)
    cuts.add_fade_window(0, 11, "fade_in")
    cuts.add_fade_window(N_FRAMES - 28, N_FRAMES - 1, "fade_out")
    cuts.add_dialogue_window("Lili", int(round(OH_GASP_T * FPS)), int(round(audio_info["oh_end_s"] * FPS)), str(OH_GASP_WAV))
    cuts.add_dialogue_window("Lili", int(round(LILI_LINE_T * FPS)), int(round(audio_info["lili_end_s"] * FPS)), str(LILI_POPPIES_WAV))
    cuts.add_dialogue_window("Coquelicots", int(round(FLEURS_LINE_T * FPS)), int(round(audio_info["fleurs_end_s"] * FPS)), str(FLEURS_WAV))

    # Open 3 parallel FFmpeg pipes: standalone master (CRF 16 + fades), sc_05_raw (CRF 10 unfaded), sc_06_raw (CRF 10 unfaded)
    tmp_master_mp4 = TMP_DIR / "pilot_v6_master.tmp.mp4"
    tmp_sc05_mp4 = TMP_DIR / "sc_05_raw.tmp.mp4"
    tmp_sc06_mp4 = TMP_DIR / "sc_06_raw.tmp.mp4"

    proc_master = _open_ffmpeg_pipe(tmp_master_mp4, audio_info["master_wav"], crf=16)
    proc_sc05 = _open_ffmpeg_pipe(tmp_sc05_mp4, audio_info["wav_sc05"], crf=10)
    proc_sc06 = _open_ffmpeg_pipe(tmp_sc06_mp4, audio_info["wav_sc06"], crf=10)

    lili_amp = audio_info["lili_amp"]
    lili_gate = audio_info["lili_gate"]
    fleurs_gate = audio_info["fleurs_gate"]

    for fi in range(N_FRAMES):
        t = fi / float(FPS)
        q_fi = quantize_acting_clock(fi, 2)
        t_act = q_fi / float(FPS)

        shot_idx = len(SHOTS) - 1
        for i, (_, s0, s1, _, _) in enumerate(SHOTS):
            if s0 <= t < s1:
                shot_idx = i
                break
        sname, s0, s1, _, _ = SHOTS[shot_idx]
        t_in = t - s0
        u = max(0.0, min(1.0, t_in / max(1e-4, s1 - s0)))
        u_act = max(0.0, min(1.0, (t_act - s0) / max(1e-4, s1 - s0)))

        if shot_idx != prev_shot:
            pollen_trail.clear()
            shot_cut_reset = True
            prev_shot = shot_idx
        else:
            shot_cut_reset = False

        # Default acting parameters
        orientation = "three_quarter_r"
        scale_px = 380.0
        foot_anchor = False
        lx, ly = 960.0, 540.0
        tilt_target = 0.0
        squash_y = 1.0
        torso_lean = 0.0
        torso_sq = 1.0
        head_tilt = 0.0
        head_nod = 0.0
        arm_l_deg, arm_r_deg = 4.0, -70.0
        arm_l_ext, arm_r_ext = 0.0, -3.2
        leg_l_deg, leg_r_deg = 0.0, 0.0
        leg_l_ext, leg_r_ext = 0.0, 0.0
        wing_hz = 4.8
        wing_blur = 0.45
        wing_base_deg = 0.0
        ant_target = 0.0
        basket_fill = 0.0
        basket_target_tilt = 0.0
        basket_target_dy = 0.0
        paw_carry_amt = 0.0
        mouth_open = 0.0
        mouth_viseme = "closed"
        blink_amt = 0.0
        eyelid_state = "closed_happy"
        rim_strength = 0.44
        bounce_strength = 0.25
        bounce_color = (0.94, 0.36, 0.24)
        impact_kick = 0.0
        petal_contact_roi: list[int] | None = None
        subject_in_frame = True

        # ===================================================================
        # PLAN 1 — 01_depart (0.00–4.00s, f 0..119)
        # ===================================================================
        if shot_idx == 0:
            ue = smootherstep(u)
            pan_x = -26.0 + ue * 66.0
            pan_y = 6.0 - 12.0 * ue
            frame = stage_p1.render_backdrop(t, pan_x=pan_x, pan_y=pan_y, zoom=1.03 + 0.04 * ue, breeze_amp=0.52)

            lx, ly, vx, vy = hermite_eval(p1_keys, t)
            # Companion bee_friend near hive cottage cheering & trailing behind
            bf_x = 390.0 + 18.0 * math.sin(t * 2.1) + max(0.0, t - 1.5) * 65.0
            bf_y = 490.0 + 12.0 * math.cos(t * 2.6) - max(0.0, t - 1.5) * 24.0
            bee_friend.draw(frame, bf_x, bf_y, target_w=175.0, t=t, angle_deg=-6.0 + 5.0 * math.sin(t * 3.0), facing=1.0, flap_hz=5.2)

            if t < 0.72:
                orientation = "front"
            elif t < 2.25:
                orientation = "three_quarter_r"
            else:
                orientation = "profile_r"

            antic = math.exp(-((t - 1.05) / 0.24) ** 2)
            launch_flare = math.exp(-((t - 1.48) / 0.22) ** 2)
            wing_hz = 3.6 + 2.6 * smootherstep(max(0.0, min(1.0, (t - 0.90) / 0.90))) + 0.8 * launch_flare
            wing_blur = 0.28 + 0.52 * smoothstep(0.95, 1.85, t) + 0.16 * launch_flare
            squash_y = 1.0 - 0.09 * antic + 0.06 * launch_flare
            torso_lean = -8.0 * antic + 10.0 * launch_flare - 6.0 * smoothstep(1.5, 3.2, t)
            head_tilt = 5.0 * math.sin(u_act * math.pi)
            head_nod = -4.0 * antic + 4.0 * launch_flare
            arm_l_deg = 14.0 * launch_flare + 8.0 * math.sin(t_act * 3.0)
            leg_l_deg, leg_r_deg = 22.0 * smoothstep(1.2, 2.0, t), 24.0 * smoothstep(1.2, 2.0, t)
            leg_l_ext = -0.30 * smoothstep(1.2, 2.0, t)
            leg_r_ext = -0.30 * smoothstep(1.2, 2.0, t)
            scale_px = 318.0 * (1.0 - 0.14 * smootherstep(max(0.0, min(1.0, (t - 1.8) / 2.2))))
            blink_amt = natural_blink_curve(t, [0.58, 2.85], fps=FPS)
            tilt_target = max(-10.0, min(11.0, vx * 0.014 + vy * 0.022))
            ant_target = -6.0 * antic + 8.0 * launch_flare - 4.0 * smoothstep(1.6, 3.5, t)
            bounce_strength = 0.18

            if t > 1.55 and fi % 2 == 0:
                pollen_trail.append((lx - 50.0, ly + 18.0, t))
            draw_pollen_slipstream(frame, pollen_trail, t)

        # ===================================================================
        # PLAN 2 — 02_decouverte (4.00–9.00s, f 120..269)
        # ===================================================================
        elif shot_idx == 1:
            wing_hz = 5.6
            wing_blur = 0.68
            frame_h = None
            frame_p = None
            if t < 6.45:
                hu = smootherstep(max(0.0, min(1.0, (t - 4.0) / 2.45)))
                pan_hx = -34.0 + hu * 74.0
                frame_h = stage_p2_hills.render_backdrop(t, pan_x=pan_hx, pan_y=6.0 - 10.0 * hu, zoom=1.04 + 0.04 * hu, breeze_amp=0.58)
                bfly_orange.draw(frame_h, 1280.0 - hu * 90.0, 560.0 + 32.0 * math.sin(t * 2.4), target_w=125.0, t=t, angle_deg=-10.0, facing=-1.0, flap_hz=4.8)
                hx, hy, hvx, hvy = hermite_eval(p2a_keys, t)
                pose_h = LiliArticulatedPoseV6(
                    orientation="profile_r", scale_px=270.0, frame_idx=fi, acting_step_frames=2,
                    body_tilt_deg=tilt_sp.step(max(-8.0, min(8.0, hvy * 0.02 + hvx * 0.01)), dt),
                    torso_lean_deg=-6.0, head_tilt_deg=4.0, arm_l_deg=8.0, arm_r_deg=-72.0, arm_r_extend=-3.4,
                    leg_l_deg=22.0, leg_r_deg=24.0, leg_l_extend=-0.35, leg_r_extend=-0.35,
                    wing_up_deg=math.sin(wing_phase) * 23.0, wing_lo_deg=math.sin(wing_phase) * 18.0, wing_blur=0.68,
                    ant_l_deg=ant_l_sp.step(-4.0, dt), ant_r_deg=ant_r_sp.step(-5.0, dt),
                    breath=math.sin(t * 2.4), rim_strength=0.40, bounce_strength=0.18,
                )
                pose_bank.get_orientation("profile_r", "default").parts["basket"] = _apply_basket_fill_level(full_baskets["profile_r"], 0.0)
                tel_h = rig.composite_onto(frame_h, pose_h, hx, hy)
                frame_h = stage_p2_hills.render_foreground_and_grade(frame_h, fi, t, pan_x=pan_hx, sunbeam_origin_x=0.80, particle_kind="pollen", particle_count=26, particle_seed=920)
            if t >= 5.55:
                pu = smootherstep(max(0.0, min(1.0, (t - 5.55) / 3.45)))
                pan_px = 34.0 - pu * 68.0
                frame_p = stage_p2_poppy.render_backdrop(t, pan_x=pan_px, pan_y=-24.0 + pu * 32.0, zoom=1.02 + 0.06 * pu, breeze_amp=0.82)
                lx, ly, vx, vy = hermite_eval(p2b_keys, t)
                if fi % 2 == 0 and t > 6.1:
                    pollen_trail.append((lx - 38.0, ly + 15.0, t))
                draw_pollen_slipstream(frame_p, pollen_trail, t)
                ori_p = "profile_r" if t < 6.65 else "three_quarter_r"
                wing_flare = math.exp(-((t - 6.70) / 0.25) ** 2)
                pose_bank.get_orientation(ori_p, "default").parts["basket"] = _apply_basket_fill_level(full_baskets[ori_p], 0.0)
                if ori_p == "three_quarter_r":
                    pose_bank.get_orientation("three_quarter_r", "default").parts["arm_r"] = clean_arm_r
                pose_p = LiliArticulatedPoseV6(
                    orientation=ori_p, scale_px=220.0 + 25.0 * pu, frame_idx=fi, acting_step_frames=2,
                    body_tilt_deg=tilt_sp.step(max(-7.0, min(7.0, vy * 0.02 + 3.0 * wing_flare)), dt),
                    torso_lean_deg=-5.0 + 7.0 * smoothstep(6.6, 8.6, t),
                    head_tilt_deg=4.0 * smoothstep(6.6, 8.8, t), head_nod_deg=-5.0 * smoothstep(7.0, 9.0, t),
                    arm_l_deg=6.0, arm_r_deg=-72.0, arm_r_extend=-3.4,
                    leg_l_deg=18.0, leg_r_deg=20.0, leg_l_extend=-0.3, leg_r_extend=-0.3,
                    wing_up_deg=math.sin(wing_phase) * 22.0, wing_lo_deg=math.sin(wing_phase) * 17.0, wing_blur=0.60 + 0.16 * wing_flare,
                    ant_l_deg=ant_l_sp.step(4.0 * smoothstep(7.2, 8.8, t) - 4.0, dt),
                    ant_r_deg=ant_r_sp.step(5.0 * smoothstep(7.2, 8.8, t) - 4.0, dt),
                    blink_amt=natural_blink_curve(t, [7.95], fps=FPS),
                    breath=math.sin(t * 2.4), rim_strength=0.42, bounce_strength=0.28,
                )
                tel = rig.composite_onto(frame_p, pose_p, lx, ly)
                frame_p = stage_p2_poppy.render_foreground_and_grade(frame_p, fi, t, pan_x=pan_px, sunbeam_origin_x=0.18, particle_kind="petals", particle_count=28, particle_seed=921)

            if frame_h is not None and frame_p is not None:
                w_cf = smootherstep(max(0.0, min(1.0, (t - 5.55) / 0.90)))
                frame = frame_h * (1.0 - w_cf) + frame_p * w_cf
                if w_cf < 0.5:
                    tel = tel_h
            elif frame_p is not None:
                frame = frame_p
            else:
                frame = frame_h
                tel = tel_h

            cuts.record_subject_frame(fi, tel, active_acting=True)
            rgb_u8 = np.clip(frame * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
            raw_bytes = rgb_u8.tobytes()
            proc_master.stdin.write(raw_bytes)
            proc_sc05.stdin.write(raw_bytes)
            wing_phase += wing_hz * dt * 2.0 * math.pi
            prev_lx, prev_ly = (hx if t < 5.55 else lx), (hy if t < 5.55 else ly)
            continue

        # ===================================================================
        # PLAN 3 — 03_emerveillement (9.00–13.00s, f 270..389)
        # ===================================================================
        elif shot_idx == 2:
            ue = smootherstep(u)
            pan_x = (ue - 0.5) * 28.0
            frame = stage_p3.render_backdrop(t, pan_x=pan_x, pan_y=-6.0 * ue, zoom=1.02 + 0.05 * ue, breeze_amp=0.35)

            orientation = "three_quarter_r"
            scale_px = 685.0
            lx = W * 0.50 + 10.0 * math.sin(t * 1.17) + 4.0 * math.cos(t * 2.13)
            ly = H * 0.54 + 8.0 * math.sin(t * 1.63) + 3.0 * math.cos(t * 2.71)
            wing_hz = 5.2 - 1.3 * smootherstep(min(1.0, u / 0.6))
            wing_blur = 0.38
            tilt_target = 2.6 * math.sin(t_in * 1.15) - 1.2 * ue
            head_tilt = 6.5 * smootherstep(min(1.0, u_act / 0.45)) - 1.5 * smootherstep(max(0.0, (u_act - 0.6) / 0.4))
            head_nod = -6.0 * math.exp(-((t_act - 10.35) / 0.55) ** 2)
            torso_lean = 3.0 * math.sin(u_act * math.pi)
            arm_l_deg = 12.0 * math.exp(-((t_act - 10.40) / 0.65) ** 2) + 4.0
            arm_r_deg = -72.0 + 6.0 * math.exp(-((t_act - 10.40) / 0.65) ** 2)
            arm_r_ext = -3.4
            ant_target = 9.0 * smootherstep(max(0.0, min(1.0, (t_in - 0.35) / 0.75)))
            blink_amt = natural_blink_curve(t, [11.75], fps=FPS)

            # Lip-synced gasp driven directly from stem_vo_lili_v6.wav
            mouth_open = float(lili_amp[fi]) if lili_gate[fi] else 0.0
            mouth_viseme = "gasp" if lili_gate[fi] else "closed"
            eyelid_state = "closed_happy"
            bounce_strength = 0.32

        # ===================================================================
        # PLAN 4 — 04_immersion (13.00–18.00s, f 390..539)
        # ===================================================================
        elif shot_idx == 3:
            ue = smootherstep(u)
            pan_x = -48.0 + ue * 96.0
            frame = stage_p4.render_backdrop(t, pan_x=pan_x, pan_y=10.0 - 8.0 * ue, zoom=1.05 + 0.05 * ue, breeze_amp=0.92)

            lx, ly, vx, vy = hermite_eval(p4_keys, t)
            # Secondary living companions weaving in the poppy forest
            bfly_orange.draw(frame, 520.0 + 140.0 * ue, 430.0 + 38.0 * math.sin(t * 2.2), target_w=118.0, t=t, angle_deg=10.0 * math.cos(t * 2.2), facing=1.0, flap_hz=4.6)
            bee_friend.draw(frame, 1460.0 - 95.0 * ue, 620.0 + 26.0 * math.cos(t * 2.4), target_w=155.0, t=t, angle_deg=6.0, facing=-1.0, flap_hz=5.4)

            # Smooth three_quarter_r -> profile_r -> three_quarter_l -> three_quarter_r slalom turns
            if t < 14.05:
                orientation = "three_quarter_r"
            elif t < 15.10:
                orientation = "profile_r"
            elif t < 16.15:
                orientation = "three_quarter_l"  # playful look-back curve during S-loop!
            else:
                orientation = "three_quarter_r"

            # Mid-layer passing poppy
            _alpha_fg_m = fg_poppy_m
            from multiplane_v6 import composite_rgba
            composite_rgba(frame, _alpha_fg_m, 1180.0 - ue * 260.0 + 12.0 * math.sin(t * 2.1), H - 135.0, 355.0, -4.0 + 3.5 * math.sin(t * 1.9))

            scale_px = 368.0
            wing_hz = 5.6
            wing_blur = 0.62
            tilt_target = max(-11.0, min(11.0, vy * 0.025 + (4.0 if orientation == "three_quarter_l" else 0.0)))
            torso_lean = -5.0 if orientation != "three_quarter_l" else 4.0
            head_tilt = 5.0 * math.sin(u_act * math.pi * 2.0)
            arm_l_deg, arm_r_deg = 8.0, -72.0
            arm_r_ext = -3.4
            leg_l_deg, leg_r_deg = 16.0, 18.0
            leg_l_ext, leg_r_ext = -0.25, -0.25
            blink_amt = natural_blink_curve(t, [15.45], fps=FPS)
            ant_target = 4.0 * math.sin(t * 3.1)
            bounce_strength = 0.38

            if fi % 2 == 0:
                pollen_trail.append((lx - 52.0, ly + 18.0, t))
            draw_pollen_slipstream(frame, pollen_trail, t)

        # ===================================================================
        # PLAN 5 — 05_rencontre (18.00–25.00s, f 540..749)
        # ===================================================================
        elif shot_idx == 4:
            fl_fi = int(round((t - FLEURS_LINE_T) * FPS))
            poppy_talk = fleurs_gate[fl_fi] if 0 <= fl_fi < len(fleurs_gate) else False
            active_bg = bg_pop_talk if poppy_talk else bg_pop_closed

            # Rock-steady camera (gentle smooth push-in, ZERO jitter!)
            pan_x = -8.0 + u * 16.0
            frame = stage_p5.render_backdrop(t, pan_x=pan_x, pan_y=10.0, zoom=1.09 + 0.03 * smootherstep(u), breeze_amp=0.52, bg_override=active_bg)

            orientation = "three_quarter_r"
            scale_px = 438.0
            lx = 492.0 + 8.0 * math.sin(t * 1.13) + 3.0 * math.cos(t * 2.11)
            ly = 342.0 + 7.0 * math.sin(t * 1.49) + 3.0 * math.cos(t * 2.57)
            wing_hz = 4.8
            wing_blur = 0.38

            is_lili_talking = bool(lili_gate[fi])
            mouth_open = float(lili_amp[fi]) if is_lili_talking else 0.0
            mouth_viseme = "talk" if is_lili_talking else "closed"

            if is_lili_talking:
                # Expressive wonder/joy acting gestures while speaking
                gest = math.sin((t_act - LILI_LINE_T) * 3.8)
                torso_lean = 3.0 + 4.5 * gest
                head_tilt = 5.0 + 3.5 * math.cos((t_act - LILI_LINE_T) * 2.9)
                head_nod = -3.5 * gest
                arm_l_deg = 16.0 + 12.0 * gest
                arm_r_deg = -64.0 + 10.0 * gest
                arm_r_ext = -2.8 + 0.6 * gest
                blink_amt = natural_blink_curve(t, [20.25], fps=FPS)
            elif t >= FLEURS_LINE_T:
                # Warm listening reaction while poppies laugh
                torso_lean = 5.0
                head_tilt = 6.5
                head_nod = 3.0 * math.sin((t_act - FLEURS_LINE_T) * 2.2)
                arm_l_deg, arm_r_deg = 6.0, -72.0
                arm_r_ext = -3.4
                blink_amt = natural_blink_curve(t, [22.60, 24.05], fps=FPS)
            else:
                torso_lean = 2.0
                head_tilt = 3.0
                blink_amt = natural_blink_curve(t, [18.38], fps=FPS)

            tilt_target = 4.2 + 2.0 * math.sin(t * 1.37)
            ant_target = 2.8 * math.sin(t * 2.2)
            bounce_strength = 0.36

        # ===================================================================
        # PLAN 6 — 06_butinage (25.00–31.00s, f 750..929)
        # Full Gate-1-validated landing, petal flex, pollen harvest & lift-off
        # ===================================================================
        elif shot_idx == 5:
            cam_u = smootherstep(min(1.0, t_in / 4.80))
            pan_x = -26.0 + 44.0 * cam_u
            pan_y = -8.0 + 22.0 * cam_u
            zoom = 1.02 + 0.08 * cam_u

            poppy_hero.stem_base_x = HERO_STEM_X - pan_x * 0.90
            poppy_hero.stem_base_y = HERO_STEM_Y - pan_y * 0.70
            poppy_hero.receptacle_x = HERO_RECEPT_X - pan_x * 0.90
            poppy_hero.receptacle_y = HERO_RECEPT_Y - pan_y * 0.70

            if t_in < 1.95:
                load_w = 0.0
            else:
                u_land = min(1.0, (t_in - 1.95) / 0.12)
                harvest_shift = 0.12 * math.sin(max(0.0, t_in - 2.75) * 3.8) if 2.75 <= t_in < 4.45 else 0.0
                load_w = u_land * (0.95 + harvest_shift)

            bend_px, sway_px = poppy_hero.step_physics(load_w, t, dt=dt)
            poppy_hero.update_pollen_burst(dt=dt)

            frame = stage_p6.render_backdrop(t, pan_x=pan_x, pan_y=pan_y, zoom=zoom, breeze_amp=0.50)
            bfly_orange.draw(frame, 345.0 - pan_x * 0.85 + 65.0 * math.sin(t * 0.95), 590.0 - pan_y * 0.70 + 38.0 * math.cos(t * 1.45), target_w=112.0, t=t, angle_deg=12.0 * math.cos(t * 0.95), facing=1.0 if math.cos(t * 0.95) >= 0 else -1.0, flap_hz=4.4)

            geom_now = poppy_hero.geometry_at(bend_px, sway_px)
            land_x, land_y = geom_now["landing_pos"]
            petal_cx, petal_cy = geom_now["petal_center"]
            petal_contact_roi = geom_now["petal_contact_roi"]

            if t_in < 1.30:
                shadow_s = 0.0
            elif t_in < 1.95:
                shadow_s = 0.65 * smootherstep((t_in - 1.30) / 0.65)
            else:
                shadow_s = 0.65 + 0.35 * min(1.0, (t_in - 1.95) / 0.14)

            pollen_glow = 1.0 + 0.18 * math.sin(t * 5.0) if 2.75 <= t_in <= 4.45 else 1.0
            poppy_hero.draw_flower_body(frame, bend_px=bend_px, sway_px=sway_px, contact_shadow_strength=shadow_s, pollen_glow=pollen_glow)
            stamen_x, stamen_y = _draw_painterly_cup_and_stamen(
                frame, cup_sprite=cup_sprite, stamen_local=stamen_local,
                petal_cx=petal_cx, petal_cy=petal_cy, petal_w=poppy_hero.petal_width,
                bend_px=bend_px, pollen_glow=pollen_glow,
            )

            foot_anchor = True
            t_in_act = t_act - s0

            if t_in < 1.15:
                # Beat 1: Discovery & Deceleration (25.00–26.15s)
                u1 = t_in / 1.15
                u1_act = max(0.0, min(1.0, t_in_act / 1.15))
                lx, ly, vx, vy = hermite_eval(p6_keys, t)
                lx += (land_x - touch_x_nom) * smootherstep(max(0.0, (t_in - 0.60) / 0.55))
                ly += (land_y - touch_y_nom) * smootherstep(max(0.0, (t_in - 0.60) / 0.55))
                orientation = "profile_r" if t_in < 0.68 else "three_quarter_r"
                if orientation == "profile_r":
                    lx += 14.0
                scale_px = 330.0 + 90.0 * smootherstep(u1)
                wing_flare = math.exp(-((t_in - 0.68) / 0.16) ** 2)
                wing_hz = 6.0 - 1.4 * smootherstep(u1) + 1.2 * wing_flare
                wing_blur = 0.78 - 0.30 * smootherstep(u1) + 0.18 * wing_flare
                squash_y = 1.0 - 0.03 * wing_flare
                head_tilt = 5.0 * smootherstep(max(0.0, (u1_act - 0.25) / 0.75))
                head_nod = -6.0 * smootherstep(max(0.0, (u1_act - 0.20) / 0.80))
                torso_lean = -12.0 + 4.0 * smootherstep(max(0.0, (u1_act - 0.50) / 0.50))
                arm_l_deg, arm_r_deg = 12.0, -72.0
                arm_r_ext = -3.6
                leg_l_deg, leg_r_deg = 22.0, 24.0
                leg_l_ext, leg_r_ext = -0.35, -0.35
                basket_target_tilt = -6.0
                blink_amt = natural_blink_curve(t, [25.48], fps=FPS)
                tilt_target = max(-11.0, min(11.0, -vx * 0.011 + vy * 0.012 + 4.0 * wing_flare))
                ant_target = 10.0 * smootherstep(max(0.0, (u1 - 0.30) / 0.70)) - 6.0

            elif t_in < 1.95:
                # Beat 2: Straightening & Leg Prep (26.15–26.95s)
                u2 = (t_in - 1.15) / 0.80
                u2_act = max(0.0, min(1.0, (t_in_act - 1.15) / 0.80))
                lx, ly, vx, vy = hermite_eval(p6_keys, t)
                lx += (land_x - touch_x_nom)
                ly += (land_y - touch_y_nom)
                orientation = "three_quarter_r"
                scale_px = 420.0 + 18.0 * smootherstep(u2)
                wing_hz = 4.6 - 1.2 * smootherstep(u2)
                wing_blur = 0.46 - 0.22 * smootherstep(u2)
                squash_y = 1.0 + 0.03 * math.sin(u2 * math.pi)
                torso_lean = -8.0 + 10.0 * smootherstep(u2_act)
                head_tilt = 5.0 - 3.0 * smootherstep(u2_act)
                head_nod = -6.0 + 8.0 * smootherstep(u2_act)
                arm_l_deg, arm_r_deg = 8.0 - 8.0 * u2_act, -72.0 - 2.0 * u2_act
                arm_r_ext = -3.6
                leg_l_deg = 22.0 - 32.0 * smootherstep(u2_act)
                leg_r_deg = 24.0 - 18.0 * smootherstep(u2_act)
                leg_l_ext = -0.35 + 1.20 * smootherstep(u2_act)
                leg_r_ext = -0.35 + 1.20 * smootherstep(u2_act)
                basket_target_tilt = -5.0 + 7.0 * smootherstep(u2_act)
                tilt_target = 3.0 * (1.0 - smootherstep(u2))
                ant_target = 6.0 - 4.0 * smootherstep(u2)

            elif t_in < 2.75:
                # Beat 3: Touchdown & Petal Flex (26.95–27.75s)
                u3 = (t_in - 1.95) / 0.80
                u3_act = max(0.0, min(1.0, (t_in_act - 1.95) / 0.80))
                lx, ly = land_x, land_y
                orientation = "three_quarter_r"
                scale_px = 438.0
                wing_hz = 2.6 * (1.0 - smootherstep(min(1.0, u3 / 0.65)))
                wing_blur = 0.22 * (1.0 - smootherstep(min(1.0, u3 / 0.55)))
                wing_base_deg = -14.0 if t_in >= 2.25 else 0.0
                impact_env = math.exp(-u3 * 4.8) * math.sin(u3 * math.pi * 2.4)
                squash_y = 1.0 - 0.11 * max(0.0, math.sin(min(1.0, u3 / 0.35) * math.pi)) + 0.03 * impact_env
                torso_sq = 1.0 - 0.08 * math.exp(-u3 * 5.2) * math.sin(u3 * math.pi * 2.2)
                torso_lean = 2.0 - 4.0 * math.exp(-u3_act * 4.0) * math.sin(u3_act * math.pi * 1.5)
                head_tilt = 2.0 + 3.0 * smootherstep(max(0.0, (u3_act - 0.35) / 0.65))
                head_nod = 2.0 + 4.0 * math.exp(-u3_act * 4.5) * math.sin(u3_act * math.pi)
                arm_l_deg, arm_r_deg = -4.0 * math.sin(u3_act * math.pi), -74.0 + 4.0 * smootherstep(max(0.0, (u3_act - 0.6) / 0.4))
                arm_r_ext = -3.6 + 0.4 * smootherstep(max(0.0, (u3_act - 0.6) / 0.4))
                leg_l_deg = -10.0 + 10.0 * smootherstep(min(1.0, u3_act / 0.55))
                leg_r_deg = 6.0 - 6.0 * smootherstep(min(1.0, u3_act / 0.55))
                leg_l_ext = 0.85 - 0.95 * smootherstep(min(1.0, u3_act / 0.45))
                leg_r_ext = 0.85 - 0.95 * smootherstep(min(1.0, u3_act / 0.45))
                basket_target_tilt = 6.0 * math.sin(u3 * math.pi * 2.0) * math.exp(-u3 * 3.0)
                blink_amt = natural_blink_curve(t, [27.45], fps=FPS)
                tilt_target = -2.5 * math.exp(-u3 * 4.0) * math.sin(u3 * 8.0)
                ant_target = 5.0 * math.sin(u3 * 6.5) * math.exp(-u3 * 2.5)
                impact_kick = -14.0 if 808 <= fi <= 812 else 0.0

            elif t_in < 4.45:
                # Beat 4: Two Physical Arm-to-Basket Pollen Harvest Arcs (27.75–29.45s)
                u4 = (t_in - 2.75) / 1.70
                u4_act = max(0.0, min(1.0, (t_in_act - 2.75) / 1.70))
                lx, ly = land_x, land_y
                orientation = "three_quarter_r"
                scale_px = 438.0
                wing_hz = 0.0
                wing_blur = 0.0
                wing_base_deg = -14.0
                cyc_p = (u4_act * 2.0) % 1.0
                if cyc_p < 0.44:
                    k = smootherstep(cyc_p / 0.44)
                    reach, deposit = k, 0.0
                    paw_carry_amt = max(0.0, (k - 0.65) / 0.35)
                elif cyc_p < 0.88:
                    k = smootherstep((cyc_p - 0.44) / 0.44)
                    reach, deposit = 1.0 - k, k
                    paw_carry_amt = 1.0 - max(0.0, (k - 0.60) / 0.40)
                else:
                    k = smootherstep((cyc_p - 0.88) / 0.12)
                    reach, deposit = 0.0, 1.0 - k * 0.6
                    paw_carry_amt = 0.0

                squash_y = 0.96 + 0.04 * deposit
                torso_sq = 0.96 + 0.04 * deposit
                torso_lean = 3.0 - 25.0 * reach + 3.0 * deposit
                head_tilt = -5.0 * reach + 4.0 * deposit
                head_nod = 2.0 - 9.0 * reach + 5.0 * deposit
                arm_r_deg = -70.0 + 60.0 * reach - 4.0 * deposit
                arm_r_ext = -3.2 + 7.0 * reach - 0.4 * deposit
                arm_l_deg = 10.0 * reach - 4.0 * deposit
                arm_l_ext = 0.5 * reach
                leg_l_ext, leg_r_ext = -0.10, -0.10

                cyc_cont = (u4 * 2.0) % 1.0
                c_idx_cont = 0 if u4 < 0.50 else 1
                dep_prog = smootherstep(max(0.0, min(1.0, (cyc_cont - 0.48) / 0.36)))
                basket_fill = min(1.0, (0.50 * c_idx_cont) + 0.50 * dep_prog)
                basket_target_tilt = -5.0 * reach + 13.0 * deposit
                basket_target_dy = -14.0 * deposit
                blink_amt = natural_blink_curve(t, [28.35], fps=FPS)
                tilt_target = -3.0 * reach + 2.0 * deposit
                ant_target = -5.0 * reach + 3.0 * deposit

                if fi in (845, 847, 849, 871, 873, 875):
                    poppy_hero.emit_pollen_burst(count=9, origin_x=stamen_x, origin_y=stamen_y, target_x=lx + 62.0, target_y=ly - 86.0, seed=fi)

            else:
                # Beat 5: Upright Satisfaction & Takeoff Anticipation (29.45–31.00s)
                u5 = (t_in - 4.45) / 1.55
                u5_act = max(0.0, min(1.0, (t_in_act - 4.45) / 1.55))
                lx, ly = land_x, land_y
                orientation = "three_quarter_r"
                scale_px = 438.0
                rise_u = smootherstep(min(1.0, u5 / 0.42))
                rise_act = smootherstep(min(1.0, u5_act / 0.45))
                takeoff_antic = smoothstep(0.80, 1.00, u5)
                wing_hz = 2.8 * takeoff_antic
                wing_blur = 0.25 * takeoff_antic
                wing_base_deg = -14.0 * (1.0 - takeoff_antic)
                squash_y = 0.99 + 0.03 * math.sin(min(1.0, u5 / 0.45) * math.pi) - 0.06 * takeoff_antic
                torso_sq = 0.99 + 0.02 * math.sin(min(1.0, u5_act / 0.50) * math.pi)
                torso_lean = 3.0 + 6.0 * rise_act - 8.0 * takeoff_antic
                head_tilt = 2.0 + 7.0 * smootherstep(min(1.0, u5_act / 0.55))
                head_nod = 3.0 - 7.0 * smootherstep(min(1.0, u5_act / 0.55))
                arm_l_deg, arm_r_deg = 4.0, -74.0 + 2.0 * rise_act
                arm_r_ext = -3.6
                leg_l_ext, leg_r_ext = -0.10, -0.10
                basket_fill = 1.0
                basket_target_tilt = 4.0 * (1.0 - rise_u) + 1.5 * math.sin(u5 * math.pi)
                basket_target_dy = -6.0 * (1.0 - rise_u)
                blink_amt = natural_blink_curve(t, [30.10], fps=FPS)
                tilt_target = 2.0 * rise_u + 1.0 * math.sin(u5 * 2.4)
                ant_target = 4.0 * rise_u + 2.5 * math.sin(u5 * 3.0)

            bounce_strength = 0.46 if t_in >= 1.90 else 0.18
            bounce_color = (0.95, 0.32, 0.22)

        # ===================================================================
        # PLAN 7 — 07_contemplation (31.00–35.00s, f 930..1049)
        # Warm sunset/rainbow horizon takeoff + ~1.2s living meadow hold!
        # ===================================================================
        else:
            ue = smootherstep(u)
            pan_x = 18.0 - ue * 38.0
            pan_y = 6.0 - ue * 14.0
            frame = stage_p7.render_backdrop(t, pan_x=pan_x, pan_y=pan_y, zoom=1.08 - 0.05 * ue, breeze_amp=0.62)

            lx, ly, vx, vy = hermite_eval(p7_keys, t)
            orientation = "three_quarter_r" if t < 31.85 else "profile_r"
            scale_px = 340.0 * max(0.36, 1.0 - 0.54 * ue)
            wing_hz = 5.6
            wing_blur = 0.68
            basket_fill = 1.0
            arm_l_deg, arm_r_deg = 6.0, -72.0
            arm_r_ext = -3.4
            leg_l_deg, leg_r_deg = 20.0, 22.0
            leg_l_ext, leg_r_ext = -0.32, -0.32
            tilt_target = max(-9.0, min(9.0, vy * 0.025 + vx * 0.01))
            ant_target = -6.0
            rim_strength = 0.55
            bounce_strength = 0.22
            bounce_color = (0.98, 0.68, 0.32)

            if fi % 2 == 0 and lx < W + 60.0:
                pollen_trail.append((lx - 45.0, ly + 20.0, t))
            draw_pollen_slipstream(frame, pollen_trail, t)
            subject_in_frame = lx < (W + 130.0)

        # -------------------------------------------------------------------
        # Shared Pose Assembly, Springs, Foreground & Pipe Write
        # -------------------------------------------------------------------
        if wing_hz > 0.1:
            wing_phase += wing_hz * dt * 2.0 * math.pi
            wf = math.sin(wing_phase)
        else:
            wf = 0.12 * math.sin(t * 2.2)

        wing_up_deg = wing_base_deg + wf * (20.0 if wing_hz > 3.0 else (8.0 if wing_hz > 0.5 else 2.5))
        wing_lo_deg = wing_base_deg * 0.72 + wf * (15.0 if wing_hz > 3.0 else (6.0 if wing_hz > 0.5 else 2.0))

        if shot_cut_reset:
            vx_approx = 0.0
            vy_approx = 0.0
        else:
            vy_approx = max(-900.0, min(900.0, (ly - prev_ly) / dt))
            vx_approx = max(-900.0, min(900.0, (lx - prev_lx) / dt))
        prev_lx, prev_ly = lx, ly

        body_tilt = tilt_sp.step(tilt_target, dt)
        ant_l_deg = ant_l_sp.step(ant_target - vy_approx * 0.010, dt)
        ant_r_deg = ant_r_sp.step(ant_target * 1.08 - vy_approx * 0.011, dt)
        hat_dy = hat_dy_sp.step(impact_kick * 0.45 - vy_approx * 0.010, dt)
        hat_tilt = hat_tilt_sp.step(-vx_approx * 0.006 + (3.0 if 808 <= fi <= 815 else 0.0), dt)
        flower_sway = flower_sp.step(-vx_approx * 0.012 + 6.0 * math.sin(t * 2.8), dt)
        collar_dy = collar_dy_sp.step(impact_kick * 0.25, dt)
        collar_sq = collar_sq_sp.step(1.0 - (0.05 if 808 <= fi <= 813 else 0.0), dt)
        pack_dy = pack_dy_sp.step(impact_kick * 0.35 - vy_approx * 0.008, dt)
        pack_tilt = pack_tilt_sp.step(-vx_approx * 0.008, dt)
        basket_dy = basket_dy_sp.step(basket_target_dy + impact_kick * 0.40 - vy_approx * 0.010, dt)
        basket_tilt = basket_tilt_sp.step(basket_target_tilt, dt)

        # Apply clean basket fill & paw pollen highlight dynamically
        o_assets = pose_bank.get_orientation(orientation, "default")
        if orientation in full_baskets:
            o_assets.parts["basket"] = _apply_basket_fill_level(full_baskets[orientation], basket_fill)
        if orientation == "three_quarter_r":
            o_assets.parts["arm_r"] = _apply_paw_pollen_glow(clean_arm_r, paw_carry_amt)

        pose = LiliArticulatedPoseV6(
            orientation=orientation,
            variant="default",
            scale_px=scale_px,
            facing=1.0,
            frame_idx=fi,
            acting_step_frames=2,
            body_tilt_deg=body_tilt,
            squash_y=squash_y,
            breath=math.sin(t * 2.3),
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
            mouth_open=mouth_open,
            mouth_viseme=mouth_viseme,
            blink_amt=blink_amt,
            eyelid_state=eyelid_state,
            rim_strength=rim_strength,
            bounce_strength=bounce_strength,
            bounce_color=bounce_color,
        )

        if subject_in_frame:
            tel = rig.composite_onto(frame, pose, lx, ly, foot_anchor=foot_anchor)
        else:
            tel = None

        # Stage foreground & grade per shot
        if shot_idx == 0:
            frame = stage_p1.render_foreground_and_grade(frame, fi, t, pan_x=pan_x, sunbeam_origin_x=0.78, particle_kind="pollen", particle_count=26, particle_seed=910)
        elif shot_idx == 2:
            frame = stage_p3.render_foreground_and_grade(frame, fi, t, pan_x=pan_x, sunbeam_origin_x=0.14, particle_kind="petals", particle_count=22, particle_seed=930)
        elif shot_idx == 3:
            from multiplane_v6 import composite_rgba
            composite_rgba(frame, fg_poppy_l, 210.0 - ue * 360.0 + 14.0 * math.sin(t * 2.2), H - 30.0, 460.0, 4.5 * math.sin(t * 1.8))
            composite_rgba(frame, fg_poppy_r, 1780.0 - ue * 400.0 - 12.0 * math.cos(t * 2.0), H - 25.0, 460.0, -4.5 * math.cos(t * 1.9))
            frame = stage_p4.render_foreground_and_grade(frame, fi, t, pan_x=pan_x, sunbeam_origin_x=0.22, particle_kind="petals", particle_count=28, particle_seed=940)
        elif shot_idx == 4:
            frame = stage_p5.render_foreground_and_grade(frame, fi, t, pan_x=pan_x, sunbeam_origin_x=0.16, particle_kind="petals", particle_count=20, particle_seed=950)
        elif shot_idx == 5:
            poppy_hero.draw_pollen_particles(frame)
            frame = stage_p6.render_foreground_and_grade(frame, fi, t, pan_x=pan_x, sunbeam_origin_x=0.14, sunbeam_strength=0.065, particle_kind="pollen", particle_count=28, particle_seed=960)
        else:
            frame = stage_p7.render_foreground_and_grade(frame, fi, t, pan_x=pan_x, sunbeam_origin_x=0.52, particle_kind="petals", particle_count=24, particle_seed=970)

        if tel is not None:
            cuts.record_subject_frame(fi, tel, active_acting=True, petal_contact_roi=petal_contact_roi)

        # Write un-faded frames to M4->M5 handoff pipes (`sc_05_raw` f 0..539, `sc_06_raw` f 540..1049)
        raw_rgb_u8 = np.clip(frame * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
        raw_bytes = raw_rgb_u8.tobytes()
        if fi < SPLIT_FRAME:
            proc_sc05.stdin.write(raw_bytes)
        else:
            proc_sc06.stdin.write(raw_bytes)

        # Apply clean entry/exit fade ONLY on standalone master
        master_frame = frame
        if fi < 12:
            master_frame = master_frame * smootherstep(fi / 11.0)
        elif fi >= N_FRAMES - 28:
            master_frame = master_frame * (1.0 - smootherstep((fi - (N_FRAMES - 28)) / 27.0))
        master_u8 = np.clip(master_frame * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
        proc_master.stdin.write(master_u8.tobytes())

        if fi % 150 == 0:
            print(f"  [PROGRESS] frame {fi}/{N_FRAMES} ({t:.1f}s / {DUR_S:.1f}s — {sname})", flush=True)

    for p in (proc_master, proc_sc05, proc_sc06):
        p.stdin.close()
        rc = p.wait()
        if rc != 0:
            raise RuntimeError(f"FFmpeg encode failed (rc={rc})")

    # Atomic replace of all output files
    os.replace(tmp_master_mp4, OUT_MASTER_MP4)
    os.replace(tmp_sc05_mp4, HANDOFF_DIR / "sc_05_raw.mp4")
    os.replace(tmp_sc06_mp4, HANDOFF_DIR / "sc_06_raw.mp4")

    cuts.write(SCENE_DIR / "cuts.json")

    handoff_timings = {
        "version": "6.0",
        "fps": FPS,
        "total_frames": N_FRAMES,
        "total_duration_s": DUR_S,
        "splits": {
            "sc_05": {
                "file": "sc_05_raw.mp4",
                "start_frame": 0,
                "end_frame_exclusive": SPLIT_FRAME,
                "frame_count": SPLIT_FRAME,
                "duration_s": SPLIT_FRAME / float(FPS),
                "plans": ["01_depart", "02_decouverte", "03_emerveillement", "04_immersion"],
                "faded": False,
            },
            "sc_06": {
                "file": "sc_06_raw.mp4",
                "start_frame": SPLIT_FRAME,
                "end_frame_exclusive": N_FRAMES,
                "frame_count": N_FRAMES - SPLIT_FRAME,
                "duration_s": (N_FRAMES - SPLIT_FRAME) / float(FPS),
                "plans": ["05_rencontre", "06_butinage", "07_contemplation"],
                "faded": False,
            },
        },
        "plans": [
            {"id": sname, "start_s": s0, "end_s": s1, "start_frame": f0, "end_frame_exclusive": f1}
            for sname, s0, s1, f0, f1 in SHOTS
        ],
        "hard_cuts": cuts.hard_cuts,
        "dialogue_intervals": [
            {"speaker": "Lili", "plan": "03_emerveillement", "start_s": OH_GASP_T, "end_s": round(audio_info["oh_end_s"], 4), "audio": str(OH_GASP_WAV)},
            {"speaker": "Lili", "plan": "05_rencontre", "start_s": LILI_LINE_T, "end_s": round(audio_info["lili_end_s"], 4), "audio": str(LILI_POPPIES_WAV)},
            {"speaker": "Coquelicots", "plan": "05_rencontre", "start_s": FLEURS_LINE_T, "end_s": round(audio_info["fleurs_end_s"], 4), "audio": str(FLEURS_WAV)},
        ],
        "stems": {
            "bgm": "stem_bgm_v6.wav",
            "vo_lili": "stem_vo_lili_v6.wav",
            "vo_fleurs": "stem_vo_fleurs_v6.wav",
            "sfx_amb": "stem_sfx_amb_v6.wav",
        },
        "loudness_master": audio_info["loudness_stats"],
    }
    tmp_ht = HANDOFF_DIR / "handoff_timings.json.tmp"
    tmp_ht.write_text(json.dumps(handoff_timings, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_ht, HANDOFF_DIR / "handoff_timings.json")

    print(f"[DONE] Pilote V6 ready -> {OUT_MASTER_MP4} ({OUT_MASTER_MP4.stat().st_size / 1e6:.2f} MB)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
