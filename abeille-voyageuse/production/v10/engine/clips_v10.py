"""
clips_v10.py — Natural 1.0x speed LTX-2 clip normalization & subtle color-matching
for seamless theatrical cuts between LTX-2 19B organic clips and V10 Multiplan shots.

STRICT V10 RULE: Never slow-stretch LTX-2 clips (`max_speed_stretch <= 1.08x`)!
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path


def probe_duration(path: Path) -> float:
    raw = subprocess.check_output([
        "ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", str(path),
    ], text=True, encoding="utf-8")
    return float(json.loads(raw)["format"]["duration"])


def normalize_ltx2_natural(
    src: Path,
    dst: Path,
    trim_start_s: float = 0.0,
    dur_s: float | None = None,
    warmth_eq: str = "eq=saturation=1.03:gamma=0.99",
) -> float:
    """
    Convert a 768x448@25 LTX-2 clip to crisp 1920x1080@30 CFR at NATURAL 1.0x speed
    (no sluggish setpts slow-mo stretching!), preserving warm Ghibli palette.
    """
    src_dur = probe_duration(src)
    avail = max(0.2, src_dur - trim_start_s)
    out_dur = avail if dur_s is None else min(avail, float(dur_s))

    vf = (
        f"fps=30,scale=1920:1080:flags=lanczos,"
        f"unsharp=5:5:0.42:3:3:0.0,{warmth_eq},"
        f"setsar=1,format=yuv420p"
    )
    cmd = ["ffmpeg", "-y", "-v", "error"]
    if trim_start_s > 0.01:
        cmd += ["-ss", f"{trim_start_s:.3f}"]
    cmd += [
        "-i", str(src),
        "-t", f"{out_dur:.3f}",
        "-vf", vf,
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", "30", "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-an", str(dst),
    ]
    subprocess.run(cmd, check=True)
    return out_dur


def normalize_mkv_shot(
    src: Path,
    dst: Path,
    trim_start_s: float = 0.0,
    dur_s: float | None = None,
) -> float:
    cmd = ["ffmpeg", "-y", "-v", "error"]
    if trim_start_s > 0.01:
        cmd += ["-ss", f"{trim_start_s:.3f}"]
    cmd += ["-i", str(src)]
    if dur_s is not None:
        cmd += ["-t", f"{dur_s:.3f}"]
    cmd += [
        "-vf", "fps=30,scale=1920:1080:flags=lanczos,setsar=1,format=yuv420p",
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", "30", "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-an", str(dst),
    ]
    subprocess.run(cmd, check=True)
    return probe_duration(dst)
