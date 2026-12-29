"""
render_film_v8.py — FULL 21-SCENE CINEMA 2D RENDERER (V8)
for L'Abeille Voyageuse.

Produces:
  - Individual scenes: production/v8/scenes/sc_01.mp4 .. sc_20.mp4 + credits_final.mp4
  - Per-scene telemetry: production/v8/scenes/{sid}_telemetry.json
  - Atomic checkpoint: production/v8/checkpoints/v8_film.json
  - Final Masters (V6/V7 untouched!):
      production/masters/L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V8_1080p30.mp4 (CRF 16)
      production/masters/L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V8_1080p30_Partage.mp4 (CRF 21)

Key V8 Upgrades over V7:
  - Canonical Hybrid 13+ Part + Soft-Mesh Cage + Pose-Switching Rig (`LiliCinemaRigV8`)
    with bounded directional iris gaze (<= 3.5 px), 2f/2f/3f Poisson cel blinks
    (`micro_blink`), 9 French FFT spectral visemes, and Spring1D accessory follow-through.
  - Non-duplication Poppy Pilot Handoff (`SPEC §7.1`):
    * sc_05: `pilot_poppy/sc_05_handoff_v8.mp4` + `sc_05_audio_48k.wav` (Beats 1–5, 13.50 s)
    * sc_06: `pilot_poppy/sc_06_handoff_v8.mp4` + `sc_06_audio_48k.wav` (Beats 6–10)
             with the 5.50 s shot/reverse-shot dialogue extension (`ghibli_bg_03.png` /
             `bg_03_poppies_talk.png`, pixel-locked mouth ROI + Lili listening reaction)
             carrying `fleurs_bienvenue_48k.wav` inserted right after Beat 9 before Beat 10!
  - Secondary Cast V8 Upgrades (`motion/physics_world_v8.py`):
    * `sway_flower_blooms_v8` individualized per-bloom sway in SC07, SC08, SC09
    * `apply_secondary_mouth_blink_roi` (`top_roi_diff == 0.0`) across talking cast
    * `compute_eyeline_gaze_toward_lili` across reverse-shots (SC06/07/08/10/12/13/14/15)
  - Physical & Lighting Upgrades:
    * `LanternLightField` flickering 2D point light + ground pool in SC18
    * Golden hour / rainbow dusk lighting in SC16 / SC17 / SC19
    * Clean localized revival blend + golden pollen particles in SC13 / SC14 (zero ghosting)
    * `winter_bonnet` strictly gated ONLY to SC19 snow vignette; straw hat restored on "Bzzz..."
    * Verbatim p.15 BD credits cleanly masked on night sky with moonlit Lili harmonized
  - Bounded <= 5 CPU workers (`hw_profile_v8.json`), `gc.collect()` between scenes,
    atomic temp-file + `os.replace()` checkpoints, 21 MP4 chapters, 2-pass EBU R128.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import gc
import hashlib
import json
import math
import multiprocessing
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

V8_DIR = Path(__file__).resolve().parent
PROD_DIR = V8_DIR.parent
AB_DIR = PROD_DIR.parent
REPO_DIR = AB_DIR.parent

RIG_DIR = V8_DIR / "rig"
MOTION_DIR = V8_DIR / "motion"
PILOT_DIR = V8_DIR / "pilot_poppy"
V7_DIR = PROD_DIR / "v7"

for _p in (V8_DIR, RIG_DIR, MOTION_DIR, V7_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from lili_rig_v8 import (  # noqa: E402
    EnvLightSpec,
    FPS,
    H,
    LIGHT_GOLDEN_HOUR,
    LIGHT_MORNING_HILLS,
    LIGHT_NIGHT_LANTERN,
    LIGHT_POPPY_CLOSEUP,
    LIGHT_POPPY_DAY,
    LIGHT_WINTER,
    LiliCinemaRigV8,
    LiliPoseV8,
    Spring1D,
    W,
    quantize_step,
)
from micro_v8 import (  # noqa: E402
    micro_accessories,
    micro_antennae,
    micro_blink,
    micro_breath,
    micro_gaze,
    micro_head_tilt,
    micro_posture,
)
from scheduler_v8 import (  # noqa: E402
    HermiteArc,
    compute_max_jerk,
    velocity_squash_stretch,
)
from physics_world_v8 import (  # noqa: E402
    LanternLightField,
    apply_secondary_mouth_blink_roi,
    compute_contact_shadow,
    compute_eyeline_gaze_toward_lili,
    draw_pollen_sprinkle_particles,
    sway_flower_blooms_v8,
)
from living_world_v7 import (  # noqa: E402
    SoftCloud,
    add_directional_sun_haze,
    add_water_glints,
    alpha_over_rgba,
    apply_cinema_grade_v7,
    crop_1080p,
    detect_river_mask,
    draw_seasonal_particles_v7,
    draw_shooting_star_v7,
    draw_soft_clouds,
    draw_swallows,
    load_depth_map,
    load_rgb_1080p,
    load_rgba_f32,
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

# Additional V8 EnvLightSpec presets matching every scene mood
LIGHT_DAWN = EnvLightSpec(
    ambient_tint=(1.03, 0.99, 0.96), contrast=0.95, brightness=0.01,
    rim_dir=(-0.72, -0.68), rim_color=(1.0, 0.92, 0.72), rim_strength=0.28,
    bounce_color=(0.82, 0.66, 0.44), bounce_strength=0.14,
)
LIGHT_ATELIER = EnvLightSpec(
    ambient_tint=(1.06, 0.96, 0.84), contrast=0.94, brightness=0.0,
    rim_dir=(0.65, -0.76), rim_color=(1.0, 0.88, 0.60), rim_strength=0.30,
    bounce_color=(0.76, 0.52, 0.28), bounce_strength=0.22,
)
LIGHT_FOUNTAIN_SHADE = EnvLightSpec(
    ambient_tint=(0.95, 1.01, 1.02), contrast=0.95, brightness=0.0,
    rim_dir=(-0.50, -0.86), rim_color=(0.92, 0.98, 1.0), rim_strength=0.22,
    bounce_color=(0.48, 0.72, 0.74), bounce_strength=0.16,
)
LIGHT_WATERFALL_MIST = EnvLightSpec(
    ambient_tint=(0.93, 0.99, 1.04), contrast=0.94, brightness=0.0,
    rim_dir=(0.55, -0.82), rim_color=(0.90, 0.97, 1.0), rim_strength=0.26,
    bounce_color=(0.58, 0.80, 0.88), bounce_strength=0.18,
)
LIGHT_AUTUMN = EnvLightSpec(
    ambient_tint=(1.07, 0.95, 0.84), contrast=0.94, brightness=-0.01,
    rim_dir=(-0.60, -0.80), rim_color=(1.0, 0.82, 0.48), rim_strength=0.32,
    bounce_color=(0.84, 0.42, 0.18), bounce_strength=0.22,
)
LIGHT_NIGHT_MOON = EnvLightSpec(
    ambient_tint=(0.72, 0.78, 0.96), contrast=0.91, brightness=-0.03,
    rim_dir=(0.50, -0.86), rim_color=(0.78, 0.88, 1.0), rim_strength=0.26,
    bounce_color=(0.24, 0.30, 0.50), bounce_strength=0.16,
)

DECOUPAGE_PATH = PROD_DIR / "scenario" / "DECOUPAGE_20_SCENES_FINAL.json"
VOICE_MANIFEST_PATH = PROD_DIR / "audio_v6" / "voice_manifest.json"
HW_PROFILE_PATH = RIG_DIR / "hw_profile_v8.json"
SCENES_DIR = V8_DIR / "scenes"
TMP_DIR = V8_DIR / "_tmp_film"
CKPT_PATH = V8_DIR / "checkpoints" / "v8_film.json"

MASTERS_DIR = PROD_DIR / "masters"
MASTER_V8_MP4 = MASTERS_DIR / "L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V8_1080p30.mp4"
MASTER_V8_SHARE_MP4 = MASTERS_DIR / "L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V8_1080p30_Partage.mp4"

KF_DIR = AB_DIR / "ghibli_film" / "keyframes"
DP_DIR = AB_DIR / "ghibli_film" / "depth_maps"
PLATES_DIR = PROD_DIR / "scenes" / "new_plates"
PILOT_CH06_DIR = AB_DIR / "assets" / "pilot_ch06"
ASSETS_2D_DIR = AB_DIR / "assets" / "anime_2d"
AUDIO_DIR = AB_DIR / "assets" / "audio"
OST_DIR = AB_DIR / "ghibli_film" / "audio" / "ost"
V6_SFX_DIR = PROD_DIR / "scenes" / "film_v6" / "_sfx_cache"

SC05_HANDOFF_MP4 = PILOT_DIR / "sc_05_handoff_v8.mp4"
SC05_HANDOFF_WAV = PILOT_DIR / "sc_05_audio_48k.wav"
SC06_HANDOFF_MP4 = PILOT_DIR / "sc_06_handoff_v8.mp4"
SC06_HANDOFF_WAV = PILOT_DIR / "sc_06_audio_48k.wav"
PILOT_TELEMETRY_JSON = PILOT_DIR / "pilot_telemetry.json"
OH_GASP_WAV = PROD_DIR / "scenes" / "pilote_coquelicots_v4" / "audio" / "lili_oh_gasp_qwen3_48k.wav"
LILI_WONDER_WAV = REPO_DIR / "tts-audio-suite-studio" / "outputs_abeille_voyageuse" / "02_lili_coquelicots_emerveillement_qwen3_vd.wav"
FLEURS_BIENVENUE_WAV = PROD_DIR / "scenes" / "pilote_coquelicots_v4" / "audio" / "fleurs_bienvenue_48k.wav"

SAMPLES_PER_FRAME = SR_48K // FPS  # 1600 exact
PHI = (1.0 + math.sqrt(5.0)) * 0.5
SQRT2 = math.sqrt(2.0)

_WORKER_RIG: LiliCinemaRigV8 | None = None


# ---------------------------------------------------------------------------
# Infrastructure: Hardware Bound, Atomic Checkpoint, FFprobe, Input Hashing
# ---------------------------------------------------------------------------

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
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        text=True,
        encoding="utf-8",
    )
    data = json.loads(out)
    vs = next(s for s in data["streams"] if s["codec_type"] == "video")
    aus = next(s for s in data["streams"] if s["codec_type"] == "audio")
    v_dur = float(vs.get("duration", data["format"].get("duration", 0.0)) or 0.0)
    a_dur = float(aus.get("duration", 0.0) or 0.0)
    return {
        "nb_frames": int(vs["nb_frames"]),
        "v_dur": v_dur,
        "a_dur": a_dur,
        "av_diff_s": round(abs(v_dur - a_dur), 5),
        "r_fps": vs.get("r_frame_rate"),
        "avg_fps": vs.get("avg_frame_rate"),
        "width": int(vs.get("width", 0)),
        "height": int(vs.get("height", 0)),
        "pix_fmt": vs.get("pix_fmt"),
        "codec": vs.get("codec_name"),
        "sample_rate": int(aus.get("sample_rate", 0)),
        "channels": int(aus.get("channels", 0)),
        "language": (aus.get("tags") or {}).get("language"),
    }


def quick_ffprobe_ok(path: Path, expected_frames: int) -> tuple[bool, dict[str, Any] | None]:
    if not path.exists() or path.stat().st_size < 16384:
        return False, None
    try:
        pr = ffprobe_summary(path)
        ok = (
            pr["nb_frames"] == expected_frames
            and pr["width"] == W
            and pr["height"] == H
            and pr["r_fps"] == "30/1"
            and pr["avg_fps"] == "30/1"
            and pr["codec"] == "h264"
            and pr["pix_fmt"] == "yuv420p"
            and pr["sample_rate"] == SR_48K
            and pr["channels"] == 2
            and pr["language"] == "fra"
            and pr["av_diff_s"] <= 0.033
        )
        return ok, pr
    except Exception:
        return False, None


def compute_scene_input_hash(sched: dict[str, Any]) -> str:
    h = hashlib.sha256()
    for code_p in (
        Path(__file__),
        RIG_DIR / "lili_rig_v8.py",
        MOTION_DIR / "physics_world_v8.py",
        MOTION_DIR / "micro_v8.py",
        MOTION_DIR / "emotions_v8.py",
        V8_DIR / "assets" / "manifest_v8.json",
    ):
        if code_p.exists():
            h.update(code_p.read_bytes())
    h.update(json.dumps(sched, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    sid = sched["scene_id"]
    if sid == "sc_05":
        for p in (SC05_HANDOFF_MP4, SC05_HANDOFF_WAV):
            if p.exists():
                h.update(f"{p.name}:{p.stat().st_size}:{p.stat().st_mtime_ns}".encode("utf-8"))
    elif sid == "sc_06":
        for p in (SC06_HANDOFF_MP4, SC06_HANDOFF_WAV, FLEURS_BIENVENUE_WAV):
            if p.exists():
                h.update(f"{p.name}:{p.stat().st_size}:{p.stat().st_mtime_ns}".encode("utf-8"))
    else:
        for pl in sched.get("placed_lines", []):
            wp = Path(pl["wav_path"])
            if wp.exists():
                h.update(f"{wp.name}:{wp.stat().st_size}".encode("utf-8"))
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Schedule Computation (21 Scenes)
# ---------------------------------------------------------------------------

def compute_schedules() -> list[dict[str, Any]]:
    dec = json.loads(DECOUPAGE_PATH.read_text(encoding="utf-8"))
    vm = json.loads(VOICE_MANIFEST_PATH.read_text(encoding="utf-8"))["lines"]
    schedules: list[dict[str, Any]] = []

    for sc in dec["scenes"]:
        sid = sc["scene_id"]
        if sid == "sc_05":
            schedules.append({
                "scene_id": "sc_05",
                "scene_number": 5,
                "title": "Découverte & Immersion Coquelicots (Pilote V8 Beats 1–5)",
                "n_frames": 405,
                "duration_s": 13.50,
                "placed_lines": [],
            })
            continue
        if sid == "sc_06":
            # 11.80s (B6-B9 = 354f) + 5.50s (fleurs_bienvenue extension = 165f) + 3.70s (B10 = 111f) = 21.00s (630f)
            schedules.append({
                "scene_id": "sc_06",
                "scene_number": 6,
                "title": "Rencontre, Butinage & Envol Coquelicots (Pilote V8 Beats 6–10 + Dialogue)",
                "n_frames": 630,
                "duration_s": 21.00,
                "placed_lines": [],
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
# Painterly & Rig Animation Helpers
# ---------------------------------------------------------------------------

def _wing_wave(t: float, hz: float, amp_deg: float, phase0: float = 0.0) -> tuple[float, float, float, float]:
    if hz <= 0.15:
        return -11.0, -7.0, 0.0, 0.0
    ph = math.tau * hz * t + phase0 + 0.22 * math.sin(t * 1.4 * PHI)
    w_up = amp_deg * math.sin(ph)
    w_lo = (amp_deg * 0.78) * math.sin(ph - 0.56)
    cam = -3.2 * math.cos(ph) * (amp_deg / 20.0)
    blur = min(1.0, max(0.0, (hz - 5.8) / 7.2) * (0.35 + 0.65 * abs(math.cos(ph))))
    return float(w_up), float(w_lo), float(cam), float(blur)


def build_lipsync_bg_pair(base_path: Path, talk_path: Path, roi_norm: tuple[float, float, float, float]) -> tuple[np.ndarray, np.ndarray]:
    """Pixel-locked mouth swap pair (`top_roi_diff == 0.0`) with phaseCorrelate sub-pixel alignment."""
    base = load_rgb_1080p(base_path)
    talk_raw = load_rgb_1080p(talk_path)
    x0, y0, x1, y1 = int(W * roi_norm[0]), int(H * roi_norm[1]), int(W * roi_norm[2]), int(H * roi_norm[3])
    gb = cv2.cvtColor((np.clip(base[y0:y1, x0:x1], 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    gt = cv2.cvtColor((np.clip(talk_raw[y0:y1, x0:x1], 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    (dx, dy), _ = cv2.phaseCorrelate(gt, gb)
    if abs(dx) < 16.0 and abs(dy) < 16.0:
        M = np.array([[1.0, 0.0, dx], [0.0, 1.0, dy]], dtype=np.float32)
        talk_al = cv2.warpAffine(talk_raw, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
    else:
        talk_al = talk_raw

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
    # Guarantee strict 0.0 diff outside ROI
    m_full[:max(0, y0 - 8), :, :] = 0.0
    m_full[min(H, y1 + 8):, :, :] = 0.0
    return base, np.clip(base * (1.0 - m_full) + talk_al * m_full, 0.0, 1.0)


def localized_revival_blend(tired: np.ndarray, awake: np.ndarray, center_xy: tuple[float, float], u: float) -> np.ndarray:
    """Crisp localized expanding revival bloom (tight 120px edge avoids two-head double-exposure ghosting!)."""
    if u <= 0.005:
        return tired
    if u >= 0.995:
        return awake
    cx, cy = center_xy
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    rad = u * 1650.0
    m = np.clip((rad - dist) / 120.0 + 0.5, 0.0, 1.0)[:, :, None]
    edge = np.exp(-(((dist - rad) / 70.0) ** 2))[:, :, None] * math.sin(u * math.pi)
    out = tired * (1.0 - m) + awake * m
    return np.clip(out + edge * np.array([0.18, 0.14, 0.04], dtype=np.float32), 0.0, 1.0)


def draw_title_card_v8(frame: np.ndarray, t: float) -> None:
    if t < 0.7 or t > 7.8:
        return
    env = smoothstep(0.7, 1.9, t) * (1.0 - smoothstep(6.4, 7.8, t))
    if env <= 0.01:
        return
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


def draw_sec_sprite_v8(
    frame: np.ndarray,
    sp_closed: np.ndarray,
    sp_talk: np.ndarray | None,
    sp_blink: np.ndarray | None,
    cx: float,
    cy: float,
    target_w: float,
    t: float,
    angle_deg: float = 0.0,
    facing: float = 1.0,
    flap_hz: float = 0.0,
    bob_amp: float = 0.0,
    bob_hz: float = 1.5,
    talk_amt: float = 0.0,
    blink_amt: float = 0.0,
    mouth_roi_norm: tuple[float, float, float, float] = (0.28, 0.46, 0.72, 0.74),
    eye_roi_norm: tuple[float, float, float, float] = (0.24, 0.22, 0.76, 0.50),
    bloom_pivots: list[tuple[float, float, float, float]] | None = None,
    wind_amp_deg: float = 5.0,
    tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
    shadow_rx: float = 0.0,
) -> None:
    """Secondary cast compositor with V8 pixel-locked ROI swaps + individualized per-bloom sway."""
    if shadow_rx > 1.0:
        sx0 = max(0, int(cx - shadow_rx * 1.5))
        sy0 = max(0, int(cy + target_w * 0.28 - 22))
        sx1 = min(W, int(cx + shadow_rx * 1.5))
        sy1 = min(H, int(cy + target_w * 0.28 + 26))
        if sx1 > sx0 and sy1 > sy0:
            yy_s, xx_s = np.mgrid[sy0:sy1, sx0:sx1].astype(np.float32)
            sh = np.exp(-(((xx_s - cx) / shadow_rx) ** 2 + ((yy_s - (cy + target_w * 0.28)) / 14.0) ** 2) * 1.6) * 0.34
            frame[sy0:sy1, sx0:sx1] *= (1.0 - sh[:, :, None])

    sp = apply_secondary_mouth_blink_roi(
        sp_closed,
        talk_rgba=sp_talk,
        blink_rgba=sp_blink,
        mouth_roi_norm=mouth_roi_norm,
        eye_roi_norm=eye_roi_norm,
        talk_amt=talk_amt,
        blink_amt=blink_amt,
    )
    if bloom_pivots:
        sp = sway_flower_blooms_v8(sp, t, bloom_pivots, wind_amp_deg=wind_amp_deg)

    flap = (0.64 + 0.36 * (math.sin(t * flap_hz * math.pi) ** 2)) if flap_hz > 0.1 else 1.0
    dy = bob_amp * math.sin(t * bob_hz * math.pi) if bob_amp > 0.0 else 0.0
    alpha_over_rgba(frame, sp, cx, cy + dy, target_w, angle_deg=angle_deg, sx_mult=facing * flap, sy_mult=1.0, tint=tint)


# ---------------------------------------------------------------------------
# Audio Mix & Lip-Sync Telemetry Calculator
# ---------------------------------------------------------------------------

def build_scene_audio_and_lipsync(
    sched: dict[str, Any],
    bgm_cursor_s: float,
    out_wav: Path,
) -> dict[str, Any]:
    sid = sched["scene_id"]
    dur_s = sched["duration_s"]
    nf = sched["n_frames"]
    n_samp = nf * SAMPLES_PER_FRAME

    bgm_buf = np.zeros((n_samp, 2), dtype=np.float32)
    fg_buf = np.zeros((n_samp, 2), dtype=np.float32)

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

    lili_vis = ["closed"] * nf
    lili_open = [0.0] * nf
    spk_gates: dict[str, list[bool]] = {}
    spk_open: dict[str, list[float]] = {}
    vo_buf = np.zeros((n_samp, 2), dtype=np.float32)

    # Track on-screen speaker WAV RMS for honest lip-sync verification
    onscreen_vo_buf = np.zeros((n_samp, 2), dtype=np.float32)
    onscreen_open = np.zeros(nf, dtype=np.float32)
    onscreen_windows: list[tuple[int, int]] = []
    has_lili_speech = False

    for pl in sched["placed_lines"]:
        spk = pl["speaker"]
        va, _ = read_audio_f32(pl["wav_path"], SR_48K)
        va = apply_fades(va, SR_48K, 0.015, 0.05)
        pan_v = -0.10 if spk == "Lili" else (0.14 if spk != "Narratrice" else 0.0)
        place_in_mix(vo_buf, pan_stereo(va, pan_v), pl["start_s"], 1.08)

        mode = "laugh" if (sid == "sc_07" and spk == "Lili") else "speech"
        vis_c, op_c = analyze_french_visemes(pl["wav_path"], pl["start_s"], nf, FPS, mode=mode)
        if spk == "Lili":
            has_lili_speech = True
            place_in_mix(onscreen_vo_buf, va, pl["start_s"], 1.0)
            f0 = max(0, int(round(pl["start_s"] * FPS)))
            f1 = min(nf - 1, int(round(pl["end_s"] * FPS)))
            onscreen_windows.append((f0, f1))
            for fi in range(nf):
                if op_c[fi] > 0.0:
                    lili_vis[fi] = vis_c[fi]
                    lili_open[fi] = op_c[fi]
                    onscreen_open[fi] = max(onscreen_open[fi], op_c[fi])
        elif spk != "Narratrice":
            # Secondary cast talking on screen (Vieux Tournesol, Tulipes, Marguerites, Papillon, Fleur rose)
            gt = spk_gates.setdefault(spk, [False] * nf)
            so = spk_open.setdefault(spk, [0.0] * nf)
            if not has_lili_speech and sid == "sc_10":
                place_in_mix(onscreen_vo_buf, va, pl["start_s"], 1.0)
                f0 = max(0, int(round(pl["start_s"] * FPS)))
                f1 = min(nf - 1, int(round(pl["end_s"] * FPS)))
                onscreen_windows.append((f0, f1))
            for fi in range(nf):
                if op_c[fi] > 0.14:
                    gt[fi] = True
                    so[fi] = op_c[fi]
                if not has_lili_speech and sid == "sc_10":
                    onscreen_open[fi] = max(onscreen_open[fi], op_c[fi])

    # Smooth voice ducking onto BGM
    v_abs = np.abs(vo_buf.mean(axis=1))
    win = int(0.22 * SR_48K)
    v_sm = np.convolve(v_abs, np.ones(win, dtype=np.float32) / float(win), mode="same")
    duck = np.where(v_sm > 0.009, 0.48, 1.0).astype(np.float32)
    duck = np.convolve(duck, np.ones(int(0.16 * SR_48K), dtype=np.float32) / float(int(0.16 * SR_48K)), mode="same")
    bgm_ducked = bgm_buf * np.clip(duck, 0.48, 1.0)[:, None]

    raw_tmp = out_wav.with_suffix(".raw.wav")
    write_wav_pcm16(raw_tmp, np.clip(bgm_ducked + fg_buf + vo_buf, -0.96, 0.96), SR_48K)
    master_loudnorm_two_pass(raw_tmp, out_wav, target_i=-16.0, target_tp=-1.6, exact_duration_s=dur_s)
    if raw_tmp.exists():
        raw_tmp.unlink()

    # Lip-sync telemetry computation for scenes with on-screen talking characters
    has_dialogue = len(onscreen_windows) > 0
    best_lag = 0
    vis_cov = 1.0
    sil_closed = 1.0
    if has_dialogue:
        mono_on = onscreen_vo_buf.mean(axis=1)
        rms_f = np.array(
            [float(np.sqrt(np.mean(mono_on[i * SAMPLES_PER_FRAME:(i + 1) * SAMPLES_PER_FRAME] ** 2))) for i in range(nf)],
            dtype=np.float32,
        )
        best_corr = -1e9
        for lag in range(-4, 5):
            r0 = rms_f[max(0, -lag):min(nf, nf - lag)]
            o0 = onscreen_open[max(0, lag):min(nf, nf + lag)]
            if r0.size > 10 and float(r0.std()) > 1e-5 and float(o0.std()) > 1e-5:
                c = float(np.corrcoef(r0, o0)[0, 1])
                if c > best_corr:
                    best_corr = c
                    best_lag = lag
        pk_rms = float(rms_f.max()) if rms_f.size else 1.0
        voiced_frames = [
            i for i in range(nf)
            if any(f0 <= i <= f1 for (f0, f1) in onscreen_windows) and rms_f[i] > 0.14 * pk_rms
        ]
        if voiced_frames:
            if has_lili_speech:
                vis_cov = sum(1 for i in voiced_frames if lili_vis[i] != "closed") / float(len(voiced_frames))
            else:
                vis_cov = sum(1 for i in voiced_frames if onscreen_open[i] > 0.14) / float(len(voiced_frames))
        sil_frames = [
            i for i in range(nf)
            if not any(f0 - 1 <= i <= f1 + 2 for (f0, f1) in onscreen_windows)
        ]
        if sil_frames:
            if has_lili_speech:
                sil_closed = sum(1 for i in sil_frames if lili_vis[i] == "closed") / float(len(sil_frames))
            else:
                sil_closed = sum(1 for i in sil_frames if onscreen_open[i] <= 0.14) / float(len(sil_frames))

    return {
        "lili_vis": lili_vis,
        "lili_open": lili_open,
        "spk_gates": spk_gates,
        "spk_open": spk_open,
        "has_dialogue": has_dialogue,
        "lip_sync_lag_frames": int(best_lag),
        "viseme_active_coverage": round(float(vis_cov), 4),
        "silent_mouth_closed_ratio": round(float(sil_closed), 4),
    }


# ---------------------------------------------------------------------------
# Special Non-Duplication Handoff Scenes: sc_05 & sc_06
# ---------------------------------------------------------------------------

def smooth_internal_cuts_in_mp4(mp4_path: Path, hard_cuts: list[int], half_win: int = 5) -> None:
    """
    Replace jarring single-frame intra-scene cuts with silky 10-frame (0.33s)
    cross-dissolves while keeping exact frame count, audio stream, and timing.
    Snaps each cut hint to the true peak frame delta in [hc-2, hc+2].
    """
    if not hard_cuts:
        return
    cap = cv2.VideoCapture(str(mp4_path))
    frames: list[np.ndarray] = []
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        frames.append(bgr)
    cap.release()
    nf = len(frames)
    if nf < 16:
        return

    out_frames = list(frames)
    win = max(2, int(half_win))
    for hc_hint in sorted(set(int(c) for c in hard_cuts)):
        # Snap to exact transition frame inside [hc_hint-2 .. hc_hint+2]
        best_hc, best_d = hc_hint, -1.0
        for cand in range(max(1, hc_hint - 2), min(nf, hc_hint + 3)):
            d = float(np.abs(frames[cand].astype(np.float32) - frames[cand - 1].astype(np.float32)).mean())
            if d > best_d:
                best_d = d
                best_hc = cand
        hc = best_hc
        if hc - win < 0 or hc + win >= nf:
            continue
        for k in range(-win, win):
            idx = hc + k
            u = (k + win + 0.5) / float(2 * win)
            u_s = u * u * (3.0 - 2.0 * u)
            a_idx = max(0, hc - 1)
            b_idx = min(nf - 1, hc)
            fa = frames[a_idx].astype(np.float32)
            fb = frames[b_idx].astype(np.float32)
            out_frames[idx] = np.clip(fa * (1.0 - u_s) + fb * u_s + 0.5, 0.0, 255.0).astype(np.uint8)

    tmp_mp4 = mp4_path.with_suffix(".smooth.tmp.mp4")
    proc = subprocess.Popen([
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(mp4_path),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "copy",
        "-metadata:s:a:0", "language=fra",
        "-movflags", "+faststart",
        str(tmp_mp4),
    ], stdin=subprocess.PIPE)
    try:
        for fr in out_frames:
            proc.stdin.write(fr.tobytes())
        proc.stdin.close()
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"smooth_internal_cuts_in_mp4 failed on {mp4_path.name} (rc={rc})")
        os.replace(tmp_mp4, mp4_path)
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)
        if tmp_mp4.exists():
            try:
                tmp_mp4.unlink()
            except OSError:
                pass


def package_sc05_from_pilot(sched: dict[str, Any]) -> dict[str, Any]:
    """Reuse validated Pilot V8 sc_05_handoff_v8.mp4 + sc_05_audio_48k.wav (Beats 1–5, 0.00–13.50s)."""
    sid = "sc_05"
    out_mp4 = SCENES_DIR / f"{sid}.mp4"
    tmp_mp4 = TMP_DIR / f"{sid}.tmp.mp4"
    tel_path = SCENES_DIR / f"{sid}_telemetry.json"

    for p in (SC05_HANDOFF_MP4, SC05_HANDOFF_WAV):
        if not p.exists():
            raise FileNotFoundError(f"Missing V8 pilot handoff for sc_05: {p}")

    SCENES_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)

    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(SC05_HANDOFF_MP4),
        "-i", str(SC05_HANDOFF_WAV),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "aac", "-b:a", "256k", "-ar", str(SR_48K), "-ac", "2",
        "-metadata:s:a:0", "language=fra",
        "-shortest", "-movflags", "+faststart",
        str(tmp_mp4),
    ], check=True)
    os.replace(tmp_mp4, out_mp4)
    sc05_cuts = [90, 156, 231, 336]
    smooth_internal_cuts_in_mp4(out_mp4, sc05_cuts, half_win=4)

    pr = ffprobe_summary(out_mp4)
    p_tel = json.loads(PILOT_TELEMETRY_JSON.read_text(encoding="utf-8")) if PILOT_TELEMETRY_JSON.exists() else {}
    gasp_start_s = float((p_tel.get("audio_placements") or {}).get("oh_gasp_s", [9.30])[0])
    vis_g, op_g = analyze_french_visemes(OH_GASP_WAV, gasp_start_s, pr["nb_frames"], FPS, mode="gasp")
    g_arr, _ = read_audio_f32(OH_GASP_WAV, SR_48K)
    g_buf = np.zeros((pr["nb_frames"] * SAMPLES_PER_FRAME,), dtype=np.float32)
    s0 = int(round(gasp_start_s * SR_48K))
    g_mono = g_arr.mean(axis=1)
    n_cp = min(g_mono.size, g_buf.size - s0)
    if n_cp > 0:
        g_buf[s0:s0 + n_cp] = g_mono[:n_cp]
    rms_g = np.array([float(np.sqrt(np.mean(g_buf[i * SAMPLES_PER_FRAME:(i + 1) * SAMPLES_PER_FRAME] ** 2))) for i in range(pr["nb_frames"])], dtype=np.float32)
    pk_g = float(rms_g.max()) if rms_g.size else 1.0
    voiced_g = [i for i in range(pr["nb_frames"]) if rms_g[i] > 0.14 * pk_g]
    sc05_cov = sum(1 for i in voiced_g if vis_g[i] != "closed") / float(max(1, len(voiced_g)))

    tel = {
        "scene_id": sid,
        "source": "pilot_poppy_v8_handoff_sc05",
        "n_frames": pr["nb_frames"],
        "duration_s": round(pr["v_dur"], 4),
        "av_diff_s": pr["av_diff_s"],
        "hard_cuts": [],
        "smoothed_cuts": sc05_cuts,
        "fade_windows": [],
        "intentional_holds": [],
        "subtitles_burned_in": False,
        "has_dialogue": True,
        "lip_sync_lag_frames": int(p_tel.get("lip_sync_lag_frames", 0)),
        "viseme_active_coverage": round(float(sc05_cov), 4),
        "silent_mouth_closed_ratio": float(p_tel.get("silent_mouth_closed_ratio", 1.0)),
    }
    atomic_write_json(tel_path, tel)
    print(f"  [V8 HANDOFF] {sid}.mp4 ({pr['nb_frames']}f = {pr['v_dur']:.2f}s, {out_mp4.stat().st_size / 1e6:.1f} MB)", flush=True)
    return tel


def build_sc06_with_dialogue_extension(sched: dict[str, Any], bgm_cursor_s: float) -> dict[str, Any]:
    """
    Reuse validated Pilot V8 sc_06_handoff_v8.mp4 (Beats 6–10) AND insert the 5.50 s (165 f)
    shot/reverse-shot dialogue extension (`ghibli_bg_03.png` / `bg_03_poppies_talk.png`
    with pixel-locked mouth ROI + Lili listening reaction) carrying `fleurs_bienvenue_48k.wav`
    right after Beat 9 (frame 354 = 11.80 s) before Beat 10 takeoff (frames 354..464 = 3.70 s).
    Zero duplication of Beats 1–10!
    """
    sid = "sc_06"
    out_mp4 = SCENES_DIR / f"{sid}.mp4"
    tmp_mp4 = TMP_DIR / f"{sid}.tmp.mp4"
    tel_path = SCENES_DIR / f"{sid}_telemetry.json"
    SCENES_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)

    for p in (SC06_HANDOFF_MP4, SC06_HANDOFF_WAV, FLEURS_BIENVENUE_WAV):
        if not p.exists():
            raise FileNotFoundError(f"Missing sc_06 handoff asset: {p}")

    # 1. Build 5.50s (165f) extension audio carrying fleurs_bienvenue_48k.wav (4.152s) + gentle bed
    ext_n_frames = 165
    ext_dur_s = ext_n_frames / float(FPS)  # 5.50 s
    ext_n_samp = ext_n_frames * SAMPLES_PER_FRAME
    line_start_s = 0.28
    line_dur_s = get_audio_duration_s(FLEURS_BIENVENUE_WAV)

    vis_fl, op_fl = analyze_french_visemes(FLEURS_BIENVENUE_WAV, line_start_s, ext_n_frames, FPS, mode="speech")
    va_fl, _ = read_audio_f32(FLEURS_BIENVENUE_WAV, SR_48K)
    va_fl = apply_fades(va_fl, SR_48K, 0.015, 0.05)

    ext_vo = np.zeros((ext_n_samp, 2), dtype=np.float32)
    place_in_mix(ext_vo, pan_stereo(va_fl, 0.10), line_start_s, 1.06)

    bw, _ = read_audio_f32(AUDIO_DIR / "bgm_meadow.mp3", SR_48K)
    off = int(20.0 * SR_48K) % max(1, bw.shape[0] - ext_n_samp)
    if bw.shape[0] < off + ext_n_samp:
        bw = np.tile(bw, (4, 1))
    ext_bgm = apply_fades(bw[off:off + ext_n_samp], SR_48K, 0.15, 0.15) * 0.26
    ext_br = apply_fades(synth_meadow_breeze_v7(ext_dur_s, SR_48K, seed=606), SR_48K, 0.15, 0.15) * 0.24
    ext_raw_wav = TMP_DIR / "sc06_ext_raw.wav"
    ext_master_wav = TMP_DIR / "sc06_ext_master.wav"
    write_wav_pcm16(ext_raw_wav, np.clip(ext_bgm + ext_br + ext_vo, -0.96, 0.96), SR_48K)
    master_loudnorm_two_pass(ext_raw_wav, ext_master_wav, target_i=-16.0, target_tp=-1.6, exact_duration_s=ext_dur_s)
    if ext_raw_wav.exists():
        ext_raw_wav.unlink()

    # Combine sc_06_audio_48k.wav[:11.80s] + ext_master_wav + sc_06_audio_48k.wav[11.80s:]
    h_aud, _ = read_audio_f32(SC06_HANDOFF_WAV, SR_48K)
    e_aud, _ = read_audio_f32(ext_master_wav, SR_48K)
    split_samp = 354 * SAMPLES_PER_FRAME
    full_aud = np.vstack([
        apply_fades(h_aud[:split_samp], SR_48K, 0.0, 0.012),
        apply_fades(e_aud, SR_48K, 0.012, 0.012),
        apply_fades(h_aud[split_samp:], SR_48K, 0.012, 0.0),
    ])
    sc06_raw_wav = TMP_DIR / "sc06_full_raw.wav"
    sc06_wav = TMP_DIR / "sc06_master_48k.wav"
    write_wav_pcm16(sc06_raw_wav, np.clip(full_aud, -0.96, 0.96), SR_48K)
    master_loudnorm_two_pass(sc06_raw_wav, sc06_wav, target_i=-16.0, target_tp=-1.6, exact_duration_s=21.00)
    if sc06_raw_wav.exists():
        sc06_raw_wav.unlink()

    # 2. Extract Beats 6–9 (0..353) and Beat 10 (354..464) from sc_06_handoff_v8.mp4
    cap = cv2.VideoCapture(str(SC06_HANDOFF_MP4))
    handoff_frames: list[np.ndarray] = []
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        handoff_frames.append(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
    cap.release()
    if len(handoff_frames) != 465:
        raise RuntimeError(f"Expected 465 frames in {SC06_HANDOFF_MP4}, got {len(handoff_frames)}")

    # 3. Render 5.50s (165f) extension using LiliCinemaRigV8 + pixel-locked poppies talk ROI!
    rig = LiliCinemaRigV8()
    pop_c, pop_t = build_lipsync_bg_pair(
        KF_DIR / "ghibli_bg_03.png",
        ASSETS_2D_DIR / "bg_03_poppies_talk.png",
        (0.22, 0.48, 0.60, 0.86),
    )
    dp03 = load_depth_map(DP_DIR / "ghibli_bg_03_depth.png")
    bg_bokeh = make_soft_bokeh_plate(pop_c, (0.16, 0.22, 0.84, 0.88), blur_sigma=13.0, warm_glow=(0.10, 0.06, 0.02))
    dp_flat = np.full((H, W), 0.28, dtype=np.float32)

    m_breath = micro_breath(ext_n_frames, fps=FPS, rate_hz=0.38, seed=6601)
    m_gaze = micro_gaze(ext_n_frames, fps=FPS, base_xy=(-0.25, 0.15), amp=0.25, seed=6602)
    m_blink = micro_blink(ext_n_frames, fps=FPS, mean_interval_s=1.9, seed=6603, suppress_mask=m_gaze["is_saccade"])
    m_ant = micro_antennae(ext_n_frames, fps=FPS, wind_strength=0.28, seed=6604)

    ext_frames: list[np.ndarray] = []
    wing_phase = 0.0
    dt = 1.0 / float(FPS)
    for fi in range(ext_n_frames):
        t = fi / float(FPS)
        u = fi / float(max(1, ext_n_frames - 1))
        ue = smootherstep(u)
        if fi < 131:
            # Shot B1 (0..4.35s): Reverse-shot on the talking poppies + Lili listening attentively on right!
            talking_pop = op_fl[fi] > 0.14
            bg_cur = pop_t if talking_pop else pop_c
            frame = render_living_plate(bg_cur, dp03, t, pan_x=-10.0 + 18.0 * ue, zoom=1.04 + 0.02 * ue, wind_amp_px=2.6, sky_cutoff_y=0.34)
            # Lili listening over-the-shoulder on the right facing the poppies (`three_quarter_l`)
            lx, ly = 1365.0, 565.0 + 7.0 * math.sin(t * 2.0)
            gaze_info = compute_eyeline_gaze_toward_lili((720.0, 680.0), (lx, ly))
            wing_phase += 4.6 * dt * math.tau
            wu, wl, wc, wb = _wing_wave(t, 4.6, 15.0)
            nod_listen = 4.5 * math.sin(t * 3.1) if talking_pop else 0.0
            pose = LiliPoseV8(
                pose_key="three_quarter_l",
                scale_px=315.0,
                frame_idx=fi,
                breath=m_breath[fi],
                head_tilt_deg=-4.0 + 2.5 * math.sin(t * 1.4),
                head_nod_deg=nod_listen + gaze_info["head_nod_deg"] * 0.25,
                gaze_x=-0.55,
                gaze_y=0.18,
                blink_amt=m_blink["values"][fi],
                eyelid_state="closed_happy" if not talking_pop else "open",
                mouth_viseme="smile",
                ant_l_deg=m_ant["ant_l_deg"][fi],
                ant_r_deg=m_ant["ant_r_deg"][fi],
                wing_up_deg=wu,
                wing_lo_deg=wl,
                wing_camber=wc,
                wing_blur=wb,
                basket_attached=True,
                pollen_fill=0.90,
            )
            rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_POPPY_DAY)
            add_directional_sun_haze(frame, (0.18, 0.14), (1.0, 0.90, 0.68), 0.055)
            draw_seasonal_particles_v7(frame, t, "pollen", 9, 6061)
            frame = apply_cinema_grade_v7(frame, 354 + fi, mood="poppy_day")
        else:
            # Shot B2 (4.35..5.50s): Reaction CU on Lili smiling warmly before Beat 10 takeoff
            us = (fi - 131) / float(max(1, ext_n_frames - 131))
            frame = render_living_plate(bg_bokeh, dp_flat, t, pan_x=8.0 * us, zoom=1.03, wind_amp_px=1.4, sky_cutoff_y=0.05)
            wing_phase += 4.2 * dt * math.tau
            wu, wl, wc, wb = _wing_wave(t, 4.2, 13.5)
            pose = LiliPoseV8(
                pose_key="three_quarter_r",
                scale_px=540.0,
                frame_idx=fi,
                breath=m_breath[fi],
                squash_y=1.0 + 0.025 * math.sin(us * math.pi),
                head_tilt_deg=-5.0,
                head_nod_deg=6.0 * math.sin(us * math.pi),
                gaze_x=0.32,
                gaze_y=-0.18,
                blink_amt=1.0 if 0.25 <= us <= 0.65 else m_blink["values"][fi],
                eyelid_state="closed_happy",
                mouth_viseme="smile",
                ant_l_deg=m_ant["ant_l_deg"][fi] + 8.0,
                ant_r_deg=m_ant["ant_r_deg"][fi] + 10.0,
                wing_up_deg=wu,
                wing_lo_deg=wl,
                wing_camber=wc,
                wing_blur=wb,
                basket_attached=True,
                pollen_fill=0.90,
            )
            rig.composite_onto(frame, pose, 920.0, 560.0 + 6.0 * math.sin(t * 1.8), env_light=LIGHT_POPPY_CLOSEUP)
            add_directional_sun_haze(frame, (0.14, 0.12), (1.0, 0.90, 0.66), 0.065)
            draw_seasonal_particles_v7(frame, t, "pollen", 9, 6062)
            frame = apply_cinema_grade_v7(frame, 354 + fi, mood="poppy_day")

        ext_frames.append(np.clip(frame * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8))

    all_frames = handoff_frames[:354] + ext_frames + handoff_frames[354:]
    assert len(all_frames) == 630

    proc = subprocess.Popen([
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(sc06_wav),
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "aac", "-b:a", "256k", "-ar", str(SR_48K), "-ac", "2",
        "-metadata:s:a:0", "language=fra",
        "-shortest", "-movflags", "+faststart",
        str(tmp_mp4),
    ], stdin=subprocess.PIPE)
    try:
        for fr in all_frames:
            proc.stdin.write(fr.tobytes())
        proc.stdin.close()
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"FFmpeg encode failed on sc_06 (rc={rc})")
        os.replace(tmp_mp4, out_mp4)
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)
        if tmp_mp4.exists():
            try:
                tmp_mp4.unlink()
            except OSError:
                pass

    sc06_cuts = [48, 108, 228, 354, 485, 519]
    smooth_internal_cuts_in_mp4(out_mp4, sc06_cuts, half_win=4)

    pr = ffprobe_summary(out_mp4)
    # Verify poppies active speech coverage inside extension
    mono_ext = ext_vo.mean(axis=1)
    rms_ext = np.array([float(np.sqrt(np.mean(mono_ext[i * SAMPLES_PER_FRAME:(i + 1) * SAMPLES_PER_FRAME] ** 2))) for i in range(ext_n_frames)], dtype=np.float32)
    pk_e = float(rms_ext.max()) if rms_ext.size else 1.0
    voiced_e = [i for i in range(ext_n_frames) if rms_ext[i] > 0.14 * pk_e]
    ext_cov = sum(1 for i in voiced_e if op_fl[i] > 0.14) / max(1, len(voiced_e))

    p_tel = json.loads(PILOT_TELEMETRY_JSON.read_text(encoding="utf-8")) if PILOT_TELEMETRY_JSON.exists() else {}
    # Combine Beat 9 Lili wonder speech + extension poppies speech active coverage
    wond_local_s = float((p_tel.get("audio_placements") or {}).get("lili_emerveillement_s", [21.30])[0]) - 13.50
    b9_frames = 354
    vis_w, _ = analyze_french_visemes(LILI_WONDER_WAV, wond_local_s, b9_frames, FPS, mode="speech")
    w_arr, _ = read_audio_f32(LILI_WONDER_WAV, SR_48K)
    w_buf = np.zeros((b9_frames * SAMPLES_PER_FRAME,), dtype=np.float32)
    ws0 = max(0, int(round(wond_local_s * SR_48K)))
    w_mono = w_arr.mean(axis=1)
    nw_cp = min(w_mono.size, w_buf.size - ws0)
    if nw_cp > 0:
        w_buf[ws0:ws0 + nw_cp] = w_mono[:nw_cp]
    rms_w = np.array([float(np.sqrt(np.mean(w_buf[i * SAMPLES_PER_FRAME:(i + 1) * SAMPLES_PER_FRAME] ** 2))) for i in range(b9_frames)], dtype=np.float32)
    pk_w = float(rms_w.max()) if rms_w.size else 1.0
    voiced_w = [i for i in range(b9_frames) if rms_w[i] > 0.14 * pk_w]
    w_hits = sum(1 for i in voiced_w if vis_w[i] != "closed")

    e_hits = sum(1 for i in voiced_e if op_fl[i] > 0.14)
    comb_cov = (w_hits + e_hits) / float(max(1, len(voiced_w) + len(voiced_e)))

    tel = {
        "scene_id": sid,
        "source": "pilot_poppy_v8_handoff_sc06_plus_5.5s_fleurs_bienvenue_extension",
        "n_frames": pr["nb_frames"],
        "duration_s": round(pr["v_dur"], 4),
        "av_diff_s": pr["av_diff_s"],
        "hard_cuts": [],
        "smoothed_cuts": sc06_cuts,
        "fade_windows": [],
        "intentional_holds": [],
        "subtitles_burned_in": False,
        "has_dialogue": True,
        "lip_sync_lag_frames": int(p_tel.get("lip_sync_lag_frames", 0)),
        "viseme_active_coverage": round(float(comb_cov), 4),
        "silent_mouth_closed_ratio": float(p_tel.get("silent_mouth_closed_ratio", 1.0)),
    }
    atomic_write_json(tel_path, tel)
    gc.collect()
    print(f"  [V8 HANDOFF+EXT] {sid}.mp4 ({pr['nb_frames']}f = {pr['v_dur']:.2f}s, {out_mp4.stat().st_size / 1e6:.1f} MB)", flush=True)
    return tel


# ---------------------------------------------------------------------------
# General Scene V8 Cinema 2D Renderer (sc_01..04, sc_07..20, credits_final)
# ---------------------------------------------------------------------------

def render_one_scene(sched: dict[str, Any], bgm_cursor_s: float) -> dict[str, Any]:
    sid = sched["scene_id"]
    if sid == "sc_05":
        return package_sc05_from_pilot(sched)
    if sid == "sc_06":
        return build_sc06_with_dialogue_extension(sched, bgm_cursor_s)

    global _WORKER_RIG
    if _WORKER_RIG is None:
        _WORKER_RIG = LiliCinemaRigV8()
    rig = _WORKER_RIG

    nf = sched["n_frames"]
    dur_s = sched["duration_s"]
    out_mp4 = SCENES_DIR / f"{sid}.mp4"
    tmp_mp4 = TMP_DIR / f"{sid}.tmp.mp4"
    scene_wav = TMP_DIR / f"{sid}_master_48k.wav"
    tel_path = SCENES_DIR / f"{sid}_telemetry.json"

    TMP_DIR.mkdir(parents=True, exist_ok=True)
    SCENES_DIR.mkdir(parents=True, exist_ok=True)

    aud = build_scene_audio_and_lipsync(sched, bgm_cursor_s, scene_wav)
    lili_vis = aud["lili_vis"]
    lili_open = aud["lili_open"]
    spk_gates = aud["spk_gates"]
    spk_open = aud["spk_open"]

    def g_talk(spk: str, fi: int) -> bool:
        arr = spk_gates.get(spk)
        return bool(arr[fi]) if arr and fi < len(arr) else False

    def g_open(spk: str, fi: int) -> float:
        arr = spk_open.get(spk)
        return float(arr[fi]) if arr and fi < len(arr) else 0.0

    # Microanimation channels (unique seed per scene -> zero periodic mechanical loops!)
    sc_num = int(sched["scene_number"])
    m_breath = micro_breath(nf, fps=FPS, rate_hz=0.36, seed=1000 + sc_num)
    m_gaze = micro_gaze(nf, fps=FPS, base_xy=(0.20, -0.05), amp=0.35, seed=2000 + sc_num)
    m_blink = micro_blink(nf, fps=FPS, mean_interval_s=2.35, seed=3000 + sc_num, suppress_mask=m_gaze["is_saccade"])
    m_ant = micro_antennae(nf, fps=FPS, wind_strength=0.30, seed=4000 + sc_num)
    m_head = micro_head_tilt(nf, fps=FPS, amp=1.2, seed=5000 + sc_num)
    m_post = micro_posture(nf, fps=FPS, amp=1.0, seed=6000 + sc_num)

    clouds_day = [SoftCloud(240.0, 122.0, 380.0, 82.0, 15.0, 0.14), SoftCloud(1020.0, 108.0, 420.0, 92.0, 11.5, 0.12)]
    clouds_gold = [SoftCloud(240.0, 130.0, 400.0, 88.0, 14.0, 0.15, tint=(1.0, 0.91, 0.76)), SoftCloud(1060.0, 114.0, 420.0, 92.0, 11.0, 0.13, tint=(1.0, 0.88, 0.72))]
    swallows = [(300.0, 165.0, 34.0, 0.76, 0.2), (355.0, 188.0, 30.0, 0.62, 1.4), (1440.0, 145.0, 28.0, 0.56, 2.5)]

    bee_fr = load_rgba_f32(ASSETS_2D_DIR / "bee_friend_hd.png")
    bfly_or = load_rgba_f32(ASSETS_2D_DIR / "butterfly_orange_hd.png")
    bfly_pu_c = load_rgba_f32(PLATES_DIR / "sprite_butterfly_purple_closed.png")
    bfly_pu_t = load_rgba_f32(ASSETS_2D_DIR / "butterfly_purple_hd_talk.png")

    def dp_or_default(p: Path | None) -> np.ndarray:
        return load_depth_map(p)

    # Load only scene-specific painted plates (low working RAM!)
    st: dict[str, Any] = {}
    hard_cuts: list[int] = []
    fade_windows: list[dict[str, int]] = []

    if sid == "sc_01":
        st["dawn"] = load_rgb_1080p(KF_DIR / "ghibli_opening_dawn.png")
        st["dawn_dp"] = dp_or_default(DP_DIR / "ghibli_opening_dawn_depth.png")
        st["hives"] = load_rgb_1080p(KF_DIR / "ghibli_bg_01.png")
        st["hives_dp"] = dp_or_default(DP_DIR / "ghibli_bg_01_depth.png")
        hard_cuts = [int(round(0.36 * nf)), int(round(0.70 * nf))]
        fade_windows = [{"start_frame": 0, "end_frame": 16}]
    elif sid == "sc_02":
        st["atelier"] = load_rgb_1080p(PLATES_DIR / "bg_s04_atelier_depart.png")
        st["atelier_dp"] = dp_or_default(None)
        st["door"] = load_rgb_1080p(KF_DIR / "ghibli_bg_01.png")
        st["door_dp"] = dp_or_default(DP_DIR / "ghibli_bg_01_depth.png")
        hard_cuts = [int(round(0.54 * nf))]
    elif sid == "sc_03":
        full02 = load_rgb_1080p(KF_DIR / "ghibli_bg_02.png")
        dp02 = dp_or_default(DP_DIR / "ghibli_bg_02_depth.png")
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
        hard_cuts = [int(round(0.72 * nf))]
    elif sid == "sc_10":
        c_bg, t_bg = build_lipsync_bg_pair(KF_DIR / "ghibli_bg_05.png", KF_DIR / "ghibli_bg_05_open.png", (0.55, 0.22, 0.90, 0.72))
        st["c"] = c_bg
        st["t"] = t_bg
        st["dp"] = dp_or_default(DP_DIR / "ghibli_bg_05_depth.png")
        st["sun_cu_c"] = crop_1080p(c_bg, (0.36, 0.06, 0.98, 0.84))
        st["sun_cu_t"] = crop_1080p(t_bg, (0.36, 0.06, 0.98, 0.84))
        st["sun_cu_dp"] = crop_1080p(st["dp"], (0.36, 0.06, 0.98, 0.84), interp=cv2.INTER_LINEAR)
        hard_cuts = [int(round(0.26 * nf)), int(round(0.55 * nf)), int(round(0.72 * nf)), int(round(0.90 * nf))]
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
        # Grade meadow consistently in golden hour (no harsh noon/sunset jump!)
        val_raw = load_rgb_1080p(KF_DIR / "ghibli_bg_01.png")
        st["valley"] = np.clip(val_raw * np.array([1.10, 0.92, 0.74], dtype=np.float32) + np.array([0.04, 0.01, -0.02], dtype=np.float32), 0.0, 1.0)
        st["valley_dp"] = dp_or_default(DP_DIR / "ghibli_bg_01_depth.png")
        hard_cuts = [int(round(0.68 * nf))]
    elif sid == "sc_16":
        st["bg"] = load_rgb_1080p(PLATES_DIR / "bg_s18_coucher_soleil_petale.png")
        st["dp"] = dp_or_default(None)
    elif sid == "sc_17":
        st["poppy"] = load_rgb_1080p(KF_DIR / "ghibli_bg_03.png")
        st["poppy_dp"] = dp_or_default(DP_DIR / "ghibli_bg_03_depth.png")
        st["rain"] = load_rgb_1080p(KF_DIR / "ghibli_bg_08.png")
        st["rain_dp"] = dp_or_default(DP_DIR / "ghibli_bg_08_depth.png")
        st["cocci"] = load_rgba_f32(PLATES_DIR / "sprite_coccinelle.png")
        hard_cuts = [int(round(0.54 * nf))]
    elif sid == "sc_18":
        st["night"] = load_rgb_1080p(KF_DIR / "ghibli_bg_09.png")
        st["night_dp"] = dp_or_default(DP_DIR / "ghibli_bg_09_depth.png")
        st["still"] = load_rgb_1080p(PLATES_DIR / "still_p12_chapeau_carte_miel.png")
        st["med1"] = load_rgba_f32(PLATES_DIR / "medallion_tournesols.png")
        st["med2"] = load_rgba_f32(PLATES_DIR / "medallion_muguet_papillon.png")
        st["med3"] = load_rgba_f32(PLATES_DIR / "medallion_cerisiers_roses.png")
        st["lantern_field"] = LanternLightField(radius_px=390.0, base_strength=0.66)
        hard_cuts = [int(math.ceil(f * (nf - 1))) for f in (0.25, 0.44, 0.72, 0.84)]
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
        hard_cuts = [int(math.ceil(f * (nf - 1))) for f in (0.22, 0.44, 0.66, 0.86)]
    elif sid == "sc_20":
        st["bg"] = load_rgb_1080p(KF_DIR / "ghibli_bg_10.png")
        st["dp"] = dp_or_default(DP_DIR / "ghibli_bg_10_depth.png")
    elif sid == "credits_final":
        st["night"] = load_rgb_1080p(KF_DIR / "ghibli_bg_09.png")
        st["night_dp"] = dp_or_default(DP_DIR / "ghibli_bg_09_depth.png")
        st["p15_lili"] = load_rgba_f32(PLATES_DIR / "still_p15_lili_generique.png")
        fade_windows = [{"start_frame": max(0, nf - 46), "end_frame": nf - 1}]

    proc = subprocess.Popen([
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(scene_wav),
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "aac", "-b:a", "256k", "-ar", str(SR_48K), "-ac", "2",
        "-metadata:s:a:0", "language=fra",
        "-shortest", "-movflags", "+faststart",
        str(tmp_mp4),
    ], stdin=subprocess.PIPE)

    dt = 1.0 / float(FPS)
    sp_hat_y = Spring1D(omega=12.0, zeta=0.52)
    sp_hat_r = Spring1D(omega=11.0, zeta=0.50)
    sp_flw = Spring1D(omega=9.5, zeta=0.45)
    sp_bp_y = Spring1D(omega=10.5, zeta=0.56)
    sp_bp_r = Spring1D(omega=10.0, zeta=0.52)
    sp_bsk = Spring1D(omega=7.5, zeta=0.36)
    sp_lan = Spring1D(omega=5.2, zeta=0.28)
    sp_tilt = Spring1D(omega=9.0, zeta=0.60)
    wing_phase = 0.0
    prev_lx, prev_ly = 0.0, 0.0
    prev_vx, prev_vy = 0.0, 0.0
    heart_pts: list[tuple[float, float]] = []

    def make_pose(
        pk: str,
        scale_px: float,
        fi: int,
        lx: float,
        ly: float,
        wing_hz: float,
        wing_amp: float,
        viseme: str = "closed",
        eyelid_state: str = "open",
        blink_override: float | None = None,
        gaze_xy: tuple[float, float] | None = None,
        head_tilt: float = 0.0,
        head_nod: float = 0.0,
        body_tilt: float = 0.0,
        torso_lean: float = 0.0,
        squash_y: float = 1.0,
        facing: float = 1.0,
        basket_attached: bool | None = None,
        pollen_fill: float = 0.85,
        lantern_attached: bool = False,
        lantern_flicker: float = 1.0,
        use_winter_bonnet: bool = False,
        arm_r_deg: float = 0.0,
        arm_r_ext: float = 0.0,
        leg_ext: float = 0.0,
    ) -> LiliPoseV8:
        nonlocal wing_phase, prev_lx, prev_ly, prev_vx, prev_vy
        t_cur = fi / float(FPS)
        if fi == 0:
            vx, vy, ax, ay = 0.0, 0.0, 0.0, 0.0
        else:
            vx = (lx - prev_lx) / dt
            vy = (ly - prev_ly) / dt
            ax = (vx - prev_vx) / dt
            ay = (vy - prev_vy) / dt
        prev_lx, prev_ly = lx, ly
        prev_vx, prev_vy = vx, vy

        v_sq, bend_x = velocity_squash_stretch(vx, vy, ax, ay)
        sq = max(0.86, min(1.14, squash_y * (0.5 + 0.5 * v_sq)))
        wing_phase += wing_hz * dt * math.tau
        wu, wl, wc, wb = _wing_wave(t_cur, wing_hz, wing_amp)

        hat_dy = sp_hat_y.step(-0.015 * vy - 0.0015 * ay, dt)
        hat_r = sp_hat_r.step(-0.22 * (body_tilt + torso_lean) - 0.008 * vx, dt)
        flw_r = sp_flw.step(hat_r * 1.35 - 0.012 * vx + 2.0 * math.sin(t_cur * 2.1), dt)
        bp_dy = sp_bp_y.step(-0.016 * vy - 0.0016 * ay, dt)
        bp_r = sp_bp_r.step(-0.26 * (body_tilt + torso_lean) - 0.010 * vx, dt)
        bsk_r = sp_bsk.step(-0.022 * ax, dt)
        lan_r = sp_lan.step(-0.028 * ax + 5.0 * math.sin(t_cur * 1.8), dt)

        gx = gaze_xy[0] if gaze_xy is not None else m_gaze["gaze_x"][fi]
        gy = gaze_xy[1] if gaze_xy is not None else m_gaze["gaze_y"][fi]
        blk = blink_override if blink_override is not None else m_blink["values"][fi]

        return LiliPoseV8(
            pose_key=pk,
            scale_px=float(scale_px),
            facing=float(facing),
            frame_idx=fi,
            acting_step_frames=2,
            pelvis_dx=m_post["pelvis_dx"][fi] * 0.4,
            pelvis_dy=m_post["pelvis_dy"][fi] * 0.4,
            body_tilt_deg=float(body_tilt),
            torso_lean_deg=float(torso_lean),
            squash_y=float(sq),
            breath=float(m_breath[fi]),
            torso_bend_x=float(bend_x),
            head_tilt_deg=float(head_tilt + m_head["head_tilt_deg"][fi] * 0.55),
            head_nod_deg=float(head_nod + m_head["head_nod_deg"][fi] * 0.55),
            gaze_x=float(max(-1.0, min(1.0, gx))),
            gaze_y=float(max(-1.0, min(1.0, gy))),
            blink_amt=float(max(0.0, min(1.0, blk))),
            eyelid_state=eyelid_state,
            mouth_viseme=viseme,
            ant_l_deg=float(m_ant["ant_l_deg"][fi]),
            ant_r_deg=float(m_ant["ant_r_deg"][fi]),
            ant_l_flex=float(m_ant["ant_l_flex"][fi]),
            ant_r_flex=float(m_ant["ant_r_flex"][fi]),
            wing_up_deg=wu,
            wing_lo_deg=wl,
            wing_blur=wb,
            wing_camber=wc,
            arm_r_deg=arm_r_deg,
            arm_r_extend=arm_r_ext,
            leg_l_extend=leg_ext,
            leg_r_extend=leg_ext,
            hat_bounce_dy=float(max(-14.0, min(14.0, hat_dy))),
            hat_tilt_deg=float(max(-14.0, min(14.0, hat_r))),
            hat_flower_sway_deg=float(max(-20.0, min(20.0, flw_r))),
            use_winter_bonnet=bool(use_winter_bonnet),
            backpack_bounce_dy=float(max(-14.0, min(14.0, bp_dy))),
            backpack_tilt_deg=float(max(-14.0, min(14.0, bp_r))),
            basket_attached=basket_attached,
            basket_tilt_deg=float(max(-26.0, min(26.0, bsk_r))),
            pollen_fill=float(pollen_fill),
            lantern_attached=bool(lantern_attached),
            lantern_swing_deg=float(max(-24.0, min(24.0, lan_r))),
            lantern_flicker=float(lantern_flicker),
        )

    # Precompute Hermite arcs for key scenes
    arc_s01_a = HermiteArc([(0.0, 220.0, 560.0), (0.5, 920.0, 465.0), (1.0, 1660.0, 430.0)])
    arc_s01_b = HermiteArc([(0.0, 380.0, 520.0), (0.5, 760.0, 470.0), (1.0, 1060.0, 515.0)])
    arc_s02_fly = HermiteArc([(0.0, 650.0, 635.0), (0.5, 1140.0, 485.0), (1.0, 1780.0, 405.0)])
    arc_s03 = HermiteArc([(0.0, 190.0, 480.0), (0.35, 760.0, 390.0), (0.70, 1260.0, 520.0), (1.0, 1780.0, 425.0)])
    arc_s04 = HermiteArc([(0.0, 260.0, 520.0), (0.45, 760.0, 485.0), (0.72, 860.0, 505.0), (1.0, 1780.0, 445.0)])
    arc_s11 = HermiteArc([(0.0, 410.0, 505.0), (0.5, 650.0, 530.0), (1.0, 745.0, 515.0)])
    arc_s15 = HermiteArc([(0.0, 560.0, 520.0), (0.5, 1280.0, 470.0), (1.0, 460.0, 475.0)])
    arc_s17 = HermiteArc([(0.0, 480.0, 480.0), (0.5, 980.0, 395.0), (1.0, 1520.0, 455.0)])
    arc_s18_m = HermiteArc([(0.0, 360.0, 470.0), (1.0, 920.0, 490.0)])
    arc_s18_l = HermiteArc([(0.0, 1420.0, 495.0), (0.5, 960.0, 435.0), (1.0, 440.0, 400.0)])
    arc_s19_sp = HermiteArc([(0.0, 260.0, 500.0), (1.0, 1600.0, 415.0)])

    try:
        for fi in range(nf):
            t = fi / float(FPS)
            u = fi / float(max(1, nf - 1))
            ue = smootherstep(u)
            vis = lili_vis[quantize_step(fi, 2)]
            op_l = lili_open[fi]

            if sid == "sc_01":
                if u < 0.36:
                    us = u / 0.36
                    use = smootherstep(us)
                    frame = render_living_plate(st["dawn"], st["dawn_dp"], t, pan_x=-26.0 + 54.0 * use, zoom=1.02 + 0.04 * use, wind_amp_px=2.8)
                    draw_soft_clouds(frame, t, clouds_gold, pan_x=-26.0 + 54.0 * use)
                    draw_swallows(frame, t, swallows)
                    lx, ly, _, vy, _, _ = arc_s01_a.eval(us)
                    draw_sec_sprite_v8(frame, bee_fr, None, None, lx - 140.0, ly - 55.0, 125.0, t, flap_hz=5.0, bob_amp=10.0)
                    draw_sec_sprite_v8(frame, bfly_or, None, None, 1380.0 + 60.0 * math.sin(t * 0.9), 630.0, 112.0, t, flap_hz=4.0, bob_amp=18.0)
                    pose = make_pose("three_quarter_r", 235.0, fi, lx, ly, 5.4, 21.0, body_tilt=sp_tilt.step(max(-8, min(8, vy * 0.02)), dt))
                    rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_DAWN)
                    add_directional_sun_haze(frame, (0.20, 0.14), (1.0, 0.90, 0.72), 0.06)
                    draw_seasonal_particles_v7(frame, t, "pollen", 10, 101)
                    draw_title_card_v8(frame, t)
                elif u < 0.70:
                    us = (u - 0.36) / 0.34
                    frame = render_living_plate(st["hives"], st["hives_dp"], t, pan_x=-20.0 + 44.0 * smootherstep(us), zoom=1.04, wind_amp_px=3.0)
                    draw_soft_clouds(frame, t, clouds_day)
                    lx, ly, _, _, _, _ = arc_s01_b.eval(us)
                    draw_sec_sprite_v8(frame, bee_fr, None, None, 1260.0 + 30.0 * math.sin(t * 1.6), 495.0, 140.0, t, facing=-1.0, flap_hz=4.8, bob_amp=12.0)
                    pk = "profile_r" if us < 0.6 else "three_quarter_r"
                    pose = make_pose(pk, 248.0, fi, lx, ly, 5.0, 20.0, body_tilt=sp_tilt.step(4.0, dt))
                    rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_DAWN)
                    draw_seasonal_particles_v7(frame, t, "pollen", 9, 102)
                else:
                    us = (u - 0.70) / 0.30
                    frame = render_living_plate(st["hives"], st["hives_dp"], t, pan_x=22.0 + 18.0 * us, zoom=1.07 + 0.03 * us, wind_amp_px=2.6)
                    draw_soft_clouds(frame, t, clouds_day)
                    pk = "back" if us < 0.62 else "three_quarter_r"
                    lx, ly = 860.0, 585.0 + 6.0 * math.sin(t * 1.5)
                    pose = make_pose(pk, 295.0, fi, lx, ly, 3.8, 14.0, body_tilt=sp_tilt.step(-3.0 if pk == "back" else 3.0, dt), gaze_xy=(0.55, -0.25))
                    rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_DAWN)
                    draw_seasonal_particles_v7(frame, t, "pollen", 9, 103)
                frame = apply_cinema_grade_v7(frame, fi, mood="dawn")
                if fi < 14:
                    frame *= smootherstep(fi / 13.0)

            elif sid == "sc_02":
                if u < 0.54:
                    us = u / 0.54
                    frame = render_living_plate(st["atelier"], st["atelier_dp"], t, pan_x=-16.0 + 30.0 * smootherstep(us), zoom=1.03 + 0.02 * us, wind_amp_px=0.0)
                    lx, ly = 660.0 + 35.0 * smootherstep(us), 748.0
                    # Speak line tts_s02_lili_depart at 1.50..4.16s in three_quarter_r, then read_map!
                    pk = "three_quarter_r" if (op_l > 0.05 or t < 4.5) else "read_map"
                    gx = 0.4 * math.sin(t * 1.8) if pk == "read_map" else m_gaze["gaze_x"][fi]
                    pose = make_pose(pk, 290.0, fi, lx, ly, 2.2, 8.0, viseme=vis if pk == "three_quarter_r" else "closed", eyelid_state="closed_happy" if op_l < 0.1 else "open", gaze_xy=(gx, 0.25 if pk == "read_map" else -0.05), body_tilt=sp_tilt.step(2.0 * math.sin(t * 1.3), dt))
                    sh = compute_contact_shadow(0.0, 0.0)
                    rig.composite_onto(frame, pose, lx, ly, anchor="foot", contact_shadow_strength=0.88, contact_shadow_rx=sh["rx"], contact_shadow_ry=sh["ry"], env_light=LIGHT_ATELIER)
                    add_directional_sun_haze(frame, (0.76, 0.28), (1.0, 0.88, 0.62), 0.07)
                    draw_seasonal_particles_v7(frame, t, "pollen", 8, 201, wind_vx=10.0)
                    frame = apply_cinema_grade_v7(frame, fi, mood="atelier")
                else:
                    us = (u - 0.54) / 0.46
                    frame = render_living_plate(st["door"], st["door_dp"], t, pan_x=-18.0 + 48.0 * smootherstep(us), zoom=1.04, wind_amp_px=2.8)
                    draw_soft_clouds(frame, t, clouds_day)
                    if us < 0.40:
                        antic = smoothstep(0.24, 0.40, us)
                        lx, ly, sq = 650.0, 635.0 + 12.0 * antic, 1.0 - 0.08 * antic
                        pk = "three_quarter_r"
                    else:
                        uf = (us - 0.40) / 0.60
                        lx, ly, _, _, _, _ = arc_s02_fly.eval(uf)
                        sq = 1.0 + 0.05 * math.sin(uf * math.pi)
                        pk = "profile_r"
                    draw_sec_sprite_v8(frame, bee_fr, None, None, 470.0, 600.0, 155.0, t, flap_hz=4.5, bob_amp=9.0)
                    pose = make_pose(pk, 265.0, fi, lx, ly, 4.0 + 2.0 * smoothstep(0.35, 0.55, us), 21.0, viseme=vis if pk == "three_quarter_r" else "closed", squash_y=sq, body_tilt=sp_tilt.step(6.0 if pk == "profile_r" else 0.0, dt), basket_attached=True, pollen_fill=0.15)
                    rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_MORNING_HILLS)
                    draw_seasonal_particles_v7(frame, t, "pollen", 9, 202)
                    frame = apply_cinema_grade_v7(frame, fi, mood="morning_hills")

            elif sid == "sc_03":
                pan_x = -28.0 + ue * 58.0
                frame = render_living_plate(st["hills"], st["hills_dp"], t, pan_x=pan_x, zoom=1.04 + 0.03 * math.sin(u * math.pi), wind_amp_px=2.8, sky_cutoff_y=0.38)
                draw_soft_clouds(frame, t, clouds_day, pan_x=pan_x)
                add_water_glints(frame, st["river"], t)
                draw_swallows(frame, t, swallows)
                lx, ly, _, vy, _, _ = arc_s03.eval(u)
                draw_sec_sprite_v8(frame, st["bird_c"], None, st["bird_b"], 380.0 + 960.0 * u, 285.0, 155.0, t, angle_deg=-7.0, bob_amp=14.0, blink_amt=1.0 if m_blink["values"][fi] > 0.5 else 0.0)
                pose = make_pose("profile_r", 232.0, fi, lx, ly, 5.6, 22.0, body_tilt=sp_tilt.step(max(-9, min(10, vy * 0.025 + 4.0)), dt), basket_attached=True, pollen_fill=0.15)
                rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_MORNING_HILLS)
                add_directional_sun_haze(frame, (0.80, 0.14), (1.0, 0.94, 0.78), 0.05)
                draw_seasonal_particles_v7(frame, t, "pollen", 9, 301)
                frame = apply_cinema_grade_v7(frame, fi, mood="morning_hills")

            elif sid == "sc_04":
                pan_x = -20.0 + ue * 44.0
                frame = render_living_plate(st["bg"], st["dp"], t, pan_x=pan_x, zoom=1.03 + 0.03 * ue, wind_amp_px=2.4)
                add_water_glints(frame, st["river"], t)
                bx, by = 790.0 + 125.0 * math.sin(t * 1.1), 540.0 + 38.0 * math.cos(t * 1.5)
                draw_sec_sprite_v8(frame, bfly_or, None, None, bx, by, 128.0, t, flap_hz=4.2)
                lx, ly, _, _, _, _ = arc_s04.eval(u)
                pk = "three_quarter_r" if u < 0.78 else "profile_r"
                pose = make_pose(pk, 260.0, fi, lx, ly, 5.0, 20.0, viseme=vis if pk == "three_quarter_r" else "closed", eyelid_state="wide" if op_l > 0.2 else "open", gaze_xy=(0.55, -0.15), body_tilt=sp_tilt.step(4.0 * math.sin(t * 1.3), dt), basket_attached=True, pollen_fill=0.15)
                rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_FOUNTAIN_SHADE)
                draw_seasonal_particles_v7(frame, t, "mist", 6, 401, wind_vx=18.0)
                draw_seasonal_particles_v7(frame, t, "pollen", 8, 402)
                frame = apply_cinema_grade_v7(frame, fi, mood="fountain")

            elif sid == "sc_07":
                frame = render_living_plate(st["bg"], st["dp"], t, pan_x=-14.0 + 28.0 * ue, zoom=1.03, wind_amp_px=3.0)
                draw_soft_clouds(frame, t, clouds_day)
                ttalk = 1.0 if (g_talk("Tulipe 1", fi) or g_talk("Tulipe 2", fi)) else 0.0
                tblink = 1.0 if ((fi % 143) in (40, 41, 42, 43, 44)) else 0.0
                lx = 560.0
                ly = 560.0 - (12.0 * abs(math.sin(t * 5.0)) if op_l > 0.1 else 7.0 * math.sin(t * 2.0))
                eye_tul = compute_eyeline_gaze_toward_lili((1300.0, 682.0), (lx, ly))
                # Individualized per-bloom sway across the 3 dancing tulips!
                tulip_pivots = [
                    (0.24, 0.42, 0.22, 0.0),
                    (0.50, 0.40, 0.22, 1.3),
                    (0.76, 0.42, 0.22, 2.5),
                ]
                draw_sec_sprite_v8(
                    frame, st["tul_c"], st["tul_t"], st["tul_b"], 1300.0, 682.0 - 14.0 * abs(math.sin(t * 3.1)),
                    560.0, t, angle_deg=eye_tul["head_turn_deg"] * 0.4, talk_amt=ttalk, blink_amt=tblink,
                    mouth_roi_norm=(0.18, 0.28, 0.84, 0.44), eye_roi_norm=(0.18, 0.18, 0.84, 0.34),
                    bloom_pivots=tulip_pivots, wind_amp_deg=6.2, shadow_rx=140.0,
                )
                # Use three_quarter_r with laugh visemes during speech so mouth lip-syncs cleanly, laugh variant on peak silent giggle
                pk = "three_quarter_r" if (op_l > 0.05 or u < 0.72) else "laugh"
                pose = make_pose(pk, 295.0, fi, lx, ly, 4.8, 19.0, viseme=vis if pk == "three_quarter_r" else "laugh", eyelid_state="closed_happy" if (op_l > 0.2 or pk == "laugh") else "open", gaze_xy=(0.62, -0.05), squash_y=1.0 + 0.04 * math.sin(t * 5.0) if op_l > 0.1 else 1.0, body_tilt=sp_tilt.step(4.0 * math.sin(t * 2.4), dt), basket_attached=True, pollen_fill=0.90)
                rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_POPPY_DAY)
                draw_seasonal_particles_v7(frame, t, "pollen", 9, 701)
                frame = apply_cinema_grade_v7(frame, fi, mood="poppy_day")

            elif sid == "sc_08":
                frame = render_living_plate(st["bg"], st["dp"], t, pan_x=-12.0 + 24.0 * ue, zoom=1.03, wind_amp_px=2.6)
                draw_soft_clouds(frame, t, clouds_day)
                mtalk = 1.0 if g_talk("Marguerite 1", fi) else 0.0
                mblink = 1.0 if ((fi % 161) in (55, 56, 57, 58, 59)) else 0.0
                blush = smoothstep(9.0, 13.0, t)
                lx, ly = 675.0, 515.0 + 7.0 * math.sin(t * 2.0)
                eye_dais = compute_eyeline_gaze_toward_lili((1245.0, 690.0), (lx, ly))
                daisy_pivots = [(0.35, 0.36, 0.26, 0.0), (0.68, 0.38, 0.26, 1.8)]
                draw_sec_sprite_v8(
                    frame, st["daisy_c"], st["daisy_t"], st["daisy_b"], 1245.0, 690.0, 495.0, t,
                    angle_deg=eye_dais["head_turn_deg"] * 0.35, talk_amt=mtalk, blink_amt=mblink,
                    mouth_roi_norm=(0.24, 0.30, 0.78, 0.44), eye_roi_norm=(0.24, 0.20, 0.78, 0.34),
                    bloom_pivots=daisy_pivots, wind_amp_deg=4.8,
                    bob_amp=4.0, tint=(1.0, 1.0 - 0.05 * blush, 1.0 - 0.05 * blush), shadow_rx=130.0,
                )
                pose = make_pose("three_quarter_r", 285.0, fi, lx, ly, 4.4, 17.0, viseme=vis, eyelid_state="closed_happy" if t > 10.0 else "open", gaze_xy=(0.55, 0.12), head_tilt=5.5, body_tilt=sp_tilt.step(3.2 * math.sin(t * 1.2), dt), basket_attached=True, pollen_fill=0.90)
                rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_MORNING_HILLS)
                draw_seasonal_particles_v7(frame, t, "pollen", 9, 801)
                frame = apply_cinema_grade_v7(frame, fi, mood="morning_hills")

            elif sid == "sc_09":
                if u < 0.72:
                    us = u / 0.72
                    frame = render_living_plate(st["bg"], st["dp"], t, pan_x=-14.0 + 26.0 * us, zoom=1.03, wind_amp_px=2.2)
                    rose_pivots = [(0.34, 0.36, 0.24, 0.0), (0.68, 0.42, 0.24, 1.5)]
                    rblink = 1.0 if ((fi % 151) in (45, 46, 47, 48, 49)) else 0.0
                    draw_sec_sprite_v8(
                        frame, st["rose_c"], None, st["rose_b"], 1345.0, 665.0, 495.0, t,
                        blink_amt=rblink, eye_roi_norm=(0.24, 0.20, 0.78, 0.36),
                        bloom_pivots=rose_pivots, wind_amp_deg=4.2, shadow_rx=125.0,
                    )
                    lx, ly = 590.0 + 40.0 * us, 540.0 + 8.0 * math.sin(t * 1.9)
                    pose = make_pose("three_quarter_r", 285.0, fi, lx, ly, 4.4, 18.0, viseme=vis, gaze_xy=(0.60, 0.05), body_tilt=sp_tilt.step(3.0, dt), basket_attached=True, pollen_fill=0.90)
                    rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_POPPY_DAY)
                else:
                    # Dedicated close-up savoring the rose perfume AFTER speaking finishes!
                    us = (u - 0.72) / 0.28
                    frame = render_living_plate(st["bokeh"], np.full((H, W), 0.25, dtype=np.float32), t, pan_x=10.0 * us, zoom=1.02 + 0.04 * smootherstep(us), wind_amp_px=1.4, sky_cutoff_y=0.05)
                    lx, ly = 920.0, 560.0 + 8.0 * math.sin(t * 1.5)
                    inhale = 0.04 * math.sin(us * math.pi)
                    pose = make_pose("three_quarter_r", 485.0, fi, lx, ly, 3.6, 14.0, viseme=vis if op_l > 0.05 else "smile", eyelid_state="closed_happy", blink_override=1.0 if (0.20 <= us <= 0.80 and op_l <= 0.05) else None, squash_y=1.0 + inhale, head_tilt=-4.0 * math.sin(us * math.pi), body_tilt=sp_tilt.step(-4.0 * math.sin(us * math.pi), dt), basket_attached=True, pollen_fill=0.90)
                    rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_POPPY_CLOSEUP)
                draw_seasonal_particles_v7(frame, t, "petals", 8, 901, wind_vx=20.0)
                frame = apply_cinema_grade_v7(frame, fi, mood="poppy_day")

            elif sid == "sc_10":
                sun_t = g_talk("Vieux Tournesol", fi)
                if (0.26 <= u < 0.55) or (0.72 <= u < 0.90):
                    bg_s = st["sun_cu_t"] if sun_t else st["sun_cu_c"]
                    frame = render_living_plate(bg_s, st["sun_cu_dp"], t, pan_x=-6.0 + 12.0 * u, zoom=1.03, wind_amp_px=1.6, sky_cutoff_y=0.18)
                    lx, ly = 230.0, 665.0 + 6.0 * math.sin(t * 1.6)
                    nod = 5.5 * math.sin(t * 2.6) if sun_t else 0.0
                    pose = make_pose("low_angle", 255.0, fi, lx, ly, 3.8, 15.0, viseme="smile", gaze_xy=(0.58, -0.45), head_nod=nod, body_tilt=sp_tilt.step(-3.0, dt))
                    rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_GOLDEN_HOUR)
                else:
                    bg_s = st["t"] if sun_t else st["c"]
                    frame = render_living_plate(bg_s, st["dp"], t, pan_x=-10.0 + 20.0 * ue, zoom=1.02 + 0.02 * ue, wind_amp_px=2.2, sky_cutoff_y=0.35)
                    draw_soft_clouds(frame, t, clouds_gold)
                    lx, ly = 510.0, 620.0 + 7.0 * math.sin(t * 1.8)
                    nod = 4.5 * math.sin(t * 2.4) if sun_t else 0.0
                    pose = make_pose("three_quarter_r", 290.0, fi, lx, ly, 4.0, 16.0, viseme="smile", gaze_xy=(0.65, -0.40), head_nod=nod, body_tilt=sp_tilt.step(-4.0, dt), basket_attached=True, pollen_fill=0.90)
                    rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_GOLDEN_HOUR)
                add_directional_sun_haze(frame, (0.78, 0.16), (1.0, 0.90, 0.64), 0.06)
                draw_seasonal_particles_v7(frame, t, "pollen", 9, 1001)
                frame = apply_cinema_grade_v7(frame, fi, mood="golden_hour")

            elif sid == "sc_11":
                frame = render_living_plate(st["bg"], st["dp"], t, pan_x=-14.0 + 28.0 * ue, pan_y=10.0 * (1.0 - ue), zoom=1.03, wind_amp_px=1.6)
                add_water_glints(frame, st["river"], t)
                lx, ly, _, _, _, _ = arc_s11.eval(u)
                # Keep three_quarter_r during speech so visemes are crystal clear, read_map around speech, back at end!
                pk = "three_quarter_r" if op_l > 0.05 else ("read_map" if u < 0.72 else "back")
                gx = 0.45 * math.sin(t * 1.7) if pk == "read_map" else 0.40
                pose = make_pose(pk, 278.0, fi, lx, ly, 4.2, 17.0, viseme=vis if pk != "back" else "closed", gaze_xy=(gx, 0.20 if pk == "read_map" else -0.10), body_tilt=sp_tilt.step(2.0 * math.sin(t * 1.4), dt))
                rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_WATERFALL_MIST)
                draw_seasonal_particles_v7(frame, t, "mist", 9, 1101, wind_vx=22.0)
                frame = apply_cinema_grade_v7(frame, fi, mood="waterfall")

            elif sid == "sc_12":
                frame = render_living_plate(st["bg"], st["dp"], t, pan_x=-14.0 + 28.0 * ue, zoom=1.03, wind_amp_px=2.2)
                draw_soft_clouds(frame, t, clouds_day)
                lx = 895.0 + 28.0 * math.sin(t * 0.8)
                ly = 510.0 + 8.0 * math.sin(t * 2.0)
                e_lap = compute_eyeline_gaze_toward_lili((1465.0, 668.0), (lx, ly))
                e_brd = compute_eyeline_gaze_toward_lili((430.0, 675.0), (lx, ly))
                e_pou = compute_eyeline_gaze_toward_lili((695.0, 725.0), (lx, ly))
                draw_sec_sprite_v8(frame, st["lap_c"], None, st["lap_b"], 1465.0, 668.0, 355.0, t, angle_deg=e_lap["head_turn_deg"] * 0.3, bob_amp=4.5, bob_hz=0.95, blink_amt=1.0 if ((fi % 167) in (40, 41, 42, 43)) else 0.0, shadow_rx=110.0)
                draw_sec_sprite_v8(frame, st["brd_c"], None, st["brd_b"], 430.0, 675.0, 210.0, t, angle_deg=e_brd["head_turn_deg"] * 0.3, facing=-1.0, bob_amp=6.0, bob_hz=1.45, blink_amt=1.0 if ((fi % 139) in (70, 71, 72, 73)) else 0.0, shadow_rx=65.0)
                draw_sec_sprite_v8(frame, st["pou_c"], None, st["pou_b"], 695.0, 725.0, 182.0, t, angle_deg=e_pou["head_turn_deg"] * 0.3, bob_amp=7.0, bob_hz=1.85, blink_amt=1.0 if ((fi % 157) in (90, 91, 92, 93)) else 0.0, shadow_rx=58.0)
                draw_sec_sprite_v8(frame, st["cocci"], None, None, 1155.0 + 18.0 * math.sin(t * 0.7), 785.0, 90.0, t, angle_deg=-8.0 + 4.0 * math.sin(t * 1.9))
                pose = make_pose("three_quarter_r", 275.0, fi, lx, ly, 4.5, 19.0, viseme=vis, eyelid_state="closed_happy" if op_l > 0.25 else "open", gaze_xy=(0.45 * math.sin(t * 0.9), 0.12), body_tilt=sp_tilt.step(3.0 * math.sin(t * 1.5), dt), basket_attached=True, pollen_fill=0.90)
                rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_MORNING_HILLS)
                draw_seasonal_particles_v7(frame, t, "pollen", 9, 1201)
                frame = apply_cinema_grade_v7(frame, fi, mood="morning_hills")

            elif sid in ("sc_13", "sc_14"):
                rev_u = smoothstep(0.45, 0.74, u)
                f_t = render_living_plate(st["tired"], st["dp"], t, pan_x=-12.0 + 24.0 * ue, zoom=1.03, wind_amp_px=2.0)
                f_a = render_living_plate(st["awake"], st["dp"], t, pan_x=-12.0 + 24.0 * ue, zoom=1.03, wind_amp_px=2.6)
                cx_rev = (690.0, 390.0) if sid == "sc_13" else (1200.0, 680.0)
                frame = localized_revival_blend(f_t, f_a, cx_rev, rev_u)

                lx = 1140.0 if sid == "sc_13" else 560.0
                ly = 490.0 + 8.0 * math.sin(t * 1.9)
                # Use three_quarter_l in SC13 (when not pouring, or three_quarter_r while speaking visemes) and three_quarter_r in SC14
                pk = "three_quarter_l" if sid == "sc_13" else "three_quarter_r"
                # Dynamic basket fill drains 0.90 -> 0.45 during deposit_pollen
                p_fill = 0.90 - 0.45 * smoothstep(0.28, 0.70, u) if sid == "sc_13" else 0.75 - 0.40 * smoothstep(0.30, 0.70, u)
                pose = make_pose(pk, 285.0, fi, lx, ly, 4.4, 18.0, viseme=vis, eyelid_state="soft_concern" if (sid == "sc_13" and u < 0.45) else "closed_happy", gaze_xy=(-0.60 if sid == "sc_13" else 0.60, 0.15), body_tilt=sp_tilt.step(-4.0 if sid == "sc_13" else 4.0, dt), basket_attached=True, pollen_fill=p_fill, arm_r_deg=-14.0 if 0.28 <= u <= 0.68 else 0.0, arm_r_ext=0.5 if 0.28 <= u <= 0.68 else 0.0)
                telem = rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_POPPY_DAY)
                if 0.28 <= u <= 0.68:
                    sb = telem["subject_bbox"]
                    bsk_world = ((sb[0] + sb[2]) * 0.5 + (-45.0 if sid == "sc_13" else 45.0), (sb[1] + sb[3]) * 0.5 + 30.0)
                    draw_pollen_sprinkle_particles(frame, bsk_world, cx_rev, (u - 0.28) / 0.40, t, n_grains=14)
                draw_seasonal_particles_v7(frame, t, "pollen", 11, 1301 if sid == "sc_13" else 1401)
                frame = apply_cinema_grade_v7(frame, fi, mood="poppy_day")

            elif sid == "sc_15":
                bp_talk = 1.0 if g_talk("Papillon violet", fi) else 0.0
                if u < 0.68:
                    us = u / 0.68
                    frame = render_living_plate(st["trail"], st["trail_dp"], t, pan_x=-14.0 + 28.0 * us, zoom=1.03, wind_amp_px=2.2)
                    draw_soft_clouds(frame, t, clouds_gold)
                    lx, ly, _, _, _, _ = arc_s15.eval(us)
                    bpx = lx + (220.0 if us > 0.4 else 620.0 * (1.0 - us))
                    bpy = ly + 22.0
                    eye_bp = compute_eyeline_gaze_toward_lili((bpx, bpy), (lx, ly))
                    draw_sec_sprite_v8(frame, bfly_pu_c, bfly_pu_t, None, bpx, bpy, 210.0, t, angle_deg=eye_bp["head_nod_deg"] * 0.4, facing=-1.0, flap_hz=4.0, talk_amt=bp_talk, mouth_roi_norm=(0.25, 0.36, 0.75, 0.62))
                    # Keep face visible when speaking!
                    pk = "three_quarter_r" if (us < 0.42 or op_l > 0.05) else "three_quarter_l"
                    pose = make_pose(pk, 275.0, fi, lx, ly, 4.6, 19.0, viseme=vis, eyelid_state="soft_concern" if us < 0.35 else "open", gaze_xy=(0.60 if pk == "three_quarter_r" else -0.60, 0.12), body_tilt=sp_tilt.step(-4.0 if pk == "three_quarter_l" else 3.0, dt))
                    rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_GOLDEN_HOUR)
                else:
                    us = (u - 0.68) / 0.32
                    frame = render_living_plate(st["valley"], st["valley_dp"], t, pan_x=-16.0 + 32.0 * us, zoom=1.03, wind_amp_px=2.4)
                    lx, ly = 640.0, 520.0 + 8.0 * math.sin(t * 2.0)
                    draw_sec_sprite_v8(frame, bfly_or, None, None, 1420.0, 455.0, 155.0, t, facing=-1.0, flap_hz=4.2, bob_amp=16.0)
                    draw_sec_sprite_v8(frame, bfly_pu_c, bfly_pu_t, None, 1170.0, 505.0, 210.0, t, facing=-1.0, flap_hz=4.5, talk_amt=bp_talk, mouth_roi_norm=(0.25, 0.36, 0.75, 0.62))
                    pose = make_pose("three_quarter_r", 280.0, fi, lx, ly, 4.5, 19.0, viseme=vis, eyelid_state="closed_happy", gaze_xy=(0.65, -0.05), body_tilt=sp_tilt.step(2.0, dt))
                    rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_GOLDEN_HOUR)
                draw_seasonal_particles_v7(frame, t, "pollen", 9, 1501)
                frame = apply_cinema_grade_v7(frame, fi, mood="golden_hour")

            elif sid == "sc_16":
                frame = render_living_plate(st["bg"], st["dp"], t, pan_x=-10.0 + 20.0 * ue, zoom=1.03, wind_amp_px=1.6)
                draw_soft_clouds(frame, t, clouds_gold)
                if u < 0.25:
                    pk, lx, ly = "back", 555.0, 640.0
                elif u < 0.72:
                    pk, lx, ly = "three_quarter_r", 565.0, 625.0
                else:
                    pk, lx, ly = "sleep", 605.0, 610.0
                pose = make_pose(pk, 295.0, fi, lx, ly, 2.6, 8.0, viseme=vis if pk == "three_quarter_r" else "closed", eyelid_state="closed_happy" if u > 0.50 else "open", gaze_xy=(0.45, -0.10), body_tilt=sp_tilt.step(2.0 * math.sin(t * 0.8), dt))
                rig.composite_onto(frame, pose, lx, ly, contact_shadow_strength=0.65, env_light=LIGHT_GOLDEN_HOUR)
                add_directional_sun_haze(frame, (0.68, 0.44), (1.0, 0.76, 0.40), 0.085)
                draw_seasonal_particles_v7(frame, t, "fireflies" if u > 0.65 else "pollen", 12, 1601)
                frame = apply_cinema_grade_v7(frame, fi, mood="golden_hour")

            elif sid == "sc_17":
                if u < 0.54:
                    us = u / 0.54
                    frame = render_living_plate(st["poppy"], st["poppy_dp"], t, pan_x=-12.0 + 24.0 * us, zoom=1.03, wind_amp_px=2.8)
                    draw_sec_sprite_v8(frame, st["cocci"], None, None, 1380.0, 742.0, 96.0, t, angle_deg=-5.0)
                    lx = 860.0 + 180.0 * (1.0 - us)
                    ly = 590.0 + 8.0 * math.sin(t * 1.9)
                    # Speak in three_quarter_r, then tender hug_poppy once speaking ends (u > 0.36)
                    pk = "hug_poppy" if (us > 0.68 and op_l <= 0.05) else "three_quarter_r"
                    pose = make_pose(pk, 285.0, fi, lx, ly, 4.2, 17.0, viseme=vis if pk == "three_quarter_r" else "closed", eyelid_state="closed_happy" if pk == "hug_poppy" else "open", body_tilt=sp_tilt.step(3.0, dt), basket_attached=True, pollen_fill=0.75)
                    rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_GOLDEN_HOUR)
                else:
                    us = (u - 0.54) / 0.46
                    frame = render_living_plate(st["rain"], st["rain_dp"], t, pan_x=-14.0 + 28.0 * us, zoom=1.03, wind_amp_px=2.8)
                    lx, ly, _, _, _, _ = arc_s17.eval(us)
                    pk = "profile_r" if us > 0.55 else "three_quarter_r"
                    pose = make_pose(pk, 255.0, fi, lx, ly, 5.0, 20.0, viseme=vis if pk == "three_quarter_r" else "closed", body_tilt=sp_tilt.step(4.0, dt), basket_attached=True, pollen_fill=0.75)
                    rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_GOLDEN_HOUR)
                add_directional_sun_haze(frame, (0.28, 0.20), (1.0, 0.78, 0.54), 0.075)
                draw_seasonal_particles_v7(frame, t, "petals", 10, 1701, wind_vx=28.0)
                frame = apply_cinema_grade_v7(frame, fi, mood="golden_hour")

            elif sid == "sc_18":
                if u < 0.72:
                    frame = render_living_plate(st["night"], st["night_dp"], t, pan_x=-10.0 + 22.0 * u, zoom=1.03, wind_amp_px=1.6)
                    draw_seasonal_particles_v7(frame, t, "stars", 44, 1801)
                    draw_seasonal_particles_v7(frame, t, "fireflies", 14, 1802)
                    if u < 0.25:
                        us = u / 0.25
                        lx, ly, _, _, _, _ = arc_s18_m.eval(us)
                        pk = "three_quarter_r" if op_l > 0.05 else "read_map"
                        pose = make_pose(pk, 270.0, fi, lx, ly, 4.0, 16.0, viseme=vis if pk == "three_quarter_r" else "closed", gaze_xy=(0.45 * math.sin(t * 2.0), 0.25), body_tilt=sp_tilt.step(2.0, dt))
                        rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_NIGHT_MOON)
                    elif u < 0.44:
                        draw_shooting_star_v7(frame, t, 11.0, 2.2, (1480.0, 125.0), (520.0, 330.0))
                        lx, ly = 640.0, 665.0
                        pose = make_pose("back", 275.0, fi, lx, ly, 2.6, 8.0)
                        rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_NIGHT_MOON)
                    else:
                        us = (u - 0.44) / 0.28
                        m1 = smoothstep(0.05, 0.22, us) * (1.0 - smoothstep(0.86, 0.98, us))
                        m2 = smoothstep(0.28, 0.45, us) * (1.0 - smoothstep(0.86, 0.98, us))
                        m3 = smoothstep(0.50, 0.67, us) * (1.0 - smoothstep(0.86, 0.98, us))
                        draw_elegant_medallion(frame, st["med1"], 420.0, 365.0 + 8.0 * math.sin(t * 1.2), 360.0, m1, t)
                        draw_elegant_medallion(frame, st["med2"], 960.0, 310.0 + 8.0 * math.cos(t * 1.1), 375.0, m2, t)
                        draw_elegant_medallion(frame, st["med3"], 1500.0, 365.0 + 8.0 * math.sin(t * 1.3 + 1.0), 360.0, m3, t)
                        lx, ly = 960.0, 745.0
                        pose = make_pose("front", 250.0, fi, lx, ly, 3.5, 14.0, gaze_xy=(0.55 * math.sin(t * 1.3), -0.45), body_tilt=sp_tilt.step(3.0 * math.sin(t), dt))
                        rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_NIGHT_MOON)
                elif u < 0.84:
                    us = (u - 0.72) / 0.12
                    frame = render_living_plate(st["still"], np.full((H, W), 0.35, dtype=np.float32), t, pan_x=-8.0 + 16.0 * us, zoom=1.02 + 0.03 * us, wind_amp_px=0.0)
                    draw_seasonal_particles_v7(frame, t, "fireflies", 16, 1803)
                else:
                    us = (u - 0.84) / 0.16
                    frame = render_living_plate(st["night"], st["night_dp"], t, pan_x=10.0 + 28.0 * us, zoom=1.04, wind_amp_px=1.6)
                    draw_seasonal_particles_v7(frame, t, "stars", 46, 1804)
                    lx, ly, _, _, _, _ = arc_s18_l.eval(us)
                    lf: LanternLightField = st["lantern_field"]
                    flick = lf.evaluate_flicker(t)
                    lf.apply_ground_light_pool(frame, lx + 68.0, ly + 48.0, t, ground_y=840.0)
                    env_l = lf.make_lili_env_light(t, base_env=LIGHT_NIGHT_LANTERN)
                    pose = make_pose("hold_lantern", 290.0, fi, lx, ly, 4.2, 17.0, body_tilt=sp_tilt.step(-4.0, dt), lantern_attached=True, lantern_flicker=flick)
                    rig.composite_onto(frame, pose, lx, ly, env_light=env_l)
                    draw_seasonal_particles_v7(frame, t, "fireflies", 16, 1805)
                frame = apply_cinema_grade_v7(frame, fi, mood="night")

            elif sid == "sc_19":
                if u < 0.22:
                    us = u / 0.22
                    frame = render_living_plate(st["spring"], st["dp"], t, pan_x=-18.0 + 36.0 * us, zoom=1.03, wind_amp_px=2.6)
                    lx, ly, _, _, _, _ = arc_s19_sp.eval(us)
                    pose = make_pose("three_quarter_r", 270.0, fi, lx, ly, 5.0, 20.0, use_winter_bonnet=False)
                    rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_MORNING_HILLS)
                    draw_seasonal_particles_v7(frame, t, "sakura", 22, 1901)
                    frame = apply_cinema_grade_v7(frame, fi, mood="morning_hills")
                elif u < 0.44:
                    us = (u - 0.22) / 0.22
                    frame = render_living_plate(st["summer"], st["dp"], t, pan_x=-16.0 + 32.0 * us, zoom=1.03, wind_amp_px=2.2)
                    alpha_over_rgba(frame, st["icecream"], 520.0, 680.0, 240.0, angle_deg=-4.0)
                    lx, ly = 860.0 + 85.0 * us, 545.0 + 8.0 * math.sin(t * 2.2)
                    pose = make_pose("three_quarter_l", 275.0, fi, lx, ly, 4.6, 19.0, use_winter_bonnet=False)
                    rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_POPPY_DAY)
                    draw_seasonal_particles_v7(frame, t, "pollen", 10, 1902)
                    frame = apply_cinema_grade_v7(frame, fi, mood="poppy_day")
                elif u < 0.66:
                    us = (u - 0.44) / 0.22
                    frame = render_living_plate(st["autumn"], st["dp"], t, pan_x=-16.0 + 32.0 * us, zoom=1.03, wind_amp_px=2.4)
                    alpha_over_rgba(frame, st["mushrooms"], 1365.0, 745.0, 340.0)
                    lx, ly = 640.0 + 115.0 * us, 525.0 + 8.0 * math.sin(t * 2.0)
                    draw_sec_sprite_v8(frame, st["ecu_c"], None, st["ecu_b"], 1125.0, 695.0, 310.0, t, bob_amp=4.0, blink_amt=1.0 if ((fi % 149) in (30, 31, 32, 33)) else 0.0, shadow_rx=95.0)
                    pose = make_pose("three_quarter_r", 275.0, fi, lx, ly, 4.4, 18.0, use_winter_bonnet=False)
                    rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_AUTUMN)
                    draw_seasonal_particles_v7(frame, t, "autumn", 18, 1903, wind_vx=38.0)
                    frame = apply_cinema_grade_v7(frame, fi, mood="autumn")
                elif u < 0.86:
                    # winter_bonnet STRICTLY ONLY on snow shot!
                    us = (u - 0.66) / 0.20
                    frame = render_living_plate(st["winter"], st["dp"], t, pan_x=-12.0 + 24.0 * us, zoom=1.03, wind_amp_px=0.8)
                    lx, ly = 1075.0 - 115.0 * us, 545.0 + 9.0 * math.sin(t * 2.0)
                    pose = make_pose("winter_bonnet", 290.0, fi, lx, ly, 4.2, 17.0, use_winter_bonnet=True)
                    rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_WINTER)
                    draw_seasonal_particles_v7(frame, t, "snow", 32, 1904, wind_vx=18.0)
                    frame = apply_cinema_grade_v7(frame, fi, mood="winter")
                else:
                    # Straw hat + pink flower restored on dusk poppy "Bzzz..."!
                    us = (u - 0.86) / 0.14
                    frame = render_living_plate(st["poppy"], st["dp"], t, pan_x=-10.0 + 20.0 * us, zoom=1.04, wind_amp_px=2.8)
                    lx, ly = 880.0 + 250.0 * us, 485.0 + 8.0 * math.sin(t * 2.1)
                    pose = make_pose("three_quarter_r", 275.0, fi, lx, ly, 4.8, 20.0, viseme=vis, eyelid_state="closed_happy" if op_l > 0.1 else "open", use_winter_bonnet=False)
                    rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_GOLDEN_HOUR)
                    add_directional_sun_haze(frame, (0.25, 0.20), (1.0, 0.82, 0.56), 0.065)
                    draw_seasonal_particles_v7(frame, t, "pollen", 10, 1905)
                    frame = apply_cinema_grade_v7(frame, fi, mood="golden_hour")

            elif sid == "sc_20":
                frame = render_living_plate(st["bg"], st["dp"], t, pan_x=-12.0 + 24.0 * ue, zoom=1.03, wind_amp_px=2.2)
                draw_soft_clouds(frame, t, clouds_gold)
                draw_sec_sprite_v8(frame, bfly_or, None, None, 370.0 + 60.0 * math.sin(t * 0.8), 525.0, 132.0, t, flap_hz=3.8, bob_amp=18.0)
                draw_sec_sprite_v8(frame, bfly_pu_c, None, None, 1530.0 + 55.0 * math.cos(t * 0.7), 515.0, 152.0, t, facing=-1.0, flap_hz=4.0, bob_amp=18.0)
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
                    pose = make_pose(pk, 250.0, fi, hx, hy, 4.8, 19.0, body_tilt=sp_tilt.step(4.0, dt), basket_attached=True, pollen_fill=0.70)
                    rig.composite_onto(frame, pose, hx, hy, env_light=LIGHT_GOLDEN_HOUR)
                else:
                    us = (u - 0.44) / 0.56
                    fade_h = 1.0 - 0.55 * us
                    for px, py in heart_pts:
                        ix, iy = int(px), int(py)
                        if 6 <= ix < W - 6 and 6 <= iy < H - 6:
                            yy_p, xx_p = np.mgrid[iy - 6:iy + 7, ix - 6:ix + 7].astype(np.float32)
                            g = np.exp(-(((xx_p - px) ** 2 + (yy_p - py) ** 2) / 14.0)) * 0.48 * fade_h
                            frame[iy - 6:iy + 7, ix - 6:ix + 7] = np.clip(frame[iy - 6:iy + 7, ix - 6:ix + 7] + g[:, :, None] * np.array([1.0, 0.89, 0.44], dtype=np.float32), 0.0, 1.0)
                    pk = "front" if (us < 0.72 and op_l <= 0.05) else "three_quarter_r"
                    lx, ly = 960.0, 550.0 + 8.0 * math.sin(t * 1.9)
                    pose = make_pose(pk, 305.0, fi, lx, ly, 4.2, 17.0, viseme=vis if pk == "three_quarter_r" else "smile", eyelid_state="closed_happy" if us > 0.85 else "open", basket_attached=True, pollen_fill=0.70)
                    rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_GOLDEN_HOUR)
                add_directional_sun_haze(frame, (0.50, 0.24), (1.0, 0.89, 0.58), 0.065)
                draw_seasonal_particles_v7(frame, t, "pollen", 11, 2001)
                frame = apply_cinema_grade_v7(frame, fi, mood="golden_hour")

            elif sid == "credits_final":
                frame = render_living_plate(st["night"], st["night_dp"], t, pan_x=-8.0 + 16.0 * ue, zoom=1.02, wind_amp_px=1.2)
                draw_seasonal_particles_v7(frame, t, "stars", 52, 2101)
                draw_seasonal_particles_v7(frame, t, "fireflies", 14, 2102)
                draw_shooting_star_v7(frame, t, 8.5, 2.2, (1520.0, 120.0), (760.0, 360.0))

                scrim_x = np.clip(1.0 - (np.arange(W, dtype=np.float32) - 940.0) / 420.0, 0.0, 1.0)[None, :, None]
                frame *= (1.0 - 0.54 * scrim_x * smoothstep(0.0, 1.2, t))

                # Nocturnal moonlit canonical BD p.15 Lili harmonized cleanly on the right
                p15 = st["p15_lili"].copy()
                p15[:, :, :3] = np.clip(p15[:, :, :3] * np.array([0.82, 0.86, 0.98], dtype=np.float32), 0.0, 1.0)
                alpha_over_rgba(frame, p15, 1520.0, 560.0 + 11.0 * math.sin(t * 1.25), 500.0, angle_deg=1.8 * math.sin(t * 0.85))

                credits_lines = [
                    ("L'ABEILLE VOYAGEUSE", True, 44, (255, 234, 174)),
                    ("Un voyage au cœur des fleurs", False, 25, (236, 230, 216)),
                    ("", False, 20, (255, 255, 255)),
                    ("... Texte intégral et inédit ...", False, 26, (240, 236, 226)),
                    ("Illustrations de Jérémy V.", True, 32, (255, 242, 204)),
                    ("Couverture de P. SWILLE.V", False, 26, (240, 236, 226)),
                    ("IA", False, 24, (220, 220, 215)),
                    ("", False, 20, (255, 255, 255)),
                    ("Anjou Édition Pour Les Nuls", True, 30, (255, 218, 154)),
                    ("http://anjou-edition-pour-les-nuls.ags49.fr", False, 22, (220, 226, 238)),
                    ("Dépôt légal du : 6 juillet 2020", False, 24, (232, 232, 228)),
                    ("à : 92 INPI - Courbevoie - France", False, 24, (232, 232, 228)),
                    ("(Publication destinée à la jeunesse).", False, 22, (218, 222, 228)),
                    ("", False, 22, (255, 255, 255)),
                    ("— ÉDITION CINÉMA D'ANIMATION 2D V8 —", True, 28, (255, 224, 158)),
                    ("Rig 13+ parties, physique & éclairage : Studio Local V8", False, 23, (230, 234, 242)),
                    ("Voix françaises : Qwen3-TTS 1.7B VoiceDesign & ChatterBox 23L", False, 23, (230, 234, 242)),
                    ("Musique originale : Ouverture Sol Majeur & Final Fa Majeur", False, 23, (230, 234, 242)),
                    ("", False, 22, (255, 255, 255)),
                    ("Merci pour votre voyage avec Lili !", True, 32, (255, 236, 174)),
                ]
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
        if hard_cuts:
            smooth_internal_cuts_in_mp4(out_mp4, hard_cuts, half_win=5)
            pr = ffprobe_summary(out_mp4)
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
                proc.kill()
        if tmp_mp4.exists():
            try:
                tmp_mp4.unlink()
            except OSError:
                pass

    tel = {
        "scene_id": sid,
        "n_frames": nf,
        "duration_s": round(dur_s, 4),
        "av_diff_s": pr["av_diff_s"],
        "hard_cuts": [],
        "smoothed_cuts": hard_cuts,
        "fade_windows": fade_windows,
        "intentional_holds": [],
        "subtitles_burned_in": False,
        "has_dialogue": aud["has_dialogue"],
        "lip_sync_lag_frames": aud["lip_sync_lag_frames"],
        "viseme_active_coverage": aud["viseme_active_coverage"],
        "silent_mouth_closed_ratio": aud["silent_mouth_closed_ratio"],
        "blink_times_s": m_blink["blink_centers_s"],
        "blink_interval_std_s": m_blink["blink_interval_std_s"],
    }
    atomic_write_json(tel_path, tel)
    st.clear()
    gc.collect()
    print(f"  [V8 RENDERED] {sid}.mp4 ({nf}f = {dur_s:.2f}s, {out_mp4.stat().st_size / 1e6:.1f} MB)", flush=True)
    return tel


def _worker(args: tuple[dict[str, Any], float]) -> tuple[str, dict[str, Any]]:
    cv2.setNumThreads(2)
    sched, bgm_cur = args
    tel = render_one_scene(sched, bgm_cur)
    return sched["scene_id"], tel


# ---------------------------------------------------------------------------
# Master Assembly: 21 Chapters + 2-Pass EBU R128 + CRF 16 & CRF 21 Partage
# ---------------------------------------------------------------------------

def assemble_masters_v8(schedules: list[dict[str, Any]]) -> None:
    print("=== ASSEMBLING FULL FILM V8 MASTERS (21 SCENES + CHAPTERS + 2-PASS EBU R128) ===", flush=True)
    MASTERS_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)

    concat_lines = []
    ffmeta = [
        ";FFMETADATA1",
        "title=L'Abeille Voyageuse - Édition Cinéma d'Animation 2D V8",
        "artist=Anjou Edition / Studio Local V8",
    ]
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

    concat_txt = TMP_DIR / "concat_v8.txt"
    meta_txt = TMP_DIR / "ffmetadata_v8.txt"
    concat_txt.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")
    meta_txt.write_text("\n".join(ffmeta) + "\n", encoding="utf-8")

    # Extract concatenated audio WAV -> 2-pass EBU R128 master loudnorm (-16.0 LUFS, TP <= -1.0 dBTP)
    raw_concat_wav = TMP_DIR / "master_v8_concat_raw.wav"
    master_wav = SCENES_DIR / "master_audio_v8_48k.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_txt),
         "-vn", "-ar", str(SR_48K), "-ac", "2", "-c:a", "pcm_s16le", str(raw_concat_wav)],
        check=True,
    )
    total_dur_s = f_cur / float(FPS)
    # Pad raw_concat_wav to exact total_dur_s before two-pass EBU R128 loudnorm so audio never falls short!
    raw_arr, _ = read_audio_f32(raw_concat_wav, SR_48K)
    raw_padded = pad_or_trim(raw_arr, f_cur * SAMPLES_PER_FRAME)
    write_wav_pcm16(raw_concat_wav, raw_padded, SR_48K)
    loud_info = master_loudnorm_two_pass(
        raw_concat_wav, master_wav, target_i=-16.0, target_tp=-1.5, exact_duration_s=total_dur_s
    )
    if raw_concat_wav.exists():
        raw_concat_wav.unlink()
    # Ensure exact sample count on master_wav
    m_arr, _ = read_audio_f32(master_wav, SR_48K)
    if m_arr.shape[0] != f_cur * SAMPLES_PER_FRAME:
        write_wav_pcm16(master_wav, pad_or_trim(m_arr, f_cur * SAMPLES_PER_FRAME), SR_48K)
    print(f"  [AUDIO MASTER] {master_wav.name} | {loud_info['input_stats'].get('output_i')} LUFS | TP={loud_info['input_stats'].get('output_tp')} dBTP", flush=True)

    # 1. Master V8 (exact f_cur CFR CRF 16 with mastered 48kHz AAC fra + 21 chapters, zero PTS drift)
    tmp_master = MASTER_V8_MP4.with_suffix(".tmp.mp4")
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-i", str(master_wav),
        "-i", str(meta_txt),
        "-map", "0:v:0", "-map", "1:a:0",
        "-map_metadata", "2", "-map_chapters", "2",
        "-vf", f"setpts=N/{FPS}/TB,trim=end_frame={f_cur}",
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-af", f"apad=pad_len=1024,atrim=0:{total_dur_s:.6f}",
        "-c:a", "aac", "-b:a", "256k", "-ar", str(SR_48K), "-ac", "2",
        "-metadata:s:a:0", "language=fra",
        "-movflags", "+faststart",
        str(tmp_master),
    ], check=True)
    os.replace(tmp_master, MASTER_V8_MP4)
    print(f"  [MASTER V8] {MASTER_V8_MP4.name} ({f_cur}f = {total_dur_s:.2f}s, {MASTER_V8_MP4.stat().st_size / 1e6:.1f} MB)", flush=True)

    # 2. Share Master V8 Partage (CRF 21 + copied mastered audio + 21 chapters)
    tmp_share = MASTER_V8_SHARE_MP4.with_suffix(".tmp.mp4")
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(MASTER_V8_MP4),
        "-map", "0:v:0", "-map", "0:a:0",
        "-map_metadata", "0", "-map_chapters", "0",
        "-vf", f"setpts=N/{FPS}/TB,trim=end_frame={f_cur}",
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "21", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "copy",
        "-metadata:s:a:0", "language=fra",
        "-movflags", "+faststart",
        str(tmp_share),
    ], check=True)
    os.replace(tmp_share, MASTER_V8_SHARE_MP4)
    print(f"  [SHARE V8]  {MASTER_V8_SHARE_MP4.name} ({MASTER_V8_SHARE_MP4.stat().st_size / 1e6:.1f} MB)", flush=True)


# ---------------------------------------------------------------------------
# Entrypoint with Atomic Resume-on-Interrupt Checkpointing
# ---------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description="Full 21-scene V8 Cinema 2D renderer")
    parser.add_argument("--workers", type=int, default=None, help="Bounded CPU workers (<= 5)")
    parser.add_argument("--force", action="store_true", help="Ignore checkpoint and re-render")
    parser.add_argument("--only", type=str, default="", help="Comma-separated scene_ids")
    parser.add_argument("--assemble-only", action="store_true")
    args = parser.parse_args()

    workers = get_bounded_workers(args.workers)
    schedules = compute_schedules()
    only_set = {x.strip() for x in args.only.split(",") if x.strip()}

    CKPT_PATH.parent.mkdir(parents=True, exist_ok=True)
    ckpt = json.loads(CKPT_PATH.read_text(encoding="utf-8")) if CKPT_PATH.exists() else {"schema_version": "v8_film.1", "scenes": {}}
    sc_ckpt: dict[str, Any] = ckpt.setdefault("scenes", {})

    if not args.assemble_only:
        tasks: list[tuple[dict[str, Any], float]] = []
        bgm_cur = 0.0
        for sc in schedules:
            sid = sc["scene_id"]
            cur_b = bgm_cur
            if sid not in ("sc_01", "sc_05", "sc_06", "sc_20", "credits_final"):
                bgm_cur += sc["duration_s"]
            if only_set and sid not in only_set:
                continue

            sp = SCENES_DIR / f"{sid}.mp4"
            tel_p = SCENES_DIR / f"{sid}_telemetry.json"
            in_hash = compute_scene_input_hash(sc)
            prev = sc_ckpt.get(sid, {})
            if (
                not args.force
                and prev.get("status") == "validated_v8"
                and prev.get("qa_passed") is True
                and prev.get("input_hash") == in_hash
                and tel_p.exists()
            ):
                ok_probe, _ = quick_ffprobe_ok(sp, sc["n_frames"])
                if ok_probe:
                    print(f"  [RESUME SKIP] {sid}.mp4 validated (hash & ffprobe match)", flush=True)
                    continue

            tasks.append((sc, cur_b))

        if tasks:
            # Separate handoffs (fast ffmpeg/single-process) from parallel CPU renders
            tasks.sort(key=lambda x: x[0]["n_frames"], reverse=True)
            n_w = max(1, min(workers, len(tasks)))
            print(f"=== RENDERING {len(tasks)} SCENES V8 WITH {n_w} BOUNDED WORKERS (<= 5) ===", flush=True)
            ctx = multiprocessing.get_context("spawn")
            with concurrent.futures.ProcessPoolExecutor(max_workers=n_w, mp_context=ctx) as ex:
                futs = {ex.submit(_worker, item): item[0] for item in tasks}
                for fut in concurrent.futures.as_completed(futs):
                    sc_meta = futs[fut]
                    done_id, tel = fut.result()
                    sp = SCENES_DIR / f"{done_id}.mp4"
                    ok_probe, pr = quick_ffprobe_ok(sp, int(tel["n_frames"]))
                    sc_ckpt[done_id] = {
                        "status": "validated_v8" if ok_probe else "failed",
                        "input_hash": compute_scene_input_hash(sc_meta),
                        "qa_passed": bool(ok_probe),
                        "n_frames": int(tel["n_frames"]),
                        "av_diff_s": pr["av_diff_s"] if pr else tel.get("av_diff_s", 0.0),
                        "mp4_path": str(sp),
                        "has_dialogue": bool(tel.get("has_dialogue", False)),
                        "lip_sync_lag_frames": int(tel.get("lip_sync_lag_frames", 0)),
                        "viseme_active_coverage": float(tel.get("viseme_active_coverage", 1.0)),
                        "silent_mouth_closed_ratio": float(tel.get("silent_mouth_closed_ratio", 1.0)),
                        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    }
                    atomic_write_json(CKPT_PATH, ckpt)
                    gc.collect()

    missing = [s["scene_id"] for s in schedules if not (SCENES_DIR / f"{s['scene_id']}.mp4").exists()]
    if missing:
        print(f"Skipping master assembly; missing scenes: {missing}", flush=True)
        return 0
    assemble_masters_v8(schedules)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
