"""
living_world_v7.py — Organic Studio Ghibli-Inspired Living Environment Engine (V7)
for L'Abeille Voyageuse.

Design Philosophy (fixing V6's systemic visual flaws):
  - BANS V6's synthetic radial white `draw_sunbeams()` spoke streaks!
  - BANS flat MS-Paint procedural `ArticulatedFlower` circles!
  - Drives real rolling wind waves directly through the hand-painted grass & poppy plates
    using smooth multi-octave depth-weighted displacement (`cv2.remap`).
  - Extracts REAL hand-painted foreground poppy blooms & petals from the same plate for
    authentic style-matched depth occlusion (`1.30x–1.55x` parallax).
  - Provides localized elastic petal-bend deformation (`warp_painted_petal_dip`) directly
    on the hand-painted hero poppy in `ghibli_bg_08.png` when Lili lands!
  - Subtle atmospheric haze, natural directional sunlight glow, gentle water ripples,
    distant flapping swallows, delicate wind-driven petals/pollen, luminance-weighted
    film halation & fine organic 35mm grain.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

W, H, FPS = 1920, 1080, 30
_GY, _GX = np.mgrid[0:H, 0:W].astype(np.float32)
_VIGNETTE_SOFT = (
    1.0 - 0.13 * (((_GX / W - 0.5) * 1.38) ** 2 + ((_GY / H - 0.5) * 1.28) ** 2)
).clip(0.84, 1.0)[:, :, None].astype(np.float32)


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
    return np.repeat(np.linspace(0.04, 0.96, H, dtype=np.float32)[:, None], W, axis=1)


def crop_1080p(img: np.ndarray, box_norm: tuple[float, float, float, float], interp: int = cv2.INTER_CUBIC) -> np.ndarray:
    """Crop normalized (x0, y0, x1, y1) preserving 16:9 composition and resize to 1920x1080."""
    ih, iw = img.shape[:2]
    x0 = max(0, int(round(box_norm[0] * iw)))
    y0 = max(0, int(round(box_norm[1] * ih)))
    x1 = min(iw, int(round(box_norm[2] * iw)))
    y1 = min(ih, int(round(box_norm[3] * ih)))
    return cv2.resize(img[y0:y1, x0:x1], (W, H), interpolation=interp)


def alpha_over_rgba(canvas: np.ndarray, src_rgba: np.ndarray, cx: float, cy: float,
                    target_w: float, angle_deg: float = 0.0, sx_mult: float = 1.0,
                    sy_mult: float = 1.0, opacity: float = 1.0,
                    tint: tuple[float, float, float] = (1.0, 1.0, 1.0)) -> list[float]:
    """Smooth localized alpha-over onto float32 RGB canvas."""
    sh, sw = src_rgba.shape[:2]
    sc = float(target_w) / max(1.0, float(sw))
    nw = max(4, int(round(sw * sc * abs(sx_mult))))
    nh = max(4, int(round(sh * sc * abs(sy_mult))))
    interp = cv2.INTER_AREA if sc < 1.0 else cv2.INTER_LINEAR
    rs = cv2.resize(src_rgba, (nw, nh), interpolation=interp)
    if sx_mult < 0:
        rs = rs[:, ::-1, :]

    if abs(angle_deg) > 0.05:
        pad = int(max(nw, nh) * 0.28) + 4
        rs = cv2.copyMakeBorder(rs, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))
        ph, pw = rs.shape[:2]
        rm = cv2.getRotationMatrix2D((pw * 0.5, ph * 0.5), angle_deg, 1.0)
        rs = cv2.warpAffine(rs, rm, (pw, ph), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    else:
        ph, pw = nh, nw

    x0 = int(round(cx - pw * 0.5))
    y0 = int(round(cy - ph * 0.5))
    cx0, cy0 = max(0, x0), max(0, y0)
    cx1, cy1 = min(W, x0 + pw), min(H, y0 + ph)
    if cx1 <= cx0 or cy1 <= cy0:
        return [0.0, 0.0, 0.0, 0.0]

    patch = rs[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0]
    a = np.clip(patch[:, :, 3:4] * float(opacity), 0.0, 1.0)
    rgb = patch[:, :, :3]
    if tint != (1.0, 1.0, 1.0):
        rgb = np.clip(rgb * np.array(tint, dtype=np.float32), 0.0, 1.0)
    canvas[cy0:cy1, cx0:cx1] = canvas[cy0:cy1, cx0:cx1] * (1.0 - a) + rgb * a
    return [float(cx0), float(cy0), float(cx1), float(cy1)]


# ---------------------------------------------------------------------------
# Painterly Extraction & Wind-Driven World Rendering
# ---------------------------------------------------------------------------

def extract_painted_poppy_foreground(
    bg_rgb: np.ndarray,
    box_norm: tuple[float, float, float, float],
    dof_blur: float = 0.0,
    opacity: float = 0.96,
) -> np.ndarray:
    """
    Extract a REAL hand-painted scarlet poppy (+ optional stem) directly from the plate
    so foreground occlusion shares 100% identical brushwork, ink, and palette!
    """
    bh, bw = bg_rgb.shape[:2]
    x0 = max(0, int(round(box_norm[0] * bw)))
    y0 = max(0, int(round(box_norm[1] * bh)))
    x1 = min(bw, int(round(box_norm[2] * bw)))
    y1 = min(bh, int(round(box_norm[3] * bh)))
    patch = bg_rgb[y0:y1, x0:x1].copy()
    ph, pw = patch.shape[:2]

    r, g, b = patch[:, :, 0], patch[:, :, 1], patch[:, :, 2]
    # Rich crimson-orange scarlet score (avoids grabbing green leaves/sky)
    red_dom = np.clip((r - np.maximum(g * 1.12, b * 1.25) - 0.08) / 0.24, 0.0, 1.0)
    # Also softly include dark maroon center seeds inside red bloom envelope
    yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
    ell = np.clip(1.0 - (((xx - pw * 0.5) / (pw * 0.45)) ** 2 + ((yy - ph * 0.5) / (ph * 0.45)) ** 2), 0.0, 1.0)
    bloom_core = cv2.morphologyEx((red_dom > 0.35).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((21, 21), np.uint8))
    alpha = np.maximum(red_dom, bloom_core.astype(np.float32) * 0.95) * np.clip(ell * 2.2, 0.0, 1.0)
    alpha = cv2.GaussianBlur(alpha, (7, 7), 1.8) * float(opacity)

    if dof_blur > 0.4:
        rgb_out = cv2.GaussianBlur(patch, (0, 0), dof_blur)
        alpha = cv2.GaussianBlur(alpha, (0, 0), dof_blur * 0.85)
    else:
        rgb_out = patch
    return np.concatenate([np.clip(rgb_out, 0.0, 1.0), np.clip(alpha, 0.0, 1.0)[:, :, None]], axis=2)


def make_soft_bokeh_plate(
    bg_rgb: np.ndarray,
    crop_norm: tuple[float, float, float, float],
    blur_sigma: float = 11.5,
    warm_glow: tuple[float, float, float] = (0.09, 0.06, 0.02),
) -> np.ndarray:
    """Create a rich, natural painted macro bokeh background with subtle directional sunlight warmth."""
    crop = crop_1080p(bg_rgb, crop_norm, interp=cv2.INTER_CUBIC)
    blurred = cv2.GaussianBlur(crop, (0, 0), blur_sigma)
    # Soft directional warm glow from upper-left sun (NO radial spokes!)
    glow = np.exp(-(((_GX / W - 0.14) ** 2) / 0.28 + ((_GY / H - 0.10) ** 2) / 0.34))[:, :, None]
    return np.clip(blurred + glow * np.array(warm_glow, dtype=np.float32), 0.0, 1.0)


def render_living_plate(
    bg_rgb: np.ndarray,
    depth_map: np.ndarray,
    t: float,
    pan_x: float = 0.0,
    pan_y: float = 0.0,
    zoom: float = 1.04,
    wind_amp_px: float = 3.6,
    wind_freq: float = 1.45,
    sky_cutoff_y: float = 0.34,
) -> np.ndarray:
    """
    Depth-parallax camera warp + rolling multi-octave breeze waves flowing naturally
    across painted grass and flowers (sky stays calm and solid!).
    """
    inv_z = 1.0 / max(1.001, zoom)
    cx, cy = W * 0.5, H * 0.5
    px = pan_x * (0.20 + 0.92 * depth_map)
    py = pan_y * (0.20 + 0.78 * depth_map)

    # Organic wind mask: zero in sky, smoothly rising across meadow & foreground flowers
    y_mask = np.clip((_GY / H - sky_cutoff_y) / max(0.08, 0.85 - sky_cutoff_y), 0.0, 1.0)
    w_mask = (y_mask ** 1.25) * np.clip((depth_map - 0.18) / 0.62, 0.15, 1.0)

    # Rolling meadow wind wave (two non-harmonic gusts moving left -> right)
    gust1 = np.sin(_GX * 0.0042 - t * wind_freq + _GY * 0.0065)
    gust2 = np.cos(_GX * 0.0110 - t * (wind_freq * 1.42) + _GY * 0.009) * 0.42
    sway_x = (gust1 + gust2) * wind_amp_px * w_mask
    sway_y = np.sin(_GX * 0.0060 - t * (wind_freq * 0.9) + 1.2) * (wind_amp_px * 0.24) * w_mask

    map_x = (_GX - cx) * inv_z + cx - px - sway_x
    map_y = (_GY - cy) * inv_z + cy - py - sway_y
    return cv2.remap(
        bg_rgb,
        map_x.astype(np.float32),
        map_y.astype(np.float32),
        interpolation=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REFLECT_101,
    )


def warp_painted_petal_dip(
    frame: np.ndarray,
    center_xy: tuple[float, float],
    dip_px: float,
    radius_x: float = 215.0,
    radius_y: float = 115.0,
    sway_px: float = 0.0,
) -> np.ndarray:
    """
    Localized elastic bend directly on a REAL hand-painted hero poppy petal (`ghibli_bg_08.png`)!
    Zero synthetic procedural flower shapes: bends the genuine Ghibli painted brushwork smoothly.
    """
    if abs(dip_px) < 0.05 and abs(sway_px) < 0.05:
        return frame
    cx, cy = center_xy
    x0 = max(0, int(cx - radius_x * 1.45))
    y0 = max(0, int(cy - radius_y * 1.55))
    x1 = min(W, int(cx + radius_x * 1.45))
    y1 = min(H, int(cy + radius_y * 1.55))
    if x1 <= x0 or y1 <= y0:
        return frame

    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    nx = (xx - cx) / max(1.0, radius_x)
    ny = (yy - cy) / max(1.0, radius_y)
    # Smooth Gaussian bell centered on the painted petal lip & cup
    bell = np.exp(-(nx * nx * 1.25 + ny * ny * 1.40))
    # Remap pulls pixels down on screen when source y is shifted upward (-dip_px)
    map_x = xx - sway_px * bell
    map_y = yy - dip_px * bell
    out = frame.copy()
    patch_warped = cv2.remap(
        frame, map_x.astype(np.float32), map_y.astype(np.float32),
        interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101,
    )
    # Subtle soft compression shading inside the bent petal bowl
    shade = 1.0 - (0.09 * max(0.0, dip_px / 22.0) * bell)[:, :, None]
    out[y0:y1, x0:x1] = np.clip(patch_warped * shade, 0.0, 1.0)
    return out


# ---------------------------------------------------------------------------
# Subtle Atmospheric Elements (NO Harsh Radial God-Rays!)
# ---------------------------------------------------------------------------

@dataclass
class SoftCloud:
    x0: float
    y: float
    width: float
    height: float
    speed_px_s: float
    opacity: float = 0.16
    tint: tuple[float, float, float] = (1.0, 0.98, 0.93)


def draw_soft_clouds(frame: np.ndarray, t: float, clouds: list[SoftCloud], pan_x: float = 0.0) -> None:
    for cl in clouds:
        cx = (cl.x0 + t * cl.speed_px_s - pan_x * 0.10) % (W + cl.width * 1.5) - cl.width * 0.75
        cy = cl.y
        x0, y0 = max(0, int(cx - cl.width * 0.65)), max(0, int(cy - cl.height * 0.65))
        x1, y1 = min(W, int(cx + cl.width * 0.65)), min(H, int(cy + cl.height * 0.65))
        if x1 <= x0 or y1 <= y0:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        g = np.exp(-(((xx - cx) / (cl.width * 0.44)) ** 2 + ((yy - cy) / (cl.height * 0.38)) ** 2))
        a = (g * cl.opacity)[:, :, None]
        frame[y0:y1, x0:x1] = frame[y0:y1, x0:x1] * (1.0 - a) + np.array(cl.tint, dtype=np.float32) * a


def detect_river_mask(rgb: np.ndarray) -> np.ndarray:
    u8 = np.clip(rgb * 255.0, 0, 255).astype(np.uint8)
    hsv = cv2.cvtColor(u8, cv2.COLOR_RGB2HSV).astype(np.float32)
    sat, val = hsv[:, :, 1] / 255.0, hsv[:, :, 2] / 255.0
    m = ((_GY > H * 0.48) & (_GY < H * 0.78) & (_GX > W * 0.28) & (_GX < W * 0.90) & (val > 0.62) & (sat < 0.40)).astype(np.float32)
    return np.clip(cv2.GaussianBlur(m, (19, 19), 5.0), 0.0, 1.0)


def add_water_glints(frame: np.ndarray, mask: np.ndarray, t: float) -> None:
    w1 = np.sin(_GX * 0.042 - t * 3.2 + _GY * 0.045)
    w2 = np.sin(_GX * 0.075 + t * 4.4 - _GY * 0.025)
    glint = np.clip((w1 * w2 - 0.62) / 0.38, 0.0, 1.0) ** 2
    frame[:] = np.clip(frame + (glint * mask * 0.22)[:, :, None] * np.array([0.98, 0.99, 1.0], dtype=np.float32), 0.0, 1.0)


def draw_swallows(frame: np.ndarray, t: float, birds: list[tuple[float, float, float, float, float]]) -> None:
    """Delicate distant swallow silhouettes gently gliding & flapping across horizon."""
    for x0, y0, vx, sc, ph in birds:
        bx = (x0 + t * vx) % (W + 180) - 90
        by = y0 + math.sin(t * 1.3 + ph) * 11.0
        flap = math.sin(t * 4.2 * math.pi + ph) * 7.5 * sc
        span = 18.0 * sc
        pts = np.array([
            [int(bx - span), int(by - flap)],
            [int(bx - span * 0.42), int(by - flap * 0.55 - 3.0 * sc)],
            [int(bx), int(by)],
            [int(bx + span * 0.42), int(by - flap * 0.55 - 3.0 * sc)],
            [int(bx + span), int(by - flap)],
        ], dtype=np.int32).reshape((-1, 1, 2))
        cv2.polylines(frame, [pts], False, (0.28, 0.28, 0.36), max(1, int(round(1.9 * sc))), lineType=cv2.LINE_AA)


def add_directional_sun_haze(frame: np.ndarray, sun_xy_norm: tuple[float, float],
                             color: tuple[float, float, float] = (1.0, 0.90, 0.68),
                             strength: float = 0.075) -> None:
    """
    Replaces V6's harsh radial god-ray spokes with ultra-soft atmospheric sunlight scattering
    matching traditional Ghibli painted skies!
    """
    if strength <= 0.002:
        return
    dx = _GX / W - sun_xy_norm[0]
    dy = _GY / H - sun_xy_norm[1]
    haze = np.exp(-(dx * dx * 1.9 + dy * dy * 2.6)) * float(strength)
    frame[:] = np.clip(frame + haze[:, :, None] * np.array(color, dtype=np.float32), 0.0, 1.0)


def draw_subtle_petals_and_pollen(
    frame: np.ndarray,
    t: float,
    kind: str = "petals",  # "petals" | "pollen"
    count: int = 12,
    seed: int = 707,
    wind_vx: float = 34.0,
) -> None:
    """Restrained, poetic drifting petals & golden pollen motes obeying one coherent wind direction."""
    rng = np.random.default_rng(seed)
    xs0 = rng.uniform(0.0, W, count)
    ys0 = rng.uniform(0.0, H, count)
    spds = rng.uniform(0.75, 1.35, count)
    phs = rng.uniform(0.0, 6.283, count)
    sizes = rng.uniform(4.5, 9.2, count) if kind == "petals" else rng.uniform(1.8, 3.8, count)

    for i in range(count):
        if kind == "petals":
            x = (xs0[i] + t * wind_vx * spds[i] + math.sin(t * 1.3 + phs[i]) * 28.0) % (W + 80) - 40
            y = (ys0[i] + t * (16.0 * spds[i]) + math.cos(t * 1.6 + phs[i]) * 14.0) % (H + 80) - 40
            ang = t * 1.4 + phs[i]
            rad = float(sizes[i])
            ix, iy = int(x), int(y)
            rg = int(rad * 2.2) + 2
            x0, y0 = max(0, ix - rg), max(0, iy - rg)
            x1, y1 = min(W, ix + rg + 1), min(H, iy + rg + 1)
            if x1 <= x0 or y1 <= y0:
                continue
            yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
            dx = (xx - x) * math.cos(ang) - (yy - y) * math.sin(ang)
            dy = (xx - x) * math.sin(ang) + (yy - y) * math.cos(ang)
            g = np.clip(1.0 - ((dx / (rad * 1.35)) ** 2 + (dy / (rad * 0.65)) ** 2), 0.0, 1.0) ** 0.75
            a = (g * 0.68)[:, :, None]
            col = np.array([0.86, 0.21, 0.17], dtype=np.float32)
            frame[y0:y1, x0:x1] = frame[y0:y1, x0:x1] * (1.0 - a) + col * a
        else:
            x = (xs0[i] + t * wind_vx * 0.45 * spds[i] + math.sin(t * 1.1 + phs[i]) * 18.0) % W
            y = (ys0[i] - t * 9.0 * spds[i] + math.cos(t * 0.9 + phs[i]) * 11.0) % H
            alpha = 0.24 + 0.26 * (0.5 + 0.5 * math.sin(t * 2.2 + phs[i]))
            rad = float(sizes[i])
            ix, iy = int(x), int(y)
            rg = int(rad * 3.0) + 2
            x0, y0 = max(0, ix - rg), max(0, iy - rg)
            x1, y1 = min(W, ix + rg + 1), min(H, iy + rg + 1)
            if x1 <= x0 or y1 <= y0:
                continue
            yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
            d2 = ((xx - x) ** 2 + (yy - y) ** 2) / max(1.0, rad * rad)
            glow = (np.exp(-d2 * 0.40) * 0.42 + np.exp(-d2 * 2.2) * 0.62) * alpha
            frame[y0:y1, x0:x1] = np.clip(
                frame[y0:y1, x0:x1] + glow[:, :, None] * np.array([1.0, 0.90, 0.48], dtype=np.float32),
                0.0, 1.0,
            )


def draw_subtle_pollen_stream(frame: np.ndarray, origin_xy: tuple[float, float],
                              target_xy: tuple[float, float], progress: float, t: float) -> None:
    """Delicate glistening pollen arc drifting from real painted stamens directly to Lili's basket."""
    ox, oy = origin_xy
    tx, ty = target_xy
    for k in range(11):
        u = ((progress * 1.4 + k * 0.092) % 1.0)
        arc_y = -28.0 * math.sin(u * math.pi)
        px = ox + (tx - ox) * u + math.sin(t * 5.0 + k * 1.7) * 5.0
        py = oy + (ty - oy) * u + arc_y + math.cos(t * 4.2 + k) * 3.0
        fade = math.sin(u * math.pi) * 0.85
        rad = 2.6 + 1.8 * math.sin(u * math.pi)
        ix, iy = int(px), int(py)
        rg = int(rad * 3.2) + 2
        x0, y0 = max(0, ix - rg), max(0, iy - rg)
        x1, y1 = min(W, ix + rg + 1), min(H, iy + rg + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        d2 = ((xx - px) ** 2 + (yy - py) ** 2) / max(1.0, rad * rad)
        g = (np.exp(-d2 * 0.35) * 0.45 + np.exp(-d2 * 2.4) * 0.82) * fade
        frame[y0:y1, x0:x1] = np.clip(
            frame[y0:y1, x0:x1] + g[:, :, None] * np.array([1.0, 0.89, 0.38], dtype=np.float32),
            0.0, 1.0,
        )


def apply_cinema_grade(frame: np.ndarray, frame_idx: int, mood: str = "poppy",
                       grain_strength: float = 0.0075) -> np.ndarray:
    """Subtle filmic halation, natural color mood, gentle vignette, and luminance-weighted 35mm grain."""
    f = frame.astype(np.float32)
    # Soft sunlit halation (only peaks > 0.82!)
    hi = np.clip((f - 0.82) * 2.4, 0.0, 1.0)
    if float(hi.max()) > 0.04:
        lo = cv2.resize(hi, (W // 8, H // 8), interpolation=cv2.INTER_AREA)
        bloom = cv2.resize(cv2.GaussianBlur(lo, (0, 0), 3.2), (W, H), interpolation=cv2.INTER_LINEAR)
        f = np.clip(f + bloom * np.array([0.11, 0.09, 0.05], dtype=np.float32), 0.0, 1.0)

    if mood == "morning_hills":
        f = np.clip(f * np.array([1.01, 1.015, 0.99], dtype=np.float32) + np.array([0.005, 0.006, 0.006], dtype=np.float32), 0.0, 1.0)
    elif mood == "poppy_day":
        f = np.clip(f * np.array([1.025, 1.00, 0.975], dtype=np.float32) + np.array([0.006, 0.003, 0.004], dtype=np.float32), 0.0, 1.0)
    elif mood == "golden_hour":
        f = np.clip(f * np.array([1.055, 0.995, 0.925], dtype=np.float32) + np.array([0.012, 0.006, 0.002], dtype=np.float32), 0.0, 1.0)

    f = f * _VIGNETTE_SOFT

    if grain_strength > 0:
        rng = np.random.default_rng(200777 + frame_idx * 7919)
        g_sm = rng.normal(0.0, grain_strength, size=(H // 3, W // 3)).astype(np.float32)
        g = cv2.resize(g_sm, (W, H), interpolation=cv2.INTER_LINEAR)[:, :, None]
        lum = (0.299 * f[:, :, 0] + 0.587 * f[:, :, 1] + 0.114 * f[:, :, 2])[:, :, None]
        weight = np.clip(1.0 - np.abs(lum - 0.50) * 1.4, 0.25, 1.0)
        f = np.clip(f + g * weight, 0.0, 1.0)
    return f


# ---------------------------------------------------------------------------
# Extended Atmospheric Suite for Full 21-Scene V7 Cinema Film
# ---------------------------------------------------------------------------

def draw_seasonal_particles_v7(
    frame: np.ndarray,
    t: float,
    kind: str = "pollen",  # "pollen" | "petals" | "sakura" | "autumn" | "snow" | "fireflies" | "stars" | "mist"
    count: int = 16,
    seed: int = 707,
    wind_vx: float = 30.0,
) -> None:
    """Restrained poetic particles obeying gravity & coherent wind (no visual spam!)."""
    if kind in ("pollen", "petals"):
        draw_subtle_petals_and_pollen(frame, t, kind=kind, count=count, seed=seed, wind_vx=wind_vx)
        return
    rng = np.random.default_rng(seed)
    xs0 = rng.uniform(0.0, W, count)
    ys0 = rng.uniform(0.0, H, count)
    spds = rng.uniform(0.7, 1.35, count)
    phs = rng.uniform(0.0, 6.283, count)
    sizes = rng.uniform(3.2, 7.6, count)

    for i in range(count):
        if kind == "sakura":
            x = (xs0[i] + t * wind_vx * spds[i] + math.sin(t * 1.4 + phs[i]) * 26.0) % (W + 80) - 40
            y = (ys0[i] + t * (19.0 * spds[i]) + math.cos(t * 1.7 + phs[i]) * 14.0) % (H + 80) - 40
            ang = t * 1.5 + phs[i]
            rad = float(sizes[i])
            col = np.array([0.98, 0.78, 0.86], dtype=np.float32)
            alpha = 0.72
            is_petal = True
        elif kind == "autumn":
            x = (xs0[i] + t * wind_vx * 1.15 * spds[i] + math.sin(t * 1.5 + phs[i]) * 38.0) % (W + 80) - 40
            y = (ys0[i] + t * (26.0 * spds[i]) + math.cos(t * 1.2 + phs[i]) * 18.0) % (H + 80) - 40
            ang = t * 1.9 + phs[i]
            rad = float(sizes[i] * 1.35)
            col = np.array([0.86, 0.36 + 0.22 * (i % 3) * 0.5, 0.14], dtype=np.float32)
            alpha = 0.82
            is_petal = True
        elif kind == "snow":
            x = (xs0[i] + t * (wind_vx * 0.35) * spds[i] + math.sin(t * 0.9 + phs[i]) * 20.0) % (W + 40) - 20
            y = (ys0[i] + t * (32.0 * spds[i])) % (H + 40) - 20
            rad = float(sizes[i] * 0.62)
            col = np.array([0.95, 0.97, 1.0], dtype=np.float32)
            alpha = 0.74
            is_petal = False
        elif kind == "fireflies":
            x = (xs0[i] + math.sin(t * 0.65 + phs[i]) * 42.0 + t * 5.0) % W
            y = (H * 0.42 + (ys0[i] % (H * 0.52)) + math.cos(t * 0.9 + phs[i]) * 20.0) % H
            rad = float(sizes[i] * 0.72)
            col = np.array([1.0, 0.88, 0.42], dtype=np.float32)
            alpha = max(0.0, 0.10 + 0.75 * (0.5 + 0.5 * math.sin(t * 2.1 + phs[i])))
            is_petal = False
        elif kind == "stars":
            x = xs0[i]
            y = ys0[i] * 0.54
            rad = float(sizes[i] * 0.40)
            col = np.array([0.94, 0.97, 1.0], dtype=np.float32)
            alpha = 0.24 + 0.68 * (0.5 + 0.5 * math.sin(t * 1.9 + phs[i]))
            is_petal = False
        elif kind == "mist":
            x = (xs0[i] + t * (wind_vx * 0.25) * spds[i]) % (W + 240) - 120
            y = H * 0.68 + (ys0[i] % (H * 0.26))
            rad = float(sizes[i] * 9.0)
            col = np.array([0.92, 0.96, 0.99], dtype=np.float32)
            alpha = 0.08
            is_petal = False
        else:
            continue

        ix, iy = int(x), int(y)
        rg = int(rad * (2.2 if is_petal else 3.0)) + 2
        x0, y0 = max(0, ix - rg), max(0, iy - rg)
        x1, y1 = min(W, ix + rg + 1), min(H, iy + rg + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        if is_petal:
            dx = (xx - x) * math.cos(ang) - (yy - y) * math.sin(ang)
            dy = (xx - x) * math.sin(ang) + (yy - y) * math.cos(ang)
            g = np.clip(1.0 - ((dx / (rad * 1.35)) ** 2 + (dy / (rad * 0.68)) ** 2), 0.0, 1.0) ** 0.75
            a = (g * alpha)[:, :, None]
            frame[y0:y1, x0:x1] = frame[y0:y1, x0:x1] * (1.0 - a) + col * a
        else:
            d2 = ((xx - x) ** 2 + (yy - y) ** 2) / max(1.0, rad * rad)
            if kind == "mist":
                a = (np.exp(-d2 * 0.45) * alpha)[:, :, None]
                frame[y0:y1, x0:x1] = frame[y0:y1, x0:x1] * (1.0 - a) + col * a
            else:
                glow = (np.exp(-d2 * 0.36) * 0.44 + np.exp(-d2 * 2.2) * 0.72) * alpha
                frame[y0:y1, x0:x1] = np.clip(frame[y0:y1, x0:x1] + glow[:, :, None] * col, 0.0, 1.0)


def draw_shooting_star_v7(frame: np.ndarray, t: float, t_start: float, dur: float,
                          p0: tuple[float, float], p1: tuple[float, float]) -> None:
    if t < t_start or t > t_start + dur:
        return
    u = (t - t_start) / max(1e-4, dur)
    env = math.sin(u * math.pi)
    for k in range(16):
        uk = max(0.0, u - k * 0.011)
        tx = p0[0] + (p1[0] - p0[0]) * uk
        ty = p0[1] + (p1[1] - p0[1]) * uk
        fade = env * ((1.0 - k / 16.0) ** 1.9)
        rad = max(1.0, 3.8 * (1.0 - k / 18.0))
        ix, iy = int(tx), int(ty)
        rg = int(rad * 3.0) + 2
        x0, y0 = max(0, ix - rg), max(0, iy - rg)
        x1, y1 = min(W, ix + rg + 1), min(H, iy + rg + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        g = np.exp(-(((xx - tx) ** 2 + (yy - ty) ** 2) / max(1.0, rad * rad)) * 0.45) * fade * 0.78
        frame[y0:y1, x0:x1] = np.clip(frame[y0:y1, x0:x1] + g[:, :, None] * np.array([1.0, 0.97, 0.85], dtype=np.float32), 0.0, 1.0)


def draw_lantern_pool_v7(frame: np.ndarray, lx: float, ly: float, t: float, radius: float = 340.0, strength: float = 0.56) -> None:
    """Warm organic flickering candlelight illumination pooling over the surrounding night scene."""
    flick = 0.94 + 0.06 * math.sin(t * 6.8) * math.cos(t * 3.1)
    r = int(radius)
    x0, y0 = max(0, int(lx - r)), max(0, int(ly - r))
    x1, y1 = min(W, int(lx + r)), min(H, int(ly + r))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    d2 = ((xx - lx) ** 2 + (yy - ly) ** 2) / ((radius * 0.46) ** 2)
    g = (np.exp(-d2 * 0.75) * 0.65 + np.exp(-d2 * 2.8) * 0.45) * strength * flick
    frame[y0:y1, x0:x1] = np.clip(
        frame[y0:y1, x0:x1] + g[:, :, None] * np.array([1.0, 0.82, 0.38], dtype=np.float32),
        0.0, 1.0,
    )


def apply_cinema_grade_v7(frame: np.ndarray, frame_idx: int, mood: str = "poppy_day",
                          grain_strength: float = 0.0070) -> np.ndarray:
    """Extended color-grading moods covering all 21 scenes with natural filmic consistency."""
    f = frame.astype(np.float32)
    hi = np.clip((f - 0.82) * 2.3, 0.0, 1.0)
    if float(hi.max()) > 0.04:
        lo = cv2.resize(hi, (W // 8, H // 8), interpolation=cv2.INTER_AREA)
        bloom = cv2.resize(cv2.GaussianBlur(lo, (0, 0), 3.0), (W, H), interpolation=cv2.INTER_LINEAR)
        f = np.clip(f + bloom * np.array([0.10, 0.09, 0.05], dtype=np.float32), 0.0, 1.0)

    mood_map = {
        "dawn":          ((1.03, 1.00, 0.96), (0.012, 0.008, 0.010)),
        "atelier":       ((1.05, 0.97, 0.89), (0.010, 0.005, 0.002)),
        "morning_hills": ((1.01, 1.015, 0.99), (0.005, 0.006, 0.006)),
        "fountain":      ((0.97, 1.01, 1.01), (0.004, 0.006, 0.008)),
        "poppy_day":     ((1.025, 1.00, 0.975), (0.006, 0.003, 0.004)),
        "waterfall":     ((0.95, 0.99, 1.03), (0.002, 0.006, 0.012)),
        "golden_hour":   ((1.055, 0.995, 0.925), (0.012, 0.006, 0.002)),
        "autumn":        ((1.06, 0.97, 0.88), (0.010, 0.004, 0.0)),
        "winter":        ((0.95, 0.99, 1.045), (0.004, 0.007, 0.014)),
        "night":         ((0.90, 0.94, 1.06), (0.0, 0.005, 0.018)),
    }
    mul, add = mood_map.get(mood, ((1.01, 1.01, 0.99), (0.004, 0.004, 0.004)))
    f = np.clip(f * np.array(mul, dtype=np.float32) + np.array(add, dtype=np.float32), 0.0, 1.0)
    f = f * _VIGNETTE_SOFT

    if grain_strength > 0:
        rng = np.random.default_rng(200777 + frame_idx * 7919)
        g_sm = rng.normal(0.0, grain_strength, size=(H // 3, W // 3)).astype(np.float32)
        g = cv2.resize(g_sm, (W, H), interpolation=cv2.INTER_LINEAR)[:, :, None]
        lum = (0.299 * f[:, :, 0] + 0.587 * f[:, :, 1] + 0.114 * f[:, :, 2])[:, :, None]
        weight = np.clip(1.0 - np.abs(lum - 0.50) * 1.4, 0.25, 1.0)
        f = np.clip(f + g * weight, 0.0, 1.0)
    return f
