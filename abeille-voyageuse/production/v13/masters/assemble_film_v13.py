#!/usr/bin/env python3
"""
assemble_film_v13.py — Milestone M5: Montage Final V13 & Mastering for L'Abeille Voyageuse V13.

Assembles all 23 validated scene MP4s (S01..S23) into:
  - masters/L_Abeille_Voyageuse_Film_Animation_2D_Traditionnelle_V13_1080p30.mp4 (CRF 15, AAC 320k)
  - masters/L_Abeille_Voyageuse_Film_Animation_2D_Traditionnelle_V13_1080p30_Partage.mp4 (CRF 21, AAC 192k)

And writes checkpoints/m5_master.json upon complete self-verification.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

MASTERS_DIR = Path(__file__).resolve().parent
V13_DIR = MASTERS_DIR.parent
PROJECT_ROOT = V13_DIR.parents[1]

TIMINGS_PATH = V13_DIR / "animatic" / "timings_v13_locked.json"
STORYBOARD_PATH = V13_DIR / "STORYBOARD_V13_23_SCENES.json"
M4_CHECKPOINT_PATH = V13_DIR / "checkpoints" / "m4_scenes.json"
M5_CHECKPOINT_PATH = V13_DIR / "checkpoints" / "m5_master.json"
SCENES_DIR = V13_DIR / "scenes"

MASTER_MP4 = MASTERS_DIR / "L_Abeille_Voyageuse_Film_Animation_2D_Traditionnelle_V13_1080p30.mp4"
PARTAGE_MP4 = MASTERS_DIR / "L_Abeille_Voyageuse_Film_Animation_2D_Traditionnelle_V13_1080p30_Partage.mp4"

FILM_TITLE = "L'Abeille Voyageuse (V13 - Animation Japonaise Traditionnelle 2D)"
SAMPLE_RATE = 48000
CHANNELS = 2
FPS = 30
MICRO_FADE_MS = 250.0  # 250 ms (12000 samples @ 48 kHz) cosine fade-out/fade-in at scene boundaries


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(4 * 1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def save_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def run_cmd(cmd: list[str], timeout_s: float = 900.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_s,
    )


def ffprobe_json(media_path: Path) -> dict[str, Any]:
    proc = run_cmd(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-show_chapters",
            "-print_format",
            "json",
            str(media_path),
        ],
        timeout_s=60.0,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed on {media_path}: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def validate_scene_inputs(locked: dict[str, Any]) -> list[dict[str, Any]]:
    scenes_meta: list[dict[str, Any]] = []
    expected_ids = [f"S{i:02d}" for i in range(1, 24)]
    actual_ids = [sc["scene_id"] for sc in locked["scenes"]]
    if actual_ids != expected_ids:
        raise RuntimeError(f"Unexpected scene order in locked timings: {actual_ids}")

    total_frames = 0
    total_dur_s = 0.0
    for sc in locked["scenes"]:
        sid = sc["scene_id"]
        mp4 = SCENES_DIR / sid / f"{sid}.mp4"
        if not mp4.exists() or mp4.stat().st_size == 0:
            raise FileNotFoundError(f"Missing scene MP4: {mp4}")

        probe = ffprobe_json(mp4)
        v_streams = [s for s in probe.get("streams", []) if s.get("codec_type") == "video"]
        a_streams = [s for s in probe.get("streams", []) if s.get("codec_type") == "audio"]
        if not v_streams or not a_streams:
            raise RuntimeError(f"{sid}.mp4 missing video or audio stream")

        v = v_streams[0]
        a = a_streams[0]
        nb_frames = int(v.get("nb_frames") or 0)
        exp_frames = int(sc["frame_count"])
        exp_dur = float(sc["scene_duration_s"])
        v_dur = float(v.get("duration") or 0.0)
        a_dur = float(a.get("duration") or 0.0)

        if v.get("width") != 1920 or v.get("height") != 1080:
            raise RuntimeError(f"{sid}.mp4 wrong resolution: {v.get('width')}x{v.get('height')}")
        if v.get("r_frame_rate") != "30/1" or v.get("avg_frame_rate") != "30/1":
            raise RuntimeError(f"{sid}.mp4 not 30/1 CFR: {v.get('r_frame_rate')}/{v.get('avg_frame_rate')}")
        if nb_frames != exp_frames:
            raise RuntimeError(f"{sid}.mp4 frame mismatch: got {nb_frames}, expected {exp_frames}")
        if abs(v_dur - exp_dur) > 0.005 or abs(a_dur - exp_dur) > 0.005:
            raise RuntimeError(f"{sid}.mp4 duration mismatch: v={v_dur} a={a_dur} exp={exp_dur}")
        if int(a.get("sample_rate") or 0) != SAMPLE_RATE or int(a.get("channels") or 0) != CHANNELS:
            raise RuntimeError(f"{sid}.mp4 audio format mismatch: {a.get('sample_rate')}Hz ch={a.get('channels')}")

        total_frames += nb_frames
        total_dur_s += exp_dur
        st_s = float(sc["scene_start_s"])
        en_s = float(sc["scene_end_s"])
        lines = [ln for sh in sc.get("shots", []) for ln in sh.get("dialogue_lines", [])]
        head_margin_s = min((float(ln["start_s"]) - st_s for ln in lines), default=exp_dur)
        tail_margin_s = min((en_s - float(ln["end_s"]) for ln in lines), default=exp_dur)
        fade_s = MICRO_FADE_MS / 1000.0
        if head_margin_s < fade_s or tail_margin_s < fade_s:
            raise RuntimeError(
                f"{sid} boundary fade ({fade_s:.3f}s) would overlap dialogue: "
                f"head_margin={head_margin_s:.3f}s, tail_margin={tail_margin_s:.3f}s"
            )
        scenes_meta.append(
            {
                "scene_id": sid,
                "title": sc["title"],
                "mp4": mp4,
                "frame_count": nb_frames,
                "scene_start_s": st_s,
                "scene_end_s": en_s,
                "scene_duration_s": exp_dur,
                "dialogue_head_margin_s": round(head_margin_s, 4),
                "dialogue_tail_margin_s": round(tail_margin_s, 4),
            }
        )

    if total_frames != int(locked["total_frames"]):
        raise RuntimeError(f"Total frame count mismatch: {total_frames} != {locked['total_frames']}")
    if abs(total_dur_s - float(locked["total_duration_s"])) > 1e-6:
        raise RuntimeError(f"Total duration mismatch: {total_dur_s} != {locked['total_duration_s']}")

    return scenes_meta


def stitch_and_master_audio(scenes_meta: list[dict[str, Any]], tmp_dir: Path) -> tuple[Path, dict[str, Any]]:
    fade_samples = int(round(MICRO_FADE_MS * SAMPLE_RATE / 1000.0))
    half_cycles = np.linspace(0.0, np.pi, fade_samples, dtype=np.float64)
    fade_in_curve = (0.5 * (1.0 - np.cos(half_cycles)))[:, None]
    fade_out_curve = (0.5 * (1.0 + np.cos(half_cycles)))[:, None]

    stitched_chunks: list[np.ndarray] = []
    total_expected_samples = 0

    for idx, sc in enumerate(scenes_meta):
        sid = sc["scene_id"]
        exp_samples = int(round(sc["scene_duration_s"] * SAMPLE_RATE))
        total_expected_samples += exp_samples

        scene_wav = tmp_dir / f"{sid}_audio.wav"
        proc = run_cmd(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(sc["mp4"]),
                "-vn",
                "-ar",
                str(SAMPLE_RATE),
                "-ac",
                str(CHANNELS),
                "-c:a",
                "pcm_s24le",
                str(scene_wav),
            ],
            timeout_s=120.0,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Audio extract failed for {sid}: {proc.stderr}")

        with wave.open(str(scene_wav), "rb") as wf:
            if wf.getframerate() != SAMPLE_RATE or wf.getnchannels() != CHANNELS or wf.getsampwidth() != 3:
                raise RuntimeError(f"Unexpected WAV format in {scene_wav}")
            nframes = wf.getnframes()
            raw = wf.readframes(nframes)

        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        signed = b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16)
        signed = np.where(signed >= 0x800000, signed - 0x1000000, signed)
        samples = (signed.astype(np.float64) / 8388608.0).reshape(-1, CHANNELS)

        if len(samples) > exp_samples:
            samples = samples[:exp_samples]
        elif len(samples) < exp_samples:
            pad = np.zeros((exp_samples - len(samples), CHANNELS), dtype=np.float64)
            samples = np.vstack([samples, pad])

        # Apply smooth 250 ms cosine fade-out/fade-in at scene boundaries (verified dialogue-safe)
        if len(samples) >= 2 * fade_samples:
            samples[:fade_samples] *= fade_in_curve
            samples[-fade_samples:] *= fade_out_curve

        stitched_chunks.append(samples)

    full_audio = np.vstack(stitched_chunks)
    if len(full_audio) != total_expected_samples:
        raise RuntimeError(f"Stitched sample count mismatch: {len(full_audio)} != {total_expected_samples}")

    pre_wav = tmp_dir / "stitched_pre_loudnorm_48k.wav"
    pcm_int32 = np.clip(np.round(full_audio * 2147483647.0), -2147483648, 2147483647).astype(np.int32)
    with wave.open(str(pre_wav), "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(4)  # 32-bit PCM intermediate for maximum headroom before loudnorm
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm_int32.tobytes())

    # Pass 1: EBU R128 loudnorm measurement
    pass1 = run_cmd(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-i",
            str(pre_wav),
            "-af",
            "loudnorm=I=-16.0:TP=-1.8:LRA=9.0:print_format=json",
            "-f",
            "null",
            "-",
        ],
        timeout_s=300.0,
    )
    if pass1.returncode != 0:
        raise RuntimeError(f"loudnorm pass 1 failed: {pass1.stderr[-500:]}")

    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", pass1.stderr, re.S)
    if not m:
        raise RuntimeError(f"Failed to parse loudnorm pass 1 JSON: {pass1.stderr[-500:]}")
    stats = json.loads(m.group(0))

    # Pass 2: Linear EBU R128 loudnorm application
    master_wav = tmp_dir / "master_audio_48k.wav"
    ln_filter = (
        f"loudnorm=I=-16.0:TP=-1.8:LRA=9.0:linear=true:"
        f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
        f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
        f"offset={stats['target_offset']}"
    )
    pass2 = run_cmd(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(pre_wav),
            "-af",
            ln_filter,
            "-ar",
            str(SAMPLE_RATE),
            "-ac",
            str(CHANNELS),
            "-c:a",
            "pcm_s24le",
            str(master_wav),
        ],
        timeout_s=300.0,
    )
    if pass2.returncode != 0:
        raise RuntimeError(f"loudnorm pass 2 failed: {pass2.stderr[-500:]}")

    # Verify mastered WAV EBU R128 and sample count
    eb = measure_ebur128(master_wav)
    return master_wav, {
        "boundary_fade_ms": MICRO_FADE_MS,
        "min_dialogue_head_margin_s": min(sc["dialogue_head_margin_s"] for sc in scenes_meta),
        "min_dialogue_tail_margin_s": min(sc["dialogue_tail_margin_s"] for sc in scenes_meta),
        "total_samples": total_expected_samples,
        "expected_duration_s": round(total_expected_samples / float(SAMPLE_RATE), 6),
        "pass1_measured": stats,
        "master_wav_ebur128": eb,
    }


def build_ffmetadata_chapters(scenes_meta: list[dict[str, Any]], out_path: Path) -> None:
    lines = [
        ";FFMETADATA1",
        f"title={FILM_TITLE}",
        "language=fra",
        "comment=Version V13 - Animation Japonaise Traditionnelle 2D (1080p 30fps CFR)",
    ]
    for sc in scenes_meta:
        st_ms = int(round(sc["scene_start_s"] * 1000.0))
        en_ms = int(round(sc["scene_end_s"] * 1000.0))
        lines.extend(
            [
                "[CHAPTER]",
                "TIMEBASE=1/1000",
                f"START={st_ms}",
                f"END={en_ms}",
                f"title={sc['scene_id']} - {sc['title']}",
            ]
        )
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_concat_list(scenes_meta: list[dict[str, Any]], out_path: Path) -> None:
    lines: list[str] = []
    for sc in scenes_meta:
        p_posix = sc["mp4"].resolve().as_posix().replace("'", "'\\''")
        lines.append(f"file '{p_posix}'")
        lines.append(f"duration {sc['scene_duration_s']:.6f}")
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def encode_export(
    concat_txt: Path,
    master_wav: Path,
    meta_txt: Path,
    out_mp4: Path,
    crf: int,
    audio_bitrate: str,
    preset: str = "medium",
) -> float:
    t0 = time.time()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    tmp_mp4 = out_mp4.with_suffix(".tmp.mp4")
    if tmp_mp4.exists():
        tmp_mp4.unlink()

    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_txt),
        "-i",
        str(master_wav),
        "-f",
        "ffmetadata",
        "-i",
        str(meta_txt),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-map_metadata",
        "2",
        "-map_chapters",
        "2",
        "-sn",
        "-c:v",
        "libx264",
        "-preset",
        preset,
        "-profile:v",
        "high",
        "-level:v",
        "4.1",
        "-crf",
        str(crf),
        "-pix_fmt",
        "yuv420p",
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-fps_mode",
        "cfr",
        "-r",
        "30/1",
        "-c:a",
        "aac",
        "-b:a",
        audio_bitrate,
        "-ar",
        str(SAMPLE_RATE),
        "-ac",
        str(CHANNELS),
        "-metadata:s:a:0",
        "language=fra",
        "-movflags",
        "+faststart",
        "-shortest",
        str(tmp_mp4),
    ]
    proc = run_cmd(cmd, timeout_s=1800.0)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg encode failed for {out_mp4.name}: {proc.stderr[-800:]}")
    os.replace(tmp_mp4, out_mp4)
    return round(time.time() - t0, 2)


def measure_ebur128(media_path: Path) -> dict[str, float]:
    proc = run_cmd(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            str(media_path),
            "-af",
            "ebur128=peak=true",
            "-vn",
            "-f",
            "null",
            "-",
        ],
        timeout_s=600.0,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ebur128 failed on {media_path}: {proc.stderr[-500:]}")
    log = proc.stderr
    m_i = re.findall(r"Integrated loudness:\s*\r?\n\s*I:\s*([-\d.]+)\s*LUFS", log)
    m_tp = re.findall(r"True peak:\s*\r?\n\s*Peak:\s*([-\d.]+)\s*dBFS", log)
    if not m_i or not m_tp:
        raise RuntimeError(f"Could not parse ebur128 output for {media_path}")
    return {"integrated_lufs": float(m_i[-1]), "true_peak_dbtp": float(m_tp[-1])}


def detect_blacks_and_freezes(
    video_path: Path,
    total_dur: float,
    freeze_duration_s: float = 0.14,
    freeze_noise: float = 0.001,
) -> dict[str, Any]:
    vf = f"blackdetect=d=0.25:pix_th=0.10,freezedetect=n={freeze_noise}:d={freeze_duration_s}"
    proc = run_cmd(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            str(video_path),
            "-vf",
            vf,
            "-an",
            "-f",
            "null",
            "-",
        ],
        timeout_s=600.0,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"black/freeze scan failed on {video_path}: {proc.stderr[-500:]}")
    all_blacks: list[dict[str, float]] = []
    mid_blacks: list[dict[str, float]] = []
    for m in re.finditer(r"black_start:([\d.]+)\s+black_end:([\d.]+)\s+black_duration:([\d.]+)", proc.stderr):
        bs, be, bd = float(m.group(1)), float(m.group(2)), float(m.group(3))
        item = {"start": bs, "end": be, "duration": bd}
        all_blacks.append(item)
        if bs >= 1.0 and be <= max(1.0, total_dur - 2.0):
            mid_blacks.append(item)

    freezes: list[dict[str, float]] = []
    cur_start: float | None = None
    for line in proc.stderr.splitlines():
        ms = re.search(r"lavfi\.freezedetect\.freeze_start:\s*([\d.]+)", line)
        if ms:
            cur_start = float(ms.group(1))
        me = re.search(r"lavfi\.freezedetect\.freeze_end:\s*([\d.]+)", line)
        md = re.search(r"lavfi\.freezedetect\.freeze_duration:\s*([\d.]+)", line)
        if md:
            fd = float(md.group(1))
            fe = float(me.group(1)) if me else ((cur_start or 0.0) + fd)
            fs = cur_start if cur_start is not None else max(0.0, fe - fd)
            freezes.append({"start": round(fs, 3), "end": round(fe, 3), "duration": round(fd, 3)})
            cur_start = None
    if cur_start is not None:
        fd = max(0.0, total_dur - cur_start)
        if fd >= freeze_duration_s:
            freezes.append({"start": round(cur_start, 3), "end": round(total_dur, 3), "duration": round(fd, 3)})
    max_freeze = max((f["duration"] for f in freezes), default=0.0)
    return {
        "all_blacks": all_blacks,
        "mid_black_count": len(mid_blacks),
        "mid_blacks": mid_blacks,
        "freeze_threshold_s": freeze_duration_s,
        "freeze_count": len(freezes),
        "freezes": freezes,
        "max_freeze_s": round(max_freeze, 3),
    }


def verify_export(mp4_path: Path, expected_frames: int, expected_dur_s: float) -> dict[str, Any]:
    probe = ffprobe_json(mp4_path)
    streams = probe.get("streams", [])
    v_streams = [s for s in streams if s.get("codec_type") == "video"]
    a_streams = [s for s in streams if s.get("codec_type") == "audio"]
    s_streams = [s for s in streams if s.get("codec_type") == "subtitle"]
    chapters = probe.get("chapters", [])
    fmt = probe.get("format", {})

    v = v_streams[0] if v_streams else {}
    a = a_streams[0] if a_streams else {}
    v_frames = int(v.get("nb_frames") or 0)
    v_dur = float(v.get("duration") or fmt.get("duration") or 0.0)
    a_dur = float(a.get("duration") or 0.0)
    f_dur = float(fmt.get("duration") or 0.0)
    av_diff = abs(v_dur - a_dur)

    # Full decode check
    dec = run_cmd(["ffmpeg", "-v", "error", "-i", str(mp4_path), "-f", "null", "-"], timeout_s=600.0)
    decode_ok = dec.returncode == 0 and len(dec.stderr.strip()) == 0

    ebu = measure_ebur128(mp4_path)
    bf = detect_blacks_and_freezes(mp4_path, v_dur, freeze_duration_s=0.14, freeze_noise=0.001)

    # Check MP4 top-level atom order for +faststart (moov before mdat)
    atom_order: list[str] = []
    with mp4_path.open("rb") as f:
        pos = 0
        file_size = mp4_path.stat().st_size
        while pos + 8 <= file_size and len(atom_order) < 10:
            f.seek(pos)
            hdr = f.read(8)
            if len(hdr) < 8:
                break
            sz = int.from_bytes(hdr[:4], "big")
            tag = hdr[4:8].decode("latin1", errors="replace")
            atom_order.append(tag)
            if sz == 1:
                ext = f.read(8)
                sz = int.from_bytes(ext, "big")
            if sz < 8:
                break
            pos += sz
    faststart_ok = ("moov" in atom_order and "mdat" in atom_order and atom_order.index("moov") < atom_order.index("mdat"))

    checks = {
        "resolution_1080p": v.get("width") == 1920 and v.get("height") == 1080,
        "cfr_30_1": v.get("r_frame_rate") == "30/1" and v.get("avg_frame_rate") == "30/1",
        "exact_frame_count": v_frames == expected_frames,
        "duration_match": abs(v_dur - expected_dur_s) <= 0.03 and abs(f_dur - expected_dur_s) <= 0.03,
        "h264_high_l41_yuv420p_bt709": (
            v.get("codec_name") == "h264"
            and v.get("profile") == "High"
            and int(v.get("level") or 0) == 41
            and v.get("pix_fmt") == "yuv420p"
            and v.get("color_space") == "bt709"
        ),
        "aac_48k_stereo_fra": (
            a.get("codec_name") == "aac"
            and int(a.get("sample_rate") or 0) == 48000
            and int(a.get("channels") or 0) == 2
            and a.get("tags", {}).get("language") == "fra"
        ),
        "zero_subtitles": len(s_streams) == 0,
        "av_diff_le_0_03": av_diff <= 0.03,
        "chapters_23": len(chapters) == 23,
        "title_metadata": fmt.get("tags", {}).get("title") == FILM_TITLE,
        "lufs_in_range": -16.5 <= ebu["integrated_lufs"] <= -15.5,
        "true_peak_le_minus1": ebu["true_peak_dbtp"] <= -1.0,
        "mid_blacks_zero": bf["mid_black_count"] == 0,
        "max_freeze_le_0_14": bf["max_freeze_s"] <= 0.14,
        "decode_ok": decode_ok,
        "faststart_moov_before_mdat": faststart_ok,
    }
    all_ok = all(checks.values())
    if not all_ok:
        failed = [k for k, ok in checks.items() if not ok]
        raise RuntimeError(f"Verification failed for {mp4_path.name}: {failed}")

    return {
        "file": str(mp4_path),
        "filename": mp4_path.name,
        "size_bytes": mp4_path.stat().st_size,
        "size_mib": round(mp4_path.stat().st_size / (1024 * 1024), 2),
        "sha256": sha256_file(mp4_path),
        "width": v.get("width"),
        "height": v.get("height"),
        "r_frame_rate": v.get("r_frame_rate"),
        "avg_frame_rate": v.get("avg_frame_rate"),
        "nb_frames": v_frames,
        "codec_name": v.get("codec_name"),
        "profile": v.get("profile"),
        "level": v.get("level"),
        "pix_fmt": v.get("pix_fmt"),
        "color_space": v.get("color_space"),
        "video_duration_s": round(v_dur, 6),
        "audio_duration_s": round(a_dur, 6),
        "format_duration_s": round(f_dur, 6),
        "av_diff_s": round(av_diff, 6),
        "audio_codec": a.get("codec_name"),
        "audio_sample_rate": int(a.get("sample_rate") or 0),
        "audio_channels": int(a.get("channels") or 0),
        "audio_bitrate_bps": int(a.get("bit_rate") or 0),
        "audio_language": a.get("tags", {}).get("language"),
        "subtitle_streams": len(s_streams),
        "chapter_count": len(chapters),
        "chapters": [
            {
                "id": ch.get("id"),
                "start_time": float(ch.get("start_time", 0.0)),
                "end_time": float(ch.get("end_time", 0.0)),
                "title": ch.get("tags", {}).get("title"),
            }
            for ch in chapters
        ],
        "ebur128": ebu,
        "blackdetect_freezedetect": bf,
        "decode_ok": decode_ok,
        "faststart_atom_order": atom_order,
        "checks": checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Assemble and master L'Abeille Voyageuse V13 final MP4s.")
    parser.add_argument("--preset", default="medium", help="x264 preset (default: medium)")
    args = parser.parse_args()

    t_start = time.time()
    print("[M5] Loading locked timings and M4 checkpoint...")
    if not TIMINGS_PATH.exists():
        raise FileNotFoundError(f"Missing locked timings: {TIMINGS_PATH}")
    if not M4_CHECKPOINT_PATH.exists():
        raise FileNotFoundError(f"Missing M4 checkpoint: {M4_CHECKPOINT_PATH}")
    m4_cp = json.loads(M4_CHECKPOINT_PATH.read_text(encoding="utf-8"))
    if m4_cp.get("status") != "validated":
        raise RuntimeError(f"M4 checkpoint is not validated: {m4_cp.get('status')}")

    locked = json.loads(TIMINGS_PATH.read_text(encoding="utf-8"))
    scenes_meta = validate_scene_inputs(locked)
    expected_frames = int(locked["total_frames"])
    expected_dur_s = float(locked["total_duration_s"])
    print(f"[M5] Validated 23 scene MP4s: {expected_frames} frames, {expected_dur_s:.2f}s @ 30/1 CFR.")

    with tempfile.TemporaryDirectory(prefix="abeille_v13_m5_") as td:
        tmp_dir = Path(td)

        print("[M5] Stitching 23 scene audio tracks with 250 ms boundary cosine fades & 2-pass EBU R128 loudnorm...")
        master_wav, audio_report = stitch_and_master_audio(scenes_meta, tmp_dir)
        print(
            f"[M5] Master WAV ready: {audio_report['master_wav_ebur128']['integrated_lufs']:.2f} LUFS, "
            f"TP={audio_report['master_wav_ebur128']['true_peak_dbtp']:.2f} dBTP"
        )

        meta_txt = tmp_dir / "chapters_v13.txt"
        build_ffmetadata_chapters(scenes_meta, meta_txt)

        concat_txt = tmp_dir / "concat_video.txt"
        build_concat_list(scenes_meta, concat_txt)

        print(f"[M5] Encoding Master (CRF 15, AAC 320k, preset={args.preset}) -> {MASTER_MP4.name}")
        master_enc_s = encode_export(concat_txt, master_wav, meta_txt, MASTER_MP4, crf=15, audio_bitrate="320k", preset=args.preset)
        print(f"[M5] Master encoded in {master_enc_s}s.")

        print(f"[M5] Encoding Partage (CRF 21, AAC 192k, preset={args.preset}) -> {PARTAGE_MP4.name}")
        partage_enc_s = encode_export(concat_txt, master_wav, meta_txt, PARTAGE_MP4, crf=21, audio_bitrate="192k", preset=args.preset)
        print(f"[M5] Partage encoded in {partage_enc_s}s.")

    print("[M5] Self-verifying Master MP4 (ffprobe, full decode, EBU R128, blackdetect, 23 chapters)...")
    master_verif = verify_export(MASTER_MP4, expected_frames, expected_dur_s)

    print("[M5] Self-verifying Partage MP4 (ffprobe, full decode, EBU R128, blackdetect, 23 chapters)...")
    partage_verif = verify_export(PARTAGE_MP4, expected_frames, expected_dur_s)

    print("[M5] Running verify_preservation_v13.py --fast...")
    pres_script = V13_DIR / "qa" / "verify_preservation_v13.py"
    pres_proc = run_cmd([sys.executable, str(pres_script), "--fast", "--json"], timeout_s=180.0)
    if pres_proc.returncode != 0:
        raise RuntimeError(f"Preservation check failed: {pres_proc.stdout}\n{pres_proc.stderr}")
    pres_report = json.loads(pres_proc.stdout)
    if pres_report.get("status") != "PASS":
        raise RuntimeError(f"Preservation check status != PASS: {pres_report}")

    elapsed_s = round(time.time() - t_start, 2)
    checkpoint = {
        "schema_version": "13.0",
        "milestone": "M5",
        "status": "validated",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_s": elapsed_s,
        "source_timings": str(TIMINGS_PATH.relative_to(V13_DIR).as_posix()),
        "source_m4_checkpoint": str(M4_CHECKPOINT_PATH.relative_to(V13_DIR).as_posix()),
        "scene_count": len(scenes_meta),
        "expected_frames": expected_frames,
        "expected_duration_s": expected_dur_s,
        "audio_mastering": audio_report,
        "exports": {
            "master": {
                **master_verif,
                "crf": 15,
                "target_audio_bitrate": "320k",
                "encode_elapsed_s": master_enc_s,
            },
            "partage": {
                **partage_verif,
                "crf": 21,
                "target_audio_bitrate": "192k",
                "encode_elapsed_s": partage_enc_s,
            },
        },
        "preservation_fast": pres_report,
    }
    save_json_atomic(M5_CHECKPOINT_PATH, checkpoint)
    print(f"[M5] VALIDATED in {elapsed_s}s! Checkpoint written -> {M5_CHECKPOINT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
