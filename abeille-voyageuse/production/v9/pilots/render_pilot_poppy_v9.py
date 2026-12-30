"""
render_pilot_poppy_v9.py — Poppy Scene Cinema Pilot V9 (26.80 s, 804 frames @ 30/1 FPS CFR)
for L'Abeille Voyageuse.

Reconstructs the poppy discovery, flight, landing, pollen harvest, emotional reaction,
and takeoff with true Miyazaki-inspired 2D cinematic acting:
  - S01 (0.00– 3.20s): Grand establishing aerial glide (S-curve + soaring glide)
  - S02 (3.20– 5.30s): Kinetic first-person POV dive between painted poppies
  - S03 (5.30– 7.50s): Medium tracking slalom with real Z-occlusion & air-brake
  - S04 (7.50–10.00s): Quiet contemplation & discovery reaction CU + oh_gasp (9.10s)
  - S05 (10.00–12.20s): Low-angle approach, braking wing flare & pre-touchdown downwash
  - S06 (12.20–14.30s): Match-on-action touchdown, crouch absorb, ~22px petal dip & burst
  - S07 (14.30–16.60s): Tight macro playful weight bounce & stamen curiosity
  - S08 (16.60–19.60s): Active 3-beat pollen harvest (forage_reach, basket 0.15->0.90)
  - S09 (19.60–23.40s): Emotional 85mm bokeh CU + original French speech (20.00–22.78s)
  - S10 (23.40–26.80s): Anticipated crouch, wing clap launch, petal rebound & rainbow pull-back

Outputs:
  - abeille-voyageuse/production/masters/Pilote_Coquelicots_V9_Audio_1080p30.mp4
  - abeille-voyageuse/production/masters/Pilote_Coquelicots_V9_Silent_1080p30.mp4
  - abeille-voyageuse/production/v9/pilots/poppy/pilot_poppy_v9_telemetry.json
  - abeille-voyageuse/production/v9/pilots/poppy/pilot_poppy_v9_beats_strip.jpg
  - abeille-voyageuse/production/v9/pilots/poppy/slowmo_landing_v9_strip.jpg
"""
from __future__ import annotations

import gc
import json
import math
import os
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
V9_DIR = HERE.parent
PROD_DIR = V9_DIR.parent
AB_DIR = PROD_DIR.parent
REPO_DIR = AB_DIR.parent
OUT_DIR = HERE / "poppy"
CACHE_DIR = OUT_DIR / "_cache"
TMP_DIR = OUT_DIR / "_tmp"

for _p in (V9_DIR / "engine", PROD_DIR / "v8" / "rig", PROD_DIR / "v8" / "motion", PROD_DIR / "v7"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from lili_rig_v8 import (  # noqa: E402
    FPS,
    H,
    LIGHT_GOLDEN_HOUR,
    LIGHT_MORNING_HILLS,
    LIGHT_POPPY_CLOSEUP,
    LIGHT_POPPY_DAY,
    LiliCinemaRigV8,
    LiliPoseV8,
    W,
)
from micro_v8 import (  # noqa: E402
    micro_antennae,
    micro_blink,
    micro_breath,
    micro_head_tilt,
)
from scheduler_v8 import HermiteArc, compute_max_jerk, velocity_squash_stretch  # noqa: E402
from physics_world_v8 import (  # noqa: E402
    PetalPhysicsSpring,
    VegetationLayer,
    composite_with_vegetation_occlusion,
    compute_contact_shadow,
)
from living_world_v7 import (  # noqa: E402
    SoftCloud,
    add_water_glints,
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
from audio_cinema_v7 import (  # noqa: E402
    SR_48K,
    analyze_french_visemes,
    apply_fades,
    get_audio_duration_s,
    master_loudnorm_two_pass,
    pan_stereo,
    place_in_mix,
    read_audio_f32,
    synth_meadow_breeze_v7,
    synth_petal_rustle_v7,
    synth_soft_chime_v7,
    synth_wing_flutter_v7,
    write_wav_pcm16,
)
from world_v9 import (  # noqa: E402
    add_atmospheric_depth_veil_v9,
    add_directional_sun_haze_v9,
    apply_hero_petal_bend_v9,
    draw_curved_pollen_stream_v9,
    draw_downwash_burst_v9,
    extract_red_poppy_sprite_v9,
    render_multiplane_camera_v9,
    render_pov_poppy_dive_v9,
)
from animator_v9 import (  # noqa: E402
    SecondaryChainV9,
    WingDriverV9,
    clamp,
    compute_gaze_toward_target,
    pose_switch_smear,
    pre_speech_inhale,
)

MASTERS_DIR = PROD_DIR / "masters"
OUT_AUDIO_MP4 = MASTERS_DIR / "Pilote_Coquelicots_V9_Audio_1080p30.mp4"
OUT_SILENT_MP4 = MASTERS_DIR / "Pilote_Coquelicots_V9_Silent_1080p30.mp4"
KF_DIR = AB_DIR / "ghibli_film" / "keyframes"
DP_DIR = AB_DIR / "ghibli_film" / "depth_maps"

OH_GASP_WAV = PROD_DIR / "scenes" / "pilote_coquelicots_v4" / "audio" / "lili_oh_gasp_qwen3_48k.wav"
LILI_WONDER_WAV = REPO_DIR / "tts-audio-suite-studio" / "outputs_abeille_voyageuse" / "02_lili_coquelicots_emerveillement_qwen3_vd.wav"
BGM_SRC = AB_DIR / "assets" / "audio" / "bgm_meadow.mp3"

DUR_S = 26.80
N_FRAMES = int(round(DUR_S * FPS))  # 804 frames
OH_GASP_T = 9.10
LILI_WONDER_T = 20.00

SHOTS = [
    {"id": "S01", "name": "Decouverte aerienne (Glide)",       "size": "Wide Crane -> Pan",       "t0":  0.00, "t1":  3.20, "f0":   0, "f1":  96},
    {"id": "S02", "name": "Plongee POV coquelicots",           "size": "Dynamic POV Dive",        "t0":  3.20, "t1":  5.30, "f0":  96, "f1": 159},
    {"id": "S03", "name": "Slalom et freinage (Occlusion)",    "size": "Medium Tracking",         "t0":  5.30, "t1":  7.50, "f0": 159, "f1": 225},
    {"id": "S04", "name": "Silence, regard et 'Oh!'",          "size": "85mm Reaction CU",        "t0":  7.50, "t1": 10.00, "f0": 225, "f1": 300},
    {"id": "S05", "name": "Approche contre-plongee",           "size": "Low-Angle Flare",         "t0": 10.00, "t1": 12.20, "f0": 300, "f1": 366},
    {"id": "S06", "name": "Atterrissage et flexion petale",    "size": "Close-Up Touchdown",      "t0": 12.20, "t1": 14.30, "f0": 366, "f1": 429},
    {"id": "S07", "name": "Rebond macro et curiosite",         "size": "Tight Macro CU",          "t0": 14.30, "t1": 16.60, "f0": 429, "f1": 498},
    {"id": "S08", "name": "Butinage actif et panier",          "size": "Close-Up Action",         "t0": 16.60, "t1": 19.60, "f0": 498, "f1": 588},
    {"id": "S09", "name": "Emerveillement et dialogue FR",     "size": "Emotional 85mm CU",       "t0": 19.60, "t1": 23.40, "f0": 588, "f1": 702},
    {"id": "S10", "name": "Decollage et arc-en-ciel",          "size": "Medium -> Wide Pull-Back","t0": 23.40, "t1": 26.80, "f0": 702, "f1": 804},
]

_WRIG: LiliCinemaRigV8 | None = None
_WPL: dict[str, Any] | None = None


def _build_audio_and_visemes() -> dict[str, Any]:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    n_tot = int(round(DUR_S * SR_48K))

    vis_g, op_g = analyze_french_visemes(OH_GASP_WAV, OH_GASP_T, N_FRAMES, FPS, mode="gasp")
    vis_w, op_w = analyze_french_visemes(LILI_WONDER_WAV, LILI_WONDER_T, N_FRAMES, FPS, mode="speech")
    g_dur = get_audio_duration_s(OH_GASP_WAV)
    w_dur = get_audio_duration_s(LILI_WONDER_WAV)
    g0, g1 = int(round(OH_GASP_T * FPS)), int(round((OH_GASP_T + g_dur) * FPS))
    w0, w1 = int(round(LILI_WONDER_T * FPS)), int(round((LILI_WONDER_T + w_dur) * FPS))

    visemes = ["closed"] * N_FRAMES
    openness = [0.0] * N_FRAMES
    for fi in range(N_FRAMES):
        if g0 <= fi <= g1 + 1 and op_g[fi] > 0.0:
            visemes[fi], openness[fi] = vis_g[fi], op_g[fi]
        elif w0 <= fi <= w1 + 1 and op_w[fi] > 0.0:
            visemes[fi], openness[fi] = vis_w[fi], op_w[fi]

    vo_buf = np.zeros((n_tot, 2), dtype=np.float32)
    ga, _ = read_audio_f32(OH_GASP_WAV, SR_48K)
    wa, _ = read_audio_f32(LILI_WONDER_WAV, SR_48K)
    place_in_mix(vo_buf, pan_stereo(apply_fades(ga, SR_48K, 0.015, 0.05), -0.04), OH_GASP_T, gain=0.98)
    place_in_mix(vo_buf, pan_stereo(apply_fades(wa, SR_48K, 0.02, 0.06), -0.06), LILI_WONDER_T, gain=1.08)

    # Lip-sync lag check
    mono_vo = vo_buf.mean(axis=1)
    hop = int(round(SR_48K / float(FPS)))
    rms_f = np.array([float(np.sqrt(np.mean(mono_vo[i * hop:(i + 1) * hop] ** 2))) for i in range(N_FRAMES)], dtype=np.float32)
    op_arr = np.array(openness, dtype=np.float32)
    best_lag, best_corr = 0, -1e9
    for lag in range(-4, 5):
        r0 = rms_f[max(0, -lag):min(N_FRAMES, N_FRAMES - lag)]
        o0 = op_arr[max(0, lag):min(N_FRAMES, N_FRAMES + lag)]
        if r0.size > 10 and r0.std() > 1e-5 and o0.std() > 1e-5:
            c = float(np.corrcoef(r0, o0)[0, 1])
            if c > best_corr:
                best_corr, best_lag = c, lag

    sil_idx = [i for i in range(N_FRAMES) if not (g0 - 1 <= i <= g1 + 2) and not (w0 - 1 <= i <= w1 + 2)]
    sil_closed = sum(1 for i in sil_idx if visemes[i] == "closed") / max(1, len(sil_idx))

    # Rich synchronized foley tied strictly to visual beats!
    sfx_buf = np.zeros((n_tot, 2), dtype=np.float32)
    breeze = synth_meadow_breeze_v7(DUR_S, SR_48K, seed=901)
    place_in_mix(sfx_buf, apply_fades(breeze, SR_48K, 0.4, 0.9), 0.0, gain=0.38)

    # S01 fast->glide whoosh
    w1 = synth_wing_flutter_v7(2.40, 134.0, 118.0, seed=911)
    place_in_mix(sfx_buf, pan_stereo(w1, np.linspace(-0.6, 0.45, w1.shape[0])), 0.15, gain=0.62)
    # S02 POV rushing wind & petal rustle
    w2 = synth_wing_flutter_v7(1.95, 148.0, 126.0, seed=912)
    place_in_mix(sfx_buf, pan_stereo(w2, np.linspace(-0.25, 0.25, w2.shape[0])), 3.25, gain=0.72)
    pr2 = synth_petal_rustle_v7(0.45, seed=921)
    place_in_mix(sfx_buf, pan_stereo(pr2, -0.55), 3.75, gain=0.45)
    place_in_mix(sfx_buf, pan_stereo(synth_petal_rustle_v7(0.42, seed=922), 0.55), 4.45, gain=0.45)
    # S03 air-brake slalom
    w3 = synth_wing_flutter_v7(2.10, 142.0, 112.0, seed=913)
    place_in_mix(sfx_buf, pan_stereo(w3, np.linspace(-0.35, 0.35, w3.shape[0])), 5.35, gain=0.66)
    # S04 quiet contemplation silence (7.50–9.00s): whisper-soft flutter only
    w4 = synth_wing_flutter_v7(2.20, 114.0, 110.0, seed=914)
    place_in_mix(sfx_buf, pan_stereo(w4, 0.0), 7.60, gain=0.18)
    # S05 braking flare descent
    w5 = synth_wing_flutter_v7(2.10, 132.0, 98.0, seed=915)
    place_in_mix(sfx_buf, pan_stereo(w5, np.linspace(-0.30, 0.0, w5.shape[0])), 10.05, gain=0.68)
    # S06 touchdown soft petal thud/rustle at 12.42s!
    place_in_mix(sfx_buf, pan_stereo(synth_petal_rustle_v7(0.55, seed=925), 0.0), 12.40, gain=0.88)
    # S07 macro bounce rustle at 14.85s
    place_in_mix(sfx_buf, pan_stereo(synth_petal_rustle_v7(0.40, seed=926), 0.05), 14.82, gain=0.52)
    # S08 pollen scoop sparkle & rustle
    place_in_mix(sfx_buf, pan_stereo(synth_petal_rustle_v7(1.10, seed=927), 0.08), 17.10, gain=0.45)
    place_in_mix(sfx_buf, pan_stereo(synth_soft_chime_v7(1.6, [(0.0, 880.0, 0.55), (0.28, 1174.66, 0.40)]), 0.12), 17.50, gain=0.22)
    # S09 subtle joy shimmer
    place_in_mix(sfx_buf, pan_stereo(synth_soft_chime_v7(1.8, [(0.0, 1046.5, 0.55), (0.32, 1318.5, 0.38)]), -0.05), 22.85, gain=0.20)
    # S10 takeoff wing clap + rebound rustle + climbing sweep!
    place_in_mix(sfx_buf, pan_stereo(synth_petal_rustle_v7(0.52, seed=928), -0.10), 23.86, gain=0.82)
    w10 = synth_wing_flutter_v7(2.60, 146.0, 128.0, seed=919)
    place_in_mix(sfx_buf, pan_stereo(w10, np.linspace(-0.20, 0.72, w10.shape[0])), 23.82, gain=0.78)

    # Music bed with generous contemplative dip in S04 & dialogue ducking in S09
    bgm_raw, _ = read_audio_f32(BGM_SRC, SR_48K)
    if bgm_raw.shape[0] < n_tot:
        reps = int(math.ceil(n_tot / float(bgm_raw.shape[0])))
        bgm_raw = np.tile(bgm_raw, (reps, 1))
    bgm_buf = apply_fades(bgm_raw[:n_tot].copy(), SR_48K, 0.55, 1.45)

    t_axis = np.arange(n_tot, dtype=np.float32) / float(SR_48K)
    bgm_env = np.full(n_tot, 0.25, dtype=np.float32)
    # Contemplative hush before "Oh!"
    for s0, s1, target in ((7.50, 9.65, 0.08), (19.85, 22.95, 0.11)):
        m = np.clip((t_axis - (s0 - 0.35)) / 0.35, 0.0, 1.0) * np.clip(((s1 + 0.45) - t_axis) / 0.45, 0.0, 1.0)
        bgm_env = np.minimum(bgm_env, 0.25 - (0.25 - target) * m)
    bgm_buf *= bgm_env[:, None]

    mix = np.clip(vo_buf + sfx_buf + bgm_buf, -0.98, 0.98)
    raw_wav = TMP_DIR / "poppy_v9_raw.wav"
    master_wav = TMP_DIR / "poppy_v9_master_48k.wav"
    write_wav_pcm16(raw_wav, mix, SR_48K)
    loud = master_loudnorm_two_pass(raw_wav, master_wav, target_i=-16.0, target_tp=-1.5, target_lra=9.0)

    return {
        "master_wav": str(master_wav),
        "visemes": visemes,
        "openness": openness,
        "lip_sync_lag_frames": int(best_lag),
        "lip_sync_corr": round(float(best_corr), 4),
        "silent_mouth_closed_ratio": round(float(sil_closed), 4),
        "loudness": loud,
    }


def _init_worker() -> None:
    global _WRIG, _WPL
    _WRIG = LiliCinemaRigV8()

    bg02 = load_rgb_1080p(KF_DIR / "ghibli_bg_02.png")
    dp02 = load_depth_map(DP_DIR / "ghibli_bg_02_depth.png")
    bg_hills = crop_1080p(bg02, (0.47, 0.04, 1.00, 0.96))
    dp_hills = crop_1080p(dp02, (0.47, 0.04, 1.00, 0.96), interp=cv2.INTER_LINEAR)

    bg03 = load_rgb_1080p(KF_DIR / "ghibli_bg_03.png")
    dp03 = load_depth_map(DP_DIR / "ghibli_bg_03_depth.png")

    bg08 = load_rgb_1080p(KF_DIR / "ghibli_bg_08.png")
    dp08 = load_depth_map(DP_DIR / "ghibli_bg_08_depth.png")

    p6_box = (0.10, 0.34, 0.78, 0.98)
    bg_p6 = crop_1080p(bg08, p6_box)
    dp_p6 = crop_1080p(dp08, p6_box, interp=cv2.INTER_LINEAR)

    _WPL = {
        "bg_hills": bg_hills,
        "dp_hills": dp_hills,
        "river_mask": detect_river_mask(bg_hills),
        "bg03": bg03,
        "dp03": dp03,
        "bg_pov": crop_1080p(bg03, (0.10, 0.14, 0.92, 0.92)),
        "dp_pov": crop_1080p(dp03, (0.10, 0.14, 0.92, 0.92), interp=cv2.INTER_LINEAR),
        "bg_s3": crop_1080p(bg03, (0.20, 0.16, 0.96, 0.96)),
        "dp_s3": crop_1080p(dp03, (0.20, 0.16, 0.96, 0.96), interp=cv2.INTER_LINEAR),
        "bg_s4_bokeh": make_soft_bokeh_plate(bg03, (0.14, 0.16, 0.86, 0.86), blur_sigma=13.5, warm_glow=(0.09, 0.06, 0.02)),
        "bg_s5": crop_1080p(bg08, (0.06, 0.20, 0.82, 0.94)),
        "dp_s5": crop_1080p(dp08, (0.06, 0.20, 0.82, 0.94), interp=cv2.INTER_LINEAR),
        "bg_p6": bg_p6,
        "dp_p6": dp_p6,
        "bg_s9_bokeh": make_soft_bokeh_plate(bg08, (0.16, 0.22, 0.84, 0.88), blur_sigma=14.0, warm_glow=(0.10, 0.06, 0.02)),
        "bg08": bg08,
        "dp08": dp08,
        "dp_flat": np.full((H, W), 0.25, dtype=np.float32),
        # Real extracted painted red poppies for POV corridor & genuine Z-occlusion!
        "poppy_a": extract_red_poppy_sprite_v9(bg08, (0.26, 0.54, 0.55, 0.98), dof_blur=0.8),
        "poppy_b": extract_red_poppy_sprite_v9(bg03, (0.00, 0.72, 0.24, 1.00), dof_blur=1.6),
        "poppy_c": extract_red_poppy_sprite_v9(bg03, (0.76, 0.68, 1.00, 1.00), dof_blur=2.2),
        "poppy_bokeh_r": extract_red_poppy_sprite_v9(bg03, (0.74, 0.68, 0.99, 0.99), dof_blur=8.5),
        "poppy_bokeh_l": extract_red_poppy_sprite_v9(bg03, (0.00, 0.74, 0.24, 0.99), dof_blur=7.5),
        "poppy_b9_edge": extract_red_poppy_sprite_v9(bg08, (0.72, 0.70, 0.98, 0.99), dof_blur=9.5),
    }


def _build_choreography(visemes: list[str], openness: list[float]) -> dict[str, Any]:
    dt = 1.0 / float(FPS)
    m_blink = micro_blink(N_FRAMES, fps=FPS, mean_interval_s=2.05, seed=9904)
    m_breath = micro_breath(N_FRAMES, fps=FPS, rate_hz=0.38, seed=9901)
    m_ant = micro_antennae(N_FRAMES, fps=FPS, wind_strength=0.34, seed=9905)
    m_head = micro_head_tilt(N_FRAMES, fps=FPS, amp=1.05, seed=9906)

    blink_vals = list(m_blink["values"])
    for fi in range(268, 290):  # Keep eyes bright & wide during oh_gasp!
        blink_vals[fi] = 0.0

    P6_LIP_XY = (852.0, 742.0)
    P6_STAMEN_XY = (946.0, 622.0)

    arcs = {
        0: HermiteArc([(0.00, 145.0, 560.0), (1.05, 580.0, 410.0), (2.25, 1180.0, 465.0), (3.20, 1740.0, 355.0)]),
        1: HermiteArc([(3.20, 960.0, 540.0), (5.30, 960.0, 540.0)]),  # POV shot — camera moves!
        2: HermiteArc([(5.30, 185.0, 565.0), (6.10, 660.0, 410.0), (6.85, 1080.0, 495.0), (7.50, 1420.0, 445.0)]),
        3: HermiteArc([(7.50, 925.0, 568.0), (8.95, 938.0, 550.0), (9.35, 930.0, 532.0), (10.00, 945.0, 548.0)]),
        4: HermiteArc([(10.00, 340.0, 225.0), (10.85, 625.0, 385.0), (11.65, 815.0, 520.0), (12.20, 895.0, 610.0)]),
        5: HermiteArc([(12.20, 842.0, 682.0), (12.42, P6_LIP_XY[0], P6_LIP_XY[1]), (14.30, P6_LIP_XY[0], P6_LIP_XY[1])]),
        6: HermiteArc([(14.30, P6_LIP_XY[0], P6_LIP_XY[1]), (16.60, P6_LIP_XY[0], P6_LIP_XY[1])]),
        7: HermiteArc([(16.60, P6_LIP_XY[0], P6_LIP_XY[1]), (17.90, P6_LIP_XY[0] + 18.0, P6_LIP_XY[1] - 3.0), (19.60, P6_LIP_XY[0] + 6.0, P6_LIP_XY[1])]),
        8: HermiteArc([(19.60, 935.0, 565.0), (20.80, 952.0, 548.0), (22.40, 944.0, 554.0), (23.40, 940.0, 558.0)]),
        9: HermiteArc([(23.40, 770.0, 610.0), (23.88, 770.0, 626.0), (24.75, 1110.0, 425.0), (25.60, 1590.0, 240.0), (26.35, 2090.0, 118.0), (26.80, 2220.0, 95.0)]),
    }

    petal_sp = PetalPhysicsSpring(omega=11.2, zeta=0.36, rest_weight_dip_px=14.2, contact_threshold_px=45.0)
    chain = SecondaryChainV9(initial_fill=0.15)
    wing_drv = WingDriverV9()

    switch_times = [2.15, 6.20, 10.75, 12.82, 24.70]
    frames_plan: list[dict[str, Any]] = []
    trajs: list[list[tuple[float, float]]] = [[] for _ in range(len(SHOTS))]
    landing_dips: list[float] = []

    for fi in range(N_FRAMES):
        t = fi / float(FPS)
        si = next((i for i, s in enumerate(SHOTS) if s["f0"] <= fi < s["f1"]), len(SHOTS) - 1)
        sh = SHOTS[si]
        u = clamp((t - sh["t0"]) / max(1e-4, sh["t1"] - sh["t0"]), 0.0, 1.0)
        ue = smootherstep(u)

        wx, wy, vx, vy, ax, ay = arcs[si].eval(t)
        trajs[si].append((wx, wy))
        sy_vel, bend_x = velocity_squash_stretch(vx, vy, ax, ay)
        sm_sq, sm_bx = pose_switch_smear(t, switch_times)

        pose_key = "three_quarter_r"
        scale_px = 380.0
        anchor = "center"
        eyelid_state = "open"
        blink_v = blink_vals[fi]
        gx, gy = 0.0, 0.0
        head_tilt = m_head["head_tilt_deg"][fi] * 0.6
        head_nod = m_head["head_nod_deg"][fi] * 0.6
        ant_l = m_ant["ant_l_deg"][fi]
        ant_r = m_ant["ant_r_deg"][fi]
        target_tilt = clamp(0.032 * vx + 0.006 * ax, -18.0, 18.0)
        torso_lean = 0.0
        squash_y = sy_vel + sm_sq
        bend_x += sm_bx
        arm_r_deg = 0.0
        arm_r_ext = 0.0
        leg_ext = 0.0
        wing_mode = "flutter"
        dip_px = 0.0
        sway_px = 0.0
        shadow_dict = {"strength": 0.0, "rx": 74.0, "ry": 17.0}
        pollen_arc_u = -1.0
        downwash_u = -1.0
        downwash_xy = (wx, wy + 70.0)
        fill_delta = 0.0

        # S01: Fast launch -> true Miyazaki soaring glide!
        if si == 0:
            pose_key = "profile_r" if t < 2.15 else "three_quarter_r"
            scale_px = 232.0 * (1.0 - 0.14 * ue)
            wing_mode = "fast" if t < 1.15 else ("glide" if t < 2.45 else "flutter")
            target_tilt = clamp(vy * 0.034 + vx * 0.012, -14.0, 14.0)
            if t >= 2.05:
                gx, gy = compute_gaze_toward_target((wx, wy), (1850.0, 740.0))
                head_nod += -5.0 * smoothstep(2.05, 2.95, t)

        # S02: POV dive (Lili invisible — viewer IS Lili!)
        elif si == 1:
            wing_mode = "glide"

        # S03: Slalom occlusion + flaring air-brake!
        elif si == 2:
            brake_u = smoothstep(6.05, 7.35, t)
            pose_key = "profile_r" if t < 6.20 else "three_quarter_r"
            scale_px = 285.0 + 38.0 * ue
            wing_mode = "fast" if brake_u < 0.25 else "brake"
            target_tilt = -6.0 * (1.0 - brake_u) + 15.5 * brake_u
            torso_lean = -7.5 * brake_u
            gx, gy = 0.62, 0.30 * brake_u
            head_nod += 4.5 * brake_u
            if 6.15 <= t <= 7.25:
                downwash_u = (t - 6.15) / 1.10
                downwash_xy = (wx - 20.0, wy + 75.0)

        # S04: Held breath silence -> staggered discovery -> oh_gasp!
        elif si == 3:
            pose_key = "three_quarter_r"
            scale_px = 565.0 + 24.0 * ue
            wing_mode = "gentle"
            inh_sq, inh_nod = pre_speech_inhale(t, OH_GASP_T, lead_s=0.26)
            squash_y += inh_sq
            head_nod += inh_nod
            g_u = smoothstep(7.58, 7.82, t)
            a_u = smoothstep(7.68, 7.98, t)
            h_u = smoothstep(7.78, 8.15, t)
            b_u = smoothstep(7.92, 8.38, t)
            if t < 9.02:
                gx = 0.45 * g_u + 0.14 * math.sin(t * 1.5)
                gy = -0.32 * g_u
                ant_l += -6.0 * a_u
                ant_r += 16.0 * a_u
                head_tilt += 9.0 * h_u
                torso_lean = 6.5 * b_u
                eyelid_state = "open"
            else:
                gx, gy = 0.30, -0.58
                head_tilt += -6.0
                head_nod += -8.0
                ant_l += 16.0
                ant_r += 19.0
                eyelid_state = "wide"
                target_tilt = -3.0

        # S05: Low-angle approach flare + pre-touchdown downwash!
        elif si == 4:
            prep_u = smoothstep(10.55, 11.45, t)
            pose_key = "three_quarter_r" if t < 10.75 else "landing_prep"
            scale_px = 235.0 + 92.0 * ue
            wing_mode = "brake"
            leg_ext = 1.0 * prep_u
            target_tilt = clamp(vy * 0.022 + 8.5 * prep_u, -10.0, 14.0)
            gx, gy = 0.45, 0.72 * prep_u
            head_nod += 8.5 * prep_u
            if t >= 11.30:
                downwash_u = (t - 11.30) / 0.90
                downwash_xy = (860.0, 745.0)

        # S06: Match-on-action touchdown, crouch absorb, ~22px petal dip & pollen burst!
        elif si == 5:
            anchor = "foot"
            scale_px = 320.0
            if t < 12.42:
                pose_key = "landing_prep"
                ua = (t - 12.20) / 0.22
                leg_ext = 1.0 * (1.0 - ua)
                wing_mode = "brake"
                dist_p = max(0.0, 38.0 * (1.0 - ua))
            else:
                ut = (t - 12.42) / 1.88
                pose_key = "landing_prep" if t < 12.82 else "three_quarter_r"
                wing_mode = "gentle" if ut < 0.22 else "rest"
                # Real volume-preserving crouch absorption & joyful rebound!
                squash_y = 1.0 - 0.165 * math.exp(-ut * 5.2) * math.sin(ut * math.pi * 2.8)
                dist_p = 0.0
                if t <= 13.45:
                    downwash_u = (t - 12.42) / 1.03
                    downwash_xy = (P6_LIP_XY[0], P6_LIP_XY[1] + 6.0)
            p_res = petal_sp.step(dist_p, vy if t < 12.45 else 0.0, vx, weight_factor=1.32, dt=dt)
            dip_px = float(p_res["dip_px"])
            sway_px = float(p_res["sway_px"])
            landing_dips.append(dip_px)
            shadow_dict = compute_contact_shadow(vy, dist_p, max_dist_px=180.0)
            eyelid_state = "closed_happy" if t >= 12.70 else "open"
            gx, gy = 0.35, 0.35

        # S07: Tight macro springy balance & curiosity!
        elif si == 6:
            anchor = "foot"
            pose_key = "three_quarter_r"
            scale_px = 326.0
            wing_mode = "rest"
            hop = math.exp(-((t - 14.90) / 0.22) ** 2)
            p_res = petal_sp.step(0.0, 140.0 if 14.78 <= t <= 14.92 else 0.0, 12.0 * math.sin(t * 4.2), weight_factor=1.18 + 0.45 * hop, dt=dt)
            dip_px, sway_px = float(p_res["dip_px"]), float(p_res["sway_px"])
            landing_dips.append(dip_px)
            shadow_dict = compute_contact_shadow(0.0, 0.0, max_dist_px=180.0)
            squash_y = 1.0 - 0.095 * hop
            gx, gy = 0.42, 0.72
            head_nod += 10.5 * math.sin(u * math.pi)
            eyelid_state = "open" if t < 15.85 else "closed_happy"

        # S08: Active 3-beat pollen scoop (forage_reach + basket 0.15->0.90)
        elif si == 7:
            anchor = "foot"
            pose_key = "forage_reach"
            scale_px = 322.0
            wing_mode = "rest"
            p_res = petal_sp.step(0.0, 0.0, vx, weight_factor=1.08 + 0.12 * math.sin(u * math.tau * 1.5), dt=dt)
            dip_px, sway_px = float(p_res["dip_px"]), float(p_res["sway_px"])
            shadow_dict = compute_contact_shadow(0.0, 0.0, max_dist_px=180.0)
            scoop = math.sin(clamp((u - 0.08) / 0.84, 0.0, 1.0) * math.pi * 3.0)
            torso_lean = 10.5 * math.sin(min(1.0, u * 1.45) * math.pi * 0.5)
            arm_r_deg = -18.0 + 18.0 * scoop
            arm_r_ext = 0.65 + 0.32 * max(0.0, scoop)
            head_nod += 10.0 * math.sin(u * math.pi * 1.2)
            gx, gy = 0.72, 0.40
            eyelid_state = "closed_happy" if u > 0.72 else "open"
            pollen_arc_u = (u - 0.10) / 0.80 if 0.10 <= u <= 0.90 else -1.0
            if 0.12 <= u <= 0.88:
                fill_delta = (0.90 - 0.15) / float((0.88 - 0.12) * (sh["f1"] - sh["f0"]))

        # S09: Emotional 85mm bokeh CU + original French dialogue!
        elif si == 8:
            pose_key = "three_quarter_r"
            scale_px = 585.0 + 22.0 * ue
            wing_mode = "gentle"
            inh_sq, inh_nod = pre_speech_inhale(t, LILI_WONDER_T, lead_s=0.28)
            squash_y += inh_sq
            head_nod += inh_nod
            op_now = openness[fi]
            if t < 19.95:
                gx, gy = 0.25, 0.62
                head_nod += 7.0
                eyelid_state = "wide"
            elif t < 22.85:
                gx = 0.24 + 0.14 * math.sin(t * 2.1)
                gy = -0.30
                head_tilt += -6.5 + 3.0 * math.sin(t * 3.0) * max(0.2, op_now)
                head_nod += -5.5 * max(0.3, op_now)
                eyelid_state = "closed_happy" if op_now < 0.22 else "wide"
                ant_l += 11.0 * max(0.3, op_now)
                ant_r += 14.0 * max(0.3, op_now)
            else:
                gx, gy = 0.35, -0.25
                head_tilt += -5.5
                eyelid_state = "closed_happy"
                squash_y += 0.02 * math.sin((t - 22.8) * 3.2)

        # S10: Deep anticipation crouch -> wing clap burst -> petal rebound -> soaring arc!
        else:
            pose_key = "three_quarter_r" if t < 24.70 else "profile_r"
            crouch = math.exp(-((t - 23.72) / 0.14) ** 2)
            push = math.exp(-((t - 24.02) / 0.12) ** 2)
            fly_u = smoothstep(23.90, 26.20, t)
            scale_px = max(76.0, 224.0 * (1.0 - 0.62 * fly_u))
            squash_y = 1.0 - 0.17 * crouch + 0.12 * push
            wing_mode = "rest" if t < 23.72 else ("clap" if t < 24.45 else ("fast" if t < 25.35 else "glide"))
            target_tilt = 8.0 * crouch + clamp(vy * 0.028, -15.0, 12.0) * smoothstep(23.90, 24.40, t)
            gx, gy = 0.68, -0.35 * smoothstep(23.85, 24.60, t)
            eyelid_state = "closed_happy" if t < 24.20 else "open"
            dist_up = 0.0 if t < 23.90 else (t - 23.90) * 320.0
            p_res = petal_sp.step(dist_up, 0.0, 0.0, weight_factor=1.0, dt=dt)
            dip_px, sway_px = float(p_res["dip_px"]), float(p_res["sway_px"])
            shadow_dict = compute_contact_shadow(vy, dist_up, max_dist_px=180.0)
            if 23.86 <= t <= 24.90:
                downwash_u = (t - 23.86) / 1.04
                downwash_xy = (770.0, 628.0)

        sec = chain.step(
            dt=dt, t=t, vx=vx, vy=vy, ax=ax, ay=ay,
            target_body_tilt=target_tilt, torso_lean=torso_lean,
            base_ant_l=ant_l, base_ant_r=ant_r, fill_delta=fill_delta, wind_x=20.0,
        )
        if si >= 8:
            chain.basket.pollen_fill = 0.90
            sec["pollen_fill"] = 0.90

        w_up, w_lo, w_cam, w_blur = wing_drv.step(wing_mode, dt, t)

        pose_dict = {
            "pose_key": pose_key,
            "scale_px": float(scale_px),
            "facing": 1.0,
            "frame_idx": fi,
            "acting_step_frames": 2,
            "body_tilt_deg": sec["body_tilt_deg"],
            "torso_lean_deg": float(torso_lean),
            "squash_y": float(clamp(squash_y, 0.80, 1.16)),
            "breath": float(m_breath[fi]),
            "torso_bend_x": float(bend_x),
            "head_tilt_deg": float(head_tilt),
            "head_nod_deg": float(head_nod),
            "gaze_x": float(clamp(gx, -1.0, 1.0)),
            "gaze_y": float(clamp(gy, -1.0, 1.0)),
            "blink_amt": float(clamp(blink_v, 0.0, 1.0)),
            "eyelid_state": eyelid_state,
            "mouth_viseme": visemes[fi],
            "ant_l_deg": sec["ant_l_deg"],
            "ant_r_deg": sec["ant_r_deg"],
            "wing_up_deg": w_up,
            "wing_lo_deg": w_lo,
            "wing_blur": w_blur,
            "wing_camber": w_cam,
            "arm_r_deg": float(arm_r_deg),
            "arm_r_extend": float(arm_r_ext),
            "leg_l_extend": float(leg_ext),
            "leg_r_extend": float(leg_ext),
            "hat_bounce_dy": sec["hat_bounce_dy"],
            "hat_tilt_deg": sec["hat_tilt_deg"],
            "hat_flower_sway_deg": sec["hat_flower_sway_deg"],
            "backpack_bounce_dy": sec["backpack_bounce_dy"],
            "backpack_tilt_deg": sec["backpack_tilt_deg"],
            "basket_attached": True,
            "basket_tilt_deg": sec["basket_tilt_deg"],
            "basket_dy": sec["basket_dy"],
            "pollen_fill": sec["pollen_fill"],
        }

        frames_plan.append({
            "fi": fi, "t": t, "si": si, "u": u, "ue": ue,
            "wx": float(wx), "wy": float(wy), "anchor": anchor,
            "dip_px": dip_px, "sway_px": sway_px, "shadow": shadow_dict,
            "pollen_arc_u": pollen_arc_u, "downwash_u": downwash_u, "downwash_xy": downwash_xy,
            "pose": pose_dict,
        })

    per_shot_jerk = [round(compute_max_jerk(tr), 5) for tr in trajs]
    return {
        "frames": frames_plan,
        "per_shot_jerk": per_shot_jerk,
        "max_jerk": max(per_shot_jerk),
        "peak_petal_dip_px": round(max(landing_dips) if landing_dips else 0.0, 4),
        "blink_interval_std_s": m_blink["blink_interval_std_s"],
    }


def _render_shot_worker(task: dict[str, Any]) -> dict[str, Any]:
    global _WRIG, _WPL
    if _WRIG is None or _WPL is None:
        _init_worker()
    rig, pl = _WRIG, _WPL
    si = int(task["si"])
    sh = SHOTS[si]
    plan_slice = task["frames"]
    out_mkv = Path(task["cache_mkv"])
    out_mkv.parent.mkdir(parents=True, exist_ok=True)
    tmp_mkv = out_mkv.with_suffix(".tmp.mkv")

    clouds_day = [
        SoftCloud(260.0, 130.0, 390.0, 84.0, 18.0, 0.14),
        SoftCloud(1020.0, 112.0, 430.0, 92.0, 13.0, 0.12),
        SoftCloud(1600.0, 152.0, 330.0, 74.0, 21.0, 0.13),
    ]
    clouds_gold = [
        SoftCloud(240.0, 132.0, 400.0, 88.0, 15.0, 0.16, tint=(1.0, 0.92, 0.78)),
        SoftCloud(1080.0, 115.0, 430.0, 94.0, 12.0, 0.14, tint=(1.0, 0.89, 0.74)),
    ]
    swallows = [(310.0, 165.0, 36.0, 0.82, 0.2), (372.0, 190.0, 31.0, 0.68, 1.5), (1440.0, 145.0, 28.0, 0.60, 2.7)]
    P6_LIP_XY = (852.0, 742.0)
    P6_STAMEN_XY = (946.0, 622.0)

    proc = subprocess.Popen(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
            "-c:v", "ffv1", "-level", "3", "-threads", "1",
            str(tmp_mkv),
        ],
        stdin=subprocess.PIPE,
    )

    basket_areas: list[int] = []
    t0 = time.perf_counter()
    try:
        for item in plan_slice:
            fi = int(item["fi"])
            t = float(item["t"])
            u = float(item["u"])
            ue = float(item["ue"])
            wx, wy = float(item["wx"]), float(item["wy"])
            dip_px, sway_px = float(item["dip_px"]), float(item["sway_px"])
            shd = item["shadow"]
            pose = LiliPoseV8(**item["pose"])

            if si == 0:
                cam_x = -62.0 + ue * 130.0
                frame = render_multiplane_camera_v9(
                    pl["bg_hills"], pl["dp_hills"], t,
                    cam_x=cam_x, cam_y=12.0 - 20.0 * ue, zoom=1.08 + 0.05 * ue,
                    wind_amp_px=3.6, sky_cutoff_y=0.38, parallax_strength=1.45,
                )
                draw_soft_clouds(frame, t, clouds_day, pan_x=cam_x * 0.5)
                add_water_glints(frame, pl["river_mask"], t)
                draw_swallows(frame, t, swallows)
                add_atmospheric_depth_veil_v9(frame, pl["dp_hills"], (0.98, 0.94, 0.82), 0.14)
                rig.composite_onto(frame, pose, wx, wy, env_light=LIGHT_MORNING_HILLS)
                add_directional_sun_haze_v9(frame, (0.80, 0.14), (1.0, 0.94, 0.78), 0.08)
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=14, seed=101, wind_vx=34.0)
                frame = apply_cinema_grade(frame, fi, mood="morning_hills")

            elif si == 1:
                # Dynamic POV dive directly between towering painted poppies!
                frame = render_pov_poppy_dive_v9(
                    pl["bg_pov"], pl["dp_pov"],
                    [pl["poppy_a"], pl["poppy_b"], pl["poppy_c"]],
                    t, u, hero_target_xy_norm=(0.50, 0.56),
                )
                frame = apply_cinema_grade(frame, fi, mood="poppy_day")

            elif si == 2:
                cam_x = -76.0 + ue * 158.0
                frame = render_multiplane_camera_v9(
                    pl["bg_s3"], pl["dp_s3"], t,
                    cam_x=cam_x, cam_y=8.0 - 12.0 * ue, zoom=1.09 + 0.05 * ue,
                    wind_amp_px=5.2, sky_cutoff_y=0.34, parallax_strength=1.55,
                )
                draw_soft_clouds(frame, t, clouds_day, pan_x=cam_x * 0.5)
                veg = [
                    VegetationLayer(rgba=pl["poppy_c"], cx=1320.0 - cam_x * 0.65, cy=835.0, target_w=360.0, z_depth=0.58, sway_amp_deg=2.8, phase=0.2),
                    VegetationLayer(rgba=pl["poppy_a"], cx=1290.0 - ue * 540.0, cy=835.0, target_w=430.0, z_depth=1.58, sway_amp_deg=3.0, phase=1.1),
                    VegetationLayer(rgba=pl["poppy_b"], cx=240.0 - ue * 240.0, cy=H - 25.0, target_w=410.0, z_depth=1.82, sway_amp_deg=2.8, phase=2.0),
                ]
                composite_with_vegetation_occlusion(frame, rig, pose, (wx, wy), lili_z=1.10, vegetation=veg, t=t, env_light=LIGHT_POPPY_DAY)
                draw_downwash_burst_v9(frame, item["downwash_xy"], float(item["downwash_u"]), t, seed=309, n_particles=18)
                add_directional_sun_haze_v9(frame, (0.20, 0.14), (1.0, 0.92, 0.72), 0.07)
                draw_subtle_petals_and_pollen(frame, t, kind="petals", count=16, seed=303, wind_vx=48.0)
                frame = apply_cinema_grade(frame, fi, mood="poppy_day")

            elif si == 3:
                cam_x = (ue - 0.5) * 32.0
                frame = render_multiplane_camera_v9(
                    pl["bg_s4_bokeh"], pl["dp_flat"], t,
                    cam_x=cam_x, zoom=1.03 + 0.05 * ue, wind_amp_px=1.6, sky_cutoff_y=0.05, breath_amp=0.6,
                )
                veg = [
                    VegetationLayer(rgba=pl["poppy_bokeh_r"], cx=W - 165.0 - cam_x * 1.4, cy=H - 85.0, target_w=500.0, z_depth=1.65, sway_amp_deg=2.2, phase=0.6),
                    VegetationLayer(rgba=pl["poppy_bokeh_l"], cx=150.0 - cam_x * 1.3, cy=H - 60.0, target_w=440.0, z_depth=1.55, sway_amp_deg=2.0, phase=1.8),
                ]
                composite_with_vegetation_occlusion(frame, rig, pose, (wx, wy), lili_z=1.0, vegetation=veg, t=t, env_light=LIGHT_POPPY_CLOSEUP)
                add_directional_sun_haze_v9(frame, (0.14, 0.12), (1.0, 0.90, 0.68), 0.085)
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=11, seed=404, wind_vx=20.0)
                frame = apply_cinema_grade(frame, fi, mood="poppy_day")

            elif si == 4:
                cam_x = -28.0 + ue * 54.0
                frame = render_multiplane_camera_v9(
                    pl["bg_s5"], pl["dp_s5"], t,
                    cam_x=cam_x, cam_y=-18.0 + 34.0 * ue, zoom=1.07 + 0.06 * ue,
                    wind_amp_px=2.8, sky_cutoff_y=0.16, parallax_strength=1.50,
                )
                rig.composite_onto(frame, pose, wx, wy, env_light=LIGHT_POPPY_DAY)
                draw_downwash_burst_v9(frame, item["downwash_xy"], float(item["downwash_u"]), t, seed=511, n_particles=22)
                add_directional_sun_haze_v9(frame, (0.16, 0.12), (1.0, 0.90, 0.68), 0.07)
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=11, seed=505, wind_vx=26.0)
                frame = apply_cinema_grade(frame, fi, mood="poppy_day")

            elif si in (5, 6, 7):
                if si == 5:
                    cam_x, cam_y, zoom_cur = -18.0 + ue * 22.0, -8.0 + ue * 10.0, 1.05 + 0.04 * ue
                elif si == 6:
                    cam_x, cam_y, zoom_cur = 78.0 + 18.0 * math.sin(u * math.pi), -106.0, 1.25 + 0.05 * math.sin(u * math.pi)
                else:
                    cam_x, cam_y, zoom_cur = -4.0 + ue * 22.0, -14.0, 1.07 + 0.04 * ue

                dp_p6 = pl["dp_p6"]
                base_p6 = render_multiplane_camera_v9(
                    pl["bg_p6"], dp_p6, t,
                    cam_x=cam_x, cam_y=cam_y, zoom=zoom_cur, wind_amp_px=2.2, sky_cutoff_y=0.05, breath_amp=0.4,
                )
                d_lip = float(dp_p6[min(H - 1, int(P6_LIP_XY[1])), min(W - 1, int(P6_LIP_XY[0]))])
                d_st = float(dp_p6[min(H - 1, int(P6_STAMEN_XY[1])), min(W - 1, int(P6_STAMEN_XY[0]))])
                p_mult_x = 0.10 + 1.35 * (d_lip ** 1.35)
                p_mult_y = 0.14 + 1.35 * 0.65 * d_lip
                lip_x = (P6_LIP_XY[0] - W * 0.5) * zoom_cur + W * 0.5 + cam_x * p_mult_x
                lip_y = (P6_LIP_XY[1] - H * 0.5) * zoom_cur + H * 0.5 + cam_y * p_mult_y + dip_px
                st_x = (P6_STAMEN_XY[0] - W * 0.5) * zoom_cur + W * 0.5 + cam_x * (0.10 + 1.35 * (d_st ** 1.35))
                st_y = (P6_STAMEN_XY[1] - H * 0.5) * zoom_cur + H * 0.5 + cam_y * (0.14 + 1.35 * 0.65 * d_st) + dip_px * 0.55

                frame = apply_hero_petal_bend_v9(base_p6, (lip_x, lip_y - dip_px + 8.0), dip_px=dip_px, sway_px=sway_px, radius_x=250.0, radius_y=135.0)
                draw_x = (wx - W * 0.5) * zoom_cur + W * 0.5 + cam_x * p_mult_x
                draw_y = (wy - H * 0.5) * zoom_cur + H * 0.5 + cam_y * p_mult_y + dip_px
                pose.scale_px = float(pose.scale_px * zoom_cur)
                telem = rig.composite_onto(
                    frame, pose, draw_x, draw_y, anchor="foot",
                    contact_shadow_strength=float(shd["strength"]),
                    contact_shadow_rx=float(shd["rx"] * zoom_cur),
                    contact_shadow_ry=float(shd["ry"] * zoom_cur),
                    env_light=LIGHT_POPPY_CLOSEUP,
                )
                basket_areas.append(int(telem.get("basket_alpha_area", 0)))
                if si == 5:
                    draw_downwash_burst_v9(frame, (draw_x, draw_y), float(item["downwash_u"]), t, seed=612, n_particles=26)
                if si == 7 and item["pollen_arc_u"] >= 0.0:
                    draw_curved_pollen_stream_v9(frame, (st_x, st_y), (draw_x + 48.0 * zoom_cur, draw_y - 68.0 * zoom_cur), float(item["pollen_arc_u"]), t, n_grains=22)

                add_directional_sun_haze_v9(frame, (0.14, 0.10), (1.0, 0.90, 0.64), 0.07)
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=12, seed=606 + si, wind_vx=22.0)
                frame = apply_cinema_grade(frame, fi, mood="poppy_day")

            elif si == 8:
                cam_x = -16.0 + ue * 36.0
                frame = render_multiplane_camera_v9(
                    pl["bg_s9_bokeh"], pl["dp_flat"], t,
                    cam_x=cam_x, zoom=1.03 + 0.05 * ue, wind_amp_px=1.6, sky_cutoff_y=0.05, breath_amp=0.55,
                )
                veg = [
                    VegetationLayer(rgba=pl["poppy_b9_edge"], cx=W - 145.0 - cam_x * 1.3, cy=H - 85.0, target_w=460.0, z_depth=1.60, sway_amp_deg=2.0, phase=0.5),
                ]
                composite_with_vegetation_occlusion(frame, rig, pose, (wx, wy), lili_z=1.0, vegetation=veg, t=t, env_light=LIGHT_POPPY_CLOSEUP)
                add_directional_sun_haze_v9(frame, (0.14, 0.12), (1.0, 0.90, 0.66), 0.082)
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=11, seed=909, wind_vx=18.0)
                frame = apply_cinema_grade(frame, fi, mood="poppy_day")

            else:
                # Wide rainbow pull-back + elastic petal rebound + pollen launch burst!
                cam_x = 26.0 - ue * 52.0
                zoom_cur = 1.15 - 0.12 * ue
                frame = render_multiplane_camera_v9(
                    pl["bg08"], pl["dp08"], t,
                    cam_x=cam_x, cam_y=10.0 - ue * 18.0, zoom=zoom_cur,
                    wind_amp_px=4.0, sky_cutoff_y=0.38, parallax_strength=1.45,
                )
                draw_soft_clouds(frame, t, clouds_gold, pan_x=cam_x * 0.5)
                draw_swallows(frame, t, swallows)
                pop_xy = (0.42 * W + cam_x * 0.55, 0.78 * H)
                frame = apply_hero_petal_bend_v9(frame, pop_xy, dip_px=dip_px, sway_px=sway_px, radius_x=185.0, radius_y=92.0)
                draw_downwash_burst_v9(frame, item["downwash_xy"], float(item["downwash_u"]), t, seed=1012, n_particles=26)
                if wx < W + 160.0:
                    rig.composite_onto(
                        frame, pose, wx, wy + dip_px * (1.0 - smoothstep(23.90, 24.40, t)),
                        contact_shadow_strength=float(shd["strength"]),
                        contact_shadow_rx=float(shd["rx"]),
                        contact_shadow_ry=float(shd["ry"]),
                        env_light=LIGHT_GOLDEN_HOUR,
                    )
                add_directional_sun_haze_v9(frame, (0.72, 0.30), (1.0, 0.86, 0.58), 0.088)
                draw_subtle_petals_and_pollen(frame, t, kind="petals", count=14, seed=1010, wind_vx=36.0)
                frame = apply_cinema_grade(frame, fi, mood="golden_hour")

            proc.stdin.write(np.clip(frame * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8).tobytes())

        proc.stdin.close()
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"FFV1 encode failed for {sh['id']} rc={rc}")
        os.replace(tmp_mkv, out_mkv)
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)
        if tmp_mkv.exists():
            try:
                tmp_mkv.unlink()
            except OSError:
                pass
    gc.collect()
    return {
        "si": si, "id": sh["id"], "n_frames": len(plan_slice),
        "elapsed_s": round(time.perf_counter() - t0, 2),
        "min_basket_alpha_area": min(basket_areas) if basket_areas else 0,
    }


def _save_strip(video_path: Path, out_jpg: Path) -> None:
    cap = cv2.VideoCapture(str(video_path))
    tw, th = 480, 270
    sheet = Image.new("RGB", (5 * tw + 24, 2 * (th + 34) + 52), (18, 16, 14))
    dr = ImageDraw.Draw(sheet)
    try:
        fh = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 22)
        fl = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 14)
    except OSError:
        fh = fl = ImageFont.load_default()
    dr.text((14, 10), "PILOTE COQUELICOTS V9 — 10 PLANS CINEMA (26.80 s / 804 f, POV + Glide + Downwash + Flexion 22px)", font=fh, fill=(255, 236, 184))
    offsets = [0.55, 0.45, 0.52, 0.65, 0.72, 0.25, 0.36, 0.55, 0.42, 0.28]
    for i, sh in enumerate(SHOTS):
        ts = sh["t0"] + offsets[i] * (sh["t1"] - sh["t0"])
        cap.set(cv2.CAP_PROP_POS_FRAMES, min(N_FRAMES - 1, int(round(ts * FPS))))
        ok, bgr = cap.read()
        if not ok:
            continue
        im = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)).resize((tw, th), Image.Resampling.LANCZOS)
        x = 8 + (i % 5) * (tw + 2)
        y = 48 + (i // 5) * (th + 34)
        sheet.paste(im, (x, y + 22))
        dr.text((x + 4, y + 2), f"{sh['id']} {sh['name']} [{ts:.1f}s]", font=fl, fill=(240, 224, 190))
    cap.release()
    sheet.save(out_jpg, quality=92)


def _save_landing_slowmo_strip(video_path: Path, out_jpg: Path) -> None:
    cap = cv2.VideoCapture(str(video_path))
    # Frames across approach -> touchdown -> crouch -> rebound (11.8s -> 13.6s)
    f_indices = [int(round(t * FPS)) for t in np.linspace(11.80, 13.50, 12)]
    tw, th = 480, 270
    sheet = Image.new("RGB", (4 * tw + 20, 3 * (th + 28) + 48), (16, 16, 18))
    dr = ImageDraw.Draw(sheet)
    try:
        fh = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 20)
        fl = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 13)
    except OSError:
        fh = fl = ImageFont.load_default()
    dr.text((14, 10), "DECOMPOSITION ATTERRISSAGE V9 — Approche -> Flare -> Impact -> Crouch -> Rebond Petale (11.8s–13.5s)", font=fh, fill=(255, 220, 145))
    for i, fi in enumerate(f_indices):
        cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
        ok, bgr = cap.read()
        if not ok:
            continue
        im = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)).resize((tw, th), Image.Resampling.LANCZOS)
        x = 8 + (i % 4) * (tw + 2)
        y = 44 + (i // 4) * (th + 28)
        sheet.paste(im, (x, y + 18))
        dr.text((x + 4, y + 1), f"f={fi}  t={fi/FPS:.2f}s", font=fl, fill=(230, 230, 230))
    cap.release()
    sheet.save(out_jpg, quality=92)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    MASTERS_DIR.mkdir(parents=True, exist_ok=True)

    print("[V9 POPPY] Building audio mix & French spectral visemes...")
    audio = _build_audio_and_visemes()
    print(f"  Audio: lag={audio['lip_sync_lag_frames']}f corr={audio['lip_sync_corr']} sil_closed={audio['silent_mouth_closed_ratio']}")

    print("[V9 POPPY] Building 804-frame Miyazaki choreography...")
    choreo = _build_choreography(audio["visemes"], audio["openness"])
    print(f"  Choreo: max_jerk={choreo['max_jerk']} peak_petal_dip={choreo['peak_petal_dip_px']}px blink_std={choreo['blink_interval_std_s']}s")

    tasks = []
    for si, sh in enumerate(SHOTS):
        tasks.append({
            "si": si,
            "frames": choreo["frames"][sh["f0"]:sh["f1"]],
            "cache_mkv": str(CACHE_DIR / f"{sh['id']}.mkv"),
        })

    print("[V9 POPPY] Rendering 10 shots with 5 CPU workers...")
    t0 = time.perf_counter()
    results = []
    with ProcessPoolExecutor(max_workers=5, initializer=_init_worker) as ex:
        futs = [ex.submit(_render_shot_worker, task) for task in tasks]
        for fut in as_completed(futs):
            r = fut.result()
            results.append(r)
            print(f"  [DONE] {r['id']} ({r['n_frames']}f) in {r['elapsed_s']}s  min_basket={r['min_basket_alpha_area']}")

    results.sort(key=lambda x: x["si"])
    concat_txt = TMP_DIR / "concat.txt"
    concat_txt.write_text("\n".join(f"file '{(CACHE_DIR / (s['id'] + '.mkv')).as_posix()}'" for s in SHOTS), encoding="utf-8")

    # Silent video
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-an", "-movflags", "+faststart", str(OUT_SILENT_MP4),
    ], check=True)

    # Audio master
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", str(OUT_SILENT_MP4), "-i", str(audio["master_wav"]),
        "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-metadata:s:a:0", "language=fra", "-shortest", "-movflags", "+faststart", str(OUT_AUDIO_MP4),
    ], check=True)

    _save_strip(OUT_AUDIO_MP4, OUT_DIR / "pilot_poppy_v9_beats_strip.jpg")
    _save_landing_slowmo_strip(OUT_AUDIO_MP4, OUT_DIR / "slowmo_landing_v9_strip.jpg")

    telem = {
        "pilot": "poppy_v9",
        "duration_s": DUR_S,
        "frames": N_FRAMES,
        "fps": FPS,
        "render_elapsed_s": round(time.perf_counter() - t0, 2),
        "max_jerk_px_f3": choreo["max_jerk"],
        "per_shot_jerk": choreo["per_shot_jerk"],
        "peak_petal_dip_px": choreo["peak_petal_dip_px"],
        "blink_interval_std_s": choreo["blink_interval_std_s"],
        "lip_sync_lag_frames": audio["lip_sync_lag_frames"],
        "lip_sync_corr": audio["lip_sync_corr"],
        "silent_mouth_closed_ratio": audio["silent_mouth_closed_ratio"],
        "loudness": audio["loudness"],
        "shots": results,
    }
    (OUT_DIR / "pilot_poppy_v9_telemetry.json").write_text(json.dumps(telem, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[V9 POPPY COMPLETE] {OUT_AUDIO_MP4.name} in {telem['render_elapsed_s']}s")


if __name__ == "__main__":
    main()
