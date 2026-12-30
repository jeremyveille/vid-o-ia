"""
render_pilot_tired_flower_v9.py — Tired Flower by the Water Cinema Pilot V9
(24.20 s, 726 frames @ 30/1 FPS CFR) for L'Abeille Voyageuse.

Reconstructs the dead 22-second static hover of V8 (sc_13, around 4:56) into an
intimate, emotionally moving 8-shot Miyazaki-inspired quiet acting sequence:
  - S01 (0.00– 3.30s): Contemplative riverside drift (water shimmer, reeds parallax, narratrice)
  - S02 (3.30– 5.90s): Descent & tender hover facing the drooping pink flower (reeds foreground!)
  - S03 (5.90– 8.60s): Close-up on the drooping pink flower sighing weakly (tts_s13_fleur_fatiguee begins)
  - S04 (8.60–11.20s): Miyazaki LISTENING reaction CU on Lili (compassion, drooped antennae, quiet blink)
  - S05 (11.20–15.70s): Gentle resolve & reassuring French dialogue (tts_s13_lili_aide, pre-speech inhale)
  - S06 (15.70–18.80s): Curved golden pollen pour + ORGANIC stem-lift awakening (NO pop crossfade!)
  - S07 (18.80–21.60s): Radiant bloom close-up & thank you (tts_s13_fleur_merci, beaming Lili)
  - S08 (21.60–24.20s): Quiet poetic pull-back hold by sparkling river (golden motes, breeze & water)

Outputs:
  - abeille-voyageuse/production/masters/Pilote_Fleur_Fatiguee_V9_Audio_1080p30.mp4
  - abeille-voyageuse/production/masters/Pilote_Fleur_Fatiguee_V9_Silent_1080p30.mp4
  - abeille-voyageuse/production/v9/pilots/tired_flower/pilot_tired_flower_v9_telemetry.json
  - abeille-voyageuse/production/v9/pilots/tired_flower/pilot_tired_flower_v9_beats_strip.jpg
  - abeille-voyageuse/production/v9/pilots/tired_flower/slowmo_revival_v9_strip.jpg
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
OUT_DIR = HERE / "tired_flower"
CACHE_DIR = OUT_DIR / "_cache"
TMP_DIR = OUT_DIR / "_tmp"

for _p in (V9_DIR / "engine", PROD_DIR / "v8" / "rig", PROD_DIR / "v8" / "motion", PROD_DIR / "v7"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from lili_rig_v8 import (  # noqa: E402
    FPS,
    H,
    LIGHT_MORNING_HILLS,
    LIGHT_POPPY_CLOSEUP,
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
from physics_world_v8 import VegetationLayer, composite_with_vegetation_occlusion  # noqa: E402
from living_world_v7 import (  # noqa: E402
    SoftCloud,
    apply_cinema_grade,
    crop_1080p,
    draw_soft_clouds,
    draw_subtle_petals_and_pollen,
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
    synth_soft_chime_v7,
    synth_wing_flutter_v7,
    write_wav_pcm16,
)
from world_v9 import (  # noqa: E402
    add_directional_sun_haze_v9,
    add_riverside_water_shimmer_v9,
    animate_flower_revival_v9,
    detect_riverside_water_mask_v9,
    draw_curved_pollen_stream_v9,
    extract_reed_grass_sprite_v9,
    render_multiplane_camera_v9,
    warp_drooping_flower_breath_v9,
)
from animator_v9 import (  # noqa: E402
    SecondaryChainV9,
    WingDriverV9,
    clamp,
    compute_gaze_toward_target,
    pre_speech_inhale,
)

MASTERS_DIR = PROD_DIR / "masters"
OUT_AUDIO_MP4 = MASTERS_DIR / "Pilote_Fleur_Fatiguee_V9_Audio_1080p30.mp4"
OUT_SILENT_MP4 = MASTERS_DIR / "Pilote_Fleur_Fatiguee_V9_Silent_1080p30.mp4"
PLATES_DIR = PROD_DIR / "scenes" / "new_plates"
VOICES_DIR = PROD_DIR / "audio_v6" / "voices"
BROOK_WAV = PROD_DIR / "scenes" / "film_v6" / "_sfx_cache" / "brook.wav"
BGM_SRC = AB_DIR / "assets" / "audio" / "bgm_meadow.mp3"

V_NARR = VOICES_DIR / "tts_s13_narratrice_1.wav"      # 4.883 s
V_TIRED = VOICES_DIR / "tts_s13_fleur_fatiguee.wav"   # 4.850 s
V_LILI = VOICES_DIR / "tts_s13_lili_aide.wav"         # 4.303 s
V_THANKS = VOICES_DIR / "tts_s13_fleur_merci.wav"     # 2.319 s

DUR_S = 24.20
N_FRAMES = int(round(DUR_S * FPS))  # 726 frames

T_NARR = 0.45    # 0.45–5.33 s
T_TIRED = 6.00   # 6.00–10.85 s (flower CU -> Lili listening reaction CU!)
T_LILI = 11.40   # 11.40–15.70 s
T_THANKS = 19.00 # 19.00–21.32 s

SHOTS = [
    {"id": "S01", "name": "Riviere contemplative (Entree)",  "size": "Wide Establishing Drift", "t0":  0.00, "t1":  3.30, "f0":   0, "f1":  99},
    {"id": "S02", "name": "Approche et observation douce",   "size": "Medium Two-Shot + Reeds", "t0":  3.30, "t1":  5.90, "f0":  99, "f1": 177},
    {"id": "S03", "name": "Fleur fanee au vent",             "size": "Close-Up Flower",         "t0":  5.90, "t1":  8.60, "f0": 177, "f1": 258},
    {"id": "S04", "name": "Ecoute et compassion (Lili CU)",  "size": "Listening Reaction CU",   "t0":  8.60, "t1": 11.20, "f0": 258, "f1": 336},
    {"id": "S05", "name": "Reassurance et dialogue FR",      "size": "Medium Close-Up",         "t0": 11.20, "t1": 15.70, "f0": 336, "f1": 471},
    {"id": "S06", "name": "Pollen d'or et reveil organique", "size": "Action CU + Stem Lift",   "t0": 15.70, "t1": 18.80, "f0": 471, "f1": 564},
    {"id": "S07", "name": "Fleur radieuse et merci",         "size": "Warm Bloom Two-Shot",     "t0": 18.80, "t1": 21.60, "f0": 564, "f1": 648},
    {"id": "S08", "name": "Silence poetique au bord de l'eau","size": "Wide Pull-Back Hold",    "t0": 21.60, "t1": 24.20, "f0": 648, "f1": 726},
]

_WRIG: LiliCinemaRigV8 | None = None
_WPL: dict[str, Any] | None = None


def _build_audio_and_visemes() -> dict[str, Any]:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    n_tot = int(round(DUR_S * SR_48K))

    vis_l, op_l = analyze_french_visemes(V_LILI, T_LILI, N_FRAMES, FPS, mode="speech")
    l_dur = get_audio_duration_s(V_LILI)
    l0, l1 = int(round(T_LILI * FPS)), int(round((T_LILI + l_dur) * FPS))
    visemes = ["closed"] * N_FRAMES
    openness = [0.0] * N_FRAMES
    for fi in range(N_FRAMES):
        if l0 <= fi <= l1 + 1 and op_l[fi] > 0.0:
            visemes[fi], openness[fi] = vis_l[fi], op_l[fi]

    vo_buf = np.zeros((n_tot, 2), dtype=np.float32)
    na, _ = read_audio_f32(V_NARR, SR_48K)
    ta, _ = read_audio_f32(V_TIRED, SR_48K)
    la, _ = read_audio_f32(V_LILI, SR_48K)
    ha, _ = read_audio_f32(V_THANKS, SR_48K)

    place_in_mix(vo_buf, pan_stereo(apply_fades(na, SR_48K, 0.03, 0.08), 0.0), T_NARR, gain=0.96)
    place_in_mix(vo_buf, pan_stereo(apply_fades(ta, SR_48K, 0.03, 0.08), -0.26), T_TIRED, gain=0.98)
    place_in_mix(vo_buf, pan_stereo(apply_fades(la, SR_48K, 0.02, 0.06), 0.22), T_LILI, gain=1.06)
    place_in_mix(vo_buf, pan_stereo(apply_fades(ha, SR_48K, 0.02, 0.06), -0.24), T_THANKS, gain=1.02)

    # Lip-sync lag check specifically against Lili's line window
    l_mono = np.zeros((n_tot,), dtype=np.float32)
    l_start_s = int(round(T_LILI * SR_48K))
    la_m = la.mean(axis=1) if la.ndim == 2 else la
    l_mono[l_start_s:min(n_tot, l_start_s + la_m.shape[0])] = la_m[:min(la_m.shape[0], n_tot - l_start_s)]
    hop = int(round(SR_48K / float(FPS)))
    rms_f = np.array([float(np.sqrt(np.mean(l_mono[i * hop:(i + 1) * hop] ** 2))) for i in range(N_FRAMES)], dtype=np.float32)
    op_arr = np.array(openness, dtype=np.float32)
    best_lag, best_corr = 0, -1e9
    for lag in range(-4, 5):
        r0 = rms_f[max(0, -lag):min(N_FRAMES, N_FRAMES - lag)]
        o0 = op_arr[max(0, lag):min(N_FRAMES, N_FRAMES + lag)]
        if r0.size > 10 and r0.std() > 1e-5 and o0.std() > 1e-5:
            c = float(np.corrcoef(r0, o0)[0, 1])
            if c > best_corr:
                best_corr, best_lag = c, lag
    sil_idx = [i for i in range(N_FRAMES) if not (l0 - 1 <= i <= l1 + 2)]
    sil_closed = sum(1 for i in sil_idx if visemes[i] == "closed") / max(1, len(sil_idx))

    # Ambient riverside soundscape: real brook murmur + reeds breeze + gentle wings + pollen chime!
    sfx_buf = np.zeros((n_tot, 2), dtype=np.float32)
    breeze = synth_meadow_breeze_v7(DUR_S, SR_48K, seed=1301)
    place_in_mix(sfx_buf, apply_fades(breeze, SR_48K, 0.5, 1.0), 0.0, gain=0.34)
    if BROOK_WAV.exists():
        bk, _ = read_audio_f32(BROOK_WAV, SR_48K)
        if bk.shape[0] < n_tot:
            bk = np.tile(bk, (int(math.ceil(n_tot / float(bk.shape[0]))), 1))
        place_in_mix(sfx_buf, apply_fades(bk[:n_tot], SR_48K, 0.6, 1.1), 0.0, gain=0.26)
    # Soft approach flutter
    w_in = synth_wing_flutter_v7(2.6, 126.0, 108.0, seed=1311)
    place_in_mix(sfx_buf, pan_stereo(w_in, np.linspace(0.65, 0.22, w_in.shape[0])), 1.40, gain=0.45)
    # Delicate hover murmur during care
    w_hv = synth_wing_flutter_v7(3.2, 114.0, 106.0, seed=1312)
    place_in_mix(sfx_buf, pan_stereo(w_hv, 0.24), 15.80, gain=0.28)
    # Magical golden pollen awakening shimmer (matches stem-lift wave!)
    place_in_mix(sfx_buf, pan_stereo(synth_soft_chime_v7(2.2, [(0.0, 783.99, 0.55), (0.35, 987.77, 0.42)]), -0.05), 16.55, gain=0.34)
    place_in_mix(sfx_buf, pan_stereo(synth_soft_chime_v7(2.0, [(0.0, 1046.50, 0.55), (0.32, 1318.51, 0.40)]), -0.18), 17.35, gain=0.28)

    bgm_raw, _ = read_audio_f32(BGM_SRC, SR_48K)
    if bgm_raw.shape[0] < n_tot:
        bgm_raw = np.tile(bgm_raw, (int(math.ceil(n_tot / float(bgm_raw.shape[0]))), 1))
    bgm_buf = apply_fades(bgm_raw[:n_tot].copy(), SR_48K, 0.70, 1.60)
    t_axis = np.arange(n_tot, dtype=np.float32) / float(SR_48K)
    env = np.full(n_tot, 0.18, dtype=np.float32)
    for s0, s1, tgt in ((T_NARR, T_NARR + 4.9, 0.10), (T_TIRED, T_TIRED + 4.9, 0.08), (T_LILI, T_LILI + 4.4, 0.09), (T_THANKS, T_THANKS + 2.4, 0.11)):
        m = np.clip((t_axis - (s0 - 0.35)) / 0.35, 0.0, 1.0) * np.clip(((s1 + 0.35) - t_axis) / 0.35, 0.0, 1.0)
        env = np.minimum(env, 0.18 - (0.18 - tgt) * m)
    bgm_buf *= env[:, None]

    mix = np.clip(vo_buf + sfx_buf + bgm_buf, -0.98, 0.98)
    raw_wav = TMP_DIR / "tired_v9_raw.wav"
    master_wav = TMP_DIR / "tired_v9_master_48k.wav"
    write_wav_pcm16(raw_wav, mix, SR_48K)
    loud = master_loudnorm_two_pass(raw_wav, master_wav, target_i=-16.0, target_tp=-1.5, target_lra=9.5)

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
    tired = load_rgb_1080p(PLATES_DIR / "bg_s15_fleur_rose_fatiguee.png")
    awake = load_rgb_1080p(PLATES_DIR / "bg_s15_fleur_rose_eveillee.png")
    # Smooth natural foreground->horizon depth map matching the riverside composition
    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :]
    dp = np.clip(0.08 + 0.72 * (yy ** 1.35) + 0.25 * (1.0 - xx) * (yy > 0.25), 0.0, 1.0)
    dp = cv2.GaussianBlur(dp, (0, 0), 18.0)

    _WPL = {
        "tired": tired,
        "awake": awake,
        "dp": dp,
        "dp_flat": np.full((H, W), 0.28, dtype=np.float32),
        "water_mask": detect_riverside_water_mask_v9(tired),
        "tired_cu": crop_1080p(tired, (0.04, 0.08, 0.72, 0.76)),
        "awake_cu": crop_1080p(awake, (0.04, 0.04, 0.74, 0.74)),
        "tired_bokeh": make_soft_bokeh_plate(tired, (0.28, 0.14, 0.96, 0.82), blur_sigma=13.0, warm_glow=(0.06, 0.05, 0.02)),
        "awake_bokeh": make_soft_bokeh_plate(awake, (0.14, 0.06, 0.86, 0.78), blur_sigma=11.0, warm_glow=(0.09, 0.07, 0.03)),
        # Real extracted swaying reeds for true multi-plane framing!
        "reeds_l": extract_reed_grass_sprite_v9(tired, (0.00, 0.04, 0.26, 0.99), dof_blur=2.6),
        "reeds_r": extract_reed_grass_sprite_v9(tired, (0.04, 0.56, 0.30, 1.00), dof_blur=4.8),
    }


def _build_choreography(visemes: list[str], openness: list[float]) -> dict[str, Any]:
    dt = 1.0 / float(FPS)
    m_blink = micro_blink(N_FRAMES, fps=FPS, mean_interval_s=2.25, seed=1394)
    m_breath = micro_breath(N_FRAMES, fps=FPS, rate_hz=0.33, seed=1391)
    m_ant = micro_antennae(N_FRAMES, fps=FPS, wind_strength=0.26, seed=1395)
    m_head = micro_head_tilt(N_FRAMES, fps=FPS, amp=0.95, seed=1396)

    arcs = {
        0: HermiteArc([(0.00, 2060.0, 275.0), (1.35, 1620.0, 365.0), (2.55, 1310.0, 425.0), (3.30, 1185.0, 455.0)]),
        1: HermiteArc([(3.30, 1185.0, 445.0), (4.35, 1085.0, 472.0), (5.90, 1045.0, 482.0)]),
        2: HermiteArc([(5.90, 1680.0, 500.0), (8.60, 1680.0, 500.0)]),  # Flower CU — Lili off-frame
        3: HermiteArc([(8.60, 990.0, 548.0), (9.90, 978.0, 562.0), (11.20, 982.0, 554.0)]),  # Listening reaction CU
        4: HermiteArc([(11.20, 1065.0, 505.0), (13.30, 1025.0, 488.0), (15.70, 980.0, 465.0)]),
        5: HermiteArc([(15.70, 1030.0, 435.0), (16.90, 1012.0, 408.0), (18.80, 1048.0, 442.0)]),
        6: HermiteArc([(18.80, 1180.0, 475.0), (20.20, 1168.0, 458.0), (21.60, 1175.0, 466.0)]),
        7: HermiteArc([(21.60, 1175.0, 466.0), (24.20, 1190.0, 450.0)]),
    }

    chain = SecondaryChainV9(initial_fill=0.90)
    wing_drv = WingDriverV9()
    frames_plan: list[dict[str, Any]] = []
    trajs: list[list[tuple[float, float]]] = [[] for _ in range(len(SHOTS))]

    for fi in range(N_FRAMES):
        t = fi / float(FPS)
        si = next((i for i, s in enumerate(SHOTS) if s["f0"] <= fi < s["f1"]), len(SHOTS) - 1)
        sh = SHOTS[si]
        u = clamp((t - sh["t0"]) / max(1e-4, sh["t1"] - sh["t0"]), 0.0, 1.0)
        ue = smootherstep(u)

        wx, wy, vx, vy, ax, ay = arcs[si].eval(t)
        trajs[si].append((wx, wy))
        sy_vel, bend_x = velocity_squash_stretch(vx, vy, ax, ay)

        pose_key = "three_quarter_l"
        scale_px = 300.0
        eyelid_state = "open"
        blink_v = m_blink["values"][fi]
        gx, gy = -0.60, 0.14
        head_tilt = m_head["head_tilt_deg"][fi] * 0.6
        head_nod = m_head["head_nod_deg"][fi] * 0.6
        ant_l = m_ant["ant_l_deg"][fi]
        ant_r = m_ant["ant_r_deg"][fi]
        target_tilt = clamp(0.025 * vx, -14.0, 14.0)
        torso_lean = 0.0
        squash_y = sy_vel
        wing_mode = "gentle"
        arm_r_deg, arm_r_ext = 0.0, 0.0
        fill_delta = 0.0
        pollen_u = -1.0
        revival_u = 0.0

        # S01: Gentle arrival & slowing glide over river
        if si == 0:
            pose_key = "profile_l" if t < 2.20 else "three_quarter_l"
            scale_px = 185.0 + 75.0 * ue
            wing_mode = "glide" if t < 1.95 else "brake"
            target_tilt = -6.0 if t < 1.95 else 4.0
            gx, gy = compute_gaze_toward_target((wx, wy), (780.0, 415.0))

        # S02: Approach & tender concern hover facing the drooping flower
        elif si == 1:
            pose_key = "three_quarter_l"
            scale_px = 290.0 + 18.0 * ue
            wing_mode = "gentle"
            gx, gy = -0.70, 0.18
            head_tilt += -6.5 * smoothstep(3.5, 4.6, t)
            ant_l += -7.0 * smoothstep(3.7, 4.9, t)
            ant_r += -9.0 * smoothstep(3.7, 4.9, t)
            eyelid_state = "soft_concern" if t > 4.20 else "open"
            torso_lean = -4.5 * smoothstep(3.6, 5.2, t)

        # S03: Flower close-up (Lili off-screen listening)
        elif si == 2:
            wing_mode = "gentle"

        # S04: Miyazaki LISTENING reaction CU on Lili! (Pure silent empathy acting)
        elif si == 3:
            pose_key = "three_quarter_l"
            scale_px = 540.0 + 22.0 * ue
            wing_mode = "gentle"
            gx, gy = -0.68, 0.22
            # Soft compassionate nodding & drooping antennae as she truly listens!
            nod_wave = math.sin(smoothstep(9.20, 10.65, t) * math.pi)
            head_tilt += -8.5 * smoothstep(8.7, 9.6, t)
            head_nod += 7.0 * nod_wave
            ant_l += -12.0 * smoothstep(8.75, 9.5, t)
            ant_r += -14.0 * smoothstep(8.75, 9.5, t)
            eyelid_state = "soft_concern"
            torso_lean = -5.5 * smoothstep(8.8, 10.0, t)

        # S05: Gentle resolve & reassuring dialogue ("Ne t'inquiète pas, je vais t'aider !")
        elif si == 4:
            pose_key = "three_quarter_l"
            scale_px = 395.0 + 22.0 * ue
            wing_mode = "gentle"
            inh_sq, inh_nod = pre_speech_inhale(t, T_LILI, lead_s=0.28)
            squash_y += inh_sq
            head_nod += inh_nod
            op_now = openness[fi]
            if t < T_LILI:
                eyelid_state = "open"
                gx, gy = -0.65, 0.12
            else:
                eyelid_state = "open" if op_now > 0.16 else "closed_happy"
                gx, gy = -0.62, 0.08
                head_tilt += -3.5 + 3.0 * math.sin(t * 2.8) * max(0.2, op_now)
                ant_l += 6.0 * max(0.2, op_now)
                ant_r += 8.0 * max(0.2, op_now)
                torso_lean = -5.0 * smoothstep(12.2, 15.0, t)

        # S06: Curved golden pollen pour + organic stem-lift awakening!
        elif si == 5:
            pose_key = "three_quarter_l"
            scale_px = 305.0
            wing_mode = "gentle"
            gx, gy = -0.78, 0.25
            pollen_u = clamp((u - 0.04) / 0.78, 0.0, 1.0) if 0.04 <= u <= 0.82 else -1.0
            revival_u = smoothstep(0.24, 0.94, u)
            if 0.05 <= u <= 0.80:
                fill_delta = -(0.90 - 0.45) / float((0.80 - 0.05) * (sh["f1"] - sh["f0"]))
            torso_lean = -8.5 * math.sin(min(1.0, u * 1.4) * math.pi * 0.5)
            arm_r_deg = -16.0 * math.sin(u * math.pi)
            arm_r_ext = 0.55 * math.sin(u * math.pi)
            eyelid_state = "closed_happy" if u > 0.62 else "open"
            target_tilt = -6.5 * math.sin(u * math.pi)

        # S07: Radiant awakened flower & warm thank-you listening!
        elif si == 6:
            revival_u = 1.0
            pose_key = "three_quarter_l"
            scale_px = 325.0
            wing_mode = "gentle"
            gx, gy = -0.72, -0.18  # Looking UP at the tall awakened bloom!
            head_tilt += 6.5 * math.sin(u * math.pi)
            eyelid_state = "closed_happy" if u > 0.35 else "open"
            ant_l += 9.0
            ant_r += 11.0

        # S08: Quiet poetic hold beside blooming flower by sparkling river
        else:
            revival_u = 1.0
            pose_key = "three_quarter_l"
            scale_px = 285.0 - 20.0 * ue
            wing_mode = "gentle"
            gx, gy = -0.68, -0.16
            head_tilt += 4.0 * math.sin(t * 1.1)
            eyelid_state = "closed_happy" if 0.25 < u < 0.72 else "open"

        sec = chain.step(
            dt=dt, t=t, vx=vx, vy=vy, ax=ax, ay=ay,
            target_body_tilt=target_tilt, torso_lean=torso_lean,
            base_ant_l=ant_l, base_ant_r=ant_r, fill_delta=fill_delta, wind_x=14.0,
        )
        if si >= 6:
            chain.basket.pollen_fill = 0.45
            sec["pollen_fill"] = 0.45
        w_up, w_lo, w_cam, w_blur = wing_drv.step(wing_mode, dt, t)

        pose_dict = {
            "pose_key": pose_key,
            "scale_px": float(scale_px),
            "facing": 1.0,
            "frame_idx": fi,
            "acting_step_frames": 2,
            "body_tilt_deg": sec["body_tilt_deg"],
            "torso_lean_deg": float(torso_lean),
            "squash_y": float(clamp(squash_y, 0.86, 1.12)),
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
            "wx": float(wx), "wy": float(wy),
            "pollen_u": pollen_u, "revival_u": revival_u,
            "pose": pose_dict,
        })

    per_shot_jerk = [round(compute_max_jerk(tr), 5) for tr in trajs]
    return {
        "frames": frames_plan,
        "per_shot_jerk": per_shot_jerk,
        "max_jerk": max(per_shot_jerk),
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

    clouds = [
        SoftCloud(1120.0, 175.0, 420.0, 96.0, 10.0, 0.10, tint=(1.0, 0.96, 0.88)),
        SoftCloud(1580.0, 195.0, 320.0, 74.0, 14.0, 0.09, tint=(1.0, 0.95, 0.86)),
    ]

    proc = subprocess.Popen(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
            "-c:v", "ffv1", "-level", "3", "-threads", "1",
            str(tmp_mkv),
        ],
        stdin=subprocess.PIPE,
    )
    t0 = time.perf_counter()
    try:
        for item in plan_slice:
            fi = int(item["fi"])
            t = float(item["t"])
            u = float(item["u"])
            ue = float(item["ue"])
            wx, wy = float(item["wx"]), float(item["wy"])
            pose = LiliPoseV8(**item["pose"])

            if si == 0:
                cam_x = -34.0 + ue * 58.0
                base = warp_drooping_flower_breath_v9(pl["tired"], (785.0, 420.0), droop_px=8.0 * math.sin(t * 1.4), sway_px=5.0 * math.sin(t * 1.1))
                frame = render_multiplane_camera_v9(base, pl["dp"], t, cam_x=cam_x, zoom=1.05 + 0.03 * ue, wind_amp_px=3.0, sky_cutoff_y=0.22, parallax_strength=1.25)
                add_riverside_water_shimmer_v9(frame, pl["water_mask"], t)
                draw_soft_clouds(frame, t, clouds, pan_x=cam_x * 0.4)
                veg = [VegetationLayer(rgba=pl["reeds_r"], cx=210.0 - cam_x * 1.4, cy=H - 120.0, target_w=540.0, z_depth=1.55, sway_amp_deg=2.6, phase=0.3)]
                composite_with_vegetation_occlusion(frame, rig, pose, (wx, wy), lili_z=1.05, vegetation=veg, t=t, env_light=LIGHT_MORNING_HILLS)
                add_directional_sun_haze_v9(frame, (0.76, 0.22), (1.0, 0.94, 0.78), 0.075)
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=10, seed=1301, wind_vx=18.0)

            elif si == 1:
                cam_x = -16.0 + ue * 30.0
                base = warp_drooping_flower_breath_v9(pl["tired"], (785.0, 420.0), droop_px=10.0 * math.sin(t * 1.5), sway_px=6.0 * math.sin(t * 1.15))
                frame = render_multiplane_camera_v9(base, pl["dp"], t, cam_x=cam_x, zoom=1.10 + 0.04 * ue, wind_amp_px=2.6, sky_cutoff_y=0.20, parallax_strength=1.35)
                add_riverside_water_shimmer_v9(frame, pl["water_mask"], t)
                veg = [VegetationLayer(rgba=pl["reeds_r"], cx=190.0 - cam_x * 1.6, cy=H - 135.0, target_w=590.0, z_depth=1.60, sway_amp_deg=2.4, phase=1.0)]
                composite_with_vegetation_occlusion(frame, rig, pose, (wx, wy), lili_z=1.05, vegetation=veg, t=t, env_light=LIGHT_MORNING_HILLS)
                add_directional_sun_haze_v9(frame, (0.74, 0.20), (1.0, 0.94, 0.78), 0.068)
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=9, seed=1302, wind_vx=16.0)

            elif si == 2:
                # Intimate close-up on the drooping flower trembling softly as it speaks!
                sigh = 14.0 * math.sin(u * math.pi * 1.6)
                base = warp_drooping_flower_breath_v9(pl["tired_cu"], (980.0, 520.0), droop_px=sigh, sway_px=8.0 * math.sin(t * 1.3), radius_x=290.0, radius_y=320.0)
                frame = render_multiplane_camera_v9(base, pl["dp_flat"], t, cam_x=-14.0 + 28.0 * ue, zoom=1.04 + 0.06 * ue, wind_amp_px=2.0, sky_cutoff_y=0.10, breath_amp=0.5)
                add_directional_sun_haze_v9(frame, (0.78, 0.16), (1.0, 0.94, 0.80), 0.06)
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=8, seed=1303, wind_vx=14.0)

            elif si == 3:
                # Miyazaki LISTENING reaction CU on Lili (warm river bokeh behind!)
                cam_x = -12.0 + 22.0 * ue
                frame = render_multiplane_camera_v9(pl["tired_bokeh"], pl["dp_flat"], t, cam_x=cam_x, zoom=1.03 + 0.04 * ue, wind_amp_px=1.4, sky_cutoff_y=0.05, breath_amp=0.5)
                veg = [VegetationLayer(rgba=pl["reeds_l"], cx=155.0 - cam_x * 1.2, cy=H - 180.0, target_w=460.0, z_depth=1.55, sway_amp_deg=1.8, phase=0.5)]
                composite_with_vegetation_occlusion(frame, rig, pose, (wx, wy), lili_z=1.0, vegetation=veg, t=t, env_light=LIGHT_POPPY_CLOSEUP)
                add_directional_sun_haze_v9(frame, (0.80, 0.18), (1.0, 0.94, 0.78), 0.075)
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=9, seed=1304, wind_vx=14.0)

            elif si == 4:
                cam_x = -14.0 + ue * 26.0
                base = warp_drooping_flower_breath_v9(pl["tired"], (785.0, 420.0), droop_px=10.0 * math.sin(t * 1.4), sway_px=4.0 * math.sin(t * 1.1))
                frame = render_multiplane_camera_v9(base, pl["dp"], t, cam_x=cam_x, cam_y=-12.0, zoom=1.18 + 0.05 * ue, wind_amp_px=2.2, sky_cutoff_y=0.18, breath_amp=0.4)
                add_riverside_water_shimmer_v9(frame, pl["water_mask"], t)
                rig.composite_onto(frame, pose, wx, wy, env_light=LIGHT_MORNING_HILLS)
                add_directional_sun_haze_v9(frame, (0.76, 0.18), (1.0, 0.93, 0.76), 0.072)
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=10, seed=1305, wind_vx=15.0)

            elif si == 5:
                # Curved golden pollen pour + organic stem-lift awakening!
                rev_base = animate_flower_revival_v9(pl["tired"], pl["awake"], float(item["revival_u"]), t, flower_anchor_xy=(710.0, 480.0))
                frame = render_multiplane_camera_v9(rev_base, pl["dp"], t, cam_x=-8.0 + 18.0 * ue, zoom=1.12 + 0.04 * ue, wind_amp_px=2.8, sky_cutoff_y=0.20, breath_amp=0.35)
                add_riverside_water_shimmer_v9(frame, pl["water_mask"], t)
                telem = rig.composite_onto(frame, pose, wx, wy, env_light=LIGHT_MORNING_HILLS)
                if item["pollen_u"] >= 0.0:
                    sb = telem.get("subject_bbox", [wx - 90, wy - 90, wx + 90, wy + 90])
                    start_xy = (sb[0] + 35.0, (sb[1] + sb[3]) * 0.5 + 32.0)
                    tgt_xy = (720.0, 415.0 - 115.0 * float(item["revival_u"]))
                    draw_curved_pollen_stream_v9(frame, start_xy, tgt_xy, float(item["pollen_u"]), t, n_grains=28)
                add_directional_sun_haze_v9(frame, (0.42, 0.24), (1.0, 0.92, 0.62), 0.08 + 0.08 * math.sin(float(item["revival_u"]) * math.pi))
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=16, seed=1306, wind_vx=20.0)

            elif si == 6:
                # Radiant awakened pink flower swaying joyfully + warm smiling Lili!
                cam_x = -12.0 + 24.0 * ue
                base = warp_drooping_flower_breath_v9(pl["awake"], (700.0, 290.0), droop_px=5.0 * math.sin(t * 2.2), sway_px=9.0 * math.sin(t * 1.8), radius_x=290.0, radius_y=290.0)
                frame = render_multiplane_camera_v9(base, pl["dp"], t, cam_x=cam_x, cam_y=-14.0, zoom=1.13 + 0.03 * ue, wind_amp_px=2.8, sky_cutoff_y=0.20, breath_amp=0.35)
                add_riverside_water_shimmer_v9(frame, pl["water_mask"], t)
                rig.composite_onto(frame, pose, wx, wy, env_light=LIGHT_MORNING_HILLS)
                add_directional_sun_haze_v9(frame, (0.38, 0.18), (1.0, 0.93, 0.68), 0.095)
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=15, seed=1307, wind_vx=20.0)

            else:
                # Poetic wide pull-back hold beside sparkling river
                cam_x = 12.0 - 28.0 * ue
                base = warp_drooping_flower_breath_v9(pl["awake"], (700.0, 290.0), droop_px=4.0 * math.sin(t * 1.6), sway_px=7.0 * math.sin(t * 1.3), radius_x=290.0, radius_y=290.0)
                frame = render_multiplane_camera_v9(base, pl["dp"], t, cam_x=cam_x, zoom=1.10 - 0.07 * ue, wind_amp_px=3.0, sky_cutoff_y=0.22, parallax_strength=1.35)
                add_riverside_water_shimmer_v9(frame, pl["water_mask"], t)
                draw_soft_clouds(frame, t, clouds, pan_x=cam_x * 0.4)
                rig.composite_onto(frame, pose, wx, wy, env_light=LIGHT_MORNING_HILLS)
                add_directional_sun_haze_v9(frame, (0.42, 0.18), (1.0, 0.93, 0.72), 0.09)
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=14, seed=1308, wind_vx=18.0)

            frame = apply_cinema_grade(frame, fi, mood="morning_hills")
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
    return {"si": si, "id": sh["id"], "n_frames": len(plan_slice), "elapsed_s": round(time.perf_counter() - t0, 2)}


def _save_strip(video_path: Path, out_jpg: Path) -> None:
    cap = cv2.VideoCapture(str(video_path))
    tw, th = 480, 270
    sheet = Image.new("RGB", (4 * tw + 20, 2 * (th + 34) + 52), (18, 16, 14))
    dr = ImageDraw.Draw(sheet)
    try:
        fh = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 22)
        fl = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 14)
    except OSError:
        fh = fl = ImageFont.load_default()
    dr.text((14, 10), "PILOTE FLEUR FATIGUEE V9 — 8 PLANS MIYAZAKI (24.20 s / 726 f, Ecoute + Pollen Arc + Reveil Organique)", font=fh, fill=(255, 236, 184))
    offsets = [0.58, 0.55, 0.45, 0.50, 0.45, 0.55, 0.50, 0.55]
    for i, sh in enumerate(SHOTS):
        ts = sh["t0"] + offsets[i] * (sh["t1"] - sh["t0"])
        cap.set(cv2.CAP_PROP_POS_FRAMES, min(N_FRAMES - 1, int(round(ts * FPS))))
        ok, bgr = cap.read()
        if not ok:
            continue
        im = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)).resize((tw, th), Image.Resampling.LANCZOS)
        x = 8 + (i % 4) * (tw + 2)
        y = 48 + (i // 4) * (th + 34)
        sheet.paste(im, (x, y + 22))
        dr.text((x + 4, y + 2), f"{sh['id']} {sh['name']} [{ts:.1f}s]", font=fl, fill=(240, 224, 190))
    cap.release()
    sheet.save(out_jpg, quality=92)


def _save_revival_strip(video_path: Path, out_jpg: Path) -> None:
    cap = cv2.VideoCapture(str(video_path))
    f_indices = [int(round(t * FPS)) for t in np.linspace(15.80, 18.70, 8)]
    tw, th = 480, 270
    sheet = Image.new("RGB", (4 * tw + 20, 2 * (th + 28) + 48), (16, 16, 18))
    dr = ImageDraw.Draw(sheet)
    try:
        fh = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 20)
        fl = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 13)
    except OSError:
        fh = fl = ImageFont.load_default()
    dr.text((14, 10), "REVEIL ORGANIQUE FLEUR FATIGUEE V9 — Versement Pollen Arc -> Onde Doree -> Redressement Tige (15.8s–18.7s)", font=fh, fill=(255, 220, 145))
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

    print("[V9 TIRED FLOWER] Building riverside audio mix & French visemes...")
    audio = _build_audio_and_visemes()
    print(f"  Audio: lag={audio['lip_sync_lag_frames']}f corr={audio['lip_sync_corr']} sil_closed={audio['silent_mouth_closed_ratio']}")

    print("[V9 TIRED FLOWER] Building 726-frame quiet acting choreography...")
    choreo = _build_choreography(audio["visemes"], audio["openness"])
    print(f"  Choreo: max_jerk={choreo['max_jerk']} blink_std={choreo['blink_interval_std_s']}s")

    tasks = [{
        "si": si, "frames": choreo["frames"][sh["f0"]:sh["f1"]], "cache_mkv": str(CACHE_DIR / f"{sh['id']}.mkv"),
    } for si, sh in enumerate(SHOTS)]

    print("[V9 TIRED FLOWER] Rendering 8 shots with 5 CPU workers...")
    t0 = time.perf_counter()
    results = []
    with ProcessPoolExecutor(max_workers=5, initializer=_init_worker) as ex:
        for fut in as_completed([ex.submit(_render_shot_worker, task) for task in tasks]):
            r = fut.result()
            results.append(r)
            print(f"  [DONE] {r['id']} ({r['n_frames']}f) in {r['elapsed_s']}s")

    results.sort(key=lambda x: x["si"])
    concat_txt = TMP_DIR / "concat.txt"
    concat_txt.write_text("\n".join(f"file '{(CACHE_DIR / (s['id'] + '.mkv')).as_posix()}'" for s in SHOTS), encoding="utf-8")

    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-an", "-movflags", "+faststart", str(OUT_SILENT_MP4),
    ], check=True)

    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", str(OUT_SILENT_MP4), "-i", str(audio["master_wav"]),
        "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-metadata:s:a:0", "language=fra", "-shortest", "-movflags", "+faststart", str(OUT_AUDIO_MP4),
    ], check=True)

    _save_strip(OUT_AUDIO_MP4, OUT_DIR / "pilot_tired_flower_v9_beats_strip.jpg")
    _save_revival_strip(OUT_AUDIO_MP4, OUT_DIR / "slowmo_revival_v9_strip.jpg")

    telem = {
        "pilot": "tired_flower_v9",
        "duration_s": DUR_S,
        "frames": N_FRAMES,
        "fps": FPS,
        "render_elapsed_s": round(time.perf_counter() - t0, 2),
        "max_jerk_px_f3": choreo["max_jerk"],
        "per_shot_jerk": choreo["per_shot_jerk"],
        "blink_interval_std_s": choreo["blink_interval_std_s"],
        "lip_sync_lag_frames": audio["lip_sync_lag_frames"],
        "lip_sync_corr": audio["lip_sync_corr"],
        "silent_mouth_closed_ratio": audio["silent_mouth_closed_ratio"],
        "loudness": audio["loudness"],
        "shots": results,
    }
    (OUT_DIR / "pilot_tired_flower_v9_telemetry.json").write_text(json.dumps(telem, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[V9 TIRED FLOWER COMPLETE] {OUT_AUDIO_MP4.name} in {telem['render_elapsed_s']}s")


if __name__ == "__main__":
    main()
