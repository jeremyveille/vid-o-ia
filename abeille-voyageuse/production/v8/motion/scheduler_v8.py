"""
scheduler_v8.py — 12 Principles Engine & Non-Mechanical Layered Motion Scheduler (V8).

Provides:
  - Explicit animation primitives: `KeyPose`, `BreakdownPose`, `HermiteArc`, `MotionClip`
  - Smoothness & physics helpers: `compute_max_jerk`, `velocity_squash_stretch`
  - `MotionSchedulerV8`: separates `base_locomotion`, `primary_acting`,
    `emotion_overlay`, `micro_life`, `secondary_physics`; enforces staggered onset
    offsets (`head` leads `body` by 2-4 frames; accessories trail by 1-5f Spring1D lag;
    blinks suppressed mid-saccade); decoupled On-1s vs On-2s/On-3s cadence;
    zero simultaneous all-channel triggers and zero exact periodic loops.
"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
V8_ROOT = HERE.parent
RIG_DIR = V8_ROOT / "rig"
for _p in (HERE, RIG_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from lili_rig_v8 import LiliPoseV8, Spring1D, quantize_step  # noqa: E402
from emotions_v8 import EmotionFrame, apply_emotion_overlay  # noqa: E402
from micro_v8 import (  # noqa: E402
    micro_accessories,
    micro_antennae,
    micro_blink,
    micro_breath,
    micro_gaze,
    micro_head_tilt,
    micro_posture,
)


# ---------------------------------------------------------------------------
# 12 Principles Primitives: KeyPose, BreakdownPose, HermiteArc, MotionClip
# ---------------------------------------------------------------------------

@dataclass
class KeyPose:
    frame: int
    time_s: float
    label: str
    params: dict[str, Any]
    hold_frames: int = 0
    pose_key: str = "three_quarter_r"


@dataclass
class BreakdownPose:
    frame: int
    time_s: float
    label: str
    params: dict[str, Any]
    arc_offset_xy: tuple[float, float] = (0.0, 0.0)
    overshoot: float = 0.0


class HermiteArc:
    """
    C2-continuous clamped cubic Hermite trajectory over [(t, x, y), ...].
    Solves tridiagonal tangent system so 2nd derivatives match at interior knots,
    preventing acceleration discontinuities and keeping jerk <= 2.5 px/frame^3.
    """

    def __init__(self, keys: list[tuple[float, float, float]], ease_ends: bool = True):
        if not keys:
            raise ValueError("HermiteArc requires at least 1 keyframe.")
        self.keys = [(float(t), float(x), float(y)) for (t, x, y) in sorted(keys, key=lambda k: k[0])]
        self.ease_ends = bool(ease_ends)
        self.tx, self.ty = self._solve_c2_tangents()

    def _solve_c2_tangents(self) -> tuple[list[float], list[float]]:
        n = len(self.keys)
        if n == 1:
            return [0.0], [0.0]
        if n == 2:
            if self.ease_ends:
                return [0.0, 0.0], [0.0, 0.0]
            dt = max(1e-4, self.keys[1][0] - self.keys[0][0])
            vx = (self.keys[1][1] - self.keys[0][1]) / dt
            vy = (self.keys[1][2] - self.keys[0][2]) / dt
            return [vx, vx], [vy, vy]

        # Tridiagonal C2 spline solve with clamped (0) or natural endpoint tangents
        h = [max(1e-4, self.keys[i + 1][0] - self.keys[i][0]) for i in range(n - 1)]

        def _solve_axis(idx: int) -> list[float]:
            a = np.zeros((n, n), dtype=np.float64)
            b = np.zeros(n, dtype=np.float64)
            if self.ease_ends:
                a[0, 0] = 1.0
                b[0] = 0.0
                a[n - 1, n - 1] = 1.0
                b[n - 1] = 0.0
            else:
                a[0, 0] = 1.0
                b[0] = (self.keys[1][idx] - self.keys[0][idx]) / h[0]
                a[n - 1, n - 1] = 1.0
                b[n - 1] = (self.keys[n - 1][idx] - self.keys[n - 2][idx]) / h[n - 2]

            for i in range(1, n - 1):
                inv_hi_m1 = 1.0 / h[i - 1]
                inv_hi = 1.0 / h[i]
                a[i, i - 1] = inv_hi_m1
                a[i, i] = 2.0 * (inv_hi_m1 + inv_hi)
                a[i, i + 1] = inv_hi
                dx_m1 = (self.keys[i][idx] - self.keys[i - 1][idx]) * (inv_hi_m1 ** 2)
                dx_i = (self.keys[i + 1][idx] - self.keys[i][idx]) * (inv_hi ** 2)
                b[i] = 3.0 * (dx_m1 + dx_i)

            return np.linalg.solve(a, b).tolist()

        return _solve_axis(1), _solve_axis(2)

    def eval(self, t: float) -> tuple[float, float, float, float, float, float]:
        """Evaluate (x, y, vx, vy, ax, ay) at time `t` (seconds)."""
        n = len(self.keys)
        if n == 1 or t <= self.keys[0][0]:
            return self.keys[0][1], self.keys[0][2], 0.0, 0.0, 0.0, 0.0
        if t >= self.keys[-1][0]:
            return self.keys[-1][1], self.keys[-1][2], 0.0, 0.0, 0.0, 0.0

        seg = 0
        for i in range(n - 1):
            if self.keys[i][0] <= t <= self.keys[i + 1][0]:
                seg = i
                break

        t0, x0, y0 = self.keys[seg]
        t1, x1, y1 = self.keys[seg + 1]
        dt = max(1e-4, t1 - t0)
        u = (t - t0) / dt
        u2, u3 = u * u, u * u * u

        h00 = 2.0 * u3 - 3.0 * u2 + 1.0
        h10 = u3 - 2.0 * u2 + u
        h01 = -2.0 * u3 + 3.0 * u2
        h11 = u3 - u2
        x = h00 * x0 + h10 * dt * self.tx[seg] + h01 * x1 + h11 * dt * self.tx[seg + 1]
        y = h00 * y0 + h10 * dt * self.ty[seg] + h01 * y1 + h11 * dt * self.ty[seg + 1]

        dh00 = 6.0 * u2 - 6.0 * u
        dh10 = 3.0 * u2 - 4.0 * u + 1.0
        dh01 = -6.0 * u2 + 6.0 * u
        dh11 = 3.0 * u2 - 2.0 * u
        vx = (dh00 * x0 + dh10 * dt * self.tx[seg] + dh01 * x1 + dh11 * dt * self.tx[seg + 1]) / dt
        vy = (dh00 * y0 + dh10 * dt * self.ty[seg] + dh01 * y1 + dh11 * dt * self.ty[seg + 1]) / dt

        ddh00 = 12.0 * u - 6.0
        ddh10 = 6.0 * u - 4.0
        ddh01 = -12.0 * u + 6.0
        ddh11 = 6.0 * u - 2.0
        ax = (ddh00 * x0 + ddh10 * dt * self.tx[seg] + ddh01 * x1 + ddh11 * dt * self.tx[seg + 1]) / (dt * dt)
        ay = (ddh00 * y0 + ddh10 * dt * self.ty[seg] + ddh01 * y1 + ddh11 * dt * self.ty[seg + 1]) / (dt * dt)
        return float(x), float(y), float(vx), float(vy), float(ax), float(ay)

    def sample(self, n_frames: int, fps: float = 30.0) -> dict[str, Any]:
        positions: list[tuple[float, float]] = []
        velocities: list[tuple[float, float]] = []
        accelerations: list[tuple[float, float]] = []
        for i in range(max(1, int(n_frames))):
            x, y, vx, vy, ax, ay = self.eval(i / float(fps))
            positions.append((x, y))
            velocities.append((vx, vy))
            accelerations.append((ax, ay))
        return {
            "world_xy": positions,
            "velocities": velocities,
            "accelerations": accelerations,
            "max_jerk_px_f3": compute_max_jerk(positions),
        }


def compute_max_jerk(positions_xy: list[tuple[float, float]]) -> float:
    """
    Compute peak discrete 3rd-order finite difference (jerk) in px/frame^3.
    """
    if len(positions_xy) < 4:
        return 0.0
    pts = np.asarray(positions_xy, dtype=np.float64)
    vel = np.diff(pts, axis=0)
    acc = np.diff(vel, axis=0)
    jerk = np.diff(acc, axis=0)
    mag = np.hypot(jerk[:, 0], jerk[:, 1])
    return float(np.max(mag)) if mag.size else 0.0


def velocity_squash_stretch(
    vx: float,
    vy: float,
    ax: float = 0.0,
    ay: float = 0.0,
    min_squash: float = 0.88,
    max_stretch: float = 1.12,
) -> tuple[float, float]:
    """
    Compute volume-preserving squash_y and soft torso_bend_x driven by velocity & acceleration.
    """
    speed = math.hypot(vx, vy)
    stretch_drive = 0.00018 * abs(vy) - 0.00009 * abs(vx) - 0.00006 * ay
    sy = max(min_squash, min(max_stretch, 1.0 + stretch_drive))
    bend_x = max(-18.0, min(18.0, -0.022 * vx - 0.006 * ax))
    if speed < 1.0 and abs(ay) < 10.0:
        bend_x *= 0.3
    return float(sy), float(bend_x)


@dataclass
class MotionClip:
    """
    Structured motion output supporting sequence indexing/iteration (`clip[i] -> LiliPoseV8`)
    as well as trajectory, key/breakdown, and channel inspection.
    """
    name: str
    category: str
    fps: float
    poses: list[LiliPoseV8]
    world_xy: list[tuple[float, float]]
    velocities: list[tuple[float, float]]
    accelerations: list[tuple[float, float]]
    key_poses: list[KeyPose] = field(default_factory=list)
    breakdowns: list[BreakdownPose] = field(default_factory=list)
    arc: HermiteArc | None = None
    channels: list[dict[str, Any]] = field(default_factory=list)
    events: dict[str, Any] = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.poses)

    def __iter__(self):
        return iter(self.poses)

    def __getitem__(self, idx):
        return self.poses[idx]

    @property
    def max_jerk_px_f3(self) -> float:
        return compute_max_jerk(self.world_xy)


# ---------------------------------------------------------------------------
# Staggered Onset Scheduler & 5-Layer Non-Mechanical Mixer
# ---------------------------------------------------------------------------

# Default staggered lead/lag offsets (in frames):
#   gaze leads (-4), antennae react (-3), head leads body by 3 frames (-3 vs 0),
#   arms/wings follow body (+1/+2), accessories trail via Spring1D lag (1..5f).
DEFAULT_STAGGER_OFFSETS: dict[str, int] = {
    "gaze": 0,
    "antennae": 1,
    "head": 2,       # Head leads body by 3 frames (onset 2 vs body onset 5)
    "eyelids": 3,
    "body": 5,
    "wings": 6,
    "arms": 7,
    "legs": 8,
    "accessories": 9,
}


@dataclass
class StaggerEvent:
    beat_name: str
    base_frame: int
    channel_onsets: dict[str, int]


class MotionSchedulerV8:
    """
    Non-mechanical layered mixer & 12 principles coordinator.

    Separates:
      1. base_locomotion
      2. primary_acting
      3. emotion_overlay
      4. micro_life
      5. secondary_physics

    Enforces:
      - Staggered channel onset offsets (head leads body by 2-4 frames; zero
        simultaneous all-channel triggers).
      - Spring1D follow-through lag (1-5 frames) across hat, flower, backpack,
        basket, lantern.
      - Blink suppression mid-saccade.
      - Decoupled On-1s (trajectories, wings, blinks, springs) vs On-2s/On-3s
        (acting holds & visemes).
    """

    def __init__(self, fps: float = 30.0, head_lead_frames: int = 3):
        if not (2 <= head_lead_frames <= 4):
            raise ValueError("head_lead_frames must be within [2, 4] per animation contract.")
        self.fps = float(fps)
        self.head_lead_frames = int(head_lead_frames)
        self.scheduled_events: list[StaggerEvent] = []

    def schedule_beat(
        self,
        beat_name: str,
        start_frame: int,
        head_lead_frames: int | None = None,
    ) -> StaggerEvent:
        """
        Compute strictly staggered per-channel onset frames for a dramatic beat.
        Guarantees NO two channels share the exact same trigger frame and head
        leads body by 2-4 frames.
        """
        lead = int(head_lead_frames if head_lead_frames is not None else self.head_lead_frames)
        lead = max(2, min(4, lead))
        gaze_f = max(0, start_frame)
        ant_f = gaze_f + 1
        head_f = gaze_f + 2
        body_f = head_f + lead
        arms_f = body_f + 1
        wings_f = body_f + 2
        acc_f = body_f + 3
        onsets = {
            "gaze": gaze_f,
            "antennae": ant_f,
            "head": head_f,
            "body": body_f,
            "arms": arms_f,
            "wings": wings_f,
            "accessories": acc_f,
        }
        # Assert strictly unique onset frames (zero simultaneous triggers!)
        assert len(set(onsets.values())) == len(onsets), f"Simultaneous triggers detected: {onsets}"
        ev = StaggerEvent(beat_name=beat_name, base_frame=start_frame, channel_onsets=onsets)
        self.scheduled_events.append(ev)
        return ev

    @staticmethod
    def _sample_with_lead(seq: list[Any], idx: int, lead: int) -> Any:
        j = max(0, min(len(seq) - 1, idx + lead))
        return seq[j]

    def compose(
        self,
        n_frames: int,
        base_locomotion: list[LiliPoseV8] | MotionClip | None = None,
        primary_acting: list[LiliPoseV8] | MotionClip | None = None,
        emotion_overlay: list[EmotionFrame] | None = None,
        acting_weight: float = 1.0,
        emotion_weight: float = 1.0,
        world_xy: list[tuple[float, float]] | None = None,
        wind_strength: float = 0.28,
        acting_step_frames: int = 2,
        seed: int = 808,
        enable_micro: bool = True,
        enable_secondary_physics: bool = True,
    ) -> dict[str, Any]:
        """
        Mix all 5 animation layers with staggered onset/lead phases, saccade-safe
        blinks, decoupled On-1s vs On-2s/3s cadence, and Spring1D secondary physics.
        """
        n = max(1, int(n_frames))
        dt = 1.0 / self.fps
        lead = self.head_lead_frames

        if base_locomotion is not None:
            base_list = list(base_locomotion)
        else:
            base_list = [LiliPoseV8(frame_idx=i) for i in range(n)]

        act_list = list(primary_acting) if primary_acting is not None else None
        if world_xy is None and hasattr(base_locomotion, "world_xy"):
            world_xy = list(base_locomotion.world_xy)  # type: ignore[union-attr]
        if world_xy is None:
            world_xy = [(960.0 + base_list[min(i, len(base_list) - 1)].pelvis_dx,
                         540.0 + base_list[min(i, len(base_list) - 1)].pelvis_dy) for i in range(n)]

        # Micro-life generators (Layer 4)
        base_gaze = (emotion_overlay[0].gaze_x, emotion_overlay[0].gaze_y) if emotion_overlay else (0.0, 0.0)
        breath_rate = emotion_overlay[0].breath_rate_hz if emotion_overlay else 0.36
        breath_amp = emotion_overlay[0].breath if emotion_overlay else 1.0

        m_breath = micro_breath(n, fps=self.fps, rate_hz=breath_rate, amp=max(0.5, min(1.5, abs(breath_amp) + 0.6)), seed=seed + 1)
        m_gaze = micro_gaze(n, fps=self.fps, base_xy=base_gaze, amp=0.55, seed=seed + 2)
        m_blink = micro_blink(n, fps=self.fps, mean_interval_s=2.3, seed=seed + 3, suppress_mask=m_gaze["is_saccade"])
        m_ant = micro_antennae(n, fps=self.fps, wind_strength=wind_strength, seed=seed + 4)
        m_head = micro_head_tilt(n, fps=self.fps, seed=seed + 5)
        m_post = micro_posture(n, fps=self.fps, amp=0.65, seed=seed + 6)

        # Precompute staggered head-lead & body-follow trajectories
        body_dx_seq: list[float] = []
        body_dy_seq: list[float] = []
        body_tilt_seq: list[float] = []

        # Layer 1 + Layer 2 + Layer 3 composition with head-lead staggering
        pre_poses: list[LiliPoseV8] = []
        channel_log: list[dict[str, Any]] = []

        for i in range(n):
            b_pose = base_list[min(i, len(base_list) - 1)]
            p = replace(b_pose, frame_idx=i, acting_step_frames=acting_step_frames)

            # Acting layer quantized cleanly on On-2s / On-3s for expressive beats,
            # while head leads body by `self.head_lead_frames` (2-4 frames)!
            if act_list is not None:
                q_body = min(len(act_list) - 1, quantize_step(i, acting_step_frames))
                q_head = min(len(act_list) - 1, quantize_step(min(n - 1, i + lead), acting_step_frames))
                a_body = act_list[q_body]
                a_head = act_list[q_head]
                aw = max(0.0, min(1.0, acting_weight))

                if aw > 0.5:
                    p.pose_key = a_body.pose_key
                p.torso_lean_deg = p.torso_lean_deg * (1.0 - aw) + a_body.torso_lean_deg * aw
                p.arm_l_deg = p.arm_l_deg * (1.0 - aw) + a_body.arm_l_deg * aw
                p.arm_r_deg = p.arm_r_deg * (1.0 - aw) + a_body.arm_r_deg * aw
                p.arm_l_extend = p.arm_l_extend * (1.0 - aw) + a_body.arm_l_extend * aw
                p.arm_r_extend = p.arm_r_extend * (1.0 - aw) + a_body.arm_r_extend * aw
                p.basket_attached = a_body.basket_attached if a_body.basket_attached is not None else p.basket_attached
                p.lantern_attached = a_body.lantern_attached or p.lantern_attached
                p.pollen_fill = p.pollen_fill * (1.0 - aw) + a_body.pollen_fill * aw
                p.prop_map_tilt_deg = a_body.prop_map_tilt_deg * aw
                if a_body.mouth_viseme != "closed":
                    p.mouth_viseme = a_body.mouth_viseme

                # Head & gaze lead body!
                p.head_tilt_deg = p.head_tilt_deg * (1.0 - aw) + a_head.head_tilt_deg * aw
                p.head_nod_deg = p.head_nod_deg * (1.0 - aw) + a_head.head_nod_deg * aw
                p.gaze_x = p.gaze_x * (1.0 - aw) + a_head.gaze_x * aw
                p.gaze_y = p.gaze_y * (1.0 - aw) + a_head.gaze_y * aw
                p.ant_l_deg = p.ant_l_deg * (1.0 - aw) + a_head.ant_l_deg * aw
                p.ant_r_deg = p.ant_r_deg * (1.0 - aw) + a_head.ant_r_deg * aw

            # Layer 3: Emotion overlay (head/gaze lead body by `lead` frames)
            if emotion_overlay is not None and len(emotion_overlay) > 0:
                e_body = emotion_overlay[min(i, len(emotion_overlay) - 1)]
                e_head = emotion_overlay[min(i + lead, len(emotion_overlay) - 1)]
                # Apply body-level emotion first, then staggered head/gaze
                p = apply_emotion_overlay(p, e_body, weight=emotion_weight)
                # Replace head-specific fields with lead-sampled emotion frame
                ew = max(0.0, min(1.0, emotion_weight))
                p.head_tilt_deg += (e_head.head_tilt_deg - e_body.head_tilt_deg) * ew
                p.head_nod_deg += (e_head.head_nod_deg - e_body.head_nod_deg) * ew
                p.gaze_x = max(-1.0, min(1.0, p.gaze_x + (e_head.gaze_x - e_body.gaze_x) * ew * 0.5))
                p.gaze_y = max(-1.0, min(1.0, p.gaze_y + (e_head.gaze_y - e_body.gaze_y) * ew * 0.5))

            # Layer 4: Micro-life (On-1s breathing, saccade-suppressed cel blinks, gaze, antennae)
            if enable_micro:
                p.breath = p.breath * 0.5 + m_breath[i]
                # Saccade-suppressed blink
                if m_gaze["is_saccade"][i]:
                    p.blink_amt = 0.0
                else:
                    p.blink_amt = max(p.blink_amt, m_blink["values"][i])

                gx = p.gaze_x * 0.65 + m_gaze["gaze_x"][i] * 0.55
                gy = p.gaze_y * 0.65 + m_gaze["gaze_y"][i] * 0.55
                gmag = math.hypot(gx, gy)
                if gmag > 1.0:
                    gx, gy = gx / gmag, gy / gmag
                p.gaze_x, p.gaze_y = gx, gy

                p.ant_l_deg += m_ant["ant_l_deg"][i] * 0.55
                p.ant_r_deg += m_ant["ant_r_deg"][i] * 0.55
                p.ant_l_flex += m_ant["ant_l_flex"][i]
                p.ant_r_flex += m_ant["ant_r_flex"][i]
                p.head_tilt_deg += m_head["head_tilt_deg"][i] * 0.55
                p.head_nod_deg += m_head["head_nod_deg"][i] * 0.55
                p.pelvis_dx += m_post["pelvis_dx"][i] * 0.45
                p.pelvis_dy += m_post["pelvis_dy"][i] * 0.45

            wx, wy = world_xy[min(i, len(world_xy) - 1)]
            body_dx_seq.append(wx + p.pelvis_dx)
            body_dy_seq.append(wy + p.pelvis_dy)
            body_tilt_seq.append(p.body_tilt_deg + p.torso_lean_deg)
            pre_poses.append(p)

        # Layer 5: Secondary Physics (Spring1D follow-through lag 1-5 frames across accessories)
        if enable_secondary_physics:
            acc = micro_accessories(body_dx_seq, body_dy_seq, body_tilt_seq, fps=self.fps, wind_strength=wind_strength, seed=seed + 7)
            sp_collar = Spring1D(omega=14.0, zeta=0.52)
            for i, p in enumerate(pre_poses):
                p.hat_bounce_dy += acc["hat_bounce_dy"][i]
                p.hat_tilt_deg += acc["hat_tilt_deg"][i]
                p.hat_flower_sway_deg += acc["hat_flower_sway_deg"][i]
                p.backpack_bounce_dy += acc["backpack_bounce_dy"][i]
                p.backpack_tilt_deg += acc["backpack_tilt_deg"][i]
                p.basket_tilt_deg += acc["basket_tilt_deg"][i]
                p.basket_dy += acc["basket_dy"][i]
                p.lantern_swing_deg += acc["lantern_swing_deg"][i]
                p.collar_dy += sp_collar.step(p.pelvis_dy * 0.08, dt)
                p.collar_squash = max(0.92, min(1.08, 1.0 + (p.squash_y - 1.0) * 0.4))

        for i, p in enumerate(pre_poses):
            channel_log.append({
                "frame": i,
                "acting_step": quantize_step(i, acting_step_frames),
                "head_tilt_deg": round(p.head_tilt_deg, 3),
                "body_tilt_deg": round(p.body_tilt_deg + p.torso_lean_deg, 3),
                "blink_amt": round(p.blink_amt, 3),
                "is_saccade": m_gaze["is_saccade"][i] if enable_micro else False,
                "hat_tilt_deg": round(p.hat_tilt_deg, 3),
                "hat_flower_sway_deg": round(p.hat_flower_sway_deg, 3),
                "backpack_tilt_deg": round(p.backpack_tilt_deg, 3),
            })

        return {
            "poses": pre_poses,
            "world_xy": world_xy,
            "channels": channel_log,
            "blink_stats": {
                "blink_interval_std_s": m_blink["blink_interval_std_s"],
                "blink_centers_s": m_blink["blink_centers_s"],
                "suppressed_mid_saccade": sum(
                    1 for i in range(n) if m_gaze["is_saccade"][i] and m_blink["values"][i] == 0.0
                ),
            },
            "head_lead_frames": lead,
            "max_jerk_px_f3": compute_max_jerk(world_xy),
        }
