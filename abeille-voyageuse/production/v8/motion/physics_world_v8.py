"""
physics_world_v8.py — True Physical & Lighting Interactions + Secondary Cast Helpers (V8).

Implements:
  1. PetalPhysicsSpring & grounded contact shadow (spring-coupled painted petal
     weight deflection >= 6.0 px on landing/forage, stem torque, shadow scaling
     with vy and dist_to_petal).
  2. BasketPendulumState ODE driven by (ax, ay) + dynamic pollen_fill (0..1)
     golden pollen grain buildup & sprinkle particles.
  3. VegetationLayer Z-layered foreground/background painted stem/bloom occlusion.
  4. LanternLightField & environmental lighting (flickering 2D point light on
     Lili via EnvLightSpec + projected ground/petal light pool + ambient/rim).
  5. Secondary cast V8 helpers: individualized per-bloom sway with phase lag,
     pixel-locked mouth/eye ROI visemes & blinks, eye-line gaze tracking toward Lili.
"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
V8_ROOT = HERE.parent
PROD_ROOT = V8_ROOT.parent
RIG_DIR = V8_ROOT / "rig"
V7_DIR = PROD_ROOT / "v7"

for p in (RIG_DIR, V7_DIR):
    if p.exists() and str(p) not in sys.path:
        sys.path.insert(0, str(p))

from lili_rig_v8 import EnvLightSpec, LiliCinemaRigV8, LiliPoseV8, W, H  # noqa: E402

try:
    from living_world_v7 import (
        extract_painted_poppy_foreground,
        warp_painted_petal_dip,
        draw_lantern_pool_v7,
    )
except Exception:  # pragma: no cover - fallback if v7 absent
    extract_painted_poppy_foreground = None
    warp_painted_petal_dip = None
    draw_lantern_pool_v7 = None

PHI = (1.0 + math.sqrt(5.0)) * 0.5
SQRT2 = math.sqrt(2.0)


# ---------------------------------------------------------------------------
# 1. Painted Petal Weight, Contact Deflection & Grounded Shadow
# ---------------------------------------------------------------------------

class PetalPhysicsSpring:
    """
    Damped spring ODE coupling Lili's foot proximity, vertical impact velocity (vy),
    and resting body weight to the hand-painted poppy petal (`dip_px` and stem torque `sway_px`).
    """

    def __init__(
        self,
        omega: float = 11.5,
        zeta: float = 0.42,
        rest_weight_dip_px: float = 8.5,
        contact_threshold_px: float = 42.0,
    ):
        self.omega = float(omega)
        self.zeta = float(zeta)
        self.rest_weight_dip_px = float(rest_weight_dip_px)
        self.contact_threshold_px = float(contact_threshold_px)
        self.dip_px = 0.0
        self.dip_vel = 0.0
        self.sway_px = 0.0
        self.sway_vel = 0.0
        self.in_contact = False

    def reset(self) -> None:
        self.dip_px = 0.0
        self.dip_vel = 0.0
        self.sway_px = 0.0
        self.sway_vel = 0.0
        self.in_contact = False

    def step(
        self,
        dist_to_petal_px: float,
        vy_px_s: float = 0.0,
        vx_px_s: float = 0.0,
        weight_factor: float = 1.0,
        dt: float = 1.0 / 30.0,
    ) -> dict[str, float | bool]:
        """
        Advance petal spring by `dt`. When Lili touches or presses into the petal
        (`dist_to_petal_px <= contact_threshold_px`), vertical impact & weight bend
        the petal (`dip_px >= 6.0` on landing/forage) and induce lateral stem torque.
        """
        contact = dist_to_petal_px <= self.contact_threshold_px
        proximity = max(0.0, min(1.0, 1.0 - dist_to_petal_px / max(1.0, self.contact_threshold_px * 1.35)))

        if contact and not self.in_contact:
            # Impact momentum impulse on touchdown
            impact = max(25.0, min(260.0, abs(vy_px_s) * 0.55 + 55.0))
            self.dip_vel += impact * weight_factor
            self.sway_vel += vx_px_s * 0.22
        self.in_contact = contact

        target_dip = (self.rest_weight_dip_px * weight_factor) if contact else (2.2 * proximity * weight_factor)
        target_sway = (vx_px_s * 0.025) if contact else 0.0

        sub = max(1, int(math.ceil(dt * self.omega / 0.30)))
        h = dt / float(sub)
        for _ in range(sub):
            a_d = -2.0 * self.zeta * self.omega * self.dip_vel - (self.omega ** 2) * (self.dip_px - target_dip)
            self.dip_vel += a_d * h
            self.dip_px += self.dip_vel * h

            a_s = -2.0 * 0.48 * 8.5 * self.sway_vel - (8.5 ** 2) * (self.sway_px - target_sway)
            self.sway_vel += a_s * h
            self.sway_px += self.sway_vel * h

        self.dip_px = float(max(-6.0, min(28.0, self.dip_px)))
        self.sway_px = float(max(-16.0, min(16.0, self.sway_px)))
        return {
            "in_contact": contact,
            "dip_px": round(self.dip_px, 4),
            "sway_px": round(self.sway_px, 4),
            "stem_torque_deg": round(self.sway_px * 0.45 + self.dip_px * 0.18, 4),
        }


def compute_contact_shadow(
    vy_px_s: float,
    dist_to_petal_px: float,
    max_dist_px: float = 180.0,
    base_rx: float = 74.0,
    base_ry: float = 17.0,
) -> dict[str, float]:
    """
    Grounded contact shadow intensity & ellipse radii scaling dynamically with
    Lili's vertical velocity (`vy`) and proximity (`dist_to_petal`).
    """
    prox = max(0.0, min(1.0, 1.0 - max(0.0, dist_to_petal_px) / max(1.0, max_dist_px)))
    # Descending/landing increases contact focus; high speed softens shadow slightly
    vel_factor = max(0.65, min(1.22, 1.05 - 0.0005 * abs(vy_px_s) + (0.12 if vy_px_s > 20.0 else 0.0)))
    strength = max(0.0, min(1.0, (prox ** 1.35) * vel_factor))
    spread = 1.0 + (1.0 - prox) * 0.45
    return {
        "strength": round(float(strength), 4),
        "rx": round(float(base_rx * spread), 2),
        "ry": round(float(base_ry * spread), 2),
    }


def apply_petal_deflection(
    frame: np.ndarray,
    center_xy: tuple[float, float],
    dip_px: float,
    sway_px: float = 0.0,
    radius_x: float = 215.0,
    radius_y: float = 115.0,
) -> np.ndarray:
    """
    Apply localized elastic bend directly onto a hand-painted poppy petal (`frame` in float32 [0,1]).
    """
    if abs(dip_px) < 0.05 and abs(sway_px) < 0.05:
        return frame
    if warp_painted_petal_dip is not None and frame.shape[:2] == (H, W):
        return warp_painted_petal_dip(frame, center_xy, dip_px=dip_px, radius_x=radius_x, radius_y=radius_y, sway_px=sway_px)

    fh, fw = frame.shape[:2]
    cx, cy = center_xy
    x0 = max(0, int(cx - radius_x * 1.45))
    y0 = max(0, int(cy - radius_y * 1.55))
    x1 = min(fw, int(cx + radius_x * 1.45))
    y1 = min(fh, int(cy + radius_y * 1.55))
    if x1 <= x0 or y1 <= y0:
        return frame

    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    nx = (xx - cx) / max(1.0, radius_x)
    ny = (yy - cy) / max(1.0, radius_y)
    bell = np.exp(-(nx * nx * 1.25 + ny * ny * 1.40))
    map_x = xx - sway_px * bell
    map_y = yy - dip_px * bell
    out = frame.copy()
    patch_warped = cv2.remap(
        frame, map_x.astype(np.float32), map_y.astype(np.float32),
        interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101,
    )
    shade = 1.0 - (0.09 * max(0.0, dip_px / 22.0) * bell)[:, :, None]
    out[y0:y1, x0:x1] = np.clip(patch_warped * shade, 0.0, 1.0)
    return out


# ---------------------------------------------------------------------------
# 2. Basket Pendulum ODE & Dynamic Golden Pollen Load
# ---------------------------------------------------------------------------

class BasketPendulumState:
    """
    Physical pendulum ODE for Lili's woven pollen basket driven by (ax, ay)
    acceleration, coupled with dynamic `pollen_fill` (0.0..1.0).
    """

    def __init__(
        self,
        omega: float = 7.4,
        zeta: float = 0.34,
        initial_fill: float = 0.20,
    ):
        self.omega = float(omega)
        self.zeta = float(zeta)
        self.theta_deg = 0.0
        self.theta_vel = 0.0
        self.dy_px = 0.0
        self.dy_vel = 0.0
        self.pollen_fill = max(0.0, min(1.0, float(initial_fill)))

    def step(
        self,
        ax_px_s2: float,
        ay_px_s2: float,
        fill_delta: float = 0.0,
        dt: float = 1.0 / 30.0,
    ) -> dict[str, float]:
        self.pollen_fill = max(0.0, min(1.0, self.pollen_fill + fill_delta))
        # Heavier basket slightly lowers natural frequency and increases inertia
        eff_omega = self.omega * (1.0 - 0.14 * self.pollen_fill)
        drive_deg = -0.024 * ax_px_s2 * (0.75 + 0.45 * self.pollen_fill)
        drive_y = -0.0045 * ay_px_s2 * (0.75 + 0.45 * self.pollen_fill)

        sub = max(1, int(math.ceil(dt * eff_omega / 0.28)))
        h = dt / float(sub)
        for _ in range(sub):
            # Nonlinear gravity restoring torque with vertical acceleration modulation
            grav_scale = max(0.4, min(2.0, 1.0 + ay_px_s2 / 980.0))
            a_th = (
                -2.0 * self.zeta * eff_omega * self.theta_vel
                - (eff_omega ** 2) * grav_scale * self.theta_deg
                + (eff_omega ** 2) * drive_deg
            )
            self.theta_vel += a_th * h
            self.theta_deg += self.theta_vel * h

            a_dy = -2.0 * 0.55 * 11.0 * self.dy_vel - (11.0 ** 2) * (self.dy_px - drive_y)
            self.dy_vel += a_dy * h
            self.dy_px += self.dy_vel * h

        self.theta_deg = float(max(-28.0, min(28.0, self.theta_deg)))
        self.dy_px = float(max(-14.0, min(14.0, self.dy_px)))
        return {
            "basket_tilt_deg": round(self.theta_deg, 4),
            "basket_dy": round(self.dy_px, 4),
            "pollen_fill": round(self.pollen_fill, 4),
        }


def draw_pollen_sprinkle_particles(
    frame: np.ndarray,
    origin_xy: tuple[float, float],
    target_xy: tuple[float, float],
    progress: float,
    t: float,
    n_grains: int = 14,
) -> np.ndarray:
    """
    Draw golden pollen grain arc moving from origin (stamens or basket) to target
    (basket or fatigued flower petals).
    """
    fh, fw = frame.shape[:2]
    ox, oy = origin_xy
    tx, ty = target_xy
    for k in range(max(1, n_grains)):
        u = (progress * 1.35 + k / float(n_grains)) % 1.0
        arc_y = -26.0 * math.sin(u * math.pi)
        px = ox + (tx - ox) * u + math.sin(t * 4.8 + k * 1.6) * 5.0
        py = oy + (ty - oy) * u + arc_y + math.cos(t * 4.1 + k) * 3.0
        fade = math.sin(u * math.pi) * 0.88
        rad = 2.4 + 1.8 * math.sin(u * math.pi)
        ix, iy = int(px), int(py)
        rg = int(rad * 3.0) + 2
        x0, y0 = max(0, ix - rg), max(0, iy - rg)
        x1, y1 = min(fw, ix + rg + 1), min(fh, iy + rg + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        d2 = ((xx - px) ** 2 + (yy - py) ** 2) / max(1.0, rad * rad)
        g = (np.exp(-d2 * 0.35) * 0.45 + np.exp(-d2 * 2.4) * 0.82) * fade
        frame[y0:y1, x0:x1] = np.clip(
            frame[y0:y1, x0:x1] + g[:, :, None] * np.array([1.0, 0.89, 0.38], dtype=np.float32),
            0.0,
            1.0,
        )
    return frame


# ---------------------------------------------------------------------------
# 3. Vegetation Occlusion (Z-Layered Foreground / Background Painted Stems)
# ---------------------------------------------------------------------------

@dataclass
class VegetationLayer:
    rgba: np.ndarray
    cx: float
    cy: float
    target_w: float
    z_depth: float  # < lili_z renders behind Lili; > lili_z occludes in front of Lili
    sway_amp_deg: float = 2.4
    phase: float = 0.0


def extract_poppy_occlusion_sprite(
    bg_rgb: np.ndarray,
    box_norm: tuple[float, float, float, float],
    dof_blur: float = 1.2,
    opacity: float = 0.96,
) -> np.ndarray:
    """Extract a clean RGBA foreground painted poppy/stem sprite for Z-occlusion."""
    if extract_painted_poppy_foreground is not None:
        return extract_painted_poppy_foreground(bg_rgb, box_norm, dof_blur=dof_blur, opacity=opacity)
    bh, bw = bg_rgb.shape[:2]
    x0, y0 = max(0, int(box_norm[0] * bw)), max(0, int(box_norm[1] * bh))
    x1, y1 = min(bw, int(box_norm[2] * bw)), min(bh, int(box_norm[3] * bh))
    patch = bg_rgb[y0:y1, x0:x1].copy()
    ph, pw = patch.shape[:2]
    r, g, b = patch[:, :, 0], patch[:, :, 1], patch[:, :, 2]
    red_dom = np.clip((r - np.maximum(g * 1.12, b * 1.25) - 0.08) / 0.24, 0.0, 1.0)
    alpha = cv2.GaussianBlur(red_dom, (7, 7), 1.8) * float(opacity)
    if dof_blur > 0.4:
        patch = cv2.GaussianBlur(patch, (0, 0), dof_blur)
    return np.concatenate([np.clip(patch, 0.0, 1.0), np.clip(alpha, 0.0, 1.0)[:, :, None]], axis=2)


def _alpha_over_sprite_rotated(
    canvas: np.ndarray,
    src_rgba: np.ndarray,
    cx: float,
    cy: float,
    target_w: float,
    angle_deg: float = 0.0,
) -> None:
    fh, fw = canvas.shape[:2]
    sh, sw = src_rgba.shape[:2]
    sc = float(target_w) / max(1.0, float(sw))
    nw = max(4, int(round(sw * sc)))
    nh = max(4, int(round(sh * sc)))
    rs = cv2.resize(src_rgba, (nw, nh), interpolation=cv2.INTER_AREA if sc < 1.0 else cv2.INTER_LINEAR)
    if abs(angle_deg) > 0.05:
        pad = int(max(nw, nh) * 0.24) + 4
        rs = cv2.copyMakeBorder(rs, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))
        ph, pw = rs.shape[:2]
        rm = cv2.getRotationMatrix2D((pw * 0.5, ph * 0.5), angle_deg, 1.0)
        rs = cv2.warpAffine(rs, rm, (pw, ph), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    else:
        ph, pw = nh, nw
    x0, y0 = int(round(cx - pw * 0.5)), int(round(cy - ph * 0.5))
    cx0, cy0 = max(0, x0), max(0, y0)
    cx1, cy1 = min(fw, x0 + pw), min(fh, y0 + ph)
    if cx1 <= cx0 or cy1 <= cy0:
        return
    patch = rs[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0]
    a = np.clip(patch[:, :, 3:4], 0.0, 1.0)
    canvas[cy0:cy1, cx0:cx1] = canvas[cy0:cy1, cx0:cx1] * (1.0 - a) + np.clip(patch[:, :, :3], 0.0, 1.0) * a


def composite_with_vegetation_occlusion(
    bg_rgb: np.ndarray,
    rig: LiliCinemaRigV8,
    pose: LiliPoseV8,
    lili_xy: tuple[float, float],
    lili_z: float,
    vegetation: list[VegetationLayer],
    t: float,
    anchor: str = "center",
    contact_shadow: dict[str, float] | None = None,
    env_light: EnvLightSpec | None = None,
) -> dict[str, Any]:
    """
    Composite background vegetation (`z < lili_z`), then Lili, then foreground
    occluding blooms/stems (`z >= lili_z`) cleanly with phase-lagged wind sway.
    """
    behind = [v for v in vegetation if v.z_depth < lili_z]
    in_front = [v for v in vegetation if v.z_depth >= lili_z]

    for v in sorted(behind, key=lambda item: item.z_depth):
        ang = v.sway_amp_deg * (0.72 * math.sin(t * 1.45 + v.phase) + 0.28 * math.cos(t * 2.2 * SQRT2 + v.phase))
        _alpha_over_sprite_rotated(bg_rgb, v.rgba, v.cx, v.cy, v.target_w, angle_deg=ang)

    sh = contact_shadow or {}
    telem = rig.composite_onto(
        bg_rgb,
        pose,
        cx=lili_xy[0],
        cy=lili_xy[1],
        anchor=anchor,
        contact_shadow_strength=float(sh.get("strength", 0.0)),
        contact_shadow_rx=float(sh.get("rx", 72.0)),
        contact_shadow_ry=float(sh.get("ry", 16.0)),
        env_light=env_light,
    )

    for v in sorted(in_front, key=lambda item: item.z_depth):
        ang = v.sway_amp_deg * (0.72 * math.sin(t * 1.45 + v.phase) + 0.28 * math.cos(t * 2.2 * SQRT2 + v.phase))
        _alpha_over_sprite_rotated(bg_rgb, v.rgba, v.cx, v.cy, v.target_w, angle_deg=ang)

    telem["vegetation_behind_count"] = len(behind)
    telem["vegetation_occluding_count"] = len(in_front)
    return telem


# ---------------------------------------------------------------------------
# 4. Lantern & Environmental Point-Light Illumination
# ---------------------------------------------------------------------------

@dataclass
class LanternLightField:
    radius_px: float = 340.0
    base_strength: float = 0.62
    color: tuple[float, float, float] = (1.0, 0.82, 0.38)

    def evaluate_flicker(self, t: float) -> float:
        """Non-periodic warm candlelight flicker in [0.84, 1.10]."""
        return float(
            0.96
            + 0.07 * math.sin(t * 6.8 + 0.3) * math.cos(t * 3.1 * PHI)
            + 0.04 * math.sin(t * 11.3 * SQRT2 + 1.2)
        )

    def make_lili_env_light(
        self,
        t: float,
        base_env: EnvLightSpec | None = None,
        point_light_xy_norm: tuple[float, float] = (0.76, 0.64),
    ) -> EnvLightSpec:
        flick = self.evaluate_flicker(t)
        b = base_env or EnvLightSpec(
            ambient_tint=(0.68, 0.74, 0.92),
            contrast=0.91,
            brightness=-0.04,
            rim_dir=(0.50, -0.86),
            rim_color=(0.76, 0.86, 1.0),
            rim_strength=0.22,
            bounce_color=(0.24, 0.30, 0.50),
            bounce_strength=0.14,
        )
        return EnvLightSpec(
            ambient_tint=b.ambient_tint,
            contrast=b.contrast,
            brightness=b.brightness,
            rim_dir=b.rim_dir,
            rim_color=b.rim_color,
            rim_strength=b.rim_strength,
            bounce_color=b.bounce_color,
            bounce_strength=b.bounce_strength,
            shadow_softness=b.shadow_softness,
            point_light_xy=point_light_xy_norm,
            point_light_color=self.color,
            point_light_strength=float(self.base_strength * flick),
        )

    def apply_ground_light_pool(
        self,
        frame: np.ndarray,
        lx: float,
        ly: float,
        t: float,
        ground_y: float | None = None,
    ) -> np.ndarray:
        """
        Project warm flickering radial lantern light pool onto surrounding night
        decor + elongated surface pool near `ground_y`.
        """
        flick = self.evaluate_flicker(t)
        fh, fw = frame.shape[:2]
        r = int(self.radius_px)
        x0, y0 = max(0, int(lx - r)), max(0, int(ly - r))
        x1, y1 = min(fw, int(lx + r)), min(fh, int(ly + r))
        if x1 > x0 and y1 > y0:
            yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
            d2 = ((xx - lx) ** 2 + (yy - ly) ** 2) / ((self.radius_px * 0.46) ** 2)
            g = (np.exp(-d2 * 0.72) * 0.62 + np.exp(-d2 * 2.6) * 0.42) * self.base_strength * flick
            frame[y0:y1, x0:x1] = np.clip(
                frame[y0:y1, x0:x1] + g[:, :, None] * np.array(self.color, dtype=np.float32),
                0.0,
                1.0,
            )

        if ground_y is not None:
            gy = float(ground_y)
            rx = self.radius_px * 0.95
            ry = self.radius_px * 0.28
            gx0, gy0 = max(0, int(lx - rx)), max(0, int(gy - ry))
            gx1, gy1 = min(fw, int(lx + rx)), min(fh, int(gy + ry))
            if gx1 > gx0 and gy1 > gy0:
                yy_g, xx_g = np.mgrid[gy0:gy1, gx0:gx1].astype(np.float32)
                d2g = ((xx_g - lx) / max(1.0, rx * 0.55)) ** 2 + ((yy_g - gy) / max(1.0, ry * 0.55)) ** 2
                falloff = max(0.20, 1.0 - abs(gy - ly) / max(1.0, self.radius_px * 1.4))
                gp = np.exp(-d2g * 1.2) * (self.base_strength * 0.55) * flick * falloff
                frame[gy0:gy1, gx0:gx1] = np.clip(
                    frame[gy0:gy1, gx0:gx1] + gp[:, :, None] * np.array(self.color, dtype=np.float32),
                    0.0,
                    1.0,
                )
        return frame


# ---------------------------------------------------------------------------
# 5. Secondary Cast V8 Helpers (Tulips, Daisies, Roses & Forest Friends)
# ---------------------------------------------------------------------------

def sway_flower_blooms_v8(
    sprite_rgba: np.ndarray,
    t: float,
    bloom_pivots_norm: list[tuple[float, float, float, float]],
    wind_amp_deg: float = 5.5,
) -> np.ndarray:
    """
    Individualized per-bloom tulip/daisy/rose sway with distinct spring phase lags,
    eliminating V6's rigid single-block oscillation.
    `bloom_pivots_norm`: list of `(x_center_norm, y_pivot_norm, radius_norm, phase_rad)`.
    """
    h, w = sprite_rgba.shape[:2]
    if not bloom_pivots_norm:
        return sprite_rgba

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    disp_x = np.zeros((h, w), dtype=np.float32)
    disp_y = np.zeros((h, w), dtype=np.float32)

    for idx, (cx_n, py_n, rad_n, ph) in enumerate(bloom_pivots_norm):
        cx = cx_n * w
        py = py_n * h
        rad = max(12.0, rad_n * max(w, h))
        # Distinct non-periodic harmonic sway per bloom
        ang_rad = math.radians(
            wind_amp_deg * (
                0.70 * math.sin(t * 1.55 + ph + idx * 0.7)
                + 0.30 * math.cos(t * 2.35 * SQRT2 + ph)
            )
        )
        dx = xx - cx
        dy = yy - py
        dist2 = (dx * dx + dy * dy) / (rad * rad)
        # Stronger sway at bloom head above stem pivot
        above = np.clip((py - yy) / max(1.0, rad * 0.75) + 0.35, 0.0, 1.0)
        mask = np.exp(-dist2 * 1.15) * above
        disp_x += (-dy * math.sin(ang_rad)) * mask
        disp_y += (dx * math.sin(ang_rad) * 0.45) * mask

    map_x = (xx - disp_x).astype(np.float32)
    map_y = (yy - disp_y).astype(np.float32)
    return cv2.remap(
        sprite_rgba,
        map_x,
        map_y,
        interpolation=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(0, 0, 0, 0),
    )


def apply_secondary_mouth_blink_roi(
    closed_rgba: np.ndarray,
    talk_rgba: np.ndarray | None = None,
    blink_rgba: np.ndarray | None = None,
    mouth_roi_norm: tuple[float, float, float, float] = (0.30, 0.48, 0.70, 0.72),
    eye_roi_norm: tuple[float, float, float, float] = (0.28, 0.24, 0.72, 0.48),
    talk_amt: float = 0.0,
    blink_amt: float = 0.0,
) -> np.ndarray:
    """
    Pixel-locked ROI swap for secondary cast sprites (`tulipes`, `marguerites`,
    `roses`, `fleur_rose`, `lapin`, `oiseau_bleu`, `poussin`, `ecureuil`).
    Strictly modifies ONLY inside mouth_roi_norm and eye_roi_norm (top/outer pixels
    stay 100% locked with diff == 0.0).
    """
    out = closed_rgba.copy()
    h, w = out.shape[:2]

    if talk_rgba is not None and talk_amt > 0.02:
        tr = talk_rgba
        if tr.shape[:2] != (h, w):
            tr = cv2.resize(tr, (w, h), interpolation=cv2.INTER_LINEAR)
        mx0, my0, mx1, my1 = [int(round(v * d)) for v, d in zip(mouth_roi_norm, (w, h, w, h))]
        mx0, my0 = max(0, mx0), max(0, my0)
        mx1, my1 = min(w, mx1), min(h, my1)
        if mx1 > mx0 and my1 > my0:
            m_mask = np.zeros((my1 - my0, mx1 - mx0), dtype=np.float32)
            m_mask[2:-2, 2:-2] = 1.0
            m_mask = cv2.GaussianBlur(m_mask, (7, 7), 1.6)[:, :, None] * max(0.0, min(1.0, float(talk_amt)))
            out[my0:my1, mx0:mx1] = out[my0:my1, mx0:mx1] * (1.0 - m_mask) + tr[my0:my1, mx0:mx1] * m_mask

    if blink_rgba is not None and blink_amt > 0.02:
        br = blink_rgba
        if br.shape[:2] != (h, w):
            br = cv2.resize(br, (w, h), interpolation=cv2.INTER_LINEAR)
        ex0, ey0, ex1, ey1 = [int(round(v * d)) for v, d in zip(eye_roi_norm, (w, h, w, h))]
        ex0, ey0 = max(0, ex0), max(0, ey0)
        ex1, ey1 = min(w, ex1), min(h, ey1)
        if ex1 > ex0 and ey1 > ey0:
            e_mask = np.zeros((ey1 - ey0, ex1 - ex0), dtype=np.float32)
            e_mask[2:-2, 2:-2] = 1.0
            e_mask = cv2.GaussianBlur(e_mask, (7, 7), 1.6)[:, :, None] * max(0.0, min(1.0, float(blink_amt)))
            out[ey0:ey1, ex0:ex1] = out[ey0:ey1, ex0:ex1] * (1.0 - e_mask) + br[ey0:ey1, ex0:ex1] * e_mask

    return out


def compute_eyeline_gaze_toward_lili(
    actor_xy: tuple[float, float],
    lili_xy: tuple[float, float],
    max_head_nod_deg: float = 8.0,
    max_gaze_px: float = 3.0,
    reference_span_px: float = 650.0,
) -> dict[str, Any]:
    """
    Compute eye-line gaze vector, bounded iris offset (<= max_gaze_px), and
    head nod/turn angle so flowers/friends track Lili's world X/Y across reverse-shots.
    """
    dx = float(lili_xy[0] - actor_xy[0])
    dy = float(lili_xy[1] - actor_xy[1])
    dist = max(1e-4, math.hypot(dx, dy))
    ux, uy = dx / dist, dy / dist
    atten = min(1.0, dist / max(1.0, reference_span_px))
    gaze_norm_x = max(-1.0, min(1.0, ux * atten))
    gaze_norm_y = max(-1.0, min(1.0, uy * atten))
    return {
        "eyeline_unit": (round(ux, 4), round(uy, 4)),
        "gaze_norm": (round(gaze_norm_x, 4), round(gaze_norm_y, 4)),
        "gaze_px": (round(gaze_norm_x * max_gaze_px, 3), round(gaze_norm_y * max_gaze_px, 3)),
        "head_nod_deg": round(float(gaze_norm_y * max_head_nod_deg), 3),
        "head_turn_deg": round(float(gaze_norm_x * max_head_nod_deg * 0.75), 3),
        "facing": 1.0 if dx >= 0.0 else -1.0,
    }
