"""
render_pilote_v7.py — Pilot V7 Cinema Edition (SC05–SC06, 32.00s, 960 frames, 1080p30 CFR)
for L'Abeille Voyageuse.

7 (+ shot/reverse-shot 5a/5b = 8) handcrafted cinematic shots:
  - P1  (00.00–04.00s, f   0..119): Golden hills & winding river (NO tree-house repeat! Seamless after SC04).
  - P2  (04.00–08.50s, f 120..254): Crane reveal over living wind-swept scarlet poppy sea (NO harsh god-rays!).
  - P3  (08.50–12.50s, f 255..374): Macro 85mm close-up "Oh… !" (real painted bokeh, NO procedural circles, gasp viseme).
  - P4  (12.50–17.00s, f 375..509): Low-angle S-curve slalom with REAL extracted painted poppy foreground occlusion!
  - P5a (17.00–20.40s, f 510..611): Cinema dialogue shot — Lili speaks with French spectral visemes!
  - P5b (20.40–24.00s, f 612..719): Cinema reverse-shot — Smiling poppies answer while Lili listens warmly!
  - P6  (24.00–28.50s, f 720..854): Grounded landing & pollen harvest on REAL painted poppy (`ghibli_bg_08.png`)
                                    with localized elastic petal bend (`cv2.remap`) & contact shadow!
  - P7  (28.50–32.00s, f 855..959): Poetic golden-hour departure arc over rainbow poppy field + breathing tail.

Produces:
  - production/v7/renders/Pilote_Coquelicots_V7_1080p30.mp4
  - production/v7/renders/pilot_v7_audio_48k.wav
  - production/v7/qa/pilot_v7_telemetry.json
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
ROOT = HERE.parents[1]
REPO = ROOT.parent

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from audio_cinema_v7 import (
    SR_48K,
    analyze_french_visemes,
    apply_fades,
    get_audio_duration_s,
    master_loudnorm_two_pass,
    pad_or_trim,
    pan_stereo,
    place_in_mix,
    read_audio_f32,
    synth_meadow_breeze_v7,
    synth_petal_rustle_v7,
    synth_soft_chime_v7,
    synth_wing_flutter_v7,
    write_wav_pcm16,
)
from lili_cinema_rig_v7 import (
    LIGHT_GOLDEN_HOUR,
    LIGHT_MORNING_HILLS,
    LIGHT_POPPY_CLOSEUP,
    LIGHT_POPPY_DAY,
    LiliCinemaRigV7,
    Spring1D,
    cel_blink_curve,
    hermite_eval,
    quantize_step,
)
from living_world_v7 import (
    FPS,
    H,
    SoftCloud,
    W,
    add_directional_sun_haze,
    add_water_glints,
    alpha_over_rgba,
    apply_cinema_grade,
    crop_1080p,
    detect_river_mask,
    draw_soft_clouds,
    draw_subtle_petals_and_pollen,
    draw_subtle_pollen_stream,
    draw_swallows,
    extract_painted_poppy_foreground,
    load_depth_map,
    load_rgb_1080p,
    load_rgba_f32,
    make_soft_bokeh_plate,
    render_living_plate,
    smootherstep,
    smoothstep,
    warp_painted_petal_dip,
)

OUT_DIR = ROOT / "production" / "v7" / "renders"
QA_DIR = ROOT / "production" / "v7" / "qa"
TMP_DIR = ROOT / "production" / "v7" / "_tmp"
OUT_MP4 = OUT_DIR / "Pilote_Coquelicots_V7_1080p30.mp4"

# Validated canonical local French voices (preserved intact, never modified!)
V4_AUDIO_DIR = ROOT / "production" / "scenes" / "pilote_coquelicots_v4" / "audio"
OH_GASP_WAV = V4_AUDIO_DIR / "lili_oh_gasp_qwen3_48k.wav"
LILI_LINE_WAV = REPO / "tts-audio-suite-studio" / "outputs_abeille_voyageuse" / "02_lili_coquelicots_emerveillement_qwen3_vd.wav"
FLEURS_WAV = V4_AUDIO_DIR / "fleurs_bienvenue_48k.wav"
BGM_SRC = ROOT / "assets" / "audio" / "bgm_meadow.mp3"

DUR_S = 32.0
N_FRAMES = int(round(DUR_S * FPS))  # 960 frames exact

# Exact dialogue timing (aligned with shot/reverse-shot P5a / P5b & P3!)
OH_GASP_T = 9.45
LILI_LINE_T = 17.35
FLEURS_LINE_T = 20.48
FLEURS_DUR_TRIM = 3.25

SHOTS = [
    ("P1_approche_crete",     0.00,  4.00,   0, 120),
    ("P2_decouverte_mer",     4.00,  8.50, 120, 255),
    ("P3_emerveillement",     8.50, 12.50, 255, 375),
    ("P4_immersion_slalom",  12.50, 17.00, 375, 510),
    ("P5a_dialogue_lili",    17.00, 20.40, 510, 612),
    ("P5b_contrechamp_fleur",20.40, 24.00, 612, 720),
    ("P6_atterrissage_butin",24.00, 28.50, 720, 855),
    ("P7_envol_horizon",     28.50, 32.00, 855, 960),
]


def build_poppy_lipsync_pair(base_rgb: np.ndarray, talk_rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Pixel-locked mouth-only graft from ghibli_bg_03_open onto ghibli_bg_03 (zero seams/flicker!)."""
    gb = cv2.cvtColor((np.clip(base_rgb, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    gt = cv2.cvtColor((np.clip(talk_rgb, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    (dx, dy), _ = cv2.phaseCorrelate(gt, gb)
    if abs(dx) < 8.0 and abs(dy) < 8.0:
        M = np.array([[1.0, 0.0, dx], [0.0, 1.0, dy]], dtype=np.float32)
        talk_al = cv2.warpAffine(talk_rgb, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
    else:
        talk_al = talk_rgb

    # Two smiling poppy faces lie inside x: 0.22..0.58, y: 0.56..0.85
    x0, y0, x1, y1 = int(W * 0.22), int(H * 0.56), int(W * 0.58), int(H * 0.85)
    b_sub = base_rgb[y0:y1, x0:x1]
    t_sub = talk_al[y0:y1, x0:x1]
    diff = np.abs(b_sub - t_sub).mean(axis=2)
    thr = max(0.08, float(np.percentile(diff, 94.0)))
    m_bin = (diff > thr).astype(np.uint8)
    m_bin = cv2.morphologyEx(m_bin, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    m_bin = cv2.morphologyEx(m_bin, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    m_full = np.zeros((H, W), dtype=np.float32)
    m_full[y0:y1, x0:x1] = m_bin.astype(np.float32)
    m_full = cv2.dilate(m_full, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (23, 23)))
    m_full = cv2.GaussianBlur(m_full, (21, 21), 5.5)[:, :, None]
    talk_locked = base_rgb * (1.0 - m_full) + talk_al * m_full
    return base_rgb, np.clip(talk_locked, 0.0, 1.0)


def build_pilot_v7_audio_and_visemes() -> dict[str, Any]:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    n_tot = int(round(DUR_S * SR_48K))

    # 1. Analyze REAL French spectral visemes from the validated WAVs
    vis_gasp, op_gasp = analyze_french_visemes(OH_GASP_WAV, OH_GASP_T, N_FRAMES, FPS, mode="gasp")
    vis_lili, op_lili = analyze_french_visemes(LILI_LINE_WAV, LILI_LINE_T, N_FRAMES, FPS, mode="speech")
    vis_flr, op_flr = analyze_french_visemes(FLEURS_WAV, FLEURS_LINE_T, N_FRAMES, FPS, mode="speech")

    lili_visemes = ["closed"] * N_FRAMES
    lili_open = [0.0] * N_FRAMES
    for fi in range(N_FRAMES):
        if op_gasp[fi] >= op_lili[fi] and op_gasp[fi] > 0.0:
            lili_visemes[fi] = vis_gasp[fi]
            lili_open[fi] = op_gasp[fi]
        elif op_lili[fi] > 0.0:
            lili_visemes[fi] = vis_lili[fi]
            lili_open[fi] = op_lili[fi]

    fleurs_talk = [op_flr[fi] > 0.16 for fi in range(N_FRAMES)]

    # 2. Build spatialized stereo audio layers (voices, subtle BGM with silence pockets, organic foley)
    vo_buf = np.zeros((n_tot, 2), dtype=np.float32)
    gasp_a, _ = read_audio_f32(OH_GASP_WAV, SR_48K)
    lili_a, _ = read_audio_f32(LILI_LINE_WAV, SR_48K)
    flr_a, _ = read_audio_f32(FLEURS_WAV, SR_48K)
    flr_a = apply_fades(pad_or_trim(flr_a, int(round(FLEURS_DUR_TRIM * SR_48K))), SR_48K, 0.02, 0.30)

    place_in_mix(vo_buf, apply_fades(gasp_a, SR_48K, 0.015, 0.06), OH_GASP_T, gain=0.95)
    # Slight warm left spatial lean for Lili in P5a (matching her left screen placement!)
    place_in_mix(vo_buf, pan_stereo(apply_fades(lili_a, SR_48K, 0.02, 0.08), -0.14), LILI_LINE_T, gain=1.06)
    # Slight warm right spatial lean for the poppy duo in P5b!
    place_in_mix(vo_buf, pan_stereo(flr_a, +0.16), FLEURS_LINE_T, gain=1.00)

    # Organic spatialized SFX & ambience
    sfx_buf = np.zeros((n_tot, 2), dtype=np.float32)
    breeze = synth_meadow_breeze_v7(DUR_S, SR_48K, seed=701)
    place_in_mix(sfx_buf, apply_fades(breeze, SR_48K, 0.5, 0.9), 0.0, gain=0.38)

    # P1 flight L -> R pan
    w1 = synth_wing_flutter_v7(3.8, 130.0, 140.0, seed=11)
    place_in_mix(sfx_buf, pan_stereo(w1, np.linspace(-0.55, 0.45, w1.shape[0])), 0.15, gain=0.72)
    # P2 glide + gentle deceleration brake
    w2 = synth_wing_flutter_v7(4.1, 138.0, 122.0, seed=12)
    place_in_mix(sfx_buf, pan_stereo(w2, np.linspace(-0.45, 0.10, w2.shape[0])), 4.15, gain=0.62)
    # P2 reveal shimmer chime (just after a brief silence breath!)
    place_in_mix(sfx_buf, synth_soft_chime_v7(2.8), 5.35, gain=0.62)
    # P4 slalom lively fluttering R->L->R
    w4 = synth_wing_flutter_v7(4.2, 142.0, 136.0, seed=14)
    p4_pan = 0.42 * np.sin(np.linspace(0.0, 2.2 * math.pi, w4.shape[0]))
    place_in_mix(sfx_buf, pan_stereo(w4, p4_pan), 12.60, gain=0.68)
    # P6 landing wing deceleration + synchronized velvet petal rustle on touchdown (t=25.45s!)
    w6 = synth_wing_flutter_v7(1.65, 136.0, 96.0, seed=16)
    place_in_mix(sfx_buf, pan_stereo(w6, np.linspace(-0.35, 0.0, w6.shape[0])), 24.00, gain=0.70)
    place_in_mix(sfx_buf, pan_stereo(synth_petal_rustle_v7(0.68, seed=21), 0.0), 25.42, gain=0.88)
    # P6 pollen harvest delicate rustle & soft crystal shimmer
    place_in_mix(sfx_buf, pan_stereo(synth_petal_rustle_v7(0.55, seed=22), 0.12), 26.65, gain=0.64)
    place_in_mix(sfx_buf, synth_soft_chime_v7(2.4, notes=[(0.0, 1046.5, 0.12), (0.14, 1318.5, 0.11), (0.28, 1568.0, 0.12)]), 26.72, gain=0.50)
    # P7 takeoff accelerating & panning away toward upper-right horizon
    w7 = synth_wing_flutter_v7(2.4, 120.0, 146.0, seed=17)
    place_in_mix(sfx_buf, pan_stereo(w7, np.linspace(-0.08, 0.65, w7.shape[0])), 28.90, gain=0.68)

    # Warm BGM with poetic silence breathing pocket before the poppy reveal + smooth voice ducking
    bgm_raw, _ = read_audio_f32(BGM_SRC, SR_48K)
    off = int(8.5 * SR_48K)
    if bgm_raw.shape[0] < off + n_tot:
        bgm_raw = np.tile(bgm_raw, (3, 1))
    bgm = bgm_raw[off:off + n_tot].copy()
    bgm = apply_fades(bgm, SR_48K, 0.70, 1.35) * 0.34

    # Ducking curve from voice energy
    v_abs = np.abs(vo_buf.mean(axis=1))
    win = int(0.22 * SR_48K)
    v_sm = np.convolve(v_abs, np.ones(win, dtype=np.float32) / float(win), mode="same")
    duck = np.where(v_sm > 0.009, 0.50, 1.0).astype(np.float32)
    # Add gentle poetic silence breath right before the poppy reveal (4.2s – 5.25s)!
    t_arr = np.arange(n_tot, dtype=np.float32) / float(SR_48K)
    breath_dip = 1.0 - 0.52 * np.exp(-((t_arr - 4.72) / 0.55) ** 2)
    duck = np.convolve(duck * breath_dip, np.ones(int(0.16 * SR_48K), dtype=np.float32) / float(int(0.16 * SR_48K)), mode="same")
    bgm *= np.clip(duck, 0.35, 1.0)[:, None]

    raw_mix = TMP_DIR / "pilot_v7_raw_mix.wav"
    master_wav = OUT_DIR / "pilot_v7_audio_48k.wav"
    combined = np.clip(bgm + sfx_buf + vo_buf, -0.96, 0.96)
    write_wav_pcm16(raw_mix, combined, SR_48K)
    loud = master_loudnorm_two_pass(raw_mix, master_wav, target_i=-16.0, target_tp=-1.0, exact_duration_s=DUR_S)
    print(f"[AUDIO V7] Mastered {master_wav.name} | I={loud['input_stats']['input_i']} -> target -16.0 LUFS | dur={loud['duration_s']:.3f}s")

    # Save split un-faded handoff audio WAVs for sc_05 (0..17.0s) and sc_06 (17.0..32.0s)
    scenes_dir = ROOT / "production" / "v7" / "scenes"
    scenes_dir.mkdir(parents=True, exist_ok=True)
    m_arr, _ = read_audio_f32(master_wav, SR_48K)
    split_s = int(round(17.0 * SR_48K))
    wav_sc05 = TMP_DIR / "sc_05_audio_48k.wav"
    wav_sc06 = TMP_DIR / "sc_06_audio_48k.wav"
    write_wav_pcm16(wav_sc05, m_arr[:split_s], SR_48K)
    write_wav_pcm16(wav_sc06, m_arr[split_s:], SR_48K)

    return {
        "master_wav": master_wav,
        "wav_sc05": wav_sc05,
        "wav_sc06": wav_sc06,
        "lili_visemes": lili_visemes,
        "lili_open": lili_open,
        "fleurs_talk": fleurs_talk,
        "loudness": loud,
    }


def _draw_wing_actor(frame: np.ndarray, rgba: np.ndarray, cx: float, cy: float,
                     target_w: float, t: float, flap_hz: float, facing: float = 1.0,
                     angle_deg: float = 0.0, tint: tuple[float, float, float] = (1.0, 1.0, 1.0)) -> None:
    flap = 0.65 + 0.35 * (math.sin(t * flap_hz * math.pi) ** 2)
    alpha_over_rgba(frame, rgba, cx, cy, target_w, angle_deg=angle_deg, sx_mult=facing * flap, sy_mult=1.0, tint=tint)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)

    print(f"=== RENDERING PILOT V7 CINEMA EDITION ({DUR_S:.2f}s, {N_FRAMES}f @ {FPS}fps) ===", flush=True)
    audio = build_pilot_v7_audio_and_visemes()
    rig = LiliCinemaRigV7()

    # Load clean hand-painted Ghibli plates & depth maps
    kf_dir = ROOT / "ghibli_film" / "keyframes"
    dp_dir = ROOT / "ghibli_film" / "depth_maps"

    bg02_full = load_rgb_1080p(kf_dir / "ghibli_bg_02.png")
    dp02_full = load_depth_map(dp_dir / "ghibli_bg_02_depth.png")
    # P1: Crop strictly to right-hand golden hills & river — ZERO tree-cottage repeat!
    bg_hills = crop_1080p(bg02_full, (0.47, 0.04, 1.00, 0.96))
    dp_hills = crop_1080p(dp02_full, (0.47, 0.04, 1.00, 0.96), interp=cv2.INTER_LINEAR)
    river_mask = detect_river_mask(bg_hills)

    bg03_raw = load_rgb_1080p(kf_dir / "ghibli_bg_03.png")
    bg03_open_raw = load_rgb_1080p(kf_dir / "ghibli_bg_03_open.png")
    bg_pop_closed, bg_pop_talk = build_poppy_lipsync_pair(bg03_raw, bg03_open_raw)
    dp_pop = load_depth_map(dp_dir / "ghibli_bg_03_depth.png")

    # P3 macro bokeh painted plate (ZERO fake procedural circle flowers!)
    bg_bokeh = make_soft_bokeh_plate(bg_pop_closed, (0.14, 0.16, 0.86, 0.86), blur_sigma=12.0, warm_glow=(0.10, 0.06, 0.02))
    # P4 low-angle lush poppy ocean crop
    bg_slalom = crop_1080p(bg_pop_closed, (0.28, 0.18, 0.99, 0.97))
    dp_slalom = crop_1080p(dp_pop, (0.28, 0.18, 0.99, 0.97), interp=cv2.INTER_LINEAR)

    # P5a / P5b shot & reverse-shot framing crops
    p5a_box = (0.04, 0.06, 0.92, 0.94)
    p5b_box = (0.12, 0.24, 0.72, 0.88)
    bg_p5a_closed = crop_1080p(bg_pop_closed, p5a_box)
    bg_p5a_talk = crop_1080p(bg_pop_talk, p5a_box)
    dp_p5a = crop_1080p(dp_pop, p5a_box, interp=cv2.INTER_LINEAR)

    bg_p5b_closed = crop_1080p(bg_pop_closed, p5b_box)
    bg_p5b_talk = crop_1080p(bg_pop_talk, p5b_box)
    dp_p5b = crop_1080p(dp_pop, p5b_box, interp=cv2.INTER_LINEAR)

    # P6 REAL hand-painted giant scarlet poppy from ghibli_bg_08.png!
    bg08_full = load_rgb_1080p(kf_dir / "ghibli_bg_08.png")
    dp08_full = load_depth_map(dp_dir / "ghibli_bg_08_depth.png")
    p6_box = (0.10, 0.34, 0.78, 0.98)
    bg_p6 = crop_1080p(bg08_full, p6_box)
    dp_p6 = crop_1080p(dp08_full, p6_box, interp=cv2.INTER_LINEAR)

    # Extract REAL hand-painted poppy blooms for authentic foreground depth occlusion!
    fg_poppy_l = extract_painted_poppy_foreground(bg_pop_closed, (0.02, 0.74, 0.23, 0.99), dof_blur=4.5, opacity=0.92)
    fg_poppy_r = extract_painted_poppy_foreground(bg_pop_closed, (0.76, 0.72, 0.98, 0.98), dof_blur=3.8, opacity=0.94)
    fg_poppy_slalom = extract_painted_poppy_foreground(bg_pop_closed, (0.64, 0.56, 0.80, 0.88), dof_blur=1.6, opacity=0.95)
    fg_petal_bokeh_l = extract_painted_poppy_foreground(bg_pop_closed, (0.76, 0.74, 0.95, 0.96), dof_blur=10.0, opacity=0.68)

    # Secondary companions
    bee_friend = load_rgba_f32(ROOT / "assets" / "anime_2d" / "bee_friend_hd.png")
    bfly_orange = load_rgba_f32(ROOT / "assets" / "anime_2d" / "butterfly_orange_hd.png")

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

    # Exact painted landing lip & golden stamen center in P6 (`bg_p6` = crop (0.10, 0.34, 0.78, 0.98) of ghibli_bg_08)
    # In full ghibli_bg_08: giant poppy center stamen is ~ (0.435, 0.715), lower cup petal lip ~ (0.415, 0.805)
    # Mapped into P6 crop (0.10..0.78 x 0.34..0.98):
    #   stamen_x = (0.435 - 0.10) / 0.68 = 0.4926 -> 946 px
    #   stamen_y = (0.715 - 0.34) / 0.64 = 0.5859 -> 633 px
    #   lip_x    = (0.405 - 0.10) / 0.68 = 0.4485 -> 861 px
    #   lip_y    = (0.790 - 0.34) / 0.64 = 0.7031 -> 759 px
    P6_STAMEN_XY = (946.0, 622.0)
    P6_LIP_XY = (852.0, 742.0)

    # Smooth Hermite C2 flight paths
    p1_keys = [(0.00, 180.0, 520.0), (1.35, 690.0, 445.0), (2.70, 1210.0, 470.0), (4.00, 1740.0, 390.0)]
    p2_keys = [(4.00, 160.0, 420.0), (5.55, 610.0, 365.0), (7.05, 860.0, 390.0), (8.50, 910.0, 382.0)]
    p4_keys = [(12.50, 170.0, 560.0), (13.65, 660.0, 385.0), (14.70, 1020.0, 570.0), (15.75, 1340.0, 420.0), (17.00, 1740.0, 465.0)]
    p6_approach_keys = [(24.00, 210.0, 355.0), (24.65, 560.0, 475.0), (25.15, 760.0, 620.0), (25.45, P6_LIP_XY[0], P6_LIP_XY[1] - 4.0)]
    p7_exit_keys = [(28.50, 815.0, 635.0), (29.05, 815.0, 650.0), (29.85, 1140.0, 445.0), (30.85, 1640.0, 265.0), (31.60, 2180.0, 145.0)]

    dt = 1.0 / float(FPS)
    tilt_sp = Spring1D(omega=9.5, zeta=0.60)
    petal_dip_sp = Spring1D(omega=13.5, zeta=0.44)
    wing_phase = 0.0

    # Open FFmpeg H.264 High bt709 + AAC 48kHz pipes (master + un-faded sc_05 / sc_06 handoffs!)
    scenes_dir = ROOT / "production" / "v7" / "scenes"
    scenes_dir.mkdir(parents=True, exist_ok=True)
    tmp_mp4 = TMP_DIR / "pilot_v7.tmp.mp4"
    tmp_sc05 = TMP_DIR / "sc_05.tmp.mp4"
    tmp_sc06 = TMP_DIR / "sc_06.tmp.mp4"

    def _open_pipe(out_p: Path, wav_p: Path, crf: int = 16) -> subprocess.Popen:
        return subprocess.Popen([
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
            "-i", str(wav_p),
            "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
            "-crf", str(crf), "-preset", "medium", "-pix_fmt", "yuv420p",
            "-r", str(FPS),
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
            "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
            "-shortest", "-movflags", "+faststart",
            str(out_p),
        ], stdin=subprocess.PIPE)

    proc = _open_pipe(tmp_mp4, audio["master_wav"], crf=16)
    proc_sc05 = _open_pipe(tmp_sc05, audio["wav_sc05"], crf=15)
    proc_sc06 = _open_pipe(tmp_sc06, audio["wav_sc06"], crf=15)
    SPLIT_F = 510  # P1–P4 = 17.00s (0..509), P5a–P7 = 15.00s (510..959)

    lili_visemes = audio["lili_visemes"]
    fleurs_talk = audio["fleurs_talk"]
    telemetry = []

    try:
        for fi in range(N_FRAMES):
            t = fi / float(FPS)
            t_act = quantize_step(fi, 2) / float(FPS)

            shot_idx = len(SHOTS) - 1
            for i, (_, s0, s1, _, _) in enumerate(SHOTS):
                if s0 <= t < s1:
                    shot_idx = i
                    break
            sname, s0, s1, _, _ = SHOTS[shot_idx]
            t_in = t - s0
            u = max(0.0, min(1.0, t_in / max(1e-4, s1 - s0)))
            ue = smootherstep(u)

            viseme_now = lili_visemes[quantize_step(fi, 2)]
            active_pose = "three_quarter_r"

            # ---------------------------------------------------------------
            # P1 — Approach over golden hills & river (NO tree-house!)
            # ---------------------------------------------------------------
            if shot_idx == 0:
                pan_x = -24.0 + ue * 52.0
                frame = render_living_plate(bg_hills, dp_hills, t, pan_x=pan_x, pan_y=4.0 - 8.0 * ue, zoom=1.04 + 0.03 * ue, wind_amp_px=2.8, sky_cutoff_y=0.38)
                draw_soft_clouds(frame, t, clouds_day, pan_x=pan_x)
                add_water_glints(frame, river_mask, t)
                draw_swallows(frame, t, swallows)

                lx, ly, vx, vy = hermite_eval(p1_keys, t)
                _draw_wing_actor(frame, bee_friend, lx - 145.0, ly - 52.0 + 14.0 * math.sin(t * 2.5), 118.0, t, 5.0, angle_deg=-5.0, tint=(0.98, 0.99, 0.96))
                _draw_wing_actor(frame, bfly_orange, 1340.0 - ue * 120.0, 620.0 + 26.0 * math.sin(t * 2.1), 108.0, t, 4.2, facing=-1.0, angle_deg=-8.0)

                wing_phase += 5.4 * dt * 2.0 * math.pi
                w_up, w_lo = rig.wing_angles(wing_phase, 22.0, 16.0)
                tilt = tilt_sp.step(max(-9.0, min(9.0, vy * 0.025 + vx * 0.008)), dt)
                rig.composite(
                    frame, "profile_r", lx, ly, scale_px=215.0 * (1.0 - 0.14 * ue),
                    wing_up_deg=w_up, wing_lo_deg=w_lo, wing_blur=0.55,
                    tilt_deg=tilt, breath=math.sin(t * 2.2),
                    viseme="closed", blink_amt=cel_blink_curve(t, [2.15]),
                    env_light=LIGHT_MORNING_HILLS,
                )
                active_pose = "profile_r"
                add_directional_sun_haze(frame, (0.80, 0.14), (1.0, 0.94, 0.78), 0.055)
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=10, seed=101, wind_vx=28.0)
                frame = apply_cinema_grade(frame, fi, mood="morning_hills")

            # ---------------------------------------------------------------
            # P2 — Crane reveal over scarlet poppy sea (NO harsh god-rays!)
            # ---------------------------------------------------------------
            elif shot_idx == 1:
                pan_x = -26.0 + ue * 52.0
                pan_y = -24.0 + ue * 26.0
                frame = render_living_plate(bg_pop_closed, dp_pop, t, pan_x=pan_x, pan_y=pan_y, zoom=1.03 + 0.04 * ue, wind_amp_px=4.2, sky_cutoff_y=0.35)
                draw_soft_clouds(frame, t, clouds_day, pan_x=pan_x)
                draw_swallows(frame, t, swallows)

                lx, ly, vx, vy = hermite_eval(p2_keys, t)
                brake_u = smoothstep(5.8, 7.6, t)
                pose_k = "profile_r" if t < 6.0 else "three_quarter_r"
                active_pose = pose_k
                wing_hz = 5.4 - 1.3 * brake_u
                wing_phase += wing_hz * dt * 2.0 * math.pi
                w_up, w_lo = rig.wing_angles(wing_phase, 21.0, 15.0)
                tilt = tilt_sp.step(max(-8.0, min(9.0, vy * 0.025 + 4.0 * brake_u)), dt)
                rig.composite(
                    frame, pose_k, lx, ly + 8.0 * math.sin(t * 1.9), scale_px=180.0 + 38.0 * ue,
                    wing_up_deg=w_up, wing_lo_deg=w_lo, wing_blur=0.52 * (1.0 - 0.45 * brake_u),
                    tilt_deg=tilt, breath=math.sin(t * 2.3),
                    viseme="closed", blink_amt=cel_blink_curve(t, [6.95]),
                    env_light=LIGHT_POPPY_DAY,
                )
                # Real painted foreground poppy framing on bottom edge!
                alpha_over_rgba(frame, fg_poppy_l, 155.0 - pan_x * 1.32, H - 58.0, 380.0, angle_deg=3.0 * math.sin(t * 1.5))
                alpha_over_rgba(frame, fg_poppy_r, W - 140.0 - pan_x * 1.36, H - 52.0, 395.0, angle_deg=-3.2 * math.cos(t * 1.4))
                add_directional_sun_haze(frame, (0.16, 0.14), (1.0, 0.92, 0.72), 0.060)
                draw_subtle_petals_and_pollen(frame, t, kind="petals", count=10, seed=202, wind_vx=36.0)
                frame = apply_cinema_grade(frame, fi, mood="poppy_day")

            # ---------------------------------------------------------------
            # P3 — Macro 85mm close-up "Oh… !" (real painted bokeh!)
            # ---------------------------------------------------------------
            elif shot_idx == 2:
                pan_x = (ue - 0.5) * 20.0
                frame = render_living_plate(bg_bokeh, np.full((H, W), 0.25, dtype=np.float32), t, pan_x=pan_x, zoom=1.02 + 0.05 * ue, wind_amp_px=1.6, sky_cutoff_y=0.05)

                lx = W * 0.50 + 8.0 * math.sin(t * 1.15)
                ly = H * 0.55 + 9.0 * math.sin(t * 1.55)
                # Subtle inhale anticipation just before "Oh… !" gasp at 9.45s
                inhale = math.exp(-((t - 9.30) / 0.22) ** 2)
                wonder_tilt = 3.8 * smoothstep(9.0, 10.6, t) - 1.2 * smoothstep(10.8, 12.2, t)
                wing_phase += 4.3 * dt * 2.0 * math.pi
                w_up, w_lo = rig.wing_angles(wing_phase, 17.0, 12.5)
                tilt = tilt_sp.step(wonder_tilt + 1.8 * math.sin(t_act * 1.2), dt)

                rig.composite(
                    frame, "three_quarter_r", lx, ly - 8.0 * inhale, scale_px=540.0 + 26.0 * ue,
                    wing_up_deg=w_up, wing_lo_deg=w_lo, wing_blur=0.28,
                    tilt_deg=tilt, squash_y=1.0 + 0.025 * inhale, breath=math.sin(t * 1.9),
                    viseme=viseme_now if t >= OH_GASP_T - 0.05 else "closed",
                    blink_amt=cel_blink_curve(t, [11.20]),
                    env_light=LIGHT_POPPY_CLOSEUP,
                )
                # Soft out-of-focus real painted poppy petal drifting past edge
                px_fg = -120.0 + ue * 380.0
                alpha_over_rgba(frame, fg_petal_bokeh_l, px_fg, H - 110.0 + 18.0 * math.sin(t * 1.3), 430.0, angle_deg=12.0 + 6.0 * math.sin(t))
                add_directional_sun_haze(frame, (0.14, 0.12), (1.0, 0.90, 0.68), 0.070)
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=9, seed=303, wind_vx=22.0)
                frame = apply_cinema_grade(frame, fi, mood="poppy_day")

            # ---------------------------------------------------------------
            # P4 — Low-angle S-curve slalom + REAL foreground occlusion!
            # ---------------------------------------------------------------
            elif shot_idx == 3:
                pan_x = -38.0 + ue * 78.0
                frame = render_living_plate(bg_slalom, dp_slalom, t, pan_x=pan_x, pan_y=6.0 - 6.0 * ue, zoom=1.05 + 0.03 * ue, wind_amp_px=5.0, sky_cutoff_y=0.34)
                draw_soft_clouds(frame, t, clouds_day, pan_x=pan_x)

                lx, ly, vx, vy = hermite_eval(p4_keys, t)
                _draw_wing_actor(frame, bfly_orange, 540.0 + 180.0 * ue, 405.0 + 28.0 * math.sin(t * 2.2), 108.0, t, 4.6, angle_deg=10.0 * math.cos(t * 2.2))
                _draw_wing_actor(frame, bee_friend, 1460.0 - 160.0 * ue, 595.0 + 22.0 * math.cos(t * 2.4), 128.0, t, 5.2, facing=-1.0)

                # Smooth orientation turns following the S-loop!
                if t < 13.70:
                    pose_k = "three_quarter_r"
                elif t < 14.85:
                    pose_k = "profile_r"
                elif t < 15.85:
                    pose_k = "three_quarter_l"  # playful glance back toward friends!
                else:
                    pose_k = "three_quarter_r"
                active_pose = pose_k

                wing_phase += 5.5 * dt * 2.0 * math.pi
                w_up, w_lo = rig.wing_angles(wing_phase, 22.0, 16.0)
                tilt = tilt_sp.step(max(-10.0, min(10.0, vy * 0.025 + (4.0 if pose_k == "three_quarter_l" else 0.0))), dt)
                rig.composite(
                    frame, pose_k, lx, ly, scale_px=275.0,
                    wing_up_deg=w_up, wing_lo_deg=w_lo, wing_blur=0.58,
                    tilt_deg=tilt, breath=math.sin(t * 2.4),
                    viseme="closed", blink_amt=cel_blink_curve(t, [14.95]),
                    env_light=LIGHT_POPPY_DAY,
                )
                # REAL hand-painted poppy passing IN FRONT of Lili for genuine 3D occlusion!
                occ_x = 1220.0 - ue * 380.0
                alpha_over_rgba(frame, fg_poppy_slalom, occ_x, 795.0 + 10.0 * math.sin(t * 1.7), 410.0, angle_deg=-3.5 * math.sin(t * 1.5))
                alpha_over_rgba(frame, fg_poppy_l, 180.0 - ue * 260.0, H - 38.0, 420.0, angle_deg=3.5 * math.sin(t * 1.6))
                alpha_over_rgba(frame, fg_poppy_r, 1790.0 - ue * 290.0, H - 35.0, 430.0, angle_deg=-3.2 * math.cos(t * 1.5))
                add_directional_sun_haze(frame, (0.20, 0.14), (1.0, 0.92, 0.72), 0.055)
                draw_subtle_petals_and_pollen(frame, t, kind="petals", count=14, seed=404, wind_vx=44.0)
                frame = apply_cinema_grade(frame, fi, mood="poppy_day")

            # ---------------------------------------------------------------
            # P5a — Dialogue Shot (Champ): Lili speaks with French visemes!
            # ---------------------------------------------------------------
            elif shot_idx == 4:
                is_flr = fleurs_talk[fi]
                src_bg = bg_p5a_talk if is_flr else bg_p5a_closed
                pan_5a = -6.0 + ue * 12.0
                frame = render_living_plate(src_bg, dp_p5a, t, pan_x=pan_5a, zoom=1.02 + 0.02 * ue, wind_amp_px=2.1, sky_cutoff_y=0.35)
                draw_soft_clouds(frame, t, clouds_day, pan_x=pan_5a)

                lx = 520.0 + 6.0 * math.sin(t * 1.15)
                ly = 378.0 + 7.0 * math.sin(t * 1.48)
                speaking_bob = -4.0 * math.sin((t_act - LILI_LINE_T) * 4.5) if viseme_now != "closed" else 0.0
                wing_phase += 4.5 * dt * 2.0 * math.pi
                w_up, w_lo = rig.wing_angles(wing_phase, 18.0, 13.0)
                tilt = tilt_sp.step(3.5 + (2.4 * math.sin((t_act - LILI_LINE_T) * 2.8) if viseme_now != "closed" else 1.0 * math.sin(t)), dt)
                rig.composite(
                    frame, "three_quarter_r", lx, ly + speaking_bob, scale_px=318.0,
                    wing_up_deg=w_up, wing_lo_deg=w_lo, wing_blur=0.34,
                    tilt_deg=tilt, breath=math.sin(t * 2.2),
                    viseme=viseme_now, blink_amt=cel_blink_curve(t, [18.95]),
                    env_light=LIGHT_POPPY_DAY,
                )
                draw_subtle_petals_and_pollen(frame, t, kind="petals", count=7, seed=505, wind_vx=26.0)
                frame = apply_cinema_grade(frame, fi, mood="poppy_day")

            # ---------------------------------------------------------------
            # P5b — Reverse-Shot (Contrechamp): Smiling poppies answer!
            # ---------------------------------------------------------------
            elif shot_idx == 5:
                is_flr = fleurs_talk[fi]
                src_bg = bg_p5b_talk if is_flr else bg_p5b_closed
                frame = render_living_plate(src_bg, dp_p5b, t, pan_x=4.0 - ue * 10.0, zoom=1.02 + 0.03 * ue, wind_amp_px=2.4, sky_cutoff_y=0.10)

                # Lili listens warmly on the upper-left soft edge!
                wing_phase += 4.2 * dt * 2.0 * math.pi
                w_up, w_lo = rig.wing_angles(wing_phase, 16.0, 12.0)
                tilt = tilt_sp.step(5.5 + 1.8 * math.sin(t * 1.6), dt)
                rig.composite(
                    frame, "three_quarter_r", 265.0 + 5.0 * math.sin(t * 1.1), 278.0 + 6.0 * math.cos(t * 1.4),
                    scale_px=275.0, wing_up_deg=w_up, wing_lo_deg=w_lo, wing_blur=0.28,
                    tilt_deg=tilt, breath=math.sin(t * 2.1),
                    viseme="smile", blink_amt=cel_blink_curve(t, [21.65, 23.15]),
                    env_light=LIGHT_POPPY_CLOSEUP,
                )
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=8, seed=506, wind_vx=20.0)
                frame = apply_cinema_grade(frame, fi, mood="poppy_day")

            # ---------------------------------------------------------------
            # P6 — Grounded landing & pollen harvest on REAL painted poppy!
            # ---------------------------------------------------------------
            elif shot_idx == 6:
                pan_x = -8.0 + ue * 14.0
                base_p6 = render_living_plate(bg_p6, dp_p6, t, pan_x=pan_x, zoom=1.02 + 0.03 * ue, wind_amp_px=1.9, sky_cutoff_y=0.05)

                # Physical load triggers elastic dip of the REAL painted poppy petal!
                if t < 25.45:
                    load_w = 0.0
                else:
                    u_l = min(1.0, (t - 25.45) / 0.14)
                    forage_osc = 0.10 * math.sin(max(0.0, t - 26.25) * 4.0) if 26.25 <= t < 27.95 else 0.0
                    load_w = u_l * (1.0 + forage_osc)
                dip_px = petal_dip_sp.step(load_w * 20.0, dt)
                # Track exact depth-parallax shift at the hero poppy's screen position so boots stay GLUED!
                d_lip = float(dp_p6[min(H - 1, int(P6_LIP_XY[1])), min(W - 1, int(P6_LIP_XY[0]))])
                d_st = float(dp_p6[min(H - 1, int(P6_STAMEN_XY[1])), min(W - 1, int(P6_STAMEN_XY[0]))])
                zoom_6 = 1.02 + 0.03 * ue
                lip_x = (P6_LIP_XY[0] - W * 0.5) * zoom_6 + W * 0.5 + pan_x * (0.20 + 0.92 * d_lip)
                lip_y = (P6_LIP_XY[1] - H * 0.5) * zoom_6 + H * 0.5 + dip_px
                stamen_x = (P6_STAMEN_XY[0] - W * 0.5) * zoom_6 + W * 0.5 + pan_x * (0.20 + 0.92 * d_st)
                stamen_y = (P6_STAMEN_XY[1] - H * 0.5) * zoom_6 + H * 0.5 + dip_px * 0.55

                frame = warp_painted_petal_dip(base_p6, (lip_x, lip_y - dip_px + 8.0), dip_px=dip_px, radius_x=230.0, radius_y=120.0)

                if t < 24.95:
                    # Approach brake (profile_r)
                    lx, ly, vx, vy = hermite_eval(p6_approach_keys, t)
                    pose_k = "profile_r"
                    anchor_mode = "center"
                    sc_px = 245.0 + 48.0 * smoothstep(24.0, 24.95, t)
                    wing_hz = 5.4 - 1.4 * smoothstep(24.0, 24.95, t)
                    w_blur = 0.52
                    sq_y = 1.0
                    shadow_s = 0.25 * smoothstep(24.5, 24.95, t)
                    tilt = tilt_sp.step(max(-9.0, min(9.0, vy * 0.022)), dt)
                    vis_p6 = "closed"
                elif t < 25.45:
                    # Landing prep (legs extend toward real painted lip!)
                    u_p = (t - 24.95) / 0.50
                    lx, ly, vx, vy = hermite_eval(p6_approach_keys, t)
                    pose_k = "landing_prep"
                    anchor_mode = "foot"
                    sc_px = 293.0 + 22.0 * smootherstep(u_p)
                    wing_hz = 4.0 - 1.8 * u_p
                    w_blur = 0.30 * (1.0 - u_p)
                    sq_y = 1.0 + 0.04 * math.sin(u_p * math.pi)
                    shadow_s = 0.25 + 0.45 * smootherstep(u_p)
                    tilt = tilt_sp.step(2.0 * (1.0 - u_p), dt)
                    vis_p6 = "closed"
                elif t < 26.25:
                    # Soft volume-preserving squash touchdown onto real petal!
                    u_td = (t - 25.45) / 0.80
                    lx, ly = lip_x, lip_y
                    pose_k = "landing_prep" if t < 25.92 else "three_quarter_r"
                    anchor_mode = "foot"
                    sc_px = 315.0
                    wing_hz = max(0.0, 1.8 * (1.0 - smoothstep(0.0, 0.55, u_td)))
                    w_blur = 0.08 * (1.0 - min(1.0, u_td * 2.0))
                    sq_y = 1.0 - 0.095 * math.exp(-u_td * 5.0) * math.sin(u_td * math.pi * 2.5)
                    shadow_s = 0.88
                    tilt = tilt_sp.step(-2.0 * math.exp(-u_td * 4.0), dt)
                    vis_p6 = "smile"
                elif t < 27.95:
                    # Active foraging reach toward real painted golden stamens!
                    u_f = (t - 26.25) / 1.70
                    lx = lip_x + 14.0 * math.sin(u_f * math.pi)
                    ly = lip_y - 2.0
                    pose_k = "forage_reach"
                    anchor_mode = "foot"
                    sc_px = 318.0
                    wing_hz = 0.0
                    w_blur = 0.0
                    sq_y = 0.96 + 0.04 * math.sin(u_f * math.pi * 2.0)
                    shadow_s = 0.92
                    tilt = tilt_sp.step(5.5 * math.sin(u_f * math.pi), dt)
                    vis_p6 = "smile"
                else:
                    # Upright satisfied look up!
                    u_s = (t - 27.95) / 0.55
                    lx, ly = lip_x, lip_y
                    pose_k = "three_quarter_r"
                    anchor_mode = "foot"
                    sc_px = 315.0
                    wing_hz = 1.8 * smoothstep(0.4, 1.0, u_s)
                    w_blur = 0.14 * smoothstep(0.5, 1.0, u_s)
                    sq_y = 1.0 - 0.05 * smoothstep(0.65, 1.0, u_s)  # subtle takeoff anticipation crouch!
                    shadow_s = 0.88
                    tilt = tilt_sp.step(-2.5 * smoothstep(0.4, 1.0, u_s), dt)
                    vis_p6 = "smile"

                active_pose = pose_k
                if wing_hz > 0.1:
                    wing_phase += wing_hz * dt * 2.0 * math.pi
                    w_up, w_lo = rig.wing_angles(wing_phase, 19.0 if wing_hz > 2.5 else 9.0, 14.0 if wing_hz > 2.5 else 6.0)
                else:
                    w_up, w_lo = -12.0, -8.0

                info = rig.composite(
                    frame, pose_k, lx, ly, scale_px=sc_px, anchor=anchor_mode,
                    contact_shadow_strength=shadow_s, contact_shadow_rx=68.0, contact_shadow_ry=15.0,
                    wing_up_deg=w_up, wing_lo_deg=w_lo, wing_blur=w_blur,
                    tilt_deg=tilt, squash_y=sq_y, breath=math.sin(t * 2.0),
                    viseme=vis_p6, blink_amt=cel_blink_curve(t, [25.88, 27.38]),
                    env_light=LIGHT_POPPY_CLOSEUP,
                )
                if 26.25 <= t < 27.95:
                    u_f = (t - 26.25) / 1.70
                    draw_subtle_pollen_stream(frame, (stamen_x, stamen_y), tuple(info["basket_world_xy"]), u_f, t)

                add_directional_sun_haze(frame, (0.14, 0.10), (1.0, 0.90, 0.64), 0.060)
                draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=10, seed=606, wind_vx=20.0)
                frame = apply_cinema_grade(frame, fi, mood="poppy_day")

            # ---------------------------------------------------------------
            # P7 — Poetic golden-hour departure over rainbow poppy horizon
            # ---------------------------------------------------------------
            else:
                pan_x = 12.0 - ue * 26.0
                frame = render_living_plate(bg08_full, dp08_full, t, pan_x=pan_x, pan_y=4.0 - ue * 10.0, zoom=1.06 - 0.04 * ue, wind_amp_px=3.6, sky_cutoff_y=0.40)
                draw_soft_clouds(frame, t, clouds_gold, pan_x=pan_x)
                draw_swallows(frame, t, swallows)

                lx, ly, vx, vy = hermite_eval(p7_exit_keys, t)
                antic_c = math.exp(-((t - 28.88) / 0.18) ** 2)
                if lx < W + 160.0:
                    wing_phase += (3.8 + 1.8 * smoothstep(28.8, 29.4, t)) * dt * 2.0 * math.pi
                    w_up, w_lo = rig.wing_angles(wing_phase, 22.0, 16.0)
                    pose_k = "three_quarter_r" if t < 29.55 else "profile_r"
                    active_pose = pose_k
                    tilt = tilt_sp.step(max(-10.0, min(10.0, vy * 0.022 + 5.0 * antic_c)), dt)
                    rig.composite(
                        frame, pose_k, lx, ly, scale_px=max(82.0, 195.0 * (1.0 - 0.56 * ue)),
                        wing_up_deg=w_up, wing_lo_deg=w_lo, wing_blur=0.60,
                        tilt_deg=tilt, squash_y=1.0 - 0.08 * antic_c, breath=math.sin(t * 2.2),
                        viseme="smile", blink_amt=0.0,
                        env_light=LIGHT_GOLDEN_HOUR,
                    )
                add_directional_sun_haze(frame, (0.72, 0.32), (1.0, 0.86, 0.58), 0.075)
                draw_subtle_petals_and_pollen(frame, t, kind="petals", count=11, seed=707, wind_vx=32.0)
                frame = apply_cinema_grade(frame, fi, mood="golden_hour")

            # Write un-faded raw frames to sc_05 (P1–P4) & sc_06 (P5a–P7) handoff pipes
            raw_u8 = np.clip(frame * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
            raw_b = raw_u8.tobytes()
            if fi < SPLIT_F:
                proc_sc05.stdin.write(raw_b)
            else:
                proc_sc06.stdin.write(raw_b)

            # Soft cinematic entry/exit fade ONLY on standalone pilot master
            master_fr = frame
            if fi < 10:
                master_fr = master_fr * smootherstep(fi / 9.0)
            elif fi >= N_FRAMES - 20:
                master_fr = master_fr * (1.0 - smootherstep((fi - (N_FRAMES - 20)) / 19.0))

            u8 = np.clip(master_fr * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
            proc.stdin.write(u8.tobytes())
            telemetry.append({"frame": fi, "t": round(t, 3), "shot": sname, "pose": active_pose, "viseme": viseme_now})

            if fi % 120 == 0:
                print(f"  [PROGRESS V7] f={fi:3d}/{N_FRAMES} ({t:4.1f}s / {DUR_S:.1f}s — {sname})", flush=True)

        for p_cur in (proc, proc_sc05, proc_sc06):
            p_cur.stdin.close()
            rc = p_cur.wait()
            if rc != 0:
                raise RuntimeError(f"FFmpeg encode failed (rc={rc})")
        os.replace(tmp_mp4, OUT_MP4)
        os.replace(tmp_sc05, scenes_dir / "sc_05.mp4")
        os.replace(tmp_sc06, scenes_dir / "sc_06.mp4")
    finally:
        for p_cur in (proc, proc_sc05, proc_sc06):
            if p_cur.poll() is None:
                try:
                    p_cur.stdin.close()
                except Exception:
                    pass
                p_cur.terminate()
                try:
                    p_cur.wait(timeout=5)
                except Exception:
                    p_cur.kill()
        for tp in (tmp_mp4, tmp_sc05, tmp_sc06):
            if tp.exists():
                try:
                    tp.unlink()
                except OSError:
                    pass

    (QA_DIR / "pilot_v7_telemetry.json").write_text(
        json.dumps({"duration_s": DUR_S, "frames": N_FRAMES, "fps": FPS, "shots": SHOTS, "loudness": audio["loudness"], "sample_frames": telemetry[::15]}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"[DONE] Pilot V7 rendered -> {OUT_MP4} ({OUT_MP4.stat().st_size / 1e6:.2f} MB)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
