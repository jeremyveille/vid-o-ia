"""
locomotion_v8.py — 12 Reusable Locomotion Generators for Lili V8.

All 12 required locomotion generators:
  1. hover_natural    2. fly_slow        3. fly_fast
  4. takeoff          5. landing         6. accelerate
  7. brake            8. turn_bank       9. walk
 10. run             11. stumble_recover 12. rest_idle

Each generator builds explicit KeyPose / BreakdownPose milestones, C2-smooth
HermiteArc paths (max_jerk <= 2.5 px/frame^3), Spring1D overlap/follow-through,
velocity-driven volume-preserving squash & stretch, staggered head-lead phases,
and On-1s wing cadence with directional aerodynamic smear veil.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
V8_ROOT = HERE.parent
RIG_DIR = V8_ROOT / "rig"
for _p in (HERE, RIG_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from lili_rig_v8 import LiliPoseV8, Spring1D  # noqa: E402
from scheduler_v8 import (  # noqa: E402
    BreakdownPose,
    HermiteArc,
    KeyPose,
    MotionClip,
    velocity_squash_stretch,
)

PHI = (1.0 + math.sqrt(5.0)) * 0.5
SQRT2 = math.sqrt(2.0)


def _wing_cycle(
    t: float,
    cadence_hz: float,
    amp_deg: float,
    phase0: float = 0.0,
) -> tuple[float, float, float, float]:
    """
    Non-periodic organic wing flap cycle (upper/lower phase lag + camber + smear veil).
    Returns (wing_up_deg, wing_lo_deg, wing_camber, wing_blur).
    """
    w = math.tau * max(1.5, cadence_hz)
    # Slight irrational phase drift prevents exact robotic repetition
    ph = w * t + phase0 + 0.25 * math.sin(t * 1.3 * PHI)
    stroke_up = math.sin(ph)
    # Lower wing trails upper wing by ~32 deg (0.56 rad)
    stroke_lo = math.sin(ph - 0.56)
    vel_norm = abs(math.cos(ph))
    wing_up_deg = amp_deg * stroke_up
    wing_lo_deg = (amp_deg * 0.78) * stroke_lo
    wing_camber = -3.8 * math.cos(ph) * (amp_deg / 22.0)
    # Aerodynamic smear veil activates on fast downstrokes when cadence >= 7 Hz
    blur_gate = max(0.0, (cadence_hz - 6.0) / 8.0)
    wing_blur = min(1.0, blur_gate * (0.35 + 0.65 * vel_norm))
    return float(wing_up_deg), float(wing_lo_deg), float(wing_camber), float(wing_blur)


def _build_arc_poses(
    name: str,
    n_frames: int,
    fps: float,
    arc: HermiteArc,
    key_poses: list[KeyPose],
    breakdowns: list[BreakdownPose],
    pose_key_fn,
    wing_fn,
    head_lead_fn,
    limb_fn=None,
    pose_extra_fn=None,
    scale_px: float = 380.0,
    facing: float = 1.0,
    acting_step_frames: int = 2,
) -> MotionClip:
    n = max(4, int(n_frames))
    dt = 1.0 / float(fps)
    sampled = arc.sample(n, fps=fps)
    world_xy = sampled["world_xy"]
    velocities = sampled["velocities"]
    accelerations = sampled["accelerations"]

    # Secondary overlap springs (1-5 frame lag)
    sp_hat_y = Spring1D(omega=12.5, zeta=0.50)
    sp_hat_r = Spring1D(omega=11.0, zeta=0.48)
    sp_flw = Spring1D(omega=15.0, zeta=0.42)
    sp_bp_y = Spring1D(omega=11.8, zeta=0.54)
    sp_bp_r = Spring1D(omega=10.2, zeta=0.52)
    sp_bsk = Spring1D(omega=7.4, zeta=0.38)
    sp_ant_l = Spring1D(omega=14.0, zeta=0.48)
    sp_ant_r = Spring1D(omega=13.0, zeta=0.50)

    poses: list[LiliPoseV8] = []
    channels: list[dict[str, Any]] = []

    for i in range(n):
        t = i * dt
        u = i / float(max(1, n - 1))
        # Head looks ahead by 3 frames on trajectory (staggered onset)
        t_lead = min((n - 1) * dt, (i + 3) * dt)
        _, _, vx, vy, ax, ay = arc.eval(t)
        _, _, vx_lead, vy_lead, _, _ = arc.eval(t_lead)

        sy, bend_x = velocity_squash_stretch(vx, vy, ax, ay)
        w_up, w_lo, w_cam, w_blur = wing_fn(i, t, u, vx, vy)
        h_tilt, h_nod, gx, gy = head_lead_fn(i, t, u, vx_lead, vy_lead)
        g_mag = math.hypot(gx, gy)
        if g_mag > 1.0:
            gx, gy = gx / g_mag, gy / g_mag
        pk = pose_key_fn(i, t, u, vx, vy)

        body_tilt = max(-24.0, min(24.0, 0.032 * vx + 0.008 * ax))
        torso_lean = max(-18.0, min(18.0, 0.018 * vx))

        hat_dy = sp_hat_y.step(-0.016 * vy - 0.0018 * ay, dt)
        hat_r = sp_hat_r.step(-0.24 * body_tilt - 0.010 * vx, dt)
        flw_r = sp_flw.step(hat_r * 1.35 - 0.014 * vx, dt)
        bp_dy = sp_bp_y.step(-0.018 * vy - 0.0020 * ay, dt)
        bp_r = sp_bp_r.step(-0.28 * body_tilt - 0.012 * vx, dt)
        bsk_r = sp_bsk.step(-0.32 * body_tilt - 0.016 * ax, dt)
        ant_l = sp_ant_l.step(-0.25 * h_nod - 0.014 * vx + 2.2 * math.sin(t * 2.1 * SQRT2), dt)
        ant_r = sp_ant_r.step(-0.25 * h_nod - 0.012 * vx + 2.2 * math.cos(t * 2.4 * PHI), dt)

        limbs = limb_fn(i, t, u, vx, vy) if limb_fn else {}
        extra = pose_extra_fn(i, t, u, vx, vy) if pose_extra_fn else {}

        sy_final = max(0.84, min(1.18, extra.pop("squash_y", sy)))
        pose = LiliPoseV8(
            pose_key=pk,
            scale_px=scale_px,
            facing=facing,
            frame_idx=i,
            acting_step_frames=acting_step_frames,
            pelvis_dx=0.0,
            pelvis_dy=0.0,
            body_tilt_deg=float(extra.pop("body_tilt_deg", body_tilt)),
            torso_lean_deg=float(extra.pop("torso_lean_deg", torso_lean)),
            squash_y=float(sy_final),
            breath=float(0.65 * math.sin(t * 2.2) + 0.35 * math.cos(t * 3.1 * PHI)),
            torso_bend_x=float(extra.pop("torso_bend_x", bend_x)),
            head_tilt_deg=float(h_tilt),
            head_nod_deg=float(h_nod),
            gaze_x=float(gx),
            gaze_y=float(gy),
            eyelid_state=str(extra.pop("eyelid_state", "open")),
            blink_amt=float(extra.pop("blink_amt", 0.0)),
            mouth_viseme=str(extra.pop("mouth_viseme", "closed")),
            ant_l_deg=float(ant_l + extra.pop("ant_l_offset", 0.0)),
            ant_r_deg=float(ant_r + extra.pop("ant_r_offset", 0.0)),
            wing_up_deg=float(w_up),
            wing_lo_deg=float(w_lo),
            wing_blur=float(w_blur),
            wing_camber=float(w_cam),
            arm_l_deg=float(limbs.get("arm_l_deg", 0.0)),
            arm_r_deg=float(limbs.get("arm_r_deg", 0.0)),
            arm_l_extend=float(limbs.get("arm_l_extend", 0.0)),
            arm_r_extend=float(limbs.get("arm_r_extend", 0.0)),
            leg_l_deg=float(limbs.get("leg_l_deg", 0.0)),
            leg_r_deg=float(limbs.get("leg_r_deg", 0.0)),
            leg_l_extend=float(limbs.get("leg_l_extend", 0.0)),
            leg_r_extend=float(limbs.get("leg_r_extend", 0.0)),
            hat_bounce_dy=float(max(-16.0, min(16.0, hat_dy))),
            hat_tilt_deg=float(max(-14.0, min(14.0, hat_r))),
            hat_flower_sway_deg=float(max(-22.0, min(22.0, flw_r))),
            backpack_bounce_dy=float(max(-16.0, min(16.0, bp_dy))),
            backpack_tilt_deg=float(max(-14.0, min(14.0, bp_r))),
            basket_tilt_deg=float(max(-26.0, min(26.0, bsk_r))),
        )
        poses.append(pose)
        channels.append({
            "frame": i,
            "x": round(world_xy[i][0], 2),
            "y": round(world_xy[i][1], 2),
            "vx": round(vx, 2),
            "vy": round(vy, 2),
            "pose_key": pk,
            "head_tilt_deg": round(pose.head_tilt_deg, 2),
            "body_tilt_deg": round(pose.body_tilt_deg, 2),
            "wing_up_deg": round(pose.wing_up_deg, 2),
        })

    return MotionClip(
        name=name,
        category="locomotion",
        fps=fps,
        poses=poses,
        world_xy=world_xy,
        velocities=velocities,
        accelerations=accelerations,
        key_poses=key_poses,
        breakdowns=breakdowns,
        arc=arc,
        channels=channels,
    )


# ---------------------------------------------------------------------------
# 12 Locomotion Generators
# ---------------------------------------------------------------------------

def hover_natural(
    n_frames: int = 90,
    fps: float = 30.0,
    center_xy: tuple[float, float] = (960.0, 480.0),
    radius_xy: tuple[float, float] = (26.0, 14.0),
    scale_px: float = 380.0,
    facing: float = 1.0,
) -> MotionClip:
    """1. hover_natural — Figure-8 buoyant hover with multi-harmonic drift & wing cadence."""
    dur = (n_frames - 1) / float(fps)
    cx, cy = center_xy
    rx, ry = radius_xy
    knots = []
    steps = max(4, n_frames // 15)
    for k in range(steps + 1):
        u = k / float(steps)
        t = u * dur
        x = cx + rx * math.sin(u * math.tau * 0.85) + 4.0 * math.cos(u * math.tau * SQRT2)
        y = cy + ry * math.sin(u * math.tau * 1.45 + 0.4)
        knots.append((t, x, y))
    arc = HermiteArc(knots, ease_ends=False)
    keys = [
        KeyPose(0, 0.0, "hover_start", {"pose_key": "three_quarter_r"}),
        KeyPose(n_frames // 2, dur * 0.5, "hover_crest", {"pose_key": "three_quarter_r"}),
        KeyPose(n_frames - 1, dur, "hover_end", {"pose_key": "three_quarter_r"}),
    ]
    bds = [BreakdownPose(n_frames // 4, dur * 0.25, "hover_arc_drift", {}, arc_offset_xy=(rx * 0.5, -ry))]
    return _build_arc_poses(
        "hover_natural", n_frames, fps, arc, keys, bds,
        pose_key_fn=lambda i, t, u, vx, vy: "three_quarter_r",
        wing_fn=lambda i, t, u, vx, vy: _wing_cycle(t, 8.2 + 0.8 * math.sin(t * 1.9), 20.0),
        head_lead_fn=lambda i, t, u, vxl, vyl: (2.5 * math.sin(t * 1.3 * PHI), 0.03 * vyl, max(-1.0, min(1.0, 0.008 * vxl)), 0.0),
        scale_px=scale_px, facing=facing,
    )


def fly_slow(
    n_frames: int = 90,
    fps: float = 30.0,
    start_xy: tuple[float, float] = (320.0, 440.0),
    end_xy: tuple[float, float] = (1420.0, 390.0),
    arc_lift_px: float = 55.0,
    scale_px: float = 340.0,
    facing: float = 1.0,
) -> MotionClip:
    """2. fly_slow — Graceful unhurried cruise along a sweeping S-arc."""
    dur = (n_frames - 1) / float(fps)
    x0, y0 = start_xy
    x1, y1 = end_xy
    arc = HermiteArc([
        (0.0, x0, y0),
        (dur * 0.35, x0 + (x1 - x0) * 0.34, y0 - arc_lift_px),
        (dur * 0.70, x0 + (x1 - x0) * 0.72, y1 + arc_lift_px * 0.45),
        (dur, x1, y1),
    ])
    keys = [
        KeyPose(0, 0.0, "glide_entry", {"pose_key": "fly"}),
        KeyPose(n_frames - 1, dur, "glide_exit", {"pose_key": "three_quarter_r"}),
    ]
    bds = [BreakdownPose(n_frames // 2, dur * 0.5, "glide_mid_crest", {}, arc_offset_xy=(0.0, -arc_lift_px))]
    return _build_arc_poses(
        "fly_slow", n_frames, fps, arc, keys, bds,
        pose_key_fn=lambda i, t, u, vx, vy: "fly" if 0.12 < u < 0.88 else "three_quarter_r",
        wing_fn=lambda i, t, u, vx, vy: _wing_cycle(t, 7.2 + 0.004 * abs(vx), 19.0),
        head_lead_fn=lambda i, t, u, vxl, vyl: (-3.0, 0.025 * vyl, max(-1.0, min(1.0, 0.55 + 0.001 * vxl)), -0.1),
        scale_px=scale_px, facing=facing,
    )


def fly_fast(
    n_frames: int = 75,
    fps: float = 30.0,
    start_xy: tuple[float, float] = (240.0, 520.0),
    end_xy: tuple[float, float] = (1620.0, 340.0),
    arc_lift_px: float = 80.0,
    scale_px: float = 320.0,
    facing: float = 1.0,
) -> MotionClip:
    """3. fly_fast — Energetic forward-pitched flight with rapid blurred wing strokes."""
    dur = (n_frames - 1) / float(fps)
    x0, y0 = start_xy
    x1, y1 = end_xy
    arc = HermiteArc([
        (0.0, x0, y0),
        (dur * 0.30, x0 + (x1 - x0) * 0.28, y0 - arc_lift_px * 0.65),
        (dur * 0.68, x0 + (x1 - x0) * 0.74, y1 - arc_lift_px * 0.25),
        (dur, x1, y1),
    ])
    keys = [KeyPose(0, 0.0, "dash_start", {"pose_key": "fly"}), KeyPose(n_frames - 1, dur, "dash_end", {"pose_key": "fly"})]
    bds = [BreakdownPose(n_frames // 2, dur * 0.5, "dash_apex", {}, arc_offset_xy=(0.0, -arc_lift_px))]
    return _build_arc_poses(
        "fly_fast", n_frames, fps, arc, keys, bds,
        pose_key_fn=lambda i, t, u, vx, vy: "fly",
        wing_fn=lambda i, t, u, vx, vy: _wing_cycle(t, 12.6 + 0.002 * math.hypot(vx, vy), 25.0),
        head_lead_fn=lambda i, t, u, vxl, vyl: (-5.0, -4.0 + 0.02 * vyl, 0.75, -0.12),
        pose_extra_fn=lambda i, t, u, vx, vy: {"torso_lean_deg": 14.0, "eyelid_state": "open"},
        scale_px=scale_px, facing=facing, acting_step_frames=1,
    )


def takeoff(
    n_frames: int = 60,
    fps: float = 30.0,
    ground_xy: tuple[float, float] = (720.0, 680.0),
    air_xy: tuple[float, float] = (1080.0, 340.0),
    scale_px: float = 380.0,
    facing: float = 1.0,
) -> MotionClip:
    """4. takeoff — Ground crouch anticipation -> spring push-off -> wing flare -> climb arc."""
    dur = (n_frames - 1) / float(fps)
    gx, gy = ground_xy
    ax, ay = air_xy
    # Anticipation dips slightly down before pushing skyward
    arc = HermiteArc([
        (0.0, gx, gy),
        (dur * 0.22, gx - 12.0 * facing, gy + 14.0),
        (dur * 0.52, gx + (ax - gx) * 0.42, gy - (gy - ay) * 0.45),
        (dur, ax, ay),
    ])
    keys = [
        KeyPose(0, 0.0, "perch_idle", {"squash_y": 1.0}),
        KeyPose(int(n_frames * 0.22), dur * 0.22, "crouch_anticipation", {"squash_y": 0.87}),
        KeyPose(int(n_frames * 0.42), dur * 0.42, "spring_push_off", {"squash_y": 1.13}),
        KeyPose(n_frames - 1, dur, "climb_hover", {"squash_y": 1.0}),
    ]
    bds = [BreakdownPose(int(n_frames * 0.32), dur * 0.32, "wing_flare_extension", {}, overshoot=0.12)]

    def _extra(i, t, u, vx, vy):
        if u < 0.25:
            sq = 1.0 - 0.12 * math.sin((u / 0.25) * math.pi * 0.5)
            return {"squash_y": sq, "torso_lean_deg": 10.0 * (u / 0.25)}
        if u < 0.50:
            sq = 0.88 + 0.23 * math.sin(((u - 0.25) / 0.25) * math.pi * 0.5)
            return {"squash_y": sq, "torso_lean_deg": 12.0}
        return {"squash_y": 1.04 - 0.04 * ((u - 0.50) / 0.50)}

    def _limbs(i, t, u, vx, vy):
        push = math.sin(max(0.0, min(1.0, (u - 0.20) / 0.28)) * math.pi)
        return {
            "leg_l_extend": push * 0.85,
            "leg_r_extend": push * 0.90,
            "leg_l_deg": -14.0 * push,
            "leg_r_deg": -18.0 * push,
            "arm_l_deg": -18.0 * push,
            "arm_r_deg": -18.0 * push,
        }

    return _build_arc_poses(
        "takeoff", n_frames, fps, arc, keys, bds,
        pose_key_fn=lambda i, t, u, vx, vy: "fly" if u > 0.55 else "three_quarter_r",
        wing_fn=lambda i, t, u, vx, vy: _wing_cycle(t, 4.0 + 9.0 * min(1.0, u / 0.45), 14.0 + 11.0 * min(1.0, u / 0.45)),
        head_lead_fn=lambda i, t, u, vxl, vyl: (-4.0, -8.0 * min(1.0, u * 2.5), 0.65, -0.45),
        limb_fn=_limbs,
        pose_extra_fn=_extra,
        scale_px=scale_px, facing=facing,
    )


def landing(
    n_frames: int = 66,
    fps: float = 30.0,
    air_xy: tuple[float, float] = (540.0, 320.0),
    ground_xy: tuple[float, float] = (960.0, 680.0),
    scale_px: float = 380.0,
    facing: float = 1.0,
) -> MotionClip:
    """5. landing — Air brake flare -> landing_prep leg extension -> contact squash -> settle."""
    dur = (n_frames - 1) / float(fps)
    ax, ay = air_xy
    gx, gy = ground_xy
    arc = HermiteArc([
        (0.0, ax, ay),
        (dur * 0.45, ax + (gx - ax) * 0.62, ay + (gy - ay) * 0.55),
        (dur * 0.72, gx - 6.0 * facing, gy - 18.0),
        (dur * 0.84, gx, gy + 8.0),  # touchdown compression
        (dur, gx, gy),
    ])
    keys = [
        KeyPose(0, 0.0, "approach", {"pose_key": "three_quarter_r"}),
        KeyPose(int(n_frames * 0.45), dur * 0.45, "landing_prep_reach", {"pose_key": "landing_prep"}),
        KeyPose(int(n_frames * 0.82), dur * 0.82, "touchdown_squash", {"squash_y": 0.87}),
        KeyPose(n_frames - 1, dur, "settled", {"squash_y": 1.0}),
    ]
    bds = [BreakdownPose(int(n_frames * 0.62), dur * 0.62, "flare_brake", {}, overshoot=0.08)]

    def _extra(i, t, u, vx, vy):
        if 0.75 <= u <= 0.92:
            c = math.sin(((u - 0.75) / 0.17) * math.pi)
            return {"squash_y": 1.0 - 0.13 * c, "body_tilt_deg": -8.0 * (1.0 - c)}
        if u < 0.75:
            return {"body_tilt_deg": -14.0 * math.sin(u / 0.75 * math.pi * 0.5)}
        return {"squash_y": 1.0}

    def _limbs(i, t, u, vx, vy):
        reach = math.sin(max(0.0, min(1.0, (u - 0.30) / 0.48)) * math.pi)
        return {
            "leg_l_extend": reach * 0.95,
            "leg_r_extend": reach * 1.0,
            "leg_l_deg": 14.0 * reach,
            "leg_r_deg": 18.0 * reach,
        }

    return _build_arc_poses(
        "landing", n_frames, fps, arc, keys, bds,
        pose_key_fn=lambda i, t, u, vx, vy: "landing_prep" if 0.34 <= u <= 0.76 else "three_quarter_r",
        wing_fn=lambda i, t, u, vx, vy: _wing_cycle(t, 10.5 * max(0.28, 1.0 - max(0.0, (u - 0.72) / 0.28)), 22.0 * max(0.2, 1.0 - max(0.0, (u - 0.76) / 0.24))),
        head_lead_fn=lambda i, t, u, vxl, vyl: (4.0, 7.0 * min(1.0, u * 1.8), 0.35, 0.55),
        limb_fn=_limbs,
        pose_extra_fn=_extra,
        scale_px=scale_px, facing=facing,
    )


def accelerate(
    n_frames: int = 60,
    fps: float = 30.0,
    start_xy: tuple[float, float] = (360.0, 500.0),
    end_xy: tuple[float, float] = (1460.0, 440.0),
    scale_px: float = 360.0,
    facing: float = 1.0,
) -> MotionClip:
    """6. accelerate — Forward pitch anticipation followed by surging speed & wing cadence ramp."""
    dur = (n_frames - 1) / float(fps)
    x0, y0 = start_xy
    x1, y1 = end_xy
    arc = HermiteArc([
        (0.0, x0, y0),
        (dur * 0.20, x0 - 16.0 * facing, y0 + 10.0),  # anticipation pull-back
        (dur * 0.62, x0 + (x1 - x0) * 0.38, y0 - 25.0),
        (dur, x1, y1),
    ])
    keys = [KeyPose(0, 0.0, "coil", {}), KeyPose(n_frames - 1, dur, "surge_cruise", {})]
    bds = [BreakdownPose(int(n_frames * 0.35), dur * 0.35, "lean_drive", {})]
    return _build_arc_poses(
        "accelerate", n_frames, fps, arc, keys, bds,
        pose_key_fn=lambda i, t, u, vx, vy: "fly" if u > 0.35 else "three_quarter_r",
        wing_fn=lambda i, t, u, vx, vy: _wing_cycle(t, 6.2 + 7.2 * u, 16.0 + 9.0 * u),
        head_lead_fn=lambda i, t, u, vxl, vyl: (-4.0, -5.0 * u, 0.85, -0.10),
        pose_extra_fn=lambda i, t, u, vx, vy: {"torso_lean_deg": 16.0 * u},
        scale_px=scale_px, facing=facing,
    )


def brake(
    n_frames: int = 54,
    fps: float = 30.0,
    start_xy: tuple[float, float] = (460.0, 440.0),
    end_xy: tuple[float, float] = (1260.0, 480.0),
    scale_px: float = 360.0,
    facing: float = 1.0,
) -> MotionClip:
    """7. brake — Tail-down air-brake flare + wing counter-beat + settling recoil."""
    dur = (n_frames - 1) / float(fps)
    x0, y0 = start_xy
    x1, y1 = end_xy
    arc = HermiteArc([
        (0.0, x0, y0),
        (dur * 0.50, x0 + (x1 - x0) * 0.72, y0 - 18.0),
        (dur * 0.78, x1 + 14.0 * facing, y1 + 6.0),  # slight overshoot before settle
        (dur, x1, y1),
    ])
    keys = [KeyPose(0, 0.0, "fast_entry", {}), KeyPose(int(n_frames * 0.58), dur * 0.58, "tail_brake", {}), KeyPose(n_frames - 1, dur, "hover_stop", {})]
    bds = [BreakdownPose(int(n_frames * 0.78), dur * 0.78, "overshoot_recoil", {}, overshoot=0.14)]
    return _build_arc_poses(
        "brake", n_frames, fps, arc, keys, bds,
        pose_key_fn=lambda i, t, u, vx, vy: "fly" if u < 0.38 else "three_quarter_r",
        wing_fn=lambda i, t, u, vx, vy: _wing_cycle(t, 12.2 - 4.4 * u, 23.0 - 4.0 * u),
        head_lead_fn=lambda i, t, u, vxl, vyl: (3.5, 4.0 * math.sin(u * math.pi), 0.45, 0.15),
        pose_extra_fn=lambda i, t, u, vx, vy: {"body_tilt_deg": -17.0 * math.sin(min(1.0, u * 1.35) * math.pi)},
        scale_px=scale_px, facing=facing,
    )


def turn_bank(
    n_frames: int = 72,
    fps: float = 30.0,
    center_xy: tuple[float, float] = (960.0, 480.0),
    radius_px: float = 240.0,
    scale_px: float = 380.0,
) -> MotionClip:
    """
    8. turn_bank — Banked 180-deg turn with orientation cross-fade
    (three_quarter_r -> front -> three_quarter_l) where head/gaze lead the turn.
    """
    dur = (n_frames - 1) / float(fps)
    cx, cy = center_xy
    arc = HermiteArc([
        (0.0, cx - radius_px, cy + 40.0),
        (dur * 0.33, cx - radius_px * 0.15, cy - 60.0),
        (dur * 0.67, cx + radius_px * 0.35, cy - 20.0),
        (dur, cx - radius_px * 0.65, cy + 55.0),
    ])
    keys = [
        KeyPose(0, 0.0, "bank_enter_34R", {"pose_key": "three_quarter_r"}),
        KeyPose(n_frames // 2, dur * 0.5, "bank_apex_front", {"pose_key": "front"}),
        KeyPose(n_frames - 1, dur, "bank_exit_34L", {"pose_key": "three_quarter_l"}),
    ]
    bds = [BreakdownPose(int(n_frames * 0.42), dur * 0.42, "roll_peak", {})]

    def _pk(i, t, u, vx, vy):
        if u < 0.34:
            return "three_quarter_r"
        if u < 0.64:
            return "front"
        return "three_quarter_l"

    return _build_arc_poses(
        "turn_bank", n_frames, fps, arc, keys, bds,
        pose_key_fn=_pk,
        wing_fn=lambda i, t, u, vx, vy: _wing_cycle(t, 9.6, 22.0),
        head_lead_fn=lambda i, t, u, vxl, vyl: (14.0 * math.sin(u * math.pi), -4.0, -0.75 if u > 0.32 else 0.75, -0.1),
        pose_extra_fn=lambda i, t, u, vx, vy: {"body_tilt_deg": 18.0 * math.sin(u * math.pi)},
        scale_px=scale_px, facing=1.0,
    )


def walk(
    n_frames: int = 90,
    fps: float = 30.0,
    start_xy: tuple[float, float] = (580.0, 680.0),
    end_xy: tuple[float, float] = (1280.0, 680.0),
    step_freq_hz: float = 1.5,
    scale_px: float = 380.0,
    facing: float = 1.0,
) -> MotionClip:
    """9. walk — Alternating leg_l/leg_r step arcs, pelvic double-bob, and arm counter-swing."""
    dur = (n_frames - 1) / float(fps)
    x0, y0 = start_xy
    x1, y1 = end_xy
    knots = []
    steps = max(12, int(dur * step_freq_hz * 6.0))
    for k in range(steps + 1):
        u = k / float(steps)
        t = u * dur
        u_ease = u * u * (3.0 - 2.0 * u)
        bob_env = math.sin(u * math.pi)
        bob = -6.0 * bob_env * 0.5 * (1.0 - math.cos(t * math.tau * step_freq_hz * 2.0))
        knots.append((t, x0 + (x1 - x0) * u_ease, y0 + (y1 - y0) * u_ease + bob))
    arc = HermiteArc(knots)
    keys = [KeyPose(0, 0.0, "contact_L", {}), KeyPose(n_frames // 2, dur * 0.5, "contact_R", {})]
    bds = [BreakdownPose(n_frames // 4, dur * 0.25, "passing_position", {})]

    def _limbs(i, t, u, vx, vy):
        ph = t * math.tau * step_freq_hz
        stride = math.sin(ph)
        return {
            "leg_l_deg": 24.0 * stride,
            "leg_r_deg": -24.0 * stride,
            "leg_l_extend": max(0.0, math.cos(ph)) * 0.35,
            "leg_r_extend": max(0.0, -math.cos(ph)) * 0.35,
            "arm_l_deg": -18.0 * stride,
            "arm_r_deg": 18.0 * stride,
        }

    return _build_arc_poses(
        "walk", n_frames, fps, arc, keys, bds,
        pose_key_fn=lambda i, t, u, vx, vy: "three_quarter_r",
        wing_fn=lambda i, t, u, vx, vy: _wing_cycle(t, 3.0, 5.5),
        head_lead_fn=lambda i, t, u, vxl, vyl: (2.0 * math.sin(t * math.tau * step_freq_hz), 2.5 * abs(math.cos(t * math.tau * step_freq_hz)), 0.45, 0.08),
        limb_fn=_limbs,
        scale_px=scale_px, facing=facing,
    )


def run(
    n_frames: int = 75,
    fps: float = 30.0,
    start_xy: tuple[float, float] = (420.0, 680.0),
    end_xy: tuple[float, float] = (1480.0, 680.0),
    step_freq_hz: float = 2.1,
    scale_px: float = 380.0,
    facing: float = 1.0,
) -> MotionClip:
    """10. run — Forward lean, brisk alternating stride, flight phase bob, & backpack/hat lag."""
    dur = (n_frames - 1) / float(fps)
    x0, y0 = start_xy
    x1, y1 = end_xy
    knots = []
    steps = max(16, int(dur * step_freq_hz * 6.0))
    for k in range(steps + 1):
        u = k / float(steps)
        t = u * dur
        u_ease = u * u * (3.0 - 2.0 * u)
        bob_env = math.sin(u * math.pi)
        bob = -6.5 * bob_env * 0.5 * (1.0 - math.cos(t * math.tau * step_freq_hz * 2.0))
        knots.append((t, x0 + (x1 - x0) * u_ease, y0 + (y1 - y0) * u_ease + bob))
    arc = HermiteArc(knots)
    keys = [KeyPose(0, 0.0, "run_drive", {}), KeyPose(n_frames - 1, dur, "run_finish", {})]
    bds = [BreakdownPose(n_frames // 2, dur * 0.5, "run_airborne_apex", {})]

    def _limbs(i, t, u, vx, vy):
        ph = t * math.tau * step_freq_hz
        stride = math.sin(ph)
        return {
            "leg_l_deg": 36.0 * stride,
            "leg_r_deg": -36.0 * stride,
            "leg_l_extend": max(0.0, math.cos(ph)) * 0.55,
            "leg_r_extend": max(0.0, -math.cos(ph)) * 0.55,
            "arm_l_deg": -28.0 * stride,
            "arm_r_deg": 28.0 * stride,
        }

    return _build_arc_poses(
        "run", n_frames, fps, arc, keys, bds,
        pose_key_fn=lambda i, t, u, vx, vy: "three_quarter_r",
        wing_fn=lambda i, t, u, vx, vy: _wing_cycle(t, 7.6, 13.5),
        head_lead_fn=lambda i, t, u, vxl, vyl: (-3.0, -3.5 + 3.0 * math.sin(t * math.tau * step_freq_hz * 2.0), 0.72, -0.05),
        limb_fn=_limbs,
        pose_extra_fn=lambda i, t, u, vx, vy: {"torso_lean_deg": 13.5},
        scale_px=scale_px, facing=facing,
    )


def stumble_recover(
    n_frames: int = 75,
    fps: float = 30.0,
    center_xy: tuple[float, float] = (920.0, 520.0),
    scale_px: float = 380.0,
    facing: float = 1.0,
) -> MotionClip:
    """11. stumble_recover — Sudden tilt wobble -> wide-eyed gasp & frantic wing burst -> steady settle."""
    dur = (n_frames - 1) / float(fps)
    cx, cy = center_xy
    arc = HermiteArc([
        (0.0, cx - 80.0, cy),
        (dur * 0.28, cx - 10.0, cy + 44.0),
        (dur * 0.55, cx + 48.0, cy - 22.0),
        (dur * 0.78, cx + 80.0, cy + 6.0),
        (dur, cx + 90.0, cy),
    ])
    keys = [
        KeyPose(0, 0.0, "steady", {}),
        KeyPose(int(n_frames * 0.28), dur * 0.28, "wobble_dip", {"eyelid_state": "wide"}),
        KeyPose(int(n_frames * 0.55), dur * 0.55, "wing_burst_recover", {}),
        KeyPose(n_frames - 1, dur, "relieved_settle", {}),
    ]
    bds = [BreakdownPose(int(n_frames * 0.42), dur * 0.42, "scramble_apex", {}, overshoot=0.18)]

    def _extra(i, t, u, vx, vy):
        wobble = math.exp(-max(0.0, u - 0.18) * 5.0) * math.sin((u - 0.18) * 18.0) if u >= 0.18 else 0.0
        return {
            "body_tilt_deg": 24.0 * wobble,
            "eyelid_state": "wide" if 0.20 <= u <= 0.68 else "closed_happy",
            "mouth_viseme": "gasp" if 0.20 <= u <= 0.58 else "closed",
        }

    return _build_arc_poses(
        "stumble_recover", n_frames, fps, arc, keys, bds,
        pose_key_fn=lambda i, t, u, vx, vy: "three_quarter_r",
        wing_fn=lambda i, t, u, vx, vy: _wing_cycle(t, 13.8 if 0.22 <= u <= 0.68 else 7.8, 26.0 if 0.22 <= u <= 0.68 else 16.0),
        head_lead_fn=lambda i, t, u, vxl, vyl: (10.0 * math.sin(u * math.pi * 2.0) if 0.18 <= u <= 0.68 else 0.0, 4.0, 0.2, 0.5 if u < 0.5 else 0.0),
        pose_extra_fn=_extra,
        scale_px=scale_px, facing=facing, acting_step_frames=1,
    )


def rest_idle(
    n_frames: int = 90,
    fps: float = 30.0,
    perch_xy: tuple[float, float] = (960.0, 660.0),
    scale_px: float = 380.0,
    facing: float = 1.0,
) -> MotionClip:
    """12. rest_idle — Perched relaxed posture, tucked slow wings, multi-harmonic breathing."""
    dur = (n_frames - 1) / float(fps)
    px, py = perch_xy
    arc = HermiteArc([
        (0.0, px, py),
        (dur * 0.5, px + 3.0, py + 2.0),
        (dur, px, py),
    ])
    keys = [KeyPose(0, 0.0, "rest_a", {}), KeyPose(n_frames - 1, dur, "rest_b", {})]
    bds = [BreakdownPose(n_frames // 2, dur * 0.5, "weight_shift", {})]
    return _build_arc_poses(
        "rest_idle", n_frames, fps, arc, keys, bds,
        pose_key_fn=lambda i, t, u, vx, vy: "three_quarter_r",
        wing_fn=lambda i, t, u, vx, vy: _wing_cycle(t, 2.7, 5.2),
        head_lead_fn=lambda i, t, u, vxl, vyl: (3.2 * math.sin(t * 0.7 * PHI), 2.0 * math.cos(t * 0.55 * SQRT2), 0.15 * math.sin(t * 0.9), 0.08),
        pose_extra_fn=lambda i, t, u, vx, vy: {"eyelid_state": "closed_happy", "torso_lean_deg": 1.8 * math.sin(t * 0.65)},
        scale_px=scale_px, facing=facing, acting_step_frames=3,
    )


LOCOMOTION_GENERATORS = {
    "hover_natural": hover_natural,
    "fly_slow": fly_slow,
    "fly_fast": fly_fast,
    "takeoff": takeoff,
    "landing": landing,
    "accelerate": accelerate,
    "brake": brake,
    "turn_bank": turn_bank,
    "walk": walk,
    "run": run,
    "stumble_recover": stumble_recover,
    "rest_idle": rest_idle,
}


def generate_locomotion(name: str, **kwargs) -> MotionClip:
    if name not in LOCOMOTION_GENERATORS:
        raise ValueError(f"Unknown locomotion '{name}'. Available: {sorted(LOCOMOTION_GENERATORS.keys())}")
    return LOCOMOTION_GENERATORS[name](**kwargs)
