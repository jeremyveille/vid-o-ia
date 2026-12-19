"""
render_full_film_2d.py — Complete Modern 2D Anime Multi-Voice 1080p Film Renderer
for L'Abeille Voyageuse (ALL 10 chapters, ~2 min 56 s, 1920x1080, 30fps, 16:9 full screen,
NO subtitle bar, 100% canonical Lili l'abeille).

Features:
  - Renders individual chapters into abeille-voyageuse/chapters_2d/ch_01.mp4 .. ch_10.mp4
  - Reuses the already-validated Chapter 6 Pilot directly (zero rework)
  - Automatic sub-pixel aligned, color-matched local facial grafts (0.000000 background/hat flicker)
    for Lili (lili_fly, lili_pollen, lili_lantern), Purple Butterfly, Laughing Poppies (Ch03),
    and Wise Old Sunflower (Ch05)
  - Per-chapter multi-shot editing (wide establishing -> macro bokeh close-ups -> scenic motion)
  - Per-chapter atmospheric particles (pollen, petals, sunbeams, sunset fireflies, twinkling stars,
    shooting stars, glowing lantern aura)
  - Continuous balanced 48kHz stereo audio mix (multi-voice dialogue + meadow BGM + SFX + chimes)
  - Seamless assembly into L_Abeille_Voyageuse_Film_Complet_2D_Moderne_1080p.mp4
"""
import argparse
import json
import math
import shutil
import subprocess
import time
import wave
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

PROJECT_DIR = Path(r"C:\Users\jerem\vidéo ia\abeille-voyageuse")
BGS_DIR = PROJECT_DIR / "assets" / "bgs"
PILOT_DIR = PROJECT_DIR / "assets" / "pilot_ch06"
ANIME_DIR = PROJECT_DIR / "assets" / "anime_2d"
AUDIO_DIR = PROJECT_DIR / "assets" / "audio"
TIMINGS_PATH = PROJECT_DIR / "scripts" / "timings_multivoice.json"
CHAPTERS_OUT_DIR = PROJECT_DIR / "chapters_2d"
TEMP_DIR = ANIME_DIR / "_render_tmp"
PILOT_CH06_MP4 = PROJECT_DIR / "L_Abeille_Voyageuse_Pilote_Ch06_2D_Moderne_1080p.mp4"
FINAL_FILM_MP4 = PROJECT_DIR / "L_Abeille_Voyageuse_Film_Complet_2D_Moderne_1080p.mp4"

CHAPTERS_OUT_DIR.mkdir(parents=True, exist_ok=True)
TEMP_DIR.mkdir(parents=True, exist_ok=True)

W, H, FPS = 1920, 1080, 30


# ---------------------------------------------------------------------------
# Core image & compositing primitives
# ---------------------------------------------------------------------------

def load_rgb_1080p(path: Path) -> np.ndarray:
    im = Image.open(path).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
    return np.array(im, dtype=np.float32) / 255.0


def load_rgba_f32(path: Path) -> np.ndarray:
    im = Image.open(path).convert("RGBA")
    return np.array(im, dtype=np.float32) / 255.0


def crop_rgba_tight(rgba: np.ndarray, pad: int = 6) -> np.ndarray:
    sh, sw = rgba.shape[:2]
    ys, xs = np.where(rgba[:, :, 3] > 0.04)
    if len(ys) == 0:
        return rgba
    y0, y1 = max(0, int(ys.min()) - pad), min(sh, int(ys.max()) + pad)
    x0, x1 = max(0, int(xs.min()) - pad), min(sw, int(xs.max()) + pad)
    return rgba[y0:y1, x0:x1].copy()


def smoothstep(a: float, b: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - a) / max(1e-6, b - a)))
    return t * t * (3.0 - 2.0 * t)


def align_donor_to_base(base_rgb: np.ndarray, donor_rgb: np.ndarray) -> np.ndarray:
    gb = cv2.cvtColor((np.clip(base_rgb, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    gd = cv2.cvtColor((np.clip(donor_rgb, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    (dx, dy), _ = cv2.phaseCorrelate(gd, gb)
    if abs(dx) < 10.0 and abs(dy) < 10.0:
        h, w = base_rgb.shape[:2]
        M = np.array([[1.0, 0.0, dx], [0.0, 1.0, dy]], dtype=np.float32)
        return cv2.warpAffine(donor_rgb, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
    return donor_rgb


def graft_patch_color_matched(base: np.ndarray, donor: np.ndarray, mask: np.ndarray, soften_sigma: float = 0.45) -> np.ndarray:
    m2d = mask[:, :, 0] if mask.ndim == 3 else mask
    core = (m2d > 0.25).astype(np.uint8)
    ring_outer = cv2.dilate(core, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (41, 41)))
    ring_inner = cv2.dilate(core, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    ring = (ring_outer > 0) & (ring_inner == 0)

    donor_soft = cv2.GaussianBlur(donor, (0, 0), soften_sigma) if soften_sigma > 0 else donor.copy()
    matched = donor_soft.copy()
    if int(ring.sum()) >= 50:
        for ch in range(3):
            b_vals = base[:, :, ch][ring]
            d_vals = donor_soft[:, :, ch][ring]
            b_mean, b_std = float(b_vals.mean()), float(b_vals.std()) + 1e-5
            d_mean, d_std = float(d_vals.mean()), float(d_vals.std()) + 1e-5
            gain = max(0.70, min(1.28, b_std / d_std))
            matched[:, :, ch] = np.clip((donor_soft[:, :, ch] - d_mean) * gain + b_mean, 0.0, 1.0)

    m3 = m2d[:, :, None]
    return base * (1.0 - m3) + matched * m3


def build_actor_expression_triplet(
    name: str,
    hd_talk_path: Path,
    edit_closed_path: Path,
    edit_blink_path: Path | None = None,
    mouth_roi_norm: tuple[float, float, float, float] = (0.42, 0.46, 0.72, 0.64),
    eye_roi_norm: tuple[float, float, float, float] = (0.38, 0.34, 0.78, 0.56),
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Build a 100% pixel-locked RGBA triplet (closed, talk, blink) on top of the 4x-UltraSharp
    canonical actor RGBA, automatically detecting the exact mouth and eye diff regions inside
    the face ROIs so hats, wings, stripes, and outlines have 0.000000 drift!
    """
    talk_rgba = load_rgba_f32(hd_talk_path)
    sh, sw, _ = talk_rgba.shape
    talk_rgb = talk_rgba[:, :, :3]
    alpha = talk_rgba[:, :, 3:4]
    talk_on_white = talk_rgb * alpha + (1.0 - alpha)

    closed_raw = np.array(
        Image.open(edit_closed_path).convert("RGB").resize((sw, sh), Image.Resampling.LANCZOS),
        dtype=np.float32,
    ) / 255.0
    closed_aligned = align_donor_to_base(talk_on_white, closed_raw)

    # Locate mouth component inside mouth_roi_norm where red/dark open mouth changed to closed smile
    mx0, my0, mx1, my1 = int(sw * mouth_roi_norm[0]), int(sh * mouth_roi_norm[1]), int(sw * mouth_roi_norm[2]), int(sh * mouth_roi_norm[3])
    d_rc = np.abs(talk_on_white - closed_aligned).mean(axis=2)
    roi_m = np.zeros((sh, sw), dtype=np.float32)
    roi_m[my0:my1, mx0:mx1] = d_rc[my0:my1, mx0:mx1]
    peak_m = float(roi_m.max())
    m_bin = (roi_m > max(0.08, peak_m * 0.32)).astype(np.uint8)
    m_bin = cv2.morphologyEx(m_bin, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    n_m, lbl_m, st_m, _ = cv2.connectedComponentsWithStats(m_bin)
    mouth_mask = np.zeros((sh, sw), dtype=np.float32)
    if n_m > 1:
        best_i = max(range(1, n_m), key=lambda i: st_m[i][4])
        mouth_mask[lbl_m == best_i] = 1.0
        mouth_mask = cv2.dilate(mouth_mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (33, 33)))
        mouth_mask = cv2.GaussianBlur(mouth_mask, (27, 27), 7.0)
        mouth_mask = np.clip(mouth_mask, 0.0, 1.0)
    else:
        # Safe center ellipse fallback inside mouth ROI
        cv2.ellipse(mouth_mask, ((mx0 + mx1) // 2, (my0 + my1) // 2), ((mx1 - mx0) // 4, (my1 - my0) // 3), 0, 0, 360, 1.0, -1)
        mouth_mask = cv2.GaussianBlur(mouth_mask, (27, 27), 7.0)

    closed_rgb = graft_patch_color_matched(talk_rgb, closed_aligned, mouth_mask, soften_sigma=0.35)

    if edit_blink_path is not None and edit_blink_path.exists():
        blink_raw = np.array(
            Image.open(edit_blink_path).convert("RGB").resize((sw, sh), Image.Resampling.LANCZOS),
            dtype=np.float32,
        ) / 255.0
        blink_aligned = align_donor_to_base(talk_on_white, blink_raw)
        ex0, ey0, ex1, ey1 = int(sw * eye_roi_norm[0]), int(sh * eye_roi_norm[1]), int(sw * eye_roi_norm[2]), int(sh * eye_roi_norm[3])
        d_cb = np.abs(closed_aligned - blink_aligned).mean(axis=2)
        roi_e = np.zeros((sh, sw), dtype=np.float32)
        roi_e[ey0:ey1, ex0:ex1] = d_cb[ey0:ey1, ex0:ex1]
        # Exclude the mouth mask so eyes never bleed into mouth
        roi_e[mouth_mask > 0.3] = 0.0
        peak_e = float(roi_e.max())
        e_bin = (roi_e > max(0.09, peak_e * 0.28)).astype(np.uint8)
        e_bin = cv2.morphologyEx(e_bin, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
        n_e, lbl_e, st_e, _ = cv2.connectedComponentsWithStats(e_bin)
        eye_mask = np.zeros((sh, sw), dtype=np.float32)
        eye_comps = sorted([(int(st_e[i][4]), i) for i in range(1, n_e) if st_e[i][4] > 400], reverse=True)[:2]
        for _, ci in eye_comps:
            eye_mask[lbl_e == ci] = 1.0
        if eye_comps:
            eye_mask = cv2.dilate(eye_mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31)))
            eye_mask = cv2.GaussianBlur(eye_mask, (25, 25), 6.5)
            eye_mask = np.clip(eye_mask, 0.0, 1.0)
            blink_rgb = graft_patch_color_matched(closed_rgb, blink_aligned, eye_mask, soften_sigma=0.35)
        else:
            blink_rgb = closed_rgb.copy()
    else:
        blink_rgb = closed_rgb.copy()

    # Tight identical crop for all 3 RGBA frames
    ys, xs = np.where(alpha[:, :, 0] > 0.04)
    y0, y1 = max(0, int(ys.min()) - 6), min(sh, int(ys.max()) + 6)
    x0, x1 = max(0, int(xs.min()) - 6), min(sw, int(xs.max()) + 6)
    a_c = alpha[y0:y1, x0:x1]
    c_rgba = np.concatenate([closed_rgb[y0:y1, x0:x1], a_c], axis=2)
    t_rgba = np.concatenate([talk_rgb[y0:y1, x0:x1], a_c], axis=2)
    b_rgba = np.concatenate([blink_rgb[y0:y1, x0:x1], a_c], axis=2)

    m_d = float(np.abs(c_rgba[:, :, :3] - t_rgba[:, :, :3]).max())
    e_d = float(np.abs(c_rgba[:, :, :3] - b_rgba[:, :, :3]).max())
    print(f"  [QA Actor {name:16s}] locked RGBA {c_rgba.shape}: mouth_delta={m_d:.3f}, eye_delta={e_d:.3f}", flush=True)
    return c_rgba, t_rgba, b_rgba


def build_bg_lipsync_pair(
    label: str,
    bg_path: Path,
    talk_path: Path,
    roi_norm: tuple[float, float, float, float],
    max_components: int = 3,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Build a 0-flicker background lip-sync pair (closed_bg, talk_bg) by grafting ONLY the
    localized mouth changes inside roi_norm from talk_path onto native 1080p bg_path.
    """
    base = load_rgb_1080p(bg_path)
    talk_raw = load_rgb_1080p(talk_path)
    talk_aligned = align_donor_to_base(base, talk_raw)

    x0, y0, x1, y1 = int(W * roi_norm[0]), int(H * roi_norm[1]), int(W * roi_norm[2]), int(H * roi_norm[3])
    # Local high-pass diff inside ROI so global tone shift doesn't pollute mask
    b_sub = base[y0:y1, x0:x1]
    t_sub = talk_aligned[y0:y1, x0:x1]
    t_match = t_sub.copy()
    for ch in range(3):
        bm, bs = float(b_sub[:, :, ch].mean()), float(b_sub[:, :, ch].std()) + 1e-5
        tm, ts = float(t_sub[:, :, ch].mean()), float(t_sub[:, :, ch].std()) + 1e-5
        t_match[:, :, ch] = np.clip((t_sub[:, :, ch] - tm) * (bs / ts) + bm, 0.0, 1.0)

    d_roi = np.abs(b_sub - t_match).mean(axis=2)
    thresh = max(0.10, float(np.percentile(d_roi, 96.5)))
    m_bin = (d_roi > thresh).astype(np.uint8)
    m_bin = cv2.morphologyEx(m_bin, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    m_bin = cv2.morphologyEx(m_bin, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    n, lbl, st, _ = cv2.connectedComponentsWithStats(m_bin)
    comps = sorted([(int(st[i][4]), i) for i in range(1, n) if st[i][4] > 220], reverse=True)[:max_components]

    mask = np.zeros((H, W), dtype=np.float32)
    for _, ci in comps:
        mask[y0:y1, x0:x1][lbl == ci] = 1.0

    if comps:
        mask = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (29, 29)))
        mask = cv2.GaussianBlur(mask, (25, 25), 7.0)
        mask = np.clip(mask, 0.0, 1.0)
        talk_locked = graft_patch_color_matched(base, talk_aligned, mask, soften_sigma=0.4)
    else:
        talk_locked = base.copy()

    bg_top_diff = float(np.abs(base[:120, :, :] - talk_locked[:120, :, :]).mean()) * 255.0
    m_max = float(np.abs(base - talk_locked).max())
    print(f"  [QA BG {label:16s}] locked ({len(comps)} mouth comps): top_bg_diff={bg_top_diff:.4f}/255, mouth_max={m_max:.3f}", flush=True)
    return base, talk_locked


def make_bokeh_bg(bg: np.ndarray, crop_norm: tuple[float, float, float, float] = (0.0, 0.0, 0.85, 0.85), blur_sigma: float = 10.0, warm_sun: tuple[float, float, float] = (0.18, 0.15, 0.06)) -> np.ndarray:
    x0, y0, x1, y1 = int(W * crop_norm[0]), int(H * crop_norm[1]), int(W * crop_norm[2]), int(H * crop_norm[3])
    crop = bg[y0:y1, x0:x1]
    out = cv2.resize(crop, (W, H), interpolation=cv2.INTER_CUBIC)
    out = cv2.GaussianBlur(out, (0, 0), blur_sigma)
    if any(v > 0 for v in warm_sun):
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        sun = np.exp(-(((xx / W - 0.16) ** 2) / 0.24 + ((yy / H - 0.12) ** 2) / 0.28))[:, :, None]
        out = np.clip(out + sun * np.array(warm_sun, dtype=np.float32), 0.0, 1.0)
    return out


def camera_transform(img: np.ndarray, scale: float, pan_x: float, pan_y: float) -> np.ndarray:
    M = np.array(
        [
            [scale, 0.0, (1.0 - scale) * (W * 0.5) + pan_x],
            [0.0, scale, (1.0 - scale) * (H * 0.5) + pan_y],
        ],
        dtype=np.float32,
    )
    return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)


def composite_sprite(
    canvas: np.ndarray,
    sprite_rgba: np.ndarray,
    cx: float,
    cy: float,
    target_w: float,
    angle_deg: float,
    sx_mult: float = 1.0,
    sy_mult: float = 1.0,
    tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> None:
    sh, sw, _ = sprite_rgba.shape
    scale = target_w / float(sw)
    nw = max(4, int(round(sw * scale * abs(sx_mult))))
    nh = max(4, int(round(sh * scale * sy_mult)))
    resized = cv2.resize(sprite_rgba, (nw, nh), interpolation=cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR)
    if sx_mult < 0:
        resized = resized[:, ::-1, :]

    pad = int(max(nw, nh) * 0.25)
    padded = cv2.copyMakeBorder(resized, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))
    ph, pw, _ = padded.shape
    rot_m = cv2.getRotationMatrix2D((pw * 0.5, ph * 0.5), angle_deg, 1.0)
    rot = cv2.warpAffine(padded, rot_m, (pw, ph), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))

    x0 = int(round(cx - pw * 0.5))
    y0 = int(round(cy - ph * 0.5))
    x1, y1 = x0 + pw, y0 + ph

    cx0, cy0 = max(0, x0), max(0, y0)
    cx1, cy1 = min(W, x1), min(H, y1)
    if cx1 <= cx0 or cy1 <= cy0:
        return

    sx0, sy0 = cx0 - x0, cy0 - y0
    sx1, sy1 = sx0 + (cx1 - cx0), sy0 + (cy1 - cy0)
    patch = rot[sy0:sy1, sx0:sx1]
    rgb = patch[:, :, :3]
    a = patch[:, :, 3:4]
    if tint != (1.0, 1.0, 1.0):
        rgb = np.clip(rgb * np.array(tint, dtype=np.float32), 0.0, 1.0)
    canvas[cy0:cy1, cx0:cx1] = canvas[cy0:cy1, cx0:cx1] * (1.0 - a) + rgb * a


def add_glow_particles(
    canvas: np.ndarray,
    particles: list[tuple[float, float, float, float]],
    color_outer: tuple[float, float, float] = (1.0, 0.86, 0.28),
    color_core: tuple[float, float, float] = (1.0, 0.97, 0.80),
) -> None:
    if not particles:
        return
    glow = np.zeros((H, W, 3), dtype=np.float32)
    co = color_outer
    cc = color_core
    for px, py, rad, alpha in particles:
        if alpha <= 0.01 or px < -50 or px > W + 50 or py < -50 or py > H + 50:
            continue
        ix, iy = int(round(px)), int(round(py))
        r_outer = max(2, int(round(rad * 2.5)))
        r_core = max(1, int(round(rad * 0.85)))
        cv2.circle(glow, (ix, iy), r_outer, (co[0] * alpha * 0.45, co[1] * alpha * 0.45, co[2] * alpha * 0.45), -1, lineType=cv2.LINE_AA)
        cv2.circle(glow, (ix, iy), r_core, (cc[0] * alpha, cc[1] * alpha, cc[2] * alpha), -1, lineType=cv2.LINE_AA)
    glow = cv2.GaussianBlur(glow, (0, 0), 4.2)
    canvas[:] = np.clip(canvas + glow * (1.0 - canvas * 0.35), 0.0, 1.0)


def add_floating_petals(canvas: np.ndarray, petals: list[tuple[float, float, float, float, float]], color_rgb: tuple[float, float, float]) -> None:
    """Draw soft hand-drawn floating petals: (x, y, rx, ry, angle_deg)."""
    if not petals:
        return
    layer = canvas.copy()
    for px, py, rx, ry, ang in petals:
        if px < -40 or px > W + 40 or py < -40 or py > H + 40:
            continue
        cv2.ellipse(layer, (int(round(px)), int(round(py))), (max(2, int(rx)), max(2, int(ry))), ang, 0, 360, color_rgb, -1, lineType=cv2.LINE_AA)
    canvas[:] = canvas * 0.22 + layer * 0.78


def add_radial_aura(canvas: np.ndarray, cx: float, cy: float, radius: float, color_rgb: tuple[float, float, float], strength: float) -> None:
    """Warm lantern / sunbeam soft additive glow aura."""
    small_w, small_h = W // 4, H // 4
    yy, xx = np.mgrid[0:small_h, 0:small_w].astype(np.float32)
    dx = (xx - cx * 0.25) / max(1.0, radius * 0.25)
    dy = (yy - cy * 0.25) / max(1.0, radius * 0.25)
    g = np.exp(-(dx * dx + dy * dy)) * strength
    aura_s = g[:, :, None] * np.array(color_rgb, dtype=np.float32)
    aura = cv2.resize(aura_s, (W, H), interpolation=cv2.INTER_LINEAR)
    canvas[:] = np.clip(canvas + aura * (1.0 - canvas * 0.35), 0.0, 1.0)


def apply_modern_anime_finish(frame: np.ndarray, bloom_strength: float = 0.21, night_mode: bool = False) -> np.ndarray:
    lum = frame[:, :, 0] * 0.2126 + frame[:, :, 1] * 0.7152 + frame[:, :, 2] * 0.0722
    hi_mask = np.clip((lum - 0.72) / 0.28, 0.0, 1.0)[:, :, None]
    hi = frame * hi_mask
    small = cv2.resize(hi, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    bloom_s = cv2.GaussianBlur(small, (0, 0), 7.0)
    bloom = cv2.resize(bloom_s, (W, H), interpolation=cv2.INTER_LINEAR)
    tint = np.array([0.92, 0.96, 1.08], dtype=np.float32) if night_mode else np.array([1.05, 0.98, 0.82], dtype=np.float32)
    out = 1.0 - (1.0 - frame) * (1.0 - np.clip(bloom * tint * bloom_strength, 0.0, 1.0))
    return np.clip(out, 0.0, 1.0)


def get_speaker_envelope(segments: list[dict], speaker: str, t: float) -> float:
    for seg in segments:
        if seg["speaker"] == speaker and seg["start"] <= t <= seg["end"]:
            env = seg["lipsync_30fps"]
            idx = int(round((t - seg["start"]) * FPS))
            idx = (idx // 2) * 2  # 15fps "on twos" hand-drawn snap
            idx = max(0, min(len(env) - 1, idx))
            return float(env[idx])
    return 0.0


def pick_expression(closed: np.ndarray, talk: np.ndarray, blink: np.ndarray, mouth: float, in_blink: bool) -> np.ndarray:
    if in_blink:
        return blink
    if mouth < 0.14:
        return closed
    if mouth < 0.34:
        return closed * 0.48 + talk * 0.52
    return talk


def synthesize_chime(path: Path, variant: str = "magic", dur: float = 2.4, sr: int = 48000) -> None:
    if path.exists() and path.stat().st_size > 10_000:
        return
    n = int(sr * dur)
    buf = np.zeros(n, dtype=np.float32)
    if variant == "night":
        notes = [(0.00, 783.99, 0.18), (0.18, 987.77, 0.17), (0.36, 1174.66, 0.18), (0.55, 1567.98, 0.20), (0.80, 1975.53, 0.14)]
    else:
        notes = [(0.00, 1046.50, 0.20), (0.11, 1318.51, 0.18), (0.22, 1567.98, 0.20), (0.35, 1975.53, 0.16), (0.48, 2093.00, 0.20)]
    t_arr = np.arange(n, dtype=np.float32) / sr
    for t0, freq, amp in notes:
        mask = t_arr >= t0
        dt = t_arr[mask] - t0
        env = np.exp(-dt * 2.6) * np.minimum(1.0, dt / 0.015)
        tone = np.sin(2 * np.pi * freq * dt) + 0.28 * np.sin(2 * np.pi * freq * 2.0 * dt) * np.exp(-dt * 4.5)
        buf[mask] += amp * env * tone
    pcm = (np.clip(buf * 0.50, -0.95, 0.95) * 32767.0).astype(np.int16)
    stereo = np.column_stack([pcm, pcm]).ravel()
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())


def build_chapter_audio(ch: dict, bgm_offset: float, ch_idx: int) -> Path:
    dur = float(ch["scene_duration"])
    vo_wav = PROJECT_DIR / ch["vo_wav"]
    bgm_mp3 = AUDIO_DIR / "bgm_meadow.mp3"
    buzz_mp3 = AUDIO_DIR / "sfx_buzz.mp3"
    breeze_mp3 = AUDIO_DIR / "sfx_breeze.mp3"
    chime_wav = TEMP_DIR / ("chime_night.wav" if ch_idx == 9 else "chime_magic.wav")
    synthesize_chime(chime_wav, variant="night" if ch_idx == 9 else "magic")

    out_wav = TEMP_DIR / f"ch_{ch_idx:02d}_mixed.wav"
    bgm_vol = 0.115 if ch_idx == 9 else 0.135
    buzz_delay = 900 if ch_idx in (1, 2, 3, 10) else 600
    buzz_vol = 0.12 if ch_idx == 9 else 0.20
    breeze_vol = 0.18 if ch_idx in (3, 7, 8, 9, 10) else 0.10
    chime_delay = int(max(400, (dur * 0.45) * 1000))
    chime_vol = 0.18 if ch_idx in (3, 5, 8, 9, 10) else 0.10

    # Loop BGM safely if bgm_offset approaches end of track (~160s)
    safe_ofs = bgm_offset % 130.0
    fc = (
        f"[0:a]aresample=48000,volume=1.08[vo];"
        f"[1:a]aresample=48000,atrim=start={safe_ofs:.2f}:duration={dur + 0.5:.3f},asetpts=PTS-STARTPTS,"
        f"afade=t=in:st=0:d=0.6,afade=t=out:st={max(0.1, dur - 0.8):.3f}:d=0.8,volume={bgm_vol}[bgm];"
        f"[2:a]aresample=48000,adelay={buzz_delay}|{buzz_delay},volume={buzz_vol}[buzz];"
        f"[3:a]aresample=48000,adelay=300|300,volume={breeze_vol}[breeze];"
        f"[4:a]aresample=48000,adelay={chime_delay}|{chime_delay},volume={chime_vol}[chime];"
        f"[vo][bgm][buzz][breeze][chime]amix=inputs=5:duration=first:dropout_transition=2:normalize=0,"
        f"alimiter=limit=0.95[aout]"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(vo_wav),
            "-i", str(bgm_mp3),
            "-i", str(buzz_mp3),
            "-i", str(breeze_mp3),
            "-i", str(chime_wav),
            "-filter_complex", fc,
            "-map", "[aout]",
            "-ar", "48000", "-ac", "2",
            str(out_wav),
        ],
        check=True,
    )
    return out_wav


# ---------------------------------------------------------------------------
# Per-chapter multi-shot 2D Modern Anime directors (Ch 01..10)
# ---------------------------------------------------------------------------

class AssetBank:
    def __init__(self) -> None:
        print("Loading canonical HD actors & locked lip-sync expressions...", flush=True)
        self.lili_fly = build_actor_expression_triplet(
            "lili_fly",
            ANIME_DIR / "lili_fly_hd_talk.png",
            ANIME_DIR / "lili_fly_edit_closed.png",
            ANIME_DIR / "lili_fly_edit_blink.png",
            mouth_roi_norm=(0.45, 0.46, 0.72, 0.65),
            eye_roi_norm=(0.40, 0.34, 0.76, 0.56),
        )
        self.lili_lantern = build_actor_expression_triplet(
            "lili_lantern",
            ANIME_DIR / "lili_lantern_hd_talk.png",
            ANIME_DIR / "lili_lantern_edit_closed.png",
            ANIME_DIR / "lili_lantern_edit_blink.png",
            mouth_roi_norm=(0.45, 0.46, 0.72, 0.65),
            eye_roi_norm=(0.40, 0.34, 0.76, 0.56),
        )
        self.lili_pollen = build_actor_expression_triplet(
            "lili_pollen",
            PILOT_DIR / "lili_pollen_hd_talk.png",
            PILOT_DIR / "lili_pollen_edit_closed.png",
            PILOT_DIR / "lili_pollen_edit_blink.png",
            mouth_roi_norm=(0.45, 0.46, 0.72, 0.65),
            eye_roi_norm=(0.40, 0.34, 0.76, 0.56),
        )
        self.butterfly_purple = build_actor_expression_triplet(
            "butterfly_purple",
            ANIME_DIR / "butterfly_purple_hd_talk.png",
            ANIME_DIR / "butterfly_purple_edit_closed.png",
            None,
            mouth_roi_norm=(0.44, 0.45, 0.74, 0.66),
        )
        self.bee_friend = crop_rgba_tight(load_rgba_f32(ANIME_DIR / "bee_friend_hd.png"))
        self.butterfly_orange = crop_rgba_tight(load_rgba_f32(ANIME_DIR / "butterfly_orange_hd.png"))


def render_chapter(ch: dict, bank: AssetBank, out_mp4: Path, bgm_offset: float) -> None:
    ch_idx = int(ch["index"])
    if ch_idx == 6 and PILOT_CH06_MP4.exists():
        shutil.copy2(PILOT_CH06_MP4, out_mp4)
        print(f"[Ch 06] Reused validated Chapter 6 Pilot -> {out_mp4.name} ({out_mp4.stat().st_size/1e6:.2f} MB)", flush=True)
        return

    t0 = time.time()
    dur = float(ch["scene_duration"])
    total_frames = int(round(dur * FPS))
    segs = ch["segments"]
    rng = np.random.default_rng(1000 + ch_idx * 77)

    # Load chapter-specific backgrounds & bokeh
    bg = load_rgb_1080p(BGS_DIR / f"bg_{ch_idx:02d}.jpg")
    bg_talk = None
    if ch_idx == 3:
        bg, bg_talk = build_bg_lipsync_pair("Ch03_Poppies", BGS_DIR / "bg_03.jpg", ANIME_DIR / "bg_03_poppies_talk.png", roi_norm=(0.14, 0.46, 0.65, 0.90), max_components=4)
    elif ch_idx == 5:
        bg, bg_talk = build_bg_lipsync_pair("Ch05_Tournesol", BGS_DIR / "bg_05.jpg", ANIME_DIR / "bg_05_tournesol_talk.png", roi_norm=(0.66, 0.24, 0.94, 0.56), max_components=2)

    night_mode = ch_idx == 9
    bokeh = make_bokeh_bg(
        bg,
        crop_norm=(0.05, 0.0, 0.90, 0.85) if ch_idx != 5 else (0.10, 0.05, 0.95, 0.90),
        blur_sigma=10.5,
        warm_sun=(0.04, 0.05, 0.10) if night_mode else (0.18, 0.14, 0.05),
    )

    # Deterministic atmospheric particle banks
    motes = [(rng.uniform(80, 1840), rng.uniform(60, 1020), rng.uniform(12, 46), rng.uniform(3.0, 8.5), rng.uniform(0, 6.28)) for _ in range(44)]
    petals_seed = [(rng.uniform(-100, 1980), rng.uniform(-80, 960), rng.uniform(75, 160), rng.uniform(25, 65), rng.uniform(6, 13), rng.uniform(0, 360)) for _ in range(28)]
    stars = [(rng.uniform(40, 1880), rng.uniform(20, 560), rng.uniform(2.0, 5.0), rng.uniform(0, 6.28)) for _ in range(60)]

    mixed_audio = build_chapter_audio(ch, bgm_offset, ch_idx)
    cmd = [
        "ffmpeg", "-y", "-v", "warning",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(mixed_audio),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    lf_c, lf_t, lf_b = bank.lili_fly
    ll_c, ll_t, ll_b = bank.lili_lantern
    lp_c, lp_t, lp_b = bank.lili_pollen
    bp_c, bp_t, bp_b = bank.butterfly_purple
    bee_f = bank.bee_friend
    bf_o = bank.butterfly_orange

    print(f"[Ch {ch_idx:02d}] Rendering {ch['title']} ({dur:.2f}s, {total_frames} frames)...", flush=True)

    for f in range(total_frames):
        t = f / float(FPS)
        u_all = t / max(0.001, dur)
        buzz = 1.0 + 0.015 * math.sin(t * 28.0)

        # ----- CHAPTER 01: L'abeille voyageuse (19.41s) -----
        if ch_idx == 1:
            if t < 6.20:
                u = t / 6.20
                frame = camera_transform(bg, 1.00 + 0.07 * smoothstep(0, 1, u), -24 * smoothstep(0, 1, u), -8 * smoothstep(0, 1, u))
                # Friend bees buzzing near beehives (right)
                composite_sprite(frame, bee_f, 1280 + 42 * math.sin(t * 1.9), 345 + 18 * math.cos(t * 3.1), 130, -6 + 5 * math.sin(t * 2.4), sx_mult=-buzz, sy_mult=2 - buzz)
                composite_sprite(frame, bee_f, 1495 + 32 * math.cos(t * 2.3), 405 + 15 * math.sin(t * 2.8), 108, 4 + 4 * math.cos(t * 2.0), sx_mult=buzz, sy_mult=2 - buzz)
                # Orange butterfly fluttering left foreground
                bf_flap = 1.0 + 0.14 * math.sin(t * 14.0)
                composite_sprite(frame, bf_o, 250 + 210 * u, 680 - 45 * math.sin(u * math.pi * 2), 185, -8 + 8 * math.sin(t * 3.2), sx_mult=bf_flap, sy_mult=1.0)
                # Canonical Lili swooping in from left to center-left
                fu = smoothstep(0.04, 0.92, u)
                lx = -180 + (780 + 180) * fu
                ly = 270 + 145 * smoothstep(0, 0.7, u) - 45 * math.sin(u * math.pi) + 15 * math.sin(t * 4.8)
                sp = lf_b if (4.4 <= t <= 4.56) else lf_c
                composite_sprite(frame, sp, lx, ly, 360 + 125 * fu, -8 * math.cos(u * math.pi) + 3 * math.sin(t * 4.0), sx_mult=buzz, sy_mult=2 - buzz)
            elif t < 13.00:
                lt, lu = t - 6.20, (t - 6.20) / 6.80
                frame = camera_transform(bokeh, 1.02 + 0.06 * smoothstep(0, 1, lu), -20 * lu, math.sin(lt * 1.6) * 5)
                in_b = (1.8 <= lt <= 1.96) or (4.7 <= lt <= 4.86)
                sp = lf_b if in_b else (lf_t if (3.1 <= lt <= 4.0) else lf_c)
                cx = 920 + math.cos(lt * 2.1) * 18
                cy = 545 + math.sin(lt * 3.8) * 18
                composite_sprite(frame, sp, cx, cy, 760 + 45 * smoothstep(0, 1, lu), math.sin(lt * 2.6) * 4.0, sx_mult=buzz, sy_mult=2 - buzz)
            else:
                lt, lu = t - 13.00, (t - 13.00) / max(0.001, dur - 13.00)
                frame = camera_transform(bg, 1.07 - 0.06 * smoothstep(0, 1, lu), 18 * smoothstep(0, 1, lu), -10 * (1 - lu))
                composite_sprite(frame, bee_f, 1340 + 38 * math.sin(t * 2.1), 355 + 16 * math.cos(t * 3.0), 120, 4 * math.sin(t * 2.5), sx_mult=-buzz, sy_mult=2 - buzz)
                lx = 340 + 1150 * smoothstep(0, 1, lu)
                ly = 490 - 190 * math.sin(lu * math.pi) + 22 * math.sin(t * 4.6)
                sp = lf_b if (2.5 <= lt <= 2.66) else lf_c
                composite_sprite(frame, sp, lx, ly, 450 - 70 * lu, -10 * math.cos(lu * math.pi), sx_mult=buzz, sy_mult=2 - buzz)
            add_glow_particles(frame, [(x0 + 26 * math.sin(t * 1.4 + ph), (y0 - t * vy) % H, r, (0.45 + 0.45 * math.sin(t * 6 + ph)) * 0.7) for x0, y0, vy, r, ph in motes[:30]])

        # ----- CHAPTER 02: Le grand départ (16.15s) -----
        elif ch_idx == 2:
            if t < 7.65:
                u = t / 7.65
                frame = camera_transform(bg, 1.02 + 0.06 * smoothstep(0, 1, u), -22 * smoothstep(0, 1, u), 0)
                bf_flap = 1.0 + 0.14 * math.sin(t * 14.0)
                composite_sprite(frame, bf_o, 1460 - 150 * u, 640 + 25 * math.sin(t * 3.5), 175, 6 * math.sin(t * 3.0), sx_mult=-bf_flap, sy_mult=1.0)
                fu = smoothstep(0.05, 0.90, u)
                lx = 500 + 390 * fu
                ly = 560 - 105 * fu + 16 * math.sin(t * 4.8)
                sp = lf_b if (3.8 <= t <= 3.96) else lf_c
                composite_sprite(frame, sp, lx, ly, 310 + 185 * fu, -6 + 4 * math.sin(t * 4.0), sx_mult=buzz, sy_mult=2 - buzz)
                add_floating_petals(frame, [((x0 + t * vx) % (W + 80) - 40, (y0 + t * vy) % (H + 60) - 30, sz, sz * 0.55, ang + t * 40) for x0, y0, vx, vy, sz, ang in petals_seed[:16]], (1.0, 0.85, 0.88))
            elif t < 10.15:
                lt, lu = t - 7.65, (t - 7.65) / 2.50
                mouth = get_speaker_envelope(segs, "lili", t)
                frame = camera_transform(bokeh, 1.03 + 0.06 * smoothstep(0, 1, lu), -15 * lu, 0)
                sp = pick_expression(lf_c, lf_t, lf_b, mouth, in_blink=(0.95 <= lt <= 1.08))
                cx = 920 + math.cos(lt * 2.8) * 14
                cy = 545 + math.sin(lt * 4.4) * 15 - mouth * 9.0
                composite_sprite(frame, sp, cx, cy, 800 + 45 * lu, math.sin(lt * 3.2) * 3.0 + mouth * 2.8, sx_mult=buzz, sy_mult=2 - buzz)
                add_glow_particles(frame, [(x0 + 30 * math.sin(t * 2 + ph), (y0 - t * vy) % H, r, (0.5 + 0.4 * math.sin(t * 8 + ph)) * 0.8) for x0, y0, vy, r, ph in motes[:26]])
            else:
                lt, lu = t - 10.15, (t - 10.15) / max(0.001, dur - 10.15)
                frame = camera_transform(bg, 1.00 + 0.08 * smoothstep(0, 1, lu), -42 * smoothstep(0, 1, lu), 18 * smoothstep(0, 1, lu))
                fu = smoothstep(0.0, 0.96, lu)
                lx = 360 + 1680 * fu
                ly = 620 - 380 * fu - 80 * math.sin(fu * math.pi) + 12 * math.sin(t * 5.2)
                lw = 460 - 210 * fu
                composite_sprite(frame, lf_c, lx, ly, lw, -14 + 4 * math.sin(t * 4.5), sx_mult=buzz, sy_mult=2 - buzz)
                trail = []
                for k in range(1, 16):
                    tk = max(0.0, lu - k * 0.028)
                    ftk = smoothstep(0.0, 0.96, tk)
                    tx = 360 + 1680 * ftk - k * 8
                    ty = 620 - 380 * ftk - 80 * math.sin(ftk * math.pi) + 30 + k * 4
                    trail.append((tx, ty, 3.0 + (1 - k / 16) * 5.0, (1 - k / 16) * 0.85))
                add_glow_particles(frame, trail)

        # ----- CHAPTER 03: La mer de coquelicots (23.54s) -----
        elif ch_idx == 3:
            if t < 10.08:
                u = t / 10.08
                frame = camera_transform(bg, 1.00 + 0.075 * smoothstep(0, 1, u), -26 * smoothstep(0, 1, u), -8 * u)
                bf_flap = 1.0 + 0.14 * math.sin(t * 14.0)
                composite_sprite(frame, bf_o, 1520 - 320 * u, 410 + 40 * math.sin(t * 3.0), 170, 8 * math.sin(t * 2.5), sx_mult=-bf_flap, sy_mult=1.0)
                fu = smoothstep(0.03, 0.94, u)
                lx = -180 + (1120 + 180) * fu
                ly = 230 + 190 * smoothstep(0, 0.75, u) - 65 * math.sin(u * math.pi * 1.5) + 15 * math.sin(t * 4.8)
                sp = lf_b if (5.2 <= t <= 5.36) else lf_c
                composite_sprite(frame, sp, lx, ly, 330 + 145 * fu, -9 * math.cos(u * math.pi) + 3 * math.sin(t * 4.2), sx_mult=buzz, sy_mult=2 - buzz)
                add_floating_petals(frame, [((x0 + t * vx) % (W + 80) - 40, (y0 + t * vy) % (H + 60) - 30, sz, sz * 0.5, ang + t * 55) for x0, y0, vx, vy, sz, ang in petals_seed[:20]], (0.92, 0.18, 0.16))
            elif t < 13.30:
                lt, lu = t - 10.08, (t - 10.08) / 3.22
                mouth = get_speaker_envelope(segs, "lili", t)
                frame = camera_transform(bokeh, 1.02 + 0.06 * lu, -16 * lu, 0)
                sp = pick_expression(lf_c, lf_t, lf_b, mouth, in_blink=(1.35 <= lt <= 1.49))
                cx = 900 + math.cos(lt * 2.5) * 14
                cy = 545 + math.sin(lt * 4.2) * 16 - mouth * 8.0
                composite_sprite(frame, sp, cx, cy, 800 + 40 * lu, math.sin(lt * 3.0) * 3.2 + mouth * 2.5, sx_mult=buzz, sy_mult=2 - buzz)
                add_glow_particles(frame, [(x0 + 25 * math.sin(t * 2 + ph), (y0 - t * vy) % H, r, (0.55 + 0.4 * math.sin(t * 8 + ph)) * 0.8) for x0, y0, vy, r, ph in motes[:26]])
            elif t < 16.85:
                lt, lu = t - 13.30, (t - 13.30) / 3.55
                mouth = get_speaker_envelope(segs, "fleurs", t)
                base_p = bg if mouth < 0.14 else (bg * 0.48 + bg_talk * 0.52 if mouth < 0.34 else bg_talk)
                # Macro zoom onto the foreground laughing red poppies (center-left)
                sway_x = math.sin(lt * 4.5) * (4.0 + mouth * 4.5)
                sway_y = math.sin(lt * 6.0) * (3.0 + mouth * 5.0)
                frame = camera_transform(base_p, 1.32 + 0.05 * lu, 195 + sway_x, -165 + sway_y)
                add_glow_particles(frame, [(x0 + 30 * math.sin(t * 2 + ph), (y0 - t * vy) % H, r, (0.5 + 0.4 * math.sin(t * 8 + ph)) * 0.75) for x0, y0, vy, r, ph in motes[:28]])
            else:
                lt, lu = t - 16.85, (t - 16.85) / max(0.001, dur - 16.85)
                frame = camera_transform(bg, 1.06 - 0.05 * smoothstep(0, 1, lu), -20 * (1 - lu), 0)
                # Lili foraging across the poppy sea leaving a shimmering golden pollen shower!
                lx = 320 + 1220 * smoothstep(0, 1, lu)
                ly = 430 + 115 * math.sin(lu * math.pi * 2.4) + 14 * math.sin(t * 5.0)
                sp = lp_b if (3.2 <= lt <= 3.36) else lp_c
                composite_sprite(frame, sp, lx, ly, 430, -8 * math.cos(lu * math.pi * 2.4), sx_mult=buzz, sy_mult=2 - buzz)
                shower = []
                for k in range(1, 34):
                    tk = max(0.0, lu - k * 0.015)
                    tx = 320 + 1220 * smoothstep(0, 1, tk) + math.sin(t * 5 + k) * 28
                    ty = 430 + 115 * math.sin(tk * math.pi * 2.4) + 70 + k * 14
                    shower.append((tx, ty, 3.2 + (1 - k / 34) * 5.5, max(0.0, (1 - k / 34) * 0.92)))
                add_glow_particles(frame, shower)

        # ----- CHAPTER 04: De nouvelles amies (13.70s) -----
        elif ch_idx == 4:
            if t < 6.80:
                u = t / 6.80
                # Zoom onto laughing multicolored tulips (left)
                frame = camera_transform(bg, 1.18 + 0.04 * smoothstep(0, 1, u), 155 - 35 * u, -65)
                bf_flap = 1.0 + 0.14 * math.sin(t * 14.0)
                composite_sprite(frame, bf_o, 1380 - 220 * u, 280 + 35 * math.sin(t * 3.1), 165, 6 * math.sin(t * 2.6), sx_mult=-bf_flap, sy_mult=1.0)
                lx = 980 - 140 * smoothstep(0, 1, u)
                ly = 370 + 25 * math.sin(t * 4.2)
                sp = lf_b if (2.9 <= t <= 3.06) else lf_c
                composite_sprite(frame, sp, lx, ly, 450, 5 + 4 * math.sin(t * 3.5), sx_mult=-buzz, sy_mult=2 - buzz)
            else:
                lt, lu = t - 6.80, (t - 6.80) / max(0.001, dur - 6.80)
                # Glide smoothly toward shy white daisies (right)
                frame = camera_transform(bg, 1.16 - 0.12 * smoothstep(0, 1, lu), -140 * smoothstep(0, 1, lu), -55 * (1 - 0.5 * lu))
                lx = 520 + 510 * smoothstep(0, 1, lu)
                ly = 395 - 55 * math.sin(lu * math.pi) + 18 * math.sin(t * 4.6)
                sp = lf_b if (3.1 <= lt <= 3.26) else lf_c
                composite_sprite(frame, sp, lx, ly, 455, -6 + 4 * math.sin(t * 3.8), sx_mult=buzz, sy_mult=2 - buzz)
            add_glow_particles(frame, [(x0 + 25 * math.sin(t * 1.8 + ph), (y0 - t * vy) % H, r, (0.45 + 0.45 * math.sin(t * 6 + ph)) * 0.72) for x0, y0, vy, r, ph in motes[:28]])

        # ----- CHAPTER 05: Les secrets du soleil (18.82s) -----
        elif ch_idx == 5:
            if t < 7.85:
                u = t / 7.85
                frame = camera_transform(bg, 1.00 + 0.06 * smoothstep(0, 1, u), -22 * u, 0)
                fu = smoothstep(0.04, 0.92, u)
                lx = -160 + (780 + 160) * fu
                ly = 490 - 110 * smoothstep(0.25, 0.95, u) + 18 * math.sin(t * 4.8)
                sp = lf_b if (4.5 <= t <= 4.66) else lf_c
                composite_sprite(frame, sp, lx, ly, 360 + 115 * fu, -7 * math.cos(u * math.pi), sx_mult=buzz, sy_mult=2 - buzz)
            elif t < 11.15:
                lt, lu = t - 7.85, (t - 7.85) / 3.30
                mouth = get_speaker_envelope(segs, "tournesol", t)
                base_s = bg if mouth < 0.14 else (bg * 0.48 + bg_talk * 0.52 if mouth < 0.34 else bg_talk)
                frame = camera_transform(base_s, 1.24 + 0.05 * lu, -210, 65)
                add_radial_aura(frame, 1520, 380, 520, (1.0, 0.88, 0.45), 0.18 + 0.06 * mouth)
                sp = lf_b if (1.6 <= lt <= 1.75) else lf_c
                composite_sprite(frame, sp, 520 + 10 * math.cos(lt * 2.2), 545 + 15 * math.sin(lt * 4.0), 500, -4 + 3 * math.sin(lt * 3.0), sx_mult=buzz, sy_mult=2 - buzz)
            elif t < 12.60:
                lt, lu = t - 11.15, (t - 11.15) / 1.45
                frame = camera_transform(bg, 1.05, -18, 0)
                composite_sprite(frame, lf_c, 790 + 8 * math.cos(lt * 2.5), 415 + 12 * math.sin(lt * 4.2), 455, 2 * math.sin(lt * 3.2), sx_mult=buzz, sy_mult=2 - buzz)
            else:
                lt, lu = t - 12.60, (t - 12.60) / max(0.001, dur - 12.60)
                mouth = get_speaker_envelope(segs, "tournesol", t)
                base_s = bg if mouth < 0.14 else (bg * 0.48 + bg_talk * 0.52 if mouth < 0.34 else bg_talk)
                frame = camera_transform(base_s, 1.26 - 0.06 * smoothstep(0, 1, lu), -205 * (1 - 0.15 * lu), 60)
                add_radial_aura(frame, 1520, 380, 580, (1.0, 0.90, 0.48), 0.22 + 0.08 * smoothstep(0, 1, lu))
                sp = lf_b if (2.5 <= lt <= 2.66) else lf_c
                composite_sprite(frame, sp, 515 + 12 * math.cos(lt * 2.2), 540 + 16 * math.sin(lt * 4.0), 505, -4 + 3 * math.sin(lt * 3.0), sx_mult=buzz, sy_mult=2 - buzz)
            add_glow_particles(frame, [(x0 + 25 * math.sin(t * 1.6 + ph), (y0 - t * vy) % H, r, (0.5 + 0.4 * math.sin(t * 6 + ph)) * 0.8) for x0, y0, vy, r, ph in motes[:32]])

        # ----- CHAPTER 07: Le papillon perdu (18.35s) -----
        elif ch_idx == 7:
            bf_flap = 1.0 + 0.13 * math.sin(t * 13.0)
            if t < 4.50:
                u = t / 4.50
                frame = camera_transform(bg, 1.00 + 0.06 * smoothstep(0, 1, u), -22 * u, 0)
                fu = smoothstep(0.02, 0.96, u)
                lx = 120 + 720 * fu
                ly = 380 - 40 * math.sin(u * math.pi) + 15 * math.sin(t * 4.8)
                px = lx - 280
                py = ly + 45 + 20 * math.sin(t * 4.0 + 1.1)
                composite_sprite(frame, bp_c, px, py, 275, -5 + 6 * math.sin(t * 3.4), sx_mult=bf_flap, sy_mult=1.0, tint=(1.03, 0.98, 0.94))
                composite_sprite(frame, lf_c, lx, ly, 415, -6 + 3 * math.sin(t * 4.2), sx_mult=buzz, sy_mult=2 - buzz, tint=(1.04, 0.98, 0.92))
            elif t < 6.12:
                lt, lu = t - 4.50, (t - 4.50) / 1.62
                mouth = get_speaker_envelope(segs, "lili", t)
                frame = camera_transform(bokeh, 1.03 + 0.05 * lu, -14 * lu, 0)
                sp = pick_expression(lf_c, lf_t, lf_b, mouth, in_blink=False)
                composite_sprite(frame, sp, 920 + 12 * math.cos(lt * 2.8), 545 + 14 * math.sin(lt * 4.4) - mouth * 8, 790 + 35 * lu, math.sin(lt * 3.0) * 3 + mouth * 2.5, sx_mult=buzz, sy_mult=2 - buzz, tint=(1.04, 0.97, 0.90))
            elif t < 8.10:
                lt, lu = t - 6.12, (t - 6.12) / 1.98
                mouth = get_speaker_envelope(segs, "papillon", t)
                frame = camera_transform(bokeh, 1.05 - 0.04 * lu, 14 * lu, 0)
                sp = pick_expression(bp_c, bp_t, bp_b, mouth, in_blink=False)
                composite_sprite(frame, sp, 960 + 12 * math.sin(lt * 2.6), 540 + 16 * math.sin(lt * 4.0) - mouth * 7, 680 + 35 * lu, math.sin(lt * 3.2) * 4, sx_mult=bf_flap, sy_mult=1.0, tint=(1.04, 0.98, 0.94))
            else:
                lt, lu = t - 8.10, (t - 8.10) / max(0.001, dur - 8.10)
                frame = camera_transform(bg, 1.00 + 0.07 * smoothstep(0, 1, lu), -28 * lu, -12 * lu)
                # Purple butterfly flutters happily away into the golden sunset meadow
                if lu < 0.55:
                    bu = lu / 0.55
                    composite_sprite(frame, bp_c, 640 - 780 * bu, 440 - 160 * bu + 25 * math.sin(t * 4.5), 255 * (1 - 0.35 * bu), -10, sx_mult=-bf_flap, sy_mult=1.0)
                # Lili glides peacefully down beside the golden honey drop on the pink petal (bottom-right)
                fu = smoothstep(0.0, 0.70, lu)
                lx = 620 + 490 * fu
                ly = 420 + 195 * fu + 12 * math.sin(t * 3.6)
                sp = lf_b if (4.2 <= lt <= 4.45 or 7.6 <= lt <= 7.82) else lf_c
                composite_sprite(frame, sp, lx, ly, 435, 4 + 3 * math.sin(t * 2.8), sx_mult=buzz, sy_mult=2 - buzz, tint=(1.06, 0.96, 0.86))
                add_radial_aura(frame, 1345, 765, 220, (1.0, 0.80, 0.25), 0.20 + 0.06 * math.sin(t * 3.0))
            add_glow_particles(frame, [(x0 + 30 * math.sin(t * 1.5 + ph), (y0 - t * vy * 0.7) % H, r, (0.45 + 0.5 * math.sin(t * 5.5 + ph)) * 0.82) for x0, y0, vy, r, ph in motes[:34]], (1.0, 0.72, 0.25), (1.0, 0.94, 0.70))

        # ----- CHAPTER 08: Le secret des coquelicots (15.11s) -----
        elif ch_idx == 8:
            if t < 7.50:
                u = t / 7.50
                frame = camera_transform(bg, 1.00 + 0.08 * smoothstep(0, 1, u), -18 * u, 12 * u)
                fu = smoothstep(0.0, 0.95, u)
                lx = 160 + 760 * fu
                ly = 330 + 210 * fu - 70 * math.sin(u * math.pi) + 14 * math.sin(t * 4.4)
                sp = lf_b if (4.0 <= t <= 4.18) else lf_c
                composite_sprite(frame, sp, lx, ly, 360 + 140 * fu, -7 * math.cos(u * math.pi), sx_mult=buzz, sy_mult=2 - buzz)
            else:
                lt, lu = t - 7.50, (t - 7.50) / max(0.001, dur - 7.50)
                frame = camera_transform(bg, 1.12 - 0.09 * smoothstep(0, 1, lu), 12 * math.sin(lt * 0.7), -15 * (1 - lu))
                lx = 920 + 140 * math.sin(lu * math.pi * 0.8)
                ly = 510 - 65 * smoothstep(0, 1, lu) + 15 * math.sin(t * 3.8)
                sp = lf_b if (2.2 <= lt <= 2.42 or 5.3 <= lt <= 5.50) else lf_c
                composite_sprite(frame, sp, lx, ly, 515 - 35 * lu, math.sin(lt * 2.4) * 4.5, sx_mult=buzz, sy_mult=2 - buzz)
            add_floating_petals(frame, [((x0 + t * vx * 0.8) % (W + 80) - 40, (y0 + t * vy * 0.8) % (H + 60) - 30, sz, sz * 0.52, ang + t * 45) for x0, y0, vx, vy, sz, ang in petals_seed[:18]], (0.95, 0.24, 0.22))
            add_glow_particles(frame, [(x0 + 22 * math.sin(t * 1.4 + ph), (y0 - t * vy * 0.8) % H, r, (0.45 + 0.45 * math.sin(t * 6 + ph)) * 0.75) for x0, y0, vy, r, ph in motes[:30]], (1.0, 0.82, 0.65), (1.0, 0.96, 0.90))

        # ----- CHAPTER 09: Le voyage continue (17.60s, Starry Night + Lantern!) -----
        elif ch_idx == 9:
            if t < 3.98:
                u = t / 3.98
                frame = camera_transform(bg, 1.01 + 0.06 * smoothstep(0, 1, u), -18 * u, 10 * u)
                fu = smoothstep(0.0, 0.95, u)
                lx = -140 + (780 + 140) * fu
                ly = 430 - 55 * math.sin(u * math.pi) + 14 * math.sin(t * 3.8)
                add_radial_aura(frame, lx + 110, ly + 85, 290, (1.0, 0.82, 0.30), 0.38 + 0.06 * math.sin(t * 7.0))
                composite_sprite(frame, ll_c, lx, ly, 420 + 60 * fu, -6 + 3 * math.sin(t * 3.2), sx_mult=buzz, sy_mult=2 - buzz, tint=(0.94, 0.96, 1.04))
            elif t < 7.20:
                lt, lu = t - 3.98, (t - 3.98) / 3.22
                mouth = get_speaker_envelope(segs, "lili", t)
                frame = camera_transform(bokeh, 1.02 + 0.05 * lu, -12 * lu, 0)
                sp = pick_expression(ll_c, ll_t, ll_b, mouth, in_blink=(1.50 <= lt <= 1.68))
                cx = 920 + 12 * math.cos(lt * 2.0)
                cy = 550 + 14 * math.sin(lt * 3.4) - mouth * 6.0
                add_radial_aura(frame, cx + 195, cy + 150, 420, (1.0, 0.84, 0.32), 0.42 + 0.07 * math.sin(t * 6.5))
                composite_sprite(frame, sp, cx, cy, 780 + 35 * lu, math.sin(lt * 2.4) * 3.0, sx_mult=buzz, sy_mult=2 - buzz)
            else:
                lt, lu = t - 7.20, (t - 7.20) / max(0.001, dur - 7.20)
                # Grand glide across all 4 seasons under the full moon!
                frame = camera_transform(bg, 1.07 - 0.06 * smoothstep(0, 1, lu), 35 - 70 * smoothstep(0, 1, lu), 0)
                lx = 220 + 1420 * smoothstep(0, 1, lu)
                ly = 490 - 110 * math.sin(lu * math.pi) + 18 * math.sin(t * 3.8)
                sp = ll_b if (3.6 <= lt <= 3.82 or 7.4 <= lt <= 7.62) else ll_c
                add_radial_aura(frame, lx + 100, ly + 85, 310, (1.0, 0.82, 0.30), 0.40 + 0.07 * math.sin(t * 7.0))
                composite_sprite(frame, sp, lx, ly, 445 - 45 * lu, -6 * math.cos(lu * math.pi), sx_mult=buzz, sy_mult=2 - buzz, tint=(0.95, 0.97, 1.04))
            # Twinkling stars + shooting star streak
            star_pts = [(sx, sy, sr, max(0.0, 0.35 + 0.65 * math.sin(t * 4.2 + ph))) for sx, sy, sr, ph in stars]
            st_u = (t % 5.5) / 1.2
            if st_u <= 1.0:
                for k in range(10):
                    ku = max(0.0, st_u - k * 0.025)
                    star_pts.append((420 + 980 * ku, 95 + 185 * ku, 4.5 - k * 0.35, (1.0 - k / 10.0) * math.sin(st_u * math.pi)))
            add_glow_particles(frame, star_pts, (0.75, 0.88, 1.0), (1.0, 1.0, 1.0))

        # ----- CHAPTER 10: À bientôt Lili ! (17.53s — Grand Finale!) -----
        else:
            bf_flap = 1.0 + 0.14 * math.sin(t * 14.0)
            if t < 7.90:
                u = t / 7.90
                frame = camera_transform(bg, 1.00 + 0.07 * smoothstep(0, 1, u), -22 * u, 0)
                composite_sprite(frame, bee_f, 1520 + 35 * math.sin(t * 2.2), 510 + 18 * math.cos(t * 3.1), 125, 4 * math.sin(t * 2.4), sx_mult=-buzz, sy_mult=2 - buzz)
                composite_sprite(frame, bf_o, 260 + 280 * u, 620 - 65 * math.sin(u * math.pi), 185, -8 + 8 * math.sin(t * 3.2), sx_mult=bf_flap, sy_mult=1.0)
                composite_sprite(frame, bp_c, 1460 - 240 * u, 360 + 40 * math.sin(t * 3.0), 175, 6 * math.sin(t * 2.8), sx_mult=-bf_flap, sy_mult=1.0)
                fu = smoothstep(0.02, 0.95, u)
                lx = -160 + (1080 + 160) * fu
                ly = 330 + 95 * math.sin(u * math.pi * 1.6) + 15 * math.sin(t * 4.6)
                sp = lf_b if (4.6 <= t <= 4.78) else lf_c
                composite_sprite(frame, sp, lx, ly, 370 + 125 * fu, -8 * math.cos(u * math.pi), sx_mult=buzz, sy_mult=2 - buzz, tint=(1.04, 0.99, 0.90))
            elif t < 13.30:
                lt, lu = t - 7.90, (t - 7.90) / 5.40
                frame = camera_transform(bg, 1.08 - 0.07 * smoothstep(0, 1, lu), 18 * lu, -8 * (1 - lu))
                lx = 1120 - 520 * smoothstep(0, 1, lu)
                ly = 435 - 75 * math.sin(lu * math.pi) + 16 * math.sin(t * 4.4)
                sp = lf_b if (2.5 <= lt <= 2.68) else lf_c
                composite_sprite(frame, sp, lx, ly, 475, 7 * math.cos(lu * math.pi), sx_mult=-buzz, sy_mult=2 - buzz, tint=(1.04, 0.99, 0.90))
                add_floating_petals(frame, [((x0 + t * vx) % (W + 80) - 40, (y0 + t * vy) % (H + 60) - 30, sz, sz * 0.5, ang + t * 50) for x0, y0, vx, vy, sz, ang in petals_seed[:18]], (0.96, 0.25, 0.20))
            else:
                lt, lu = t - 13.30, (t - 13.30) / max(0.001, dur - 13.30)
                mouth = get_speaker_envelope(segs, "lili", t)
                frame = camera_transform(bokeh, 1.04 - 0.03 * smoothstep(0, 1, lu), 0, 0)
                add_radial_aura(frame, 960, 480, 620, (1.0, 0.90, 0.50), 0.22)
                sp = pick_expression(lf_c, lf_t, lf_b, mouth, in_blink=(2.15 <= lt <= 2.38))
                cx = 960 + 10 * math.cos(lt * 2.2)
                cy = 540 + 14 * math.sin(lt * 3.8) - mouth * 8.0
                composite_sprite(frame, sp, cx, cy, 820 - 20 * lu, math.sin(lt * 2.8) * 3.5 + mouth * 2.5, sx_mult=buzz, sy_mult=2 - buzz)
            add_glow_particles(frame, [(x0 + 26 * math.sin(t * 1.7 + ph), (y0 - t * vy) % H, r, (0.5 + 0.45 * math.sin(t * 6.5 + ph)) * 0.85) for x0, y0, vy, r, ph in motes[:36]])

        # Graceful chapter fade-in & fade-out (smooth cinematic breath between chapters)
        if t < 0.45:
            frame *= (t / 0.45)
        fade_out_d = 1.20 if ch_idx == 10 else 0.45
        if t > dur - fade_out_d:
            frame *= max(0.0, (dur - t) / fade_out_d)

        frame = apply_modern_anime_finish(frame, bloom_strength=0.22 if not night_mode else 0.25, night_mode=night_mode)
        rgb_u8 = np.clip(frame * 255.0 + 0.5, 0, 255).astype(np.uint8)
        proc.stdin.write(rgb_u8.tobytes())

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg failed on Chapter {ch_idx:02d} (code {rc})")
    print(f"[Ch {ch_idx:02d}] DONE -> {out_mp4.name} ({out_mp4.stat().st_size/1e6:.2f} MB) in {time.time()-t0:.1f}s", flush=True)


def assemble_full_film() -> None:
    concat_list = TEMP_DIR / "chapters_concat.txt"
    lines = []
    for i in range(1, 11):
        p = CHAPTERS_OUT_DIR / f"ch_{i:02d}.mp4"
        if not p.exists():
            raise FileNotFoundError(f"Missing chapter video: {p}")
        lines.append(f"file '{p.as_posix()}'")
    concat_list.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"\nAssembling all 10 chapters -> {FINAL_FILM_MP4.name}...", flush=True)
    # Re-encode audio cleanly once at concat to avoid any AAC frame boundary click, stream-copy H.264 video!
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "warning",
            "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart",
            str(FINAL_FILM_MP4),
        ],
        check=True,
    )
    print(f"DONE! FULL FILM ASSEMBLED -> {FINAL_FILM_MP4} ({FINAL_FILM_MP4.stat().st_size/1e6:.2f} MB)", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--chapters", type=str, default="all", help="Comma-separated chapter indices (e.g. 1,2,3) or 'all'")
    parser.add_argument("--skip-existing", action="store_true", help="Skip chapters whose MP4 already exists")
    parser.add_argument("--no-assemble", action="store_true", help="Skip final concatenation")
    args = parser.parse_args()

    timings = json.loads(TIMINGS_PATH.read_text(encoding="utf-8"))
    chapters = timings["chapters"]
    wanted = set(range(1, 11)) if args.chapters == "all" else {int(x.strip()) for x in args.chapters.split(",") if x.strip()}

    bank = AssetBank()
    t_all = time.time()
    for ch in chapters:
        idx = int(ch["index"])
        if idx not in wanted:
            continue
        out_mp4 = CHAPTERS_OUT_DIR / f"ch_{idx:02d}.mp4"
        if args.skip_existing and out_mp4.exists() and out_mp4.stat().st_size > 1_000_000:
            print(f"[Ch {idx:02d}] Already rendered ({out_mp4.stat().st_size/1e6:.2f} MB), skipping.", flush=True)
            continue
        render_chapter(ch, bank, out_mp4, bgm_offset=float(ch["scene_start"]))

    if not args.no_assemble and all((CHAPTERS_OUT_DIR / f"ch_{i:02d}.mp4").exists() for i in range(1, 11)):
        assemble_full_film()

    print(f"\nALL DONE in {(time.time()-t_all)/60:.1f} min!", flush=True)


if __name__ == "__main__":
    main()
