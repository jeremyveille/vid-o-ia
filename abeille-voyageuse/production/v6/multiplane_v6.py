"""
multiplane_v6.py — Living 7-Layer Multiplane Stage & Physical Prop Engine (V6)
for L'Abeille Voyageuse.

Implements:
  - `LivingSceneStage`: 7-depth-layer compositor (1920x1080 Rec.709 bt709):
      1. Sky & drifting painted cloud puffs (depth 0.0–0.15)
      2. Distant hills/horizon & multiplane depth-parallax backdrop (0.15–0.35)
      3. Midground meadow & animated river/lake water glints (0.35–0.60)
      4. Secondary living flora (`ArticulatedFlower`) & fauna (`SecondarySpriteActor`,
         distant flapping birds, `bee_friend`, `butterfly_orange`, `butterfly_purple`) (0.60–0.80)
      5. Hero physical props (`BendingPoppyFlower` with attached swaying stem + receptacle +
         golden stamen + spring-damped bending landing petal + contact shadow + pollen burst) (0.80–0.90)
      6. Out-of-focus foreground framing grasses/stems/petals at 1.25–1.60x parallax
      7. Volumetric sunbeams, pollen/petals/fireflies/snow/stars/shooting stars, 35mm grain & grade
  - `CutsManifest`: atomic writer for `cuts.json` (hard cuts, fade windows, intentional holds,
    subject ROI timeline with mouth_roi & petal_contact_roi, dialogue windows, scene markers).
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

from lili_rig_v6 import Spring1D

W, H, FPS = 1920, 1080, 30

_GY, _GX = np.mgrid[0:H, 0:W].astype(np.float32)
_VIGNETTE = (
    1.0 - 0.18 * (((_GX / W - 0.5) * 1.45) ** 2 + ((_GY / H - 0.5) * 1.35) ** 2)
).clip(0.80, 1.0)[:, :, None].astype(np.float32)


def smoothstep(a: float, b: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - a) / max(1e-6, b - a)))
    return t * t * (3.0 - 2.0 * t)


def smootherstep(x: float) -> float:
    t = max(0.0, min(1.0, x))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def load_rgb_1080p(path: Path) -> np.ndarray:
    im = Image.open(path).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255.0


def load_rgba_f32(path: Path) -> np.ndarray:
    im = Image.open(path).convert("RGBA")
    return np.asarray(im, dtype=np.float32) / 255.0


def load_depth_map(path: Path | None) -> np.ndarray:
    if path is not None and path.exists():
        d_im = Image.open(path).convert("L").resize((W, H), Image.Resampling.BILINEAR)
        return np.asarray(d_im, dtype=np.float32) / 255.0
    return np.repeat(np.linspace(0.05, 0.95, H, dtype=np.float32)[:, None], W, axis=1)


def composite_rgba(
    canvas: np.ndarray,
    sprite_rgba: np.ndarray,
    cx: float,
    cy: float,
    target_w: float,
    angle_deg: float = 0.0,
    sx_mult: float = 1.0,
    sy_mult: float = 1.0,
    tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> list[float]:
    """Composite RGBA sprite onto 1080p canvas and return world bbox [x0, y0, x1, y1]."""
    sh, sw = sprite_rgba.shape[:2]
    scale = float(target_w) / max(1.0, float(sw))
    nw = max(4, int(round(sw * scale * abs(sx_mult))))
    nh = max(4, int(round(sh * scale * abs(sy_mult))))
    interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR
    resized = cv2.resize(sprite_rgba, (nw, nh), interpolation=interp)
    if sx_mult < 0:
        resized = resized[:, ::-1, :]

    pad = int(max(nw, nh) * 0.25) + 4
    padded = cv2.copyMakeBorder(resized, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))
    ph, pw = padded.shape[:2]
    if abs(angle_deg) > 0.03:
        rot_m = cv2.getRotationMatrix2D((pw * 0.5, ph * 0.5), angle_deg, 1.0)
        rot = cv2.warpAffine(padded, rot_m, (pw, ph), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    else:
        rot = padded

    x0 = int(round(cx - pw * 0.5))
    y0 = int(round(cy - ph * 0.5))
    x1, y1 = x0 + pw, y0 + ph

    cx0, cy0 = max(0, x0), max(0, y0)
    cx1, cy1 = min(W, x1), min(H, y1)
    if cx1 <= cx0 or cy1 <= cy0:
        return [0.0, 0.0, 0.0, 0.0]

    patch = rot[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0]
    a = np.clip(patch[:, :, 3:4], 0.0, 1.0)
    rgb = patch[:, :, :3]
    if tint != (1.0, 1.0, 1.0):
        rgb = np.clip(rgb * np.array(tint, dtype=np.float32), 0.0, 1.0)
    canvas[cy0:cy1, cx0:cx1] = canvas[cy0:cy1, cx0:cx1] * (1.0 - a) + rgb * a
    return [float(cx0), float(cy0), float(cx1), float(cy1)]


def detect_water_mask(rgb: np.ndarray, kind: str = "river") -> np.ndarray:
    u8 = np.clip(rgb * 255.0, 0, 255).astype(np.uint8)
    hsv = cv2.cvtColor(u8, cv2.COLOR_RGB2HSV).astype(np.float32)
    sat, val = hsv[:, :, 1] / 255.0, hsv[:, :, 2] / 255.0
    if kind == "sunset_lake":
        m = ((_GY > H * 0.48) & (_GY < H * 0.78) & (_GX > W * 0.16) & (_GX < W * 0.84) & (val > 0.54) & (sat < 0.62)).astype(np.float32)
    elif kind == "waterfall":
        m = ((_GY > H * 0.35) & (_GY < H * 0.90) & (_GX > W * 0.25) & (_GX < W * 0.75) & (val > 0.62) & (sat < 0.35)).astype(np.float32)
    else:
        m = ((_GY > H * 0.45) & (_GY < H * 0.74) & (_GX > W * 0.48) & (_GX < W * 0.96) & (val > 0.62) & (sat < 0.42)).astype(np.float32)
    return np.clip(cv2.GaussianBlur(m, (21, 21), 6.0), 0.0, 1.0)


def add_water_shimmer(frame: np.ndarray, mask: np.ndarray, t: float, warm: bool = False) -> None:
    w1 = np.sin(_GX * 0.035 - t * 3.8 + _GY * 0.04)
    w2 = np.sin(_GX * 0.068 + t * 5.2 - _GY * 0.025)
    glint = np.clip((w1 * w2 - 0.55) / 0.45, 0.0, 1.0) ** 2
    col = np.array([1.0, 0.92, 0.68], dtype=np.float32) if warm else np.array([0.96, 0.99, 1.0], dtype=np.float32)
    frame[:] = np.clip(frame + (glint * mask * 0.28)[:, :, None] * col, 0.0, 1.0)


@dataclass
class DriftingCloud:
    x0: float
    y: float
    width: float
    height: float
    speed_px_s: float
    opacity: float = 0.28
    tint: tuple[float, float, float] = (1.0, 0.98, 0.94)


# ---------------------------------------------------------------------------
# Painterly Gouache / Watercolor Botanical Helpers
# ---------------------------------------------------------------------------

_COROLLA_CACHE: dict[tuple[Any, ...], np.ndarray] = {}
_LEAF_CACHE: dict[tuple[Any, ...], np.ndarray] = {}
_POPPY_CUP_CACHE: dict[tuple[int, int], np.ndarray] = {}
_FG_TUFT_CACHE: dict[tuple[str, int], np.ndarray] = {}


def _watercolor_paper_grain(h: int, w: int, seed: int = 101) -> np.ndarray:
    """Deterministic multi-octave smooth watercolor/gouache texture centered at 1.0."""
    rng = np.random.default_rng(seed)
    n_lo = rng.normal(0.0, 0.065, (max(4, h // 8), max(4, w // 8))).astype(np.float32)
    n_hi = rng.normal(0.0, 0.035, (max(8, h // 3), max(8, w // 3))).astype(np.float32)
    g_lo = cv2.resize(n_lo, (w, h), interpolation=cv2.INTER_CUBIC)
    g_hi = cv2.resize(n_hi, (w, h), interpolation=cv2.INTER_LINEAR)
    return np.clip(1.0 + g_lo + g_hi, 0.84, 1.16)


def _composite_rgba_at_point(
    canvas: np.ndarray,
    rgba: np.ndarray,
    cx: float,
    cy: float,
    angle_deg: float = 0.0,
    scale: float = 1.0,
) -> None:
    """Fast localized alpha-over compositing centered at `(cx, cy)`."""
    sh, sw = rgba.shape[:2]
    if abs(scale - 1.0) > 0.02:
        nw = max(4, int(round(sw * scale)))
        nh = max(4, int(round(sh * scale)))
        src = cv2.resize(rgba, (nw, nh), interpolation=cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR)
    else:
        src = rgba
        nh, nw = sh, sw

    if abs(angle_deg) > 0.15:
        rot_m = cv2.getRotationMatrix2D((nw * 0.5, nh * 0.5), angle_deg, 1.0)
        src = cv2.warpAffine(src, rot_m, (nw, nh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))

    x0 = int(round(cx - nw * 0.5))
    y0 = int(round(cy - nh * 0.5))
    x1, y1 = x0 + nw, y0 + nh
    cx0, cy0 = max(0, x0), max(0, y0)
    cx1, cy1 = min(W, x1), min(H, y1)
    if cx1 <= cx0 or cy1 <= cy0:
        return
    patch = src[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0]
    a = np.clip(patch[:, :, 3:4], 0.0, 1.0)
    canvas[cy0:cy1, cx0:cx1] = canvas[cy0:cy1, cx0:cx1] * (1.0 - a) + np.clip(patch[:, :, :3], 0.0, 1.0) * a


def _draw_tapered_shaded_stem(
    canvas: np.ndarray,
    pts_xy: list[tuple[float, float]],
    base_width: float,
    tip_width: float,
    stem_color: tuple[float, float, float],
    soft_feather: float = 0.8,
) -> None:
    """Draw an organic curved tapered stem with shadowed body + warm sunlit rim highlight."""
    n = len(pts_xy)
    if n < 2:
        return
    left_pts: list[list[int]] = []
    right_pts: list[list[int]] = []
    sun_pts: list[list[int]] = []
    xs_all = [p[0] for p in pts_xy]
    ys_all = [p[1] for p in pts_xy]
    pad = int(math.ceil(base_width + 10))
    rx0 = max(0, int(math.floor(min(xs_all))) - pad)
    ry0 = max(0, int(math.floor(min(ys_all))) - pad)
    rx1 = min(W, int(math.ceil(max(xs_all))) + pad)
    ry1 = min(H, int(math.ceil(max(ys_all))) + pad)
    if rx1 <= rx0 or ry1 <= ry0:
        return

    for i, (px, py) in enumerate(pts_xy):
        u = i / float(max(1, n - 1))
        if i == 0:
            tx, ty = pts_xy[1][0] - px, pts_xy[1][1] - py
        elif i == n - 1:
            tx, ty = px - pts_xy[n - 2][0], py - pts_xy[n - 2][1]
        else:
            tx, ty = pts_xy[i + 1][0] - pts_xy[i - 1][0], pts_xy[i + 1][1] - pts_xy[i - 1][1]
        ln = max(1e-4, math.hypot(tx, ty))
        nx_v, ny_v = -ty / ln, tx / ln
        half_w = 0.5 * (base_width * (1.0 - u) + tip_width * u)
        lx, ly = px - rx0 + nx_v * half_w, py - ry0 + ny_v * half_w
        rx, ry = px - rx0 - nx_v * half_w, py - ry0 - ny_v * half_w
        left_pts.append([int(round(lx)), int(round(ly))])
        right_pts.append([int(round(rx)), int(round(ry))])
        sun_pts.append([int(round(px - rx0 + nx_v * half_w * 0.35)), int(round(py - ry0 + ny_v * half_w * 0.35))])

    poly = np.array(left_pts + right_pts[::-1], dtype=np.int32)
    rw, rh = rx1 - rx0, ry1 - ry0
    rgb_buf = np.zeros((rh, rw, 3), dtype=np.float32)
    a_buf = np.zeros((rh, rw), dtype=np.float32)

    shadow_col = (stem_color[0] * 0.62, stem_color[1] * 0.66, stem_color[2] * 0.58)
    mid_col = stem_color
    sun_col = (min(1.0, stem_color[0] * 1.28 + 0.06), min(1.0, stem_color[1] * 1.22 + 0.06), min(1.0, stem_color[2] * 1.05))

    cv2.fillPoly(rgb_buf, [poly], shadow_col, lineType=cv2.LINE_AA)
    cv2.fillPoly(a_buf, [poly], 1.0, lineType=cv2.LINE_AA)

    # Offset sunlit core slightly toward upper-left light
    inner_poly = np.array(
        [[int(round(0.75 * l[0] + 0.25 * r[0])), int(round(0.75 * l[1] + 0.25 * r[1]))] for l, r in zip(left_pts, right_pts)]
        + [[int(round(0.45 * l[0] + 0.55 * r[0])), int(round(0.45 * l[1] + 0.55 * r[1]))] for l, r in zip(left_pts, right_pts)][::-1],
        dtype=np.int32,
    )
    cv2.fillPoly(rgb_buf, [inner_poly], mid_col, lineType=cv2.LINE_AA)
    sun_arr = np.array(sun_pts, dtype=np.int32).reshape((-1, 1, 2))
    cv2.polylines(rgb_buf, [sun_arr], False, sun_col, max(1, int(round(tip_width * 0.6))), lineType=cv2.LINE_AA)

    if soft_feather > 0.2:
        a_buf = cv2.GaussianBlur(a_buf, (0, 0), soft_feather)

    a = np.clip(a_buf[:, :, None], 0.0, 1.0)
    canvas[ry0:ry1, rx0:rx1] = canvas[ry0:ry1, rx0:rx1] * (1.0 - a) + np.clip(rgb_buf, 0.0, 1.0) * a


def _build_gouache_leaf_rgba(length_px: int, width_px: int, stem_color: tuple[float, float, float], seed: int = 17) -> np.ndarray:
    key = (int(length_px), int(width_px), tuple(round(c, 3) for c in stem_color), seed)
    if key in _LEAF_CACHE:
        return _LEAF_CACHE[key]

    pw = max(24, int(length_px + 16))
    ph = max(20, int(width_px * 2.2 + 16))
    yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
    # Leaf anchored near left-center (x = 8, y = ph/2) extending right
    u = (xx - 8.0) / max(8.0, float(length_px))
    v = (yy - ph * 0.5) / max(4.0, float(width_px) * 0.5)
    # Tapered organic leaf envelope: rounded base -> pointed tip at u=1
    half_h = (np.maximum(0.0, np.sin(np.clip(u, 0.0, 1.0) * math.pi)) ** 0.72) * (1.0 - 0.22 * np.clip(u, 0.0, 1.0))
    inside = (u >= 0.0) & (u <= 1.0)
    dist = np.where(inside, np.abs(v) / np.maximum(0.05, half_h), 2.5)
    alpha = np.clip((1.0 - dist) * 4.5, 0.0, 1.0)
    # Soften leaf edges gently to blend with gouache meadow
    alpha = cv2.GaussianBlur(alpha, (5, 5), 1.0)

    grain = _watercolor_paper_grain(ph, pw, seed=seed)
    # Upper half sunlit olive-sage, lower half deeper emerald shadow, subtle midrib vein
    lit = np.where(v < 0.0, 1.14, 0.80) * (0.88 + 0.20 * np.clip(u, 0.0, 1.0))
    midrib = np.exp(-((v / 0.14) ** 2)) * np.clip(1.0 - u * 0.75, 0.1, 1.0) * 0.14
    r = np.clip((stem_color[0] * lit + midrib * 0.7) * grain, 0.0, 1.0)
    g = np.clip((stem_color[1] * lit + midrib * 0.9) * grain, 0.0, 1.0)
    b = np.clip((stem_color[2] * lit + midrib * 0.4) * grain, 0.0, 1.0)
    rgba = np.stack([r, g, b, alpha], axis=2).astype(np.float32)
    _LEAF_CACHE[key] = rgba
    return rgba


def _build_gouache_corolla_rgba(
    kind: str,
    radius: float,
    petal_color: tuple[float, float, float],
    center_color: tuple[float, float, float],
    seed: int = 31,
) -> np.ndarray:
    """Build a cached hand-painted gouache flower corolla RGBA (zero flat circles)."""
    r_int = max(16, int(round(radius)))
    key = (kind, r_int, tuple(round(c, 3) for c in petal_color), tuple(round(c, 3) for c in center_color), seed)
    if key in _COROLLA_CACHE:
        return _COROLLA_CACHE[key]

    S = int(round(r_int * 3.0))
    if S % 2 == 1:
        S += 1
    cx = cy = S * 0.5
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    dx = (xx - cx) / max(1.0, float(r_int))
    dy = (yy - cy) / max(1.0, float(r_int))
    grain = _watercolor_paper_grain(S, S, seed=seed)

    canvas = np.zeros((S, S, 4), dtype=np.float32)

    def paint_petal(ang_deg: float, dist_off: float, rx_n: float, ry_n: float, tone_mul: float, ruffle_ph: float) -> None:
        rad = math.radians(ang_deg)
        px = dx - math.cos(rad) * dist_off
        py = dy - math.sin(rad) * dist_off
        ca, sa = math.cos(rad), math.sin(rad)
        lx = (px * ca + py * sa) / max(0.08, rx_n)
        ly = (-px * sa + py * ca) / max(0.08, ry_n)
        # Organic scalloped outer petal silhouette
        ang_l = np.arctan2(ly, lx + 0.4)
        ruffle = 0.055 * np.sin(ang_l * 5.0 + ruffle_ph) + 0.025 * np.cos(ang_l * 9.0 - ruffle_ph)
        d2 = lx * lx + ly * ly + ruffle
        a_p = np.clip((1.0 - d2) * 5.5, 0.0, 1.0)
        a_p = cv2.GaussianBlur(a_p, (3, 3), 0.75)

        # Radial gouache gradient: deep velvety core -> rich hue -> sunlit upper-left rim
        radial = np.clip(0.54 + 0.52 * np.sqrt(np.clip(d2, 0.0, 1.2)), 0.42, 1.12) * tone_mul
        veins = 0.045 * np.sin(ang_l * 18.0 + ruffle_ph) * np.clip(1.0 - d2 * 0.4, 0.15, 1.0)
        sun_rim = np.clip(1.0 - np.abs(d2 - 0.85) * 7.5, 0.0, 1.0) * np.clip((-dx * 0.6 - dy * 0.8 + 0.5), 0.0, 1.0) * 0.18
        rim_ink = np.clip(1.0 - np.abs(d2 - 0.96) * 14.0, 0.0, 1.0) * 0.34

        pr = np.clip((petal_color[0] * radial + veins * 0.6 + sun_rim) * grain, 0.0, 1.0)
        pg = np.clip((petal_color[1] * radial + veins * 0.2 + sun_rim * 0.7) * grain, 0.0, 1.0)
        pb = np.clip((petal_color[2] * radial + veins * 0.1 + sun_rim * 0.4) * grain, 0.0, 1.0)
        # Soft dark warm outline
        pr = pr * (1.0 - rim_ink) + (petal_color[0] * 0.32) * rim_ink
        pg = pg * (1.0 - rim_ink) + (petal_color[1] * 0.24) * rim_ink
        pb = pb * (1.0 - rim_ink) + (petal_color[2] * 0.24) * rim_ink

        # Alpha-over onto corolla canvas
        oa = canvas[:, :, 3:4]
        pa = a_p[:, :, None]
        out_a = np.clip(pa + oa * (1.0 - pa), 0.0, 1.0)
        p_rgb = np.stack([pr, pg, pb], axis=2)
        canvas[:, :, :3] = (p_rgb * pa + canvas[:, :, :3] * oa * (1.0 - pa)) / np.maximum(out_a, 1e-5)
        canvas[:, :, 3:4] = out_a

    if kind == "tulip":
        paint_petal(-105.0, 0.24, 0.68, 0.46, 0.86, 0.4)
        paint_petal(-75.0, 0.24, 0.68, 0.46, 0.94, 1.7)
        paint_petal(-90.0, 0.16, 0.76, 0.54, 1.04, 2.9)
    elif kind == "daisy":
        for k in range(12):
            ang = k * 30.0 - 90.0
            paint_petal(ang, 0.52, 0.48, 0.18, 0.92 + 0.10 * ((k % 3) == 0), k * 0.7)
    elif kind == "rose":
        for k in range(7):
            paint_petal(k * (360.0 / 7.0) - 80.0, 0.46, 0.54, 0.48, 0.94 + 0.08 * (k % 2), k * 0.9)
        for k in range(5):
            paint_petal(k * 72.0 - 50.0, 0.24, 0.42, 0.36, 0.82 + 0.08 * (k % 2), k * 1.3)
    else:  # "poppy" default: 5 lush cupped petals (rear darker, front sunlit)
        for idx, (ang, dist_o, rxn, ryn, tmul) in enumerate((
            (-125.0, 0.42, 0.58, 0.46, 0.86),
            (-52.0,  0.42, 0.60, 0.46, 0.92),
            (178.0,  0.44, 0.56, 0.44, 0.90),
            (12.0,   0.44, 0.58, 0.44, 1.02),
            (92.0,   0.40, 0.62, 0.46, 1.06),
        )):
            paint_petal(ang, dist_o, rxn, ryn, tmul, idx * 1.15)

    # Organic dark velvety heart + feathered stippled golden pollen ring (skip for side-cup tulip)
    if kind != "tulip":
        r_dist = np.sqrt(dx * dx + dy * dy)
        heart_r = 0.27 if kind == "poppy" else (0.31 if kind == "daisy" else 0.18)
        h_mask = np.clip((heart_r - r_dist) * 14.0, 0.0, 1.0)
        h_mask = cv2.GaussianBlur(h_mask, (3, 3), 0.6)
        dark_col = (0.16, 0.09, 0.10) if kind == "poppy" else (center_color[0] * 0.72, center_color[1] * 0.66, center_color[2] * 0.55)
        h_shade = np.clip(0.85 + 0.30 * (-dx * 0.5 - dy * 0.7), 0.65, 1.15) * grain
        hr = np.clip(dark_col[0] * h_shade, 0.0, 1.0)
        hg = np.clip(dark_col[1] * h_shade, 0.0, 1.0)
        hb = np.clip(dark_col[2] * h_shade, 0.0, 1.0)
        hm3 = h_mask[:, :, None]
        canvas[:, :, :3] = canvas[:, :, :3] * (1.0 - hm3) + np.stack([hr, hg, hb], axis=2) * hm3
        canvas[:, :, 3:4] = np.maximum(canvas[:, :, 3:4], hm3)

        # Stippled golden-amber pollen anthers / crown
        rng_p = np.random.default_rng(seed + 99)
        n_dots = 14 if kind == "poppy" else 18
        for k in range(n_dots):
            ang = (2.0 * math.pi * k) / float(n_dots) + float(rng_p.uniform(-0.15, 0.15))
            rr = heart_r * (0.68 if kind == "poppy" else float(rng_p.uniform(0.20, 0.75)))
            ax = dx - math.cos(ang) * rr
            ay = dy - math.sin(ang) * rr
            dot_m = np.exp(-((ax * ax + ay * ay) / (0.045 ** 2))) * float(rng_p.uniform(0.75, 1.0))
            dm3 = dot_m[:, :, None]
            p_col = np.array([
                min(1.0, center_color[0] * 1.04),
                min(1.0, center_color[1] * 0.96),
                min(1.0, center_color[2] * 0.85),
            ], dtype=np.float32)
            canvas[:, :, :3] = np.clip(canvas[:, :, :3] * (1.0 - dm3 * 0.85) + p_col * (dm3 * 0.85), 0.0, 1.0)

        # Subtle sage-gold seed pod crown in very center of poppy
        if kind == "poppy":
            pod_m = np.clip((0.12 - r_dist) * 18.0, 0.0, 1.0)
            pm3 = pod_m[:, :, None]
            pod_shade = np.clip(0.85 + 0.28 * (-dx - dy), 0.65, 1.15) * grain
            pod_rgb = np.stack([
                np.clip(0.56 * pod_shade, 0.0, 1.0),
                np.clip(0.60 * pod_shade, 0.0, 1.0),
                np.clip(0.24 * pod_shade, 0.0, 1.0),
            ], axis=2)
            canvas[:, :, :3] = canvas[:, :, :3] * (1.0 - pm3) + pod_rgb * pm3

        # Gentle gouache edge softness so flowers integrate seamlessly with painted plates
        canvas[:, :, :3] = cv2.GaussianBlur(canvas[:, :, :3], (3, 3), 0.55)
        canvas[:, :, 3] = cv2.GaussianBlur(canvas[:, :, 3], (3, 3), 0.65)
    _COROLLA_CACHE[key] = canvas
    return canvas


def _build_fg_bokeh_tuft_rgba(mood: str, side: str = "left") -> np.ndarray:
    """
    Build a lush, softly out-of-focus foreground meadow grass & wildflower tuft RGBA
    with curved tapered blades, multi-tone olive/emerald gradients, edge feathering,
    and genuine depth-of-field Gaussian blur (sigma ~ 5.5 px).
    """
    key = (mood, 0 if side == "left" else 1)
    if key in _FG_TUFT_CACHE:
        return _FG_TUFT_CACHE[key]

    tw, th = 520, 340
    rgb_buf = np.zeros((th, tw, 3), dtype=np.float32)
    a_buf = np.zeros((th, tw), dtype=np.float32)

    # Mood-matched foliage palette (dark base -> luminous sunlit tips)
    if mood == "sunset":
        c_dark = (0.14, 0.20, 0.11)
        c_mid = (0.28, 0.42, 0.18)
        c_tip = (0.52, 0.56, 0.24)
        bud_col = (0.76, 0.26, 0.20)
    elif mood == "night":
        c_dark = (0.06, 0.12, 0.16)
        c_mid = (0.12, 0.24, 0.28)
        c_tip = (0.22, 0.36, 0.42)
        bud_col = (0.36, 0.24, 0.44)
    elif mood == "winter":
        c_dark = (0.18, 0.24, 0.28)
        c_mid = (0.34, 0.42, 0.44)
        c_tip = (0.64, 0.72, 0.76)
        bud_col = (0.58, 0.66, 0.74)
    elif mood == "dawn":
        c_dark = (0.12, 0.23, 0.12)
        c_mid = (0.26, 0.46, 0.20)
        c_tip = (0.52, 0.68, 0.32)
        bud_col = (0.86, 0.42, 0.44)
    else:  # spring / poppy
        c_dark = (0.11, 0.24, 0.11)
        c_mid = (0.24, 0.48, 0.18)
        c_tip = (0.46, 0.66, 0.25)
        bud_col = (0.84, 0.22, 0.20)

    rng = np.random.default_rng(4401 if side == "left" else 4402)
    n_blades = 11
    for i in range(n_blades):
        u_pos = (i + 0.5) / float(n_blades)
        bx = 45.0 + u_pos * (tw - 90.0) + float(rng.uniform(-14.0, 14.0))
        by = float(th - 4)
        height = float(rng.uniform(145.0, 265.0))
        lean = float(rng.uniform(-85.0, 95.0))
        if side == "left" and i < 4:
            lean += 45.0
        elif side == "right" and i > n_blades - 5:
            lean -= 45.0
        tx = bx + lean
        ty = by - height
        cx_ctrl = bx + lean * 0.28
        cy_ctrl = by - height * 0.58

        base_w = float(rng.uniform(16.0, 26.0))
        steps = 14
        left_p, right_p = [], []
        for s in range(steps + 1):
            u = s / float(steps)
            px = (1 - u) ** 2 * bx + 2 * (1 - u) * u * cx_ctrl + u ** 2 * tx
            py = (1 - u) ** 2 * by + 2 * (1 - u) * u * cy_ctrl + u ** 2 * ty
            tangent_x = 2 * (1 - u) * (cx_ctrl - bx) + 2 * u * (tx - cx_ctrl)
            tangent_y = 2 * (1 - u) * (cy_ctrl - by) + 2 * u * (ty - cy_ctrl)
            ln = max(1e-4, math.hypot(tangent_x, tangent_y))
            nx_v, ny_v = -tangent_y / ln, tangent_x / ln
            hw = 0.5 * base_w * ((1.0 - u) ** 1.15)
            left_p.append([int(round(px + nx_v * hw)), int(round(py + ny_v * hw))])
            right_p.append([int(round(px - nx_v * hw)), int(round(py - ny_v * hw))])

        poly = np.array(left_p + right_p[::-1], dtype=np.int32)
        shade_var = float(rng.uniform(0.86, 1.14))
        b_col = tuple(min(1.0, c * shade_var) for c in c_mid)
        cv2.fillPoly(rgb_buf, [poly], b_col, lineType=cv2.LINE_AA)
        cv2.fillPoly(a_buf, [poly], float(rng.uniform(0.72, 0.92)), lineType=cv2.LINE_AA)

    # Add 2 soft foreground out-of-focus wildflower silhouettes among the grass
    for f_idx, (fx_r, fy_r, fr) in enumerate(((0.34, 0.42, 26), (0.68, 0.50, 22))):
        fx = int(tw * (fx_r if side == "left" else 1.0 - fx_r))
        fy = int(th * fy_r)
        for k in range(5):
            ang = math.radians(k * 72.0 + f_idx * 25.0)
            px = int(fx + math.cos(ang) * fr * 0.55)
            py = int(fy + math.sin(ang) * fr * 0.42)
            cv2.ellipse(rgb_buf, (px, py), (int(fr * 0.65), int(fr * 0.48)), k * 72.0, 0, 360, bud_col, -1, lineType=cv2.LINE_AA)
            cv2.ellipse(a_buf, (px, py), (int(fr * 0.65), int(fr * 0.48)), k * 72.0, 0, 360, 0.85, -1, lineType=cv2.LINE_AA)
        cv2.circle(rgb_buf, (fx, fy), max(4, fr // 4), (0.24, 0.16, 0.10), -1, lineType=cv2.LINE_AA)

    # Vertical multi-tone gradient across blades (shadow bottom -> sunlit tips)
    yy_grad = np.linspace(1.0, 0.0, th, dtype=np.float32)[:, None, None]
    grad_rgb = (
        np.array(c_dark, dtype=np.float32) * (1.0 - yy_grad) * 0.55
        + np.array(c_tip, dtype=np.float32) * yy_grad * 0.45
    )
    rgb_buf = np.clip(rgb_buf * (0.68 + 0.42 * yy_grad) + grad_rgb * 0.35, 0.0, 1.0)

    # Genuine out-of-focus depth-of-field Gaussian blur + soft bottom/side feather
    rgb_buf = cv2.GaussianBlur(rgb_buf, (0, 0), 5.5)
    a_buf = cv2.GaussianBlur(a_buf, (0, 0), 5.5) * 0.84
    layer = np.concatenate([rgb_buf, a_buf[:, :, None]], axis=2)
    _FG_TUFT_CACHE[key] = layer
    return layer


class ArticulatedFlower:
    """
    Living swaying flower (curved tapered shaded stem + veined gouache leaves +
    painterly gouache-shaded multi-petal blossom corolla) attached to the ground.
    Zero flat circles or disembodied floating patches.
    """

    def __init__(
        self,
        base_x: float,
        base_y: float,
        stem_height: float = 280.0,
        corolla_radius: float = 54.0,
        petal_color: tuple[float, float, float] = (0.86, 0.22, 0.19),
        center_color: tuple[float, float, float] = (0.98, 0.80, 0.24),
        stem_color: tuple[float, float, float] = (0.28, 0.52, 0.22),
        sway_phase: float = 0.0,
        sway_freq: float = 1.6,
        sway_amp_px: float = 14.0,
        kind: str = "poppy",
    ):
        self.base_x = float(base_x)
        self.base_y = float(base_y)
        self.stem_height = float(stem_height)
        self.corolla_radius = float(corolla_radius)
        self.petal_color = petal_color
        self.center_color = center_color
        self.stem_color = stem_color
        self.sway_phase = float(sway_phase)
        self.sway_freq = float(sway_freq)
        self.sway_amp_px = float(sway_amp_px)
        self.kind = kind

    def tip_position(self, t: float, pan_offset_x: float = 0.0) -> tuple[float, float]:
        sway = self.sway_amp_px * math.sin(t * self.sway_freq + self.sway_phase)
        bx = self.base_x + pan_offset_x
        tx = bx + sway
        ty = self.base_y - self.stem_height + abs(sway) * 0.10
        return tx, ty

    def draw(self, canvas: np.ndarray, t: float, pan_offset_x: float = 0.0, scale: float = 1.0) -> None:
        bx = self.base_x + pan_offset_x
        by = self.base_y
        tx, ty = self.tip_position(t, pan_offset_x)
        sway = tx - bx

        # 1. Curved tapered shaded stem (quadratic Bezier)
        steps = 12
        pts_xy: list[tuple[float, float]] = []
        ctrl_x = bx + sway * 0.35
        ctrl_y = by - self.stem_height * 0.52
        for i in range(steps + 1):
            u = i / float(steps)
            px = (1 - u) ** 2 * bx + 2 * (1 - u) * u * ctrl_x + u ** 2 * tx
            py = (1 - u) ** 2 * by + 2 * (1 - u) * u * ctrl_y + u ** 2 * ty
            pts_xy.append((px, py))

        _draw_tapered_shaded_stem(
            canvas,
            pts_xy,
            base_width=max(4.5, 9.0 * scale),
            tip_width=max(2.2, 4.0 * scale),
            stem_color=(self.stem_color[0] * 0.92, self.stem_color[1] * 0.90, self.stem_color[2] * 0.90),
            soft_feather=1.15,
        )

        # 2. Painterly veined gouache leaves attached midway up stem
        leaf_l = _build_gouache_leaf_rgba(int(round(46 * scale)), int(round(17 * scale)), self.stem_color, seed=17)
        mid_x, mid_y = pts_xy[steps // 2]
        _composite_rgba_at_point(canvas, leaf_l, mid_x - 18.0 * scale, mid_y + 4.0 * scale, angle_deg=155.0 - sway * 0.35)
        _composite_rgba_at_point(canvas, leaf_l, mid_x + 19.0 * scale, mid_y - 14.0 * scale, angle_deg=24.0 + sway * 0.35)

        # 3. Cached painterly gouache multi-petal corolla
        corolla = _build_gouache_corolla_rgba(
            self.kind,
            radius=self.corolla_radius,
            petal_color=self.petal_color,
            center_color=self.center_color,
            seed=31,
        )
        _composite_rgba_at_point(canvas, corolla, tx, ty, angle_deg=-sway * 0.55, scale=scale)


class BendingPoppyFlower:
    """
    Hero physical-contact poppy flower (Gate 1 & Gate 2 Plan 6):
      - Attached living tapered swaying green stem + gouache leaves + shaded sepal receptacle
      - Painterly layered rear cup petals + golden textured stamen center
      - Elastic spring-damped bending landing petal (`Spring1D` + parabolic sag)
      - Contact shadow tightening under Lili's feet
      - Emitted golden pollen burst particles rising toward Lili's basket during harvest
    """

    def __init__(
        self,
        stem_base_x: float = 960.0,
        stem_base_y: float = 1140.0,
        receptacle_x: float = 960.0,
        receptacle_y: float = 820.0,
        petal_width: float = 640.0,
        petal_rgba: np.ndarray | None = None,
    ):
        self.stem_base_x = float(stem_base_x)
        self.stem_base_y = float(stem_base_y)
        self.receptacle_x = float(receptacle_x)
        self.receptacle_y = float(receptacle_y)
        self.petal_width = float(petal_width)
        self.bend_spring = Spring1D(omega=14.0, zeta=0.45, value=0.0)
        self.sway_spring = Spring1D(omega=7.5, zeta=0.55, value=0.0)
        self.petal_rgba = petal_rgba if petal_rgba is not None else self._build_painterly_poppy_petal()
        self.pollen_burst: list[dict[str, float]] = []

    @staticmethod
    def _build_painterly_poppy_petal(pw: int = 560, ph: int = 250) -> np.ndarray:
        """Build a richly shaded Studio Ghibli gouache crimson-scarlet poppy petal RGBA."""
        yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
        nx = (xx - pw * 0.49) / (pw * 0.45)
        ny = (yy - ph * 0.54) / (ph * 0.40)

        scallop = 0.055 * np.sin(nx * 5.0) + 0.025 * np.cos(nx * 9.2)
        bowl_dip = 0.24 * np.exp(-((nx - 0.18) / 0.55) ** 2) * np.clip(-ny + 0.35, 0.0, 1.0)
        dist = nx * nx + (ny + scallop + bowl_dip) ** 2
        alpha = np.clip((1.0 - dist) * 8.5, 0.0, 1.0)
        alpha = cv2.GaussianBlur(alpha, (5, 5), 1.2)

        grain = _watercolor_paper_grain(ph, pw, seed=71)
        radial_ang = np.arctan2(ny + 0.35, nx)
        veins = 0.050 * np.sin(radial_ang * 22.0) * np.clip(1.0 - dist * 0.45, 0.2, 1.0)
        depth_grad = np.clip(
            0.66 + 0.38 * np.sqrt(np.clip(dist, 0.0, 1.2)) - 0.18 * np.exp(-((nx - 0.15) ** 2 + (ny + 0.30) ** 2) * 3.0),
            0.44,
            1.14,
        )
        sun_rim = np.clip(1.0 - np.abs(dist - 0.86) * 8.0, 0.0, 1.0) * np.clip(0.5 - ny, 0.0, 1.0) * 0.17

        r = np.clip((0.86 * depth_grad + veins * 0.75 + sun_rim) * grain, 0.0, 1.0)
        g = np.clip(((0.15 + 0.07 * np.clip(dist, 0.0, 1.0)) * depth_grad + veins * 0.22 + sun_rim * 0.7) * grain, 0.0, 1.0)
        b = np.clip((0.11 * depth_grad + sun_rim * 0.3) * grain, 0.0, 1.0)

        rim_band = np.clip(1.0 - np.abs(dist - 0.96) * 16.0, 0.0, 1.0) * alpha
        r = r * (1.0 - 0.50 * rim_band) + 0.28 * (0.50 * rim_band)
        g = g * (1.0 - 0.50 * rim_band) + 0.05 * (0.50 * rim_band)
        b = b * (1.0 - 0.50 * rim_band) + 0.05 * (0.50 * rim_band)
        return np.stack([r, g, b, alpha], axis=2).astype(np.float32)

    @staticmethod
    def _build_rear_cup_rgba(petal_w: float) -> np.ndarray:
        """Build cached painterly rear cup petals + stamen pod for BendingPoppyFlower."""
        cw = max(120, int(round(petal_w * 0.86)))
        ch = max(80, int(round(petal_w * 0.42)))
        key = (cw, ch)
        if key in _POPPY_CUP_CACHE:
            return _POPPY_CUP_CACHE[key]

        layer = np.zeros((ch, cw, 4), dtype=np.float32)
        yy, xx = np.mgrid[0:ch, 0:cw].astype(np.float32)
        grain = _watercolor_paper_grain(ch, cw, seed=83)

        for cx_n, cy_n, rx_n, ry_n, ang_deg, tone in (
            (0.32, 0.56, 0.29, 0.30, -14.0, 0.82),
            (0.68, 0.53, 0.30, 0.31,  12.0, 0.90),
            (0.51, 0.44, 0.27, 0.28,   2.0, 0.98),
        ):
            rad = math.radians(ang_deg)
            dx = (xx - cw * cx_n) / (cw * rx_n)
            dy = (yy - ch * cy_n) / (ch * ry_n)
            ca, sa = math.cos(rad), math.sin(rad)
            lx = dx * ca + dy * sa
            ly = -dx * sa + dy * ca
            ang_l = np.arctan2(ly, lx)
            ruffle = 0.05 * np.sin(ang_l * 6.0 + ang_deg)
            d2 = lx * lx + ly * ly + ruffle
            a_p = cv2.GaussianBlur(np.clip((1.0 - d2) * 6.5, 0.0, 1.0), (3, 3), 0.7)

            grad = np.clip(0.58 + 0.48 * np.sqrt(np.clip(d2, 0.0, 1.2)), 0.45, 1.10) * tone
            veins = 0.04 * np.sin(ang_l * 20.0) * np.clip(1.0 - d2 * 0.4, 0.2, 1.0)
            sun = np.clip(1.0 - np.abs(d2 - 0.88) * 8.0, 0.0, 1.0) * np.clip(-ly, 0.0, 1.0) * 0.14
            ink = np.clip(1.0 - np.abs(d2 - 0.96) * 14.0, 0.0, 1.0) * 0.42
            pr = np.clip((0.84 * grad + veins * 0.7 + sun) * grain, 0.0, 1.0) * (1.0 - ink) + 0.26 * ink
            pg = np.clip((0.15 * grad + veins * 0.2 + sun * 0.6) * grain, 0.0, 1.0) * (1.0 - ink) + 0.05 * ink
            pb = np.clip((0.11 * grad + sun * 0.3) * grain, 0.0, 1.0) * (1.0 - ink) + 0.05 * ink

            oa = layer[:, :, 3:4]
            pa = a_p[:, :, None]
            out_a = np.clip(pa + oa * (1.0 - pa), 0.0, 1.0)
            p_rgb = np.stack([pr, pg, pb], axis=2)
            layer[:, :, :3] = (p_rgb * pa + layer[:, :, :3] * oa * (1.0 - pa)) / np.maximum(out_a, 1e-5)
            layer[:, :, 3:4] = out_a

        _POPPY_CUP_CACHE[key] = layer
        return layer

    @classmethod
    def from_plate(cls, bg_rgb: np.ndarray, stem_base_x: float = 960.0, stem_base_y: float = 1140.0,
                   receptacle_x: float = 960.0, receptacle_y: float = 820.0, petal_width: float = 640.0) -> "BendingPoppyFlower":
        bh, bw = bg_rgb.shape[:2]
        x0, y0, x1, y1 = int(bw * 0.72), int(bh * 0.60), int(bw * 0.90), int(bh * 0.84)
        patch = bg_rgb[y0:y1, x0:x1].copy()
        ph, pw = patch.shape[:2]
        r, g, b = patch[:, :, 0], patch[:, :, 1], patch[:, :, 2]
        red_m = np.clip((r - np.maximum(g, b) - 0.12) / 0.24, 0.0, 1.0)
        yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
        ell = np.clip(1.45 - (((xx - pw * 0.5) / (pw * 0.46)) ** 2 + ((yy - ph * 0.52) / (ph * 0.44)) ** 2) * 1.15, 0.0, 1.0)
        alpha = cv2.GaussianBlur(red_m * ell, (13, 13), 3.5)
        if float(alpha.max()) < 0.25:
            petal = None
        else:
            petal = np.concatenate([patch, alpha[:, :, None]], axis=2)
        return cls(stem_base_x, stem_base_y, receptacle_x, receptacle_y, petal_width, petal_rgba=petal)

    def step_physics(self, load_weight: float, breeze_t: float, dt: float = 1.0 / 30.0) -> tuple[float, float]:
        """Update elastic petal bend and living stem sway; returns (bend_px, sway_px)."""
        target_bend = max(0.0, float(load_weight)) * 28.0
        bend_px = self.bend_spring.step(target_bend, dt)
        target_sway = 9.0 * math.sin(breeze_t * 1.65) + 3.0 * math.cos(breeze_t * 2.9)
        sway_px = self.sway_spring.step(target_sway, dt)
        return bend_px, sway_px

    def emit_pollen_burst(self, count: int, origin_x: float, origin_y: float, target_x: float, target_y: float, seed: int = 0) -> None:
        rng = np.random.default_rng(7000 + seed)
        for _ in range(count):
            self.pollen_burst.append({
                "x": float(origin_x + rng.uniform(-22.0, 22.0)),
                "y": float(origin_y + rng.uniform(-16.0, 12.0)),
                "vx": float((target_x - origin_x) * rng.uniform(0.9, 1.6) + rng.uniform(-28.0, 28.0)),
                "vy": float((target_y - origin_y) * rng.uniform(0.9, 1.5) - rng.uniform(25.0, 65.0)),
                "life": 1.0,
                "rad": float(rng.uniform(3.2, 6.8)),
            })

    def update_pollen_burst(self, dt: float = 1.0 / 30.0) -> None:
        alive = []
        for p in self.pollen_burst:
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            p["vy"] += 48.0 * dt
            p["life"] -= dt * 1.35
            if p["life"] > 0.02:
                alive.append(p)
        self.pollen_burst = alive

    def geometry_at(self, bend_px: float, sway_px: float) -> dict[str, Any]:
        rx = self.receptacle_x + sway_px
        ry = self.receptacle_y + bend_px * 0.42
        petal_cx = rx
        petal_cy = ry - 26.0 + bend_px * 0.25
        landing_x = petal_cx - self.petal_width * 0.04
        landing_y = petal_cy + bend_px * 0.78
        stamen_x = petal_cx + self.petal_width * 0.22
        stamen_y = petal_cy - 62.0 + bend_px * 0.22
        contact_roi = [
            int(round(landing_x - self.petal_width * 0.35)),
            int(round(landing_y - 110)),
            int(round(landing_x + self.petal_width * 0.45)),
            int(round(landing_y + 110)),
        ]
        return {
            "receptacle": (rx, ry),
            "petal_center": (petal_cx, petal_cy),
            "landing_pos": (landing_x, landing_y),
            "stamen_pos": (stamen_x, stamen_y),
            "petal_contact_roi": contact_roi,
        }

    def draw_flower_body(
        self,
        canvas: np.ndarray,
        bend_px: float,
        sway_px: float,
        contact_shadow_strength: float = 0.0,
        pollen_glow: float = 1.0,
    ) -> dict[str, Any]:
        """Draw attached stem, receptacle, back petals, glowing stamen, bending landing petal, & contact shadow."""
        geom = self.geometry_at(bend_px, sway_px)
        rx, ry = geom["receptacle"]
        petal_cx, petal_cy = geom["petal_center"]
        landing_x, landing_y = geom["landing_pos"]
        stamen_x, stamen_y = geom["stamen_pos"]

        # 1. Attached swaying tapered shaded green stem + gouache leaves anchored to ground bottom
        steps = 14
        ctrl_x = self.stem_base_x + sway_px * 0.38
        ctrl_y = 0.5 * (self.stem_base_y + ry)
        pts_xy: list[tuple[float, float]] = []
        for i in range(steps + 1):
            u = i / float(steps)
            px = (1 - u) ** 2 * self.stem_base_x + 2 * (1 - u) * u * ctrl_x + u ** 2 * rx
            py = (1 - u) ** 2 * self.stem_base_y + 2 * (1 - u) * u * ctrl_y + u ** 2 * ry
            pts_xy.append((px, py))

        _draw_tapered_shaded_stem(
            canvas,
            pts_xy,
            base_width=24.0,
            tip_width=13.0,
            stem_color=(0.30, 0.55, 0.22),
            soft_feather=0.9,
        )

        # Veined gouache stem leaves
        hero_leaf = _build_gouache_leaf_rgba(104, 34, (0.30, 0.54, 0.21), seed=53)
        mx, my = pts_xy[steps // 2]
        _composite_rgba_at_point(canvas, hero_leaf, mx - 42.0, my + 8.0, angle_deg=158.0 - sway_px * 0.22)
        _composite_rgba_at_point(canvas, hero_leaf, mx + 44.0, my - 18.0, angle_deg=24.0 + sway_px * 0.22)

        # Shaded green sepal cup / receptacle under flower head
        cv2.ellipse(canvas, (int(round(rx)), int(round(ry + 7))), (48, 22), 0, 0, 360, (0.21, 0.40, 0.16), -1, lineType=cv2.LINE_AA)
        cv2.ellipse(canvas, (int(round(rx - 4)), int(round(ry + 4))), (40, 16), 0, 0, 360, (0.31, 0.55, 0.22), -1, lineType=cv2.LINE_AA)

        # 2. Painterly gouache rear cup petals for volumetric blossom depth
        rear_cup = self._build_rear_cup_rgba(self.petal_width)
        _composite_rgba_at_point(canvas, rear_cup, petal_cx + self.petal_width * 0.05, petal_cy - 46.0, angle_deg=-sway_px * 0.18)

        # 3. Organic golden stamen center tucked INSIDE the cup (behind front petal rim!)
        st_ix, st_iy = int(round(stamen_x)), int(round(stamen_y))
        cv2.ellipse(canvas, (st_ix, st_iy + 14), (56, 26), 0, 0, 360, (0.14, 0.08, 0.10), -1, lineType=cv2.LINE_AA)
        cv2.ellipse(canvas, (st_ix, st_iy - 2), (24, 13), 0, 0, 360, (0.56, 0.60, 0.24), -1, lineType=cv2.LINE_AA)
        cv2.ellipse(canvas, (st_ix - 2, st_iy - 4), (18, 9), 0, 0, 360, (0.76, 0.74, 0.28), -1, lineType=cv2.LINE_AA)
        anther_pts: list[tuple[float, float, float, float]] = []
        for k in range(15):
            ang = -2.65 + k * 0.38
            ax = stamen_x + math.cos(ang) * (50.0 + (k % 2) * 8.0)
            ay = stamen_y + math.sin(ang) * 18.0 - 12.0
            cv2.line(canvas, (st_ix, st_iy + 4), (int(round(ax)), int(round(ay))), (0.22, 0.14, 0.11), 2, lineType=cv2.LINE_AA)
            anther_pts.append((ax, ay, 4.8, min(1.0, 0.88 * pollen_glow)))
        add_glow_particles(canvas, anther_pts, color_outer=(0.98, 0.78, 0.20), color_core=(1.0, 0.96, 0.64))

        # 4. Elastic bending front landing petal overlapping the lower cup cleanly
        ph, pw = self.petal_rgba.shape[:2]
        sc = self.petal_width / float(pw)
        nh, nw = max(8, int(round(ph * sc))), max(8, int(round(pw * sc)))
        p_r = cv2.resize(self.petal_rgba, (nw, nh), interpolation=cv2.INTER_LINEAR)
        xx = np.linspace(-1.0, 1.0, nw, dtype=np.float32)
        sag = (1.0 - xx ** 2) * bend_px
        map_x = np.tile(np.arange(nw, dtype=np.float32), (nh, 1))
        map_y = np.arange(nh, dtype=np.float32)[:, None] - sag[None, :]
        bent = cv2.remap(p_r, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
        x0, y0 = int(round(petal_cx - nw * 0.5)), int(round(petal_cy - nh * 0.40))
        x1, y1 = min(W, x0 + nw), min(H, y0 + nh)
        cx0, cy0 = max(0, x0), max(0, y0)
        if x1 > cx0 and y1 > cy0:
            src = bent[cy0 - y0:y1 - y0, cx0 - x0:x1 - x0]
            a = src[:, :, 3:4]
            canvas[cy0:y1, cx0:x1] = canvas[cy0:y1, cx0:x1] * (1.0 - a) + src[:, :, :3] * a

        # 5. Contact shadow under Lili's feet
        if contact_shadow_strength > 0.01:
            sx0, sy0 = max(0, int(landing_x - 160)), max(0, int(landing_y - 52))
            sx1, sy1 = min(W, int(landing_x + 160)), min(H, int(landing_y + 52))
            if sx1 > sx0 and sy1 > sy0:
                yy_s, xx_s = np.mgrid[sy0:sy1, sx0:sx1].astype(np.float32)
                sh = np.exp(-(((xx_s - landing_x) / 88.0) ** 2 + ((yy_s - landing_y + 3.0) / 21.0) ** 2) * 1.9) * contact_shadow_strength * 0.48
                canvas[sy0:sy1, sx0:sx1] *= (1.0 - sh[:, :, None])

        return geom

    def draw_pollen_particles(self, canvas: np.ndarray) -> None:
        if not self.pollen_burst:
            return
        pts = [(p["x"], p["y"], p["rad"], max(0.0, min(1.0, p["life"]))) for p in self.pollen_burst]
        add_glow_particles(canvas, pts, color_outer=(1.0, 0.84, 0.24), color_core=(1.0, 0.98, 0.78))


class SecondarySpriteActor:
    """Secondary living actor (butterfly, companion bee, woodland friend) with optional mouth swap."""

    def __init__(self, closed_rgba: np.ndarray, talk_rgba: np.ndarray | None = None):
        self.closed = closed_rgba
        self.talk = talk_rgba if talk_rgba is not None else closed_rgba

    def draw(
        self,
        canvas: np.ndarray,
        cx: float,
        cy: float,
        target_w: float,
        t: float,
        angle_deg: float = 0.0,
        facing: float = 1.0,
        flap_hz: float = 0.0,
        talking: bool = False,
        tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
    ) -> list[float]:
        sp = self.talk if talking else self.closed
        flap = (0.62 + 0.38 * (math.sin(t * flap_hz * math.pi) ** 2)) if flap_hz > 0.1 else 1.0
        return composite_rgba(canvas, sp, cx, cy, target_w, angle_deg=angle_deg, sx_mult=facing * flap, sy_mult=1.0, tint=tint)


def draw_distant_birds(canvas: np.ndarray, t: float, birds: list[tuple[float, float, float, float, float]]) -> None:
    """Draw animated flapping bird silhouettes in distant sky: [(x0, y0, vx, scale, phase), ...]."""
    for x0, y0, vx, sc, ph in birds:
        bx = (x0 + t * vx) % (W + 160) - 80
        by = y0 + math.sin(t * 1.4 + ph) * 14.0
        flap = math.sin(t * 5.2 * math.pi + ph) * 9.0 * sc
        wing_span = 22.0 * sc
        pts_l = np.array([
            [int(bx - wing_span), int(by - flap)],
            [int(bx - wing_span * 0.45), int(by - flap * 0.55 - 4 * sc)],
            [int(bx), int(by)],
            [int(bx + wing_span * 0.45), int(by - flap * 0.55 - 4 * sc)],
            [int(bx + wing_span), int(by - flap)],
        ], dtype=np.int32).reshape((-1, 1, 2))
        cv2.polylines(canvas, [pts_l], False, (0.24, 0.25, 0.34), max(2, int(round(2.4 * sc))), lineType=cv2.LINE_AA)


# ---------------------------------------------------------------------------
# Layer 7 Atmospheric Particles, Lighting & Film Grade
# ---------------------------------------------------------------------------

def add_glow_particles(
    canvas: np.ndarray,
    particles: list[tuple[float, float, float, float]],
    color_outer: tuple[float, float, float] = (1.0, 0.86, 0.28),
    color_core: tuple[float, float, float] = (1.0, 0.97, 0.80),
) -> None:
    if not particles:
        return
    glow = np.zeros((H, W, 3), dtype=np.float32)
    for px, py, rad, alpha in particles:
        if alpha <= 0.01 or px < -50 or px > W + 50 or py < -50 or py > H + 50:
            continue
        ix, iy = int(round(px)), int(round(py))
        r_outer = max(2, int(round(rad * 2.4)))
        r_core = max(1, int(round(rad * 0.85)))
        cv2.circle(glow, (ix, iy), r_outer, (color_outer[0] * alpha * 0.45, color_outer[1] * alpha * 0.45, color_outer[2] * alpha * 0.45), -1, lineType=cv2.LINE_AA)
        cv2.circle(glow, (ix, iy), r_core, (color_core[0] * alpha, color_core[1] * alpha, color_core[2] * alpha), -1, lineType=cv2.LINE_AA)
    glow = cv2.GaussianBlur(glow, (0, 0), 4.0)
    canvas[:] = np.clip(canvas + glow * (1.0 - canvas * 0.35), 0.0, 1.0)


def draw_particles(canvas: np.ndarray, t: float, kind: str = "pollen", count: int = 32, seed: int = 42) -> None:
    rng = np.random.default_rng(seed)
    xs0 = rng.uniform(0.0, W, count)
    ys0 = rng.uniform(0.0, H, count)
    spds = rng.uniform(12.0, 40.0, count)
    phases = rng.uniform(0.0, 6.283, count)
    sizes = rng.uniform(2.5, 6.8, count)

    for i in range(count):
        if kind == "pollen":
            x = (xs0[i] + t * spds[i] * 0.8 + math.sin(t * 1.2 + phases[i]) * 24.0) % W
            y = (ys0[i] - t * spds[i] * 0.22 + math.cos(t * 1.0 + phases[i]) * 16.0) % H
            alpha = 0.36 + 0.36 * math.sin(t * 2.8 + phases[i])
            col = (1.0, 0.91, 0.50)
            rad = int(max(2, sizes[i]))
        elif kind == "petals":
            x = (xs0[i] + t * spds[i] * 1.35 + math.sin(t * 1.7 + phases[i]) * 38.0) % W
            y = (ys0[i] + t * spds[i] * 0.48 + math.cos(t * 2.0 + phases[i]) * 20.0) % H
            alpha = 0.72
            col = (0.93, 0.22, 0.24)
            rad = int(max(4, sizes[i] * 1.4))
        elif kind == "sakura":
            x = (xs0[i] + t * spds[i] * 1.2 + math.sin(t * 1.6 + phases[i]) * 32.0) % W
            y = (ys0[i] + t * spds[i] * 0.44 + math.cos(t * 1.9 + phases[i]) * 18.0) % H
            alpha = 0.78
            col = (0.98, 0.78, 0.86)
            rad = int(max(4, sizes[i] * 1.3))
        elif kind == "snow":
            x = (xs0[i] + math.sin(t * 1.1 + phases[i]) * 22.0 + t * 10.0) % W
            y = (ys0[i] + t * spds[i] * 0.95) % H
            alpha = 0.75
            col = (0.96, 0.98, 1.0)
            rad = int(max(2, sizes[i] * 0.85))
        elif kind == "fireflies":
            x = (xs0[i] + math.sin(t * 0.75 + phases[i]) * 48.0 + t * 7.0) % W
            y = (H * 0.36 + (ys0[i] % (H * 0.60)) + math.cos(t * 1.0 + phases[i]) * 26.0) % H
            alpha = max(0.0, 0.15 + 0.80 * (0.5 + 0.5 * math.sin(t * 2.5 + phases[i])))
            col = (1.0, 0.88, 0.42)
            rad = int(max(3, sizes[i] * 1.2))
        elif kind == "stars":
            x = xs0[i]
            y = ys0[i] * 0.56
            alpha = 0.22 + 0.70 * (0.5 + 0.5 * math.sin(t * 2.2 + phases[i]))
            col = (0.96, 0.98, 1.0)
            rad = int(max(2, sizes[i] * 0.65))
        else:
            continue

        ix, iy = int(x), int(y)
        r_glow = rad * 3
        x0, y0 = max(0, ix - r_glow), max(0, iy - r_glow)
        x1, y1 = min(W, ix + r_glow + 1), min(H, iy + r_glow + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        dist2 = ((xx - x) ** 2 + (yy - y) ** 2) / max(1.0, float(rad * rad))
        if kind in ("petals", "sakura"):
            ang = t * 1.7 + phases[i]
            dx = (xx - x) * math.cos(ang) - (yy - y) * math.sin(ang)
            dy = (xx - x) * math.sin(ang) + (yy - y) * math.cos(ang)
            g = np.clip(1.0 - ((dx / (rad * 1.3)) ** 2 + (dy / (rad * 0.72)) ** 2), 0.0, 1.0) ** 0.7
            a_patch = (g * alpha)[:, :, None]
            canvas[y0:y1, x0:x1] = canvas[y0:y1, x0:x1] * (1.0 - a_patch) + np.array(col, dtype=np.float32) * a_patch
        else:
            glow = np.exp(-dist2 * 0.35) * alpha
            core = np.exp(-dist2 * 2.2) * min(1.0, alpha * 1.3)
            patch_col = (glow[:, :, None] * 0.55 + core[:, :, None] * 0.65) * np.array(col, dtype=np.float32)
            canvas[y0:y1, x0:x1] = np.clip(canvas[y0:y1, x0:x1] + patch_col, 0.0, 1.0)


def draw_sunbeams(canvas: np.ndarray, t: float, origin_x: float = 0.14, strength: float = 0.13) -> None:
    dx = _GX / W - origin_x
    dy = _GY / H + 0.12
    angle = np.arctan2(dy, dx + 1e-4)
    rays = (0.5 + 0.5 * np.sin(angle * 16.0 + t * 0.30)) ** 3
    falloff = np.exp(-((dx * dx + dy * dy) * 1.65))
    beam = (rays * falloff * strength)[:, :, None]
    canvas[:] = np.clip(canvas + beam * np.array([1.0, 0.93, 0.72], dtype=np.float32), 0.0, 1.0)


def draw_shooting_star(canvas: np.ndarray, t: float, t_start: float, dur: float, p0: tuple[float, float], p1: tuple[float, float]) -> None:
    if t < t_start or t > t_start + dur:
        return
    u = (t - t_start) / max(1e-4, dur)
    env = math.sin(u * math.pi)
    for k in range(18):
        uk = max(0.0, u - k * 0.012)
        tx = p0[0] + (p1[0] - p0[0]) * uk
        ty = p0[1] + (p1[1] - p0[1]) * uk
        fade = env * ((1.0 - k / 18.0) ** 1.8)
        rad = max(1, int(round(4.5 * (1.0 - k / 20.0))))
        ix, iy = int(tx), int(ty)
        rg = rad * 3
        x0, y0 = max(0, ix - rg), max(0, iy - rg)
        x1, y1 = min(W, ix + rg + 1), min(H, iy + rg + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        g = np.exp(-(((xx - tx) ** 2 + (yy - ty) ** 2) / max(1.0, float(rad * rad))) * 0.45) * fade * 0.85
        canvas[y0:y1, x0:x1] = np.clip(canvas[y0:y1, x0:x1] + g[:, :, None] * np.array([1.0, 0.98, 0.86], dtype=np.float32), 0.0, 1.0)


def draw_pollen_slipstream(canvas: np.ndarray, trail: list[tuple[float, float, float]], t: float) -> None:
    for idx, (px, py, t_spawn) in enumerate(trail):
        age = t - t_spawn
        if age < 0.0 or age > 1.35:
            continue
        fade = (1.0 - age / 1.35) ** 1.4
        dx = math.sin(idx * 2.1 + age * 4.5) * 14.0 * age
        dy = 22.0 * age + math.cos(idx * 1.7 + age * 3.8) * 9.0 * age
        x, y = px + dx, py + dy
        rad = max(2, int(round((5.5 - age * 2.4) * (0.8 + 0.25 * math.sin(idx * 3.3 + t * 9.0)))))
        ix, iy = int(x), int(y)
        rg = rad * 3
        x0, y0 = max(0, ix - rg), max(0, iy - rg)
        x1, y1 = min(W, ix + rg + 1), min(H, iy + rg + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        d2 = ((xx - x) ** 2 + (yy - y) ** 2) / max(1.0, float(rad * rad))
        glow = (np.exp(-d2 * 0.35) * 0.50 + np.exp(-d2 * 2.4) * 0.72) * fade
        canvas[y0:y1, x0:x1] = np.clip(
            canvas[y0:y1, x0:x1] + glow[:, :, None] * np.array([1.0, 0.90, 0.44], dtype=np.float32),
            0.0, 1.0,
        )


def apply_film_grade(
    frame: np.ndarray,
    frame_idx: int,
    mood: str = "spring",
    grain_strength: float = 0.010,
) -> np.ndarray:
    """Apply subtle atmospheric bloom, mood tint, vignette & 35mm organic grain (Rec.709 [0, 1])."""
    f = frame.astype(np.float32)
    hi = np.clip((f - 0.78) * 2.3, 0.0, 1.0)
    if float(hi.max()) > 0.02:
        small_hi = cv2.resize(hi, (W // 8, H // 8), interpolation=cv2.INTER_AREA)
        bloom = cv2.GaussianBlur(small_hi, (0, 0), 3.0)
        bloom = cv2.resize(bloom, (W, H), interpolation=cv2.INTER_LINEAR)
        f = np.clip(f + bloom * np.array([0.14, 0.12, 0.07], dtype=np.float32), 0.0, 1.0)

    if mood == "dawn":
        f = np.clip(f * np.array([1.04, 1.00, 0.96], dtype=np.float32) + np.array([0.018, 0.010, 0.014], dtype=np.float32), 0.0, 1.0)
    elif mood == "sunset":
        f = np.clip(f * np.array([1.06, 0.98, 0.91], dtype=np.float32) + np.array([0.022, 0.008, 0.0], dtype=np.float32), 0.0, 1.0)
    elif mood == "night":
        f = np.clip(f * np.array([0.93, 0.96, 1.05], dtype=np.float32) + np.array([0.0, 0.006, 0.020], dtype=np.float32), 0.0, 1.0)
    elif mood == "winter":
        f = np.clip(f * np.array([0.96, 0.99, 1.04], dtype=np.float32) + np.array([0.006, 0.008, 0.016], dtype=np.float32), 0.0, 1.0)
    elif mood == "poppy":
        f = np.clip(f * np.array([1.03, 1.00, 0.97], dtype=np.float32) + np.array([0.010, 0.005, 0.008], dtype=np.float32), 0.0, 1.0)
    else:
        f = np.clip(f * np.array([1.015, 1.015, 0.985], dtype=np.float32) + np.array([0.008, 0.008, 0.010], dtype=np.float32), 0.0, 1.0)

    f = f * _VIGNETTE

    if grain_strength > 0:
        rng = np.random.default_rng(100003 + frame_idx * 7919)
        g_small = rng.normal(0.0, grain_strength, size=(H // 3, W // 3, 1)).astype(np.float32)
        g_full = cv2.resize(g_small, (W, H), interpolation=cv2.INTER_LINEAR)[:, :, None]
        f = np.clip(f + g_full, 0.0, 1.0)
    return f


# ---------------------------------------------------------------------------
# Unified 7-Layer LivingSceneStage
# ---------------------------------------------------------------------------

class LivingSceneStage:
    """
    7-Layer Multiplane Compositor (1920x1080 Rec.709):
      1. Sky & drifting clouds
      2. Multiplane depth-parallax background (distant hills / haze)
      3. Midground meadow & animated water shimmer
      4. Secondary living flora (`ArticulatedFlower`) & fauna (`SecondarySpriteActor`, birds)
      5. Hero interactive props & main character plane (rendered via callback or `BendingPoppyFlower`)
      6. Out-of-focus foreground framing grasses/stems/petals (1.25–1.60x parallax)
      7. Volumetric sunbeams, particles & `bt709` film grade
    """

    def __init__(
        self,
        bg_rgb: np.ndarray,
        depth_map: np.ndarray | None = None,
        mood: str = "spring",
        water_kind: str | None = None,
        clouds: list[DriftingCloud] | None = None,
        birds: list[tuple[float, float, float, float, float]] | None = None,
        midground_flowers: list[ArticulatedFlower] | None = None,
        fg_elements: list[tuple[np.ndarray, float, float, float, float]] | None = None,  # (rgba, x0, y0, width, sway_amp)
    ):
        self.bg_rgb = bg_rgb.astype(np.float32)
        self.depth = depth_map if depth_map is not None else load_depth_map(None)
        self.mood = mood
        self.water_mask = detect_water_mask(self.bg_rgb, kind=water_kind) if water_kind else None
        self.clouds = clouds or []
        self.birds = birds or []
        self.midground_flowers = midground_flowers or []
        self.fg_elements = fg_elements or []

    def render_backdrop(
        self,
        t: float,
        pan_x: float = 0.0,
        pan_y: float = 0.0,
        zoom: float = 1.03,
        breeze_amp: float = 0.4,
        bg_override: np.ndarray | None = None,
    ) -> np.ndarray:
        """Render Layers 1–4 (sky clouds, depth-parallax plate, water shimmer, secondary birds/flora)."""
        src_bg = bg_override if bg_override is not None else self.bg_rgb
        inv_z = 1.0 / max(1.001, zoom)
        cx, cy = W * 0.5, H * 0.5
        px = pan_x * (0.24 + 1.05 * self.depth)
        py = pan_y * (0.24 + 0.95 * self.depth)
        if breeze_amp > 0.01:
            grass_mask = np.clip((self.depth - 0.55) / 0.45, 0.0, 1.0)
            sway = np.sin(_GX * 0.009 + t * 1.65) * breeze_amp * grass_mask
        else:
            sway = 0.0

        map_x = (_GX - cx) * inv_z + cx - px + sway
        map_y = (_GY - cy) * inv_z + cy - py
        frame = cv2.remap(
            src_bg,
            map_x.astype(np.float32),
            map_y.astype(np.float32),
            interpolation=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REFLECT_101,
        )

        # Layer 1: Drifting painted cloud wisps in sky
        for cl in self.clouds:
            cx_c = (cl.x0 + t * cl.speed_px_s - pan_x * 0.12) % (W + cl.width * 1.4) - cl.width * 0.7
            cy_c = cl.y - pan_y * 0.08
            x0, y0 = max(0, int(cx_c - cl.width * 0.6)), max(0, int(cy_c - cl.height * 0.6))
            x1, y1 = min(W, int(cx_c + cl.width * 0.6)), min(H, int(cy_c + cl.height * 0.6))
            if x1 > x0 and y1 > y0:
                yy_c, xx_c = np.mgrid[y0:y1, x0:x1].astype(np.float32)
                g = np.exp(-(((xx_c - cx_c) / max(1.0, cl.width * 0.42)) ** 2 + ((yy_c - cy_c) / max(1.0, cl.height * 0.40)) ** 2))
                a = (g * cl.opacity)[:, :, None]
                frame[y0:y1, x0:x1] = frame[y0:y1, x0:x1] * (1.0 - a) + np.array(cl.tint, dtype=np.float32) * a

        # Layer 3: Midground water glints
        if self.water_mask is not None:
            add_water_shimmer(frame, self.water_mask, t, warm=(self.mood == "sunset"))

        # Layer 4a: Distant flapping birds in sky
        if self.birds:
            draw_distant_birds(frame, t, self.birds)

        # Layer 4b: Articulated living midground flowers
        for fl in self.midground_flowers:
            fl.draw(frame, t, pan_offset_x=-pan_x * 0.75)

        return frame

    def render_foreground_and_grade(
        self,
        frame: np.ndarray,
        frame_idx: int,
        t: float,
        pan_x: float = 0.0,
        sunbeam_origin_x: float = 0.16,
        sunbeam_strength: float = 0.13,
        particle_kind: str | None = "pollen",
        particle_count: int = 28,
        particle_seed: int = 900,
        fg_grass_sway: bool = True,
    ) -> np.ndarray:
        """Render Layers 6–7 (out-of-focus foreground parallax elements, volumetric rays, particles, grade)."""
        # Layer 6: Out-of-focus foreground framing elements at 1.35x parallax
        for rgba, x0, y0, width, sway_amp in self.fg_elements:
            sw = sway_amp * math.sin(t * 1.85 + x0 * 0.01)
            fx = x0 - pan_x * 1.35 + sw
            composite_rgba(frame, rgba, fx, y0, width, angle_deg=sw * 0.25)

        if fg_grass_sway:
            # Soft out-of-focus bokeh foreground meadow grass & wildflower tufts at bottom corners
            tuft_l = _build_fg_bokeh_tuft_rgba(self.mood, side="left")
            tuft_r = _build_fg_bokeh_tuft_rgba(self.mood, side="right")
            for idx, (tuft, gx, gy, sc_t) in enumerate((
                (tuft_l, 145.0, H - 92.0, 0.96),
                (tuft_l, 345.0, H - 62.0, 0.72),
                (tuft_r, 1575.0, H - 64.0, 0.74),
                (tuft_r, 1780.0, H - 94.0, 0.96),
            )):
                sw = 11.0 * math.sin(t * 1.65 + idx * 1.4)
                bx = gx - pan_x * 1.45 + sw
                _composite_rgba_at_point(frame, tuft, bx, gy, angle_deg=-sw * 0.22, scale=sc_t)

        # Layer 7: Volumetric sunbeams, particles & film grade
        if sunbeam_strength > 0.005 and self.mood != "night":
            draw_sunbeams(frame, t, origin_x=sunbeam_origin_x, strength=sunbeam_strength)
        if particle_kind:
            draw_particles(frame, t, kind=particle_kind, count=particle_count, seed=particle_seed)
        return apply_film_grade(frame, frame_idx, mood=self.mood)


# ---------------------------------------------------------------------------
# CutsManifest (`cuts.json`) Writer
# ---------------------------------------------------------------------------

@dataclass
class CutsManifest:
    """
    Records planned hard cuts, fade windows, intentional holds, subject/mouth/petal ROIs,
    and dialogue windows for automated QA (`qa_v6_suite.py`).
    """

    fps: int = 30
    total_frames: int = 0
    hard_cuts: list[int] = field(default_factory=list)
    fade_windows: list[dict[str, Any]] = field(default_factory=list)
    intentional_holds: list[dict[str, Any]] = field(default_factory=list)
    subject_roi_timeline: list[dict[str, Any]] = field(default_factory=list)
    dialogue_windows: list[dict[str, Any]] = field(default_factory=list)
    scenes: list[dict[str, Any]] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    def add_hard_cut(self, frame_idx: int) -> None:
        fi = int(frame_idx)
        if fi not in self.hard_cuts:
            self.hard_cuts.append(fi)

    def add_fade_window(self, start_frame: int, end_frame: int, fade_type: str = "fade_in") -> None:
        self.fade_windows.append({
            "start_frame": int(start_frame),
            "end_frame": int(end_frame),
            "type": str(fade_type),
        })

    def add_intentional_hold(self, start_frame: int, end_frame: int, reason: str) -> None:
        self.intentional_holds.append({
            "start_frame": int(start_frame),
            "end_frame": int(end_frame),
            "reason": str(reason),
        })

    def record_subject_frame(
        self,
        frame_idx: int,
        telemetry: dict[str, Any],
        active_acting: bool = True,
        petal_contact_roi: list[int] | None = None,
    ) -> None:
        entry: dict[str, Any] = {
            "frame": int(frame_idx),
            "bbox": telemetry.get("subject_bbox", [0, 0, 0, 0]),
            "active_acting": bool(active_acting),
            "mouth_viseme": str(telemetry.get("mouth_viseme", "closed")),
            "acting_clock_frame": int(telemetry.get("acting_clock_frame", frame_idx)),
        }
        if telemetry.get("mouth_roi") is not None:
            entry["mouth_roi"] = telemetry["mouth_roi"]
        if petal_contact_roi is not None:
            entry["petal_contact_roi"] = [int(v) for v in petal_contact_roi]
        self.subject_roi_timeline.append(entry)

    def add_dialogue_window(self, speaker: str, start_frame: int, end_frame: int, audio_path: str = "") -> None:
        self.dialogue_windows.append({
            "speaker": str(speaker),
            "start_frame": int(start_frame),
            "end_frame": int(end_frame),
            "audio_path": str(audio_path),
        })

    def add_scene_boundary(self, scene_id: str, start_frame: int, end_frame: int) -> None:
        self.scenes.append({
            "scene_id": str(scene_id),
            "start_frame": int(start_frame),
            "end_frame": int(end_frame),
        })

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "version": "6.0",
            "fps": int(self.fps),
            "total_frames": int(self.total_frames),
            "hard_cuts": sorted(self.hard_cuts),
            "fade_windows": self.fade_windows,
            "intentional_holds": self.intentional_holds,
            "subject_roi_timeline": self.subject_roi_timeline,
            "dialogue_windows": self.dialogue_windows,
        }
        if self.scenes:
            payload["scenes"] = self.scenes
        if self.extra:
            payload.update(self.extra)
        return payload

    def write(self, path: Path | str) -> Path:
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = out_path.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp_path, out_path)
        return out_path
