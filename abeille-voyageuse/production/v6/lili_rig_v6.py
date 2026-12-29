"""
lili_rig_v6.py — Hierarchical 16-Part Articulated 2D Cel Animation Rig (V6)
for L'Abeille Voyageuse.

Key V6 Capabilities:
  - True 16-part hierarchical scene graph (pelvis -> torso -> collar/legs/arms/wings/backpack/
    basket/props/head -> hat -> hat_flower/antennae) driven by independent 3x3 affine matrices.
  - Decoupled Clocks at constant 30 FPS:
      * Stepped `On 2s` / `On 3s` clock (`quantize_acting_clock`) for torso lean, head turns,
        limb acting targets, and mouth visemes.
      * Unquantized `On 1s` clock for Hermite C2 trajectories, alias-free wings (3.2–6.4 Hz
        + directional downstroke motion-blur veil), opaque cel eyelid wipe blinks
        (`2f close / 2f hold / 3f open`), and `Spring1D` follow-through overlap.
  - Zero geometric eye replacement or PIL shape drawing on face ROI.
  - Full world-space telemetry (`subject_bbox`, `foot_world_pos`, `hand_world_pos`, `mouth_roi`,
    `mouth_viseme`, `acting_clock_frame`) returned from `composite_onto` and `render_rgba_with_telemetry`.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np

from pose_library_v6 import OrientationRigAssets, PoseBankV6


class Spring1D:
    """Critically/under-damped harmonic spring for organic follow-through & overlap."""

    def __init__(self, omega: float = 11.0, zeta: float = 0.56, value: float = 0.0):
        self.omega = float(omega)
        self.zeta = float(zeta)
        self.x = float(value)
        self.v = 0.0

    def reset(self, value: float = 0.0) -> None:
        self.x = float(value)
        self.v = 0.0

    def step(self, target: float, dt: float) -> float:
        if dt <= 0.0:
            return self.x
        # Sub-step for numerical stability even at large omega
        sub = max(1, int(math.ceil(dt * self.omega / 0.35)))
        h = dt / float(sub)
        for _ in range(sub):
            a = -2.0 * self.zeta * self.omega * self.v - (self.omega ** 2) * (self.x - target)
            self.v += a * h
            self.x += self.v * h
        return self.x


def hermite_eval(keys: list[tuple[float, float, float]], t: float) -> tuple[float, float, float, float]:
    """
    C2-smooth cubic Hermite evaluation over keyframes [(time, x, y), ...].
    Zero endpoint tangents provide natural ease-out launches & ease-in settles.
    Returns (x, y, vx, vy).
    """
    n = len(keys)
    if n == 0:
        return 0.0, 0.0, 0.0, 0.0
    if n == 1 or t <= keys[0][0]:
        return float(keys[0][1]), float(keys[0][2]), 0.0, 0.0
    if t >= keys[-1][0]:
        return float(keys[-1][1]), float(keys[-1][2]), 0.0, 0.0

    tx = [0.0] * n
    ty = [0.0] * n
    for i in range(1, n - 1):
        dt = max(1e-4, keys[i + 1][0] - keys[i - 1][0])
        tx[i] = (keys[i + 1][1] - keys[i - 1][1]) / dt
        ty[i] = (keys[i + 1][2] - keys[i - 1][2]) / dt

    seg = 0
    for i in range(n - 1):
        if keys[i][0] <= t <= keys[i + 1][0]:
            seg = i
            break

    t0, x0, y0 = keys[seg]
    t1, x1, y1 = keys[seg + 1]
    dt = max(1e-4, t1 - t0)
    u = (t - t0) / dt
    u2, u3 = u * u, u * u * u

    h00 = 2.0 * u3 - 3.0 * u2 + 1.0
    h10 = u3 - 2.0 * u2 + u
    h01 = -2.0 * u3 + 3.0 * u2
    h11 = u3 - u2
    x = h00 * x0 + h10 * dt * tx[seg] + h01 * x1 + h11 * dt * tx[seg + 1]
    y = h00 * y0 + h10 * dt * ty[seg] + h01 * y1 + h11 * dt * ty[seg + 1]

    dh00 = 6.0 * u2 - 6.0 * u
    dh10 = 3.0 * u2 - 4.0 * u + 1.0
    dh01 = -6.0 * u2 + 6.0 * u
    dh11 = 3.0 * u2 - 2.0 * u
    vx = (dh00 * x0 + dh10 * dt * tx[seg] + dh01 * x1 + dh11 * dt * tx[seg + 1]) / dt
    vy = (dh00 * y0 + dh10 * dt * ty[seg] + dh01 * y1 + dh11 * dt * ty[seg + 1]) / dt
    return float(x), float(y), float(vx), float(vy)


def quantize_acting_clock(frame_idx: int, acting_step_frames: int = 2) -> int:
    """Quantize key body acting & viseme frames onto On-1s/On-2s/On-3s cel cadence."""
    step = max(1, int(acting_step_frames))
    return (int(frame_idx) // step) * step


def natural_blink_curve(t: float, centers: list[float], fps: float = 30.0) -> float:
    """
    Authentic snappy Japanese 2D cel blink at 30 FPS:
      2f close (0.067s) -> 2f hold (0.067s) -> 3f open (0.100s).
    Never produces ghostly semi-transparent iris fades.
    """
    t_close = 2.0 / fps
    t_hold = 2.0 / fps
    t_open = 3.0 / fps
    for c in centers:
        dt = t - c
        if -t_close <= dt < 0.0:
            return min(1.0, (dt + t_close) / t_close)
        if 0.0 <= dt < t_hold:
            return 1.0
        if t_hold <= dt < t_hold + t_open:
            return max(0.0, 1.0 - (dt - t_hold) / t_open)
    return 0.0


@dataclass
class LiliArticulatedPoseV6:
    """Full 16-part articulated pose descriptor with decoupled 1s / 2s / 3s clock support."""

    orientation: str = "three_quarter_r"
    variant: str = "default"
    scale_px: float = 380.0
    facing: float = 1.0

    # Decoupled cel clock control
    frame_idx: int = 0
    acting_step_frames: int = 2  # 2 = On 2s, 3 = On 3s for body acting & mouth visemes

    # Root pelvis (continuous On 1s or stepped)
    pelvis_dx: float = 0.0
    pelvis_dy: float = 0.0
    body_tilt_deg: float = 0.0
    squash_y: float = 1.0
    breath: float = 0.0

    # Stepped key acting channels (quantized by acting_step_frames)
    torso_lean_deg: float = 0.0
    torso_squash: float = 1.0
    head_tilt_deg: float = 0.0
    head_nod_deg: float = 0.0
    head_dx: float = 0.0
    head_dy: float = 0.0
    arm_l_deg: float = 0.0
    arm_r_deg: float = 0.0
    arm_l_extend: float = 0.0
    arm_r_extend: float = 0.0
    leg_l_deg: float = 0.0
    leg_r_deg: float = 0.0
    leg_l_extend: float = 0.0
    leg_r_extend: float = 0.0

    # Basket & props
    basket_tilt_deg: float = 0.0
    basket_dy: float = 0.0
    pollen_fill: float = 0.0  # 0.0..1.0 golden pollen level inside woven basket
    prop_name: str | None = None  # "map" | "honey_jar" | "lantern" | None
    prop_hand: str = "r"  # "l" or "r"
    prop_swing_deg: float = 0.0

    # Continuous On 1s channels (wings, cel blink wipe, Spring1D overlap)
    wing_up_deg: float = 0.0
    wing_lo_deg: float = 0.0
    wing_blur: float = 0.0
    ant_l_deg: float = 0.0
    ant_r_deg: float = 0.0
    hat_bounce_dy: float = 0.0
    hat_tilt_deg: float = 0.0
    hat_flower_sway_deg: float = 0.0
    collar_squash: float = 1.0
    collar_dy: float = 0.0
    backpack_bounce_dy: float = 0.0
    backpack_tilt_deg: float = 0.0

    # Facial (only applied when eyes_visible == True)
    mouth_open: float = 0.0
    mouth_viseme: str = "closed"  # "closed" | "gasp" | "talk" | "laugh"
    blink_amt: float = 0.0
    eyelid_state: str = "closed_happy"

    # Atmospheric lighting integration
    rim_strength: float = 0.0
    rim_color: tuple[float, float, float] = (1.0, 0.92, 0.68)
    bounce_strength: float = 0.0
    bounce_color: tuple[float, float, float] = (0.94, 0.36, 0.24)
    tint: tuple[float, float, float] = (1.0, 1.0, 1.0)


# ---------------------------------------------------------------------------
# 2D Homogeneous Matrix Helpers
# ---------------------------------------------------------------------------

def _m_identity() -> np.ndarray:
    return np.eye(3, dtype=np.float64)


def _m_translate(dx: float, dy: float) -> np.ndarray:
    return np.array([[1.0, 0.0, dx], [0.0, 1.0, dy], [0.0, 0.0, 1.0]], dtype=np.float64)


def _m_rotate_around(px: float, py: float, deg: float) -> np.ndarray:
    if abs(deg) < 1e-4:
        return _m_identity()
    # Match cv2.getRotationMatrix2D convention (positive = CCW in pixel Y-down)
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    return np.array(
        [
            [c, s, px - c * px - s * py],
            [-s, c, py + s * px - c * py],
            [0.0, 0.0, 1.0],
        ],
        dtype=np.float64,
    )


def _m_scale_around(px: float, py: float, sx: float, sy: float) -> np.ndarray:
    if abs(sx - 1.0) < 1e-4 and abs(sy - 1.0) < 1e-4:
        return _m_identity()
    return np.array(
        [
            [sx, 0.0, px * (1.0 - sx)],
            [0.0, sy, py * (1.0 - sy)],
            [0.0, 0.0, 1.0],
        ],
        dtype=np.float64,
    )


def _warp_rgba(rgba: np.ndarray, M3: np.ndarray, interp: int = cv2.INTER_LINEAR) -> np.ndarray:
    if np.allclose(M3, np.eye(3), atol=1e-4):
        return rgba
    h, w = rgba.shape[:2]
    return cv2.warpAffine(
        rgba,
        M3[:2, :].astype(np.float32),
        (w, h),
        flags=interp,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(0, 0, 0, 0),
    )


def _alpha_over(dst: np.ndarray, src: np.ndarray) -> np.ndarray:
    sa = np.clip(src[:, :, 3:4], 0.0, 1.0)
    da = np.clip(dst[:, :, 3:4], 0.0, 1.0)
    out_a = np.clip(sa + da * (1.0 - sa), 0.0, 1.0)
    denom = np.maximum(out_a, 1e-5)
    out_rgb = (src[:, :, :3] * sa + dst[:, :, :3] * da * (1.0 - sa)) / denom
    return np.concatenate([out_rgb, out_a], axis=2)


def _transform_point(M3: np.ndarray, pt: tuple[float, float]) -> tuple[float, float]:
    v = M3 @ np.array([pt[0], pt[1], 1.0], dtype=np.float64)
    return float(v[0]), float(v[1])


def _transform_bbox(M3: np.ndarray, bbox: tuple[int, int, int, int]) -> list[float]:
    x0, y0, x1, y1 = bbox
    if x1 <= x0 or y1 <= y0:
        return [0.0, 0.0, 0.0, 0.0]
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    pts = [_transform_point(M3, c) for c in corners]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return [float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys))]


def _make_procedural_prop(prop_name: str, canvas_size: int) -> np.ndarray:
    """Painterly fallback prop RGBA if manifest does not bundle explicit prop_<name> sprite."""
    S = canvas_size
    arr = np.zeros((S, S, 4), dtype=np.float32)
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    cx, cy = S * 0.5, S * 0.5
    if prop_name == "map":
        rx, ry = S * 0.065, S * 0.050
        m = ((np.abs(xx - cx) <= rx) & (np.abs(yy - cy) <= ry)).astype(np.float32)
        m = cv2.GaussianBlur(m, (5, 5), 1.0)
        arr[:, :, 0] = 0.94
        arr[:, :, 1] = 0.87
        arr[:, :, 2] = 0.70
        arr[:, :, 3] = m
    elif prop_name == "honey_jar":
        d = ((xx - cx) / (S * 0.042)) ** 2 + ((yy - cy) / (S * 0.052)) ** 2
        m = np.clip((1.0 - d) * 6.0, 0.0, 1.0)
        arr[:, :, 0] = 0.98
        arr[:, :, 1] = 0.76
        arr[:, :, 2] = 0.22
        arr[:, :, 3] = m
    elif prop_name == "lantern":
        d = ((xx - cx) / (S * 0.044)) ** 2 + ((yy - cy) / (S * 0.058)) ** 2
        m = np.clip((1.0 - d) * 6.0, 0.0, 1.0)
        arr[:, :, 0] = 1.00
        arr[:, :, 1] = 0.85
        arr[:, :, 2] = 0.36
        arr[:, :, 3] = m
    return arr


class LiliRigV6:
    """
    Hierarchical 16-part articulated 2D rig driving PoseBankV6 assets with decoupled
    On-1s / On-2s / On-3s animation clocks and world-space joint telemetry.
    """

    def __init__(self, pose_bank: PoseBankV6):
        self.pose_bank = pose_bank
        self.last_telemetry: dict[str, Any] = {}
        self._acting_cache: dict[tuple[str, str], dict[str, Any]] = {}
        self._last_frame_seen: dict[tuple[str, str], int] = {}
        self._pollen_cache: dict[tuple[str, str, int, int], np.ndarray] = {}

    def _resolve_acting_channels(self, pose: LiliArticulatedPoseV6) -> tuple[dict[str, Any], int]:
        """
        Enforce decoupled cel clocks:
          - Key acting channels (torso lean, head tilt/nod, arms, legs, mouth viseme) step
            at `quantize_acting_clock(pose.frame_idx, pose.acting_step_frames)` when advancing
            across frames within the same beat.
          - Continuous On 1s channels (wings, blink_amt, Spring1D overlap, pelvis trajectory)
            always evaluate at the exact frame.
        """
        key = (pose.orientation, pose.variant)
        q_fi = quantize_acting_clock(pose.frame_idx, pose.acting_step_frames)
        prev_fi = self._last_frame_seen.get(key, -1)
        cached = self._acting_cache.get(key)

        fresh = {
            "torso_lean_deg": pose.torso_lean_deg,
            "torso_squash": pose.torso_squash,
            "head_tilt_deg": pose.head_tilt_deg,
            "head_nod_deg": pose.head_nod_deg,
            "head_dx": pose.head_dx,
            "head_dy": pose.head_dy,
            "arm_l_deg": pose.arm_l_deg,
            "arm_r_deg": pose.arm_r_deg,
            "arm_l_extend": pose.arm_l_extend,
            "arm_r_extend": pose.arm_r_extend,
            "leg_l_deg": pose.leg_l_deg,
            "leg_r_deg": pose.leg_r_deg,
            "leg_l_extend": pose.leg_l_extend,
            "leg_r_extend": pose.leg_r_extend,
            "mouth_open": pose.mouth_open,
            "mouth_viseme": pose.mouth_viseme,
        }

        if (
            cached is not None
            and pose.acting_step_frames > 1
            and pose.frame_idx > prev_fi
            and q_fi == cached["q_fi"]
            and cached["step"] == pose.acting_step_frames
        ):
            self._last_frame_seen[key] = pose.frame_idx
            return cached["values"], q_fi

        self._acting_cache[key] = {
            "q_fi": q_fi,
            "step": pose.acting_step_frames,
            "values": fresh,
        }
        self._last_frame_seen[key] = pose.frame_idx
        return fresh, q_fi

    def _compose_head_expression(
        self,
        assets: OrientationRigAssets,
        mouth_open: float,
        mouth_viseme: str,
        blink_amt: float,
        eyelid_state: str,
    ) -> tuple[np.ndarray, str]:
        head = assets.parts["head"].copy()
        if not assets.eyes_visible:
            return head, "none"

        h, w = head.shape[:2]
        active_viseme = mouth_viseme

        # 1. Stepped pixel-locked mouth viseme (ONLY inside mouth_roi_norm, honoring patch alpha!)
        if assets.mouth_visemes and assets.mouth_roi_norm is not None:
            mx0, my0, mx1, my1 = assets.mouth_roi_norm
            x0, y0 = max(0, int(mx0 * w) - 12), max(0, int(my0 * h) - 12)
            x1, y1 = min(w, int(mx1 * w) + 12), min(h, int(my1 * h) + 12)
            m_mask = np.zeros((h, w), dtype=np.float32)
            m_mask[y0:y1, x0:x1] = 1.0
            m_mask = cv2.GaussianBlur(m_mask, (15, 15), 4.0)[:, :, None]

            target_key = mouth_viseme
            if target_key == "closed" and mouth_open > 0.35:
                target_key = "talk" if "talk" in assets.mouth_visemes else ("gasp" if "gasp" in assets.mouth_visemes else "closed")
            elif target_key not in assets.mouth_visemes:
                target_key = "talk" if (mouth_open > 0.35 and "talk" in assets.mouth_visemes) else "closed"

            active_viseme = target_key
            base_mouth = assets.mouth_visemes.get("closed", head)
            target_mouth = assets.mouth_visemes.get(target_key, base_mouth)

            # Always anchor closed mouth patch first, then blend target viseme cleanly using patch alpha
            if "closed" in assets.mouth_visemes:
                cb = m_mask * base_mouth[:, :, 3:4]
                head[:, :, :3] = head[:, :, :3] * (1.0 - cb) + base_mouth[:, :, :3] * cb
                head[:, :, 3:4] = np.maximum(head[:, :, 3:4], cb)

            if target_key != "closed" or mouth_open > 0.16:
                weight = 1.0 if (target_key != "closed" and mouth_open >= 0.35) or mouth_viseme != "closed" else min(1.0, mouth_open / 0.35)
                blend = m_mask * target_mouth[:, :, 3:4] * weight
                head[:, :, :3] = head[:, :, :3] * (1.0 - blend) + target_mouth[:, :, :3] * blend
                head[:, :, 3:4] = np.maximum(head[:, :, 3:4], blend)

        # 2. On-1s non-ghosting opaque cel eyelid wipe (ONLY inside eye_roi_norm, honoring patch alpha!)
        if assets.eyelids and assets.eye_roi_norm is not None:
            ex0, ey0, ex1, ey1 = assets.eye_roi_norm
            x0, y0 = max(0, int(ex0 * w) - 12), max(0, int(ey0 * h) - 12)
            x1, y1 = min(w, int(ex1 * w) + 12), min(h, int(ey1 * h) + 12)
            e_box = np.zeros((h, w), dtype=np.float32)
            e_box[y0:y1, x0:x1] = 1.0
            e_box = cv2.GaussianBlur(e_box, (15, 15), 4.0)

            if "open" in assets.eyelids:
                open_lid = assets.eyelids["open"]
                oe = (e_box[:, :, None]) * open_lid[:, :, 3:4]
                head[:, :, :3] = head[:, :, :3] * (1.0 - oe) + open_lid[:, :, :3] * oe
                head[:, :, 3:4] = np.maximum(head[:, :, 3:4], oe)

            if blink_amt > 0.12:
                lid_key = eyelid_state if eyelid_state in assets.eyelids else "closed_happy"
                if lid_key not in assets.eyelids:
                    lid_keys = [k for k in assets.eyelids.keys() if k != "open"]
                    lid_key = lid_keys[0] if lid_keys else "open"
                lid_layer = assets.eyelids[lid_key]

                if blink_amt >= 0.82:
                    e_mask = (e_box[:, :, None]) * lid_layer[:, :, 3:4]
                else:
                    prog = (blink_amt - 0.12) / 0.70
                    ey_top = ey0 * h + 0.02 * (ey1 - ey0) * h
                    ey_bot = ey1 * h - 0.02 * (ey1 - ey0) * h
                    lid_y = ey_top + (ey_bot - ey_top) * prog
                    yy = np.arange(h, dtype=np.float32)[:, None]
                    wipe = np.clip((lid_y - yy) / 8.0, 0.0, 1.0)
                    e_mask = ((e_box * wipe)[:, :, None]) * lid_layer[:, :, 3:4]

                head[:, :, :3] = head[:, :, :3] * (1.0 - e_mask) + lid_layer[:, :, :3] * e_mask
                head[:, :, 3:4] = np.maximum(head[:, :, 3:4], e_mask)

        return head, active_viseme

    def _draw_basket_pollen_fill(self, basket_rgba: np.ndarray, pollen_fill: float) -> np.ndarray:
        """Render glowing golden pollen mound visibly filling the woven basket opening."""
        fill = max(0.0, min(1.0, float(pollen_fill)))
        if fill <= 0.02:
            return basket_rgba
        ys, xs = np.where(basket_rgba[:, :, 3] > 0.20)
        if len(ys) == 0:
            return basket_rgba

        out = basket_rgba.copy()
        bx0, by0, bx1, by1 = int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
        bw = max(8, bx1 - bx0)
        bh = max(8, by1 - by0)
        cx = 0.5 * (bx0 + bx1)
        cy = by0 + bh * (0.28 - 0.16 * fill)
        rx = bw * (0.26 + 0.14 * fill)
        ry = bh * (0.14 + 0.18 * fill)

        h, w = out.shape[:2]
        y0, y1 = max(0, int(cy - ry * 1.5)), min(h, int(cy + ry * 1.5) + 1)
        x0, x1 = max(0, int(cx - rx * 1.5)), min(w, int(cx + rx * 1.5) + 1)
        if x1 <= x0 or y1 <= y0:
            return out

        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        d = ((xx - cx) / max(1.0, rx)) ** 2 + ((yy - cy) / max(1.0, ry)) ** 2
        m = np.clip((1.0 - d) * 3.0, 0.0, 1.0) * fill
        # Shade warm golden pollen grains (darker rim, bright sunlit top)
        shade = np.clip(1.0 - 0.35 * ((yy - (cy - ry * 0.4)) / max(1.0, ry)), 0.65, 1.15)
        pol_r = np.clip(1.00 * shade, 0.0, 1.0)
        pol_g = np.clip(0.84 * shade, 0.0, 1.0)
        pol_b = np.clip(0.28 * shade, 0.0, 1.0)
        pol_rgb = np.stack([pol_r, pol_g, pol_b], axis=2)

        patch = out[y0:y1, x0:x1]
        a = m[:, :, None]
        patch[:, :, :3] = patch[:, :, :3] * (1.0 - a) + pol_rgb * a
        patch[:, :, 3:4] = np.maximum(patch[:, :, 3:4], a)
        return out

    def render_rgba_with_telemetry(self, pose: LiliArticulatedPoseV6) -> tuple[np.ndarray, dict[str, Any]]:
        """Render the 16-part hierarchical pose onto its reference RGBA canvas + compute local telemetry."""
        assets = self.pose_bank.get_orientation(pose.orientation, pose.variant)
        acting, q_fi = self._resolve_acting_channels(pose)

        w, h = assets.ref_size
        piv = assets.pivots

        def get_piv(key: str, fallback: tuple[float, float] = (w * 0.5, h * 0.5)) -> tuple[float, float]:
            return piv.get(key, fallback)

        torso_piv = get_piv("torso", (w * 0.5, h * 0.68))
        pelvis_piv = (torso_piv[0], torso_piv[1] + h * 0.08)
        head_piv = get_piv("head", (w * 0.5, h * 0.55))
        collar_piv = get_piv("collar", (w * 0.5, h * 0.58))
        hat_piv = get_piv("hat", (w * 0.5, h * 0.30))
        flower_piv = get_piv("hat_flower", (w * 0.36, h * 0.28))
        ant_l_piv = get_piv("ant_l", (w * 0.46, h * 0.22))
        ant_r_piv = get_piv("ant_r", (w * 0.56, h * 0.22))
        wing_up_piv = get_piv("wing_up", (w * 0.30, h * 0.42))
        wing_lo_piv = get_piv("wing_lo", (w * 0.30, h * 0.52))
        backpack_piv = get_piv("backpack", (w * 0.36, h * 0.62))
        arm_l_piv = get_piv("arm_l", (w * 0.42, h * 0.64))
        arm_r_piv = get_piv("arm_r", (w * 0.60, h * 0.64))
        leg_l_piv = get_piv("leg_l", (w * 0.44, h * 0.82))
        leg_r_piv = get_piv("leg_r", (w * 0.56, h * 0.82))
        basket_piv = get_piv("basket", (w * 0.68, h * 0.72))

        # Hierarchical matrices (3x3 homogeneous transforms in reference canvas coords)
        breath_sy = 1.0 + 0.016 * pose.breath
        breath_sx = 1.0 - 0.008 * pose.breath
        root_sy = max(0.75, pose.squash_y * breath_sy)
        root_sx = (1.0 / max(0.80, math.sqrt(pose.squash_y))) * breath_sx

        M_pelvis = (
            _m_translate(pose.pelvis_dx, pose.pelvis_dy)
            @ _m_rotate_around(pelvis_piv[0], pelvis_piv[1], pose.body_tilt_deg)
            @ _m_scale_around(pelvis_piv[0], pelvis_piv[1], root_sx, root_sy)
        )

        t_sy = max(0.80, acting["torso_squash"])
        t_sx = 1.0 / math.sqrt(t_sy)
        M_torso = (
            M_pelvis
            @ _m_rotate_around(torso_piv[0], torso_piv[1], acting["torso_lean_deg"])
            @ _m_scale_around(torso_piv[0], torso_piv[1], t_sx, t_sy)
        )

        M_wing_lo = M_torso @ _m_rotate_around(wing_lo_piv[0], wing_lo_piv[1], pose.wing_lo_deg)
        M_wing_up = M_torso @ _m_rotate_around(wing_up_piv[0], wing_up_piv[1], pose.wing_up_deg)
        M_backpack = (
            M_torso
            @ _m_translate(0.0, pose.backpack_bounce_dy)
            @ _m_rotate_around(backpack_piv[0], backpack_piv[1], pose.backpack_tilt_deg)
        )
        c_sy = max(0.80, pose.collar_squash)
        c_sx = 1.0 / math.sqrt(c_sy)
        M_collar = (
            M_torso
            @ _m_translate(0.0, pose.collar_dy)
            @ _m_scale_around(collar_piv[0], collar_piv[1], c_sx, c_sy)
        )

        M_leg_l = (
            M_pelvis
            @ _m_translate(0.0, acting["leg_l_extend"] * (h * 0.025))
            @ _m_rotate_around(leg_l_piv[0], leg_l_piv[1], acting["leg_l_deg"])
        )
        M_leg_r = (
            M_pelvis
            @ _m_translate(0.0, acting["leg_r_extend"] * (h * 0.025))
            @ _m_rotate_around(leg_r_piv[0], leg_r_piv[1], acting["leg_r_deg"])
        )

        M_arm_l = (
            M_torso
            @ _m_translate(acting["arm_l_extend"] * (w * 0.018), acting["arm_l_extend"] * (h * 0.010))
            @ _m_rotate_around(arm_l_piv[0], arm_l_piv[1], acting["arm_l_deg"])
        )
        M_arm_r = (
            M_torso
            @ _m_translate(acting["arm_r_extend"] * (w * 0.018), acting["arm_r_extend"] * (h * 0.010))
            @ _m_rotate_around(arm_r_piv[0], arm_r_piv[1], acting["arm_r_deg"])
        )

        M_basket = (
            M_torso
            @ _m_translate(acting["arm_r_extend"] * (w * 0.008), pose.basket_dy)
            @ _m_rotate_around(basket_piv[0], basket_piv[1], pose.basket_tilt_deg)
        )

        M_head = (
            M_torso
            @ _m_translate(acting["head_dx"], acting["head_dy"])
            @ _m_rotate_around(head_piv[0], head_piv[1], acting["head_tilt_deg"] + acting["head_nod_deg"] * 0.65)
            @ _m_scale_around(head_piv[0], head_piv[1], 1.0, max(0.88, 1.0 - 0.02 * abs(acting["head_nod_deg"]) / 15.0))
        )

        M_hat = (
            M_head
            @ _m_translate(0.0, pose.hat_bounce_dy)
            @ _m_rotate_around(hat_piv[0], hat_piv[1], pose.hat_tilt_deg)
        )
        M_hat_flower = M_hat @ _m_rotate_around(flower_piv[0], flower_piv[1], pose.hat_flower_sway_deg)
        M_ant_l = M_head @ _m_rotate_around(ant_l_piv[0], ant_l_piv[1], pose.ant_l_deg)
        M_ant_r = M_head @ _m_rotate_around(ant_r_piv[0], ant_r_piv[1], pose.ant_r_deg)

        part_matrices: dict[str, np.ndarray] = {
            "wing_lo": M_wing_lo,
            "wing_up": M_wing_up,
            "backpack": M_backpack,
            "leg_l": M_leg_l,
            "leg_r": M_leg_r,
            "torso": M_torso,
            "collar": M_collar,
            "arm_l": M_arm_l,
            "arm_r": M_arm_r,
            "basket": M_basket,
            "head": M_head,
            "hat": M_hat,
            "hat_flower": M_hat_flower,
            "ant_l": M_ant_l,
            "ant_r": M_ant_r,
        }

        head_img, active_viseme = self._compose_head_expression(
            assets,
            mouth_open=acting["mouth_open"],
            mouth_viseme=acting["mouth_viseme"],
            blink_amt=pose.blink_amt,
            eyelid_state=pose.eyelid_state,
        )

        canvas = np.zeros((h, w, 4), dtype=np.float32)
        part_bboxes_local: dict[str, list[float]] = {}

        for pkey in assets.z_order:
            if pkey not in assets.parts:
                continue
            M = part_matrices.get(pkey, M_torso)
            # Directional wing motion-blur veil behind active wing layer
            if pkey == "wing_lo" and pose.wing_blur > 0.05:
                for step_deg, alpha_mul in ((-9.0, 0.28), (-16.0, 0.14)):
                    Mv = M_torso @ _m_rotate_around(wing_lo_piv[0], wing_lo_piv[1], pose.wing_lo_deg + step_deg)
                    veil = _warp_rgba(assets.parts["wing_lo"], Mv)
                    veil[:, :, 3] *= float(alpha_mul * min(1.0, pose.wing_blur))
                    canvas = _alpha_over(canvas, veil)
            elif pkey == "wing_up" and pose.wing_blur > 0.05:
                for step_deg, alpha_mul in ((-12.0, 0.34), (-22.0, 0.16)):
                    Mv = M_torso @ _m_rotate_around(wing_up_piv[0], wing_up_piv[1], pose.wing_up_deg + step_deg)
                    veil = _warp_rgba(assets.parts["wing_up"], Mv)
                    veil[:, :, 3] *= float(alpha_mul * min(1.0, pose.wing_blur))
                    canvas = _alpha_over(canvas, veil)

            if pkey == "head":
                src = head_img
            elif pkey == "basket":
                src = self._draw_basket_pollen_fill(assets.parts["basket"], pose.pollen_fill)
            else:
                src = assets.parts[pkey]

            warped = _warp_rgba(src, M)
            canvas = _alpha_over(canvas, warped)
            if pkey in assets.part_bboxes:
                part_bboxes_local[pkey] = _transform_bbox(M, assets.part_bboxes[pkey])

        # Optional attached prop (`map` / `honey_jar` / `lantern`) swung from active hand pivot
        if pose.prop_name:
            prop_key = f"prop_{pose.prop_name}"
            hand_M = M_arm_l if pose.prop_hand == "l" else M_arm_r
            hand_piv = arm_l_piv if pose.prop_hand == "l" else arm_r_piv
            if prop_key in assets.parts:
                prop_src = assets.parts[prop_key]
                prop_piv = get_piv(prop_key, hand_piv)
                Mp = hand_M @ _m_rotate_around(prop_piv[0], prop_piv[1], pose.prop_swing_deg)
            else:
                prop_src = _make_procedural_prop(pose.prop_name, w)
                offset_x = hand_piv[0] - w * 0.5 + (w * 0.04 if pose.prop_hand == "r" else -w * 0.04)
                offset_y = hand_piv[1] - h * 0.5 + h * 0.05
                Mp = hand_M @ _m_translate(offset_x, offset_y) @ _m_rotate_around(w * 0.5, h * 0.5, pose.prop_swing_deg)
            canvas = _alpha_over(canvas, _warp_rgba(prop_src, Mp))

        # Atmospheric rim light & petal/environment bounce integration
        if pose.rim_strength > 0.01:
            a_u8 = np.clip(canvas[:, :, 3] * 255.0, 0, 255).astype(np.uint8)
            eroded = cv2.erode(a_u8, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13))).astype(np.float32) / 255.0
            edge = np.clip((canvas[:, :, 3] - eroded) * 1.35, 0.0, 1.0)
            yy = np.linspace(1.0, 0.14, h, dtype=np.float32)[:, None]
            rm = (cv2.GaussianBlur(edge * yy, (9, 9), 2.5) * pose.rim_strength * canvas[:, :, 3])[:, :, None]
            rc = np.array(pose.rim_color, dtype=np.float32)
            canvas[:, :, :3] = np.clip(canvas[:, :, :3] + rm * rc, 0.0, 1.0)

        if pose.bounce_strength > 0.01:
            bc = np.array(pose.bounce_color, dtype=np.float32)
            yy = np.linspace(0.0, 1.0, h, dtype=np.float32)
            bm = (np.clip((yy - 0.56) / 0.44, 0.0, 1.0) * pose.bounce_strength)[:, None, None] * canvas[:, :, 3:4]
            canvas[:, :, :3] = np.clip(canvas[:, :, :3] * (1.0 - bm * 0.36) + bc * (bm * 0.36), 0.0, 1.0)

        if pose.tint != (1.0, 1.0, 1.0):
            canvas[:, :, :3] = np.clip(canvas[:, :, :3] * np.array(pose.tint, dtype=np.float32), 0.0, 1.0)

        # Compute local joint & ROI positions for telemetry
        l_bb = part_bboxes_local.get("leg_l", [w * 0.44, h * 0.85, w * 0.48, h * 0.90])
        r_bb = part_bboxes_local.get("leg_r", [w * 0.52, h * 0.85, w * 0.56, h * 0.90])
        foot_local = (0.25 * (l_bb[0] + l_bb[2] + r_bb[0] + r_bb[2]), max(l_bb[3], r_bb[3]))

        hand_l_local = _transform_point(M_arm_l, (arm_l_piv[0] - w * 0.04, arm_l_piv[1] + h * 0.04))
        hand_r_local = _transform_point(M_arm_r, (arm_r_piv[0] + w * 0.04, arm_r_piv[1] + h * 0.04))

        mouth_roi_local = None
        if assets.mouth_roi_norm is not None:
            mx0, my0, mx1, my1 = assets.mouth_roi_norm
            mouth_roi_local = _transform_bbox(M_head, (int(mx0 * w), int(my0 * h), int(mx1 * w), int(my1 * h)))

        ys, xs = np.where(canvas[:, :, 3] > 0.04)
        subj_local = [float(xs.min()), float(ys.min()), float(xs.max()) + 1.0, float(ys.max()) + 1.0] if len(ys) else [0.0, 0.0, 0.0, 0.0]

        telemetry = {
            "orientation": pose.orientation,
            "variant": pose.variant,
            "acting_clock_frame": q_fi,
            "frame_idx": pose.frame_idx,
            "mouth_viseme": active_viseme,
            "mouth_open": float(acting["mouth_open"]),
            "blink_amt": float(pose.blink_amt),
            "pollen_fill": float(pose.pollen_fill),
            "foot_local_pos": [foot_local[0], foot_local[1]],
            "hand_local_pos": {"l": list(hand_l_local), "r": list(hand_r_local)},
            "mouth_roi_local": mouth_roi_local,
            "subject_bbox_local": subj_local,
            "part_bboxes_local": part_bboxes_local,
            "M_head": M_head.tolist(),
        }
        self.last_telemetry = telemetry
        return canvas, telemetry

    def render_rgba(self, pose: LiliArticulatedPoseV6) -> np.ndarray:
        """Render the 16-part articulated pose onto its reference RGBA canvas (updates `last_telemetry`)."""
        rgba, _ = self.render_rgba_with_telemetry(pose)
        return rgba

    def composite_onto(
        self,
        bg_rgb: np.ndarray,
        pose: LiliArticulatedPoseV6,
        cx: float,
        cy: float,
        foot_anchor: bool = False,
    ) -> dict[str, Any]:
        """
        Composite Lili onto `bg_rgb` (in-place float32 RGB [0, 1]) at `(cx, cy)` and return
        world-space telemetry (`subject_bbox`, `foot_world_pos`, `hand_world_pos`, `mouth_roi`, ...).
        """
        rgba, local_tel = self.render_rgba_with_telemetry(pose)
        h, w = rgba.shape[:2]

        # Normalize scale relative to visible character width (or ref canvas)
        s_bb = local_tel["subject_bbox_local"]
        char_w = max(1.0, s_bb[2] - s_bb[0])
        scale = float(pose.scale_px) / max(1.0, char_w)
        sx = scale * (1.0 if pose.facing >= 0 else -1.0)
        sy = scale

        px, py = local_tel["foot_local_pos"] if foot_anchor else (0.5 * (s_bb[0] + s_bb[2]), 0.5 * (s_bb[1] + s_bb[3]))
        tx = cx - sx * px
        ty = cy - sy * py

        M_world = np.array([[sx, 0.0, tx], [0.0, sy, ty], [0.0, 0.0, 1.0]], dtype=np.float64)

        def to_world_pt(pt: list[float] | tuple[float, float]) -> list[float]:
            return [round(float(sx * pt[0] + tx), 2), round(float(sy * pt[1] + ty), 2)]

        def to_world_box(bb: list[float] | None) -> list[float] | None:
            if bb is None:
                return None
            wx0, wy0 = sx * bb[0] + tx, sy * bb[1] + ty
            wx1, wy1 = sx * bb[2] + tx, sy * bb[3] + ty
            return [round(float(min(wx0, wx1)), 2), round(float(min(wy0, wy1)), 2),
                    round(float(max(wx0, wx1)), 2), round(float(max(wy0, wy1)), 2)]

        world_bbox = to_world_box(s_bb)
        bh, bw = bg_rgb.shape[:2]
        x0 = max(0, int(math.floor(world_bbox[0])) - 2)
        y0 = max(0, int(math.floor(world_bbox[1])) - 2)
        x1 = min(bw, int(math.ceil(world_bbox[2])) + 3)
        y1 = min(bh, int(math.ceil(world_bbox[3])) + 3)

        if x1 > x0 and y1 > y0:
            M_crop = np.array([[sx, 0.0, tx - x0], [0.0, sy, ty - y0]], dtype=np.float32)
            interp = cv2.INTER_CUBIC if pose.scale_px >= 480.0 else cv2.INTER_LINEAR
            warped = cv2.warpAffine(
                rgba, M_crop, (x1 - x0, y1 - y0),
                flags=interp, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0),
            )
            alpha = np.clip(warped[:, :, 3:4], 0.0, 1.0)
            bg_rgb[y0:y1, x0:x1] = bg_rgb[y0:y1, x0:x1] * (1.0 - alpha) + np.clip(warped[:, :, :3], 0.0, 1.0) * alpha

        world_tel = {
            "orientation": local_tel["orientation"],
            "variant": local_tel["variant"],
            "acting_clock_frame": local_tel["acting_clock_frame"],
            "frame_idx": local_tel["frame_idx"],
            "subject_bbox": world_bbox,
            "foot_world_pos": to_world_pt(local_tel["foot_local_pos"]),
            "hand_world_pos": {
                "l": to_world_pt(local_tel["hand_local_pos"]["l"]),
                "r": to_world_pt(local_tel["hand_local_pos"]["r"]),
            },
            "mouth_roi": to_world_box(local_tel["mouth_roi_local"]),
            "mouth_viseme": local_tel["mouth_viseme"],
            "mouth_open": local_tel["mouth_open"],
            "blink_amt": local_tel["blink_amt"],
            "pollen_fill": local_tel["pollen_fill"],
            "part_bboxes": {k: to_world_box(v) for k, v in local_tel["part_bboxes_local"].items()},
        }
        self.last_telemetry = world_tel
        return world_tel
