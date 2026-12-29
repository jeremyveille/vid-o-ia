"""
micro_v8.py — 7 Organic Microanimation Generators for Lili V8.

Implements:
  1. micro_breath      — non-periodic multi-harmonic thorax expansion
  2. micro_blink       — stochastic-seeded Poisson/gamma-spaced 2f/2f/3f cel blinks
                         (blink_interval_std >= 0.35s, NEVER uniform 3.0s intervals)
  3. micro_gaze        — saccadic darts + fixation holds inside <= 3.5px eye socket
  4. micro_antennae    — independent L/R Spring1D twitches + wind response
  5. micro_head_tilt   — subtle inquisitive non-periodic head adjustments
  6. micro_posture     — gentle weight shifts while perched/listening
  7. micro_accessories — coupled Spring1D lag across hat, flower, backpack, basket, lantern
"""
from __future__ import annotations

import math
import random
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
V8_ROOT = HERE.parent
RIG_DIR = V8_ROOT / "rig"
if str(RIG_DIR) not in sys.path:
    sys.path.insert(0, str(RIG_DIR))

from lili_rig_v8 import Spring1D, cel_blink_curve  # noqa: E402

PHI = (1.0 + math.sqrt(5.0)) * 0.5
SQRT2 = math.sqrt(2.0)
SQRT3 = math.sqrt(3.0)


@dataclass
class MicroLifeFrame:
    frame_idx: int
    breath: float = 0.0
    blink_amt: float = 0.0
    gaze_x: float = 0.0
    gaze_y: float = 0.0
    is_saccade: bool = False
    ant_l_deg: float = 0.0
    ant_r_deg: float = 0.0
    ant_l_flex: float = 0.0
    ant_r_flex: float = 0.0
    head_tilt_deg: float = 0.0
    head_nod_deg: float = 0.0
    pelvis_dx: float = 0.0
    pelvis_dy: float = 0.0
    torso_lean_deg: float = 0.0
    squash_y: float = 1.0
    hat_bounce_dy: float = 0.0
    hat_tilt_deg: float = 0.0
    hat_flower_sway_deg: float = 0.0
    backpack_bounce_dy: float = 0.0
    backpack_tilt_deg: float = 0.0
    basket_tilt_deg: float = 0.0
    basket_dy: float = 0.0
    lantern_swing_deg: float = 0.0


def micro_breath(
    n_frames: int,
    fps: float = 30.0,
    rate_hz: float = 0.36,
    amp: float = 1.0,
    seed: int = 101,
) -> list[float]:
    """
    Non-periodic multi-harmonic thorax breathing curve in [-1.2*amp, +1.2*amp].
    Uses incommensurate frequency ratios (1.0, sqrt(2)*0.53, phi*0.29) so it
    never repeats as a mechanical sine loop.
    """
    rng = random.Random(seed)
    p1 = rng.uniform(0.0, math.tau)
    p2 = rng.uniform(0.0, math.tau)
    p3 = rng.uniform(0.0, math.tau)
    w1 = math.tau * max(0.08, rate_hz)
    w2 = w1 * (SQRT2 * 0.53)
    w3 = w1 * (PHI * 0.29)
    out: list[float] = []
    for i in range(max(0, int(n_frames))):
        t = i / float(fps)
        # Asymmetric inhale/exhale shaping via gentle harmonic mix
        v = (
            0.68 * math.sin(w1 * t + p1)
            + 0.22 * math.sin(w2 * t + p2)
            + 0.14 * math.cos(w3 * t + p3)
            + 0.08 * math.sin(2.0 * w1 * t + p1 + 0.4)
        )
        out.append(float(v * amp))
    return out


def _snap_outside_saccade(
    t_sec: float,
    n_frames: int,
    fps: float,
    suppress_mask: list[bool] | None,
) -> float | None:
    idx = int(round(t_sec * fps))
    if not (suppress_mask and 0 <= idx < len(suppress_mask) and suppress_mask[idx]):
        return float(t_sec)
    for off in range(2, 11):
        for cand_idx in (idx + off, idx - off):
            if 0 <= cand_idx < n_frames and not suppress_mask[cand_idx]:
                return float(cand_idx / float(fps))
    return None


def _draw_poisson_centers(
    n_frames: int,
    fps: float,
    mean_interval_s: float,
    suppress_mask: list[bool] | None,
    rng: random.Random,
) -> list[float]:
    total_s = max(0.0, (n_frames - 1) / float(fps))
    centers: list[float] = []
    t_cur = rng.uniform(0.24, min(1.10, max(0.45, mean_interval_s * 0.48)))
    lam = 1.0 / max(0.60, mean_interval_s - 0.70)

    while t_cur < total_s - 0.15:
        snapped = _snap_outside_saccade(t_cur, n_frames, fps, suppress_mask)
        if snapped is not None and 0.10 <= snapped < total_s - 0.15:
            if not centers or (snapped - centers[-1]) >= 0.30:
                centers.append(snapped)

        if rng.random() < 0.22:
            dt = rng.uniform(0.40, 0.70)
        else:
            dt = 0.75 + min(3.4, rng.expovariate(lam))
        t_cur += dt

    return centers


def micro_blink(
    n_frames: int,
    fps: float = 30.0,
    mean_interval_s: float = 2.35,
    seed: int = 202,
    suppress_mask: list[bool] | None = None,
) -> dict[str, Any]:
    """
    Stochastic-seeded Poisson/exponential-spaced 2f-close / 2f-hold / 3f-open
    cel blinks. Guarantees non-uniform spacing (blink_interval_std >= 0.35 s)
    across any arbitrary seed whenever >= 2 intervals exist (n_frames >= 105),
    and suppresses blinks mid-saccade when `suppress_mask` is provided.
    """
    rng = random.Random(seed)
    total_s = max(0.0, (n_frames - 1) / float(fps))
    min_std_req = 0.35

    def _calc_std(ctrs: list[float]) -> tuple[list[float], float]:
        ivs = [ctrs[k + 1] - ctrs[k] for k in range(len(ctrs) - 1)]
        if len(ivs) >= 2:
            return ivs, float(np.std(ivs))
        if len(ivs) == 1:
            return ivs, float(abs(ivs[0] - mean_interval_s))
        return ivs, 0.0

    best_centers: list[float] = []
    best_std = -1.0

    # Resample with the seeded RNG until Poisson intervals meet natural std >= 0.35s
    max_attempts = 40 if n_frames >= 105 else 1
    for _ in range(max_attempts):
        ctrs = _draw_poisson_centers(n_frames, fps, mean_interval_s, suppress_mask, rng)
        ivs, std_val = _calc_std(ctrs)
        if std_val > best_std:
            best_std = std_val
            best_centers = ctrs
        if n_frames < 105:
            break
        if len(ivs) >= 2 and std_val >= 0.38:
            best_centers = ctrs
            best_std = std_val
            break

    # Deterministic seeded asymmetric fallback if clip is tight (e.g. 105..140 frames)
    if n_frames >= 105 and (len(best_centers) < 3 or best_std < min_std_req):
        for _ in range(24):
            c0 = rng.uniform(0.24, min(0.65, total_s * 0.22))
            c1 = c0 + rng.uniform(0.42, 0.68)
            c2 = max(c1 + 1.45, total_s - rng.uniform(0.20, 0.55))
            cand = []
            for tc in (c0, c1, c2):
                if tc < total_s - 0.15:
                    sn = _snap_outside_saccade(tc, n_frames, fps, suppress_mask)
                    if sn is not None and (not cand or sn - cand[-1] >= 0.32):
                        cand.append(sn)
            ivs, std_val = _calc_std(cand)
            if len(ivs) >= 2 and std_val >= min_std_req:
                best_centers = cand
                best_std = std_val
                break

    centers = sorted(best_centers)
    values: list[float] = []
    for i in range(max(0, int(n_frames))):
        t = i / float(fps)
        val = cel_blink_curve(t, centers, fps=fps)
        if suppress_mask and i < len(suppress_mask) and suppress_mask[i]:
            val = 0.0
        values.append(float(max(0.0, min(1.0, val))))

    intervals, interval_std = _calc_std(centers)
    return {
        "values": values,
        "blink_centers_s": [round(c, 4) for c in centers],
        "intervals_s": [round(iv, 4) for iv in intervals],
        "blink_interval_std_s": round(interval_std, 4),
    }


def micro_gaze(
    n_frames: int,
    fps: float = 30.0,
    base_xy: tuple[float, float] = (0.0, 0.0),
    amp: float = 0.65,
    seed: int = 303,
) -> dict[str, Any]:
    """
    Saccadic eye darts (2-3 frames) alternating with fixation holds inside
    the <= 3.5px socket (normalized vector magnitude <= 1.0).
    Returns `gaze_x`, `gaze_y`, and `is_saccade` per frame.
    """
    rng = random.Random(seed)
    n = max(0, int(n_frames))
    gx_arr = [0.0] * n
    gy_arr = [0.0] * n
    sacc_arr = [False] * n
    if n == 0:
        return {"gaze_x": gx_arr, "gaze_y": gy_arr, "is_saccade": sacc_arr}

    def _clamp_vec(x: float, y: float) -> tuple[float, float]:
        mag = math.hypot(x, y)
        if mag > 1.0:
            return x / mag, y / mag
        return x, y

    cur_x, cur_y = _clamp_vec(base_xy[0], base_xy[1])
    i = 0
    while i < n:
        hold_f = int(round(rng.uniform(0.40, 1.55) * fps))
        hold_end = min(n, i + max(6, hold_f))
        for k in range(i, hold_end):
            # Subtle micro-drift during fixation hold
            t = k / float(fps)
            dx = 0.035 * amp * math.sin(t * 2.1 + 0.3)
            dy = 0.025 * amp * math.cos(t * 1.7 + 1.1)
            gx_arr[k], gy_arr[k] = _clamp_vec(cur_x + dx, cur_y + dy)
            sacc_arr[k] = False

        if hold_end >= n:
            break

        # Pick next saccade target
        ang = rng.uniform(0.0, math.tau)
        rad = rng.uniform(0.18, 0.85) * amp
        nxt_x, nxt_y = _clamp_vec(base_xy[0] + math.cos(ang) * rad, base_xy[1] + math.sin(ang) * rad * 0.65)
        sacc_f = rng.choice((2, 3))
        sacc_end = min(n, hold_end + sacc_f)
        for s_idx, k in enumerate(range(hold_end, sacc_end)):
            u = (s_idx + 1) / float(max(1, sacc_end - hold_end))
            u_e = u * u * (3.0 - 2.0 * u)
            gx_arr[k], gy_arr[k] = _clamp_vec(cur_x + (nxt_x - cur_x) * u_e, cur_y + (nxt_y - cur_y) * u_e)
            sacc_arr[k] = True
        cur_x, cur_y = nxt_x, nxt_y
        i = sacc_end

    return {"gaze_x": gx_arr, "gaze_y": gy_arr, "is_saccade": sacc_arr}


def micro_antennae(
    n_frames: int,
    fps: float = 30.0,
    wind_strength: float = 0.35,
    base_l_deg: float = 0.0,
    base_r_deg: float = 0.0,
    seed: int = 404,
) -> dict[str, list[float]]:
    """
    Independent Left / Right antennae twitches + wind response via asymmetric Spring1D.
    """
    rng = random.Random(seed)
    dt = 1.0 / float(fps)
    sp_l = Spring1D(omega=14.5, zeta=0.48, value=base_l_deg)
    sp_r = Spring1D(omega=13.2, zeta=0.51, value=base_r_deg)
    ant_l_deg: list[float] = []
    ant_r_deg: list[float] = []
    ant_l_flex: list[float] = []
    ant_r_flex: list[float] = []

    twitch_l, twitch_r = 0.0, 0.0
    timer_l = rng.uniform(0.2, 0.9)
    timer_r = rng.uniform(0.35, 1.1)

    for i in range(max(0, int(n_frames))):
        t = i * dt
        timer_l -= dt
        timer_r -= dt
        if timer_l <= 0.0:
            twitch_l = rng.uniform(-5.5, 6.2)
            timer_l = rng.uniform(0.32, 1.35)
        else:
            twitch_l *= 0.86
        if timer_r <= 0.0:
            twitch_r = rng.uniform(-5.0, 5.8)
            timer_r = rng.uniform(0.28, 1.45)
        else:
            twitch_r *= 0.86

        gust = wind_strength * (
            2.8 * math.sin(t * 2.1 * SQRT2 + 0.4)
            + 1.6 * math.cos(t * 3.7 * PHI + 1.2)
        )
        tgt_l = base_l_deg + gust + twitch_l + 1.3 * math.sin(t * 1.9 + 0.7)
        tgt_r = base_r_deg + gust * 0.92 + twitch_r + 1.3 * math.cos(t * 2.3 + 1.9)

        val_l = sp_l.step(tgt_l, dt)
        val_r = sp_r.step(tgt_r, dt)
        ant_l_deg.append(float(val_l))
        ant_r_deg.append(float(val_r))
        ant_l_flex.append(float(max(-8.0, min(8.0, -0.35 * sp_l.v * 0.15 + gust * 0.45))))
        ant_r_flex.append(float(max(-8.0, min(8.0, -0.35 * sp_r.v * 0.15 + gust * 0.45))))

    return {
        "ant_l_deg": ant_l_deg,
        "ant_r_deg": ant_r_deg,
        "ant_l_flex": ant_l_flex,
        "ant_r_flex": ant_r_flex,
    }


def micro_head_tilt(
    n_frames: int,
    fps: float = 30.0,
    base_tilt: float = 0.0,
    base_nod: float = 0.0,
    amp: float = 1.0,
    seed: int = 505,
) -> dict[str, list[float]]:
    """Subtle non-periodic inquisitive head micro-tilts & listening nods."""
    rng = random.Random(seed)
    p1 = rng.uniform(0.0, math.tau)
    p2 = rng.uniform(0.0, math.tau)
    p3 = rng.uniform(0.0, math.tau)
    tilts: list[float] = []
    nods: list[float] = []
    for i in range(max(0, int(n_frames))):
        t = i / float(fps)
        dtilt = amp * (1.8 * math.sin(t * 0.72 + p1) + 0.95 * math.cos(t * 1.13 * SQRT2 + p2))
        dnod = amp * (1.3 * math.sin(t * 0.89 * PHI + p3) + 0.70 * math.sin(t * 1.95 + p1))
        tilts.append(float(base_tilt + dtilt))
        nods.append(float(base_nod + dnod))
    return {"head_tilt_deg": tilts, "head_nod_deg": nods}


def micro_posture(
    n_frames: int,
    fps: float = 30.0,
    amp: float = 1.0,
    seed: int = 606,
) -> dict[str, list[float]]:
    """Subtle organic weight shifts while perched or listening."""
    rng = random.Random(seed)
    p1 = rng.uniform(0.0, math.tau)
    p2 = rng.uniform(0.0, math.tau)
    dx_list: list[float] = []
    dy_list: list[float] = []
    lean_list: list[float] = []
    squash_list: list[float] = []
    for i in range(max(0, int(n_frames))):
        t = i / float(fps)
        dx = amp * (2.6 * math.sin(t * 0.55 + p1) + 1.1 * math.cos(t * 0.87 * SQRT2 + p2))
        dy = amp * (1.8 * math.sin(t * 0.78 * PHI + p2) + 0.7 * math.cos(t * 1.45 + p1))
        lean = amp * (1.4 * math.sin(t * 0.55 + p1 - 0.35))
        sq = 1.0 + amp * 0.008 * math.sin(t * 0.78 * PHI + p2 - 0.4)
        dx_list.append(float(dx))
        dy_list.append(float(dy))
        lean_list.append(float(lean))
        squash_list.append(float(sq))
    return {
        "pelvis_dx": dx_list,
        "pelvis_dy": dy_list,
        "torso_lean_deg": lean_list,
        "squash_y": squash_list,
    }


def micro_accessories(
    body_dx: list[float],
    body_dy: list[float],
    body_tilt_deg: list[float],
    fps: float = 30.0,
    wind_strength: float = 0.25,
    seed: int = 707,
) -> dict[str, list[float]]:
    """
    Coupled Spring1D follow-through lag across all 5 canonical accessories:
      hat, hat_flower, backpack, basket, lantern.
    Each uses distinct natural frequency and damping so motion ripples sequentially (1-5f lag).
    """
    n = len(body_dx)
    dt = 1.0 / float(fps)
    sp_hat_y = Spring1D(omega=13.0, zeta=0.52)
    sp_hat_r = Spring1D(omega=11.5, zeta=0.50)
    sp_flw = Spring1D(omega=16.0, zeta=0.42)
    sp_bp_y = Spring1D(omega=12.0, zeta=0.55)
    sp_bp_r = Spring1D(omega=10.5, zeta=0.54)
    sp_bsk_r = Spring1D(omega=7.2, zeta=0.38)
    sp_bsk_y = Spring1D(omega=10.8, zeta=0.52)
    sp_lan_r = Spring1D(omega=6.2, zeta=0.32)

    out: dict[str, list[float]] = {
        "hat_bounce_dy": [],
        "hat_tilt_deg": [],
        "hat_flower_sway_deg": [],
        "backpack_bounce_dy": [],
        "backpack_tilt_deg": [],
        "basket_tilt_deg": [],
        "basket_dy": [],
        "lantern_swing_deg": [],
    }
    rng = random.Random(seed)
    ph = rng.uniform(0.0, math.tau)

    prev_vx = 0.0
    prev_vy = 0.0
    for i in range(n):
        t = i * dt
        dx_prev = body_dx[i - 1] if i > 0 else body_dx[0]
        dy_prev = body_dy[i - 1] if i > 0 else body_dy[0]
        vx = (body_dx[i] - dx_prev) / dt
        vy = (body_dy[i] - dy_prev) / dt
        ax = (vx - prev_vx) / dt
        ay = (vy - prev_vy) / dt
        prev_vx, prev_vy = vx, vy

        # Clamp impulse spikes from frame 0 transitions
        ax_c = max(-900.0, min(900.0, ax))
        ay_c = max(-900.0, min(900.0, ay))
        tilt = body_tilt_deg[i] if i < len(body_tilt_deg) else 0.0
        wind = wind_strength * (3.0 * math.sin(t * 2.3 + ph) + 1.7 * math.cos(t * 3.9 * SQRT2))

        hat_dy = sp_hat_y.step(-0.018 * vy - 0.002 * ay_c, dt)
        hat_r = sp_hat_r.step(-0.22 * tilt - 0.012 * vx, dt)
        flw_r = sp_flw.step(hat_r * 1.35 + wind * 1.9 - 0.016 * vx, dt)
        bp_dy = sp_bp_y.step(-0.020 * vy - 0.002 * ay_c, dt)
        bp_r = sp_bp_r.step(-0.28 * tilt - 0.014 * vx, dt)
        bsk_r = sp_bsk_r.step(-0.35 * tilt - 0.018 * ax_c - 0.015 * vx, dt)
        bsk_y = sp_bsk_y.step(-0.016 * vy, dt)
        lan_r = sp_lan_r.step(-0.42 * tilt - 0.022 * ax_c - 0.018 * vx + wind * 0.8, dt)

        out["hat_bounce_dy"].append(float(max(-16.0, min(16.0, hat_dy))))
        out["hat_tilt_deg"].append(float(max(-14.0, min(14.0, hat_r))))
        out["hat_flower_sway_deg"].append(float(max(-22.0, min(22.0, flw_r))))
        out["backpack_bounce_dy"].append(float(max(-16.0, min(16.0, bp_dy))))
        out["backpack_tilt_deg"].append(float(max(-14.0, min(14.0, bp_r))))
        out["basket_tilt_deg"].append(float(max(-26.0, min(26.0, bsk_r))))
        out["basket_dy"].append(float(max(-14.0, min(14.0, bsk_y))))
        out["lantern_swing_deg"].append(float(max(-30.0, min(30.0, lan_r))))

    return out


MICRO_GENERATORS = {
    "micro_breath": micro_breath,
    "micro_blink": micro_blink,
    "micro_gaze": micro_gaze,
    "micro_antennae": micro_antennae,
    "micro_head_tilt": micro_head_tilt,
    "micro_posture": micro_posture,
    "micro_accessories": micro_accessories,
}
