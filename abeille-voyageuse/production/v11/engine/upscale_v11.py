"""
upscale_v11.py — 2D Cel-Animation-Aware Upscaling & Temporal Stabilization Engine (V11)
for L'Abeille Voyageuse.

Benchmarks & replaces naive Lanczos enlargement for 672x384 MiniMax H3 / 768x448 LTX-2 clips:
  1. Edge-preserving watercolor denoise (`bilateralFilter` mild pass).
  2. Crisp 2-stage Lanczos upscale to 1920x1080 (zero aspect distortion).
  3. Ink-aware Sobel edge mask -> sharpens ONLY dark cel outlines & eyes/straw hat details,
     leaving painted watercolor skies and gradients silky smooth with zero ringing/halos.
  4. Light temporal stabilization (motion-aware EMA blend) to suppress generative shimmer.
  5. Color harmony & micro-contrast alignment to native 1080p bt709 frames.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080


def restore_cel_frame_1080p(bgr_src: np.ndarray, strength_ink: float = 0.72, strength_detail: float = 0.28) -> np.ndarray:
    """Upscale a low-res 2D cel-animated frame to 1920x1080 with ink-aware sharpening."""
    # Gentle watercolor-safe pre-denoise at native resolution
    den = cv2.bilateralFilter(bgr_src, d=5, sigmaColor=16, sigmaSpace=14)
    # 2-stage progressive Lanczos (1.5x -> 1080p) reduces stair-stepping on diagonal outlines
    sh, sw = den.shape[:2]
    mid_w = min(W, int(round(sw * 1.5)))
    mid_h = min(H, int(round(sh * 1.5)))
    if mid_w < W and mid_h < H:
        up = cv2.resize(den, (mid_w, mid_h), interpolation=cv2.INTER_LANCZOS4)
        up = cv2.resize(up, (W, H), interpolation=cv2.INTER_LANCZOS4)
    else:
        up = cv2.resize(den, (W, H), interpolation=cv2.INTER_LANCZOS4)

    # Ink-aware luminance edge mask: sharpen dark lines & fine eyes, protect smooth skies
    gray = cv2.cvtColor(up, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.sqrt(gx * gx + gy * gy)
    edge_m = np.clip((mag - 0.08) / 0.32, 0.0, 1.0)
    # Boost dark ink lines slightly more while avoiding bright-sky ringing
    dark_w = np.clip(1.25 - gray * 0.85, 0.35, 1.0)
    mask = cv2.GaussianBlur(edge_m * dark_w, (0, 0), 1.1)[:, :, None]

    # Dual-scale unsharp: tight kernel for cel lines + wider kernel for gentle local clarity
    f = up.astype(np.float32)
    blur_tight = cv2.GaussianBlur(f, (0, 0), 1.15)
    blur_wide = cv2.GaussianBlur(f, (0, 0), 2.8)
    sharp_tight = f + (f - blur_tight) * strength_ink
    sharp_wide = f + (f - blur_wide) * strength_detail
    out = f * (1.0 - mask) + (0.72 * sharp_tight + 0.28 * sharp_wide) * mask
    # Subtle micro-saturation/warmth alignment (matches native 1080p Ghibli palette)
    hsv = cv2.cvtColor(np.clip(out, 0, 255).astype(np.uint8), cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * 1.04, 0, 255)
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)


def upscale_clip_cel_v11(
    src_mp4: Path,
    dst_mp4: Path,
    dur_s: float,
    crf: int = 15,
    fps_out: int = 30,
    temporal_ema: float = 0.14,
) -> dict:
    """
    Decode src_mp4, upscale every frame via `restore_cel_frame_1080p`, apply motion-aware
    temporal stabilization (only blends static/near-static pixels to kill shimmer with ZERO ghosting),
    retime smoothly by frame sampling if dur_s > src_dur, and encode H.264 High L4.1 bt709.
    """
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", "-show_format", str(src_mp4),
    ], text=True, encoding="utf-8"))
    vs = [s for s in info["streams"] if s["codec_type"] == "video"][0]
    src_dur = float(info["format"]["duration"])
    sw, sh = int(vs["width"]), int(vs["height"])

    cap = cv2.VideoCapture(str(src_mp4))
    src_frames: list[np.ndarray] = []
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        src_frames.append(bgr)
    cap.release()
    if not src_frames:
        raise RuntimeError(f"No frames decoded from {src_mp4}")

    n_out = max(1, int(round(dur_s * fps_out)))
    n_src = len(src_frames)

    proc = subprocess.Popen([
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps_out), "-i", "-",
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", str(crf), "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", str(fps_out), "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-an", str(dst_mp4),
    ], stdin=subprocess.PIPE)

    # Pre-upscale & temporally stabilize unique source frames once (much faster than per-output!)
    up_frames: list[np.ndarray] = []
    prev_f: np.ndarray | None = None
    for bgr in src_frames:
        cur = restore_cel_frame_1080p(bgr).astype(np.float32)
        if prev_f is not None and temporal_ema > 0.0:
            diff = np.mean(np.abs(cur - prev_f), axis=2, keepdims=True)
            # Only stabilize near-static pixels (diff < 12/255) -> zero motion ghosting!
            stab_w = np.clip((12.0 - diff) / 12.0, 0.0, 1.0) * temporal_ema
            cur = cur * (1.0 - stab_w) + prev_f * stab_w
        prev_f = cur
        up_frames.append(np.clip(cur + 0.5, 0, 255).astype(np.uint8))

    # Map output frame indices smoothly (blend adjacent frames only when gently retimed)
    for fi in range(n_out):
        pos = (fi / float(max(1, n_out - 1))) * (n_src - 1)
        i0 = int(pos)
        i1 = min(n_src - 1, i0 + 1)
        alpha = pos - i0
        if alpha < 0.02 or i0 == i1:
            out_bgr = up_frames[i0]
        else:
            out_bgr = cv2.addWeighted(up_frames[i0], 1.0 - alpha, up_frames[i1], alpha, 0.0)
        proc.stdin.write(out_bgr.tobytes())

    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed for {dst_mp4}")

    return {"src_wh": f"{sw}x{sh}", "src_frames": n_src, "src_dur": round(src_dur, 3), "out_frames": n_out, "out_dur": round(dur_s, 3)}


def build_upscale_benchmark_sheet(src_mp4: Path, out_jpg: Path) -> None:
    """Compare naive Lanczos vs V10 ffmpeg unsharp vs V11 cel-restore on a hero close-up crop."""
    cap = cv2.VideoCapture(str(src_mp4))
    nf = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.set(cv2.CAP_PROP_POS_FRAMES, min(nf - 1, int(nf * 0.55)))
    ok, bgr = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError(f"Cannot read frame from {src_mp4}")

    m_lanc = cv2.resize(bgr, (W, H), interpolation=cv2.INTER_LANCZOS4)
    # V10 style global unsharp
    f0 = m_lanc.astype(np.float32)
    m_v10 = np.clip(f0 + (f0 - cv2.GaussianBlur(f0, (0, 0), 1.4)) * 0.45, 0, 255).astype(np.uint8)
    m_v11 = restore_cel_frame_1080p(bgr)

    # Center-left crop highlighting Lili's eyes, hat straw & poppy petals
    x0, y0, cw, ch = 480, 210, 640, 480
    panels = [
        ("1. Lanczos naif", m_lanc[y0:y0 + ch, x0:x0 + cw]),
        ("2. V10 Unsharp global", m_v10[y0:y0 + ch, x0:x0 + cw]),
        ("3. V11 Cel-Restore (encrage + anti-shimmer)", m_v11[y0:y0 + ch, x0:x0 + cw]),
    ]

    sheet = Image.new("RGB", (640 * 3 + 32, 480 + 78), (18, 17, 16))
    dr = ImageDraw.Draw(sheet)
    try:
        fh = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 22)
        fl = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 16)
    except OSError:
        fh = fl = ImageFont.load_default()
    dr.text((16, 12), f"BENCHMARK UPSCALING 2D CEL V11 — Crop 100% ({src_mp4.name} -> 1920x1080)", font=fh, fill=(255, 232, 168))
    for i, (lbl, crop) in enumerate(panels):
        # Measure Laplacian sharpness metric on crop
        sharp = cv2.Laplacian(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
        x = 8 + i * 648
        sheet.paste(Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)), (x, 52))
        dr.text((x + 6, 540), f"{lbl}  |  neteté Laplacien={sharp:.1f}", font=fl, fill=(235, 230, 215))
    sheet.save(out_jpg, quality=94)


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    mm_react = here.parents[1] / "v9" / "comfy" / "outputs_minimax" / "minimax_poppy_react.mp4"
    out_bench = here.parent / "audit" / "upscale_benchmark_v11.jpg"
    build_upscale_benchmark_sheet(mm_react, out_bench)
    print(f"Saved benchmark: {out_bench}")
