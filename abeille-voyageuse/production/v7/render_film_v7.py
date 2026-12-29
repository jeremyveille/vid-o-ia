"""
render_film_v7.py — FULL 21-SCENE CINEMA 2D RENDERER (V7)
for L'Abeille Voyageuse.

Produces:
  - Individual scenes: production/v7/scenes/sc_01.mp4 .. sc_20.mp4 + credits_final.mp4
  - Continuous mastered 48 kHz audio: production/v7/scenes/master_audio_v7_48k.wav
  - Final master (V6 untouched!):
      production/masters/L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V7_1080p30.mp4
  - Crash-resilient checkpoint: production/v7/checkpoints/v7_film.json

All key V7 Cinema upgrades:
  - Zero harsh radial `draw_sunbeams()` spokes across all 21 scenes.
  - Zero MS-Paint procedural circle flowers.
  - Seamless canonical Lili poses + pre-cached environmental lighting integration
    (dawn, atelier, fountain shade, poppy scarlet bounce, waterfall mist, golden hour,
    autumn amber, winter blue, night moonlight + real flickering lantern point light!).
  - Direct zero-duplication integration of Pilot V7 `sc_05.mp4` & `sc_06.mp4`.
  - Real French FFT spectral visemes on ALL Lili dialogue lines (`hat_max_diff=0`, `eye_max_diff=0`).
  - Shot/reverse-shot cinema on SC10 (Vieux Tournesol) & rose close-up on SC09.
  - Localized radial revival bloom transitions on SC13–SC14 (avoiding flat double-exposure ghosting).
  - Smooth seasonal transitions on SC19 (`winter_bonnet` on snow vignette only).
  - Redesigned elegant night-sky credits SC21 (soft masked scroll, zero beige box, zero clipping).
  - Parallel rendering via `ProcessPoolExecutor`, exact A/V sync, 21 MP4 chapters, `-16.0 LUFS / -1.0 dBTP`.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import multiprocessing
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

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
    LIGHT_ATELIER,
    LIGHT_AUTUMN,
    LIGHT_DAWN,
    LIGHT_FOUNTAIN_SHADE,
    LIGHT_GOLDEN_HOUR,
    LIGHT_MORNING_HILLS,
    LIGHT_NIGHT_LANTERN,
    LIGHT_NIGHT_MOON,
    LIGHT_POPPY_CLOSEUP,
    LIGHT_POPPY_DAY,
    LIGHT_WATERFALL_MIST,
    LIGHT_WINTER,
    EnvLightSpec,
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
    apply_cinema_grade_v7,
    crop_1080p,
    detect_river_mask,
    draw_lantern_pool_v7,
    draw_seasonal_particles_v7,
    draw_shooting_star_v7,
    draw_soft_clouds,
    draw_subtle_pollen_stream,
    draw_swallows,
    load_depth_map,
    load_rgb_1080p,
    load_rgba_f32,
    make_soft_bokeh_plate,
    render_living_plate,
    smootherstep,
    smoothstep,
)

DECOUPAGE_PATH = ROOT / "production" / "scenario" / "DECOUPAGE_20_SCENES_FINAL.json"
VOICE_MANIFEST_PATH = ROOT / "production" / "audio_v6" / "voice_manifest.json"
V7_DIR = ROOT / "production" / "v7"
SCENES_DIR = V7_DIR / "scenes"
TMP_DIR = V7_DIR / "_tmp_film"
CKPT_PATH = V7_DIR / "checkpoints" / "v7_film.json"
MASTER_MP4 = ROOT / "production" / "masters" / "L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V7_1080p30.mp4"

KF_DIR = ROOT / "ghibli_film" / "keyframes"
DP_DIR = ROOT / "ghibli_film" / "depth_maps"
PLATES_DIR = ROOT / "production" / "scenes" / "new_plates"
PILOT_CH06_DIR = ROOT / "assets" / "pilot_ch06"
ASSETS_2D_DIR = ROOT / "assets" / "anime_2d"
AUDIO_DIR = ROOT / "assets" / "audio"
OST_DIR = ROOT / "ghibli_film" / "audio" / "ost"
V6_SFX_DIR = ROOT / "production" / "scenes" / "film_v6" / "_sfx_cache"

SAMPLES_PER_FRAME = SR_48K // FPS  # 1600 exact


def load_font(size: int = 44, bold: bool = False) -> ImageFont.ImageFont:
    cands = (
        ["C:/Windows/Fonts/georgiab.ttf", "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/georgia.ttf", "C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for fp in cands:
        if Path(fp).exists():
            return ImageFont.truetype(fp, size)
    return ImageFont.load_default()


def atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def ffprobe_summary(path: Path) -> dict[str, Any]:
    out = subprocess.check_output(
        ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        text=True, encoding="utf-8",
    )
    data = json.loads(out)
    vs = next(s for s in data["streams"] if s["codec_type"] == "video")
    aus = next(s for s in data["streams"] if s["codec_type"] == "audio")
    return {
        "nb_frames": int(vs["nb_frames"]),
        "v_dur": float(vs["duration"]),
        "a_dur": float(aus["duration"]),
        "fps": vs["r_frame_rate"],
    }


def compute_schedules() -> list[dict[str, Any]]:
    """Voice-driven schedule aligned with V6 validated voices + Pilot V7 sc_05 (17s) / sc_06 (15s)."""
    dec = json.loads(DECOUPAGE_PATH.read_text(encoding="utf-8"))
    vm = json.loads(VOICE_MANIFEST_PATH.read_text(encoding="utf-8"))["lines"]
    schedules: list[dict[str, Any]] = []

    for sc in dec["scenes"]:
        sid = sc["scene_id"]
        if sid == "sc_05":
            schedules.append({
                "scene_id": "sc_05", "scene_number": 5,
                "title": "Découverte & Immersion Coquelicots (Pilote V7 P1–P4)",
                "n_frames": 510, "duration_s": 17.0, "placed_lines": [],
            })
            continue
        if sid == "sc_06":
            schedules.append({
                "scene_id": "sc_06", "scene_number": 6,
                "title": "Rencontre, Butinage & Envol Coquelicots (Pilote V7 P5–P7)",
                "n_frames": 450, "duration_s": 15.0, "placed_lines": [],
            })
            continue

        placed: list[dict[str, Any]] = []
        cursor_s = 4.6 if sid == "sc_01" else 1.5
        for idx, dl in enumerate(sc.get("dialogue_lines", [])):
            tid = dl["v6_tts_id"]
            wav_p = Path(vm[tid]["wav_path"])
            w_dur = get_audio_duration_s(wav_p)
            if sid == "sc_19" and tid == "tts_s19_lili_bzzz":
                t0 = max(cursor_s + 0.4, 31.10)
            else:
                t0 = cursor_s + (1.05 if idx > 0 else 0.0)
            placed.append({
                "v6_tts_id": tid,
                "speaker": dl["speaker"],
                "wav_path": str(wav_p),
                "start_s": round(t0, 4),
                "end_s": round(t0 + w_dur, 4),
                "duration_s": round(w_dur, 4),
            })
            cursor_s = max(cursor_s, t0 + w_dur)

        min_need = (cursor_s + 2.0) if placed else float(sc["target_duration_s"])
        dur_t = max(float(sc["target_duration_s"]), min_need)
        if sid == "sc_19":
            dur_t = 36.0
        elif sid == "credits_final":
            dur_t = 28.0
        n_frames = max(30, int(round(dur_t * FPS)))
        schedules.append({
            "scene_id": sid,
            "scene_number": sc["scene_number"],
            "title": sc["title"],
            "n_frames": n_frames,
            "duration_s": n_frames / float(FPS),
            "placed_lines": placed,
        })
    return schedules


# ---------------------------------------------------------------------------
# Painterly Helpers
# ---------------------------------------------------------------------------

def build_lipsync_bg_pair(base_path: Path, talk_path: Path, roi_norm: tuple[float, float, float, float]) -> tuple[np.ndarray, np.ndarray]:
    base = load_rgb_1080p(base_path)
    talk_raw = load_rgb_1080p(talk_path)
    gb = cv2.cvtColor((np.clip(base, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    gt = cv2.cvtColor((np.clip(talk_raw, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    (dx, dy), _ = cv2.phaseCorrelate(gt, gb)
    if abs(dx) < 10.0 and abs(dy) < 10.0:
        M = np.array([[1.0, 0.0, dx], [0.0, 1.0, dy]], dtype=np.float32)
        talk_al = cv2.warpAffine(talk_raw, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
    else:
        talk_al = talk_raw

    x0, y0, x1, y1 = int(W * roi_norm[0]), int(H * roi_norm[1]), int(W * roi_norm[2]), int(H * roi_norm[3])
    b_sub = base[y0:y1, x0:x1]
    t_sub = talk_al[y0:y1, x0:x1]
    diff = np.abs(b_sub - t_sub).mean(axis=2)
    thr = max(0.08, float(np.percentile(diff, 95.0)))
    m_bin = cv2.morphologyEx((diff > thr).astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    m_bin = cv2.morphologyEx(m_bin, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    m_full = np.zeros((H, W), dtype=np.float32)
    m_full[y0:y1, x0:x1] = m_bin.astype(np.float32)
    m_full = cv2.dilate(m_full, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (23, 23)))
    m_full = cv2.GaussianBlur(m_full, (21, 21), 5.5)[:, :, None]
    return base, np.clip(base * (1.0 - m_full) + talk_al * m_full, 0.0, 1.0)


def localized_revival_blend(tired: np.ndarray, awake: np.ndarray, center_xy: tuple[float, float], u: float) -> np.ndarray:
    """Organic soft expanding bloom from the pollen landing spot (eliminates harsh double-exposure ghosting!)."""
    if u <= 0.005:
        return tired
    if u >= 0.995:
        return awake
    cx, cy = center_xy
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    rad = u * 1650.0
    m = np.clip((rad - dist) / 260.0 + 0.5, 0.0, 1.0)[:, :, None]
    # Gentle golden pollen shimmer wave right along the revival edge!
    edge = np.exp(-(((dist - rad) / 95.0) ** 2))[:, :, None] * math.sin(u * math.pi)
    out = tired * (1.0 - m) + awake * m
    return np.clip(out + edge * np.array([0.16, 0.13, 0.04], dtype=np.float32), 0.0, 1.0)


def draw_title_card_v7(frame: np.ndarray, t: float) -> None:
    """Elegant high-contrast serif cinema title softly integrated into the dawn sky."""
    if t < 0.7 or t > 7.8:
        return
    env = smoothstep(0.7, 1.9, t) * (1.0 - smoothstep(6.4, 7.8, t))
    if env <= 0.01:
        return
    # Soft feathered atmospheric vignette behind title zone for effortless readability
    yy, xx = np.mgrid[0:290, 360:1560].astype(np.float32)
    scrim = np.exp(-(((xx - 960.0) / 480.0) ** 2 + ((yy - 165.0) / 110.0) ** 2)) * 0.34 * env
    frame[0:290, 360:1560] *= (1.0 - scrim[:, :, None])

    pil = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(pil)
    f_big = load_font(86, bold=True)
    f_sub = load_font(33, bold=False)
    a_m = int(round(255 * env))
    title = "L'Abeille Voyageuse"
    tw = dr.textbbox((0, 0), title, font=f_big)[2]
    tx, ty = (W - tw) // 2, 118
    dr.text((tx + 2, ty + 4), title, font=f_big, fill=(32, 20, 12, int(a_m * 0.78)))
    dr.text((tx, ty), title, font=f_big, fill=(255, 244, 206, a_m))
    sub = "Un voyage au cœur des fleurs"
    sw = dr.textbbox((0, 0), sub, font=f_sub)[2]
    sx = (W - sw) // 2
    dr.text((sx + 2, ty + 108), sub, font=f_sub, fill=(32, 20, 12, int(a_m * 0.72)))
    dr.text((sx, ty + 106), sub, font=f_sub, fill=(248, 236, 206, int(a_m * 0.94)))
    ov = np.asarray(pil, dtype=np.float32) / 255.0
    a = ov[:, :, 3:4]
    frame[:] = frame * (1.0 - a) + ov[:, :, :3] * a


def draw_elegant_medallion(frame: np.ndarray, med_rgba: np.ndarray, cx: float, cy: float, size_px: float, alpha: float, t: float) -> None:
    if alpha <= 0.01:
        return
    r_g = int(size_px * 0.68)
    x0, y0 = max(0, int(cx - r_g)), max(0, int(cy - r_g))
    x1, y1 = min(W, int(cx + r_g)), min(H, int(cy + r_g))
    if x1 > x0 and y1 > y0:
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        d2 = ((xx - cx) ** 2 + (yy - cy) ** 2) / max(1.0, (size_px * 0.50) ** 2)
        halo = np.exp(-d2 * 1.9) * alpha * (0.34 + 0.05 * math.sin(t * 2.2))
        frame[y0:y1, x0:x1] = np.clip(frame[y0:y1, x0:x1] + halo[:, :, None] * np.array([1.0, 0.87, 0.48], dtype=np.float32), 0.0, 1.0)
    alpha_over_rgba(frame, med_rgba, cx, cy, size_px, opacity=alpha)


def heart_curve_xy(u: float, cx: float = 960.0, cy: float = 395.0, scale: float = 12.2) -> tuple[float, float]:
    ang = u * 2.0 * math.pi
    hx = 16.0 * (math.sin(ang) ** 3)
    hy = -(13.0 * math.cos(ang) - 5.0 * math.cos(2 * ang) - 2.0 * math.cos(3 * ang) - math.cos(4 * ang))
    return cx + hx * scale, cy + hy * scale


def draw_sec_sprite(frame: np.ndarray, sp_closed: np.ndarray, sp_talk: np.ndarray | None,
                    sp_blink: np.ndarray | None, cx: float, cy: float, target_w: float,
                    t: float, angle_deg: float = 0.0, facing: float = 1.0,
                    flap_hz: float = 0.0, bob_amp: float = 0.0, bob_hz: float = 1.5,
                    talking: bool = False, blinking: bool = False,
                    tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
                    shadow_rx: float = 0.0) -> None:
    if shadow_rx > 1.0:
        sx0 = max(0, int(cx - shadow_rx * 1.5))
        sy0 = max(0, int(cy + target_w * 0.28 - 22))
        sx1 = min(W, int(cx + shadow_rx * 1.5))
        sy1 = min(H, int(cy + target_w * 0.28 + 26))
        if sx1 > sx0 and sy1 > sy0:
            yy_s, xx_s = np.mgrid[sy0:sy1, sx0:sx1].astype(np.float32)
            sh = np.exp(-(((xx_s - cx) / shadow_rx) ** 2 + ((yy_s - (cy + target_w * 0.28)) / 14.0) ** 2) * 1.6) * 0.34
            frame[sy0:sy1, sx0:sx1] *= (1.0 - sh[:, :, None])
    sp = sp_talk if (talking and sp_talk is not None) else (sp_blink if (blinking and sp_blink is not None) else sp_closed)
    flap = (0.64 + 0.36 * (math.sin(t * flap_hz * math.pi) ** 2)) if flap_hz > 0.1 else 1.0
    dy = bob_amp * math.sin(t * bob_hz * math.pi) if bob_amp > 0.0 else 0.0
    alpha_over_rgba(frame, sp, cx, cy + dy, target_w, angle_deg=angle_deg, sx_mult=facing * flap, sy_mult=1.0, tint=tint)


# ---------------------------------------------------------------------------
# Per-Scene Audio Builder (48 kHz stereo with gentle spatialization)
# ---------------------------------------------------------------------------

def build_scene_audio(sched: dict[str, Any], bgm_cursor_s: float, out_wav: Path) -> tuple[np.ndarray, np.ndarray, list[str], dict[str, list[bool]]]:
    sid = sched["scene_id"]
    dur_s = sched["duration_s"]
    nf = sched["n_frames"]
    n_samp = nf * SAMPLES_PER_FRAME

    bgm_buf = np.zeros((n_samp, 2), dtype=np.float32)
    fg_buf = np.zeros((n_samp, 2), dtype=np.float32)

    # BGM bed
    if sid == "sc_01":
        op, _ = read_audio_f32(OST_DIR / "opening_final_48k.wav", SR_48K)
        place_in_mix(bgm_buf, apply_fades(pad_or_trim(op, n_samp), SR_48K, 0.5, 1.0), 0.0, 0.50)
    elif sid == "sc_20":
        ed, _ = read_audio_f32(OST_DIR / "ending_final_48k.wav", SR_48K)
        bw, _ = read_audio_f32(AUDIO_DIR / "bgm_meadow.mp3", SR_48K)
        split_t = max(8.0, dur_s - 20.0)
        n1 = int(round((split_t + 1.0) * SR_48K))
        off = int(bgm_cursor_s * SR_48K) % max(1, bw.shape[0] // 2)
        if bw.shape[0] < off + n1:
            bw = np.tile(bw, (3, 1))
        place_in_mix(bgm_buf, apply_fades(bw[off:off + n1], SR_48K, 0.5, 1.4), 0.0, 0.34)
        n2 = n_samp - int(round(split_t * SR_48K))
        place_in_mix(bgm_buf, apply_fades(pad_or_trim(ed, n2), SR_48K, 1.4, 0.0), split_t, 0.48)
    elif sid == "credits_final":
        ed, _ = read_audio_f32(OST_DIR / "ending_final_48k.wav", SR_48K)
        off = int(20.0 * SR_48K)
        place_in_mix(bgm_buf, apply_fades(pad_or_trim(ed[off:], n_samp), SR_48K, 0.25, 2.2), 0.0, 0.54)
    else:
        bw, _ = read_audio_f32(AUDIO_DIR / "bgm_meadow.mp3", SR_48K)
        if bw.shape[0] < n_samp + int(bgm_cursor_s * SR_48K):
            bw = np.tile(bw, (4, 1))
        off = int(bgm_cursor_s * SR_48K) % max(1, bw.shape[0] - n_samp)
        place_in_mix(bgm_buf, apply_fades(bw[off:off + n_samp], SR_48K, 0.45, 0.45), 0.0, 0.34)

    # Organic ambience & subtle foley
    if sid in ("sc_01", "sc_02", "sc_03", "sc_07", "sc_08", "sc_09", "sc_10", "sc_12", "sc_15", "sc_17", "sc_19", "sc_20"):
        br = synth_meadow_breeze_v7(dur_s, SR_48K, seed=100 + sched["scene_number"])
        place_in_mix(fg_buf, apply_fades(br, SR_48K, 0.4, 0.4), 0.0, 0.28)
    if sid in ("sc_01", "sc_02", "sc_03", "sc_15", "sc_19", "sc_20"):
        wf = synth_wing_flutter_v7(3.8, 132.0, 140.0, seed=200 + sched["scene_number"])
        place_in_mix(fg_buf, pan_stereo(wf, np.linspace(-0.42, 0.42, wf.shape[0])), 2.2, 0.55)
    if sid in ("sc_04", "sc_11", "sc_13", "sc_14") and (V6_SFX_DIR / "brook.wav").exists():
        bk, _ = read_audio_f32(V6_SFX_DIR / "brook.wav", SR_48K)
        if bk.shape[0] < n_samp:
            bk = np.tile(bk, (int(math.ceil(n_samp / bk.shape[0])), 1))
        place_in_mix(fg_buf, apply_fades(bk[:n_samp], SR_48K, 0.4, 0.4), 0.0, 0.22 if sid != "sc_11" else 0.32)
    if sid in ("sc_16", "sc_18") and (V6_SFX_DIR / "crickets.wav").exists():
        cr, _ = read_audio_f32(V6_SFX_DIR / "crickets.wav", SR_48K)
        if cr.shape[0] < n_samp:
            cr = np.tile(cr, (int(math.ceil(n_samp / cr.shape[0])), 1))
        place_in_mix(fg_buf, apply_fades(cr[:n_samp], SR_48K, 0.5, 0.5), 0.0, 0.24)
    if sid in ("sc_10", "sc_13", "sc_14", "sc_15", "sc_17", "sc_18", "sc_20"):
        notes = [(0.0, 783.99, 0.12), (0.18, 987.77, 0.12), (0.38, 1174.66, 0.13), (0.62, 1567.98, 0.14)] if sid == "sc_18" else None
        place_in_mix(fg_buf, synth_soft_chime_v7(2.8, notes=notes), dur_s * 0.46, 0.52)
    if sid in ("sc_07", "sc_09", "sc_17"):
        place_in_mix(fg_buf, synth_petal_rustle_v7(0.70, seed=300 + sched["scene_number"]), dur_s * 0.35, 0.52)

    # Voices + Real French Spectral Visemes for Lili + talk gates for secondary speakers!
    lili_vis = ["closed"] * nf
    spk_gates: dict[str, list[bool]] = {}
    vo_buf = np.zeros((n_samp, 2), dtype=np.float32)

    for pl in sched["placed_lines"]:
        spk = pl["speaker"]
        va, _ = read_audio_f32(pl["wav_path"], SR_48K)
        va = apply_fades(va, SR_48K, 0.015, 0.05)
        pan_v = -0.10 if spk == "Lili" else (0.14 if spk in ("Vieux Tournesol", "Tulipe 1", "Tulipe 2", "Marguerite 1", "Papillon violet", "Fleur rose") else 0.0)
        place_in_mix(vo_buf, pan_stereo(va, pan_v), pl["start_s"], 1.08)

        mode = "laugh" if (sid == "sc_07" and spk == "Lili") else "speech"
        vis_c, op_c = analyze_french_visemes(pl["wav_path"], pl["start_s"], nf, FPS, mode=mode)
        if spk == "Lili":
            for fi in range(nf):
                if op_c[fi] > 0.0:
                    lili_vis[fi] = vis_c[fi]
        else:
            gt = spk_gates.setdefault(spk, [False] * nf)
            for fi in range(nf):
                if op_c[fi] > 0.16:
                    gt[fi] = True

    # Smooth voice ducking onto BGM
    v_abs = np.abs(vo_buf.mean(axis=1))
    win = int(0.22 * SR_48K)
    v_sm = np.convolve(v_abs, np.ones(win, dtype=np.float32) / float(win), mode="same")
    duck = np.where(v_sm > 0.009, 0.48, 1.0).astype(np.float32)
    duck = np.convolve(duck, np.ones(int(0.16 * SR_48K), dtype=np.float32) / float(int(0.16 * SR_48K)), mode="same")
    bgm_ducked = bgm_buf * np.clip(duck, 0.48, 1.0)[:, None]

    # Save per-scene mastered audio for individual MP4 playability
    raw_tmp = out_wav.with_suffix(".raw.wav")
    write_wav_pcm16(raw_tmp, np.clip(bgm_ducked + fg_buf + vo_buf, -0.96, 0.96), SR_48K)
    master_loudnorm_two_pass(raw_tmp, out_wav, target_i=-16.0, target_tp=-1.0, exact_duration_s=dur_s)
    if raw_tmp.exists():
        raw_tmp.unlink()

    return bgm_buf, fg_buf + vo_buf, lili_vis, spk_gates


# ---------------------------------------------------------------------------
# Per-Scene Cinema 2D Render Engine
# ---------------------------------------------------------------------------

def render_one_scene(sched: dict[str, Any], bgm_cursor_s: float) -> str:
    sid = sched["scene_id"]
    nf = sched["n_frames"]
    dur_s = sched["duration_s"]
    out_mp4 = SCENES_DIR / f"{sid}.mp4"
    tmp_mp4 = TMP_DIR / f"{sid}.tmp.mp4"
    scene_wav = TMP_DIR / f"{sid}_master_48k.wav"

    TMP_DIR.mkdir(parents=True, exist_ok=True)
    SCENES_DIR.mkdir(parents=True, exist_ok=True)

    _, _, lili_vis, spk_gates = build_scene_audio(sched, bgm_cursor_s, scene_wav)
    rig = LiliCinemaRigV7()

    def g_talk(spk: str, fi: int) -> bool:
        arr = spk_gates.get(spk)
        return bool(arr[fi]) if arr and fi < len(arr) else False

    clouds_day = [SoftCloud(240.0, 122.0, 380.0, 82.0, 15.0, 0.14), SoftCloud(1020.0, 108.0, 420.0, 92.0, 11.5, 0.12)]
    clouds_gold = [SoftCloud(240.0, 130.0, 400.0, 88.0, 14.0, 0.15, tint=(1.0, 0.91, 0.76)), SoftCloud(1060.0, 114.0, 420.0, 92.0, 11.0, 0.13, tint=(1.0, 0.88, 0.72))]
    swallows = [(300.0, 165.0, 34.0, 0.76, 0.2), (355.0, 188.0, 30.0, 0.62, 1.4), (1440.0, 145.0, 28.0, 0.56, 2.5)]

    # Common secondary sprites
    bee_fr = load_rgba_f32(ASSETS_2D_DIR / "bee_friend_hd.png")
    bfly_or = load_rgba_f32(ASSETS_2D_DIR / "butterfly_orange_hd.png")
    bfly_pu_c = load_rgba_f32(PLATES_DIR / "sprite_butterfly_purple_closed.png")
    bfly_pu_t = load_rgba_f32(ASSETS_2D_DIR / "butterfly_purple_hd_talk.png")

    # Lazy scene backdrops
    def dp_or_default(p: Path | None) -> np.ndarray:
        return load_depth_map(p)

    # Pre-load only needed plates for this scene (low RAM!)
    st: dict[str, Any] = {}
    if sid == "sc_01":
        st["dawn"] = load_rgb_1080p(KF_DIR / "ghibli_opening_dawn.png")
        st["dawn_dp"] = dp_or_default(DP_DIR / "ghibli_opening_dawn_depth.png")
        st["hives"] = load_rgb_1080p(KF_DIR / "ghibli_bg_01.png")
        st["hives_dp"] = dp_or_default(DP_DIR / "ghibli_bg_01_depth.png")
    elif sid == "sc_02":
        st["atelier"] = load_rgb_1080p(PLATES_DIR / "bg_s04_atelier_depart.png")
        st["atelier_dp"] = dp_or_default(None)
        st["door"] = load_rgb_1080p(KF_DIR / "ghibli_bg_01.png")
        st["door_dp"] = dp_or_default(DP_DIR / "ghibli_bg_01_depth.png")
    elif sid == "sc_03":
        full02 = load_rgb_1080p(KF_DIR / "ghibli_bg_02.png")
        dp02 = dp_or_default(DP_DIR / "ghibli_bg_02_depth.png")
        # Crop strictly away from cottage tree-door for clean spatial continuity!
        st["hills"] = crop_1080p(full02, (0.45, 0.04, 1.00, 0.96))
        st["hills_dp"] = crop_1080p(dp02, (0.45, 0.04, 1.00, 0.96), interp=cv2.INTER_LINEAR)
        st["river"] = detect_river_mask(st["hills"])
        st["bird_c"] = load_rgba_f32(PLATES_DIR / "sprite_oiseau_bleu_closed.png")
        st["bird_b"] = load_rgba_f32(PLATES_DIR / "sprite_oiseau_bleu_blink.png")
    elif sid == "sc_04":
        st["bg"] = load_rgb_1080p(PLATES_DIR / "bg_s06_fontaine_jardin.png")
        st["dp"] = dp_or_default(None)
        st["river"] = detect_river_mask(st["bg"])
    elif sid == "sc_07":
        st["bg"] = load_rgb_1080p(PLATES_DIR / "bg_s10_tulipes_ballerines.png")
        st["dp"] = dp_or_default(None)
        st["tul_c"] = load_rgba_f32(PLATES_DIR / "sprite_tulipes_closed.png")
        st["tul_t"] = load_rgba_f32(PLATES_DIR / "sprite_tulipes_talk.png")
        st["tul_b"] = load_rgba_f32(PLATES_DIR / "sprite_tulipes_blink.png")
    elif sid == "sc_08":
        st["bg"] = load_rgb_1080p(KF_DIR / "ghibli_bg_04.png")
        st["dp"] = dp_or_default(DP_DIR / "ghibli_bg_04_depth.png")
        st["daisy_c"] = load_rgba_f32(PLATES_DIR / "sprite_marguerites_closed.png")
        st["daisy_t"] = load_rgba_f32(PLATES_DIR / "sprite_marguerites_talk.png")
        st["daisy_b"] = load_rgba_f32(PLATES_DIR / "sprite_marguerites_blink.png")
    elif sid == "sc_09":
        st["bg"] = load_rgb_1080p(PLATES_DIR / "bg_s12_roses_confiture.png")
        st["dp"] = dp_or_default(None)
        st["bokeh"] = make_soft_bokeh_plate(st["bg"], (0.32, 0.14, 0.96, 0.86), blur_sigma=11.0, warm_glow=(0.10, 0.06, 0.05))
        st["rose_c"] = load_rgba_f32(PLATES_DIR / "sprite_roses_closed.png")
        st["rose_b"] = load_rgba_f32(PLATES_DIR / "sprite_roses_blink.png")
    elif sid == "sc_10":
        c_bg, t_bg = build_lipsync_bg_pair(KF_DIR / "ghibli_bg_05.png", KF_DIR / "ghibli_bg_05_open.png", (0.55, 0.22, 0.90, 0.72))
        st["c"] = c_bg
        st["t"] = t_bg
        st["dp"] = dp_or_default(DP_DIR / "ghibli_bg_05_depth.png")
        # Tighter reverse-shot on Vieux Tournesol for true cinema dialogue!
        st["sun_cu_c"] = crop_1080p(c_bg, (0.36, 0.06, 0.98, 0.84))
        st["sun_cu_t"] = crop_1080p(t_bg, (0.36, 0.06, 0.98, 0.84))
        st["sun_cu_dp"] = crop_1080p(st["dp"], (0.36, 0.06, 0.98, 0.84), interp=cv2.INTER_LINEAR)
    elif sid == "sc_11":
        st["bg"] = load_rgb_1080p(PLATES_DIR / "bg_s14a_cascade_carte.png")
        st["dp"] = dp_or_default(None)
        st["river"] = detect_river_mask(st["bg"])
    elif sid == "sc_12":
        st["bg"] = load_rgb_1080p(PLATES_DIR / "bg_s14b_piquenique_amis.png")
        st["dp"] = dp_or_default(None)
        st["lap_c"] = load_rgba_f32(PLATES_DIR / "sprite_lapin_closed.png")
        st["lap_b"] = load_rgba_f32(PLATES_DIR / "sprite_lapin_blink.png")
        st["brd_c"] = load_rgba_f32(PLATES_DIR / "sprite_oiseau_bleu_closed.png")
        st["brd_b"] = load_rgba_f32(PLATES_DIR / "sprite_oiseau_bleu_blink.png")
        st["pou_c"] = load_rgba_f32(PLATES_DIR / "sprite_poussin_closed.png")
        st["pou_b"] = load_rgba_f32(PLATES_DIR / "sprite_poussin_blink.png")
        st["cocci"] = load_rgba_f32(PLATES_DIR / "sprite_coccinelle.png")
    elif sid == "sc_13":
        st["tired"] = load_rgb_1080p(PLATES_DIR / "bg_s15_fleur_rose_fatiguee.png")
        st["awake"] = load_rgb_1080p(PLATES_DIR / "bg_s15_fleur_rose_eveillee.png")
        st["dp"] = dp_or_default(None)
    elif sid == "sc_14":
        st["tired"] = load_rgb_1080p(PILOT_CH06_DIR / "shot1_meadow_tired.png")
        st["awake"] = load_rgb_1080p(PILOT_CH06_DIR / "shot4_bg_clean.png")
        st["dp"] = dp_or_default(None)
    elif sid == "sc_15":
        st["trail"] = load_rgb_1080p(KF_DIR / "ghibli_bg_07.png")
        st["trail_dp"] = dp_or_default(DP_DIR / "ghibli_bg_07_depth.png")
        # Grade meadow consistently in golden hour (fixes lighting whiplash!)
        st["valley"] = load_rgb_1080p(KF_DIR / "ghibli_bg_01.png")
        st["valley_dp"] = dp_or_default(DP_DIR / "ghibli_bg_01_depth.png")
    elif sid == "sc_16":
        st["bg"] = load_rgb_1080p(PLATES_DIR / "bg_s18_coucher_soleil_petale.png")
        st["dp"] = dp_or_default(None)
    elif sid == "sc_17":
        st["poppy"] = load_rgb_1080p(KF_DIR / "ghibli_bg_03.png")
        st["poppy_dp"] = dp_or_default(DP_DIR / "ghibli_bg_03_depth.png")
        st["rain"] = load_rgb_1080p(KF_DIR / "ghibli_bg_08.png")
        st["rain_dp"] = dp_or_default(DP_DIR / "ghibli_bg_08_depth.png")
        st["cocci"] = load_rgba_f32(PLATES_DIR / "sprite_coccinelle.png")
    elif sid == "sc_18":
        st["night"] = load_rgb_1080p(KF_DIR / "ghibli_bg_09.png")
        st["night_dp"] = dp_or_default(DP_DIR / "ghibli_bg_09_depth.png")
        st["still"] = load_rgb_1080p(PLATES_DIR / "still_p12_chapeau_carte_miel.png")
        st["med1"] = load_rgba_f32(PLATES_DIR / "medallion_tournesols.png")
        st["med2"] = load_rgba_f32(PLATES_DIR / "medallion_muguet_papillon.png")
        st["med3"] = load_rgba_f32(PLATES_DIR / "medallion_cerisiers_roses.png")
    elif sid == "sc_19":
        st["spring"] = load_rgb_1080p(PLATES_DIR / "bg_s21a_printemps_cerisiers.png")
        st["summer"] = load_rgb_1080p(PLATES_DIR / "bg_s21b_ete_plage_fleurs.png")
        st["autumn"] = load_rgb_1080p(PLATES_DIR / "bg_s21c_automne_champignons.png")
        st["winter"] = load_rgb_1080p(PLATES_DIR / "bg_s21d_hiver_neige_bonhomme.png")
        st["poppy"] = load_rgb_1080p(KF_DIR / "ghibli_bg_03.png")
        st["dp"] = dp_or_default(None)
        st["icecream"] = load_rgba_f32(PLATES_DIR / "prop_p13_glace_fleur.png")
        st["mushrooms"] = load_rgba_f32(PLATES_DIR / "prop_p13_ecureuil_champignons.png")
        st["ecu_c"] = load_rgba_f32(PLATES_DIR / "sprite_ecureuil_closed.png")
        st["ecu_b"] = load_rgba_f32(PLATES_DIR / "sprite_ecureuil_blink.png")
    elif sid == "sc_20":
        st["bg"] = load_rgb_1080p(KF_DIR / "ghibli_bg_10.png")
        st["dp"] = dp_or_default(DP_DIR / "ghibli_bg_10_depth.png")
    elif sid == "credits_final":
        st["night"] = load_rgb_1080p(KF_DIR / "ghibli_bg_09.png")
        st["night_dp"] = dp_or_default(DP_DIR / "ghibli_bg_09_depth.png")
        st["p15_lili"] = load_rgba_f32(PLATES_DIR / "still_p15_lili_generique.png")

    proc = subprocess.Popen([
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(scene_wav),
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", str(FPS),
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart",
        str(tmp_mp4),
    ], stdin=subprocess.PIPE)

    dt = 1.0 / float(FPS)
    tilt_sp = Spring1D(omega=9.0, zeta=0.60)
    wing_phase = 0.0
    heart_pts: list[tuple[float, float]] = []

    try:
        for fi in range(nf):
            t = fi / float(FPS)
            u = fi / float(max(1, nf - 1))
            ue = smootherstep(u)
            vis = lili_vis[quantize_step(fi, 2)]

            if sid == "sc_01":
                if u < 0.36:
                    us = u / 0.36
                    use = smootherstep(us)
                    frame = render_living_plate(st["dawn"], st["dawn_dp"], t, pan_x=-26.0 + 54.0 * use, zoom=1.02 + 0.04 * use, wind_amp_px=2.8)
                    draw_soft_clouds(frame, t, clouds_gold, pan_x=-26.0 + 54.0 * use)
                    draw_swallows(frame, t, swallows)
                    lx, ly, _, vy = hermite_eval([(0.0, 220.0, 560.0), (0.5, 920.0, 465.0), (1.0, 1660.0, 430.0)], us)
                    draw_sec_sprite(frame, bee_fr, None, None, lx - 140.0, cy=ly - 55.0, target_w=125.0, t=t, flap_hz=5.0, bob_amp=10.0)
                    draw_sec_sprite(frame, bfly_or, None, None, 1380.0 + 60.0 * math.sin(t * 0.9), 630.0, 112.0, t, flap_hz=4.0, bob_amp=18.0)
                    wing_phase += 5.2 * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 21.0, 15.0)
                    rig.composite(frame, "three_quarter_r", lx, ly, 235.0, wing_up_deg=wu, wing_lo_deg=wl, wing_blur=0.5, tilt_deg=tilt_sp.step(max(-8, min(8, vy * 0.02)), dt), blink_amt=cel_blink_curve(t, [3.2, 7.6]), env_light=LIGHT_DAWN)
                    add_directional_sun_haze(frame, (0.20, 0.14), (1.0, 0.90, 0.72), 0.06)
                    draw_seasonal_particles_v7(frame, t, "pollen", 10, 101)
                    draw_title_card_v7(frame, t)
                elif u < 0.70:
                    us = (u - 0.36) / 0.34
                    frame = render_living_plate(st["hives"], st["hives_dp"], t, pan_x=-20.0 + 44.0 * smootherstep(us), zoom=1.04, wind_amp_px=3.0)
                    draw_soft_clouds(frame, t, clouds_day)
                    lx, ly, _, _ = hermite_eval([(0.0, 380.0, 520.0), (0.5, 760.0, 470.0), (1.0, 1060.0, 515.0)], us)
                    draw_sec_sprite(frame, bee_fr, None, None, 1260.0 + 30.0 * math.sin(t * 1.6), 495.0, 140.0, t, facing=-1.0, flap_hz=4.8, bob_amp=12.0)
                    wing_phase += 5.0 * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 20.0, 14.0)
                    rig.composite(frame, "profile_r" if us < 0.6 else "three_quarter_r", lx, ly, 248.0, wing_up_deg=wu, wing_lo_deg=wl, wing_blur=0.45, tilt_deg=tilt_sp.step(4.0, dt), blink_amt=cel_blink_curve(t, [15.5, 19.8]), env_light=LIGHT_DAWN)
                    draw_seasonal_particles_v7(frame, t, "pollen", 9, 102)
                else:
                    us = (u - 0.70) / 0.30
                    frame = render_living_plate(st["hives"], st["hives_dp"], t, pan_x=22.0 + 18.0 * us, zoom=1.07 + 0.03 * us, wind_amp_px=2.6)
                    draw_soft_clouds(frame, t, clouds_day)
                    wing_phase += 3.6 * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 14.0, 10.0)
                    pk = "back" if us < 0.62 else "three_quarter_r"
                    rig.composite(frame, pk, 860.0, 585.0 + 6.0 * math.sin(t * 1.5), 295.0, wing_up_deg=wu, wing_lo_deg=wl, tilt_deg=tilt_sp.step(-3.0 if pk == "back" else 3.0, dt), blink_amt=cel_blink_curve(t, [29.2]), env_light=LIGHT_DAWN)
                    draw_seasonal_particles_v7(frame, t, "pollen", 9, 103)
                frame = apply_cinema_grade_v7(frame, fi, mood="dawn")
                if fi < 14:
                    frame *= smootherstep(fi / 13.0)

            elif sid == "sc_02":
                if u < 0.54:
                    us = u / 0.54
                    frame = render_living_plate(st["atelier"], st["atelier_dp"], t, pan_x=-16.0 + 30.0 * smootherstep(us), zoom=1.03 + 0.02 * us, wind_amp_px=0.0)
                    # Grounded on wooden table beside the glowing honey jar with real contact shadow!
                    wing_phase += 2.2 * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 8.0, 6.0, base_deg=-8.0)
                    pk = "read_map" if us < 0.45 else "three_quarter_r"
                    rig.composite(frame, pk, 660.0 + 35.0 * smootherstep(us), 748.0, 290.0, anchor="foot", contact_shadow_strength=0.88, contact_shadow_rx=72.0, contact_shadow_ry=15.0, wing_up_deg=wu, wing_lo_deg=wl, tilt_deg=tilt_sp.step(2.0 * math.sin(t * 1.3), dt), viseme=vis if pk == "three_quarter_r" else "closed", blink_amt=cel_blink_curve(t, [3.0, 7.6, 11.2]), env_light=LIGHT_ATELIER)
                    add_directional_sun_haze(frame, (0.76, 0.28), (1.0, 0.88, 0.62), 0.07)
                    draw_seasonal_particles_v7(frame, t, "pollen", 8, 201, wind_vx=10.0)
                    frame = apply_cinema_grade_v7(frame, fi, mood="atelier")
                else:
                    us = (u - 0.54) / 0.46
                    frame = render_living_plate(st["door"], st["door_dp"], t, pan_x=-18.0 + 48.0 * smootherstep(us), zoom=1.04, wind_amp_px=2.8)
                    draw_soft_clouds(frame, t, clouds_day)
                    if us < 0.40:
                        antic = smoothstep(0.24, 0.40, us)
                        lx, ly, sq = 650.0, 635.0 + 12.0 * antic, 1.0 - 0.07 * antic
                        pk = "three_quarter_r"
                    else:
                        uf = (us - 0.40) / 0.60
                        lx, ly, _, _ = hermite_eval([(0.0, 650.0, 635.0), (0.5, 1140.0, 485.0), (1.0, 1780.0, 405.0)], uf)
                        sq = 1.0 + 0.04 * math.sin(uf * math.pi)
                        pk = "profile_r"
                    draw_sec_sprite(frame, bee_fr, None, None, 470.0, 600.0, 155.0, t, flap_hz=4.5, bob_amp=9.0)
                    wing_phase += (3.8 + 1.8 * smoothstep(0.35, 0.55, us)) * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 21.0, 15.0)
                    rig.composite(frame, pk, lx, ly, 265.0, wing_up_deg=wu, wing_lo_deg=wl, wing_blur=0.48, tilt_deg=tilt_sp.step(6.0 if pk == "profile_r" else 0.0, dt), squash_y=sq, viseme=vis if pk == "three_quarter_r" else "closed", blink_amt=cel_blink_curve(t, [15.8]), env_light=LIGHT_MORNING_HILLS)
                    draw_seasonal_particles_v7(frame, t, "pollen", 9, 202)
                    frame = apply_cinema_grade_v7(frame, fi, mood="morning_hills")

            elif sid == "sc_03":
                pan_x = -28.0 + ue * 58.0
                frame = render_living_plate(st["hills"], st["hills_dp"], t, pan_x=pan_x, zoom=1.04 + 0.03 * math.sin(u * math.pi), wind_amp_px=2.8, sky_cutoff_y=0.38)
                draw_soft_clouds(frame, t, clouds_day, pan_x=pan_x)
                add_water_glints(frame, st["river"], t)
                draw_swallows(frame, t, swallows)
                lx, ly, _, vy = hermite_eval([(0.0, 190.0, 480.0), (0.35, 760.0, 390.0), (0.70, 1260.0, 520.0), (1.0, 1780.0, 425.0)], u)
                draw_sec_sprite(frame, st["bird_c"], None, st["bird_b"], 380.0 + 960.0 * u, 285.0, 155.0, t, angle_deg=-7.0, bob_amp=14.0, blinking=(cel_blink_curve(t, [5.5, 13.0]) > 0.5))
                wing_phase += 5.4 * dt * 2.0 * math.pi
                wu, wl = rig.wing_angles(wing_phase, 22.0, 16.0)
                rig.composite(frame, "profile_r", lx, ly, 232.0, wing_up_deg=wu, wing_lo_deg=wl, wing_blur=0.55, tilt_deg=tilt_sp.step(max(-9, min(10, vy * 0.025 + 4.0)), dt), blink_amt=cel_blink_curve(t, [4.2, 11.4, 17.6]), env_light=LIGHT_MORNING_HILLS)
                add_directional_sun_haze(frame, (0.80, 0.14), (1.0, 0.94, 0.78), 0.05)
                draw_seasonal_particles_v7(frame, t, "pollen", 9, 301)
                frame = apply_cinema_grade_v7(frame, fi, mood="morning_hills")

            elif sid == "sc_04":
                pan_x = -20.0 + ue * 44.0
                frame = render_living_plate(st["bg"], st["dp"], t, pan_x=pan_x, zoom=1.03 + 0.03 * ue, wind_amp_px=2.4)
                add_water_glints(frame, st["river"], t)
                draw_sec_sprite(frame, bfly_or, None, None, 790.0 + 125.0 * math.sin(t * 1.1), 540.0 + 38.0 * math.cos(t * 1.5), 128.0, t, flap_hz=4.2)
                lx, ly, _, _ = hermite_eval([(0.0, 260.0, 520.0), (0.45, 760.0, 485.0), (0.72, 860.0, 505.0), (1.0, 1780.0, 445.0)], u)
                pk = "three_quarter_r" if u < 0.78 else "profile_r"
                wing_phase += 4.8 * dt * 2.0 * math.pi
                wu, wl = rig.wing_angles(wing_phase, 20.0, 14.0)
                rig.composite(frame, pk, lx, ly, 260.0, wing_up_deg=wu, wing_lo_deg=wl, wing_blur=0.42, tilt_deg=tilt_sp.step(4.0 * math.sin(t * 1.3), dt), viseme=vis if pk == "three_quarter_r" else "closed", blink_amt=cel_blink_curve(t, [3.4, 9.2, 16.0]), env_light=LIGHT_FOUNTAIN_SHADE)
                draw_seasonal_particles_v7(frame, t, "mist", 6, 401, wind_vx=18.0)
                draw_seasonal_particles_v7(frame, t, "pollen", 8, 402)
                frame = apply_cinema_grade_v7(frame, fi, mood="fountain")

            elif sid == "sc_07":
                frame = render_living_plate(st["bg"], st["dp"], t, pan_x=-14.0 + 28.0 * ue, zoom=1.03, wind_amp_px=3.0)
                draw_soft_clouds(frame, t, clouds_day)
                ttalk = g_talk("Tulipe 1", fi) or g_talk("Tulipe 2", fi)
                tblink = cel_blink_curve(t, [2.6, 7.8, 14.2, 21.6]) > 0.5
                # Joyful dancing tulip choreography (independent rhythm bounce!)
                sway_tul = 6.2 * math.sin(t * 3.1)
                bob_tul = 18.0 * abs(math.sin(t * 3.1))
                draw_sec_sprite(frame, st["tul_c"], st["tul_t"], st["tul_b"], 1300.0, 682.0 - bob_tul, 560.0, t, angle_deg=sway_tul, talking=ttalk, blinking=tblink, shadow_rx=140.0)
                wing_phase += 4.6 * dt * 2.0 * math.pi
                wu, wl = rig.wing_angles(wing_phase, 19.0, 14.0)
                pk = "laugh" if (0.36 <= u <= 0.80) else "three_quarter_r"
                bounce_l = 12.0 * abs(math.sin(t * 5.0)) if pk == "laugh" else 7.0 * math.sin(t * 2.0)
                rig.composite(frame, pk, 560.0, 560.0 - bounce_l, 295.0, wing_up_deg=wu, wing_lo_deg=wl, tilt_deg=tilt_sp.step(4.0 * math.sin(t * 2.4), dt), squash_y=1.0 + 0.04 * math.sin(t * 5.0) if pk == "laugh" else 1.0, viseme=vis if pk == "three_quarter_r" else "closed", blink_amt=cel_blink_curve(t, [4.2, 11.4, 19.0]), env_light=LIGHT_POPPY_DAY)
                draw_seasonal_particles_v7(frame, t, "pollen", 9, 701)
                frame = apply_cinema_grade_v7(frame, fi, mood="poppy_day")

            elif sid == "sc_08":
                frame = render_living_plate(st["bg"], st["dp"], t, pan_x=-12.0 + 24.0 * ue, zoom=1.03, wind_amp_px=2.6)
                draw_soft_clouds(frame, t, clouds_day)
                mtalk = g_talk("Marguerite 1", fi)
                mblink = cel_blink_curve(t, [3.2, 9.8, 15.6, 20.8]) > 0.5
                blush = smoothstep(9.0, 13.0, t)
                draw_sec_sprite(frame, st["daisy_c"], st["daisy_t"], st["daisy_b"], 1245.0, 690.0, 495.0, t, angle_deg=3.0 * math.sin(t * 1.6), talking=mtalk, blinking=mblink, bob_amp=5.0, tint=(1.0, 1.0 - 0.05 * blush, 1.0 - 0.05 * blush), shadow_rx=130.0)
                wing_phase += 4.2 * dt * 2.0 * math.pi
                wu, wl = rig.wing_angles(wing_phase, 17.0, 12.0)
                rig.composite(frame, "three_quarter_r", 675.0, 515.0 + 7.0 * math.sin(t * 2.0), 285.0, wing_up_deg=wu, wing_lo_deg=wl, tilt_deg=tilt_sp.step(3.2 * math.sin(t * 1.2), dt), viseme=vis, blink_amt=cel_blink_curve(t, [4.5, 11.2, 18.0]), env_light=LIGHT_MORNING_HILLS)
                draw_seasonal_particles_v7(frame, t, "pollen", 9, 801)
                frame = apply_cinema_grade_v7(frame, fi, mood="morning_hills")

            elif sid == "sc_09":
                if u < 0.56:
                    frame = render_living_plate(st["bg"], st["dp"], t, pan_x=-14.0 + 26.0 * (u / 0.56), zoom=1.03, wind_amp_px=2.2)
                    draw_sec_sprite(frame, st["rose_c"], None, st["rose_b"], 1345.0, 665.0, 495.0, t, angle_deg=2.2 * math.sin(t * 1.4), blinking=(cel_blink_curve(t, [3.5, 10.2]) > 0.5), shadow_rx=125.0)
                    wing_phase += 4.3 * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 18.0, 13.0)
                    rig.composite(frame, "three_quarter_r", 590.0 + 40.0 * (u / 0.56), 540.0 + 8.0 * math.sin(t * 1.9), 285.0, wing_up_deg=wu, wing_lo_deg=wl, tilt_deg=tilt_sp.step(3.0, dt), viseme=vis, blink_amt=cel_blink_curve(t, [3.2, 8.8]), env_light=LIGHT_POPPY_DAY)
                else:
                    # Dedicated close-up savoring the rose perfume with eyes happily closed!
                    us = (u - 0.56) / 0.44
                    frame = render_living_plate(st["bokeh"], np.full((H, W), 0.25, dtype=np.float32), t, pan_x=10.0 * us, zoom=1.02 + 0.04 * smootherstep(us), wind_amp_px=1.4, sky_cutoff_y=0.05)
                    wing_phase += 3.6 * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 14.0, 10.0)
                    rig.composite(frame, "three_quarter_r", 920.0, 560.0 + 8.0 * math.sin(t * 1.5), 485.0, wing_up_deg=wu, wing_lo_deg=wl, tilt_deg=tilt_sp.step(-4.0 * math.sin(us * math.pi), dt), viseme="smile", blink_amt=1.0 if (0.28 <= us <= 0.78) else 0.0, env_light=LIGHT_POPPY_CLOSEUP)
                draw_seasonal_particles_v7(frame, t, "petals", 8, 901, wind_vx=20.0)
                frame = apply_cinema_grade_v7(frame, fi, mood="poppy_day")

            elif sid == "sc_10":
                sun_t = g_talk("Vieux Tournesol", fi)
                # TRUE CINEMA SHOT / REVERSE-SHOT DIALOGUE!
                if (0.26 <= u < 0.55) or (0.72 <= u < 0.90):
                    # Reverse-shot closer on Vieux Tournesol speaking!
                    bg_s = st["sun_cu_t"] if sun_t else st["sun_cu_c"]
                    frame = render_living_plate(bg_s, st["sun_cu_dp"], t, pan_x=-6.0 + 12.0 * u, zoom=1.03, wind_amp_px=1.6, sky_cutoff_y=0.18)
                    wing_phase += 3.8 * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 15.0, 11.0)
                    rig.composite(frame, "three_quarter_r", 230.0, 665.0 + 6.0 * math.sin(t * 1.6), 255.0, wing_up_deg=wu, wing_lo_deg=wl, tilt_deg=tilt_sp.step(-3.0, dt), viseme="smile", blink_amt=cel_blink_curve(t, [10.5, 16.0, 25.0]), env_light=LIGHT_GOLDEN_HOUR)
                else:
                    # Wide establishing / listening two-shot
                    bg_s = st["t"] if sun_t else st["c"]
                    frame = render_living_plate(bg_s, st["dp"], t, pan_x=-10.0 + 20.0 * ue, zoom=1.02 + 0.02 * ue, wind_amp_px=2.2, sky_cutoff_y=0.35)
                    draw_soft_clouds(frame, t, clouds_gold)
                    wing_phase += 4.0 * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 16.0, 12.0)
                    rig.composite(frame, "three_quarter_r", 510.0, 620.0 + 7.0 * math.sin(t * 1.8), 290.0, wing_up_deg=wu, wing_lo_deg=wl, tilt_deg=tilt_sp.step(-4.0, dt), viseme="smile", blink_amt=cel_blink_curve(t, [4.0, 19.5, 29.8]), env_light=LIGHT_GOLDEN_HOUR)
                add_directional_sun_haze(frame, (0.78, 0.16), (1.0, 0.90, 0.64), 0.06)
                draw_seasonal_particles_v7(frame, t, "pollen", 9, 1001)
                frame = apply_cinema_grade_v7(frame, fi, mood="golden_hour")

            elif sid == "sc_11":
                frame = render_living_plate(st["bg"], st["dp"], t, pan_x=-14.0 + 28.0 * ue, pan_y=10.0 * (1.0 - ue), zoom=1.03, wind_amp_px=1.6)
                add_water_glints(frame, st["river"], t)
                lx, ly, _, _ = hermite_eval([(0.0, 410.0, 505.0), (0.5, 650.0, 530.0), (1.0, 745.0, 515.0)], u)
                pk = "read_map" if u < 0.68 else "back"
                wing_phase += 4.2 * dt * 2.0 * math.pi
                wu, wl = rig.wing_angles(wing_phase, 17.0, 12.0)
                rig.composite(frame, pk, lx, ly, 278.0, wing_up_deg=wu, wing_lo_deg=wl, tilt_deg=tilt_sp.step(2.0 * math.sin(t * 1.4), dt), blink_amt=cel_blink_curve(t, [4.2, 10.6]), env_light=LIGHT_WATERFALL_MIST)
                draw_seasonal_particles_v7(frame, t, "mist", 9, 1101, wind_vx=22.0)
                frame = apply_cinema_grade_v7(frame, fi, mood="waterfall")

            elif sid == "sc_12":
                frame = render_living_plate(st["bg"], st["dp"], t, pan_x=-14.0 + 28.0 * ue, zoom=1.03, wind_amp_px=2.2)
                draw_soft_clouds(frame, t, clouds_day)
                # Independent organic rhythms for each animal friend!
                draw_sec_sprite(frame, st["lap_c"], None, st["lap_b"], 1465.0, 668.0, 355.0, t, bob_amp=4.5, bob_hz=0.95, blinking=(cel_blink_curve(t, [2.8, 9.2, 16.5, 22.8]) > 0.5), shadow_rx=110.0)
                draw_sec_sprite(frame, st["brd_c"], None, st["brd_b"], 430.0, 675.0, 210.0, t, facing=-1.0, bob_amp=6.0, bob_hz=1.45, blinking=(cel_blink_curve(t, [4.4, 11.8, 19.6]) > 0.5), shadow_rx=65.0)
                draw_sec_sprite(frame, st["pou_c"], None, st["pou_b"], 695.0, 725.0, 182.0, t, bob_amp=7.0, bob_hz=1.85, blinking=(cel_blink_curve(t, [5.2, 13.4, 21.0]) > 0.5), shadow_rx=58.0)
                draw_sec_sprite(frame, st["cocci"], None, None, 1155.0 + 18.0 * math.sin(t * 0.7), 785.0, 90.0, t, angle_deg=-8.0 + 4.0 * math.sin(t * 1.9))
                wing_phase += 4.5 * dt * 2.0 * math.pi
                wu, wl = rig.wing_angles(wing_phase, 19.0, 14.0)
                rig.composite(frame, "three_quarter_r", 895.0 + 28.0 * math.sin(t * 0.8), 510.0 + 8.0 * math.sin(t * 2.0), 275.0, wing_up_deg=wu, wing_lo_deg=wl, tilt_deg=tilt_sp.step(3.0 * math.sin(t * 1.5), dt), viseme=vis, blink_amt=cel_blink_curve(t, [3.6, 10.4, 17.8, 23.4]), env_light=LIGHT_MORNING_HILLS)
                draw_seasonal_particles_v7(frame, t, "pollen", 9, 1201)
                frame = apply_cinema_grade_v7(frame, fi, mood="morning_hills")

            elif sid in ("sc_13", "sc_14"):
                rev_u = smoothstep(0.42, 0.78, u)
                f_t = render_living_plate(st["tired"], st["dp"], t, pan_x=-12.0 + 24.0 * ue, zoom=1.03, wind_amp_px=2.0)
                f_a = render_living_plate(st["awake"], st["dp"], t, pan_x=-12.0 + 24.0 * ue, zoom=1.03, wind_amp_px=2.6)
                cx_rev = (740.0, 620.0) if sid == "sc_13" else (1200.0, 680.0)
                frame = localized_revival_blend(f_t, f_a, cx_rev, rev_u)

                pk = "three_quarter_l" if sid == "sc_13" else "three_quarter_r"
                lx = 1140.0 if sid == "sc_13" else 560.0
                ly = 490.0 + 8.0 * math.sin(t * 1.9)
                wing_phase += 4.3 * dt * 2.0 * math.pi
                wu, wl = rig.wing_angles(wing_phase, 18.0, 13.0)
                info = rig.composite(frame, pk, lx, ly, 285.0, wing_up_deg=wu, wing_lo_deg=wl, tilt_deg=tilt_sp.step(-4.0 if sid == "sc_13" else 4.0, dt), viseme=vis if sid == "sc_14" else "smile", blink_amt=cel_blink_curve(t, [3.8, 10.5, 17.5]), env_light=LIGHT_POPPY_DAY)
                if 0.30 <= u <= 0.68:
                    draw_subtle_pollen_stream(frame, tuple(info["basket_world_xy"]), cx_rev, (u - 0.30) / 0.38, t)
                draw_seasonal_particles_v7(frame, t, "pollen", 11, 1301 if sid == "sc_13" else 1401)
                frame = apply_cinema_grade_v7(frame, fi, mood="poppy_day")

            elif sid == "sc_15":
                bp_talk = g_talk("Papillon violet", fi)
                if u < 0.68:
                    us = u / 0.68
                    frame = render_living_plate(st["trail"], st["trail_dp"], t, pan_x=-14.0 + 28.0 * us, zoom=1.03, wind_amp_px=2.2)
                    draw_soft_clouds(frame, t, clouds_gold)
                    lx, ly, _, _ = hermite_eval([(0.0, 560.0, 520.0), (0.5, 1280.0, 470.0), (1.0, 460.0, 475.0)], us)
                    draw_sec_sprite(frame, bfly_pu_c, bfly_pu_t, None, lx + (220.0 if us > 0.4 else 620.0 * (1.0 - us)), ly + 22.0, 210.0, t, facing=-1.0, flap_hz=4.0, talking=bp_talk)
                    wing_phase += 4.6 * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 19.0, 14.0)
                    pk = "three_quarter_r" if us < 0.4 else "three_quarter_l"
                    rig.composite(frame, pk, lx, ly, 275.0, wing_up_deg=wu, wing_lo_deg=wl, tilt_deg=tilt_sp.step(-4.0 if pk == "three_quarter_l" else 3.0, dt), viseme=vis if pk == "three_quarter_r" else "closed", blink_amt=cel_blink_curve(t, [3.6, 11.4, 16.5]), env_light=LIGHT_GOLDEN_HOUR)
                else:
                    us = (u - 0.68) / 0.32
                    # Graded warmly into cohesive dusk (no jarring noon flash!)
                    frame = render_living_plate(st["valley"], st["valley_dp"], t, pan_x=-16.0 + 32.0 * us, zoom=1.03, wind_amp_px=2.4)
                    draw_sec_sprite(frame, bfly_or, None, None, 1420.0, 455.0, 155.0, t, facing=-1.0, flap_hz=4.2, bob_amp=16.0)
                    draw_sec_sprite(frame, bfly_pu_c, bfly_pu_t, None, 1170.0, 505.0, 210.0, t, facing=-1.0, flap_hz=4.5, talking=bp_talk)
                    wing_phase += 4.5 * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 19.0, 14.0)
                    rig.composite(frame, "three_quarter_r", 640.0, 520.0 + 8.0 * math.sin(t * 2.0), 280.0, wing_up_deg=wu, wing_lo_deg=wl, tilt_deg=tilt_sp.step(2.0, dt), viseme=vis, blink_amt=cel_blink_curve(t, [22.0, 25.8]), env_light=LIGHT_GOLDEN_HOUR)
                draw_seasonal_particles_v7(frame, t, "pollen", 9, 1501)
                frame = apply_cinema_grade_v7(frame, fi, mood="golden_hour")

            elif sid == "sc_16":
                frame = render_living_plate(st["bg"], st["dp"], t, pan_x=-10.0 + 20.0 * ue, zoom=1.03, wind_amp_px=1.6)
                draw_soft_clouds(frame, t, clouds_gold)
                wing_phase += 2.6 * dt * 2.0 * math.pi
                wu, wl = rig.wing_angles(wing_phase, 8.0, 6.0, base_deg=-8.0)
                if u < 0.36:
                    pk, lx, ly = "back", 555.0, 640.0
                elif u < 0.72:
                    pk, lx, ly = "three_quarter_r", 565.0, 625.0
                else:
                    pk, lx, ly = "sleep", 605.0, 610.0
                rig.composite(frame, pk, lx, ly, 295.0, contact_shadow_strength=0.65, wing_up_deg=wu, wing_lo_deg=wl, tilt_deg=tilt_sp.step(2.0 * math.sin(t * 0.8), dt), viseme=vis if pk == "three_quarter_r" else "closed", blink_amt=cel_blink_curve(t, [13.5, 16.8]), env_light=LIGHT_GOLDEN_HOUR)
                add_directional_sun_haze(frame, (0.68, 0.44), (1.0, 0.76, 0.40), 0.085)
                draw_seasonal_particles_v7(frame, t, "fireflies" if u > 0.65 else "pollen", 12, 1601)
                frame = apply_cinema_grade_v7(frame, fi, mood="golden_hour")

            elif sid == "sc_17":
                if u < 0.54:
                    frame = render_living_plate(st["poppy"], st["poppy_dp"], t, pan_x=-12.0 + 24.0 * (u / 0.54), zoom=1.03, wind_amp_px=2.8)
                    draw_sec_sprite(frame, st["cocci"], None, None, 1380.0, 742.0, 96.0, t, angle_deg=-5.0)
                    wing_phase += 4.2 * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 17.0, 12.0)
                    rig.composite(frame, "three_quarter_r", 860.0 + 180.0 * (1.0 - u / 0.54), 590.0 + 8.0 * math.sin(t * 1.9), 285.0, wing_up_deg=wu, wing_lo_deg=wl, tilt_deg=tilt_sp.step(3.0, dt), viseme=vis, blink_amt=cel_blink_curve(t, [4.0, 11.2]), env_light=LIGHT_GOLDEN_HOUR)
                else:
                    us = (u - 0.54) / 0.46
                    frame = render_living_plate(st["rain"], st["rain_dp"], t, pan_x=-14.0 + 28.0 * us, zoom=1.03, wind_amp_px=2.8)
                    lx, ly, _, _ = hermite_eval([(0.0, 480.0, 480.0), (0.5, 980.0, 395.0), (1.0, 1520.0, 455.0)], us)
                    wing_phase += 5.0 * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 20.0, 14.0)
                    rig.composite(frame, "profile_r" if us > 0.55 else "three_quarter_r", lx, ly, 255.0, wing_up_deg=wu, wing_lo_deg=wl, wing_blur=0.45, tilt_deg=tilt_sp.step(4.0, dt), blink_amt=cel_blink_curve(t, [22.0, 28.5]), env_light=LIGHT_GOLDEN_HOUR)
                draw_seasonal_particles_v7(frame, t, "petals", 10, 1701, wind_vx=28.0)
                frame = apply_cinema_grade_v7(frame, fi, mood="golden_hour")

            elif sid == "sc_18":
                if u < 0.72:
                    frame = render_living_plate(st["night"], st["night_dp"], t, pan_x=-10.0 + 22.0 * u, zoom=1.03, wind_amp_px=1.6)
                    draw_seasonal_particles_v7(frame, t, "stars", 44, 1801)
                    draw_seasonal_particles_v7(frame, t, "fireflies", 14, 1802)
                    if u < 0.25:
                        us = u / 0.25
                        lx, ly, _, _ = hermite_eval([(0.0, 360.0, 470.0), (1.0, 920.0, 490.0)], us)
                        wing_phase += 4.0 * dt * 2.0 * math.pi
                        wu, wl = rig.wing_angles(wing_phase, 16.0, 11.0)
                        rig.composite(frame, "read_map", lx, ly, 270.0, wing_up_deg=wu, wing_lo_deg=wl, tilt_deg=tilt_sp.step(2.0, dt), blink_amt=cel_blink_curve(t, [3.0, 6.2]), env_light=LIGHT_NIGHT_MOON)
                    elif u < 0.44:
                        draw_shooting_star_v7(frame, t, 11.0, 2.2, (1480.0, 125.0), (520.0, 330.0))
                        wing_phase += 2.6 * dt * 2.0 * math.pi
                        wu, wl = rig.wing_angles(wing_phase, 8.0, 6.0)
                        rig.composite(frame, "back", 640.0, 665.0, 275.0, wing_up_deg=wu, wing_lo_deg=wl, env_light=LIGHT_NIGHT_MOON)
                    else:
                        us = (u - 0.44) / 0.28
                        m1 = smoothstep(0.05, 0.22, us) * (1.0 - smoothstep(0.86, 0.98, us))
                        m2 = smoothstep(0.28, 0.45, us) * (1.0 - smoothstep(0.86, 0.98, us))
                        m3 = smoothstep(0.50, 0.67, us) * (1.0 - smoothstep(0.86, 0.98, us))
                        draw_elegant_medallion(frame, st["med1"], 420.0, 365.0 + 8.0 * math.sin(t * 1.2), 360.0, m1, t)
                        draw_elegant_medallion(frame, st["med2"], 960.0, 310.0 + 8.0 * math.cos(t * 1.1), 375.0, m2, t)
                        draw_elegant_medallion(frame, st["med3"], 1500.0, 365.0 + 8.0 * math.sin(t * 1.3 + 1.0), 360.0, m3, t)
                        wing_phase += 3.5 * dt * 2.0 * math.pi
                        wu, wl = rig.wing_angles(wing_phase, 14.0, 10.0)
                        rig.composite(frame, "front", 960.0, 745.0, 250.0, wing_up_deg=wu, wing_lo_deg=wl, tilt_deg=tilt_sp.step(3.0 * math.sin(t), dt), blink_amt=cel_blink_curve(t, [20.5, 24.8]), env_light=LIGHT_NIGHT_MOON)
                elif u < 0.84:
                    us = (u - 0.72) / 0.12
                    frame = render_living_plate(st["still"], np.full((H, W), 0.35, dtype=np.float32), t, pan_x=-8.0 + 16.0 * us, zoom=1.02 + 0.03 * us, wind_amp_px=0.0)
                    draw_seasonal_particles_v7(frame, t, "fireflies", 16, 1803)
                else:
                    us = (u - 0.84) / 0.16
                    frame = render_living_plate(st["night"], st["night_dp"], t, pan_x=10.0 + 28.0 * us, zoom=1.04, wind_amp_px=1.6)
                    draw_seasonal_particles_v7(frame, t, "stars", 46, 1804)
                    lx, ly, _, _ = hermite_eval([(0.0, 1420.0, 495.0), (0.5, 960.0, 435.0), (1.0, 440.0, 400.0)], us)
                    # Real warm flickering candlelight pooling over night meadow around lantern!
                    draw_lantern_pool_v7(frame, lx + 64.0, ly + 52.0, t, radius=380.0, strength=0.60)
                    wing_phase += 4.2 * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 17.0, 12.0)
                    rig.composite(frame, "hold_lantern", lx, ly, 290.0, wing_up_deg=wu, wing_lo_deg=wl, tilt_deg=tilt_sp.step(-4.0, dt), blink_amt=cel_blink_curve(t, [35.5]), env_light=LIGHT_NIGHT_LANTERN)
                    draw_seasonal_particles_v7(frame, t, "fireflies", 16, 1805)
                frame = apply_cinema_grade_v7(frame, fi, mood="night")

            elif sid == "sc_19":
                # Smooth poetic seasonal vignettes with matched environmental lighting!
                if u < 0.22:
                    us = u / 0.22
                    frame = render_living_plate(st["spring"], st["dp"], t, pan_x=-18.0 + 36.0 * us, zoom=1.03, wind_amp_px=2.6)
                    lx, ly, _, _ = hermite_eval([(0.0, 260.0, 500.0), (1.0, 1600.0, 415.0)], us)
                    wing_phase += 5.0 * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 20.0, 14.0)
                    rig.composite(frame, "three_quarter_r", lx, ly, 270.0, wing_up_deg=wu, wing_lo_deg=wl, wing_blur=0.45, env_light=LIGHT_MORNING_HILLS)
                    draw_seasonal_particles_v7(frame, t, "sakura", 22, 1901)
                    frame = apply_cinema_grade_v7(frame, fi, mood="morning_hills")
                elif u < 0.44:
                    us = (u - 0.22) / 0.22
                    frame = render_living_plate(st["summer"], st["dp"], t, pan_x=-16.0 + 32.0 * us, zoom=1.03, wind_amp_px=2.2)
                    alpha_over_rgba(frame, st["icecream"], 520.0, 680.0, 240.0, angle_deg=-4.0)
                    wing_phase += 4.6 * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 19.0, 14.0)
                    rig.composite(frame, "three_quarter_l", 860.0 + 85.0 * us, 545.0 + 8.0 * math.sin(t * 2.2), 275.0, wing_up_deg=wu, wing_lo_deg=wl, env_light=LIGHT_POPPY_DAY)
                    draw_seasonal_particles_v7(frame, t, "pollen", 10, 1902)
                    frame = apply_cinema_grade_v7(frame, fi, mood="poppy_day")
                elif u < 0.66:
                    us = (u - 0.44) / 0.22
                    frame = render_living_plate(st["autumn"], st["dp"], t, pan_x=-16.0 + 32.0 * us, zoom=1.03, wind_amp_px=2.4)
                    alpha_over_rgba(frame, st["mushrooms"], 1365.0, 745.0, 340.0)
                    draw_sec_sprite(frame, st["ecu_c"], None, st["ecu_b"], 1125.0, 695.0, 310.0, t, bob_amp=4.0, blinking=(cel_blink_curve(t, [18.5, 22.0]) > 0.5), shadow_rx=95.0)
                    wing_phase += 4.4 * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 18.0, 13.0)
                    rig.composite(frame, "three_quarter_r", 640.0 + 115.0 * us, 525.0 + 8.0 * math.sin(t * 2.0), 275.0, wing_up_deg=wu, wing_lo_deg=wl, env_light=LIGHT_AUTUMN)
                    draw_seasonal_particles_v7(frame, t, "autumn", 18, 1903, wind_vx=38.0)
                    frame = apply_cinema_grade_v7(frame, fi, mood="autumn")
                elif u < 0.86:
                    us = (u - 0.66) / 0.20
                    frame = render_living_plate(st["winter"], st["dp"], t, pan_x=-12.0 + 24.0 * us, zoom=1.03, wind_amp_px=0.8)
                    wing_phase += 4.2 * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 17.0, 12.0)
                    # Canonical BD p. 13 winter_bonnet strictly on snow vignette!
                    rig.composite(frame, "winter_bonnet", 1075.0 - 115.0 * us, 545.0 + 9.0 * math.sin(t * 2.0), 290.0, wing_up_deg=wu, wing_lo_deg=wl, env_light=LIGHT_WINTER)
                    draw_seasonal_particles_v7(frame, t, "snow", 32, 1904, wind_vx=18.0)
                    frame = apply_cinema_grade_v7(frame, fi, mood="winter")
                else:
                    us = (u - 0.86) / 0.14
                    frame = render_living_plate(st["poppy"], st["dp"], t, pan_x=-10.0 + 20.0 * us, zoom=1.04, wind_amp_px=2.8)
                    wing_phase += 4.8 * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 20.0, 14.0)
                    rig.composite(frame, "three_quarter_r", 880.0 + 250.0 * us, 485.0 + 8.0 * math.sin(t * 2.1), 275.0, wing_up_deg=wu, wing_lo_deg=wl, viseme=vis, blink_amt=cel_blink_curve(t, [33.2]), env_light=LIGHT_GOLDEN_HOUR)
                    draw_seasonal_particles_v7(frame, t, "pollen", 10, 1905)
                    frame = apply_cinema_grade_v7(frame, fi, mood="golden_hour")

            elif sid == "sc_20":
                frame = render_living_plate(st["bg"], st["dp"], t, pan_x=-12.0 + 24.0 * ue, zoom=1.03, wind_amp_px=2.2)
                draw_soft_clouds(frame, t, clouds_gold)
                draw_sec_sprite(frame, bfly_or, None, None, 370.0 + 60.0 * math.sin(t * 0.8), 525.0, 132.0, t, flap_hz=3.8, bob_amp=18.0)
                draw_sec_sprite(frame, bfly_pu_c, None, None, 1530.0 + 55.0 * math.cos(t * 0.7), 515.0, 152.0, t, facing=-1.0, flap_hz=4.0, bob_amp=18.0)
                if u < 0.44:
                    us = u / 0.44
                    hx, hy = heart_curve_xy(us)
                    if fi % 2 == 0:
                        heart_pts.append((hx, hy))
                    for px, py in heart_pts:
                        ix, iy = int(px), int(py)
                        if 6 <= ix < W - 6 and 6 <= iy < H - 6:
                            yy_p, xx_p = np.mgrid[iy - 6:iy + 7, ix - 6:ix + 7].astype(np.float32)
                            g = np.exp(-(((xx_p - px) ** 2 + (yy_p - py) ** 2) / 14.0)) * 0.58
                            frame[iy - 6:iy + 7, ix - 6:ix + 7] = np.clip(frame[iy - 6:iy + 7, ix - 6:ix + 7] + g[:, :, None] * np.array([1.0, 0.89, 0.44], dtype=np.float32), 0.0, 1.0)
                    pk = "three_quarter_r" if math.cos(us * 2 * math.pi) >= 0 else "three_quarter_l"
                    wing_phase += 4.8 * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 19.0, 14.0)
                    rig.composite(frame, pk, hx, hy, 250.0, wing_up_deg=wu, wing_lo_deg=wl, tilt_deg=tilt_sp.step(4.0, dt), blink_amt=cel_blink_curve(t, [4.5, 10.2]), env_light=LIGHT_GOLDEN_HOUR)
                else:
                    us = (u - 0.44) / 0.56
                    fade_h = 1.0 - 0.55 * us
                    for px, py in heart_pts:
                        ix, iy = int(px), int(py)
                        if 6 <= ix < W - 6 and 6 <= iy < H - 6:
                            yy_p, xx_p = np.mgrid[iy - 6:iy + 7, ix - 6:ix + 7].astype(np.float32)
                            g = np.exp(-(((xx_p - px) ** 2 + (yy_p - py) ** 2) / 14.0)) * 0.48 * fade_h
                            frame[iy - 6:iy + 7, ix - 6:ix + 7] = np.clip(frame[iy - 6:iy + 7, ix - 6:ix + 7] + g[:, :, None] * np.array([1.0, 0.89, 0.44], dtype=np.float32), 0.0, 1.0)
                    wing_phase += 4.2 * dt * 2.0 * math.pi
                    wu, wl = rig.wing_angles(wing_phase, 17.0, 12.0)
                    rig.composite(frame, "front" if us < 0.72 else "three_quarter_r", 960.0, 550.0 + 8.0 * math.sin(t * 1.9), 305.0, wing_up_deg=wu, wing_lo_deg=wl, viseme=vis if us >= 0.72 else "smile", blink_amt=cel_blink_curve(t, [19.5, 25.0, 31.0]), env_light=LIGHT_GOLDEN_HOUR)
                add_directional_sun_haze(frame, (0.50, 0.24), (1.0, 0.89, 0.58), 0.065)
                draw_seasonal_particles_v7(frame, t, "pollen", 11, 2001)
                frame = apply_cinema_grade_v7(frame, fi, mood="golden_hour")

            elif sid == "credits_final":
                # COMPLETELY REDESIGNED CINEMATIC CREDITS: zero opaque beige box, zero cropped text!
                frame = render_living_plate(st["night"], st["night_dp"], t, pan_x=-8.0 + 16.0 * ue, zoom=1.02, wind_amp_px=1.2)
                draw_seasonal_particles_v7(frame, t, "stars", 52, 2101)
                draw_seasonal_particles_v7(frame, t, "fireflies", 14, 2102)
                draw_shooting_star_v7(frame, t, 8.5, 2.2, (1520.0, 120.0), (760.0, 360.0))

                # Soft atmospheric indigo left scrim (transparent gradient — lets night meadow breathe!)
                scrim_x = np.clip(1.0 - (np.arange(W, dtype=np.float32) - 940.0) / 420.0, 0.0, 1.0)[None, :, None]
                frame *= (1.0 - 0.54 * scrim_x * smoothstep(0.0, 1.2, t))

                # Color-matched moonlit canonical BD p. 15 Lili on the right with subtle moonlight rim
                p15 = st["p15_lili"].copy()
                p15[:, :, :3] = np.clip(p15[:, :, :3] * np.array([0.82, 0.86, 0.98], dtype=np.float32), 0.0, 1.0)
                alpha_over_rgba(frame, p15, 1520.0, 560.0 + 11.0 * math.sin(t * 1.25), 500.0, angle_deg=1.8 * math.sin(t * 0.85))

                credits_lines = [
                    ("L'ABEILLE VOYAGEUSE", True, 44, (255, 232, 168)),
                    ("Un voyage au cœur des fleurs", False, 25, (230, 224, 210)),
                    ("", False, 20, (255, 255, 255)),
                    ("... Texte intégral et inédit ...", False, 26, (236, 232, 222)),
                    ("Illustrations de Jérémy V.", True, 32, (255, 240, 200)),
                    ("Couverture de P. SWILLE.V", False, 26, (236, 232, 222)),
                    ("IA", False, 24, (215, 215, 210)),
                    ("", False, 20, (255, 255, 255)),
                    ("Anjou Édition Pour Les Nuls", True, 30, (255, 214, 148)),
                    ("http://anjou-edition-pour-les-nuls.ags49.fr", False, 22, (215, 222, 234)),
                    ("Dépôt légal du : 6 juillet 2020", False, 24, (226, 226, 222)),
                    ("à : 92 INPI - Courbevoie - France", False, 24, (226, 226, 222)),
                    ("(Publication destinée à la jeunesse).", False, 22, (210, 214, 220)),
                    ("", False, 22, (255, 255, 255)),
                    ("— ÉDITION CINÉMA D'ANIMATION 2D V7 —", True, 28, (255, 220, 152)),
                    ("Réalisation, animation 2D & éclairage : Studio Local V7", False, 23, (226, 230, 238)),
                    ("Voix françaises : Qwen3-TTS 1.7B VoiceDesign & ChatterBox 23L", False, 23, (226, 230, 238)),
                    ("Musique originale : Ouverture Sol Majeur & Final Fa Majeur", False, 23, (226, 230, 238)),
                    ("", False, 22, (255, 255, 255)),
                    ("Merci pour votre voyage avec Lili !", True, 32, (255, 232, 168)),
                ]
                # Render credits into a feathered top/bottom masked canvas -> ZERO harsh clipping!
                px0, py0, pw, ph = 90, 95, 1080, 890
                pil_cr = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
                dr_cr = ImageDraw.Draw(pil_cr)
                scroll_y = int(round(ph - 40 - u * 1580.0))
                yy_cur = scroll_y
                for txt, is_b, fsz, col in credits_lines:
                    if txt:
                        fnt = load_font(fsz, bold=is_b)
                        bb = dr_cr.textbbox((0, 0), txt, font=fnt)
                        tw = bb[2] - bb[0]
                        tx = (pw - tw) // 2
                        if -60 <= yy_cur <= ph + 20:
                            dr_cr.text((tx + 2, yy_cur + 2), txt, font=fnt, fill=(8, 12, 24, 195))
                            dr_cr.text((tx, yy_cur), txt, font=fnt, fill=(*col, 255))
                    yy_cur += int(fsz * 1.65)
                cr_arr = np.asarray(pil_cr, dtype=np.float32) / 255.0
                # Soft vertical alpha fade mask at top & bottom borders!
                ym = np.ones((ph, 1, 1), dtype=np.float32)
                ym[:110, 0, 0] = np.linspace(0.0, 1.0, 110, dtype=np.float32)
                ym[-110:, 0, 0] = np.linspace(1.0, 0.0, 110, dtype=np.float32)
                ca = cr_arr[:, :, 3:4] * ym
                frame[py0:py0 + ph, px0:px0 + pw] = frame[py0:py0 + ph, px0:px0 + pw] * (1.0 - ca) + cr_arr[:, :, :3] * ca

                frame = apply_cinema_grade_v7(frame, fi, mood="night")
                if fi >= nf - 45:
                    frame *= (1.0 - smootherstep((fi - (nf - 45)) / 44.0))

            u8 = np.clip(frame * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
            proc.stdin.write(u8.tobytes())

        proc.stdin.close()
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"FFmpeg encode failed on {sid} (rc={rc})")
        pr = ffprobe_summary(tmp_mp4)
        if pr["nb_frames"] != nf:
            raise RuntimeError(f"Frame mismatch on {sid}: expected {nf}, got {pr['nb_frames']}")
        os.replace(tmp_mp4, out_mp4)
    finally:
        if proc.poll() is None:
            try:
                proc.stdin.close()
            except Exception:
                pass
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                p_k = proc.kill()
        if tmp_mp4.exists():
            try:
                tmp_mp4.unlink()
            except OSError:
                pass

    print(f"  [V7 RENDERED] {sid}.mp4 ({nf}f = {dur_s:.2f}s, {out_mp4.stat().st_size / 1e6:.1f} MB)", flush=True)
    return sid


def _worker(args: tuple[dict[str, Any], float]) -> str:
    cv2.setNumThreads(2)
    return render_one_scene(args[0], args[1])


def assemble_master_v7(schedules: list[dict[str, Any]]) -> None:
    print("=== ASSEMBLING FULL FILM V7 MASTER (21 SCENES + CHAPTERS) ===", flush=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    concat_lines = []
    ffmeta = [";FFMETADATA1", "title=L'Abeille Voyageuse - Édition Cinéma d'Animation 2D V7", "artist=Anjou Edition / Studio Local V7"]
    f_cur = 0
    for sc in schedules:
        sp = SCENES_DIR / f"{sc['scene_id']}.mp4"
        if not sp.exists():
            raise FileNotFoundError(f"Missing scene MP4: {sp}")
        pr = ffprobe_summary(sp)
        nf = pr["nb_frames"]
        concat_lines.append(f"file '{sp.as_posix()}'")
        ffmeta.extend([
            "[CHAPTER]",
            "TIMEBASE=1/30",
            f"START={f_cur}",
            f"END={f_cur + nf}",
            f"title=Scene {sc['scene_number']:02d} - {sc['title']}",
        ])
        f_cur += nf

    concat_txt = TMP_DIR / "concat_v7.txt"
    meta_txt = TMP_DIR / "ffmetadata_v7.txt"
    tmp_v = TMP_DIR / "master_v7_concat.mp4"
    tmp_master = MASTER_MP4.with_suffix(".tmp.mp4")

    concat_txt.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")
    meta_txt.write_text("\n".join(ffmeta) + "\n", encoding="utf-8")

    # Concat stream copy (all 21 scenes already share exact H.264 High L4.1 1080p30 bt709 + AAC 48kHz -16 LUFS!)
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_txt),
         "-i", str(meta_txt), "-map", "0:v:0", "-map", "0:a:0",
         "-map_metadata", "1", "-map_chapters", "1",
         "-c:v", "copy", "-c:a", "copy",
         "-metadata:s:a:0", "language=fra",
         "-movflags", "+faststart", str(tmp_master)],
        check=True,
    )
    os.replace(tmp_master, MASTER_MP4)
    print(f"=== MASTER V7 COMPLETE: {MASTER_MP4} ({f_cur}f = {f_cur/30.0:.2f}s, {MASTER_MP4.stat().st_size / 1e6:.1f} MB) ===", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Full 21-scene V7 Cinema 2D renderer")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--only", type=str, default="")
    parser.add_argument("--assemble-only", action="store_true")
    args = parser.parse_args()

    schedules = compute_schedules()
    only_set = {x.strip() for x in args.only.split(",") if x.strip()}
    CKPT_PATH.parent.mkdir(parents=True, exist_ok=True)
    ckpt = json.loads(CKPT_PATH.read_text(encoding="utf-8")) if CKPT_PATH.exists() else {"version": "7.0", "scenes": {}}
    sc_ckpt = ckpt.setdefault("scenes", {})

    if not args.assemble_only:
        tasks = []
        bgm_cur = 0.0
        for sc in schedules:
            sid = sc["scene_id"]
            if sid in ("sc_05", "sc_06"):
                sc_ckpt[sid] = {"status": "pilot_v7_handoff", "n_frames": sc["n_frames"], "duration_s": sc["duration_s"]}
                atomic_write_json(CKPT_PATH, ckpt)
                continue
            cur_b = bgm_cur
            if sid not in ("sc_01", "sc_20", "credits_final"):
                bgm_cur += sc["duration_s"]
            if only_set and sid not in only_set:
                continue
            sp = SCENES_DIR / f"{sid}.mp4"
            if not args.force and sid in sc_ckpt and sp.exists():
                print(f"  [SKIP-CKPT] {sid}.mp4", flush=True)
                continue
            tasks.append((sc, cur_b))

        if tasks:
            tasks.sort(key=lambda x: x[0]["n_frames"], reverse=True)
            n_w = max(1, min(args.workers, len(tasks)))
            print(f"=== RENDERING {len(tasks)} SCENES V7 WITH {n_w} PARALLEL WORKERS ===", flush=True)
            ctx = multiprocessing.get_context("spawn")
            with concurrent.futures.ProcessPoolExecutor(max_workers=n_w, mp_context=ctx) as ex:
                futs = {ex.submit(_worker, item): item[0]["scene_id"] for item in tasks}
                for fut in concurrent.futures.as_completed(futs):
                    done_id = fut.result()
                    sc_ckpt[done_id] = {"status": "rendered_v7"}
                    atomic_write_json(CKPT_PATH, ckpt)

    missing = [s["scene_id"] for s in schedules if not (SCENES_DIR / f"{s['scene_id']}.mp4").exists()]
    if missing:
        print(f"Skipping assembly; missing scenes: {missing}", flush=True)
        return 0
    assemble_master_v7(schedules)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
