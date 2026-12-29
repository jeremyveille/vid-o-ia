"""
render_pilote_v5.py — Studio-Grade 35.0s (1050f, 1080p30 CFR) Animated Pilot V5
for L'Abeille Voyageuse — Découverte des Coquelicots (7 Distinct Living Shots).

Core Fixes Over V4 (eliminating BOTH user-reported defects at their root!):
  1. 100% ORIGINAL HAND-DRAWN EYES RESTORED (lili_rig_v5.py):
     - ZERO PIL/geometric redrawn eyes, ZERO blanked faces!
     - Reuses real pixel-locked canonical HD sprites (lili_pollen, lili_fly + edit_closed + edit_blink)
     - Non-ghosting crisp opaque sweeping cel eyelid blinks!
     - Smooth transitions strictly between real painted closed & open smiles!
  2. ZERO JERK / ZERO NYQUIST ALIASING:
     - Wings beat at smooth alias-free musical frequencies (3.2–6.2 Hz, well below 15 Hz Nyquist!)
       with directional translucent downstroke motion-blur veil.
     - True C2-smooth cubic Hermite splines for ALL flight trajectories (continuous pos, vel, acc).
     - Real damped harmonic springs (Spring1D) for antennae & body banking follow-through.
     - Eliminated abrupt 1-frame pose swap in Plan 4 (continuous graceful lili_pollen slalom!).
     - Eliminated violent fl_val camera shake in Plan 5 (V4 max_jerk=13.11 -> smooth rock-steady!).
     - Low-pass hysteresis on flower mouth swap (zero rapid flicker!).
     - Longer smoother crossfade in Plan 2 (V4 max_jerk=9.18 -> silky 0.85s dissolve!).
     - Reuses V4's proven linear 2-pass -15.9 LUFS / -2.0 dBTP master mix & 4 separated stems!
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]  # abeille-voyageuse/
REPO = ROOT.parent
V4_AUDIO_DIR = ROOT / "production" / "scenes" / "pilote_coquelicots_v4" / "audio"
V4_TMP_DIR = ROOT / "production" / "scenes" / "pilote_coquelicots_v4" / "_tmp"
RENDERS_DIR = HERE / "renders"
VAL_DIR = HERE / "validation"
TMP_DIR = HERE / "_tmp"
MASTERS_DIR = ROOT / "production" / "masters"
for d in (RENDERS_DIR, VAL_DIR, TMP_DIR, MASTERS_DIR):
    d.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(HERE))
from lili_rig_v5 import LiliRigV5, LiliPoseV5, Spring1D, hermite_eval

sys.path.insert(0, str(ROOT / "ghibli_film" / "scripts"))
import render_ghibli_film as v2
import render_ghibli_film_v3 as v3

sys.path.insert(0, str(ROOT / "scripts"))
import render_full_film_2d as base2d

W, H, FPS = 1920, 1080, 30
DUR = 35.0
N_FRAMES = int(round(DUR * FPS))  # 1050 frames exact

SHOTS = [
    ("01_depart",        0.00,  4.00),
    ("02_decouverte",    4.00,  9.00),
    ("03_emerveillement",9.00, 13.00),
    ("04_immersion",    13.00, 18.00),
    ("05_rencontre",    18.00, 25.00),
    ("06_butinage",     25.00, 31.00),
    ("07_contemplation",31.00, 35.00),
]

QWEN_LILI_FULL = REPO / "tts-audio-suite-studio" / "outputs_abeille_voyageuse" / "02_lili_coquelicots_emerveillement_qwen3_vd.wav"
FLEURS_WAV = V4_AUDIO_DIR / "fleurs_bienvenue_48k.wav"
MASTER_AUDIO_WAV = V4_TMP_DIR / "pilote_coquelicots_v4_master.wav"

OH_GASP_T = 10.15
LILI_LINE_T = 18.70
FLEURS_LINE_T = 21.55


def natural_blink_curve(t: float, centers: list[float]) -> float:
    """Authentic snappy Japanese 2D cel blink: 2f close, 2f hold, 3f open (ZERO ghost fade!)."""
    for c in centers:
        dt = t - c
        if -0.07 <= dt < 0.0:
            return min(1.0, (dt + 0.07) / 0.07)
        elif 0.0 <= dt < 0.075:
            return 1.0
        elif 0.075 <= dt < 0.175:
            return max(0.0, 1.0 - (dt - 0.075) / 0.10)
    return 0.0


def load_smooth_amp(path: Path, n_out: int, alpha: float = 0.45) -> list[float]:
    with wave.open(str(path), "rb") as wf:
        sr, ch = wf.getframerate(), wf.getnchannels()
        pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        if ch == 2:
            pcm = pcm.reshape(-1, 2).mean(axis=1)
    hop = max(1, sr // FPS)
    vals = [float(np.sqrt(np.mean(pcm[i * hop:(i + 1) * hop] ** 2))) if i * hop < len(pcm) else 0.0 for i in range(n_out)]
    mx = max(vals) if vals else 1.0
    out, prev = [], 0.0
    for v in vals:
        nv = min(1.0, v / max(1e-4, mx * 0.62))
        prev = alpha * prev + (1.0 - alpha) * nv
        out.append(prev)
    return out


def hysteresis_gate(vals: list[float], hi: float = 0.28, lo: float = 0.14, min_hold: int = 5) -> list[bool]:
    """Prevents rapid mouth chattering/flicker on flower sprites."""
    out, state, hold = [], False, 0
    for v in vals:
        if hold > 0:
            hold -= 1
        elif not state and v >= hi:
            state = True; hold = min_hold
        elif state and v <= lo:
            state = False; hold = min_hold
        out.append(state)
    return out


def extract_pure_fg_petal(bg_rgb: np.ndarray) -> np.ndarray:
    x0, y0, x1, y1 = int(W * 0.72), int(H * 0.60), int(W * 0.90), int(H * 0.84)
    patch = bg_rgb[y0:y1, x0:x1].copy()
    ph, pw = patch.shape[:2]
    r, g, b = patch[:, :, 0], patch[:, :, 1], patch[:, :, 2]
    red_m = np.clip((r - np.maximum(g, b) - 0.12) / 0.24, 0.0, 1.0)
    yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
    ell = np.clip(1.45 - (((xx - pw * 0.5) / (pw * 0.46)) ** 2 + ((yy - ph * 0.52) / (ph * 0.44)) ** 2) * 1.15, 0.0, 1.0)
    alpha = cv2.GaussianBlur(red_m * ell, (13, 13), 3.5)
    return np.concatenate([patch, alpha[:, :, None]], axis=2)


def draw_bending_petal(canvas: np.ndarray, petal: np.ndarray, cx: float, cy: float, width: float, bend_px: float) -> None:
    ph, pw = petal.shape[:2]
    sc = width / float(pw)
    nh, nw = max(8, int(ph * sc)), max(8, int(pw * sc))
    p_r = cv2.resize(petal, (nw, nh), interpolation=cv2.INTER_LINEAR)
    xx = np.linspace(-1.0, 1.0, nw, dtype=np.float32)
    sag = (1.0 - xx ** 2) * bend_px
    map_x = np.tile(np.arange(nw, dtype=np.float32), (nh, 1))
    map_y = np.arange(nh, dtype=np.float32)[:, None] - sag[None, :]
    bent = cv2.remap(p_r, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    x0, y0 = int(cx - nw * 0.5), int(cy - nh * 0.40)
    x1, y1 = min(W, x0 + nw), min(H, y0 + nh)
    cx0, cy0 = max(0, x0), max(0, y0)
    if x1 <= cx0 or y1 <= cy0:
        return
    src = bent[cy0 - y0:y1 - y0, cx0 - x0:x1 - x0]
    a = src[:, :, 3:4]
    canvas[cy0:y1, cx0:x1] = canvas[cy0:y1, cx0:x1] * (1.0 - a) + src[:, :, :3] * a


def draw_contact_shadow_roi(canvas: np.ndarray, cx: float, cy: float, rx: float, ry: float, strength: float) -> None:
    if strength <= 0.01:
        return
    x0, y0 = max(0, int(cx - rx * 2.2)), max(0, int(cy - ry * 2.4))
    x1, y1 = min(W, int(cx + rx * 2.2)), min(H, int(cy + ry * 2.4))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    sh = np.exp(-(((xx - cx) / max(1.0, rx)) ** 2 + ((yy - cy) / max(1.0, ry)) ** 2) * 1.9) * strength * 0.48
    canvas[y0:y1, x0:x1] *= (1.0 - sh[:, :, None])


def extract_painterly_fg_poppy(bg_rgb: np.ndarray, box_norm: tuple[float, float, float, float], blur: float = 11.5) -> np.ndarray:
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


def gentle_unsharp(rgb: np.ndarray, amount: float = 0.34, sigma: float = 1.2) -> np.ndarray:
    return np.clip(rgb + (rgb - cv2.GaussianBlur(rgb, (0, 0), sigma)) * amount, 0.0, 1.0)


def balance_exposure_sat(rgb: np.ndarray, luma_gain: float = 1.07, lift: float = 0.018, sat_scale: float = 0.88) -> np.ndarray:
    u8 = np.clip(rgb * 255.0, 0, 255).astype(np.uint8)
    hsv = cv2.cvtColor(u8, cv2.COLOR_RGB2HSV).astype(np.float32)
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * sat_scale, 0.0, 255.0)
    hsv[:, :, 2] = np.clip(hsv[:, :, 2] * luma_gain + lift * 255.0, 0.0, 255.0)
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB).astype(np.float32) / 255.0


def extract_contact_sheet(mp4_path: Path, out_jpg: Path) -> None:
    cap = cv2.VideoCapture(str(mp4_path))
    samples = []
    for name, s0, s1 in SHOTS:
        for frac in (0.30, 0.74):
            ts = s0 + (s1 - s0) * frac
            cap.set(cv2.CAP_PROP_POS_FRAMES, min(N_FRAMES - 1, int(round(ts * FPS))))
            ok, bgr = cap.read()
            if ok:
                samples.append((f"{name} ({ts:.2f}s)", cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)))
    cap.release()
    cols, rows, tw, th = 2, len(SHOTS), 640, 360
    sheet = Image.new("RGB", (cols * tw + 30, rows * th + 92), (20, 18, 16))
    dr = ImageDraw.Draw(sheet)
    fh = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 30) if Path("C:/Windows/Fonts/segoeuib.ttf").exists() else ImageFont.load_default()
    fl = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 18) if Path("C:/Windows/Fonts/segoeuib.ttf").exists() else ImageFont.load_default()
    dr.text((22, 20), "PILOTE V5 (35.0 s / 1050f) — YEUX ORIGINAUX RESTAURÉS + FLUIDITÉ C² SANS ALIASING", font=fh, fill=(255, 240, 200))
    for i, (lbl, rgb) in enumerate(samples):
        c, r = i % cols, i // cols
        x0, y0 = 15 + c * tw, 72 + r * th
        sheet.paste(Image.fromarray(rgb).resize((tw - 10, th - 10), Image.Resampling.LANCZOS), (x0 + 5, y0 + 5))
        dr.rectangle([x0 + 10, y0 + 10, x0 + 330, y0 + 38], fill=(0, 0, 0))
        dr.text((x0 + 18, y0 + 14), lbl, font=fl, fill=(255, 245, 214))
    sheet.save(out_jpg, quality=92)


def main() -> int:
    print(f"\n=== RENDERING PILOTE COQUELICOTS V5 ({DUR:.1f}s, {N_FRAMES}f, 1080p30 CFR — ORIGINAL EYES + C2 FLUIDITY) ===", flush=True)
    rp = LiliRigV5("pollen")
    rf = LiliRigV5("fly")

    # Painted Studio Ghibli plates
    bg_door, dp_door = v2.load_ghibli_plate("ghibli_opening_dawn", ROOT / "assets" / "bgs" / "bg_02.jpg")
    bg_hills, dp_hills = v2.load_ghibli_plate("ghibli_bg_02", ROOT / "assets" / "bgs" / "bg_02.jpg")
    bg_hills = np.clip(bg_hills * np.array([1.07, 1.055, 1.02], dtype=np.float32) + 0.015, 0.0, 1.0)
    river_mask = v3.detect_water_mask(bg_hills, kind="river")

    bg_pop_closed, dp_pop = v2.load_ghibli_plate("ghibli_bg_03", ROOT / "assets" / "bgs" / "bg_03.jpg")
    bg_pop_closed, bg_pop_talk = base2d.build_bg_lipsync_pair(
        "pilot_v5_ch03",
        ROOT / "ghibli_film" / "keyframes" / "ghibli_bg_03.png",
        ROOT / "ghibli_film" / "keyframes" / "ghibli_bg_03_open.png",
        roi_norm=(0.20, 0.48, 0.72, 0.88), max_components=4,
    )
    bg_ocean = gentle_unsharp(cv2.resize(bg_pop_closed[int(H * 0.14):int(H * 0.88), int(W * 0.30):int(W * 0.98)], (W, H), interpolation=cv2.INTER_CUBIC), 0.32, 1.2)
    dp_ocean = cv2.resize(dp_pop[int(H * 0.14):int(H * 0.88), int(W * 0.30):int(W * 0.98)], (W, H), interpolation=cv2.INTER_CUBIC)
    bg_horizon, dp_horizon = v2.load_ghibli_plate("ghibli_bg_08", ROOT / "assets" / "bgs" / "bg_08.jpg")
    bg_horizon = gentle_unsharp(bg_horizon, 0.30, 1.2)

    bokeh_pop = base2d.make_bokeh_bg(bg_pop_closed, crop_norm=(0.12, 0.14, 0.88, 0.88), blur_sigma=13.0, warm_sun=(0.16, 0.11, 0.04))
    bokeh_harvest = balance_exposure_sat(
        base2d.make_bokeh_bg(bg_pop_closed, crop_norm=(0.22, 0.18, 0.96, 0.92), blur_sigma=10.5, warm_sun=(0.14, 0.10, 0.03)),
        luma_gain=1.08, lift=0.020, sat_scale=0.88,
    )

    fg_poppy_l = extract_painterly_fg_poppy(bg_pop_closed, (0.04, 0.45, 0.32, 0.95), blur=12.0)
    fg_poppy_r = extract_painterly_fg_poppy(bg_pop_closed, (0.64, 0.48, 0.98, 0.98), blur=10.0)
    fg_poppy_m = extract_painterly_fg_poppy(bg_pop_closed, (0.36, 0.44, 0.62, 0.90), blur=7.5)
    landing_petal = extract_pure_fg_petal(bg_pop_closed)

    # Audio & smoothed lip-sync envelopes (reusing V4's proven linear -15.9 LUFS / -2.0 dBTP master mix!)
    lili_amp = load_smooth_amp(QWEN_LILI_FULL, int(math.ceil(2.9 * FPS)), alpha=0.45)
    fl_amp = load_smooth_amp(FLEURS_WAV, int(math.ceil(4.2 * FPS)), alpha=0.55)
    fl_open_gate = hysteresis_gate(fl_amp, hi=0.28, lo=0.14, min_hold=6)

    # Continuous C2 Hermite keyframe paths per shot (ZERO velocity discontinuities!)
    p1_keys = [(0.0, 515.0, 520.0), (1.05, 510.0, 522.0), (1.65, 492.0, 550.0), (2.45, 860.0, 405.0), (3.35, 1340.0, 350.0), (4.0, 1680.0, 310.0)]
    p2a_keys = [(4.0, 260.0, 495.0), (5.2, 860.0, 395.0), (6.5, 1520.0, 430.0)]
    p2b_keys = [(5.4, 210.0, 385.0), (7.2, 650.0, 345.0), (9.0, 1080.0, 400.0)]
    p4_keys = [(13.0, 260.0, 555.0), (14.4, 690.0, 375.0), (15.7, 1080.0, 595.0), (17.0, 1410.0, 405.0), (18.0, 1610.0, 470.0)]
    p6_keys = [(25.0, 740.0, 330.0), (26.35, 910.0, 625.0), (27.25, 960.0, 799.0)]
    p7_keys = [(31.0, 760.0, 535.0), (32.2, 1210.0, 375.0), (33.5, 2060.0, 235.0), (35.5, 2320.0, 195.0)]

    out_mp4 = RENDERS_DIR / "pilote_coquelicots_v5.mp4"
    tmp_mp4 = TMP_DIR / "pilote_coquelicots_v5_tmp.mp4"
    proc = v3.open_ffmpeg_30fps(tmp_mp4, MASTER_AUDIO_WAV)

    # Spring physics state (smooth continuous motion across every frame!)
    ant_l_sp, ant_r_sp = Spring1D(10.5, 0.58), Spring1D(9.6, 0.56)
    tilt_sp, wing_ph = Spring1D(7.2, 0.74), 0.0
    prev_vx, prev_shot = 0.0, -1
    trail: list[tuple[float, float, float]] = []
    prev_tail: np.ndarray | None = None
    last_frame: np.ndarray | None = None

    for fi in range(N_FRAMES):
        t = fi / float(FPS)
        dt = 1.0 / float(FPS)
        shot_idx = len(SHOTS) - 1
        for i, (_, s0, s1) in enumerate(SHOTS):
            if s0 <= t < s1:
                shot_idx = i
                break
        sname, s0, s1 = SHOTS[shot_idx]
        t_in = t - s0
        u = max(0.0, min(1.0, t_in / max(1e-4, s1 - s0)))

        if shot_idx != prev_shot:
            prev_tail = last_frame.copy() if last_frame is not None else None
            trail.clear()
            prev_vx = 0.0
            prev_shot = shot_idx

        # Smooth continuous wingbeat phase integration (alias-free 3.0..6.2 Hz!)
        def advance_wing(hz: float) -> float:
            nonlocal wing_ph
            wing_ph += hz * 2.0 * math.pi * dt
            return math.sin(wing_ph)

        # ---- PLAN 1 — LE DÉPART (0.0–4.0s) ----
        if shot_idx == 0:
            ue = v2.smootherstep(u)
            frame = v2.multiplane_camera_frame(bg_door, dp_door, t, pan_x=-28.0 + ue * 68.0, pan_y=6.0 - 12.0 * ue, zoom=1.03 + 0.04 * ue, breeze_amp=0.5)
            v2.draw_sunbeams(frame, t, origin_x=0.78, strength=0.14)
            lx, ly, vx, vy = hermite_eval(p1_keys, t)
            ax = (vx - prev_vx) * FPS; prev_vx = vx
            hz = 3.4 + 2.8 * v2.smootherstep(max(0.0, min(1.0, (t - 1.15) / 0.85)))
            wf = advance_wing(hz)
            tilt_t = max(-10.0, min(11.0, vy * 0.025 + vx * 0.012 - (6.0 * math.sin(max(0.0, min(1.0, (t - 1.0) / 0.7)) * math.pi))))
            tilt = tilt_sp.step(tilt_t, dt)
            al = ant_l_sp.step(-ax * 0.018 + 2.5 * math.sin(t * 2.3), dt)
            ar = ant_r_sp.step(-ax * 0.021 + 2.5 * math.cos(t * 2.6), dt)
            if t > 1.75 and fi % 2 == 0:
                trail.append((lx - 55.0, ly + 22.0, t))
            v2.draw_pollen_slipstream(frame, trail, t)
            sc = 320.0 * (1.0 - 0.14 * v2.smootherstep(max(0.0, min(1.0, (t - 1.8) / 2.2))))
            bl = natural_blink_curve(t, [0.68])
            mo = 0.75 * v2.smoothstep(1.9, 2.3, t) * (1.0 - v2.smoothstep(3.1, 3.6, t))
            rf.composite_onto(frame, LiliPoseV5(mouth_open=mo, blink_amt=bl, wing_up_deg=wf * 24.0, wing_lo_deg=wf * 19.0,
                                                wing_blur=0.35 + 0.50 * v2.smoothstep(1.4, 2.1, t),
                                                ant_l_deg=al, ant_r_deg=ar, body_tilt_deg=tilt,
                                                squash_y=1.0 - 0.05 * math.sin(max(0.0, min(1.0, (t - 1.05) / 0.7)) * math.pi),
                                                breath=math.sin(t * 2.2), rim_strength=0.45, scale_px=sc), lx, ly)
            v2.draw_particles_24fps(frame, t, kind="pollen", count=28, seed=910)
            frame = v2.apply_ghibli_film_grade(frame, fi, mood="dawn")

        # ---- PLAN 2 — LA DÉCOUVERTE (4.0–9.0s) : silky 0.85s dissolve! ----
        elif shot_idx == 1:
            wf = advance_wing(5.6)
            frame_h = None
            frame_p = None
            if t < 6.40:
                hu = v2.smootherstep(max(0.0, min(1.0, (t - 4.0) / 2.40)))
                frame_h = v2.multiplane_camera_frame(bg_hills, dp_hills, t, pan_x=-34.0 + hu * 74.0, pan_y=6.0 - 10.0 * hu, zoom=1.04 + 0.04 * hu, breeze_amp=0.58)
                v3.add_water_shimmer(frame_h, river_mask, t, warm=False)
                v2.draw_sunbeams(frame_h, t, origin_x=0.80, strength=0.13)
                lx, ly, vx, vy = hermite_eval(p2a_keys, t)
                ax = (vx - prev_vx) * FPS
                tilt = tilt_sp.step(max(-8.0, min(8.0, vy * 0.02 + vx * 0.01)), dt)
                al = ant_l_sp.step(-ax * 0.012, dt); ar = ant_r_sp.step(-ax * 0.015, dt)
                rf.composite_onto(frame_h, LiliPoseV5(wing_up_deg=wf * 23.0, wing_lo_deg=wf * 18.0, wing_blur=0.68,
                                                      ant_l_deg=al, ant_r_deg=ar, body_tilt_deg=tilt,
                                                      rim_strength=0.40, scale_px=275.0), lx, ly)
                v2.draw_particles_24fps(frame_h, t, kind="pollen", count=26, seed=920)
                frame_h = v2.apply_ghibli_film_grade(frame_h, fi, mood="spring")
            if t >= 5.55:
                pu = v2.smootherstep(max(0.0, min(1.0, (t - 5.55) / 3.45)))
                frame_p = v2.multiplane_camera_frame(bg_pop_closed, dp_pop, t, pan_x=34.0 - pu * 68.0, pan_y=-24.0 + pu * 32.0, zoom=1.02 + 0.06 * pu, breeze_amp=0.82)
                v2.draw_sunbeams(frame_p, t, origin_x=0.18, strength=0.15)
                lx, ly, vx, vy = hermite_eval(p2b_keys, t)
                if fi % 2 == 0 and t > 6.2:
                    trail.append((lx - 38.0, ly + 15.0, t))
                v2.draw_pollen_slipstream(frame_p, trail, t)
                tilt = tilt_sp.step(max(-6.0, min(6.0, vy * 0.02)), dt)
                rf.composite_onto(frame_p, LiliPoseV5(wing_up_deg=wf * 22.0, wing_lo_deg=wf * 17.0, wing_blur=0.62,
                                                      ant_l_deg=ant_l_sp.step(-4.0, dt), ant_r_deg=ant_r_sp.step(-5.0, dt),
                                                      body_tilt_deg=tilt, rim_strength=0.42, bounce_strength=0.28, scale_px=215.0), lx, ly)
                sway = 12.0 * math.sin(t * 1.9)
                base2d.composite_sprite(frame_p, fg_poppy_l, 155.0 - pu * 115.0 + sway, H - 85.0, 470.0, -4.0 + 2.5 * math.sin(t * 1.6))
                base2d.composite_sprite(frame_p, fg_poppy_r, W - 120.0 - pu * 100.0 - sway, H - 70.0, 425.0, 5.0 + 2.5 * math.cos(t * 1.5))
                v2.draw_particles_24fps(frame_p, t, kind="petals", count=30, seed=921)
                v2.draw_particles_24fps(frame_p, t, kind="pollen", count=24, seed=922)
                frame_p = v2.apply_ghibli_film_grade(frame_p, fi, mood="poppy")
            if frame_h is not None and frame_p is not None:
                w_cf = v2.smootherstep(max(0.0, min(1.0, (t - 5.55) / 0.85)))
                frame = frame_h * (1.0 - w_cf) + frame_p * w_cf
            else:
                frame = frame_p if frame_p is not None else frame_h

        # ---- PLAN 3 — L'ÉMERVEILLEMENT (9.0–13.0s) : 100% ORIGINAL EYES! ----
        elif shot_idx == 2:
            ue = v2.smootherstep(u)
            frame = base2d.camera_transform(bokeh_pop, scale=1.02 + 0.05 * ue, pan_x=(ue - 0.5) * 16.0, pan_y=-5.0 * ue)
            v2.draw_sunbeams(frame, t, origin_x=0.14, strength=0.14)
            hz = 5.4 - 1.5 * v2.smootherstep(max(0.0, min(1.0, u / 0.6)))
            wf = advance_wing(hz)
            # Organic calm floating hover (incommensurate gentle breathing drift)
            lx = W * 0.50 + 10.0 * math.sin(t * 1.17) + 4.0 * math.cos(t * 2.13)
            ly = H * 0.53 + 9.0 * math.sin(t * 1.63) + 3.0 * math.cos(t * 2.71)
            tilt = tilt_sp.step(2.4 * math.sin(t_in * 1.15) - 1.5 * ue, dt)
            al = ant_l_sp.step(-5.5 * v2.smootherstep(max(0.0, min(1.0, (t_in - 0.4) / 0.9))) + 2.0 * math.sin(t * 2.3), dt)
            ar = ant_r_sp.step(6.0 * v2.smootherstep(max(0.0, min(1.0, (t_in - 0.4) / 0.9))) + 2.0 * math.cos(t * 2.5), dt)
            # Authentic gentle mouth open on Qwen3-TTS "Oh…" wonder breath (10.15–10.65s) then warm smile!
            mo = 1.0 if (OH_GASP_T <= t <= OH_GASP_T + 0.48) else (0.35 if (OH_GASP_T - 0.06 <= t < OH_GASP_T or OH_GASP_T + 0.48 < t <= OH_GASP_T + 0.62) else 0.0)
            bl = natural_blink_curve(t, [11.65])
            rp.composite_onto(frame, LiliPoseV5(mouth_open=mo, blink_amt=bl,
                                                wing_up_deg=wf * 19.0, wing_lo_deg=wf * 15.0, wing_blur=0.38,
                                                ant_l_deg=al, ant_r_deg=ar, body_tilt_deg=tilt,
                                                breath=math.sin(t * 2.1), rim_strength=0.48, bounce_strength=0.30, scale_px=720.0), lx, ly)
            v2.draw_particles_24fps(frame, t, kind="petals", count=16, seed=930)
            v2.draw_particles_24fps(frame, t, kind="pollen", count=26, seed=931)
            frame = v2.apply_ghibli_film_grade(frame, fi, mood="poppy")

        # ---- PLAN 4 — L'IMMERSION (13.0–18.0s) : CONTINUOUS C2 SLALOM (NO POSE POP!) ----
        elif shot_idx == 3:
            ue = v2.smootherstep(u)
            frame = v2.multiplane_camera_frame(bg_ocean, dp_ocean, t, pan_x=-50.0 + ue * 100.0, pan_y=12.0 - 10.0 * ue, zoom=1.05 + 0.05 * ue, breeze_amp=0.95)
            v2.draw_sunbeams(frame, t, origin_x=0.22, strength=0.14)
            lx, ly, vx, vy = hermite_eval(p4_keys, t)
            ax = (vx - prev_vx) * FPS; prev_vx = vx
            wf = advance_wing(5.6)
            tilt = tilt_sp.step(max(-11.0, min(11.0, vy * 0.032)), dt)
            al = ant_l_sp.step(-ax * 0.015 + 3.0 * math.sin(t * 3.1), dt)
            ar = ant_r_sp.step(-ax * 0.018 + 3.0 * math.cos(t * 3.4), dt)
            if fi % 2 == 0:
                trail.append((lx - 58.0, ly + 22.0, t))
            v2.draw_pollen_slipstream(frame, trail, t)
            base2d.composite_sprite(frame, fg_poppy_m, 1180.0 - ue * 270.0 + 12.0 * math.sin(t * 2.1), H - 135.0, 360.0, -4.0 + 3.5 * math.sin(t * 1.9))
            bl = natural_blink_curve(t, [15.45])
            rp.composite_onto(frame, LiliPoseV5(mouth_open=0.0, blink_amt=bl,
                                                wing_up_deg=wf * 22.0, wing_lo_deg=wf * 17.0, wing_blur=0.62,
                                                ant_l_deg=al, ant_r_deg=ar, body_tilt_deg=tilt,
                                                breath=math.sin(t * 2.6), rim_strength=0.42, bounce_strength=0.38, scale_px=375.0), lx, ly)
            base2d.composite_sprite(frame, fg_poppy_l, 210.0 - ue * 380.0 + 14.0 * math.sin(t * 2.2), H - 30.0, 465.0, 4.5 * math.sin(t * 1.8))
            base2d.composite_sprite(frame, fg_poppy_r, 1780.0 - ue * 420.0 - 12.0 * math.cos(t * 2.0), H - 25.0, 465.0, -4.5 * math.cos(t * 1.9))
            v2.draw_particles_24fps(frame, t, kind="petals", count=32, seed=940)
            v2.draw_particles_24fps(frame, t, kind="pollen", count=24, seed=941)
            frame = v2.apply_ghibli_film_grade(frame, fi, mood="poppy")

        # ---- PLAN 5 — LA RENCONTRE (18.0–25.0s) : ROCK-STEADY CAMERA + 2-VOICE DIALOGUE! ----
        elif shot_idx == 4:
            fl_fi = int(round((t - FLEURS_LINE_T) * FPS))
            poppy_talk = fl_open_gate[fl_fi] if 0 <= fl_fi < len(fl_open_gate) else False
            active_bg = bg_pop_talk if poppy_talk else bg_pop_closed
            # Gentle steady cinema camera (eliminated V4's violent fl_val shake!)
            frame = v2.multiplane_camera_frame(active_bg, dp_pop, t, pan_x=-10.0 + u * 20.0, pan_y=12.0, zoom=1.09 + 0.03 * v2.smootherstep(u), breeze_amp=0.55)
            v2.draw_sunbeams(frame, t, origin_x=0.16, strength=0.13)
            li_fi = int(round((t - LILI_LINE_T) * FPS))
            if 0 <= li_fi < len(lili_amp):
                mo = lili_amp[li_fi]
                bl = natural_blink_curve(t, [20.30])
            elif t >= FLEURS_LINE_T:
                mo = 0.0
                # Warm happy listening blink as poppies laugh!
                bl = 1.0 if (23.70 <= t <= 24.55) else natural_blink_curve(t, [22.65, 23.70])
                if 24.55 < t < 24.70:
                    bl = max(0.0, 1.0 - (t - 24.55) / 0.15)
            else:
                mo = 0.0
                bl = natural_blink_curve(t, [18.42])

            wf = advance_wing(4.8)
            lx = 492.0 + 9.0 * math.sin(t * 1.13) + 3.0 * math.cos(t * 2.11)
            ly = 338.0 + 8.0 * math.sin(t * 1.49) + 3.0 * math.cos(t * 2.57)
            tilt = tilt_sp.step(4.5 + 2.2 * math.sin(t * 1.37), dt)
            al = ant_l_sp.step(2.8 * math.sin(t * 2.2), dt)
            ar = ant_r_sp.step(3.0 * math.cos(t * 2.5), dt)
            rp.composite_onto(frame, LiliPoseV5(mouth_open=mo, blink_amt=bl,
                                                wing_up_deg=wf * 18.0, wing_lo_deg=wf * 14.0, wing_blur=0.38,
                                                ant_l_deg=al, ant_r_deg=ar, body_tilt_deg=tilt,
                                                breath=math.sin(t * 2.0), rim_strength=0.45, bounce_strength=0.35, scale_px=438.0), lx, ly)
            v2.draw_particles_24fps(frame, t, kind="petals", count=18, seed=950)
            v2.draw_particles_24fps(frame, t, kind="pollen", count=22, seed=951)
            frame = v2.apply_ghibli_film_grade(frame, fi, mood="poppy")

        # ---- PLAN 6 — LE BUTINAGE (25.0–31.0s) : SMOOTH HERMITE LANDING + ELASTIC PETAL! ----
        elif shot_idx == 5:
            frame = base2d.camera_transform(bokeh_harvest, scale=1.02 + 0.035 * v2.smootherstep(u), pan_x=(u - 0.5) * 14.0, pan_y=5.0 * u)
            v2.draw_sunbeams(frame, t, origin_x=0.28, strength=0.13)
            petal_cx, petal_cy = W * 0.50, H * 0.74
            if t < 27.25:
                fx, fy, vx, vy = hermite_eval(p6_keys, t)
                bend = 0.0
                sh_s = v2.smootherstep(max(0.0, min(1.0, (t - 26.15) / 1.10))) * 0.85
                hz = 5.4 - 2.6 * v2.smootherstep(max(0.0, min(1.0, (t - 25.0) / 2.25)))
                tilt_t = max(-6.0, min(6.0, -vy * 0.012 + 2.5))
                bl = natural_blink_curve(t, [25.85])
                wb = 0.42 * (1.0 - (t - 25.0) / 2.25)
                sq = 1.0
            else:
                dt_l = t - 27.25
                bend = 26.0 * (1.0 - math.exp(-dt_l * 5.2)) + 10.0 * math.exp(-dt_l * 3.8) * math.sin(dt_l * 8.5)
                fx, fy = petal_cx, petal_cy + bend * 0.85
                sh_s = 1.0
                hz = 2.6 if t < 30.15 else 2.6 + 2.6 * v2.smootherstep((t - 30.15) / 0.85)
                tilt_t = 1.8 * math.sin(dt_l * 1.45)
                bl = 1.0 if (28.35 <= t <= 29.65) else (natural_blink_curve(t, [28.35]) if t < 28.35 else max(0.0, 1.0 - (t - 29.65) / 0.14))
                wb = 0.05 if t < 30.15 else 0.35 * ((t - 30.15) / 0.85)
                sq = 0.985 + 0.015 * math.sin(dt_l * 2.2) - (0.045 * math.sin(((t - 30.15) / 0.85) * math.pi) if t >= 30.15 else 0.0)

            wf = advance_wing(hz)
            tilt = tilt_sp.step(tilt_t, dt)
            draw_bending_petal(frame, landing_petal, petal_cx, petal_cy, 680.0, bend)
            draw_contact_shadow_roi(frame, fx, fy - 5.0, 92.0, 22.0, sh_s)
            rp.composite_onto(frame, LiliPoseV5(blink_amt=bl,
                                                wing_up_deg=(-9.0 if t >= 27.25 else 0.0) + wf * (18.0 if t < 27.25 else 7.5),
                                                wing_lo_deg=(-7.0 if t >= 27.25 else 0.0) + wf * (13.0 if t < 27.25 else 5.5),
                                                wing_blur=wb,
                                                ant_l_deg=ant_l_sp.step(2.5 * math.sin(t * 2.1), dt),
                                                ant_r_deg=ant_r_sp.step(2.5 * math.cos(t * 2.4), dt),
                                                body_tilt_deg=tilt, squash_y=sq, breath=math.sin(t * 2.0),
                                                rim_strength=0.42, bounce_strength=0.46, scale_px=470.0), fx, fy, foot_anchor=True)
            v2.draw_particles_24fps(frame, t, kind="pollen", count=24, seed=960)
            frame = v2.apply_ghibli_film_grade(frame, fi, mood="poppy")

        # ---- PLAN 7 — LA CONTEMPLATION (31.0–35.0s) ----
        else:
            ue = v2.smootherstep(u)
            frame = v2.multiplane_camera_frame(bg_horizon, dp_horizon, t, pan_x=18.0 - ue * 38.0, pan_y=6.0 - ue * 14.0, zoom=1.08 - 0.05 * ue, breeze_amp=0.60)
            v2.draw_sunbeams(frame, t, origin_x=0.52, strength=0.14)
            lx, ly, vx, vy = hermite_eval(p7_keys, t)
            wf = advance_wing(5.6)
            l_scale = 335.0 * max(0.38, 1.0 - 0.50 * ue)
            if fi % 2 == 0 and lx < W + 60:
                trail.append((lx - 48.0, ly + 22.0, t))
            v2.draw_pollen_slipstream(frame, trail, t)
            if lx < W + 180:
                tilt = tilt_sp.step(max(-9.0, min(9.0, vy * 0.025 + vx * 0.01)), dt)
                rf.composite_onto(frame, LiliPoseV5(wing_up_deg=wf * 23.0, wing_lo_deg=wf * 18.0, wing_blur=0.68,
                                                    ant_l_deg=ant_l_sp.step(-6.0, dt), ant_r_deg=ant_r_sp.step(-7.0, dt),
                                                    body_tilt_deg=tilt, rim_strength=0.55, scale_px=l_scale), lx, ly)
            v2.draw_particles_24fps(frame, t, kind="petals", count=24, seed=970)
            v2.draw_particles_24fps(frame, t, kind="pollen", count=30, seed=971)
            frame = v2.apply_ghibli_film_grade(frame, fi, mood="dawn")
            # Silky 0.45s crossfade entry into sunset horizon
            if prev_tail is not None and t_in < 0.45:
                w = v2.smootherstep(t_in / 0.45)
                frame = prev_tail * (1.0 - w) + frame * w

        # Silky 1.20s smootherstep fade-out
        if t > DUR - 1.20:
            frame *= (1.0 - v2.smootherstep(max(0.0, min(1.0, (t - (DUR - 1.20)) / 1.20))))

        last_frame = frame
        v3.write_frame(proc, frame)
        if fi % 150 == 0:
            print(f"  [PROGRESS] frame {fi}/{N_FRAMES} ({t:.1f}s / {DUR:.1f}s — {sname})", flush=True)

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg V5 failed (rc={rc})")
    shutil.move(str(tmp_mp4), str(out_mp4))
    master_v5 = MASTERS_DIR / "Pilote_Coquelicots_7Plans_1080p30_V5.mp4"
    shutil.copy2(str(out_mp4), str(master_v5))
    extract_contact_sheet(master_v5, VAL_DIR / "contact_sheet_pilote_v5.jpg")
    print(f"[DONE V5] Master ready -> {master_v5} ({master_v5.stat().st_size / 1e6:.2f} MB)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
