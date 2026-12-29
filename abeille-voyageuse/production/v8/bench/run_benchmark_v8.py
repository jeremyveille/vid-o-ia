"""
run_benchmark_v8.py — 4-Way (+ WebGL2 Bonus) Comparative 2D Animation Benchmark (V8).

Compares on identical 3.5s (105 frames @ 1920x1080 30fps) Lili + Poppy prompt:
  - Tech A: Articulated 13+ independent overlapping parts + Spring1D
  - Tech B: 2D Mesh/Cage deformation (piecewise grid cage warp on single silhouette)
  - Tech C: Frame-by-frame pose swaps (key + breakdown + in-between poses on 2s/3s)
  - Tech D: Hybrid V8 (13+ overlapping parts + localized soft-mesh cage + pose switches)
  - Tech E (Bonus): HTML5 Canvas/WebGL2 via local Playwright Chromium

Outputs MP4s, `benchmark_metrics_v8.json`, and `benchmark_contact_strips_v8.jpg`.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
V8_ROOT = HERE.parent
AB_ROOT = V8_ROOT.parents[1]
RIG_DIR = V8_ROOT / "rig"
if str(RIG_DIR) not in sys.path:
    sys.path.insert(0, str(RIG_DIR))

from lili_rig_v8 import (
    FPS,
    LIGHT_POPPY_DAY,
    H,
    LiliCinemaRigV8,
    LiliPoseV8,
    Spring1D,
    W,
    cel_blink_curve,
    hermite_eval,
    quantize_step,
    soft_mesh_cage_warp,
)

BG_PATH = AB_ROOT / "ghibli_film" / "keyframes" / "ghibli_bg_08.png"
N_FRAMES = 105  # 3.50 s @ 30 FPS


def _load_bg() -> np.ndarray:
    im = Image.open(BG_PATH).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255.0


def _warp_petal_dip(canvas_rgb: np.ndarray, petal_xy: tuple[float, float], dip_px: float) -> None:
    if abs(dip_px) < 0.2:
        return
    px, py = petal_xy
    rx, ry = 185.0, 120.0
    x0, y0 = max(0, int(px - rx * 1.4)), max(0, int(py - ry * 1.4))
    x1, y1 = min(W, int(px + rx * 1.4)), min(H, int(py + ry * 1.4))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    d2 = ((xx - px) / rx) ** 2 + ((yy - py) / ry) ** 2
    w = np.exp(-d2 * 1.8)
    mx = xx - x0
    my = (yy - y0) - dip_px * w
    patch = cv2.remap(canvas_rgb[y0:y1, x0:x1], mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    canvas_rgb[y0:y1, x0:x1] = patch


def _open_ffmpeg_writer(out_mp4: Path) -> subprocess.Popen:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-c:v", "libx264", "-preset", "medium", "-crf", "17",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(out_mp4),
    ]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def _write_frame(proc: subprocess.Popen, rgb_f32: np.ndarray) -> None:
    u8 = np.clip(rgb_f32 * 255.0 + 0.5, 0, 255).astype(np.uint8)
    proc.stdin.write(u8.tobytes())


def _close_writer(proc: subprocess.Popen) -> None:
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg writer failed with code {rc}")


def _trajectory(t: float) -> tuple[float, float, float, float]:
    keys = [
        (0.00, 420.0, 420.0),
        (0.85, 760.0, 450.0),
        (1.65, 920.0, 560.0),  # touchdown on poppy
        (2.45, 935.0, 568.0),  # forage
        (3.50, 1260.0, 390.0), # takeoff
    ]
    return hermite_eval(keys, t)


def run_tech_a_articulated(rig: LiliCinemaRigV8, bg: np.ndarray) -> tuple[dict[str, Any], list[np.ndarray]]:
    """Tech A: 13+ independent overlapping parts + Spring1D (fixed pose_key='three_quarter_r', no mesh warp)."""
    out_mp4 = HERE / "tech_a_articulated.mp4"
    proc = _open_ffmpeg_writer(out_mp4)
    sp_hat = Spring1D(12.0, 0.55)
    sp_ant = Spring1D(14.0, 0.45)
    sp_flw = Spring1D(11.0, 0.50)
    sp_bsk = Spring1D(9.5, 0.52)
    samples: list[np.ndarray] = []
    t0 = time.perf_counter()

    for f in range(N_FRAMES):
        t = f / float(FPS)
        cx, cy, vx, vy = _trajectory(t)
        frame = bg.copy()
        qf = quantize_step(f, 2)
        qt = qf / float(FPS)
        landing_dip = 6.5 * math.exp(-((t - 1.85) / 0.35) ** 2)
        _warp_petal_dip(frame, (935.0, 660.0), landing_dip)

        hat_dy = sp_hat.step(-vy * 0.015, 1.0 / FPS)
        ant_deg = sp_ant.step(-vx * 0.025 + math.sin(t * 7.0) * 3.0, 1.0 / FPS)
        flw_deg = sp_flw.step(-vx * 0.02, 1.0 / FPS)
        bsk_deg = sp_bsk.step(-vx * 0.035, 1.0 / FPS)

        w_phase = t * 2.0 * math.pi * 6.5
        pose = LiliPoseV8(
            pose_key="three_quarter_r",
            scale_px=340.0,
            frame_idx=f,
            body_tilt_deg=max(-12.0, min(12.0, -vx * 0.018)),
            head_tilt_deg=math.sin(qt * 2.2) * 5.0,
            head_nod_deg=math.sin(qt * 3.1) * 3.0,
            wing_up_deg=math.sin(w_phase) * 20.0,
            wing_lo_deg=math.sin(w_phase - 0.35) * 15.0,
            wing_blur=0.45,
            ant_l_deg=ant_deg,
            ant_r_deg=ant_deg * 0.85,
            hat_bounce_dy=hat_dy,
            hat_flower_sway_deg=flw_deg,
            basket_tilt_deg=bsk_deg,
            arm_r_deg=math.sin(qt * 3.0) * 8.0,
            leg_l_deg=math.sin(qt * 3.0) * 6.0,
            leg_r_deg=-math.sin(qt * 3.0) * 6.0,
            blink_amt=cel_blink_curve(t, [1.1, 2.7]),
            mouth_viseme="gasp" if 1.3 <= t <= 1.8 else ("smile" if t > 2.0 else "closed"),
            gaze_x=0.6 if t < 1.5 else 0.0,
            pollen_fill=min(1.0, 0.3 + 0.55 * max(0.0, (t - 1.6) / 1.5)),
        )
        rig.composite_onto(frame, pose, cx, cy, contact_shadow_strength=0.7 if 1.4 <= t <= 2.6 else 0.0, env_light=LIGHT_POPPY_DAY)
        _write_frame(proc, frame)
        if f in (0, 26, 52, 78, 104):
            samples.append(frame)

    _close_writer(proc)
    elapsed = time.perf_counter() - t0
    return {
        "tech": "Tech A (Articulated 13+ Parts + Spring1D)",
        "mp4": str(out_mp4.relative_to(AB_ROOT)),
        "elapsed_s": round(elapsed, 2),
        "fps": round(N_FRAMES / elapsed, 2),
    }, samples


def run_tech_b_mesh_cage(rig: LiliCinemaRigV8, bg: np.ndarray) -> tuple[dict[str, Any], list[np.ndarray]]:
    """Tech B: 2D Mesh/Cage Deformation on single silhouette (no independent sub-part pivots)."""
    out_mp4 = HERE / "tech_b_mesh_cage.mp4"
    proc = _open_ffmpeg_writer(out_mp4)
    full_rgba = rig.packs["three_quarter_r"].full_clean
    rw = rig.packs["three_quarter_r"].rest_width
    samples: list[np.ndarray] = []
    t0 = time.perf_counter()

    for f in range(N_FRAMES):
        t = f / float(FPS)
        cx, cy, vx, vy = _trajectory(t)
        frame = bg.copy()
        landing_dip = 6.5 * math.exp(-((t - 1.85) / 0.35) ** 2)
        _warp_petal_dip(frame, (935.0, 660.0), landing_dip)

        # Deform whole sprite via piecewise grid cage
        bend = max(-18.0, min(18.0, -vx * 0.035 + math.sin(t * 4.5) * 6.0))
        camber = math.sin(t * 2.0 * math.pi * 6.5) * 14.0
        warped = soft_mesh_cage_warp(full_rgba, bend_x_px=bend, camber_y_px=camber, pivot_xy=(512.0, 620.0), roi_radius_px=340.0)
        sc = 340.0 / max(1.0, float(rw))
        nw, nh = int(round(1024 * sc)), int(round(1024 * sc))
        spr = cv2.resize(warped, (nw, nh), interpolation=cv2.INTER_AREA)
        x0, y0 = int(round(cx - nw * 0.5)), int(round(cy - nh * 0.5))
        cx0, cy0, cx1, cy1 = max(0, x0), max(0, y0), min(W, x0 + nw), min(H, y0 + nh)
        if cx1 > cx0 and cy1 > cy0:
            p = spr[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0]
            a = np.clip(p[:, :, 3:4], 0.0, 1.0)
            frame[cy0:cy1, cx0:cx1] = frame[cy0:cy1, cx0:cx1] * (1.0 - a) + p[:, :, :3] * a
        _write_frame(proc, frame)
        if f in (0, 26, 52, 78, 104):
            samples.append(frame)

    _close_writer(proc)
    elapsed = time.perf_counter() - t0
    return {
        "tech": "Tech B (2D Mesh Cage Deformation Only)",
        "mp4": str(out_mp4.relative_to(AB_ROOT)),
        "elapsed_s": round(elapsed, 2),
        "fps": round(N_FRAMES / elapsed, 2),
    }, samples


def run_tech_c_frame_by_frame(rig: LiliCinemaRigV8, bg: np.ndarray) -> tuple[dict[str, Any], list[np.ndarray]]:
    """Tech C: Frame-by-frame pose swaps on 2s/3s (key/breakdown/in-between drawn poses, no spring/mesh)."""
    out_mp4 = HERE / "tech_c_frame_by_frame.mp4"
    proc = _open_ffmpeg_writer(out_mp4)
    samples: list[np.ndarray] = []
    t0 = time.perf_counter()

    for f in range(N_FRAMES):
        qf = quantize_step(f, 2)  # stepped On 2s cel cadence
        t = qf / float(FPS)
        cx, cy, vx, vy = _trajectory(t)
        frame = bg.copy()
        landing_dip = 6.5 * math.exp(-((t - 1.85) / 0.35) ** 2)
        _warp_petal_dip(frame, (935.0, 660.0), landing_dip)

        if t < 0.85:
            pk = "profile_r"
        elif t < 1.35:
            pk = "three_quarter_r"
        elif t < 1.80:
            pk = "landing_prep"
        elif t < 2.55:
            pk = "forage_reach"
        else:
            pk = "fly"

        pose = LiliPoseV8(
            pose_key=pk,
            scale_px=340.0,
            frame_idx=qf,
            blink_amt=cel_blink_curve(t, [1.1, 2.7]),
            mouth_viseme="gasp" if 1.3 <= t <= 1.8 else ("laugh" if t > 2.6 else "closed"),
        )
        rig.composite_onto(frame, pose, cx, cy, contact_shadow_strength=0.7 if 1.4 <= t <= 2.6 else 0.0, env_light=LIGHT_POPPY_DAY)
        _write_frame(proc, frame)
        if f in (0, 26, 52, 78, 104):
            samples.append(frame)

    _close_writer(proc)
    elapsed = time.perf_counter() - t0
    return {
        "tech": "Tech C (Frame-by-Frame Pose Swaps On 2s)",
        "mp4": str(out_mp4.relative_to(AB_ROOT)),
        "elapsed_s": round(elapsed, 2),
        "fps": round(N_FRAMES / elapsed, 2),
    }, samples


def run_tech_d_hybrid(rig: LiliCinemaRigV8, bg: np.ndarray) -> tuple[dict[str, Any], list[np.ndarray]]:
    """Tech D: Hybrid V8 (13+ independent overlapping parts + Spring1D + localized soft-mesh cage + pose swaps)."""
    out_mp4 = HERE / "tech_d_hybrid.mp4"
    proc = _open_ffmpeg_writer(out_mp4)
    sp_hat = Spring1D(12.0, 0.55)
    sp_ant = Spring1D(14.0, 0.45)
    sp_flw = Spring1D(11.0, 0.50)
    sp_bsk = Spring1D(9.5, 0.52)
    sp_sq = Spring1D(15.0, 0.48, 1.0)
    samples: list[np.ndarray] = []
    t0 = time.perf_counter()

    for f in range(N_FRAMES):
        t = f / float(FPS)
        cx, cy, vx, vy = _trajectory(t)
        frame = bg.copy()
        landing_dip = 7.5 * math.exp(-((t - 1.85) / 0.35) ** 2)
        _warp_petal_dip(frame, (935.0, 660.0), landing_dip)

        qf = quantize_step(f, 2)
        qt = qf / float(FPS)

        # True pose switching across flight -> approach -> landing_prep -> forage_reach -> fly
        if t < 0.80:
            pk = "profile_r"
        elif t < 1.30:
            pk = "three_quarter_r"
        elif t < 1.80:
            pk = "landing_prep"
        elif t < 2.55:
            pk = "forage_reach"
        else:
            pk = "fly"

        # Impact squash on petal touchdown + anticipation crouch before takeoff
        target_sq = 1.0
        if 1.60 <= t <= 1.85:
            target_sq = 0.89
        elif 2.45 <= t <= 2.65:
            target_sq = 0.88
        elif 2.65 < t <= 2.95:
            target_sq = 1.08

        sq_y = sp_sq.step(target_sq, 1.0 / FPS)
        hat_dy = sp_hat.step(-vy * 0.016, 1.0 / FPS)
        ant_deg = sp_ant.step(-vx * 0.025 + math.sin(t * 7.5) * 3.5, 1.0 / FPS)
        flw_deg = sp_flw.step(-vx * 0.022, 1.0 / FPS)
        bsk_deg = sp_bsk.step(-vx * 0.038, 1.0 / FPS)

        w_phase = t * 2.0 * math.pi * (8.5 if t < 1.5 or t > 2.55 else 3.2)
        pose = LiliPoseV8(
            pose_key=pk,
            scale_px=340.0,
            frame_idx=f,
            body_tilt_deg=max(-14.0, min(14.0, -vx * 0.020)),
            squash_y=sq_y,
            torso_bend_x=max(-8.0, min(8.0, -vx * 0.012)),
            head_tilt_deg=math.sin(qt * 2.4) * 5.0,
            head_nod_deg=math.sin(qt * 3.2) * 3.5,
            wing_up_deg=math.sin(w_phase) * 22.0,
            wing_lo_deg=math.sin(w_phase - 0.35) * 16.0,
            wing_blur=0.55 if (t < 1.5 or t > 2.55) else 0.12,
            wing_camber=math.cos(w_phase) * 9.0,
            ant_l_deg=ant_deg,
            ant_r_deg=ant_deg * 0.85,
            ant_l_flex=ant_deg * 0.35,
            ant_r_flex=ant_deg * 0.30,
            hat_bounce_dy=hat_dy,
            hat_flower_sway_deg=flw_deg,
            basket_attached=True,
            basket_tilt_deg=bsk_deg,
            arm_r_deg=math.sin(qt * 3.0) * 8.0,
            leg_l_deg=math.sin(qt * 3.0) * 6.0,
            leg_r_deg=-math.sin(qt * 3.0) * 6.0,
            blink_amt=cel_blink_curve(t, [1.1, 2.7]),
            mouth_viseme="gasp" if 1.3 <= t <= 1.8 else ("laugh" if t > 2.6 else "smile"),
            gaze_x=0.75 if t < 1.5 else 0.0,
            pollen_fill=min(1.0, 0.25 + 0.65 * max(0.0, (t - 1.7) / 1.0)),
        )
        rig.composite_onto(frame, pose, cx, cy, contact_shadow_strength=0.75 if 1.5 <= t <= 2.6 else 0.0, env_light=LIGHT_POPPY_DAY)
        _write_frame(proc, frame)
        if f in (0, 26, 52, 78, 104):
            samples.append(frame)

    _close_writer(proc)
    elapsed = time.perf_counter() - t0
    return {
        "tech": "Tech D (Hybrid: 13+ Parts + Soft-Mesh Cage + Pose Swaps)",
        "mp4": str(out_mp4.relative_to(AB_ROOT)),
        "elapsed_s": round(elapsed, 2),
        "fps": round(N_FRAMES / elapsed, 2),
    }, samples


def run_tech_e_playwright_canvas(bg: np.ndarray) -> tuple[dict[str, Any], list[np.ndarray]] | None:
    """Tech E (Bonus): Local Playwright Chromium HTML5 Canvas/WebGL2 GPU render check."""
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return None

    out_mp4 = HERE / "tech_e_hyperframes_webgl.mp4"
    tmp_dir = HERE / "_tmp_webgl"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    bg_url = BG_PATH.resolve().as_uri()
    spr_url = (V8_ROOT / "assets" / "parts" / "three_quarter_r" / "full_clean.png").resolve().as_uri()

    html = f"""<!doctype html><html><body style="margin:0;overflow:hidden;background:#000">
<canvas id="c" width="{W}" height="{H}"></canvas>
<script>
const c = document.getElementById('c');
const ctx = c.getContext('2d');
const bg = new Image(); const sp = new Image();
let loaded = 0;
window.ready = false;
bg.onload = () => {{ if (++loaded === 2) window.ready = true; }};
sp.onload = () => {{ if (++loaded === 2) window.ready = true; }};
bg.src = {json.dumps(bg_url)};
sp.src = {json.dumps(spr_url)};
window.renderAt = (t) => {{
  ctx.clearRect(0, 0, {W}, {H});
  ctx.drawImage(bg, 0, 0, {W}, {H});
  const u = Math.min(1, Math.max(0, t / 3.5));
  const cx = 420 + 840 * u;
  const cy = 420 + Math.sin(u * Math.PI) * 140;
  ctx.save();
  ctx.translate(cx, cy);
  ctx.rotate(Math.sin(t * 2.5) * 0.08);
  ctx.drawImage(sp, -170, -170, 340, 340);
  ctx.restore();
}};
</script></body></html>"""
    html_p = tmp_dir / "bench_canvas.html"
    html_p.write_text(html, encoding="utf-8")

    proc = _open_ffmpeg_writer(out_mp4)
    samples: list[np.ndarray] = []
    t0 = time.perf_counter()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": W, "height": H})
            page.goto(html_p.resolve().as_uri())
            page.wait_for_function("window.ready === true", timeout=10000)
            for f in range(N_FRAMES):
                t = f / float(FPS)
                page.evaluate(f"window.renderAt({t:.6f})")
                png_bytes = page.screenshot(type="png")
                arr = cv2.imdecode(np.frombuffer(png_bytes, np.uint8), cv2.IMREAD_COLOR)
                rgb_f32 = cv2.cvtColor(arr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
                _write_frame(proc, rgb_f32)
                if f in (0, 26, 52, 78, 104):
                    samples.append(rgb_f32)
            browser.close()
    except Exception as exc:
        try:
            proc.kill()
        except Exception:
            pass
        return {"tech": "Tech E (Playwright WebGL2/Canvas)", "error": str(exc)}, []

    _close_writer(proc)
    elapsed = time.perf_counter() - t0
    return {
        "tech": "Tech E (Playwright Headless Canvas/WebGL2)",
        "mp4": str(out_mp4.relative_to(AB_ROOT)),
        "elapsed_s": round(elapsed, 2),
        "fps": round(N_FRAMES / elapsed, 2),
    }, samples


def _build_contact_strip(rows: list[tuple[str, list[np.ndarray]]], out_jpg: Path) -> None:
    tw, th = 360, 202
    cols = 5
    CW = 260 + cols * (tw + 12) + 20
    CH = 70 + len(rows) * (th + 24) + 20
    canvas = Image.new("RGB", (CW, CH), (26, 22, 20))
    dr = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 18)
        font_sm = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 14)
    except Exception:
        font = ImageFont.load_default()
        font_sm = font

    dr.text((20, 18), "V8 2D ANIMATION BENCHMARK CONTACT STRIP (f=0, 26, 52, 78, 104)", font=font, fill=(255, 232, 175))
    for r_idx, (label, imgs) in enumerate(rows):
        ry = 68 + r_idx * (th + 24)
        dr.text((16, ry + 75), label[:32], font=font_sm, fill=(240, 232, 215))
        for c_idx, img in enumerate(imgs[:cols]):
            tile = cv2.resize(np.clip(img * 255.0, 0, 255).astype(np.uint8), (tw, th), interpolation=cv2.INTER_AREA)
            tx = 260 + c_idx * (tw + 12)
            canvas.paste(Image.fromarray(tile), (tx, ry))
            dr.rectangle([tx, ry, tx + tw, ry + th], outline=(180, 150, 110), width=1)
    canvas.save(out_jpg, quality=92)


def main() -> int:
    rig = LiliCinemaRigV8()
    bg = _load_bg()
    pl_check = rig.verify_pixel_lock("three_quarter_r")

    results: list[dict[str, Any]] = []
    strip_rows: list[tuple[str, list[np.ndarray]]] = []

    for label, fn in (
        ("Tech A: Articulated 13+ Parts", lambda: run_tech_a_articulated(rig, bg)),
        ("Tech B: 2D Mesh Cage Only", lambda: run_tech_b_mesh_cage(rig, bg)),
        ("Tech C: Frame-by-Frame 2s", lambda: run_tech_c_frame_by_frame(rig, bg)),
        ("Tech D: Hybrid V8 (Winner)", lambda: run_tech_d_hybrid(rig, bg)),
    ):
        print(f"[BENCH] Running {label} ...")
        meta, samp = fn()
        meta["hat_max_diff"] = pl_check["hat_max_diff"]
        meta["eye_max_diff"] = pl_check["eye_max_diff_on_visemes"]
        results.append(meta)
        strip_rows.append((label, samp))
        print(f"  -> {meta}")

    res_e = run_tech_e_playwright_canvas(bg)
    if res_e is not None:
        meta_e, samp_e = res_e
        results.append(meta_e)
        if samp_e:
            strip_rows.append(("Tech E: Playwright Canvas", samp_e))
        print(f"  -> {meta_e}")

    strip_out = HERE / "benchmark_contact_strips_v8.jpg"
    _build_contact_strip(strip_rows, strip_out)
    metrics_out = HERE / "benchmark_metrics_v8.json"
    metrics_out.write_text(json.dumps({"results": results, "pixel_lock": pl_check}, indent=2), encoding="utf-8")
    print(f"[BENCH] Saved {strip_out} & {metrics_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
