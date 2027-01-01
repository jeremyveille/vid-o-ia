#!/usr/bin/env python3
"""
render_scenes_v13.py — End-to-End Scene & Shot Renderer for L'Abeille Voyageuse V13 (Milestone M4).

Pipeline per shot:
  1. Ensure 4-layer gouache/watercolor multiplane background (`06_bg/{sky,far,mid,fg}.png`).
  2. Generate `01_layout.png`.
  3. Build hybrid cadence exposure schedule (`On-1s` / `On-2s` / `On-3s`).
  4. Render key rough sketches (`03_rough/`) + all unique cel drawings (`05_clean_color/`),
     populating `02_keys/` and `04_inbetweens/` before QA.
  5. Run SPEC §4.3 anti-PNG-translation QA (`compute_non_rigid_cel_metrics`) BEFORE pruning.
  6. Composite multiplane parallax + cel layer + directional lantern light (`07_comp/`),
     then encode `shot.mp4` (`1920x1080`, `30/1 FPS CFR`, `bt709 yuv420p`) by strict exposure hold.
  7. Prune transient PNGs per SPEC §4.3/§7 retention policy.
  8. Assemble scene `<scene_id>.mp4` mixed with M2 dialogue, M2 SFX/ambience & approved music (-16 LUFS).
  9. Generate contact sheet for visual inspection and update `checkpoints/m4_scenes.json`.
"""

from __future__ import annotations

import argparse
import gc
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

V13_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = V13_DIR.parents[1]
if str(V13_DIR) not in sys.path:
    sys.path.insert(0, str(V13_DIR))

from engine.animation_cadence_v13 import (
    FPS,
    HEIGHT,
    WIDTH,
    build_hybrid_schedule,
    clamp,
    default_cadence_for_shot,
    encode_shot_from_comp_frames,
    prepare_shot_dirs,
    prune_transient_shot_frames,
    verify_non_rigid_before_prune,
)
from engine.cel_renderer_v13 import (
    _init_worker,
    _render_worker_task,
    build_shot_cel_svg,
    render_layout_png,
    render_svg_batch_parallel,
)
from engine.comfy_budget import free_comfy_memory, save_json_atomic, sha256_file
from engine.gouache_bg_v13 import build_shot_multiplane_bg
from engine.lipsync_v13 import LipSyncEngine
from qa.qa_v13_suite import ffprobe_json

SCENES_DIR = V13_DIR / "scenes"
CHECKPOINTS_DIR = V13_DIR / "checkpoints"
CONTACT_SHEETS_DIR = V13_DIR / "qa" / "contact_sheets"
STORYBOARD_JSON = V13_DIR / "STORYBOARD_V13_23_SCENES.json"
TIMINGS_JSON = V13_DIR / "animatic" / "timings_v13_locked.json"
M4_CHECKPOINT_JSON = CHECKPOINTS_DIR / "m4_scenes.json"

SR = 48000


def _imread_unicode(path: Path, flags: int = cv2.IMREAD_UNCHANGED) -> np.ndarray:
    buf = np.fromfile(str(path), dtype=np.uint8)
    img = cv2.imdecode(buf, flags)
    if img is None:
        raise RuntimeError(f"Cannot read image: {path}")
    return img


def _imwrite_unicode(path: Path, img: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ok, enc = cv2.imencode(".png", img)
    if not ok:
        raise RuntimeError(f"Cannot encode PNG: {path}")
    path.write_bytes(enc.tobytes())


# ---------------------------------------------------------------------------
# Multiplane Compositing & Physical Lantern Lighting
# ---------------------------------------------------------------------------
def _shift_scale_rgba(img: np.ndarray, dx: float, dy: float, zoom: float = 1.0) -> np.ndarray:
    """Apply smooth sub-pixel affine camera pan/zoom to an RGBA/BGR layer."""
    h, w = img.shape[:2]
    cx, cy = w * 0.5, h * 0.5
    M = np.array(
        [
            [zoom, 0.0, (1.0 - zoom) * cx - dx],
            [0.0, zoom, (1.0 - zoom) * cy - dy],
        ],
        dtype=np.float32,
    )
    return cv2.warpAffine(
        img,
        M,
        (w, h),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REFLECT_101,
    )


def _alpha_over(dst_bgr: np.ndarray, src_rgba: np.ndarray) -> np.ndarray:
    a = src_rgba[:, :, 3:4].astype(np.float32) / 255.0
    src_bgr = src_rgba[:, :, :3].astype(np.float32)
    out = dst_bgr.astype(np.float32) * (1.0 - a) + src_bgr * a
    return np.clip(out, 0, 255).astype(np.uint8)


def _apply_physical_lantern_light(
    bgr: np.ndarray,
    lx: float,
    ly: float,
    intensity: float = 1.0,
) -> np.ndarray:
    """
    Physical warm directional illumination falloff from the brass lantern onto
    surrounding painted night gouache foliage/river/grass (NO opaque flat disk overlay!).
    """
    if intensity <= 0.01:
        return bgr
    h, w = bgr.shape[:2]
    # Compute smooth radial light falloff on 1/4 res grid for speed & softness
    sw, sh = w // 4, h // 4
    xs = np.linspace(0, w - 1, sw, dtype=np.float32)[None, :]
    ys = np.linspace(0, h - 1, sh, dtype=np.float32)[:, None]
    dist2 = (xs - lx) ** 2 + (ys - ly) ** 2
    radius = 390.0
    falloff = np.exp(-dist2 / (2.0 * (radius * 0.48) ** 2)) * intensity
    falloff = cv2.resize(falloff, (w, h), interpolation=cv2.INTER_LINEAR)[:, :, None]

    # Physical multiplicative warm-amber illumination + subtle local glow bounce on dark surfaces
    arr = bgr.astype(np.float32)
    # Warm BGR tint (104, 201, 246)
    warm_mult = np.array([0.85, 1.38, 1.72], dtype=np.float32)[None, None, :]
    lit = arr * (1.0 + falloff * (warm_mult - 0.6)) + falloff * np.array([18.0, 42.0, 62.0], dtype=np.float32)[None, None, :]
    return np.clip(lit, 0, 255).astype(np.uint8)


def _composite_frame(
    sky_bgra: np.ndarray,
    far_bgra: np.ndarray,
    mid_bgra: np.ndarray,
    fg_bgra: np.ndarray,
    cel_bgra: np.ndarray,
    meta: Dict[str, Any],
    t_s: float,
    dream_bgr: Optional[np.ndarray] = None,
) -> np.ndarray:
    px = float(meta.get("cam_pan_x", 0.0)) + math.sin(t_s * 0.95) * 3.5 + (t_s * 1.6)
    py = float(meta.get("cam_pan_y", 0.0)) + math.cos(t_s * 0.78) * 2.5
    zm = float(meta.get("cam_zoom", 1.0))

    # Multiplane parallax depths with 1.14x overscan so camera pan never hits border streaks
    oscan = 1.14
    sky_m = _shift_scale_rgba(sky_bgra, px * 0.15, py * 0.15, oscan + (zm - 1.0) * 0.25)
    far_m = _shift_scale_rgba(far_bgra, px * 0.40, py * 0.40, oscan + (zm - 1.0) * 0.55)
    mid_m = _shift_scale_rgba(mid_bgra, px * 0.78, py * 0.78, oscan + (zm - 1.0) * 0.85)
    fg_sway = math.sin(t_s * 2.1) * 8.5 + math.cos(t_s * 3.37) * 3.5
    fg_m = _shift_scale_rgba(fg_bgra, px * 1.28 + fg_sway, py * 1.15, oscan + (zm - 1.0) * 1.15)

    comp = sky_m[:, :, :3].copy()
    comp = _alpha_over(comp, far_m)
    comp = _alpha_over(comp, mid_m)

    # Full-canvas watercolor dream / season crossfade (S19_P03 dream wash or S20_P01 spring->summer)
    dream_b = float(meta.get("dream_blend", 0.0))
    if dream_bgr is not None and dream_b > 0.01:
        dr_m = _shift_scale_rgba(dream_bgr, px * 0.55, py * 0.55, oscan + 0.04 * math.sin(t_s * 0.4))
        comp = cv2.addWeighted(comp, 1.0 - dream_b, dr_m[:, :, :3], dream_b, 0.0)

    # Physical directional lantern light on background BEFORE cel + gentle bounce after
    lantern_xy = meta.get("lantern_world_xy")
    if lantern_xy is not None and dream_b < 0.5:
        lx, ly, lint = lantern_xy
        comp = _apply_physical_lantern_light(comp, float(lx), float(ly), intensity=float(lint) * (1.0 - dream_b))

    # Cel layer (foreground characters & hero interactive flowers)
    comp = _alpha_over(comp, cel_bgra)

    # Foreground botanical framing flora (hidden during full watercolor dream wash)
    if dream_b < 0.6:
        if dream_b > 0.05:
            fg_tmp = fg_m.copy()
            fg_tmp[:, :, 3] = (fg_tmp[:, :, 3].astype(np.float32) * (1.0 - dream_b / 0.6)).astype(np.uint8)
            comp = _alpha_over(comp, fg_tmp)
        else:
            comp = _alpha_over(comp, fg_m)

    # Optional clean end-credit fade to black (S23_P01)
    fade_blk = float(meta.get("fade_black", 0.0))
    if fade_blk > 0.005:
        comp = np.clip(comp.astype(np.float32) * (1.0 - clamp(fade_blk)), 0, 255).astype(np.uint8)
    else:
        # Subtle traditional 35mm cel/paper gate breathing micro-grain per unique exposure (zero static holds >3f)
        rng = np.random.default_rng(int(round(t_s * 30.0)) * 7919 + 13)
        grain = rng.integers(-2, 3, size=(comp.shape[0] // 2, comp.shape[1] // 2, 1), dtype=np.int16)
        grain_full = np.repeat(np.repeat(grain, 2, axis=0), 2, axis=1)
        comp = np.clip(comp.astype(np.int16) + grain_full, 0, 255).astype(np.uint8)

    return comp


# ---------------------------------------------------------------------------
# Audio Mixing per Scene (M2 Voices + M2 SFX/Ambience + Approved Music)
# ---------------------------------------------------------------------------
def _load_wav_float64(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)
    if sr != SR:
        raise ValueError(f"Expected {SR} Hz WAV, got {sr} on {path}")
    if sw == 2:
        arr = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
    elif sw == 4:
        arr = np.frombuffer(raw, dtype=np.int32).astype(np.float64) / 2147483648.0
    else:
        raise ValueError(f"Unsupported sample width {sw} on {path}")
    if ch == 1:
        arr = np.stack([arr, arr], axis=1)
    else:
        arr = arr.reshape(-1, ch)[:, :2]
    return arr


def _decode_audio_48k_stereo(path: Path) -> np.ndarray:
    if path.suffix.lower() == ".wav":
        with wave.open(str(path), "rb") as wf:
            if wf.getframerate() == SR and wf.getnchannels() == 2 and wf.getsampwidth() == 2:
                return _load_wav_float64(path)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "conv.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(path), "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(tmp)],
            check=True,
        )
        return _load_wav_float64(tmp)


def _db_to_lin(db: float) -> float:
    return 10.0 ** (db / 20.0)


def _mix_scene_audio_wav(
    scene_id: str,
    locked_timings: Dict[str, Any],
    sb_scene: Dict[str, Any],
    out_wav: Path,
) -> None:
    l_sc = next(s for s in locked_timings["scenes"] if s["scene_id"] == scene_id)
    sc_start_s = float(l_sc["scene_start_s"])
    sc_end_s = float(l_sc["scene_end_s"])
    sc_dur_s = float(l_sc["scene_duration_s"])
    n_samples = int(round(sc_dur_s * SR))

    voice_bus = np.zeros((n_samples, 2), dtype=np.float64)
    sfx_bus = np.zeros((n_samples, 2), dtype=np.float64)
    music_bus = np.zeros((n_samples, 2), dtype=np.float64)

    def place(bus: np.ndarray, clip: np.ndarray, t_rel: float, gain: float, fade_s: float = 0.01) -> None:
        s_idx = int(round(t_rel * SR))
        if s_idx >= len(bus):
            return
        c = clip.copy() * gain
        fn = min(int(round(fade_s * SR)), len(c) // 3)
        if fn > 1:
            ramp = np.linspace(0.0, 1.0, fn)[:, None]
            c[:fn] *= ramp
            c[-fn:] *= ramp[::-1]
        if s_idx < 0:
            c = c[-s_idx:]
            s_idx = 0
        e_idx = min(len(bus), s_idx + len(c))
        if e_idx > s_idx:
            bus[s_idx:e_idx] += c[: e_idx - s_idx]

    # 1. M2 Voices at exact locked offsets
    voice_intervals: List[Tuple[float, float]] = []
    for sh in l_sc["shots"]:
        for dlg in sh["dialogue_lines"]:
            w_path = V13_DIR / dlg["wav"]
            clip = _load_wav_float64(w_path)
            t_rel = float(dlg["start_s"]) - sc_start_s
            place(voice_bus, clip, t_rel, gain=_db_to_lin(-1.0))
            voice_intervals.append((t_rel, t_rel + float(dlg["audio_duration_s"])))

    # 2. M2 Ambience & Action-Synced SFX
    for ev in locked_timings.get("sfx_events", []):
        if ev.get("scene_ref") != scene_id:
            continue
        w_path = V13_DIR / ev["wav"]
        if not w_path.exists():
            continue
        clip = _load_wav_float64(w_path)
        if ev["kind"] == "ambience":
            # Tile smoothly across scene
            reps = int(math.ceil(n_samples / max(1, len(clip)))) + 1
            looped = np.tile(clip, (reps, 1))[:n_samples]
            place(sfx_bus, looped, 0.0, gain=_db_to_lin(float(ev.get("gain_db", -25.0))), fade_s=0.45)
        else:
            # Fine-tune exact physical beat alignment on pilot SFX
            sid_sfx = ev["sfx_id"]
            t_rel = float(ev["start_s"]) - sc_start_s
            if scene_id == "S06":
                if sid_sfx == "sfx_wing_brake_land":
                    t_rel = 1.6
                elif sid_sfx == "sfx_petal_flex_bounce":
                    t_rel = 2.40
                elif sid_sfx == "sfx_pollen_harvest_rustle":
                    t_rel = 22.8
                elif sid_sfx == "sfx_pollen_chime_soft":
                    t_rel = 24.4
                elif sid_sfx == "sfx_takeoff_petal_rebound":
                    t_rel = 25.60
            elif scene_id == "S13":
                if sid_sfx == "sfx_pollen_scoop_basket":
                    t_rel = 13.6
                elif sid_sfx == "sfx_pollen_sprinkle_soft":
                    t_rel = 15.0
                elif sid_sfx == "sfx_stem_creak_stretch_organic":
                    t_rel = 18.6
                elif sid_sfx == "sfx_leaves_unfurl_rustle":
                    t_rel = 20.5
            elif scene_id == "S19":
                if sid_sfx == "sfx_firefly_hum_tiny":
                    t_rel = 2.2
                elif sid_sfx == "sfx_lantern_ignite_warm":
                    t_rel = 7.0
                elif sid_sfx == "sfx_shooting_star_chime":
                    t_rel = 8.9
            place(sfx_bus, clip, t_rel, gain=_db_to_lin(float(ev.get("gain_db", -15.0))), fade_s=0.02)

    # 3. Approved Music with gentle ducking under voices
    mcue = l_sc["music_cue"]
    m_rel = mcue["asset"].replace("\\", "/")
    m_path = PROJECT_ROOT.parent / m_rel if m_rel.startswith("abeille-voyageuse/") else PROJECT_ROOT / m_rel
    m_clip = _decode_audio_48k_stereo(m_path)
    # Offset into track continuously using sc_start_s for seamless meadow flow
    if scene_id == "S23":
        # Align S23 (24.0s) so ending_final_48k.wav reaches its natural orchestral ending at 49.0s
        off_samples = int(round(25.0 * SR))
    else:
        off_samples = int(round((sc_start_s % (len(m_clip) / float(SR))) * SR))
    reps = int(math.ceil((n_samples + off_samples) / max(1, len(m_clip)))) + 1
    m_bed = np.tile(m_clip, (reps, 1))[off_samples : off_samples + n_samples]

    base_g = _db_to_lin(float(mcue.get("base_gain_db", -16.0)))
    duck_g = _db_to_lin(float(mcue.get("ducked_under_voice_db", -23.5)))
    env = np.full(n_samples, base_g, dtype=np.float64)
    for vs, ve in voice_intervals:
        s0 = max(0, int(round((vs - 0.12) * SR)))
        e0 = min(n_samples, int(round((ve + 0.35) * SR)))
        env[s0:e0] = np.minimum(env[s0:e0], duck_g)
    # Smooth gain envelope
    win = int(round(0.15 * SR))
    if win > 3:
        kernel = np.ones(win) / float(win)
        env = np.convolve(env, kernel, mode="same")
    # Scene edge fade
    f_edge = min(int(round(0.35 * SR)), n_samples // 4)
    if f_edge > 1:
        ramp = np.linspace(0.0, 1.0, f_edge)
        env[:f_edge] *= ramp
        env[-f_edge:] *= ramp[::-1]
    music_bus = m_bed * env[:, None]

    mix = voice_bus + sfx_bus + music_bus
    # Soft limiting safety before ffmpeg loudnorm
    peak = float(np.max(np.abs(mix)))
    if peak > 0.92:
        mix = np.tanh(mix * (0.90 / peak)) * 0.92

    pcm = np.clip(np.round(mix * 32767.0), -32768, 32767).astype(np.int16)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    raw_wav = out_wav.with_suffix(".raw.wav")
    with wave.open(str(raw_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())

    # 2-pass EBU R128 normalization (-16.0 LUFS, TP <= -1.0 dBTP)
    tmp_norm = out_wav.with_suffix(".tmp.wav")
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(raw_wav),
            "-af", "loudnorm=I=-16.0:TP=-1.0:LRA=11",
            "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(tmp_norm),
        ],
        check=True,
    )
    os.replace(tmp_norm, out_wav)
    raw_wav.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Shot & Scene Orchestrator
# ---------------------------------------------------------------------------
def render_single_shot(
    scene_id: str,
    shot_meta: Dict[str, Any],
    shot_timing: Dict[str, Any],
    lipsync: LipSyncEngine,
    max_workers: int = 5,
    keep_all_frames: bool = False,
) -> Dict[str, Any]:
    shid = shot_meta["shot_id"]
    shot_dir = SCENES_DIR / scene_id / "shots" / shid
    dirs = prepare_shot_dirs(shot_dir)
    n_frames = int(shot_timing["frame_count"])

    # 1. Multiplane Gouache BG (06_bg/)
    bg_dir = build_shot_multiplane_bg(scene_id, shid, force=False)
    sky_bgra = _imread_unicode(bg_dir / "sky.png", cv2.IMREAD_UNCHANGED)
    far_bgra = _imread_unicode(bg_dir / "far.png", cv2.IMREAD_UNCHANGED)
    mid_bgra = _imread_unicode(bg_dir / "mid.png", cv2.IMREAD_UNCHANGED)
    fg_bgra = _imread_unicode(bg_dir / "fg.png", cv2.IMREAD_UNCHANGED)
    dream_path = bg_dir / "dream_wash.png"
    if not dream_path.exists():
        dream_path = bg_dir / "summer_bg.png"
    dream_bgr = _imread_unicode(dream_path, cv2.IMREAD_COLOR) if dream_path.exists() else None

    # 2. Layout diagram (01_layout.png)
    render_layout_png(shid, shot_meta, bg_dir / "mid.png", shot_dir / "01_layout.png")

    # 3. Hybrid Cadence Schedule
    cadence_fn = default_cadence_for_shot(shid, shot_meta.get("cadence", ""), n_frames)
    schedule = build_hybrid_schedule(n_frames, cadence_fn)
    shot_tl = lipsync.get_shot_timeline(shid)

    def viseme_lookup(spk: str, f_idx: int, step: int):
        return lipsync.get_viseme_at_frame(shot_tl, spk, f_idx, step)

    # 4. Generate SVG tasks for Clean Cel (05_clean_color/) and Key Roughs (03_rough/)
    svg_tasks: List[Tuple[str, Path, int, int, bool]] = []
    meta_per_draw: Dict[int, Dict[str, Any]] = {}
    clean_paths_per_draw: List[Tuple[Path, int]] = []
    key_indices: List[int] = []

    for d in schedule:
        cel_svg, meta = build_shot_cel_svg(
            shid,
            d.start_frame,
            n_frames,
            d.t_s,
            viseme_lookup,
            rough_mode=False,
        )
        c_path = dirs["clean"] / f"cel_{d.draw_idx:04d}.png"
        svg_tasks.append((cel_svg, c_path, WIDTH, HEIGHT, True))
        meta_per_draw[d.draw_idx] = meta
        clean_paths_per_draw.append((c_path, d.hold_frames))

        if d.is_key:
            key_indices.append(d.draw_idx)
            rough_svg, _ = build_shot_cel_svg(
                shid,
                d.start_frame,
                n_frames,
                d.t_s,
                viseme_lookup,
                rough_mode=True,
            )
            r_path = dirs["rough"] / f"rough_{d.draw_idx:04d}.png"
            svg_tasks.append((rough_svg, r_path, WIDTH, HEIGHT, True))

    t0 = time.time()
    render_svg_batch_parallel(svg_tasks, max_workers=max_workers)
    svg_elapsed = round(time.time() - t0, 2)

    # Populate 02_keys/ and 04_inbetweens/ cleanly
    for p in dirs["keys"].glob("*.png"):
        p.unlink()
    for p in dirs["inbetweens"].glob("*.png"):
        p.unlink()
    for d in schedule:
        src = dirs["clean"] / f"cel_{d.draw_idx:04d}.png"
        if d.is_key:
            shutil.copy2(src, dirs["keys"] / f"key_{d.draw_idx:04d}.png")
        else:
            shutil.copy2(src, dirs["inbetweens"] / f"inb_{d.draw_idx:04d}.png")

    # 5. SPEC §4.3 Anti-PNG-Translation Metric BEFORE Pruning!
    anti_trans = verify_non_rigid_before_prune(dirs["clean"])

    # 6. Multiplane Compositing (07_comp/) + Exposure-Hold MP4 Encoding (shot.mp4)
    comp_exposures: List[Tuple[Path, int]] = []
    for d in schedule:
        c_path = dirs["clean"] / f"cel_{d.draw_idx:04d}.png"
        cel_bgra = _imread_unicode(c_path, cv2.IMREAD_UNCHANGED)
        comp_bgr = _composite_frame(
            sky_bgra,
            far_bgra,
            mid_bgra,
            fg_bgra,
            cel_bgra,
            meta_per_draw[d.draw_idx],
            d.t_s,
            dream_bgr=dream_bgr,
        )
        comp_path = dirs["comp"] / f"comp_{d.draw_idx:04d}.png"
        _imwrite_unicode(comp_path, comp_bgr)
        comp_exposures.append((comp_path, d.hold_frames))

    shot_mp4 = shot_dir / "shot.mp4"
    encode_shot_from_comp_frames(comp_exposures, shot_mp4, n_frames)

    # Verify shot.mp4 via ffprobe
    probe = ffprobe_json(shot_mp4)
    v_st = next(s for s in probe["streams"] if s["codec_type"] == "video")
    if v_st.get("width") != WIDTH or v_st.get("height") != HEIGHT or v_st.get("r_frame_rate") != "30/1":
        raise RuntimeError(f"Invalid shot.mp4 encoding on {shid}: {v_st}")

    # 7. Apply SPEC §4.3 / §7 Retention Policy
    prune_info = {"pruned_png_count": 0}
    if not keep_all_frames:
        prune_info = prune_transient_shot_frames(shot_dir, keep_clean_indices=key_indices)

    return {
        "shot_id": shid,
        "duration_s": shot_timing["duration_s"],
        "frame_count": n_frames,
        "unique_drawings": len(schedule),
        "key_drawings": len(key_indices),
        "svg_render_s": svg_elapsed,
        "anti_translation_qa": anti_trans,
        "pruned": prune_info,
        "shot_mp4": str(shot_mp4),
        "shot_mp4_bytes": shot_mp4.stat().st_size,
    }


def generate_scene_contact_sheet(scene_id: str, sb_scene: Dict[str, Any]) -> Path:
    """Create a 3x2 visual inspection sheet across all shots of `scene_id`."""
    CONTACT_SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    tiles: List[Image.Image] = []
    tw, th = 640, 360

    for sh in sb_scene["shots"]:
        shid = sh["shot_id"]
        mp4 = SCENES_DIR / scene_id / "shots" / shid / "shot.mp4"
        cap = cv2.VideoCapture(str(mp4))
        total_f = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 1)
        for frac, tag in [(0.22, "start"), (0.68, "action")]:
            f_idx = max(0, min(total_f - 1, int(round(total_f * frac))))
            cap.set(cv2.CAP_PROP_POS_FRAMES, f_idx)
            ok, bgr = cap.read()
            if ok and bgr is not None:
                rgb = cv2.cvtColor(cv2.resize(bgr, (tw, th), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
            else:
                rgb = np.zeros((th, tw, 3), dtype=np.uint8)
            im = Image.fromarray(rgb)
            draw = ImageDraw.Draw(im)
            draw.rectangle([0, th - 26, tw, th], fill=(24, 18, 15))
            draw.text((10, th - 20), f"{shid} ({tag} f={f_idx}/{total_f})", fill=(243, 235, 216))
            tiles.append(im)
        cap.release()

    cols = 2
    rows = int(math.ceil(len(tiles) / float(cols)))
    sheet = Image.new("RGB", (cols * tw, rows * th), (20, 16, 14))
    for i, t in enumerate(tiles):
        r, c = divmod(i, cols)
        sheet.paste(t, (c * tw, r * th))
    out_png = CONTACT_SHEETS_DIR / f"pilot_{scene_id}.png"
    sheet.save(out_png)
    return out_png


def render_scene(
    scene_id: str,
    sb: Dict[str, Any],
    locked_timings: Dict[str, Any],
    lipsync: LipSyncEngine,
    max_workers: int = 5,
    keep_all_frames: bool = False,
) -> Dict[str, Any]:
    t_scene0 = time.time()
    sb_scene = next(s for s in sb["scenes"] if s["scene_id"] == scene_id)
    l_scene = next(s for s in locked_timings["scenes"] if s["scene_id"] == scene_id)
    l_shots_map = {sh["shot_id"]: sh for sh in l_scene["shots"]}

    shot_results: List[Dict[str, Any]] = []
    shot_mp4s: List[Path] = []
    for sh in sb_scene["shots"]:
        shid = sh["shot_id"]
        print(f"[M4] Rendering {shid} ({l_shots_map[shid]['frame_count']}f)...")
        res = render_single_shot(
            scene_id,
            sh,
            l_shots_map[shid],
            lipsync,
            max_workers=max_workers,
            keep_all_frames=keep_all_frames,
        )
        shot_results.append(res)
        shot_mp4s.append(Path(res["shot_mp4"]))
        print(
            f"[M4]   {shid} OK ({res['unique_drawings']} unique cels, "
            f"1-IoU={res['anti_translation_qa']['max_1_minus_iou']}, "
            f"RMS={res['anti_translation_qa']['max_contour_rms_px']}px)"
        )

    # Mix scene audio & concat shots into <scene_id>.mp4
    scene_dir = SCENES_DIR / scene_id
    scene_wav = scene_dir / f"{scene_id}_mix.wav"
    _mix_scene_audio_wav(scene_id, locked_timings, sb_scene, scene_wav)

    concat_txt = scene_dir / "_concat.txt"
    concat_txt.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in shot_mp4s),
        encoding="utf-8",
    )
    scene_mp4 = scene_dir / f"{scene_id}.mp4"
    tmp_mp4 = scene_dir / f".{scene_id}.tmp.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-i", str(scene_wav),
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-metadata:s:a:0", "language=fra",
            "-movflags", "+faststart",
            str(tmp_mp4),
        ],
        check=True,
    )
    os.replace(tmp_mp4, scene_mp4)
    concat_txt.unlink(missing_ok=True)
    scene_wav.unlink(missing_ok=True)

    contact_png = generate_scene_contact_sheet(scene_id, sb_scene)
    gc.collect()

    return {
        "scene_id": scene_id,
        "title": sb_scene["title"],
        "status": "validated",
        "elapsed_s": round(time.time() - t_scene0, 2),
        "scene_mp4": str(scene_mp4),
        "scene_duration_s": l_scene["scene_duration_s"],
        "contact_sheet": str(contact_png),
        "shots": shot_results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Render V13 2D Cel + Gouache Scenes (Milestone M4)")
    parser.add_argument("--scenes", nargs="+", default=["S05", "S06", "S13", "S19"], help="Scene IDs to render")
    parser.add_argument("--workers", type=int, default=5, help="Max CPU Playwright workers (<=5)")
    parser.add_argument("--keep-all-frames", action="store_true", help="Skip retention pruning (debug only)")
    parser.add_argument("--pilot", action="store_true", help="Update m4_scenes.json in Phase 4A pilot mode")
    args = parser.parse_args()

    # Unload ComfyUI models before CPU-heavy rendering
    try:
        free_comfy_memory(unload_models=True, free_memory=True)
    except Exception:
        pass

    sb = json.loads(STORYBOARD_JSON.read_text(encoding="utf-8"))
    locked = json.loads(TIMINGS_JSON.read_text(encoding="utf-8"))
    lipsync = LipSyncEngine()

    cp = json.loads(M4_CHECKPOINT_JSON.read_text(encoding="utf-8")) if M4_CHECKPOINT_JSON.exists() else {}
    scenes_cp = cp.get("scenes", {})

    for sid in args.scenes:
        s_res = render_scene(
            sid,
            sb,
            locked,
            lipsync,
            max_workers=min(5, max(1, args.workers)),
            keep_all_frames=args.keep_all_frames,
        )
        scenes_cp[sid] = s_res

    cp_out = {
        "milestone": "M4",
        "phase": "4A_pilot" if args.pilot or set(args.scenes) == {"S05", "S06", "S13", "S19"} else "4B_full",
        "status": "pilot_validated" if args.pilot else ("validated" if len(scenes_cp) == 23 else "pilot_validated"),
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        "pilot_scenes": ["S05", "S06", "S13", "S19"],
        "completed_scenes": sorted(scenes_cp.keys()),
        "scenes": scenes_cp,
    }
    save_json_atomic(M4_CHECKPOINT_JSON, cp_out)
    print(f"[M4] Updated {M4_CHECKPOINT_JSON} ({len(scenes_cp)} scenes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
