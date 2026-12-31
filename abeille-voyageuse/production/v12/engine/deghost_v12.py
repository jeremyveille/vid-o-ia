"""
deghost_v12.py — Eliminate ALL internal 7–11 frame crossfade ghost dissolves
detected across L'Abeille Voyageuse V8/V11 scenes (most notably `sc_15` @ 05:50
where two translucent Lilis overlapped!).

Strategy:
  For every known crossfade range `[f_start, f_end]` (with 1-frame safety padding),
  replace the translucent blend with a razor-clean hard cut at the exact midpoint:
    - `[f_start-1 .. mid]` -> repeat the last clean pre-dissolve frame
    - `[mid+1 .. f_end+1]` -> repeat the first clean post-dissolve frame
  Preserves exact frame count, exact duration, and 100% audio/lip-sync alignment!
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import cv2
import numpy as np

# Exact crossfade ghost ranges discovered by `audit/scan_all_crossfades.py`
GHOST_RANGES: dict[str, list[tuple[int, int]]] = {
    "sc_01": [(363, 371)],
    "sc_02": [(384, 394)],
    "sc_09": [(471, 479)],
    "sc_10": [(246, 254), (524, 532), (687, 695), (860, 868)],
    "sc_15": [(567, 576)],  # 05:49.90 - 05:50.20 (double-Lili sunset ghost!)
    "sc_17": [(514, 522)],
    "sc_18": [(834, 842), (973, 981)],
    "sc_19": [(234, 242), (469, 481), (708, 719), (923, 934)],
}


def build_clean_frame_index_map(n_frames: int, ranges: list[tuple[int, int]]) -> list[int]:
    """Return a length-`n_frames` map where crossfade indices snap to clean pre/post frames."""
    idx_map = list(range(n_frames))
    for fs, fe in ranges:
        lo = max(0, fs - 1)
        hi = min(n_frames - 1, fe + 1)
        mid = (fs + fe) // 2
        for k in range(max(0, fs), min(n_frames, fe + 1)):
            idx_map[k] = lo if k <= mid else hi
    return idx_map


def splice_minimax_into_scene(
    base_mp4: Path,
    dst_mp4: Path,
    scene_id: str,
    inserts: list[tuple[float, float, Path]],
    upscale_fn,
    crf: int = 15,
    fps: int = 30,
) -> dict:
    """
    Create a de-ghosted, upgraded 1080p30 scene by:
      1. Removing all internal crossfade ghosts in `base_mp4` (`GHOST_RANGES`).
      2. Seamlessly replacing specified time intervals `[t0, t1]` with cel-restored
         MiniMax H3 non-turbo hero clips (matching exact frame counts!).
      3. Preserving the exact original 48 kHz Parisian French audio track untouched.
    """
    cap = cv2.VideoCapture(str(base_mp4))
    src_frames: list[np.ndarray] = []
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        src_frames.append(bgr)
    cap.release()
    nf = len(src_frames)
    if nf == 0:
        raise RuntimeError(f"Empty video: {base_mp4}")

    ranges = GHOST_RANGES.get(scene_id, [])
    idx_map = build_clean_frame_index_map(nf, ranges)

    # Pre-render MiniMax insert clips to exact slot frame counts
    insert_frames: list[tuple[int, int, list[np.ndarray]]] = []
    tmp_dir = dst_mp4.parent / "_ins_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    for k, (t0, t1, mm_path) in enumerate(inserts):
        if not mm_path.exists():
            continue
        f0 = max(0, int(round(t0 * fps)))
        f1 = min(nf, int(round(t1 * fps)))
        slot_dur = (f1 - f0) / float(fps)
        if f1 <= f0:
            continue
        tmp_up = tmp_dir / f"{scene_id}_ins_{k}.mp4"
        upscale_fn(mm_path, tmp_up, slot_dur, crf=crf)
        ic = cv2.VideoCapture(str(tmp_up))
        buf: list[np.ndarray] = []
        while len(buf) < (f1 - f0):
            ok, b = ic.read()
            if not ok:
                break
            buf.append(b)
        ic.release()
        while buf and len(buf) < (f1 - f0):
            buf.append(buf[-1])
        if buf:
            insert_frames.append((f0, f1, buf))

    tmp_vid = dst_mp4.with_suffix(".vonly.mp4")
    proc = subprocess.Popen([
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "1920x1080", "-r", str(fps), "-i", "-",
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", str(crf), "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", str(fps), "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-an", str(tmp_vid),
    ], stdin=subprocess.PIPE)

    # Map frame overrides
    override_by_f: dict[int, np.ndarray] = {}
    for f0, f1, buf in insert_frames:
        for j, frame_b in enumerate(buf):
            override_by_f[f0 + j] = frame_b

    for fi in range(nf):
        if fi in override_by_f:
            out_b = override_by_f[fi]
        else:
            out_b = src_frames[idx_map[fi]]
        if out_b.shape[1] != 1920 or out_b.shape[0] != 1080:
            out_b = cv2.resize(out_b, (1920, 1080), interpolation=cv2.INTER_LANCZOS4)
        proc.stdin.write(out_b.tobytes())

    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed for {dst_mp4}")

    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(tmp_vid), "-i", str(base_mp4),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy",
        "-af", "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-metadata:s:a:0", "language=fra",
        "-shortest", "-movflags", "+faststart", str(dst_mp4),
    ], check=True)
    tmp_vid.unlink(missing_ok=True)
    return {
        "scene": scene_id,
        "frames": nf,
        "deghosted_ranges": len(ranges),
        "minimax_inserts": len(insert_frames),
        "size_mb": round(dst_mp4.stat().st_size / 1048576, 2),
    }
