"""
animator_v9.py — 12-Principles Miyazaki-Inspired Acting & Physics Wrapper (V9)
built strictly read-only on top of LiliCinemaRigV8.

Enhancements over V8:
  - Dynamic Wing Modes: "fast", "flutter", "glide" (Miyazaki soaring hold!),
    "brake" (high-amplitude air-brake back-stroke), "clap" (power takeoff burst),
    "rest" (folded softly with subtle quiver).
  - Real Secondary Physics Chain (hat, hat flower, backpack, antennae L/R, collar,
    woven basket pendulum) driven by true acceleration (ax, ay) + wind gusts.
  - Pose-switching anticipation / smear helper so profile <-> 3/4 <-> landing_prep
    transitions feel hand-drawn, lively and grounded instead of popping.
  - Living listening & emotional acting: gaze targeting world objects, pre-speech
    inhale anticipation, irregular biological Poisson blinks, soft concern during
    other characters' dialogue lines.
  - Strict Canonical Integrity: preserves original eyes, hat, proportions, and
    continuous woven basket on forage_reach (zero human features).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
V9_DIR = HERE.parent
PROD_DIR = V9_DIR.parent
V8_DIR = PROD_DIR / "v8"

for _p in (V8_DIR / "rig", V8_DIR / "motion"):
    if _p.exists() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from lili_rig_v8 import (  # noqa: E402
    FPS,
    LiliCinemaRigV8,
    LiliPoseV8,
    Spring1D,
)
from physics_world_v8 import BasketPendulumState  # noqa: E402

PHI = (1.0 + math.sqrt(5.0)) * 0.5
SQRT2 = math.sqrt(2.0)


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(v)))


class WingDriverV9:
    """State-aware wing animation driver supporting true Miyazaki soaring & braking."""

    def __init__(self) -> None:
        self.phase = 0.0
        self.amp_sp = Spring1D(omega=16.0, zeta=0.65, value=18.0)
        self.hz_sp = Spring1D(omega=14.0, zeta=0.70, value=6.2)

    def step(self, mode: str, dt: float, t: float) -> tuple[float, float, float, float]:
        targets = {
            "fast":    (12.2, 26.5),
            "flutter": (6.4,  18.5),
            "glide":   (0.8,   5.2),   # True soaring glide-hold with delicate air tremor!
            "brake":   (8.8,  29.0),   # Strong flaring back-stroke air-brake!
            "clap":    (14.5, 34.0),   # Explosive takeoff power stroke!
            "gentle":  (4.4,  14.5),   # Calm hovering while listening / talking
            "rest":    (0.0,   0.0),
        }
        tgt_hz, tgt_amp = targets.get(mode, (6.2, 18.0))
        hz = max(0.0, self.hz_sp.step(tgt_hz, dt))
        amp = max(0.0, self.amp_sp.step(tgt_amp, dt))

        if mode == "rest" and amp < 1.2:
            # Tiny alive twitch occasionally even when perched
            twitch = 2.0 * math.exp(-((t % 3.7 - 1.4) / 0.08) ** 2)
            return -12.0 + twitch, -8.0 + twitch * 0.6, 0.0, 0.0

        self.phase += hz * dt * math.tau
        if mode == "glide":
            # Wings spread proudly upward in a gentle V dihedral + tiny wind flutter
            w_up = 10.5 + 3.2 * math.sin(t * 9.5 + 0.4 * math.sin(t * 2.1))
            w_lo = 6.2 + 2.4 * math.sin(t * 9.5 - 0.5)
            return w_up, w_lo, -2.5 * math.cos(t * 6.5), 0.14

        ph = self.phase + 0.18 * math.sin(t * 1.3 * PHI)
        w_up = amp * math.sin(ph)
        w_lo = (amp * 0.80) * math.sin(ph - 0.58)
        cam = -4.2 * math.cos(ph) * (amp / 24.0)
        blur = clamp((hz - 5.2) / 7.5 * (0.42 + 0.58 * abs(math.cos(ph))), 0.0, 1.0)
        if mode in ("brake", "clap"):
            blur = max(blur, 0.55 * abs(math.cos(ph)))
        return float(w_up), float(w_lo), float(cam), float(blur)


class SecondaryChainV9:
    """Physically coupled damped spring chain creating believable weight & overlap."""

    def __init__(self, initial_fill: float = 0.15) -> None:
        self.hat_y = Spring1D(omega=12.0, zeta=0.45)
        self.hat_r = Spring1D(omega=10.5, zeta=0.44)
        self.flower_r = Spring1D(omega=14.0, zeta=0.38)
        self.bp_y = Spring1D(omega=11.0, zeta=0.50)
        self.bp_r = Spring1D(omega=9.6, zeta=0.48)
        self.ant_l = Spring1D(omega=13.5, zeta=0.42)
        self.ant_r = Spring1D(omega=12.8, zeta=0.40)
        self.body_tilt = Spring1D(omega=9.5, zeta=0.55)
        self.basket = BasketPendulumState(omega=7.0, zeta=0.34, initial_fill=initial_fill)

    def step(
        self,
        dt: float,
        t: float,
        vx: float,
        vy: float,
        ax: float,
        ay: float,
        target_body_tilt: float,
        torso_lean: float,
        base_ant_l: float,
        base_ant_r: float,
        fill_delta: float = 0.0,
        wind_x: float = 12.0,
    ) -> dict[str, float]:
        bt = self.body_tilt.step(target_body_tilt, dt)
        gust = math.sin(t * 1.45 * PHI) * 0.5 + math.sin(t * 2.35) * 0.5

        hy = clamp(self.hat_y.step(-0.020 * vy - 0.0028 * ay, dt), -16.0, 16.0)
        hr = clamp(self.hat_r.step(-0.28 * (bt + torso_lean) - 0.012 * vx - 0.08 * wind_x * gust, dt), -16.0, 16.0)
        fr = clamp(self.flower_r.step(hr * 1.45 - 0.016 * vx + 2.8 * gust, dt), -24.0, 24.0)
        by = clamp(self.bp_y.step(-0.022 * vy - 0.0030 * ay, dt), -16.0, 16.0)
        br = clamp(self.bp_r.step(-0.32 * (bt + torso_lean) - 0.015 * vx, dt), -16.0, 16.0)

        # Antennae trail behind airspeed & flutter organically with head movement
        al = clamp(self.ant_l.step(base_ant_l - 0.022 * vx - 0.010 * vy + 3.2 * gust, dt), -28.0, 28.0)
        ar = clamp(self.ant_r.step(base_ant_r - 0.020 * vx - 0.010 * vy + 3.6 * math.sin(t * 1.85 + 0.9), dt), -28.0, 28.0)

        b_phys = self.basket.step(ax_px_s2=ax, ay_px_s2=ay, fill_delta=fill_delta, dt=dt)

        return {
            "body_tilt_deg": float(bt),
            "hat_bounce_dy": float(hy),
            "hat_tilt_deg": float(hr),
            "hat_flower_sway_deg": float(fr),
            "backpack_bounce_dy": float(by),
            "backpack_tilt_deg": float(br),
            "ant_l_deg": float(al),
            "ant_r_deg": float(ar),
            "basket_tilt_deg": float(b_phys["basket_tilt_deg"]),
            "basket_dy": float(b_phys["basket_dy"]),
            "pollen_fill": float(b_phys["pollen_fill"]),
        }


def compute_gaze_toward_target(
    lili_xy: tuple[float, float],
    target_xy: tuple[float, float],
    max_norm: float = 0.85,
) -> tuple[float, float]:
    """Normalized bounded eye gaze vector directed smoothly toward a world target."""
    dx = float(target_xy[0]) - float(lili_xy[0])
    dy = float(target_xy[1]) - float(lili_xy[1])
    dist = math.hypot(dx, dy)
    if dist < 1e-3:
        return 0.0, 0.0
    gx = clamp((dx / max(180.0, dist)) * 1.05, -max_norm, max_norm)
    gy = clamp((dy / max(180.0, dist)) * 0.90, -max_norm, max_norm)
    return float(gx), float(gy)


def pose_switch_smear(
    t: float,
    switch_times: list[float],
    half_width_s: float = 0.075,
) -> tuple[float, float]:
    """
    Returns (extra_squash_y, extra_bend_x) pulse around pose-switch moments
    so profile <-> 3/4 <-> landing_prep switches feel snappy and hand-drawn.
    """
    sq = 0.0
    bx = 0.0
    for st in switch_times:
        d = (t - st) / max(1e-4, half_width_s)
        if abs(d) < 2.4:
            p = math.exp(-d * d)
            sq += -0.055 * p
            bx += 7.5 * p * (1.0 if d < 0 else -0.6)
    return float(sq), float(bx)


def pre_speech_inhale(t: float, speech_start_s: float, lead_s: float = 0.24) -> tuple[float, float]:
    """Natural chest inhale & subtle head lift 6–8 frames before Lili begins speaking."""
    peak_t = speech_start_s - lead_s * 0.45
    d = (t - peak_t) / max(0.05, lead_s * 0.55)
    if abs(d) > 2.5:
        return 0.0, 0.0
    p = math.exp(-d * d)
    return float(0.036 * p), float(-4.8 * p)
