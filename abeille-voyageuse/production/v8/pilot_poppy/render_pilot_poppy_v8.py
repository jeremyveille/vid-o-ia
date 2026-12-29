"""
render_pilot_poppy_v8.py — Milestone M4 Poppy Pilot Scene (29.0 s, 870 frames @ 30/1 FPS CFR)
for L'Abeille Voyageuse V8.

Implements all 10 mandatory narrative beats with strict sc_05 / sc_06 handoff:
  - sc_05 (0.00–13.50 s, frames 0..404, 405 frames): Beats 1–5
      B1  0.00– 3.00 s (f   0.. 89): Découverte du coquelicot (Wide/Establishing -> Pan, hills/river)
      B2  3.00– 5.20 s (f  90..155): Réaction du regard et des antennes (MCU, staggered gaze->ant->head->body)
      B3  5.20– 7.70 s (f 156..230): Ralentissement du vol (Medium Tracking + real VegetationLayer occlusion)
      B4  7.70–11.20 s (f 231..335): Observation de la fleur (POV/OTS + Reaction CU, silence 7.70–9.20s, oh_gasp 9.30–9.72s)
      B5 11.20–13.50 s (f 336..404): Préparation de l'atterrissage (Medium Low-Angle landing_prep)
  - sc_06 (13.50–29.00 s, frames 405..869, 465 frames): Beats 6–10
      B6 13.50–15.10 s (f 405..452): Pose naturelle (Close-Up touchdown on painted petal + grounded shadow)
      B7 15.10–17.10 s (f 453..512): Réaction du pétale au poids (Tight Macro, PetalPhysicsSpring dip >= 6.0 px)
      B8 17.10–21.10 s (f 513..632): Récolte du pollen (CU Action, forage_reach + continuous basket, fill 0.15->0.90)
      B9 21.10–25.30 s (f 633..758): Émerveillement (85mm Bokeh CU, dialogue 21.30–24.08s, 1.22s margin)
     B10 25.30–29.00 s (f 759..869): Décollage (Medium -> Wide Pull-Back, crouch->push->petal rebound->S-arc + ~1s tail)

Produces:
  - abeille-voyageuse/production/masters/Pilote_Coquelicots_V8_Audio_1080p30.mp4
  - abeille-voyageuse/production/masters/Pilote_Coquelicots_V8_Silent_1080p30.mp4 (video-only, -an)
  - abeille-voyageuse/production/v8/pilot_poppy/sc_05_handoff_v8.mp4 + sc_05_audio_48k.wav
  - abeille-voyageuse/production/v8/pilot_poppy/sc_06_handoff_v8.mp4 + sc_06_audio_48k.wav
  - abeille-voyageuse/production/v8/pilot_poppy/pilot_telemetry.json
  - abeille-voyageuse/production/v8/pilot_poppy/pilot_beats_strip.jpg
  - abeille-voyageuse/production/v8/pilot_poppy/v8_pilot_checkpoint.json (atomic resume)
"""
from __future__ import annotations

import argparse
import gc
import hashlib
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

PILOT_DIR = Path(__file__).resolve().parent
V8_DIR = PILOT_DIR.parent
PROD_DIR = V8_DIR.parent
AB_DIR = PROD_DIR.parent
REPO_DIR = AB_DIR.parent

RIG_DIR = V8_DIR / "rig"
MOTION_DIR = V8_DIR / "motion"
V7_DIR = PROD_DIR / "v7"

for _p in (PILOT_DIR, RIG_DIR, MOTION_DIR, V7_DIR):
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
    Spring1D,
    W,
)
from micro_v8 import (  # noqa: E402
    micro_antennae,
    micro_blink,
    micro_breath,
    micro_gaze,
    micro_head_tilt,
)
from scheduler_v8 import (  # noqa: E402
    HermiteArc,
    compute_max_jerk,
    velocity_squash_stretch,
)
from physics_world_v8 import (  # noqa: E402
    BasketPendulumState,
    PetalPhysicsSpring,
    VegetationLayer,
    apply_petal_deflection,
    composite_with_vegetation_occlusion,
    compute_contact_shadow,
    draw_pollen_sprinkle_particles,
    extract_poppy_occlusion_sprite,
)
from living_world_v7 import (  # noqa: E402
    SoftCloud,
    add_directional_sun_haze,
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
    render_living_plate,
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

MASTERS_DIR = PROD_DIR / "masters"
OUT_AUDIO_MP4 = MASTERS_DIR / "Pilote_Coquelicots_V8_Audio_1080p30.mp4"
OUT_SILENT_MP4 = MASTERS_DIR / "Pilote_Coquelicots_V8_Silent_1080p30.mp4"

CHECKPOINT_PATH = PILOT_DIR / "v8_pilot_checkpoint.json"
HW_PROFILE_PATH = RIG_DIR / "hw_profile_v8.json"
CACHE_DIR = PILOT_DIR / "_cache_beats"
TMP_DIR = PILOT_DIR / "_tmp"
TELEMETRY_PATH = PILOT_DIR / "pilot_telemetry.json"
BEATS_STRIP_PATH = PILOT_DIR / "pilot_beats_strip.jpg"

KF_DIR = AB_DIR / "ghibli_film" / "keyframes"
DP_DIR = AB_DIR / "ghibli_film" / "depth_maps"

OH_GASP_WAV = PROD_DIR / "scenes" / "pilote_coquelicots_v4" / "audio" / "lili_oh_gasp_qwen3_48k.wav"
LILI_WONDER_WAV = REPO_DIR / "tts-audio-suite-studio" / "outputs_abeille_voyageuse" / "02_lili_coquelicots_emerveillement_qwen3_vd.wav"
BGM_SRC = AB_DIR / "assets" / "audio" / "bgm_meadow.mp3"

DUR_S = 29.0
N_FRAMES = int(round(DUR_S * FPS))  # 870 frames exact
SPLIT_FRAME = 405  # 13.50 s exact handoff sc_05 (0..404) / sc_06 (405..869)

OH_GASP_T = 9.30       # 9.30–9.72 s inside Beat 4 (after quiet silence 7.70–9.20 s)
LILI_WONDER_T = 21.30  # 21.30–24.08 s inside Beat 9 (1.22 s margin before Beat 10)

BEATS_DEF = [
    {"id": "B01", "name": "Decouverte du coquelicot",      "segment": "sc_05", "shot": "Wide/Establishing -> Pan",       "start_s":  0.00, "end_s":  3.00, "f0":   0, "f1":  90},
    {"id": "B02", "name": "Reaction regard et antennes",   "segment": "sc_05", "shot": "Medium Close-Up",              "start_s":  3.00, "end_s":  5.20, "f0":  90, "f1": 156},
    {"id": "B03", "name": "Ralentissement du vol",         "segment": "sc_05", "shot": "Medium Tracking + Occlusion",  "start_s":  5.20, "end_s":  7.70, "f0": 156, "f1": 231},
    {"id": "B04", "name": "Observation de la fleur",       "segment": "sc_05", "shot": "POV/OTS + Reaction Close-Up",  "start_s":  7.70, "end_s": 11.20, "f0": 231, "f1": 336},
    {"id": "B05", "name": "Preparation atterrissage",      "segment": "sc_05", "shot": "Medium Low-Angle",             "start_s": 11.20, "end_s": 13.50, "f0": 336, "f1": 405},
    {"id": "B06", "name": "Pose naturelle",                "segment": "sc_06", "shot": "Close-Up Touchdown",           "start_s": 13.50, "end_s": 15.10, "f0": 405, "f1": 453},
    {"id": "B07", "name": "Reaction petale au poids",      "segment": "sc_06", "shot": "Tight Macro Close-Up",         "start_s": 15.10, "end_s": 17.10, "f0": 453, "f1": 513},
    {"id": "B08", "name": "Recolte du pollen",             "segment": "sc_06", "shot": "Close-Up Action",              "start_s": 17.10, "end_s": 21.10, "f0": 513, "f1": 633},
    {"id": "B09", "name": "Emerveillement",                "segment": "sc_06", "shot": "Emotional 85mm Bokeh CU",      "start_s": 21.10, "end_s": 25.30, "f0": 633, "f1": 759},
    {"id": "B10", "name": "Decollage",                     "segment": "sc_06", "shot": "Medium -> Wide Pull-Back",     "start_s": 25.30, "end_s": 29.00, "f0": 759, "f1": 870},
]

HARD_CUTS = [90, 156, 231, 336, 405, 453, 513, 633, 759]

PHI = (1.0 + math.sqrt(5.0)) * 0.5
SQRT2 = math.sqrt(2.0)

_WORKER_RIG: LiliCinemaRigV8 | None = None
_WORKER_PLATES: dict[str, Any] | None = None


def get_bounded_workers(requested: int | None = None) -> int:
    hw_cap = 5
    if HW_PROFILE_PATH.exists():
        try:
            hw = json.loads(HW_PROFILE_PATH.read_text(encoding="utf-8"))
            hw_cap = min(5, int(hw.get("runtime_policy", {}).get("cpu_render_workers", 5)))
        except Exception:
            hw_cap = 5
    if requested is None:
        return max(1, min(5, hw_cap))
    return max(1, min(5, hw_cap, int(requested)))


def compute_code_hash() -> str:
    h = hashlib.sha256()
    for p in (
        Path(__file__),
        RIG_DIR / "lili_rig_v8.py",
        MOTION_DIR / "physics_world_v8.py",
        V8_DIR / "assets" / "manifest_v8.json",
    ):
        if p.exists():
            h.update(p.read_bytes())
    return h.hexdigest()[:16]


def write_checkpoint_atomic(data: dict[str, Any]) -> None:
    tmp = CHECKPOINT_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, CHECKPOINT_PATH)


def _wing_wave(t: float, hz: float, amp_deg: float, phase0: float = 0.0) -> tuple[float, float, float, float]:
    if hz <= 0.15:
        return -11.0, -7.0, 0.0, 0.0
    ph = math.tau * hz * t + phase0 + 0.22 * math.sin(t * 1.4 * PHI)
    w_up = amp_deg * math.sin(ph)
    w_lo = (amp_deg * 0.78) * math.sin(ph - 0.56)
    cam = -3.4 * math.cos(ph) * (amp_deg / 20.0)
    blur = min(1.0, max(0.0, (hz - 5.8) / 7.2) * (0.35 + 0.65 * abs(math.cos(ph))))
    return float(w_up), float(w_lo), float(cam), float(blur)


# ---------------------------------------------------------------------------
# Audio Mix & French Spectral Viseme Schedule
# ---------------------------------------------------------------------------

def build_pilot_v8_audio_and_visemes() -> dict[str, Any]:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    PILOT_DIR.mkdir(parents=True, exist_ok=True)

    for p in (OH_GASP_WAV, LILI_WONDER_WAV, BGM_SRC):
        if not p.exists():
            raise FileNotFoundError(f"Missing audio source: {p}")

    n_tot = int(round(DUR_S * SR_48K))

    # 1. Analyze French spectral visemes locked to timeline frames
    vis_gasp, op_gasp = analyze_french_visemes(OH_GASP_WAV, OH_GASP_T, N_FRAMES, FPS, mode="gasp")
    vis_wond, op_wond = analyze_french_visemes(LILI_WONDER_WAV, LILI_WONDER_T, N_FRAMES, FPS, mode="speech")

    gasp_dur = get_audio_duration_s(OH_GASP_WAV)
    wond_dur = get_audio_duration_s(LILI_WONDER_WAV)
    gasp_f0, gasp_f1 = int(round(OH_GASP_T * FPS)), int(round((OH_GASP_T + gasp_dur) * FPS))
    wond_f0, wond_f1 = int(round(LILI_WONDER_T * FPS)), int(round((LILI_WONDER_T + wond_dur) * FPS))

    visemes = ["closed"] * N_FRAMES
    openness = [0.0] * N_FRAMES
    for fi in range(N_FRAMES):
        if gasp_f0 <= fi <= gasp_f1 + 1 and op_gasp[fi] > 0.0:
            visemes[fi] = vis_gasp[fi]
            openness[fi] = op_gasp[fi]
        elif wond_f0 <= fi <= wond_f1 + 1 and op_wond[fi] > 0.0:
            visemes[fi] = vis_wond[fi]
            openness[fi] = op_wond[fi]

    # 2. Voice track
    vo_buf = np.zeros((n_tot, 2), dtype=np.float32)
    gasp_a, _ = read_audio_f32(OH_GASP_WAV, SR_48K)
    wond_a, _ = read_audio_f32(LILI_WONDER_WAV, SR_48K)
    place_in_mix(vo_buf, pan_stereo(apply_fades(gasp_a, SR_48K, 0.015, 0.05), -0.05), OH_GASP_T, gain=0.98)
    place_in_mix(vo_buf, pan_stereo(apply_fades(wond_a, SR_48K, 0.02, 0.06), -0.08), LILI_WONDER_T, gain=1.08)

    # Compute lip-sync correlation & lag directly against the actual voice mix
    mono_vo = vo_buf.mean(axis=1)
    hop = int(round(SR_48K / float(FPS)))
    rms_f = np.array([float(np.sqrt(np.mean(mono_vo[i * hop:(i + 1) * hop] ** 2))) for i in range(N_FRAMES)], dtype=np.float32)
    op_arr = np.array(openness, dtype=np.float32)
    best_lag = 0
    best_corr = -1e9
    for lag in range(-4, 5):
        r0 = rms_f[max(0, -lag):min(N_FRAMES, N_FRAMES - lag)]
        o0 = op_arr[max(0, lag):min(N_FRAMES, N_FRAMES + lag)]
        if r0.size > 10 and float(r0.std()) > 1e-5 and float(o0.std()) > 1e-5:
            c = float(np.corrcoef(r0, o0)[0, 1])
            if c > best_corr:
                best_corr = c
                best_lag = lag

    sil_indices = [
        i for i in range(N_FRAMES)
        if not (gasp_f0 - 1 <= i <= gasp_f1 + 2) and not (wond_f0 - 1 <= i <= wond_f1 + 2)
    ]
    silent_mouth_closed_ratio = sum(1 for i in sil_indices if visemes[i] == "closed") / max(1, len(sil_indices))

    # 3. Spatialized foley & gentle meadow ambience
    sfx_buf = np.zeros((n_tot, 2), dtype=np.float32)
    breeze = synth_meadow_breeze_v7(DUR_S, SR_48K, seed=801)
    place_in_mix(sfx_buf, apply_fades(breeze, SR_48K, 0.45, 0.85), 0.0, gain=0.34)

    # B1 flight L->R pan
    w1 = synth_wing_flutter_v7(2.85, 128.0, 138.0, seed=811)
    place_in_mix(sfx_buf, pan_stereo(w1, np.linspace(-0.55, 0.35, w1.shape[0])), 0.10, gain=0.68)
    # B2 hover curiosity
    w2 = synth_wing_flutter_v7(2.05, 134.0, 130.0, seed=812)
    place_in_mix(sfx_buf, pan_stereo(w2, -0.10), 3.05, gain=0.52)
    # B3 air braking slalom
    w3 = synth_wing_flutter_v7(2.35, 140.0, 118.0, seed=813)
    place_in_mix(sfx_buf, pan_stereo(w3, np.linspace(-0.35, 0.35, w3.shape[0])), 5.25, gain=0.62)
    # B4 quiet contemplative silence (7.70–9.20s): ultra-soft wing breath only, zero chimes!
    w4 = synth_wing_flutter_v7(3.10, 116.0, 112.0, seed=814)
    place_in_mix(sfx_buf, pan_stereo(w4, 0.0), 7.85, gain=0.22)
    # B5 landing_prep descent flare
    w5 = synth_wing_flutter_v7(2.15, 124.0, 104.0, seed=815)
    place_in_mix(sfx_buf, pan_stereo(w5, np.linspace(-0.30, 0.0, w5.shape[0])), 11.25, gain=0.58)
    # B6 touchdown wing settle + delicate petal rustle at 13.70s!
    w6 = synth_wing_flutter_v7(0.60, 108.0, 88.0, seed=816)
    place_in_mix(sfx_buf, pan_stereo(w6, 0.0), 13.45, gain=0.45)
    place_in_mix(sfx_buf, pan_stereo(synth_petal_rustle_v7(0.70, seed=821), 0.0), 13.68, gain=0.88)
    # B7 macro petal weight flex rustle at 15.42s
    place_in_mix(sfx_buf, pan_stereo(synth_petal_rustle_v7(0.65, seed=822), 0.05), 15.40, gain=0.72)
    # B8 pollen harvest rustle & delicate pollen shimmer chime
    place_in_mix(sfx_buf, pan_stereo(synth_petal_rustle_v7(0.72, seed=823), 0.14), 17.65, gain=0.64)
    place_in_mix(
        sfx_buf,
        synth_soft_chime_v7(2.4, notes=[(0.0, 1046.5, 0.12), (0.14, 1318.5, 0.11), (0.28, 1568.0, 0.12)]),
        18.10,
        gain=0.48,
    )
    # B10 takeoff flare & ascending departure L->R
    w10 = synth_wing_flutter_v7(2.25, 118.0, 146.0, seed=817)
    place_in_mix(sfx_buf, pan_stereo(w10, np.linspace(-0.06, 0.65, w10.shape[0])), 25.75, gain=0.68)

    # 4. Gentle BGM with explicit quiet silence pocket in Beat 4 (7.70–9.20 s) & smooth voice ducking
    bgm_raw, _ = read_audio_f32(BGM_SRC, SR_48K)
    off = int(8.5 * SR_48K)
    if bgm_raw.shape[0] < off + n_tot:
        bgm_raw = np.tile(bgm_raw, (3, 1))
    bgm = bgm_raw[off:off + n_tot].copy()
    bgm = apply_fades(bgm, SR_48K, 0.65, 1.35) * 0.34

    t_arr = np.arange(n_tot, dtype=np.float32) / float(SR_48K)
    v_abs = np.abs(vo_buf.mean(axis=1))
    win = int(0.22 * SR_48K)
    v_sm = np.convolve(v_abs, np.ones(win, dtype=np.float32) / float(win), mode="same")
    duck = np.where(v_sm > 0.008, 0.44, 1.0).astype(np.float32)

    # Quiet contemplative silence window in Beat 4 (7.70–9.20 s) -> duck BGM gently down to 0.24
    sil_gate = np.exp(-((t_arr - 8.45) / 0.72) ** 4)
    duck = duck * (1.0 - 0.74 * sil_gate)
    duck = np.convolve(duck, np.ones(int(0.18 * SR_48K), dtype=np.float32) / float(int(0.18 * SR_48K)), mode="same")
    bgm *= np.clip(duck, 0.22, 1.0)[:, None]

    # Also attenuate breeze slightly inside the 7.70–9.20 s silent contemplation pocket
    sfx_buf *= (1.0 - 0.55 * sil_gate)[:, None]

    raw_mix = TMP_DIR / "pilot_v8_raw_mix.wav"
    master_wav = TMP_DIR / "pilot_v8_master_48k.wav"
    combined = np.clip(bgm + sfx_buf + vo_buf, -0.96, 0.96)
    write_wav_pcm16(raw_mix, combined, SR_48K)
    loud = master_loudnorm_two_pass(raw_mix, master_wav, target_i=-16.0, target_tp=-1.6, exact_duration_s=DUR_S)

    # Save exact sc_05 (0.00–13.50 s) & sc_06 (13.50–29.00 s) handoff WAVs
    m_arr, _ = read_audio_f32(master_wav, SR_48K)
    split_s = int(round((SPLIT_FRAME / float(FPS)) * SR_48K))
    wav_sc05 = PILOT_DIR / "sc_05_audio_48k.wav"
    wav_sc06 = PILOT_DIR / "sc_06_audio_48k.wav"
    write_wav_pcm16(wav_sc05, m_arr[:split_s], SR_48K)
    write_wav_pcm16(wav_sc06, m_arr[split_s:], SR_48K)

    return {
        "master_wav": str(master_wav),
        "wav_sc05": str(wav_sc05),
        "wav_sc06": str(wav_sc06),
        "visemes": visemes,
        "openness": openness,
        "lip_sync_lag_frames": int(best_lag),
        "lip_sync_corr": round(float(best_corr), 4),
        "silent_mouth_closed_ratio": round(float(silent_mouth_closed_ratio), 4),
        "gasp_window_s": [OH_GASP_T, round(OH_GASP_T + gasp_dur, 4)],
        "wonder_window_s": [LILI_WONDER_T, round(LILI_WONDER_T + wond_dur, 4)],
        "loudness": loud,
    }


# ---------------------------------------------------------------------------
# Worker Initialization & Painted Plates Cache
# ---------------------------------------------------------------------------

def _init_worker() -> None:
    global _WORKER_RIG, _WORKER_PLATES
    _WORKER_RIG = LiliCinemaRigV8()

    bg02_full = load_rgb_1080p(KF_DIR / "ghibli_bg_02.png")
    dp02_full = load_depth_map(DP_DIR / "ghibli_bg_02_depth.png")
    bg_hills = crop_1080p(bg02_full, (0.47, 0.04, 1.00, 0.96))
    dp_hills = crop_1080p(dp02_full, (0.47, 0.04, 1.00, 0.96), interp=cv2.INTER_LINEAR)

    bg03 = load_rgb_1080p(KF_DIR / "ghibli_bg_03.png")
    dp03 = load_depth_map(DP_DIR / "ghibli_bg_03_depth.png")

    bg08 = load_rgb_1080p(KF_DIR / "ghibli_bg_08.png")
    dp08 = load_depth_map(DP_DIR / "ghibli_bg_08_depth.png")

    bg_b2 = crop_1080p(bg03, (0.08, 0.06, 0.92, 0.88))
    dp_b2 = crop_1080p(dp03, (0.08, 0.06, 0.92, 0.88), interp=cv2.INTER_LINEAR)

    bg_b3 = crop_1080p(bg03, (0.24, 0.16, 0.98, 0.97))
    dp_b3 = crop_1080p(dp03, (0.24, 0.16, 0.98, 0.97), interp=cv2.INTER_LINEAR)

    bg_b4_bokeh = make_soft_bokeh_plate(bg03, (0.14, 0.16, 0.86, 0.86), blur_sigma=12.0, warm_glow=(0.09, 0.06, 0.02))
    bg_b5 = crop_1080p(bg08, (0.08, 0.24, 0.84, 0.96))
    dp_b5 = crop_1080p(dp08, (0.08, 0.24, 0.84, 0.96), interp=cv2.INTER_LINEAR)

    p6_box = (0.10, 0.34, 0.78, 0.98)
    bg_p6 = crop_1080p(bg08, p6_box)
    dp_p6 = crop_1080p(dp08, p6_box, interp=cv2.INTER_LINEAR)

    bg_b9_bokeh = make_soft_bokeh_plate(bg08, (0.16, 0.22, 0.84, 0.88), blur_sigma=13.5, warm_glow=(0.10, 0.06, 0.02))

    # Real extracted painted poppy foregrounds for genuine Z-occlusion (strictly non-face blooms!)
    fg_pop_behind = extract_poppy_occlusion_sprite(bg03, (0.76, 0.72, 0.98, 0.98), dof_blur=0.6, opacity=0.92)
    fg_pop_front_1 = extract_poppy_occlusion_sprite(bg03, (0.64, 0.56, 0.82, 0.90), dof_blur=1.6, opacity=0.95)
    fg_pop_front_2 = extract_poppy_occlusion_sprite(bg03, (0.02, 0.72, 0.24, 0.99), dof_blur=4.0, opacity=0.92)
    fg_pop_bokeh_r = extract_poppy_occlusion_sprite(bg03, (0.74, 0.68, 0.98, 0.98), dof_blur=7.5, opacity=0.78)
    fg_pop_b9_edge = extract_poppy_occlusion_sprite(bg08, (0.72, 0.70, 0.96, 0.98), dof_blur=9.5, opacity=0.66)

    _WORKER_PLATES = {
        "bg_hills": bg_hills,
        "dp_hills": dp_hills,
        "river_mask": detect_river_mask(bg_hills),
        "bg_b2": bg_b2,
        "dp_b2": dp_b2,
        "bg_b3": bg_b3,
        "dp_b3": dp_b3,
        "bg_b4_bokeh": bg_b4_bokeh,
        "bg_b5": bg_b5,
        "dp_b5": dp_b5,
        "bg_p6": bg_p6,
        "dp_p6": dp_p6,
        "bg_b9_bokeh": bg_b9_bokeh,
        "bg08": bg08,
        "dp08": dp08,
        "dp_flat": np.full((H, W), 0.25, dtype=np.float32),
        "fg_pop_behind": fg_pop_behind,
        "fg_pop_front_1": fg_pop_front_1,
        "fg_pop_front_2": fg_pop_front_2,
        "fg_pop_bokeh_r": fg_pop_bokeh_r,
        "fg_pop_b9_edge": fg_pop_b9_edge,
    }


# ---------------------------------------------------------------------------
# Deterministic Precomputed Choreography Plan (870 Frames)
# ---------------------------------------------------------------------------

def build_full_choreography(visemes: list[str], openness: list[float]) -> dict[str, Any]:
    """
    Build all 870 frames of poses, trajectories, physics states, and blink schedule
    deterministically on the main process so workers can render beats independently.
    """
    dt = 1.0 / float(FPS)

    # Non-uniform biological cel blinks (avoiding dialogue/gasp peaks)
    # Using micro_blink on full 29.0s timeline gives natural interval std >= 0.35s
    m_blink = micro_blink(N_FRAMES, fps=FPS, mean_interval_s=2.15, seed=9404)
    m_breath = micro_breath(N_FRAMES, fps=FPS, rate_hz=0.36, seed=9401)
    m_ant = micro_antennae(N_FRAMES, fps=FPS, wind_strength=0.28, seed=9405)
    m_head = micro_head_tilt(N_FRAMES, fps=FPS, amp=0.85, seed=9406)

    # Suppress blink during gasp (f 276..296) and main speech emphasis
    blink_vals = list(m_blink["values"])
    for fi in range(276, 297):
        blink_vals[fi] = 0.0

    # Per-beat C2 Hermite trajectories
    arc_b1 = HermiteArc([(0.00, 190.0, 515.0), (1.00, 620.0, 445.0), (2.05, 1140.0, 465.0), (3.00, 1690.0, 395.0)])
    arc_b2 = HermiteArc([(3.00, 740.0, 520.0), (3.70, 755.0, 512.0), (4.45, 790.0, 502.0), (5.20, 825.0, 496.0)])
    arc_b3 = HermiteArc([(5.20, 210.0, 540.0), (6.05, 680.0, 420.0), (6.90, 1080.0, 485.0), (7.70, 1460.0, 455.0)])
    arc_b4 = HermiteArc([(7.70, 935.0, 560.0), (9.20, 945.0, 548.0), (9.60, 938.0, 534.0), (11.20, 952.0, 550.0)])
    arc_b5 = HermiteArc([(11.20, 300.0, 295.0), (12.05, 580.0, 435.0), (12.85, 760.0, 575.0), (13.50, 835.0, 675.0)])

    # Hero painted poppy coordinates inside p6_box = (0.10, 0.34, 0.78, 0.98) of ghibli_bg_08
    P6_LIP_XY = (852.0, 742.0)
    P6_STAMEN_XY = (946.0, 622.0)

    arc_b6 = HermiteArc([(13.50, 835.0, 692.0), (13.72, P6_LIP_XY[0], P6_LIP_XY[1]), (14.40, P6_LIP_XY[0], P6_LIP_XY[1]), (15.10, P6_LIP_XY[0], P6_LIP_XY[1])])
    arc_b7 = HermiteArc([(15.10, P6_LIP_XY[0], P6_LIP_XY[1]), (16.10, P6_LIP_XY[0], P6_LIP_XY[1]), (17.10, P6_LIP_XY[0], P6_LIP_XY[1])])
    arc_b8 = HermiteArc([(17.10, P6_LIP_XY[0], P6_LIP_XY[1]), (18.60, P6_LIP_XY[0] + 16.0, P6_LIP_XY[1] - 2.0), (20.10, P6_LIP_XY[0] + 10.0, P6_LIP_XY[1] - 1.0), (21.10, P6_LIP_XY[0], P6_LIP_XY[1])])
    arc_b9 = HermiteArc([(21.10, 940.0, 562.0), (22.40, 954.0, 550.0), (24.00, 946.0, 556.0), (25.30, 942.0, 560.0)])
    arc_b10 = HermiteArc([(25.30, 770.0, 610.0), (25.78, 770.0, 624.0), (26.55, 1080.0, 445.0), (27.45, 1540.0, 265.0), (28.15, 2060.0, 130.0), (29.00, 2180.0, 110.0)])

    arcs_by_beat = [arc_b1, arc_b2, arc_b3, arc_b4, arc_b5, arc_b6, arc_b7, arc_b8, arc_b9, arc_b10]

    # Physics accumulators across sc_06 (Beat 6 -> Beat 10)
    petal_sp = PetalPhysicsSpring(omega=11.8, zeta=0.40, rest_weight_dip_px=10.8, contact_threshold_px=42.0)
    basket_sp = BasketPendulumState(omega=7.2, zeta=0.35, initial_fill=0.15)
    sp_hat_y = Spring1D(omega=12.5, zeta=0.50)
    sp_hat_r = Spring1D(omega=11.0, zeta=0.48)
    sp_flw = Spring1D(omega=15.0, zeta=0.42)
    sp_bp_y = Spring1D(omega=11.8, zeta=0.54)
    sp_bp_r = Spring1D(omega=10.2, zeta=0.52)

    frames_plan: list[dict[str, Any]] = []
    wing_phase = 0.0
    beat_trajs: list[list[tuple[float, float]]] = [[] for _ in range(10)]
    beat7_dips: list[float] = []

    for fi in range(N_FRAMES):
        t = fi / float(FPS)
        b_idx = 9
        for idx, b in enumerate(BEATS_DEF):
            if b["f0"] <= fi < b["f1"]:
                b_idx = idx
                break
        b_def = BEATS_DEF[b_idx]
        t_in = t - b_def["start_s"]
        dur_b = max(1e-4, b_def["end_s"] - b_def["start_s"])
        u = max(0.0, min(1.0, t_in / dur_b))
        ue = smootherstep(u)

        wx, wy, vx, vy, ax, ay = arcs_by_beat[b_idx].eval(t)
        beat_trajs[b_idx].append((wx, wy))

        sy_vel, bend_x = velocity_squash_stretch(vx, vy, ax, ay)
        vis_now = visemes[fi]
        op_now = openness[fi]

        # Defaults
        pose_key = "three_quarter_r"
        scale_px = 380.0
        anchor = "center"
        eyelid_state = "open"
        blink_v = blink_vals[fi]
        gaze_x, gaze_y = 0.0, 0.0
        head_tilt = m_head["head_tilt_deg"][fi] * 0.5
        head_nod = m_head["head_nod_deg"][fi] * 0.5
        ant_l = m_ant["ant_l_deg"][fi]
        ant_r = m_ant["ant_r_deg"][fi]
        body_tilt = max(-14.0, min(14.0, 0.025 * vx + 0.005 * ax))
        torso_lean = 0.0
        squash_y = sy_vel
        arm_r_deg = 0.0
        arm_r_ext = 0.0
        leg_ext = 0.0
        wing_hz = 6.2
        wing_amp = 18.0
        basket_attached = True
        dip_px = 0.0
        sway_px = 0.0
        shadow_dict = {"strength": 0.0, "rx": 72.0, "ry": 16.0}
        pollen_arc_u = -1.0

        # ---- BEAT 1: Découverte du coquelicot (0.00–3.00s) ----
        if b_idx == 0:
            pose_key = "profile_r" if t < 2.15 else "three_quarter_r"
            scale_px = 212.0 * (1.0 - 0.12 * ue)
            wing_hz = 9.4
            wing_amp = 21.0
            body_tilt = max(-10.0, min(10.0, vy * 0.024 + vx * 0.008))
            if t >= 2.10:
                sp_u = smoothstep(2.10, 2.95, t)
                gaze_x = 0.72 * sp_u
                gaze_y = 0.22 * sp_u
                head_nod += -4.0 * sp_u
            basket_attached = True

        # ---- BEAT 2: Réaction regard & antennes (3.00–5.20s, staggered!) ----
        elif b_idx == 1:
            pose_key = "three_quarter_r"
            scale_px = 465.0 + 18.0 * ue
            wing_hz = 6.8
            wing_amp = 16.5
            # Staggered onset: gaze (3.06s) -> antennae (3.13s) -> head (3.23s) -> body lean (3.36s)
            g_u = smoothstep(3.06, 3.30, t)
            a_u = smoothstep(3.13, 3.42, t)
            h_u = smoothstep(3.23, 3.60, t)
            b_u = smoothstep(3.36, 3.80, t)
            gaze_x = 0.82 * g_u
            gaze_y = -0.18 * g_u
            ant_l += -8.0 * a_u
            ant_r += 16.0 * a_u
            head_tilt += 10.5 * h_u
            head_nod += -4.5 * h_u
            torso_lean = 6.8 * b_u
            eyelid_state = "wide" if g_u > 0.4 else "open"
            body_tilt = 2.0 * b_u

        # ---- BEAT 3: Ralentissement du vol + Vegetation Occlusion (5.20–7.70s) ----
        elif b_idx == 2:
            brake_u = smoothstep(5.90, 7.50, t)
            pose_key = "profile_r" if t < 6.05 else "three_quarter_r"
            scale_px = 278.0 + 22.0 * ue
            wing_hz = 9.4 - 3.6 * brake_u
            wing_amp = 21.0 - 3.5 * brake_u
            # Air-braking pitch flare
            body_tilt = -5.0 * (1.0 - brake_u) + 10.5 * brake_u
            torso_lean = -5.5 * brake_u
            gaze_x = 0.55
            gaze_y = 0.28 * brake_u
            head_nod += 3.0 * brake_u

        # ---- BEAT 4: Observation de la fleur (7.70–11.20s, silence + oh_gasp!) ----
        elif b_idx == 3:
            pose_key = "three_quarter_r"
            scale_px = 555.0 + 20.0 * ue
            wing_hz = 4.9
            wing_amp = 15.0
            # Quiet silence contemplation 7.70–9.20s -> inhale -> gasp at 9.30–9.72s -> happy sniff
            inhale = math.exp(-((t - 9.18) / 0.18) ** 2)
            squash_y = 1.0 + 0.032 * inhale
            if t < 9.25:
                gaze_x = 0.35 + 0.15 * math.sin(t * 1.4)
                gaze_y = -0.35
                head_tilt += 4.5
                eyelid_state = "open"
            elif t < 9.85:
                gaze_x = 0.25
                gaze_y = -0.58
                head_tilt += -5.5
                head_nod += -8.0
                ant_l += 14.0
                ant_r += 17.0
                eyelid_state = "wide"
            else:
                # Warm scent inhale (10.0–10.75s) with happy closed eyes
                sniff_u = math.sin(smoothstep(9.95, 10.75, t) * math.pi)
                eyelid_state = "closed_happy"
                if 10.05 <= t <= 10.65:
                    blink_v = 1.0
                head_tilt += 8.0 * sniff_u
                head_nod += -4.5 * sniff_u
                squash_y = 1.0 + 0.035 * sniff_u

        # ---- BEAT 5: Préparation de l'atterrissage (11.20–13.50s, sc_05 end) ----
        elif b_idx == 4:
            prep_u = smoothstep(11.80, 12.60, t)
            pose_key = "three_quarter_r" if t < 11.95 else "landing_prep"
            scale_px = 235.0 + 78.0 * ue
            wing_hz = 7.4 - 2.6 * prep_u
            wing_amp = 19.5 - 3.0 * prep_u
            leg_ext = 0.85 * prep_u
            body_tilt = max(-8.0, min(8.0, vy * 0.018 + 3.0 * prep_u))
            gaze_x = 0.45
            gaze_y = 0.62 * prep_u
            head_nod += 7.0 * prep_u

        # ---- BEAT 6: Pose naturelle (13.50–15.10s, sc_06 start) ----
        elif b_idx == 5:
            anchor = "foot"
            scale_px = 315.0
            if t < 13.72:
                pose_key = "landing_prep"
                u_app = (t - 13.50) / 0.22
                leg_ext = 0.85 * (1.0 - u_app)
                wing_hz = 4.6
                wing_amp = 14.0
                dist_p = max(0.0, 32.0 * (1.0 - u_app))
            else:
                u_td = (t - 13.72) / 1.38
                pose_key = "landing_prep" if t < 14.12 else "three_quarter_r"
                wing_hz = max(0.0, 3.6 * (1.0 - smoothstep(0.0, 0.45, u_td)))
                wing_amp = 10.0 * (1.0 - smoothstep(0.0, 0.45, u_td))
                # Volume-preserving touchdown squash & elastic rebound
                squash_y = 1.0 - 0.105 * math.exp(-u_td * 4.8) * math.sin(u_td * math.pi * 2.4)
                dist_p = 0.0
            p_res = petal_sp.step(dist_to_petal_px=dist_p, vy_px_s=vy if t < 13.75 else 0.0, vx_px_s=vx, weight_factor=1.05, dt=dt)
            dip_px = float(p_res["dip_px"])
            sway_px = float(p_res["sway_px"])
            shadow_dict = compute_contact_shadow(vy, dist_p, max_dist_px=180.0)
            eyelid_state = "closed_happy" if t >= 13.90 else "open"
            gaze_x, gaze_y = 0.40, 0.35

        # ---- BEAT 7: Réaction du pétale au poids (15.10–17.10s, tight macro!) ----
        elif b_idx == 6:
            anchor = "foot"
            pose_key = "three_quarter_r"
            scale_px = 322.0
            wing_hz = 0.0
            wing_amp = 0.0
            # Playful weight settle pulse around 15.30–16.20s drives petal dip >= 12 px
            bounce_load = 1.28 + 0.32 * math.exp(-((t - 15.55) / 0.28) ** 2)
            p_res = petal_sp.step(dist_to_petal_px=0.0, vy_px_s=110.0 if 15.35 <= t <= 15.48 else 0.0, vx_px_s=8.0 * math.sin(t * 4.0), weight_factor=bounce_load, dt=dt)
            dip_px = float(p_res["dip_px"])
            sway_px = float(p_res["sway_px"])
            beat7_dips.append(dip_px)
            shadow_dict = compute_contact_shadow(0.0, 0.0, max_dist_px=180.0)
            squash_y = 1.0 - 0.045 * math.exp(-((t - 15.55) / 0.25) ** 2)
            gaze_x, gaze_y = 0.35, 0.65
            head_nod += 8.0 * math.sin(u * math.pi)
            eyelid_state = "open" if t < 16.3 else "closed_happy"

        # ---- BEAT 8: Récolte du pollen (17.10–21.10s, forage_reach + continuous basket!) ----
        elif b_idx == 7:
            anchor = "foot"
            pose_key = "forage_reach"
            basket_attached = True
            scale_px = 320.0
            wing_hz = 0.0
            wing_amp = 0.0
            p_res = petal_sp.step(dist_to_petal_px=0.0, vy_px_s=0.0, vx_px_s=vx, weight_factor=0.98 + 0.08 * math.sin(u * math.tau), dt=dt)
            dip_px = float(p_res["dip_px"])
            sway_px = float(p_res["sway_px"])
            shadow_dict = compute_contact_shadow(0.0, 0.0, max_dist_px=180.0)
            scoop = math.sin(max(0.0, min(1.0, (u - 0.10) / 0.80)) * math.pi * 2.5)
            torso_lean = 8.5 * math.sin(min(1.0, u * 1.4) * math.pi * 0.5)
            arm_r_deg = -15.0 + 14.0 * scoop
            arm_r_ext = 0.65 + 0.28 * max(0.0, scoop)
            head_nod += 9.5 * math.sin(u * math.pi)
            gaze_x, gaze_y = 0.68, 0.42
            eyelid_state = "closed_happy" if u > 0.65 else "open"
            pollen_arc_u = (u - 0.12) / 0.78 if 0.12 <= u <= 0.90 else -1.0

        # ---- BEAT 9: Émerveillement (21.10–25.30s, 85mm bokeh CU + 2.777s speech!) ----
        elif b_idx == 8:
            pose_key = "three_quarter_r"
            basket_attached = True
            scale_px = 575.0 + 16.0 * ue
            wing_hz = 4.6
            wing_amp = 14.0
            # Look down at brimming basket (21.10–21.45s), then beam warmly during speech & joy hold
            if t < 21.45:
                gaze_x, gaze_y = 0.20, 0.68
                head_nod += 7.5
                eyelid_state = "wide"
            elif t < 24.15:
                gaze_x = 0.25 + 0.12 * math.sin(t * 2.2)
                gaze_y = -0.32
                head_tilt += -6.0 + 2.5 * math.sin(t * 3.1) * max(0.2, op_now)
                head_nod += -5.5 * max(0.3, op_now)
                eyelid_state = "closed_happy" if op_now < 0.25 else "wide"
                ant_l += 10.0 * max(0.3, op_now)
                ant_r += 13.0 * max(0.3, op_now)
            else:
                # 1.22s joyful contemplation margin before takeoff
                gaze_x, gaze_y = 0.35, -0.25
                head_tilt += -5.0
                eyelid_state = "closed_happy"
                squash_y = 1.02 + 0.015 * math.sin((t - 24.08) * 3.0)

        # ---- BEAT 10: Décollage (25.30–29.00s, crouch -> push -> petal rebound -> takeoff arc) ----
        else:
            pose_key = "three_quarter_r" if t < 26.55 else "profile_r"
            basket_attached = True
            crouch_u = math.exp(-((t - 25.58) / 0.16) ** 2)
            push_u = math.exp(-((t - 25.88) / 0.14) ** 2)
            fly_u = smoothstep(25.75, 28.15, t)
            scale_px = max(78.0, 215.0 * (1.0 - 0.58 * fly_u))
            squash_y = 1.0 - 0.12 * crouch_u + 0.09 * push_u
            wing_hz = 4.2 + 7.2 * smoothstep(25.65, 26.25, t)
            wing_amp = 14.0 + 8.5 * smoothstep(25.65, 26.25, t)
            body_tilt = 6.0 * crouch_u + max(-12.0, min(10.0, vy * 0.022)) * smoothstep(25.75, 26.35, t)
            gaze_x, gaze_y = 0.65, -0.30 * smoothstep(25.70, 26.50, t)
            eyelid_state = "closed_happy" if t < 26.10 else "open"

            # Petal rebounds upward once Lili lifts off at t=25.75s!
            dist_up = 0.0 if t < 25.75 else (t - 25.75) * 260.0
            p_res = petal_sp.step(dist_to_petal_px=dist_up, vy_px_s=0.0, vx_px_s=0.0, weight_factor=1.0, dt=dt)
            dip_px = float(p_res["dip_px"])
            sway_px = float(p_res["sway_px"])
            shadow_dict = compute_contact_shadow(vy, dist_up, max_dist_px=180.0)

        # Basket fill progresses smoothly 0.15 -> 0.90 during Beat 8
        fill_delta = 0.0
        if b_idx == 7 and 0.12 <= u <= 0.88:
            total_fill_frames = max(1, int(round((0.88 - 0.12) * (b_def["f1"] - b_def["f0"]))))
            fill_delta = (0.90 - 0.15) / float(total_fill_frames)
        b_phys = basket_sp.step(ax_px_s2=ax, ay_px_s2=ay, fill_delta=fill_delta, dt=dt)
        if b_idx >= 8:
            basket_sp.pollen_fill = 0.90
            b_phys["pollen_fill"] = 0.90

        # Secondary overlap springs
        hat_dy = sp_hat_y.step(-0.016 * vy - 0.0018 * ay, dt)
        hat_r = sp_hat_r.step(-0.24 * (body_tilt + torso_lean) - 0.010 * vx, dt)
        flw_r = sp_flw.step(hat_r * 1.35 - 0.014 * vx + 1.8 * math.sin(t * 2.1), dt)
        bp_dy = sp_bp_y.step(-0.018 * vy - 0.0020 * ay, dt)
        bp_r = sp_bp_r.step(-0.28 * (body_tilt + torso_lean) - 0.012 * vx, dt)

        wing_phase += wing_hz * dt * math.tau
        if wing_hz <= 0.15:
            w_up, w_lo, w_cam, w_blur = -11.0, -7.0, 0.0, 0.0
        else:
            w_up = wing_amp * math.sin(wing_phase)
            w_lo = (wing_amp * 0.78) * math.sin(wing_phase - 0.56)
            w_cam = -3.2 * math.cos(wing_phase) * (wing_amp / 20.0)
            w_blur = min(1.0, max(0.0, (wing_hz - 5.8) / 7.2) * (0.35 + 0.65 * abs(math.cos(wing_phase))))

        pose_dict = {
            "pose_key": pose_key,
            "scale_px": float(scale_px),
            "facing": 1.0,
            "frame_idx": fi,
            "acting_step_frames": 2,
            "body_tilt_deg": float(body_tilt),
            "torso_lean_deg": float(torso_lean),
            "squash_y": float(max(0.85, min(1.15, squash_y))),
            "breath": float(m_breath[fi]),
            "torso_bend_x": float(bend_x),
            "head_tilt_deg": float(head_tilt),
            "head_nod_deg": float(head_nod),
            "gaze_x": float(max(-1.0, min(1.0, gaze_x))),
            "gaze_y": float(max(-1.0, min(1.0, gaze_y))),
            "blink_amt": float(max(0.0, min(1.0, blink_v))),
            "eyelid_state": eyelid_state,
            "mouth_viseme": vis_now,
            "ant_l_deg": float(ant_l),
            "ant_r_deg": float(ant_r),
            "wing_up_deg": float(w_up),
            "wing_lo_deg": float(w_lo),
            "wing_blur": float(w_blur),
            "wing_camber": float(w_cam),
            "arm_r_deg": float(arm_r_deg),
            "arm_r_extend": float(arm_r_ext),
            "leg_l_extend": float(leg_ext),
            "leg_r_extend": float(leg_ext),
            "hat_bounce_dy": float(max(-14.0, min(14.0, hat_dy))),
            "hat_tilt_deg": float(max(-14.0, min(14.0, hat_r))),
            "hat_flower_sway_deg": float(max(-20.0, min(20.0, flw_r))),
            "backpack_bounce_dy": float(max(-14.0, min(14.0, bp_dy))),
            "backpack_tilt_deg": float(max(-14.0, min(14.0, bp_r))),
            "basket_attached": bool(basket_attached),
            "basket_tilt_deg": float(b_phys["basket_tilt_deg"]),
            "basket_dy": float(b_phys["basket_dy"]),
            "pollen_fill": float(b_phys["pollen_fill"]),
        }

        frames_plan.append({
            "fi": fi,
            "t": t,
            "b_idx": b_idx,
            "u": u,
            "ue": ue,
            "wx": float(wx),
            "wy": float(wy),
            "anchor": anchor,
            "dip_px": float(dip_px),
            "sway_px": float(sway_px),
            "shadow": shadow_dict,
            "pollen_arc_u": float(pollen_arc_u),
            "pose": pose_dict,
        })

    per_beat_jerk = [round(compute_max_jerk(tr), 5) for tr in beat_trajs]
    return {
        "frames": frames_plan,
        "per_beat_jerk": per_beat_jerk,
        "max_jerk": max(per_beat_jerk) if per_beat_jerk else 0.0,
        "beat7_peak_petal_dip_px": round(max(beat7_dips) if beat7_dips else 0.0, 4),
        "blink_times_s": m_blink["blink_centers_s"],
        "blink_interval_std_s": m_blink["blink_interval_std_s"],
    }


# ---------------------------------------------------------------------------
# Per-Beat Parallel Renderer
# ---------------------------------------------------------------------------

def _render_beat_worker(task: dict[str, Any]) -> dict[str, Any]:
    global _WORKER_RIG, _WORKER_PLATES
    if _WORKER_RIG is None or _WORKER_PLATES is None:
        _init_worker()
    rig = _WORKER_RIG
    pl = _WORKER_PLATES

    b_idx = int(task["b_idx"])
    b_def = BEATS_DEF[b_idx]
    plan_slice: list[dict[str, Any]] = task["frames"]
    out_mkv = Path(task["cache_mkv"])
    out_mkv.parent.mkdir(parents=True, exist_ok=True)
    tmp_mkv = out_mkv.with_suffix(".tmp.mkv")

    clouds_day = [
        SoftCloud(260.0, 130.0, 380.0, 82.0, 16.0, 0.14),
        SoftCloud(1020.0, 110.0, 420.0, 92.0, 12.0, 0.12),
        SoftCloud(1600.0, 152.0, 320.0, 74.0, 19.0, 0.13),
    ]
    clouds_gold = [
        SoftCloud(240.0, 132.0, 400.0, 88.0, 15.0, 0.16, tint=(1.0, 0.92, 0.78)),
        SoftCloud(1080.0, 115.0, 430.0, 94.0, 11.5, 0.14, tint=(1.0, 0.89, 0.74)),
    ]
    swallows = [(320.0, 168.0, 34.0, 0.78, 0.2), (378.0, 192.0, 31.0, 0.64, 1.5), (1460.0, 148.0, 28.0, 0.58, 2.7)]

    P6_LIP_XY = (852.0, 742.0)
    P6_STAMEN_XY = (946.0, 622.0)

    # Open lossless FFV1 pipe inside mkv container for exact bit-identical multi-worker assembly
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
    dips_local: list[float] = []
    t0 = time.perf_counter()

    try:
        for item in plan_slice:
            fi = int(item["fi"])
            t = float(item["t"])
            u = float(item["u"])
            ue = float(item["ue"])
            wx, wy = float(item["wx"]), float(item["wy"])
            dip_px = float(item["dip_px"])
            sway_px = float(item["sway_px"])
            dips_local.append(dip_px)
            sh = item["shadow"]
            pose = LiliPoseV8(**item["pose"])

            # ---------------- B1: Découverte du coquelicot ----------------
            if b_idx == 0:
                pan_x = -24.0 + ue * 52.0
                frame = render_living_plate(pl["bg_hills"], pl["dp_hills"], t, pan_x=pan_x, pan_y=4.0 - 8.0 * ue, zoom=1.04 + 0.03 * ue, wind_amp_px=2.8, sky_cutoff_y=0.38)
                draw_soft_clouds(frame, t, clouds_day, pan_x=pan_x)
                add_water_glints(frame, pl["river_mask"], t)
                draw_swallows(frame, t, swallows)
                rig.composite_onto(frame, pose, wx, wy, env_light=LIGHT_MORNING_HILLS)
                add_directional_sun_haze(frame, (0.80, 0.14), (1.0, 0.94, 0.78), 0.055)
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=10, seed=101, wind_vx=28.0)
                frame = apply_cinema_grade(frame, fi, mood="morning_hills")

            # ---------------- B2: Réaction regard & antennes ----------------
            elif b_idx == 1:
                pan_x = -12.0 + ue * 24.0
                frame = render_living_plate(pl["bg_b2"], pl["dp_b2"], t, pan_x=pan_x, zoom=1.04 + 0.02 * ue, wind_amp_px=2.8, sky_cutoff_y=0.34)
                draw_soft_clouds(frame, t, clouds_day, pan_x=pan_x)
                rig.composite_onto(frame, pose, wx, wy, env_light=LIGHT_POPPY_DAY)
                add_directional_sun_haze(frame, (0.18, 0.14), (1.0, 0.92, 0.72), 0.055)
                draw_subtle_petals_and_pollen(frame, t, kind="petals", count=9, seed=202, wind_vx=30.0)
                frame = apply_cinema_grade(frame, fi, mood="poppy_day")

            # ---------------- B3: Ralentissement + Vegetation Occlusion ----------------
            elif b_idx == 2:
                pan_x = -34.0 + ue * 72.0
                frame = render_living_plate(pl["bg_b3"], pl["dp_b3"], t, pan_x=pan_x, pan_y=6.0 - 6.0 * ue, zoom=1.05 + 0.03 * ue, wind_amp_px=4.8, sky_cutoff_y=0.34)
                draw_soft_clouds(frame, t, clouds_day, pan_x=pan_x)
                veg = [
                    VegetationLayer(rgba=pl["fg_pop_behind"], cx=1260.0 - pan_x * 0.5, cy=810.0, target_w=340.0, z_depth=0.60, sway_amp_deg=2.4, phase=0.2),
                    VegetationLayer(rgba=pl["fg_pop_front_1"], cx=1120.0 - ue * 380.0, cy=770.0, target_w=430.0, z_depth=1.55, sway_amp_deg=3.0, phase=1.1),
                    VegetationLayer(rgba=pl["fg_pop_front_2"], cx=210.0 - ue * 180.0, cy=H - 42.0, target_w=410.0, z_depth=1.80, sway_amp_deg=2.8, phase=2.0),
                ]
                composite_with_vegetation_occlusion(frame, rig, pose, (wx, wy), lili_z=1.10, vegetation=veg, t=t, env_light=LIGHT_POPPY_DAY)
                add_directional_sun_haze(frame, (0.20, 0.14), (1.0, 0.92, 0.72), 0.055)
                draw_subtle_petals_and_pollen(frame, t, kind="petals", count=13, seed=303, wind_vx=42.0)
                frame = apply_cinema_grade(frame, fi, mood="poppy_day")

            # ---------------- B4: Observation (silence + oh_gasp) ----------------
            elif b_idx == 3:
                pan_x = (ue - 0.5) * 18.0
                frame = render_living_plate(pl["bg_b4_bokeh"], pl["dp_flat"], t, pan_x=pan_x, zoom=1.02 + 0.04 * ue, wind_amp_px=1.6, sky_cutoff_y=0.05)
                veg_b4 = [
                    VegetationLayer(rgba=pl["fg_pop_bokeh_r"], cx=W - 180.0 - pan_x * 1.1, cy=H - 95.0, target_w=460.0, z_depth=1.60, sway_amp_deg=2.0, phase=0.7),
                ]
                composite_with_vegetation_occlusion(frame, rig, pose, (wx, wy), lili_z=1.0, vegetation=veg_b4, t=t, env_light=LIGHT_POPPY_CLOSEUP)
                add_directional_sun_haze(frame, (0.14, 0.12), (1.0, 0.90, 0.68), 0.068)
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=9, seed=404, wind_vx=20.0)
                frame = apply_cinema_grade(frame, fi, mood="poppy_day")

            # ---------------- B5: Préparation atterrissage (landing_prep) ----------------
            elif b_idx == 4:
                pan_x = -12.0 + ue * 22.0
                frame = render_living_plate(pl["bg_b5"], pl["dp_b5"], t, pan_x=pan_x, pan_y=-8.0 + 14.0 * ue, zoom=1.03 + 0.04 * ue, wind_amp_px=2.2, sky_cutoff_y=0.16)
                rig.composite_onto(frame, pose, wx, wy, env_light=LIGHT_POPPY_DAY)
                add_directional_sun_haze(frame, (0.16, 0.12), (1.0, 0.90, 0.68), 0.055)
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=9, seed=505, wind_vx=22.0)
                frame = apply_cinema_grade(frame, fi, mood="poppy_day")

            # ---------------- B6 / B7 / B8: Hero Painted Poppy (Touchdown, Petal Dip, Pollen Harvest) ----------------
            elif b_idx in (5, 6, 7):
                if b_idx == 5:
                    pan_x = -6.0 + ue * 6.0
                    zoom_cur = 1.02 + 0.02 * ue
                    pan_y_cur = 0.0
                elif b_idx == 6:
                    # Tight macro zoom centered on Lili's boots & flexing painted petal bowl!
                    pan_x = 85.0
                    pan_y_cur = -110.0
                    zoom_cur = 1.24 + 0.04 * math.sin(u * math.pi)
                else:
                    pan_x = 2.0 + ue * 10.0
                    pan_y_cur = -12.0
                    zoom_cur = 1.04 + 0.02 * ue

                dp_p6 = pl["dp_p6"]
                base_p6 = render_living_plate(pl["bg_p6"], dp_p6, t, pan_x=pan_x, pan_y=pan_y_cur, zoom=zoom_cur, wind_amp_px=1.9, sky_cutoff_y=0.05)

                d_lip = float(dp_p6[min(H - 1, int(P6_LIP_XY[1])), min(W - 1, int(P6_LIP_XY[0]))])
                d_st = float(dp_p6[min(H - 1, int(P6_STAMEN_XY[1])), min(W - 1, int(P6_STAMEN_XY[0]))])
                lip_x = (P6_LIP_XY[0] - W * 0.5) * zoom_cur + W * 0.5 + pan_x * (0.20 + 0.92 * d_lip)
                lip_y = (P6_LIP_XY[1] - H * 0.5) * zoom_cur + H * 0.5 + pan_y_cur * (0.20 + 0.78 * d_lip) + dip_px
                stamen_x = (P6_STAMEN_XY[0] - W * 0.5) * zoom_cur + W * 0.5 + pan_x * (0.20 + 0.92 * d_st)
                stamen_y = (P6_STAMEN_XY[1] - H * 0.5) * zoom_cur + H * 0.5 + pan_y_cur * (0.20 + 0.78 * d_st) + dip_px * 0.55

                frame = apply_petal_deflection(base_p6, (lip_x, lip_y - dip_px + 8.0), dip_px=dip_px, sway_px=sway_px, radius_x=235.0, radius_y=120.0)

                draw_x = (wx - W * 0.5) * zoom_cur + W * 0.5 + pan_x * (0.20 + 0.92 * d_lip)
                draw_y = (wy - H * 0.5) * zoom_cur + H * 0.5 + pan_y_cur * (0.20 + 0.78 * d_lip) + dip_px
                pose.scale_px = float(pose.scale_px * zoom_cur)

                telem = rig.composite_onto(
                    frame,
                    pose,
                    draw_x,
                    draw_y,
                    anchor="foot",
                    contact_shadow_strength=float(sh["strength"]),
                    contact_shadow_rx=float(sh["rx"] * zoom_cur),
                    contact_shadow_ry=float(sh["ry"] * zoom_cur),
                    env_light=LIGHT_POPPY_CLOSEUP,
                )
                basket_areas.append(int(telem.get("basket_alpha_area", 0)))

                if b_idx == 7 and item["pollen_arc_u"] >= 0.0:
                    # Target exact world coordinate of the woven basket rim from rig telemetry
                    bsk_box = telem.get("part_bboxes_1024", {}).get("basket")
                    sb = telem.get("subject_bbox", [0, 0, 0, 0])
                    if bsk_box and (sb[2] > sb[0]):
                        # Approximate basket world center near Lili's right paw
                        tgt_xy = (draw_x + 48.0 * zoom_cur, draw_y - 68.0 * zoom_cur)
                    else:
                        tgt_xy = (draw_x + 46.0 * zoom_cur, draw_y - 64.0 * zoom_cur)
                    draw_pollen_sprinkle_particles(frame, (stamen_x, stamen_y), tgt_xy, float(item["pollen_arc_u"]), t, n_grains=14)

                add_directional_sun_haze(frame, (0.14, 0.10), (1.0, 0.90, 0.64), 0.058)
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=10, seed=606 + b_idx, wind_vx=20.0)
                frame = apply_cinema_grade(frame, fi, mood="poppy_day")

            # ---------------- B9: Émerveillement (85mm Bokeh CU + Speech) ----------------
            elif b_idx == 8:
                pan_x = -8.0 + ue * 18.0
                frame = render_living_plate(pl["bg_b9_bokeh"], pl["dp_flat"], t, pan_x=pan_x, zoom=1.02 + 0.03 * ue, wind_amp_px=1.5, sky_cutoff_y=0.05)
                veg_b9 = [
                    VegetationLayer(rgba=pl["fg_pop_b9_edge"], cx=W - 145.0 - pan_x * 1.1, cy=H - 90.0, target_w=420.0, z_depth=1.60, sway_amp_deg=1.8, phase=0.5),
                ]
                composite_with_vegetation_occlusion(frame, rig, pose, (wx, wy), lili_z=1.0, vegetation=veg_b9, t=t, env_light=LIGHT_POPPY_CLOSEUP)
                add_directional_sun_haze(frame, (0.14, 0.12), (1.0, 0.90, 0.66), 0.068)
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=9, seed=909, wind_vx=18.0)
                frame = apply_cinema_grade(frame, fi, mood="poppy_day")

            # ---------------- B10: Décollage (Medium -> Wide Pull-Back + Breathing Tail) ----------------
            else:
                pan_x = 14.0 - ue * 28.0
                zoom_cur = 1.12 - 0.10 * ue
                frame = render_living_plate(pl["bg08"], pl["dp08"], t, pan_x=pan_x, pan_y=6.0 - ue * 10.0, zoom=zoom_cur, wind_amp_px=3.6, sky_cutoff_y=0.38)
                draw_soft_clouds(frame, t, clouds_gold, pan_x=pan_x)
                draw_swallows(frame, t, swallows)

                # Localized rebound on the giant painted poppy in bg08 as Lili launches
                pop_xy = (0.42 * W + pan_x * 0.6, 0.78 * H)
                frame = apply_petal_deflection(frame, pop_xy, dip_px=dip_px, sway_px=sway_px, radius_x=175.0, radius_y=88.0)

                if wx < W + 150.0:
                    rig.composite_onto(
                        frame,
                        pose,
                        wx,
                        wy + dip_px * (1.0 - smoothstep(25.75, 26.25, t)),
                        contact_shadow_strength=float(sh["strength"]),
                        contact_shadow_rx=float(sh["rx"]),
                        contact_shadow_ry=float(sh["ry"]),
                        env_light=LIGHT_GOLDEN_HOUR,
                    )
                add_directional_sun_haze(frame, (0.72, 0.30), (1.0, 0.86, 0.58), 0.075)
                draw_subtle_petals_and_pollen(frame, t, kind="petals", count=11, seed=1010, wind_vx=32.0)
                frame = apply_cinema_grade(frame, fi, mood="golden_hour")

            u8 = np.clip(frame * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
            proc.stdin.write(u8.tobytes())

        proc.stdin.close()
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"FFmpeg FFV1 cache encode failed for {b_def['id']} (rc={rc})")
        os.replace(tmp_mkv, out_mkv)
    finally:
        if proc.poll() is None:
            try:
                proc.stdin.close()
            except Exception:
                pass
            proc.terminate()
            proc.wait(timeout=5)
        if tmp_mkv.exists():
            try:
                tmp_mkv.unlink()
            except OSError:
                pass

    elapsed = round(time.perf_counter() - t0, 2)
    gc.collect()
    return {
        "b_idx": b_idx,
        "id": b_def["id"],
        "n_frames": len(plan_slice),
        "elapsed_s": elapsed,
        "peak_dip_px": round(max(dips_local) if dips_local else 0.0, 4),
        "min_basket_alpha_area": min(basket_areas) if basket_areas else 0,
        "basket_continuity": (
            sum(1 for a in basket_areas if a > 0) / float(len(basket_areas))
            if basket_areas else 1.0
        ),
    }


def _is_beat_cached(b_def: dict[str, Any], ckpt: dict[str, Any], code_hash: str) -> bool:
    bid = b_def["id"]
    entry = ckpt.get("beats", {}).get(bid)
    if not entry or entry.get("status") != "validated" or entry.get("code_hash") != code_hash:
        return False
    mkv = CACHE_DIR / f"{bid}.mkv"
    if not mkv.exists() or mkv.stat().st_size < 16384:
        return False
    try:
        raw = subprocess.check_output(
            ["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
             "-show_entries", "stream=nb_read_frames", "-of", "default=noprint_wrappers=1:nokey=1", str(mkv)],
            text=True, encoding="utf-8",
        ).strip()
        return int(raw) == (b_def["f1"] - b_def["f0"])
    except Exception:
        return False


def _assemble_outputs(audio: dict[str, Any]) -> None:
    MASTERS_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)

    concat_all = TMP_DIR / "concat_all.txt"
    concat_sc05 = TMP_DIR / "concat_sc05.txt"
    concat_sc06 = TMP_DIR / "concat_sc06.txt"

    def _lines(indices: range) -> str:
        return "\n".join(f"file '{(CACHE_DIR / (BEATS_DEF[i]['id'] + '.mkv')).as_posix()}'" for i in indices)

    concat_all.write_text(_lines(range(10)), encoding="utf-8")
    concat_sc05.write_text(_lines(range(0, 5)), encoding="utf-8")
    concat_sc06.write_text(_lines(range(5, 10)), encoding="utf-8")

    # 1. Silent Master (-an, 0 audio streams)
    tmp_silent = OUT_SILENT_MP4.with_suffix(".tmp.mp4")
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "concat", "-safe", "0", "-i", str(concat_all),
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-an", "-movflags", "+faststart",
        str(tmp_silent),
    ], check=True)
    os.replace(tmp_silent, OUT_SILENT_MP4)

    # 2. Audio Master (AAC 48 kHz stereo lang=fra, reusing exact Silent video stream for frame-exact parity!)
    tmp_audio = OUT_AUDIO_MP4.with_suffix(".tmp.mp4")
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(OUT_SILENT_MP4),
        "-i", str(audio["master_wav"]),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-metadata:s:a:0", "language=fra",
        "-shortest", "-movflags", "+faststart",
        str(tmp_audio),
    ], check=True)
    os.replace(tmp_audio, OUT_AUDIO_MP4)

    # 3. Clean sc_05 & sc_06 Handoff Segments for M5 Full Film
    for ctxt, wav_p, out_mp4 in (
        (concat_sc05, audio["wav_sc05"], PILOT_DIR / "sc_05_handoff_v8.mp4"),
        (concat_sc06, audio["wav_sc06"], PILOT_DIR / "sc_06_handoff_v8.mp4"),
    ):
        tmp_h = out_mp4.with_suffix(".tmp.mp4")
        subprocess.run([
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", str(ctxt),
            "-i", str(wav_p),
            "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
            "-crf", "15", "-preset", "medium", "-pix_fmt", "yuv420p",
            "-r", str(FPS), "-fps_mode", "cfr",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
            "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
            "-metadata:s:a:0", "language=fra",
            "-shortest", "-movflags", "+faststart",
            str(tmp_h),
        ], check=True)
        os.replace(tmp_h, out_mp4)


def _save_10_beats_strip(video_path: Path, out_jpg: Path) -> None:
    cap = cv2.VideoCapture(str(video_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    tw, th = 480, 270
    cols, rows = 5, 2
    sheet = Image.new("RGB", (cols * tw + 24, rows * (th + 34) + 52), (18, 16, 14))
    dr = ImageDraw.Draw(sheet)
    try:
        fh = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 22)
        fl = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 14)
    except OSError:
        fh = fl = ImageFont.load_default()

    dr.text((14, 10), "PILOTE COQUELICOTS V8 — 10 ETAPES NARRATIVES (29.0 s / 870 f, sc_05 B1-5 | sc_06 B6-10)", font=fh, fill=(255, 236, 184))
    for idx, b in enumerate(BEATS_DEF):
        # Sample moment that shows the signature action of each beat clearly
        sample_offsets = {
            0: 0.55, 1: 0.45, 2: 0.52, 3: 0.52, 4: 0.68,
            5: 0.50, 6: 0.35, 7: 0.55, 8: 0.42, 9: 0.38,
        }
        ts = b["start_s"] + sample_offsets[idx] * (b["end_s"] - b["start_s"])
        fi = min(max(0, int(round(ts * fps))), max(0, total - 1))
        cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
        ok, bgr = cap.read()
        if not ok:
            continue
        rgb = cv2.cvtColor(cv2.resize(bgr, (tw, th), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
        x = 12 + (idx % cols) * tw
        y = 50 + (idx // cols) * (th + 34)
        dr.text((x + 4, y + 4), f"{b['id']} ({b['segment']}) {b['name']} [{ts:.1f}s]", font=fl, fill=(242, 226, 194))
        sheet.paste(Image.fromarray(rgb), (x, y + 26))
    cap.release()
    sheet.save(out_jpg, format="JPEG", quality=92)


def main() -> int:
    parser = argparse.ArgumentParser(description="Render Poppy Pilot V8 (29.0 s, 10 Beats, Dual Audio+Silent)")
    parser.add_argument("--workers", type=int, default=None, help="Bounded CPU workers (<= 5)")
    parser.add_argument("--force", action="store_true", help="Ignore checkpoint and re-render all 10 beats")
    args = parser.parse_args()

    workers = get_bounded_workers(args.workers)
    code_hash = compute_code_hash()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    PILOT_DIR.mkdir(parents=True, exist_ok=True)

    print(f"=== POPPY PILOT V8 (29.0s / 870f) | workers={workers} (<=5) ===", flush=True)
    t_start = time.perf_counter()

    audio = build_pilot_v8_audio_and_visemes()
    print(
        f"[AUDIO V8] -16.0 LUFS | gasp={audio['gasp_window_s']} | wonder={audio['wonder_window_s']} "
        f"| lag={audio['lip_sync_lag_frames']}f | silent_closed={audio['silent_mouth_closed_ratio']}",
        flush=True,
    )

    choreo = build_full_choreography(audio["visemes"], audio["openness"])

    ckpt: dict[str, Any] = {"schema_version": "v8_pilot.1", "code_hash": code_hash, "beats": {}}
    if CHECKPOINT_PATH.exists() and not args.force:
        try:
            ckpt = json.loads(CHECKPOINT_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    ckpt["code_hash"] = code_hash
    ckpt.setdefault("beats", {})

    pending_tasks: list[dict[str, Any]] = []
    beat_stats: dict[int, dict[str, Any]] = {}
    for idx, b in enumerate(BEATS_DEF):
        bid = b["id"]
        if not args.force and _is_beat_cached(b, ckpt, code_hash):
            print(f"[RESUME SKIP] {bid} ({b['name']}) already validated.", flush=True)
            beat_stats[idx] = ckpt["beats"][bid].get("stats", {})
        else:
            pending_tasks.append({
                "b_idx": idx,
                "frames": choreo["frames"][b["f0"]:b["f1"]],
                "cache_mkv": str(CACHE_DIR / f"{bid}.mkv"),
            })

    if pending_tasks:
        with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker) as ex:
            futs = {ex.submit(_render_beat_worker, t): t["b_idx"] for t in pending_tasks}
            for fut in as_completed(futs):
                res = fut.result()
                b_idx = int(res["b_idx"])
                bid = BEATS_DEF[b_idx]["id"]
                beat_stats[b_idx] = res
                ckpt["beats"][bid] = {
                    "status": "validated",
                    "code_hash": code_hash,
                    "stats": res,
                    "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                }
                write_checkpoint_atomic(ckpt)
                print(
                    f"[BEAT DONE] {bid} ({res['n_frames']}f in {res['elapsed_s']}s) "
                    f"| dip={res['peak_dip_px']}px | basket_min={res['min_basket_alpha_area']}",
                    flush=True,
                )

    print("[ASSEMBLE] Encoding Audio, Silent, and sc_05/sc_06 handoff masters...", flush=True)
    _assemble_outputs(audio)
    _save_10_beats_strip(OUT_SILENT_MP4, BEATS_STRIP_PATH)

    # Assemble canonical telemetry for qa_pilot_v8.py
    beats_tel: list[dict[str, Any]] = []
    for idx, b in enumerate(BEATS_DEF):
        st = beat_stats.get(idx, {})
        b_entry = {
            "id": b["id"],
            "name": b["name"],
            "segment": b["segment"],
            "shot_type": b["shot"],
            "start_s": b["start_s"],
            "end_s": b["end_s"],
            "start_frame": b["f0"],
            "end_frame": b["f1"] - 1,
            "max_jerk_px_f3": choreo["per_beat_jerk"][idx],
        }
        if idx == 6:
            b_entry["peak_petal_dip_px"] = choreo["beat7_peak_petal_dip_px"]
        if idx == 7:
            b_entry["min_basket_alpha_area"] = st.get("min_basket_alpha_area", 0)
            b_entry["basket_continuity"] = st.get("basket_continuity", 1.0)
        beats_tel.append(b_entry)

    b8_stat = beat_stats.get(7, {})
    telemetry = {
        "schema_version": "v8_pilot_telemetry.1",
        "duration_s": DUR_S,
        "fps": FPS,
        "n_frames": N_FRAMES,
        "handoff_split_s": 13.50,
        "handoff_split_frame": SPLIT_FRAME,
        "handoff": {
            "sc_05": {
                "start_s": 0.0,
                "end_s": 13.50,
                "frames": SPLIT_FRAME,
                "beats": ["B01", "B02", "B03", "B04", "B05"],
                "video": str(PILOT_DIR / "sc_05_handoff_v8.mp4"),
                "audio": audio["wav_sc05"],
            },
            "sc_06": {
                "start_s": 13.50,
                "end_s": 29.00,
                "frames": N_FRAMES - SPLIT_FRAME,
                "beats": ["B06", "B07", "B08", "B09", "B10"],
                "video": str(PILOT_DIR / "sc_06_handoff_v8.mp4"),
                "audio": audio["wav_sc06"],
            },
        },
        "beats": beats_tel,
        "hard_cuts": HARD_CUTS,
        "fade_windows": [],
        "intentional_holds": [],
        "beat7_peak_petal_dip_px": choreo["beat7_peak_petal_dip_px"],
        "beat8_min_basket_alpha_area": int(b8_stat.get("min_basket_alpha_area", 0)),
        "beat8_basket_continuity": float(b8_stat.get("basket_continuity", 1.0)),
        "max_jerk_px_f3": choreo["max_jerk"],
        "lip_sync_lag_frames": audio["lip_sync_lag_frames"],
        "lip_sync_corr": audio["lip_sync_corr"],
        "silent_mouth_closed_ratio": audio["silent_mouth_closed_ratio"],
        "blink_times_s": choreo["blink_times_s"],
        "blink_interval_std_s": choreo["blink_interval_std_s"],
        "audio_loudness": audio["loudness"],
        "audio_placements": {
            "quiet_silence_s": [7.70, 9.20],
            "oh_gasp_s": audio["gasp_window_s"],
            "lili_emerveillement_s": audio["wonder_window_s"],
        },
        "masters": {
            "audio_mp4": str(OUT_AUDIO_MP4),
            "silent_mp4": str(OUT_SILENT_MP4),
            "beats_strip_jpg": str(BEATS_STRIP_PATH),
        },
    }
    tmp_tel = TELEMETRY_PATH.with_suffix(".json.tmp")
    tmp_tel.write_text(json.dumps(telemetry, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_tel, TELEMETRY_PATH)

    ckpt["masters_ready"] = True
    ckpt["total_elapsed_s"] = round(time.perf_counter() - t_start, 2)
    write_checkpoint_atomic(ckpt)

    print(
        f"[DONE] Pilot V8 rendered in {ckpt['total_elapsed_s']}s -> "
        f"{OUT_AUDIO_MP4.name} ({OUT_AUDIO_MP4.stat().st_size / 1e6:.2f} MB) & "
        f"{OUT_SILENT_MP4.name} ({OUT_SILENT_MP4.stat().st_size / 1e6:.2f} MB)",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
