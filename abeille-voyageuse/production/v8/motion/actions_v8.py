"""
actions_v8.py — 10 Reusable Acting & Prop-Interaction Generators for Lili V8.

All 10 required action generators:
  1. forage          2. grasp           3. carry_basket    4. deposit_pollen
  5. observe_flower  6. smell_scent     7. read_map        8. handle_lantern
  9. greet_friends  10. help_character

Each returns a structured MotionClip (indexable/iterable yielding LiliPoseV8)
with explicit KeyPose / BreakdownPose curves, C2 HermiteArcs, Spring1D overlap,
staggered head-lead phases, and On-2s/On-3s acting cadence metadata.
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


def _action_shell(
    name: str,
    n_frames: int,
    fps: float,
    arc: HermiteArc,
    key_poses: list[KeyPose],
    breakdowns: list[BreakdownPose],
    frame_fn,
    scale_px: float = 390.0,
    facing: float = 1.0,
    acting_step_frames: int = 2,
    events: dict[str, Any] | None = None,
) -> MotionClip:
    n = max(4, int(n_frames))
    dt = 1.0 / float(fps)
    sampled = arc.sample(n, fps=fps)
    world_xy = sampled["world_xy"]
    velocities = sampled["velocities"]
    accelerations = sampled["accelerations"]

    sp_hat_r = Spring1D(omega=11.5, zeta=0.50)
    sp_flw = Spring1D(omega=15.0, zeta=0.42)
    sp_bp = Spring1D(omega=10.5, zeta=0.54)
    sp_bsk = Spring1D(omega=7.2, zeta=0.36)
    sp_lan = Spring1D(omega=6.2, zeta=0.32)

    poses: list[LiliPoseV8] = []
    channels: list[dict[str, Any]] = []

    for i in range(n):
        t = i * dt
        u = i / float(max(1, n - 1))
        # Staggered head-lead time (+3 frames)
        u_lead = min(1.0, (i + 3) / float(max(1, n - 1)))
        t_lead = min((n - 1) * dt, (i + 3) * dt)
        _, _, vx, vy, ax, ay = arc.eval(t)

        sy, bend_x = velocity_squash_stretch(vx, vy, ax, ay)
        d = frame_fn(i, t, u, t_lead, u_lead, vx, vy, ax, ay)

        body_tilt = float(d.get("body_tilt_deg", 0.0))
        torso_lean = float(d.get("torso_lean_deg", 0.0))
        comb_tilt = body_tilt + torso_lean

        hat_r = sp_hat_r.step(-0.22 * comb_tilt - 0.012 * vx, dt)
        flw_r = sp_flw.step(hat_r * 1.35 - 0.014 * vx + 1.8 * math.sin(t * 2.1), dt)
        bp_r = sp_bp.step(-0.28 * comb_tilt - 0.012 * vx, dt)
        bsk_r = sp_bsk.step(float(d.get("basket_tilt_target", -0.30 * comb_tilt - 0.018 * ax)), dt)
        lan_r = sp_lan.step(float(d.get("lantern_swing_target", -0.42 * comb_tilt - 0.020 * ax)), dt)

        w_cad = float(d.get("wing_cadence_hz", 5.8))
        w_amp = float(d.get("wing_amp_deg", 14.0))
        ph = math.tau * w_cad * t + 0.2 * math.sin(t * 1.5 * PHI)
        w_up = w_amp * math.sin(ph)
        w_lo = (w_amp * 0.78) * math.sin(ph - 0.56)
        w_blur = min(1.0, max(0.0, (w_cad - 6.0) / 8.0) * (0.35 + 0.65 * abs(math.cos(ph))))

        gx = float(d.get("gaze_x", 0.0))
        gy = float(d.get("gaze_y", 0.0))
        g_mag = math.hypot(gx, gy)
        if g_mag > 1.0:
            gx, gy = gx / g_mag, gy / g_mag

        pose = LiliPoseV8(
            pose_key=str(d.get("pose_key", "three_quarter_r")),
            scale_px=scale_px,
            facing=facing,
            frame_idx=i,
            acting_step_frames=acting_step_frames,
            body_tilt_deg=body_tilt,
            torso_lean_deg=torso_lean,
            squash_y=max(0.84, min(1.18, float(d.get("squash_y", sy)))),
            breath=float(d.get("breath", 0.65 * math.sin(t * 2.1))),
            torso_bend_x=float(d.get("torso_bend_x", bend_x)),
            head_tilt_deg=float(d.get("head_tilt_deg", 0.0)),
            head_nod_deg=float(d.get("head_nod_deg", 0.0)),
            gaze_x=gx,
            gaze_y=gy,
            blink_amt=max(0.0, min(1.0, float(d.get("blink_amt", 0.0)))),
            eyelid_state=str(d.get("eyelid_state", "open")),
            mouth_viseme=str(d.get("mouth_viseme", "closed")),
            ant_l_deg=float(d.get("ant_l_deg", 0.0)),
            ant_r_deg=float(d.get("ant_r_deg", 0.0)),
            wing_up_deg=float(w_up),
            wing_lo_deg=float(w_lo),
            wing_blur=float(w_blur),
            wing_camber=float(-3.2 * math.cos(ph) * (w_amp / 20.0)),
            arm_l_deg=float(d.get("arm_l_deg", 0.0)),
            arm_r_deg=float(d.get("arm_r_deg", 0.0)),
            arm_l_extend=float(d.get("arm_l_extend", 0.0)),
            arm_r_extend=float(d.get("arm_r_extend", 0.0)),
            leg_l_deg=float(d.get("leg_l_deg", 0.0)),
            leg_r_deg=float(d.get("leg_r_deg", 0.0)),
            hat_tilt_deg=float(max(-14.0, min(14.0, hat_r))),
            hat_flower_sway_deg=float(max(-22.0, min(22.0, flw_r))),
            backpack_tilt_deg=float(max(-14.0, min(14.0, bp_r))),
            basket_attached=d.get("basket_attached", None),
            basket_tilt_deg=float(max(-26.0, min(26.0, bsk_r))),
            basket_dy=float(d.get("basket_dy", 0.0)),
            pollen_fill=max(0.0, min(1.0, float(d.get("pollen_fill", 0.85)))),
            lantern_attached=bool(d.get("lantern_attached", False)),
            lantern_swing_deg=float(max(-30.0, min(30.0, lan_r))),
            lantern_flicker=float(d.get("lantern_flicker", 1.0)),
            lantern_light_strength=float(d.get("lantern_light_strength", 0.72)),
            prop_map_tilt_deg=float(d.get("prop_map_tilt_deg", 0.0)),
        )
        poses.append(pose)
        channels.append({
            "frame": i,
            "x": round(world_xy[i][0], 2),
            "y": round(world_xy[i][1], 2),
            "pose_key": pose.pose_key,
            "pollen_fill": round(pose.pollen_fill, 3),
            "basket_tilt_deg": round(pose.basket_tilt_deg, 2),
            "lantern_swing_deg": round(pose.lantern_swing_deg, 2),
        })

    return MotionClip(
        name=name,
        category="action",
        fps=fps,
        poses=poses,
        world_xy=world_xy,
        velocities=velocities,
        accelerations=accelerations,
        key_poses=key_poses,
        breakdowns=breakdowns,
        arc=arc,
        channels=channels,
        events=events or {},
    )


# ---------------------------------------------------------------------------
# 10 Action Generators
# ---------------------------------------------------------------------------

def forage(
    n_frames: int = 96,
    fps: float = 30.0,
    anchor_xy: tuple[float, float] = (960.0, 600.0),
    fill_start: float = 0.15,
    fill_end: float = 0.90,
    scale_px: float = 400.0,
    facing: float = 1.0,
) -> MotionClip:
    """1. forage — Lean forward in forage_reach (continuous basket attached), scoop pollen, fill rises."""
    dur = (n_frames - 1) / float(fps)
    ax0, ay0 = anchor_xy
    arc = HermiteArc([
        (0.0, ax0 - 16.0 * facing, ay0 - 10.0),
        (dur * 0.25, ax0 + 10.0 * facing, ay0 + 8.0),
        (dur * 0.65, ax0 + 14.0 * facing, ay0 + 10.0),
        (dur, ax0, ay0),
    ])
    keys = [
        KeyPose(0, 0.0, "forage_anticipation", {"pose_key": "forage_reach"}),
        KeyPose(int(n_frames * 0.35), dur * 0.35, "scoop_reach", {"pose_key": "forage_reach"}),
        KeyPose(n_frames - 1, dur, "basket_filled", {"pose_key": "forage_reach"}),
    ]
    bds = [BreakdownPose(int(n_frames * 0.60), dur * 0.60, "pollen_transfer", {})]

    def _fn(i, t, u, t_lead, u_lead, vx, vy, ax, ay):
        scoop = math.sin(max(0.0, min(1.0, (u - 0.15) / 0.70)) * math.pi * 2.0)
        fill = fill_start + (fill_end - fill_start) * min(1.0, max(0.0, (u - 0.18) / 0.72))
        return {
            "pose_key": "forage_reach",
            "basket_attached": True,
            "pollen_fill": fill,
            "torso_lean_deg": 9.5 * math.sin(min(1.0, u * 1.4) * math.pi * 0.5),
            "head_tilt_deg": 6.0 * math.sin(u_lead * math.pi),
            "head_nod_deg": 10.0 * math.sin(min(1.0, u_lead * 1.5) * math.pi * 0.5),
            "gaze_x": 0.65,
            "gaze_y": 0.45,
            "eyelid_state": "closed_happy" if u > 0.72 else "open",
            "arm_r_deg": -16.0 + 14.0 * scoop,
            "arm_r_extend": 0.65 + 0.30 * max(0.0, scoop),
            "ant_l_deg": 8.0 + 3.0 * math.sin(t * 3.1),
            "ant_r_deg": 12.0 + 3.0 * math.cos(t * 3.6 * PHI),
            "wing_cadence_hz": 5.2,
            "wing_amp_deg": 11.0,
            "mouth_viseme": "smile" if u > 0.68 else "closed",
        }

    return _action_shell("forage", n_frames, fps, arc, keys, bds, _fn, scale_px=scale_px, facing=facing,
                         events={"pollen_arc_active": (0.20, 0.88)})


def grasp(
    n_frames: int = 60,
    fps: float = 30.0,
    anchor_xy: tuple[float, float] = (920.0, 620.0),
    scale_px: float = 390.0,
    facing: float = 1.0,
) -> MotionClip:
    """2. grasp — Recoil anticipation -> arm extension -> grip contact -> recoil settle."""
    dur = (n_frames - 1) / float(fps)
    x0, y0 = anchor_xy
    arc = HermiteArc([
        (0.0, x0, y0),
        (dur * 0.22, x0 - 18.0 * facing, y0 + 4.0),
        (dur * 0.58, x0 + 22.0 * facing, y0 - 4.0),
        (dur, x0 + 12.0 * facing, y0),
    ])
    keys = [
        KeyPose(0, 0.0, "ready", {}),
        KeyPose(int(n_frames * 0.22), dur * 0.22, "pullback_anticipation", {}),
        KeyPose(int(n_frames * 0.58), dur * 0.58, "contact_grasp", {}),
        KeyPose(n_frames - 1, dur, "hold_prop", {}),
    ]
    bds = [BreakdownPose(int(n_frames * 0.42), dur * 0.42, "reach_extension", {})]

    def _fn(i, t, u, t_lead, u_lead, vx, vy, ax, ay):
        reach = max(0.0, min(1.0, (u - 0.20) / 0.40))
        return {
            "pose_key": "three_quarter_r",
            "torso_lean_deg": -6.0 if u < 0.22 else 11.0 * math.sin(min(1.0, (u - 0.22) / 0.78) * math.pi * 0.6),
            "head_nod_deg": 5.5 * reach,
            "gaze_x": 0.75,
            "gaze_y": 0.25,
            "arm_r_extend": reach * 0.95,
            "arm_r_deg": -24.0 * reach,
            "arm_l_extend": reach * 0.45,
            "wing_cadence_hz": 4.4,
            "wing_amp_deg": 10.0,
        }

    return _action_shell("grasp", n_frames, fps, arc, keys, bds, _fn, scale_px=scale_px, facing=facing)


def carry_basket(
    n_frames: int = 90,
    fps: float = 30.0,
    start_xy: tuple[float, float] = (540.0, 560.0),
    end_xy: tuple[float, float] = (1340.0, 520.0),
    pollen_fill: float = 0.85,
    scale_px: float = 390.0,
    facing: float = 1.0,
) -> MotionClip:
    """3. carry_basket — Load-weighted flight carrying pollen basket with pendulum sway."""
    dur = (n_frames - 1) / float(fps)
    x0, y0 = start_xy
    x1, y1 = end_xy
    arc = HermiteArc([
        (0.0, x0, y0),
        (dur * 0.35, x0 + (x1 - x0) * 0.35, y0 - 24.0),
        (dur * 0.70, x0 + (x1 - x0) * 0.70, y1 + 18.0),
        (dur, x1, y1),
    ])
    keys = [KeyPose(0, 0.0, "carry_start", {}), KeyPose(n_frames - 1, dur, "carry_end", {})]
    bds = [BreakdownPose(n_frames // 2, dur * 0.5, "load_sway_apex", {})]

    def _fn(i, t, u, t_lead, u_lead, vx, vy, ax, ay):
        load_w = 0.4 + 0.6 * pollen_fill
        return {
            "pose_key": "three_quarter_r",
            "basket_attached": True,
            "pollen_fill": pollen_fill,
            "torso_lean_deg": 6.0 * load_w,
            "arm_r_deg": 8.0 * load_w,
            "basket_dy": 4.0 * load_w + 1.5 * math.sin(t * 3.0),
            "basket_tilt_target": -0.024 * ax - 0.016 * vx - 4.0 * math.sin(t * 2.4),
            "head_tilt_deg": -2.5 * math.sin(t_lead * 1.4),
            "gaze_x": 0.55,
            "gaze_y": 0.15,
            "wing_cadence_hz": 8.8 + 1.2 * load_w,
            "wing_amp_deg": 20.0,
            "mouth_viseme": "smile",
        }

    return _action_shell("carry_basket", n_frames, fps, arc, keys, bds, _fn, scale_px=scale_px, facing=facing)


def deposit_pollen(
    n_frames: int = 84,
    fps: float = 30.0,
    anchor_xy: tuple[float, float] = (960.0, 560.0),
    scale_px: float = 400.0,
    facing: float = 1.0,
) -> MotionClip:
    """4. deposit_pollen — Tilt woven basket to pour golden pollen arc (pollen_fill 0.90 -> 0.10)."""
    dur = (n_frames - 1) / float(fps)
    x0, y0 = anchor_xy
    arc = HermiteArc([
        (0.0, x0 - 20.0 * facing, y0 - 14.0),
        (dur * 0.45, x0 + 12.0 * facing, y0 + 6.0),
        (dur, x0, y0 - 6.0),
    ])
    keys = [
        KeyPose(0, 0.0, "basket_full", {"pollen_fill": 0.90}),
        KeyPose(int(n_frames * 0.50), dur * 0.50, "pour_tilt", {"pollen_fill": 0.45}),
        KeyPose(n_frames - 1, dur, "basket_lightened", {"pollen_fill": 0.10}),
    ]
    bds = [BreakdownPose(int(n_frames * 0.32), dur * 0.32, "tip_wrist", {})]

    def _fn(i, t, u, t_lead, u_lead, vx, vy, ax, ay):
        pour_env = math.sin(max(0.0, min(1.0, (u - 0.15) / 0.70)) * math.pi)
        fill = 0.90 - 0.80 * max(0.0, min(1.0, (u - 0.20) / 0.65))
        return {
            "pose_key": "forage_reach",
            "basket_attached": True,
            "pollen_fill": fill,
            "torso_lean_deg": 10.0 * pour_env,
            "head_nod_deg": 8.5 * pour_env,
            "gaze_x": 0.58,
            "gaze_y": 0.52,
            "arm_r_deg": -22.0 * pour_env,
            "basket_tilt_target": 22.0 * pour_env,
            "eyelid_state": "closed_happy" if u > 0.55 else "open",
            "wing_cadence_hz": 7.6,
            "wing_amp_deg": 18.0,
            "mouth_viseme": "smile",
        }

    return _action_shell("deposit_pollen", n_frames, fps, arc, keys, bds, _fn, scale_px=scale_px, facing=facing,
                         events={"pollen_sprinkle_active": (0.20, 0.85)})


def observe_flower(
    n_frames: int = 90,
    fps: float = 30.0,
    anchor_xy: tuple[float, float] = (860.0, 500.0),
    scale_px: float = 410.0,
    facing: float = 1.0,
) -> MotionClip:
    """5. observe_flower — Buoyant hover lean, gaze lock on petals, inquisitive head tilt & perked antennae."""
    dur = (n_frames - 1) / float(fps)
    x0, y0 = anchor_xy
    arc = HermiteArc([
        (0.0, x0 - 22.0 * facing, y0 + 8.0),
        (dur * 0.40, x0 + 8.0 * facing, y0 - 8.0),
        (dur, x0 + 14.0 * facing, y0),
    ])
    keys = [KeyPose(0, 0.0, "spot_flower", {}), KeyPose(n_frames - 1, dur, "attentive_hover", {})]
    bds = [BreakdownPose(n_frames // 2, dur * 0.5, "head_cock_curious", {})]

    def _fn(i, t, u, t_lead, u_lead, vx, vy, ax, ay):
        return {
            "pose_key": "three_quarter_r",
            "torso_lean_deg": 6.0 * math.sin(min(1.0, u * 1.6) * math.pi * 0.5),
            "head_tilt_deg": 12.0 * math.sin(min(1.0, u_lead * 1.8) * math.pi * 0.5) + 1.5 * math.sin(t * 1.7),
            "head_nod_deg": -3.5,
            "gaze_x": 0.72,
            "gaze_y": 0.28,
            "eyelid_state": "wide",
            "ant_l_deg": -8.0,
            "ant_r_deg": 15.0 + 2.5 * math.sin(t * 3.1),
            "wing_cadence_hz": 6.8,
            "wing_amp_deg": 15.5,
            "mouth_viseme": "smile",
        }

    return _action_shell("observe_flower", n_frames, fps, arc, keys, bds, _fn, scale_px=scale_px, facing=facing)


def smell_scent(
    n_frames: int = 90,
    fps: float = 30.0,
    anchor_xy: tuple[float, float] = (920.0, 560.0),
    scale_px: float = 420.0,
    facing: float = 1.0,
) -> MotionClip:
    """6. smell_scent — Lean toward bloom, close happy eyes, deep chest inhale/exhale, serene smile."""
    dur = (n_frames - 1) / float(fps)
    x0, y0 = anchor_xy
    arc = HermiteArc([
        (0.0, x0 - 14.0 * facing, y0 + 4.0),
        (dur * 0.45, x0 + 12.0 * facing, y0 - 8.0),
        (dur, x0 + 4.0 * facing, y0),
    ])
    keys = [
        KeyPose(0, 0.0, "lean_in", {}),
        KeyPose(int(n_frames * 0.48), dur * 0.48, "deep_inhale_crest", {}),
        KeyPose(n_frames - 1, dur, "blissful_exhale", {}),
    ]
    bds = [BreakdownPose(int(n_frames * 0.28), dur * 0.28, "eyes_close_happy", {})]

    def _fn(i, t, u, t_lead, u_lead, vx, vy, ax, ay):
        inhale = math.sin(min(1.0, u / 0.55) * math.pi * 0.5) if u < 0.55 else math.cos(((u - 0.55) / 0.45) * math.pi * 0.5)
        return {
            "pose_key": "three_quarter_r",
            "torso_lean_deg": 9.0 * math.sin(u * math.pi * 0.8),
            "head_nod_deg": -7.5 * inhale,
            "head_tilt_deg": 7.0 * inhale,
            "squash_y": 1.0 + 0.05 * inhale,
            "breath": 1.35 * inhale,
            "eyelid_state": "closed_happy",
            "blink_amt": 1.0 if 0.16 <= u <= 0.86 else 0.0,
            "ant_l_deg": -3.0,
            "ant_r_deg": 4.0,
            "wing_cadence_hz": 3.4,
            "wing_amp_deg": 8.5,
            "mouth_viseme": "smile",
        }

    return _action_shell("smell_scent", n_frames, fps, arc, keys, bds, _fn, scale_px=scale_px, facing=facing, acting_step_frames=3)


def read_map(
    n_frames: int = 96,
    fps: float = 30.0,
    anchor_xy: tuple[float, float] = (960.0, 620.0),
    scale_px: float = 400.0,
    facing: float = 1.0,
) -> MotionClip:
    """7. read_map — Uses read_map pose with two-hand map micro-tilts & left-right gaze scanning."""
    dur = (n_frames - 1) / float(fps)
    x0, y0 = anchor_xy
    arc = HermiteArc([
        (0.0, x0, y0),
        (dur * 0.5, x0 + 4.0, y0 + 2.0),
        (dur, x0, y0),
    ])
    keys = [KeyPose(0, 0.0, "scan_left", {"pose_key": "read_map"}), KeyPose(n_frames - 1, dur, "route_found", {"pose_key": "read_map"})]
    bds = [BreakdownPose(n_frames // 2, dur * 0.5, "scan_right_aha", {})]

    def _fn(i, t, u, t_lead, u_lead, vx, vy, ax, ay):
        scan_x = 0.72 * math.sin(u_lead * math.pi * 2.4 - 0.5)
        aha = 1.0 if u > 0.76 else 0.0
        return {
            "pose_key": "read_map",
            "prop_map_tilt_deg": 4.5 * math.sin(t * 1.9),
            "head_tilt_deg": -5.5 * scan_x,
            "head_nod_deg": 8.0 - 11.0 * aha + 2.0 * math.sin(t * 2.5),
            "gaze_x": scan_x,
            "gaze_y": 0.45 - 0.35 * aha,
            "eyelid_state": "wide" if aha > 0.5 else "open",
            "ant_l_deg": 4.0 + 6.0 * aha,
            "ant_r_deg": 7.0 + 8.0 * aha,
            "wing_cadence_hz": 3.0,
            "wing_amp_deg": 6.0,
            "mouth_viseme": "gasp" if aha > 0.5 else "closed",
        }

    return _action_shell("read_map", n_frames, fps, arc, keys, bds, _fn, scale_px=scale_px, facing=facing)


def handle_lantern(
    n_frames: int = 96,
    fps: float = 30.0,
    start_xy: tuple[float, float] = (740.0, 560.0),
    end_xy: tuple[float, float] = (1140.0, 520.0),
    scale_px: float = 400.0,
    facing: float = 1.0,
) -> MotionClip:
    """8. handle_lantern — Uses hold_lantern with pendulum swing lag & warm flickering point light."""
    dur = (n_frames - 1) / float(fps)
    x0, y0 = start_xy
    x1, y1 = end_xy
    arc = HermiteArc([
        (0.0, x0, y0),
        (dur * 0.40, x0 + (x1 - x0) * 0.42, y0 - 28.0),
        (dur * 0.78, x1 + 14.0 * facing, y1 + 10.0),
        (dur, x1, y1),
    ])
    keys = [
        KeyPose(0, 0.0, "raise_lantern", {"pose_key": "hold_lantern"}),
        KeyPose(int(n_frames * 0.55), dur * 0.55, "cast_light_ahead", {"pose_key": "hold_lantern"}),
        KeyPose(n_frames - 1, dur, "steady_glow", {"pose_key": "hold_lantern"}),
    ]
    bds = [BreakdownPose(int(n_frames * 0.78), dur * 0.78, "pendulum_follow_through", {})]

    def _fn(i, t, u, t_lead, u_lead, vx, vy, ax, ay):
        flicker = 0.90 + 0.10 * math.sin(t * 7.1 + 0.4 * math.sin(t * 3.3 * PHI)) * math.cos(t * 4.7 * SQRT2)
        lift = math.sin(min(1.0, u * 1.4) * math.pi * 0.5)
        return {
            "pose_key": "hold_lantern",
            "lantern_attached": True,
            "lantern_flicker": flicker,
            "lantern_light_strength": 0.68 + 0.16 * lift,
            "lantern_swing_target": -0.028 * ax - 0.018 * vx + 4.5 * math.sin(t * 2.1),
            "arm_r_deg": -14.0 * lift,
            "head_tilt_deg": -4.0 * math.sin(t_lead * 1.2),
            "gaze_x": 0.68,
            "gaze_y": -0.08,
            "eyelid_state": "open",
            "wing_cadence_hz": 5.4,
            "wing_amp_deg": 12.0,
        }

    return _action_shell("handle_lantern", n_frames, fps, arc, keys, bds, _fn, scale_px=scale_px, facing=facing)


def greet_friends(
    n_frames: int = 72,
    fps: float = 30.0,
    anchor_xy: tuple[float, float] = (960.0, 580.0),
    scale_px: float = 400.0,
    facing: float = 1.0,
) -> MotionClip:
    """9. greet_friends — Joyful vertical bounce, energetic wave, wing perk, warm laugh/smile."""
    dur = (n_frames - 1) / float(fps)
    x0, y0 = anchor_xy
    arc = HermiteArc([
        (0.0, x0, y0 + 10.0),
        (dur * 0.30, x0, y0 - 24.0),
        (dur * 0.65, x0, y0 + 4.0),
        (dur, x0, y0),
    ])
    keys = [KeyPose(0, 0.0, "spot_friends", {}), KeyPose(int(n_frames * 0.35), dur * 0.35, "wave_peak", {}), KeyPose(n_frames - 1, dur, "warm_smile", {})]
    bds = [BreakdownPose(int(n_frames * 0.55), dur * 0.55, "bounce_settle", {})]

    def _fn(i, t, u, t_lead, u_lead, vx, vy, ax, ay):
        wave = math.sin(t * 11.5) * math.sin(u * math.pi)
        return {
            "pose_key": "three_quarter_r",
            "squash_y": 1.0 + 0.07 * math.sin(u * math.pi * 2.0),
            "head_tilt_deg": -7.5 * math.sin(u_lead * math.pi),
            "head_nod_deg": -4.0 * math.sin(u_lead * math.pi * 2.0),
            "gaze_x": 0.45,
            "gaze_y": -0.10,
            "eyelid_state": "closed_happy",
            "blink_amt": 0.35 if 0.25 <= u <= 0.75 else 0.0,
            "arm_r_deg": -34.0 * math.sin(u * math.pi) + 22.0 * wave,
            "arm_r_extend": 0.75 * math.sin(u * math.pi),
            "ant_l_deg": 14.0,
            "ant_r_deg": 18.0,
            "wing_cadence_hz": 9.4,
            "wing_amp_deg": 21.0,
            "mouth_viseme": "laugh" if 0.22 <= u <= 0.72 else "smile",
        }

    return _action_shell("greet_friends", n_frames, fps, arc, keys, bds, _fn, scale_px=scale_px, facing=facing)


def help_character(
    n_frames: int = 84,
    fps: float = 30.0,
    anchor_xy: tuple[float, float] = (920.0, 600.0),
    scale_px: float = 400.0,
    facing: float = 1.0,
) -> MotionClip:
    """10. help_character — Empathetic forward lean, gentle two-arm reach, reassuring nod."""
    dur = (n_frames - 1) / float(fps)
    x0, y0 = anchor_xy
    arc = HermiteArc([
        (0.0, x0 - 16.0 * facing, y0),
        (dur * 0.45, x0 + 18.0 * facing, y0 + 10.0),
        (dur, x0 + 10.0 * facing, y0 + 4.0),
    ])
    keys = [KeyPose(0, 0.0, "notice_need", {}), KeyPose(int(n_frames * 0.45), dur * 0.45, "gentle_offer", {}), KeyPose(n_frames - 1, dur, "reassure", {})]
    bds = [BreakdownPose(int(n_frames * 0.72), dur * 0.72, "comfort_nod", {})]

    def _fn(i, t, u, t_lead, u_lead, vx, vy, ax, ay):
        reach = math.sin(min(1.0, u * 1.2) * math.pi * 0.75)
        nod = 6.5 * math.sin(max(0.0, u_lead - 0.55) / 0.45 * math.pi * 2.0) if u_lead > 0.55 else 0.0
        return {
            "pose_key": "three_quarter_r",
            "torso_lean_deg": 9.5 * reach,
            "head_tilt_deg": 9.0 * reach,
            "head_nod_deg": 5.0 * reach + nod,
            "gaze_x": 0.62,
            "gaze_y": 0.34,
            "eyelid_state": "soft_concern" if u < 0.65 else "closed_happy",
            "arm_l_deg": -14.0 * reach,
            "arm_r_deg": -18.0 * reach,
            "arm_l_extend": 0.55 * reach,
            "arm_r_extend": 0.70 * reach,
            "ant_l_deg": -4.0,
            "ant_r_deg": -1.0,
            "wing_cadence_hz": 4.2,
            "wing_amp_deg": 10.5,
            "mouth_viseme": "smile",
        }

    return _action_shell("help_character", n_frames, fps, arc, keys, bds, _fn, scale_px=scale_px, facing=facing)


ACTION_GENERATORS = {
    "forage": forage,
    "grasp": grasp,
    "carry_basket": carry_basket,
    "deposit_pollen": deposit_pollen,
    "observe_flower": observe_flower,
    "smell_scent": smell_scent,
    "read_map": read_map,
    "handle_lantern": handle_lantern,
    "greet_friends": greet_friends,
    "help_character": help_character,
}


def generate_action(name: str, **kwargs) -> MotionClip:
    if name not in ACTION_GENERATORS:
        raise ValueError(f"Unknown action '{name}'. Available: {sorted(ACTION_GENERATORS.keys())}")
    return ACTION_GENERATORS[name](**kwargs)
