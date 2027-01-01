#!/usr/bin/env python3
"""
animation_cadence_v13.py — 12 Principles of Traditional 2D Animation,
Hybrid On-1s / On-2s / On-3s Cel Exposure Scheduling, Exposure-Hold 30fps CFR Encoding,
and SPEC §4.3/§7 Retention Policy for L'Abeille Voyageuse V13.
"""

from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

V13_DIR = Path(__file__).resolve().parents[1]
if str(V13_DIR) not in sys.path:
    sys.path.insert(0, str(V13_DIR))

from qa.qa_v13_suite import compute_non_rigid_cel_metrics

FPS = 30
WIDTH = 1920
HEIGHT = 1080


# ---------------------------------------------------------------------------
# 12 Principles Math & Easing Curves
# ---------------------------------------------------------------------------
def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if x < lo else (hi if x > hi else x)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def smoothstep(t: float) -> float:
    t = clamp(t)
    return t * t * (3.0 - 2.0 * t)


def smootherstep(t: float) -> float:
    t = clamp(t)
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def ease_in_cubic(t: float) -> float:
    t = clamp(t)
    return t * t * t


def ease_out_cubic(t: float) -> float:
    t = 1.0 - clamp(t)
    return 1.0 - t * t * t


def ease_in_out_cubic(t: float) -> float:
    t = clamp(t)
    if t < 0.5:
        return 4.0 * t * t * t
    return 1.0 - ((-2.0 * t + 2.0) ** 3) / 2.0


def ease_out_back(t: float, s: float = 1.70158) -> float:
    t = clamp(t) - 1.0
    return 1.0 + (s + 1.0) * (t ** 3) + s * (t ** 2)


def damped_spring(t_since: float, freq_hz: float = 2.4, decay: float = 3.2) -> float:
    """Damped cosine oscillation starting at 1.0 (for impact bounce / rebound)."""
    if t_since < 0.0:
        return 0.0
    return math.exp(-decay * t_since) * math.cos(2.0 * math.pi * freq_hz * t_since)


def impact_dip_curve(t_s: float, t_impact: float, dip_px: float = 22.0, settle_time: float = 1.4) -> float:
    """
    Physical petal deflection when Lili lands:
    rapid downward deflection at impact, damped bounce, then resting static weight sag.
    """
    if t_s < t_impact:
        return 0.0
    dt = t_s - t_impact
    # Static sag after settling (~55% of peak impact dip)
    static_sag = dip_px * 0.58
    # Overshoot wave on impact
    attack = 1.0 - math.exp(-dt * 18.0)
    osc = math.exp(-dt * 3.8) * math.sin(2.0 * math.pi * 2.2 * dt) * (dip_px * 0.48)
    return static_sag * attack + osc


def rebound_curve(t_s: float, t_takeoff: float, initial_dip: float = 13.0) -> float:
    """
    Elastic rebound when Lili pushes off a petal:
    brief downward push-off anticipation, then upward spring snap-back and damped oscillation.
    """
    if t_s < t_takeoff - 0.18:
        return initial_dip
    if t_s < t_takeoff:
        # Anticipation push down
        u = (t_s - (t_takeoff - 0.18)) / 0.18
        return initial_dip + 7.0 * math.sin(u * math.pi * 0.5)
    dt = t_s - t_takeoff
    return (initial_dip + 5.0) * math.exp(-dt * 3.4) * math.cos(2.0 * math.pi * 2.6 * dt)


def cubic_bezier_pt(
    p0: Tuple[float, float],
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    p3: Tuple[float, float],
    t: float,
) -> Tuple[float, float]:
    t = clamp(t)
    mt = 1.0 - t
    x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
    y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
    return (x, y)


def cubic_bezier_tangent(
    p0: Tuple[float, float],
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    p3: Tuple[float, float],
    t: float,
) -> Tuple[float, float]:
    t = clamp(t)
    mt = 1.0 - t
    dx = 3 * mt**2 * (p1[0] - p0[0]) + 6 * mt * t * (p2[0] - p1[0]) + 3 * t**2 * (p3[0] - p2[0])
    dy = 3 * mt**2 * (p1[1] - p0[1]) + 6 * mt * t * (p2[1] - p1[1]) + 3 * t**2 * (p3[1] - p2[1])
    return (dx, dy)


def impact_squash_stretch(
    t_s: float,
    t_impact: float,
    duration: float = 0.45,
    max_squash: float = 0.08,
) -> Tuple[float, float]:
    """Volume-preserving squash & stretch around landing/takeoff impulse."""
    dt = t_s - t_impact
    if dt < 0.0 or dt > duration:
        return (1.0, 1.0)
    u = dt / duration
    # Squash down first, slight stretch rebound, settle to 1.0
    sy = 1.0 - max_squash * math.sin(u * math.pi * 2.0) * (1.0 - u)
    sx = 1.0 / max(0.85, sy)
    return (sx, sy)


def cel_blink_state(frame_idx: int, blink_starts: Sequence[int]) -> str:
    """
    Traditional cel blink timing (2f closing/half, 2f closed, 3f opening -> 7f total):
      offset 0, 1 -> 'half'
      offset 2, 3 -> 'closed'
      offset 4, 5, 6 -> 'half'
    """
    for bs in blink_starts:
        d = frame_idx - bs
        if d in (0, 1):
            return "half"
        if d in (2, 3):
            return "closed"
        if d in (4, 5, 6):
            return "half"
    return "open"


# ---------------------------------------------------------------------------
# Hybrid Cadence Exposure Scheduler (On-1s / On-2s / On-3s -> 30fps CFR)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ExposureDrawing:
    draw_idx: int
    start_frame: int
    hold_frames: int
    cadence_step: int
    t_s: float
    is_key: bool


def build_hybrid_schedule(
    frame_count: int,
    cadence_fn: Callable[[int], int],
    key_fractions: Sequence[float] = (0.0, 0.18, 0.36, 0.54, 0.72, 0.88, 1.0),
) -> List[ExposureDrawing]:
    """
    Build deterministic list of unique cel drawings with integer exposure holds
    summing strictly to `frame_count` at 30fps.
    """
    schedule: List[ExposureDrawing] = []
    f = 0
    draw_idx = 0
    while f < frame_count:
        step = max(1, min(3, int(cadence_fn(f))))
        hold = min(step, frame_count - f)
        schedule.append(
            ExposureDrawing(
                draw_idx=draw_idx,
                start_frame=f,
                hold_frames=hold,
                cadence_step=step,
                t_s=f / float(FPS),
                is_key=False,
            )
        )
        f += hold
        draw_idx += 1

    # Mark nearest drawings to key_fractions as key poses
    if schedule:
        n_d = len(schedule)
        key_indices = {min(n_d - 1, max(0, int(round(kf * (n_d - 1))))) for kf in key_fractions}
        schedule = [
            ExposureDrawing(
                draw_idx=d.draw_idx,
                start_frame=d.start_frame,
                hold_frames=d.hold_frames,
                cadence_step=d.cadence_step,
                t_s=d.t_s,
                is_key=(d.draw_idx in key_indices),
            )
            for d in schedule
        ]
    return schedule


def default_cadence_for_shot(shot_id: str, cadence_desc: str, frame_count: int) -> Callable[[int], int]:
    """Return per-frame drawing step (1, 2, or 3) honoring SPEC §4.3 hybrid cadence."""
    low = cadence_desc.lower()
    # Explicit hybrid shot choreographies for pilot & key shots
    if shot_id == "S06_P01":
        # Fast brake flight (On-1s) -> petal contact/balance/bounce (On-2s)
        split = int(round(2.4 * FPS))
        return lambda f: 1 if f < split else 2
    if shot_id == "S06_P03":
        # Careful foraging (On-2s) -> takeoff push, fast flight & petal rebound (On-1s)
        split = int(round(5.4 * FPS))
        return lambda f: 2 if f < split else 1
    if shot_id == "S05_P02":
        # Quiet wonder contemplation (On-3s) except during speech "Wow..." (On-2s)
        sp_s, sp_e = int(round(1.2 * FPS)), int(round(2.4 * FPS))
        return lambda f: 2 if sp_s <= f <= sp_e else 3
    if shot_id == "S19_P01":
        # Sleep breathing (On-3s) -> waking & following firefly (On-2s)
        split = int(round(2.6 * FPS))
        return lambda f: 3 if f < split else 2
    if shot_id == "S19_P02":
        # Lantern ignite & dialogue (On-2s) -> star gaze contemplation (On-3s)
        return lambda f: 2 if f < int(round(8.2 * FPS)) else 3
    if shot_id == "S23_P01":
        # Silky 30fps vertical credits scroll on On-1s
        return lambda f: 1

    if "on-1s" in low and "on-2s" not in low:
        return lambda f: 1
    if "on-3s" in low and "on-2s" not in low and "on-1s" not in low:
        return lambda f: 3
    if "on-2s" in low and "on-3s" in low:
        return lambda f: 2 if (f < int(frame_count * 0.75)) else 3
    if "on-2s" in low and "on-1s" in low:
        return lambda f: 1 if (f < int(frame_count * 0.35)) else 2
    return lambda f: 2


# ---------------------------------------------------------------------------
# Shot Directory Management, QA Pre-Purge Gate & Exposure-Hold MP4 Encoder
# ---------------------------------------------------------------------------
def prepare_shot_dirs(shot_dir: Path) -> Dict[str, Path]:
    dirs = {
        "root": shot_dir,
        "keys": shot_dir / "02_keys",
        "rough": shot_dir / "03_rough",
        "inbetweens": shot_dir / "04_inbetweens",
        "clean": shot_dir / "05_clean_color",
        "bg": shot_dir / "06_bg",
        "comp": shot_dir / "07_comp",
    }
    for k, p in dirs.items():
        if k != "root":
            p.mkdir(parents=True, exist_ok=True)
    return dirs


def verify_non_rigid_before_prune(clean_dir: Path) -> Dict[str, Any]:
    """
    Run SPEC §4.3 anti-PNG-translation check on 05_clean_color/ BEFORE pruning.
    Asserts max(1 - IoU_corps_recale) >= 0.035 and max(contour_rms_px) >= 3.0.
    """
    clean_pngs = sorted(clean_dir.glob("*.png"))
    if len(clean_pngs) < 2:
        raise RuntimeError(f"Insufficient clean cel frames in {clean_dir}: {len(clean_pngs)}")

    step = max(1, (len(clean_pngs) - 1) // 6)
    sampled = clean_pngs[::step]
    if clean_pngs[-1] not in sampled:
        sampled.append(clean_pngs[-1])

    best_iou_diff = 0.0
    best_rms = 0.0
    pair_best = ("", "")
    for i in range(len(sampled)):
        for j in range(i + 1, len(sampled)):
            pa, pb = sampled[i], sampled[j]
            try:
                ra = Path(os.path.relpath(pa))
                rb = Path(os.path.relpath(pb))
                if not str(ra).startswith("..") and all(ord(c) < 128 for c in str(ra)):
                    pa, pb = ra, rb
            except Exception:
                pass
            m = compute_non_rigid_cel_metrics(pa, pb)
            if m["one_minus_iou"] > best_iou_diff:
                best_iou_diff = m["one_minus_iou"]
                pair_best = (sampled[i].name, sampled[j].name)
            if m["contour_rms_px"] > best_rms:
                best_rms = m["contour_rms_px"]

    passed = (best_iou_diff >= 0.035) and (best_rms >= 3.0)
    res = {
        "total_unique_cels": len(clean_pngs),
        "sampled_count": len(sampled),
        "max_1_minus_iou": best_iou_diff,
        "max_contour_rms_px": best_rms,
        "best_pair": list(pair_best),
        "pass": passed,
    }
    if not passed:
        raise RuntimeError(
            f"Anti-PNG-translation QA FAILED on {clean_dir}: {res}"
        )
    return res


def prune_transient_shot_frames(
    shot_dir: Path,
    keep_clean_indices: Optional[Sequence[int]] = None,
) -> Dict[str, int]:
    """
    SPEC §4.3 / §7 retention policy:
      Keep permanently: 01_layout.png, 02_keys/, representative key/extreme 05_clean_color/ (>=6 frames),
                        06_bg/, shot.mp4.
      Prune transient PNGs: 04_inbetweens/, intermediate 05_clean_color/, 07_comp/ (and keep 3 key roughs in 03_rough/).
    """
    removed = 0
    inb_dir = shot_dir / "04_inbetweens"
    if inb_dir.exists():
        for p in inb_dir.glob("*.png"):
            p.unlink(missing_ok=True)
            removed += 1

    comp_dir = shot_dir / "07_comp"
    if comp_dir.exists():
        for p in comp_dir.glob("*.png"):
            p.unlink(missing_ok=True)
            removed += 1

    clean_dir = shot_dir / "05_clean_color"
    if clean_dir.exists():
        all_clean = sorted(clean_dir.glob("*.png"))
        if len(all_clean) > 8:
            if keep_clean_indices:
                keep_set = {all_clean[min(len(all_clean) - 1, max(0, i))] for i in keep_clean_indices}
            else:
                keep_set = set()
            # Ensure at least 7 evenly spaced frames remain for qa_v13_suite.py --stage m4
            step = max(1, (len(all_clean) - 1) // 6)
            for idx in range(0, len(all_clean), step):
                keep_set.add(all_clean[idx])
            keep_set.add(all_clean[0])
            keep_set.add(all_clean[-1])
            for p in all_clean:
                if p not in keep_set:
                    p.unlink(missing_ok=True)
                    removed += 1

    rough_dir = shot_dir / "03_rough"
    if rough_dir.exists():
        all_rough = sorted(rough_dir.glob("*.png"))
        if len(all_rough) > 4:
            keep_r = {all_rough[0], all_rough[len(all_rough) // 2], all_rough[-1]}
            for p in all_rough:
                if p not in keep_r:
                    p.unlink(missing_ok=True)
                    removed += 1
    return {"pruned_png_count": removed}


def encode_shot_from_comp_frames(
    comp_frame_paths_per_exposure: List[Tuple[Path, int]],
    out_mp4: Path,
    total_frames: int,
) -> None:
    """
    Encode exact 1920x1080 30/1 FPS CFR H.264 bt709 video by repeating each composited
    drawing `hold_frames` times directly into ffmpeg rawvideo pipe (ZERO frame blending!).
    """
    import cv2
    import numpy as np

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    tmp_mp4 = out_mp4.with_name(f".{out_mp4.name}.{os.getpid()}.tmp.mp4")

    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        f"{WIDTH}x{HEIGHT}",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-an",
        "-c:v",
        "libx264",
        "-profile:v",
        "high",
        "-level",
        "4.0",
        "-pix_fmt",
        "yuv420p",
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-r",
        str(FPS),
        "-fps_mode",
        "cfr",
        "-crf",
        "17",
        "-preset",
        "medium",
        "-movflags",
        "+faststart",
        str(tmp_mp4),
    ]

    written = 0
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    try:
        for img_path, hold in comp_frame_paths_per_exposure:
            buf = np.fromfile(str(img_path), dtype=np.uint8)
            bgr = cv2.imdecode(buf, cv2.IMREAD_COLOR)
            if bgr is None:
                raise RuntimeError(f"Failed to read composited frame: {img_path}")
            if bgr.shape[1] != WIDTH or bgr.shape[0] != HEIGHT:
                bgr = cv2.resize(bgr, (WIDTH, HEIGHT), interpolation=cv2.INTER_AREA)
            raw = bgr.tobytes()
            for _ in range(hold):
                proc.stdin.write(raw)
                written += 1
        proc.stdin.close()
        rc = proc.wait(timeout=300)
        if rc != 0:
            raise RuntimeError(f"ffmpeg failed encoding {out_mp4} (rc={rc})")
        if written != total_frames:
            raise RuntimeError(f"Frame count mismatch on {out_mp4}: wrote {written} != {total_frames}")
    finally:
        if proc.poll() is None:
            proc.kill()

    os.replace(tmp_mp4, out_mp4)
