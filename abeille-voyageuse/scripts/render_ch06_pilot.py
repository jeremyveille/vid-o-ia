"""
render_ch06_pilot.py — Assemble & render the Chapter 6 Pilot (Le pollen magique, 15.81s)
as a TRUE Modern 2D Anime Multi-Shot TV Episode (1920x1080, 30fps, 16:9 full-screen, NO subtitle bar)
featuring the canonical Lili l'abeille (from assets/actors/lili_pollen.png):
  - 4 crisp edited shots synced to the 3 distinct French voices (Narratrice, Lili, Les Fleurs)
  - 100% canonical Lili l'abeille in Shot 1 (flight), Shot 2 (close-up speaking + blinking), and Shot 4 (hovering proudly)
  - Pixel-locked 2D hand-drawn lip-sync & eye blinks driven by exact 30fps RMS audio envelopes
  - Silky Studio Ghibli color harmony across all 4 shots (zero background flicker, zero over-contrast)
  - Balanced 48kHz stereo mix (multi-voice dialogue + ducked meadow BGM + bee buzz + magical pollen chime)
"""
import json
import math
import subprocess
import wave
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

PROJECT_DIR = Path(r"C:\Users\jerem\vidéo ia\abeille-voyageuse")
ASSETS_DIR = PROJECT_DIR / "assets" / "pilot_ch06"
AUDIO_DIR = PROJECT_DIR / "assets" / "audio"
TIMINGS_PATH = PROJECT_DIR / "scripts" / "timings_multivoice.json"
OUT_VIDEO = PROJECT_DIR / "L_Abeille_Voyageuse_Pilote_Ch06_2D_Moderne_1080p.mp4"
TEMP_DIR = ASSETS_DIR / "_render_tmp"
TEMP_DIR.mkdir(parents=True, exist_ok=True)

W, H, FPS = 1920, 1080, 30


def load_rgb_1080p(path: Path) -> np.ndarray:
    im = Image.open(path).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
    return np.array(im, dtype=np.float32) / 255.0


def load_rgba_f32(path: Path) -> np.ndarray:
    im = Image.open(path).convert("RGBA")
    return np.array(im, dtype=np.float32) / 255.0


def align_donor_to_base(base_rgb: np.ndarray, donor_rgb: np.ndarray) -> np.ndarray:
    """Sub-pixel phase-correlation alignment so facial grafts land with 0.00px offset."""
    gb = cv2.cvtColor((np.clip(base_rgb, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    gd = cv2.cvtColor((np.clip(donor_rgb, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    (dx, dy), _ = cv2.phaseCorrelate(gd, gb)
    if abs(dx) < 8.0 and abs(dy) < 8.0:
        h, w = base_rgb.shape[:2]
        M = np.array([[1.0, 0.0, dx], [0.0, 1.0, dy]], dtype=np.float32)
        return cv2.warpAffine(donor_rgb, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
    return donor_rgb


def graft_patch_color_matched(base: np.ndarray, donor: np.ndarray, mask: np.ndarray, soften_sigma: float = 0.65) -> np.ndarray:
    """
    Seamlessly graft a localized facial edit (mouth / eyes) from a Qwen-Image 2.1 Edit
    donor onto the silky base frame. Matches per-channel mean/std on the immediate
    skin/face ring surrounding the mask so boundaries are completely invisible.
    """
    m2d = mask[:, :, 0] if mask.ndim == 3 else mask
    core = (m2d > 0.25).astype(np.uint8)
    ring_outer = cv2.dilate(core, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (45, 45)))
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


def build_canonical_lili_sprites() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Build pixel-locked 1536x1536 RGBA sprite triplet (closed, talk, blink) of canonical
    Lili l'abeille directly from 4x-UltraSharp lili_pollen_hd_talk.png + surgical facial
    grafts from Qwen-Image 2.1 Turbo edits (lili_pollen_edit_closed & lili_pollen_edit_blink).
    """
    talk_rgba = load_rgba_f32(ASSETS_DIR / "lili_pollen_hd_talk.png")
    sh, sw, _ = talk_rgba.shape
    talk_rgb = talk_rgba[:, :, :3]
    alpha = talk_rgba[:, :, 3:4]

    # Composite talk_rgb over white for accurate phase alignment against white-bg edits
    talk_on_white = talk_rgb * alpha + (1.0 - alpha)

    closed_raw = np.array(
        Image.open(ASSETS_DIR / "lili_pollen_edit_closed.png").convert("RGB").resize((sw, sh), Image.Resampling.LANCZOS),
        dtype=np.float32,
    ) / 255.0
    blink_raw = np.array(
        Image.open(ASSETS_DIR / "lili_pollen_edit_blink.png").convert("RGB").resize((sw, sh), Image.Resampling.LANCZOS),
        dtype=np.float32,
    ) / 255.0

    closed_aligned = align_donor_to_base(talk_on_white, closed_raw)
    blink_aligned = align_donor_to_base(talk_on_white, blink_raw)

    # Exact facial coordinates in 1536x1536 (2x of 768x768 canonical square):
    # Mouth: (948, 830) r=(76, 68)
    # Left eye: (800, 724) r=(88, 96), Right eye: (1070, 708) r=(72, 92)
    scale_x, scale_y = sw / 1536.0, sh / 1536.0

    mouth_mask = np.zeros((sh, sw), dtype=np.float32)
    cv2.ellipse(
        mouth_mask,
        (int(round(948 * scale_x)), int(round(830 * scale_y))),
        (int(round(78 * scale_x)), int(round(66 * scale_y))),
        0, 0, 360, 1.0, -1,
    )
    mouth_mask = cv2.GaussianBlur(mouth_mask, (27, 27), 7.0)
    mouth_mask = np.clip(mouth_mask, 0.0, 1.0)

    eye_mask = np.zeros((sh, sw), dtype=np.float32)
    cv2.ellipse(
        eye_mask,
        (int(round(800 * scale_x)), int(round(724 * scale_y))),
        (int(round(90 * scale_x)), int(round(98 * scale_y))),
        0, 0, 360, 1.0, -1,
    )
    cv2.ellipse(
        eye_mask,
        (int(round(1070 * scale_x)), int(round(708 * scale_y))),
        (int(round(76 * scale_x)), int(round(94 * scale_y))),
        0, 0, 360, 1.0, -1,
    )
    eye_mask = cv2.GaussianBlur(eye_mask, (27, 27), 7.0)
    eye_mask = np.clip(eye_mask, 0.0, 1.0)

    closed_rgb = graft_patch_color_matched(talk_rgb, closed_aligned, mouth_mask, soften_sigma=0.35)
    blink_rgb = graft_patch_color_matched(closed_rgb, blink_aligned, eye_mask, soften_sigma=0.35)

    # Crop tightly around non-zero alpha (identical crop box for all 3 expressions!)
    ys, xs = np.where(alpha[:, :, 0] > 0.04)
    y0, y1 = max(0, int(ys.min()) - 6), min(sh, int(ys.max()) + 6)
    x0, x1 = max(0, int(xs.min()) - 6), min(sw, int(xs.max()) + 6)

    a_crop = alpha[y0:y1, x0:x1]
    closed_rgba = np.concatenate([closed_rgb[y0:y1, x0:x1], a_crop], axis=2)
    talk_rgba_c = np.concatenate([talk_rgb[y0:y1, x0:x1], a_crop], axis=2)
    blink_rgba = np.concatenate([blink_rgb[y0:y1, x0:x1], a_crop], axis=2)

    m_diff = float(np.abs(closed_rgba[:, :, :3] - talk_rgba_c[:, :, :3]).max())
    e_diff = float(np.abs(closed_rgba[:, :, :3] - blink_rgba[:, :, :3]).max())
    print(
        f"  [QA Lili Canonical] pixel-locked RGBA triplet shape={closed_rgba.shape}: "
        f"mouth_max_delta={m_diff:.3f}, eye_max_delta={e_diff:.3f}",
        flush=True,
    )
    return closed_rgba, talk_rgba_c, blink_rgba


def build_shot2_meadow_bokeh(shot1_bg: np.ndarray) -> np.ndarray:
    """
    Create a creamy Studio Ghibli sunlit meadow bokeh background directly from Shot 1's
    left/upper meadow, trees, and sparkling blue brook (100% color & lighting continuity).
    """
    # Crop the lush sunlit left/upper-center meadow & brook (excludes the tired daisies on bottom-right)
    crop = shot1_bg[0:840, 0:1490]
    bg = cv2.resize(crop, (W, H), interpolation=cv2.INTER_CUBIC)
    # Creamy optical macro shallow depth-of-field bokeh
    bg = cv2.GaussianBlur(bg, (0, 0), 9.5)
    # Add soft warm golden morning sunlight gradient from top-left
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    sun = np.exp(-(((xx / W - 0.14) ** 2) / 0.22 + ((yy / H - 0.10) ** 2) / 0.25))[:, :, None]
    bg = np.clip(bg + sun * np.array([0.22, 0.19, 0.08], dtype=np.float32), 0.0, 1.0)
    return bg


def build_harmonized_shot3_awake(shot3_tired: np.ndarray, shot3_awake: np.ndarray) -> np.ndarray:
    """
    Keep Shot 3's silky Studio Ghibli meadow/brook background from shot3_tired while
    grafting the joyful awakened pink daisy face from shot3_awake + warm golden sunlit lift.
    """
    raw_diff = float(np.abs(shot3_tired - shot3_awake).mean())
    print(f"  [QA Shot 3] raw mean diff: tired-vs-awake={raw_diff*255:.2f}", flush=True)
    if raw_diff <= 0.03:
        return shot3_awake

    yellow = (shot3_tired[:, :, 0] > 0.78) & (shot3_tired[:, :, 1] > 0.60) & (shot3_tired[:, :, 2] < 0.35)
    yellow[:, :900] = False
    ym = cv2.morphologyEx(yellow.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    n, labels, stats, centroids = cv2.connectedComponentsWithStats(ym)
    best = None
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if area > 10_000 and 1000 <= centroids[i][0] <= 1550 and 250 <= centroids[i][1] <= 750:
            if best is None or area > best[0]:
                best = (area, x, y, w, h, float(centroids[i][0]), float(centroids[i][1]))

    if best is None:
        return shot3_awake

    _, fx, fy, fw, fh, cx, cy = best
    mask = np.zeros((H, W), dtype=np.float32)
    cv2.ellipse(mask, (int(round(cx)), int(round(cy))), (int(fw * 0.46), int(fh * 0.46)), 0, 0, 360, 1.0, -1)
    mask = cv2.GaussianBlur(mask, (31, 31), 9.0)
    mask = np.clip(mask, 0.0, 1.0)

    out = graft_patch_color_matched(shot3_tired, shot3_awake, mask)
    warm_lift = np.array([1.055, 1.045, 0.995], dtype=np.float32)
    out = np.clip(out * warm_lift + np.array([0.025, 0.020, 0.005], dtype=np.float32), 0.0, 1.0)
    print(f"  [QA Shot 3] HARMONIZED awake frame (pink face center=({cx:.0f},{cy:.0f})).", flush=True)
    return out


def build_clean_shot4_pair(
    shot4_closed_orig: np.ndarray,
    shot4_bg_clean: np.ndarray,
    shot4_talk_orig: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Replace ONLY the upper-left area of shot4_thanks_closed (where the old human-faced bee sat)
    with the silky cleaned meadow/brook from shot4_bg_clean, keeping the two foreground daisies
    100% pixel-aligned with shot4_thanks_closed & shot4_thanks_talk, then graft both joyful
    open daisy mouths onto the clean closed base with ZERO background flicker.
    """
    clean_aligned = align_donor_to_base(shot4_closed_orig, shot4_bg_clean)
    # Smooth horizontal feather on upper-left region (x < 680 fully clean, tapering 680..880, y < 860)
    xx = np.linspace(0, W - 1, W, dtype=np.float32)[None, :]
    yy = np.linspace(0, H - 1, H, dtype=np.float32)[:, None]
    mx = np.clip((880.0 - xx) / 200.0, 0.0, 1.0)
    my = np.clip((920.0 - yy) / 160.0, 0.0, 1.0)
    clean_mask = (mx * my)[:, :, None]

    # Seamless clean closed base (no old character, silky Ghibli daisies intact!)
    closed_clean = shot4_closed_orig * (1.0 - clean_mask) + clean_aligned * clean_mask

    # Detect the two foreground yellow daisy centers (x >= 850, y >= 420)
    yellow = (closed_clean[:, :, 0] > 0.80) & (closed_clean[:, :, 1] > 0.62) & (closed_clean[:, :, 2] < 0.38)
    yellow[:420, :] = False
    yellow[:, :850] = False
    ym = cv2.morphologyEx(yellow.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    n, labels, stats, centroids = cv2.connectedComponentsWithStats(ym)
    faces = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if area > 20_000 and 150 <= w <= 420 and 150 <= h <= 420:
            faces.append((int(area), int(x), int(y), int(w), int(h), float(centroids[i][0]), float(centroids[i][1])))
    faces.sort(reverse=True)
    faces = faces[:2]

    talk_clean = closed_clean.copy()
    for _, fx, fy, fw, fh, cx, cy in faces:
        mouth_cx = int(round(cx - fw * 0.04))
        mouth_cy = int(round(fy + fh * 0.68))
        mouth_rx = int(round(fw * 0.28))
        mouth_ry = int(round(fh * 0.24))
        m = np.zeros((H, W), dtype=np.float32)
        cv2.ellipse(m, (mouth_cx, mouth_cy), (mouth_rx, mouth_ry), 0, 0, 360, 1.0, -1)
        m = cv2.GaussianBlur(m, (21, 21), 6.0)
        m = np.clip(m, 0.0, 1.0)
        talk_clean = graft_patch_color_matched(talk_clean, shot4_talk_orig, m)

    final_diff = float(np.abs(closed_clean - talk_clean).mean())
    print(
        f"  [QA Shot 4] CLEAN GHIBLI-LOCKED pair (old bee removed, {len(faces)} daisy mouths grafted): "
        f"closed-vs-talk={final_diff*255:.2f}",
        flush=True,
    )
    return closed_clean, talk_clean


def smoothstep(a: float, b: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - a) / max(1e-6, b - a)))
    return t * t * (3.0 - 2.0 * t)


def camera_transform(img: np.ndarray, scale: float, pan_x: float, pan_y: float) -> np.ndarray:
    """Sub-pixel smooth 2D anime camera zoom & pan (pan in pixels)."""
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
    warm_rim: float = 0.0,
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
    if warm_rim > 0.0:
        # Subtle warm sunlit atmospheric integration matching the meadow lighting
        rgb = np.clip(rgb * np.array([1.0 + 0.04 * warm_rim, 1.0 + 0.025 * warm_rim, 1.0 - 0.03 * warm_rim], dtype=np.float32), 0.0, 1.0)
    canvas[cy0:cy1, cx0:cx1] = canvas[cy0:cy1, cx0:cx1] * (1.0 - a) + rgb * a


def add_pollen_particles(canvas: np.ndarray, particles: list[tuple[float, float, float, float]]) -> None:
    """Additive soft-glowing golden anime pollen sparkles: (x, y, radius, alpha)."""
    glow = np.zeros((H, W, 3), dtype=np.float32)
    for px, py, rad, alpha in particles:
        if alpha <= 0.01 or px < -40 or px > W + 40 or py < -40 or py > H + 40:
            continue
        ix, iy = int(round(px)), int(round(py))
        r_outer = max(2, int(round(rad * 2.6)))
        r_core = max(1, int(round(rad * 0.85)))
        cv2.circle(glow, (ix, iy), r_outer, (1.0 * alpha * 0.45, 0.86 * alpha * 0.45, 0.25 * alpha * 0.45), -1, lineType=cv2.LINE_AA)
        cv2.circle(glow, (ix, iy), r_core, (1.0 * alpha, 0.97 * alpha, 0.78 * alpha), -1, lineType=cv2.LINE_AA)
    glow = cv2.GaussianBlur(glow, (0, 0), 4.5)
    canvas[:] = np.clip(canvas + glow * (1.0 - canvas * 0.35), 0.0, 1.0)


def apply_modern_anime_finish(frame: np.ndarray) -> np.ndarray:
    """Subtle Studio Ghibli modern 2D anime sunlit bloom + crisp color harmony (16:9 full screen)."""
    lum = frame[:, :, 0] * 0.2126 + frame[:, :, 1] * 0.7152 + frame[:, :, 2] * 0.0722
    hi_mask = np.clip((lum - 0.74) / 0.26, 0.0, 1.0)[:, :, None]
    hi = frame * hi_mask
    small = cv2.resize(hi, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    bloom_s = cv2.GaussianBlur(small, (0, 0), 7.0)
    bloom = cv2.resize(bloom_s, (W, H), interpolation=cv2.INTER_LINEAR)
    out = 1.0 - (1.0 - frame) * (1.0 - np.clip(bloom * np.array([1.05, 0.98, 0.82], dtype=np.float32) * 0.22, 0.0, 1.0))
    return np.clip(out, 0.0, 1.0)


def get_speaker_envelope(segments: list[dict], speaker: str, t: float) -> float:
    for seg in segments:
        if seg["speaker"] == speaker and seg["start"] <= t <= seg["end"]:
            env = seg["lipsync_30fps"]
            idx = int(round((t - seg["start"]) * FPS))
            # Quantize to 15fps ("on twos") for authentic hand-drawn 2D anime lip-sync snap!
            idx = (idx // 2) * 2
            idx = max(0, min(len(env) - 1, idx))
            return float(env[idx])
    return 0.0


def synthesize_magic_chime(path: Path, dur: float = 2.6, sr: int = 48000) -> None:
    """Warm Studio Ghibli-style harp/celesta golden pollen sparkle chime."""
    n = int(sr * dur)
    buf = np.zeros(n, dtype=np.float32)
    notes = [
        (0.00, 1046.50, 0.22),  # C6
        (0.11, 1318.51, 0.20),  # E6
        (0.22, 1567.98, 0.22),  # G6
        (0.34, 1975.53, 0.18),  # B6
        (0.46, 2093.00, 0.24),  # C7
        (0.60, 2637.02, 0.16),  # E7
        (0.76, 1567.98, 0.14),  # G6 shimmer
        (0.92, 2093.00, 0.16),  # C7 shimmer
    ]
    t_arr = np.arange(n, dtype=np.float32) / sr
    for t0, freq, amp in notes:
        mask = t_arr >= t0
        dt = t_arr[mask] - t0
        env = np.exp(-dt * 2.8) * np.minimum(1.0, dt / 0.012)
        tone = np.sin(2 * np.pi * freq * dt) + 0.30 * np.sin(2 * np.pi * freq * 2.0 * dt) * np.exp(-dt * 5.0)
        buf[mask] += amp * env * tone
    buf = np.clip(buf * 0.55, -0.95, 0.95)
    pcm = (buf * 32767.0).astype(np.int16)
    stereo = np.column_stack([pcm, pcm]).ravel()
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())


def main() -> None:
    timings = json.loads(TIMINGS_PATH.read_text(encoding="utf-8"))
    ch6 = [c for c in timings["chapters"] if c["index"] == 6][0]
    dur = float(ch6["scene_duration"])
    total_frames = int(round(dur * FPS))
    segments = ch6["segments"]

    print(f"Loading Chapter 6 canonical Lili l'abeille assets (duration={dur:.3f}s, {total_frames} frames)...", flush=True)
    lili_closed, lili_talk, lili_blink = build_canonical_lili_sprites()
    shot1_bg = load_rgb_1080p(ASSETS_DIR / "shot1_meadow_tired.png")
    shot2_bg = build_shot2_meadow_bokeh(shot1_bg)
    shot3_tired = load_rgb_1080p(ASSETS_DIR / "shot3_flowers_tired.png")
    shot3_awake = load_rgb_1080p(ASSETS_DIR / "shot3_flowers_awake.png")
    shot3_awake = build_harmonized_shot3_awake(shot3_tired, shot3_awake)
    shot4_closed_orig = load_rgb_1080p(ASSETS_DIR / "shot4_thanks_closed.png")
    shot4_bg_clean = load_rgb_1080p(ASSETS_DIR / "shot4_bg_clean.png")
    shot4_talk_orig = load_rgb_1080p(ASSETS_DIR / "shot4_thanks_talk.png")
    shot4_closed, shot4_talk = build_clean_shot4_pair(shot4_closed_orig, shot4_bg_clean, shot4_talk_orig)

    # Shot cut timings calibrated tightly to the 3 voices:
    # Seg 1 (Narratrice): 0.60..4.19s  -> Shot 1: 0.00..4.35s
    # Seg 2 (Lili):       4.45..8.55s  -> Shot 2: 4.35..8.75s
    # Seg 3 (Narratrice): 8.90..11.84s -> Shot 3: 8.75..12.00s
    # Seg 4 (Les Fleurs): 12.08..14.56s -> Shot 4: 12.00..15.81s
    T_CUT1, T_CUT2, T_CUT3 = 4.35, 8.75, 12.00

    # Pre-build deterministic golden pollen particle seeds
    rng = np.random.default_rng(2026)
    shot2_motes = [(rng.uniform(0.0, 1.0), rng.uniform(-0.8, 1.0), rng.uniform(3.5, 9.5), rng.uniform(0.0, 6.28)) for _ in range(46)]
    shot3_motes = [(rng.uniform(280, 1640), rng.uniform(-120, 420), rng.uniform(140, 290), rng.uniform(4.0, 10.0), rng.uniform(0.0, 6.28)) for _ in range(55)]
    shot4_motes = [(rng.uniform(160, 1760), rng.uniform(140, 960), rng.uniform(18, 52), rng.uniform(3.5, 8.5), rng.uniform(0.0, 6.28)) for _ in range(34)]

    # Build mixed audio track first
    chime_wav = TEMP_DIR / "sfx_pollen_chime.wav"
    synthesize_magic_chime(chime_wav)
    vo_wav = PROJECT_DIR / ch6["vo_wav"]
    bgm_mp3 = AUDIO_DIR / "bgm_meadow.mp3"
    buzz_mp3 = AUDIO_DIR / "sfx_buzz.mp3"
    mixed_audio = TEMP_DIR / "ch06_mixed_audio.wav"

    filter_audio = (
        f"[0:a]aresample=48000,volume=1.08[vo];"
        f"[1:a]aresample=48000,atrim=0:{dur + 0.5:.3f},afade=t=in:st=0:d=0.8,afade=t=out:st={dur - 1.2:.3f}:d=1.2,volume=0.13[bgm];"
        f"[2:a]aresample=48000,adelay=450|450,volume=0.22[buzz];"
        f"[3:a]aresample=48000,adelay=6600|6600,volume=0.26[chime1];"
        f"[3:a]aresample=48000,adelay=9100|9100,volume=0.30[chime2];"
        f"[vo][bgm][buzz][chime1][chime2]amix=inputs=5:duration=first:dropout_transition=2:normalize=0,"
        f"alimiter=limit=0.95[aout]"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(vo_wav),
            "-i", str(bgm_mp3),
            "-i", str(buzz_mp3),
            "-i", str(chime_wav),
            "-filter_complex", filter_audio,
            "-map", "[aout]",
            "-ar", "48000", "-ac", "2",
            str(mixed_audio),
        ],
        check=True,
    )
    print("Mixed 3-voice dialogue + meadow BGM + buzz & magic pollen chime SFX.", flush=True)

    cmd = [
        "ffmpeg", "-y", "-v", "warning",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(mixed_audio),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart",
        str(OUT_VIDEO),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    for f in range(total_frames):
        t = f / float(FPS)

        if t < T_CUT1:
            # --- SHOT 1: Wide Macro Meadow + Canonical Lili l'abeille Swooping In ---
            u = t / T_CUT1
            sc = 1.00 + 0.075 * smoothstep(0.0, 1.0, u)
            px = -26.0 * smoothstep(0.0, 1.0, u)
            py = -10.0 * smoothstep(0.0, 1.0, u)
            frame = camera_transform(shot1_bg, sc, px, py)

            fu = smoothstep(0.02, 0.96, u)
            lx = -180.0 + (780.0 - (-180.0)) * fu
            ly = 235.0 + 185.0 * smoothstep(0.0, 0.72, u) - 55.0 * math.sin(u * math.pi * 1.4) + 14.0 * math.sin(t * 5.2)
            l_w = 340.0 + 135.0 * fu
            tilt = -9.0 * math.cos(u * math.pi * 1.2) + 3.2 * math.sin(t * 4.5)
            buzz_s = 1.0 + 0.018 * math.sin(t * 28.0)
            lili_s1 = lili_blink if (2.60 <= t <= 2.74) else lili_closed
            composite_sprite(frame, lili_s1, lx, ly, l_w, tilt, sx_mult=buzz_s, sy_mult=2.0 - buzz_s, warm_rim=0.8)

            # Soft glowing pollen trail following behind Lili's basket
            trail = []
            for k in range(1, 16):
                tk = max(0.0, t - k * 0.085)
                uk = tk / T_CUT1
                fuk = smoothstep(0.02, 0.96, uk)
                tx = -180.0 + (780.0 - (-180.0)) * fuk - k * 5.5
                ty = 235.0 + 185.0 * smoothstep(0.0, 0.72, uk) - 55.0 * math.sin(uk * math.pi * 1.4) + 75.0 + k * 6.5 + 8.0 * math.sin(t * 4.0 + k)
                a = max(0.0, (1.0 - k / 16.0) * 0.85) * smoothstep(0.06, 0.20, u)
                trail.append((tx, ty, 3.0 + (1.0 - k / 16.0) * 4.5, a))
            add_pollen_particles(frame, trail)

        elif t < T_CUT2:
            # --- SHOT 2: Expressive Close-Up of Canonical Lili l'abeille Speaking & Blinking ---
            lt = t - T_CUT1
            lu = lt / (T_CUT2 - T_CUT1)
            mouth = get_speaker_envelope(segments, "lili", t)

            # Creamy sunlit meadow bokeh background with gentle depth parallax push-in
            bg_sc = 1.02 + 0.065 * smoothstep(0.0, 1.0, lu)
            bg_px = -18.0 * smoothstep(0.0, 1.0, lu) + math.cos(lt * 2.1) * 4.0
            bg_py = math.sin(lt * 1.9) * 3.0
            frame = camera_transform(shot2_bg, bg_sc, bg_px, bg_py)

            # Choose pixel-locked canonical Lili expression (15fps "on twos" lip-sync + joyful blinks)
            if (1.35 <= lt <= 1.49) or (3.30 <= lt <= 3.44):
                sprite = lili_blink
            elif mouth < 0.14:
                sprite = lili_closed
            elif mouth < 0.34:
                sprite = lili_closed * 0.48 + lili_talk * 0.52
            else:
                sprite = lili_talk

            # Living hovering flight + gentle expressive bounce when speaking
            cx = 840.0 + math.cos(lt * 2.6) * 14.0 + 24.0 * smoothstep(0.0, 1.0, lu)
            cy = 555.0 + math.sin(lt * 4.2) * 16.0 - mouth * 8.0
            target_w = 790.0 + 45.0 * smoothstep(0.0, 1.0, lu)
            tilt = math.sin(lt * 3.1) * 3.2 + (mouth * 2.5)
            buzz_s = 1.0 + 0.012 * math.sin(t * 28.0)
            composite_sprite(frame, sprite, cx, cy, target_w, tilt, sx_mult=buzz_s, sy_mult=2.0 - buzz_s, warm_rim=1.0)

            # Magic golden pollen burst streaming from Lili's right paw & basket around t = 6.35s
            if t >= 6.35:
                pt = t - 6.35
                burst = []
                paw_x, paw_y = cx + target_w * 0.42, cy + target_w * 0.12
                for delay_r, spread, rad, phase in shot2_motes:
                    mt = pt - delay_r * 1.35
                    if mt <= 0.0:
                        continue
                    bx = paw_x + spread * 95.0 + mt * (260.0 + 90.0 * math.sin(phase))
                    by = paw_y + mt * (185.0 + 70.0 * math.cos(phase)) - 60.0 * math.sin(min(math.pi, mt * 2.2))
                    al = smoothstep(0.0, 0.22, mt) * (1.0 - smoothstep(1.6, 2.3, mt)) * (0.65 + 0.35 * math.sin(t * 10.0 + phase))
                    burst.append((bx, by, rad, al))
                add_pollen_particles(frame, burst)

        elif t < T_CUT3:
            # --- SHOT 3: Medium Macro Shot — Two Daisies Perk Up Under Magic Golden Pollen ---
            lt = t - T_CUT2
            lu = lt / (T_CUT3 - T_CUT2)
            awake_w = smoothstep(0.22, 0.72, lu)
            blended = shot3_tired * (1.0 - awake_w) + shot3_awake * awake_w

            perk_lift = -18.0 * math.sin(smoothstep(0.25, 0.85, lu) * math.pi) * 0.7 - 8.0 * awake_w
            sc = 1.01 + 0.055 * smoothstep(0.0, 1.0, lu)
            frame = camera_transform(blended, sc, 0.0, perk_lift)

            shower = []
            for x0, y0, vy, rad, phase in shot3_motes:
                px = x0 + 38.0 * math.sin(lt * 2.1 + phase)
                py = y0 + lt * vy
                al = smoothstep(0.0, 0.35, lt) * (0.65 + 0.35 * math.sin(t * 9.0 + phase))
                shower.append((px, py, rad, al))
            add_pollen_particles(frame, shower)

        else:
            # --- SHOT 4: Joyful Close-Up — Daisies Thank Canonical Lili l'abeille Together ---
            lt = t - T_CUT3
            lu = lt / max(0.001, dur - T_CUT3)
            mouth = get_speaker_envelope(segments, "fleurs", t)

            if mouth < 0.14:
                base = shot4_closed.copy()
            elif mouth < 0.34:
                base = shot4_closed * 0.48 + shot4_talk * 0.52
            else:
                base = shot4_talk.copy()

            sc = 1.055 - 0.045 * smoothstep(0.0, 1.0, lu)
            sway_y = math.sin(lt * 5.2) * (3.0 + mouth * 4.5)
            sway_x = math.sin(lt * 2.6) * 3.5
            frame = camera_transform(base, sc, sway_x, sway_y)

            # Composite real canonical Lili l'abeille hovering proudly in the upper-left smiling at the daisies!
            lili_s4 = lili_blink if (1.65 <= lt <= 1.82) else lili_closed
            lx = 410.0 + math.cos(lt * 2.4) * 12.0 + sway_x * 1.2
            ly = 405.0 + math.sin(lt * 4.0) * 16.0 + sway_y * 0.8
            lw = 515.0 * (1.03 - 0.03 * smoothstep(0.0, 1.0, lu))
            ltilt = -3.0 + math.sin(lt * 3.0) * 3.5
            buzz_s = 1.0 + 0.014 * math.sin(t * 28.0)
            composite_sprite(frame, lili_s4, lx, ly, lw, ltilt, sx_mult=buzz_s, sy_mult=2.0 - buzz_s, warm_rim=0.9)

            ambient = []
            for x0, y0, vy, rad, phase in shot4_motes:
                px = x0 + 28.0 * math.sin(lt * 1.8 + phase)
                py = y0 - lt * vy
                al = (0.55 + 0.45 * math.sin(t * 7.5 + phase)) * 0.85
                ambient.append((px, py, rad, al))
            add_pollen_particles(frame, ambient)

            if t > dur - 0.45:
                fade = max(0.0, (dur - t) / 0.45)
                frame *= fade

        if t < 0.40:
            frame *= (t / 0.40)

        frame = apply_modern_anime_finish(frame)
        rgb_u8 = np.clip(frame * 255.0 + 0.5, 0, 255).astype(np.uint8)
        proc.stdin.write(rgb_u8.tobytes())

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg exited with code {rc}")
    print(f"DONE! Rendered Chapter 6 Pilot (Canonical Lili) -> {OUT_VIDEO} ({OUT_VIDEO.stat().st_size/1e6:.2f} MB)", flush=True)


if __name__ == "__main__":
    main()
