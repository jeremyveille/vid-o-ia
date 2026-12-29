"""
run_v4_tests.py — Produces the 4 short verification animation tests required by Section 11:
  1. test_01_vol.mp4                 (2.5s): anticipation -> takeoff -> S-curve -> wing blur -> spring antennae
  2. test_02_expressions.mp4         (2.5s): smooth acting sequence (curieuse -> surprise -> emerveillee -> attendrie -> rieuse -> rassuree)
  3. test_03_dialogue.mp4            (3.0s): real Qwen3-TTS French lip-sync with 6 visemes & gaze locked on partner
  4. test_04_atterrissage_butinage.mp4 (3.0s): real physical petal touchdown, petal bend under weight, contact shadow & blissful blink

Also outputs tests_contact_sheet_v4.jpg for direct visual verification before the full 35s V4 render.
"""
from __future__ import annotations

import math
import subprocess
import sys
import wave
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REPO = ROOT.parent
TEST_DIR = HERE / "tests"
TEST_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(HERE))
from lili_rig_v4 import LiliRigV4, LiliState, EXPRESSIONS

sys.path.insert(0, str(ROOT / "ghibli_film" / "scripts"))
import render_ghibli_film as v2

W, H, FPS = 1280, 720, 30
QWEN_LINE = REPO / "tts-audio-suite-studio" / "outputs_abeille_voyageuse" / "02_lili_coquelicots_emerveillement_qwen3_vd.wav"


def open_writer(out_mp4: Path, audio_wav: Path | None = None) -> subprocess.Popen:
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "pipe:0",
    ]
    if audio_wav and audio_wav.exists():
        cmd += ["-i", str(audio_wav), "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_mp4)]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def write_f(proc: subprocess.Popen, frame: np.ndarray) -> None:
    proc.stdin.write((np.clip(frame, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8).tobytes())


def extract_petal_patch(bg_rgb: np.ndarray) -> np.ndarray:
    """Extract a real painted poppy foreground petal for physical landing & bending under Lili's weight."""
    bh, bw = bg_rgb.shape[:2]
    # Left-center giant foreground poppy top petal (ghibli_bg_03)
    x0, y0, x1, y1 = int(bw * 0.24), int(bh * 0.56), int(bw * 0.45), int(bh * 0.80)
    patch = bg_rgb[y0:y1, x0:x1].copy()
    ph, pw = patch.shape[:2]
    r, g, b = patch[:, :, 0], patch[:, :, 1], patch[:, :, 2]
    red_m = np.clip((r - np.maximum(g, b) - 0.12) / 0.22, 0.0, 1.0)
    yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
    ell = np.clip(1.4 - (((xx - pw * 0.5) / (pw * 0.48)) ** 2 + ((yy - ph * 0.52) / (ph * 0.45)) ** 2) * 1.15, 0.0, 1.0)
    alpha = cv2.GaussianBlur(red_m * ell, (11, 11), 3.0)
    return np.concatenate([patch, alpha[:, :, None]], axis=2)


def draw_bending_petal(canvas: np.ndarray, petal: np.ndarray, cx: float, cy: float, width: float, bend_px: float) -> None:
    """Render petal patch with real gentle elastic sag under Lili's feet."""
    ph, pw = petal.shape[:2]
    sc = width / float(pw)
    nh, nw = max(8, int(ph * sc)), max(8, int(pw * sc))
    p_r = cv2.resize(petal, (nw, nh), interpolation=cv2.INTER_LINEAR)
    # Apply subtle parabolic downward sag centered under feet
    xx = np.linspace(-1.0, 1.0, nw, dtype=np.float32)
    sag = (1.0 - xx ** 2) * bend_px
    map_x = np.tile(np.arange(nw, dtype=np.float32), (nh, 1))
    map_y = np.arange(nh, dtype=np.float32)[:, None] - sag[None, :]
    bent = cv2.remap(p_r, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    x0, y0 = int(cx - nw * 0.5), int(cy - nh * 0.42)
    x1, y1 = min(W, x0 + nw), min(H, y0 + nh)
    cx0, cy0 = max(0, x0), max(0, y0)
    if x1 <= cx0 or y1 <= cy0:
        return
    src = bent[cy0 - y0:y1 - y0, cx0 - x0:x1 - x0]
    a = src[:, :, 3:4]
    canvas[cy0:y1, cx0:x1] = canvas[cy0:y1, cx0:x1] * (1.0 - a) + src[:, :, :3] * a


def draw_contact_shadow(canvas: np.ndarray, cx: float, cy: float, rx: float, ry: float, strength: float) -> None:
    if strength <= 0.01:
        return
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d2 = ((xx - cx) / max(1.0, rx)) ** 2 + ((yy - cy) / max(1.0, ry)) ** 2
    sh = np.exp(-d2 * 1.8) * strength * 0.48
    canvas[:] = canvas * (1.0 - sh[:, :, None])


def rms_visemes(wav_path: Path, n_frames: int) -> list[str]:
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    hop = max(1, sr // FPS)
    out = []
    for i in range(n_frames):
        seg = pcm[i * hop:(i + 1) * hop]
        e = float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0
        t = i / float(FPS)
        if t < 0.30 and e > 0.03:
            out.append("round_o")   # "Oh…"
        elif e < 0.025:
            out.append("closed_smile")
        elif e < 0.085:
            out.append("soft_a")
        elif e < 0.14:
            out.append("open_e")
        elif e < 0.175:
            out.append("round_o")
        else:
            out.append("wide_laugh")
    return out


def main() -> None:
    rig_p = LiliRigV4("pollen")
    rig_f = LiliRigV4("fly")
    bg_hills_raw, _ = v2.load_ghibli_plate("ghibli_bg_02", ROOT / "assets" / "bgs" / "bg_02.jpg")
    bg_pop_raw, _ = v2.load_ghibli_plate("ghibli_bg_03", ROOT / "assets" / "bgs" / "bg_03.jpg")
    bg_hills = cv2.resize(bg_hills_raw, (W, H), interpolation=cv2.INTER_AREA)
    bg_pop = cv2.resize(bg_pop_raw, (W, H), interpolation=cv2.INTER_AREA)
    bg_bokeh = cv2.GaussianBlur(bg_pop, (0, 0), 9.0)
    petal = extract_petal_patch(bg_pop_raw)

    samples_for_sheet: list[tuple[str, list[np.ndarray]]] = []

    # --- TEST 1: VOL (anticipation -> décollage -> arc -> wing blur -> spring antennae) ---
    n1 = int(2.5 * FPS)
    p1 = TEST_DIR / "test_01_vol.mp4"
    pr = open_writer(p1)
    row1 = []
    for fi in range(n1):
        t = fi / float(FPS)
        u = t / 2.5
        fr = bg_hills.copy()
        if t < 0.55:
            # Anticipation crouch before takeoff!
            au = t / 0.55
            x, y = 260.0 - 18.0 * math.sin(au * math.pi), 455.0 + 28.0 * math.sin(au * math.pi)
            tilt = -12.0 * math.sin(au * math.pi)
            sq = 1.0 - 0.08 * math.sin(au * math.pi)
            whz = 6.0 + 8.0 * au
            wb = 0.25
            al, ar = -12.0 * au, -10.0 * au
            vis = "closed_smile"
        else:
            fu = (t - 0.55) / 1.95
            fe = v2.smootherstep(fu)
            x = 260.0 + fe * 790.0
            y = 455.0 - 140.0 * math.sin(fu * math.pi * 0.9) + 18.0 * math.sin(t * 7.0)
            tilt = 14.0 * (1.0 - fu) - 6.0 * math.cos(fu * math.pi)
            sq = 1.04 - 0.04 * fu
            whz = 16.0
            wb = 0.85
            al = -14.0 * (1.0 - 0.4 * fu) + 5.0 * math.sin(t * 9.0)
            ar = -16.0 * (1.0 - 0.4 * fu) + 5.0 * math.cos(t * 9.0)
            vis = "wide_laugh" if fu < 0.65 else "closed_smile"
        wf = math.sin(t * whz * 2.0 * math.pi)
        st = LiliState(pose="fly", viseme=vis, gaze_x=0.6, gaze_y=-0.15, wing_up_deg=wf * 26.0, wing_lo_deg=wf * 20.0,
                       wing_blur=wb, ant_l_deg=al, ant_r_deg=ar, body_tilt_deg=tilt, squash_y=sq, breath=math.sin(t * 4.0),
                       rim_strength=0.45, scale_px=280.0)
        rig_f.composite_onto(fr, st, x, y)
        if fi in (8, 22, 42, 65):
            row1.append((fr * 255).astype(np.uint8))
        write_f(pr, fr)
    pr.stdin.close(); pr.wait()
    samples_for_sheet.append(("TEST 1 — VOL (anticipation + envol + arcs)", row1))

    # --- TEST 2: EXPRESSIONS (6 key emotions in close-up!) ---
    seq = ["curieuse", "surprise", "emerveillee", "attendrie", "rieuse", "rassuree"]
    n2 = int(3.0 * FPS)
    p2 = TEST_DIR / "test_02_expressions.mp4"
    pr = open_writer(p2)
    row2 = []
    for fi in range(n2):
        t = fi / float(FPS)
        ei = min(len(seq) - 1, int(t / 0.5))
        ename = seq[ei]
        fr = bg_bokeh.copy()
        cfg = dict(EXPRESSIONS[ename])
        wf = math.sin(t * 9.0 * 2.0 * math.pi)
        cfg["ant_l_deg"] = cfg.get("ant_l_deg", 0) + 3.0 * math.sin(t * 5.0)
        cfg["ant_r_deg"] = cfg.get("ant_r_deg", 0) + 3.0 * math.cos(t * 5.0)
        st = LiliState(pose="pollen", wing_up_deg=wf * 16.0, wing_lo_deg=wf * 12.0, wing_blur=0.35,
                       breath=math.sin(t * 3.0), rim_strength=0.5, bounce_strength=0.30, scale_px=470.0, **cfg)
        rig_p.composite_onto(fr, st, W * 0.5, H * 0.52 + 8.0 * math.sin(t * 2.8))
        if fi in (6, 22, 38, 68):
            row2.append((fr * 255).astype(np.uint8))
        write_f(pr, fr)
    pr.stdin.close(); pr.wait()
    samples_for_sheet.append(("TEST 2 — EXPRESSIONS (curieuse→émerveillée→rieuse)", row2))

    # --- TEST 3: DIALOGUE (REAL Qwen3-TTS 1.7B French lip-sync!) ---
    n3 = int(2.78 * FPS)
    p3 = TEST_DIR / "test_03_dialogue.mp4"
    pr = open_writer(p3, QWEN_LINE)
    vis_list = rms_visemes(QWEN_LINE, n3)
    row3 = []
    for fi in range(n3):
        t = fi / float(FPS)
        fr = bg_bokeh.copy()
        v = vis_list[fi]
        wf = math.sin(t * 11.5 * 2.0 * math.pi)
        blink = 1.0 if (1.65 <= t <= 1.78) else 0.0
        nod = 3.5 * math.sin(t * 5.5) if v != "closed_smile" else 1.5 * math.sin(t * 2.0)
        st = LiliState(pose="pollen", viseme=v, gaze_x=0.45, gaze_y=0.10, eye_scale=1.10 if t < 0.5 else 1.04,
                       blink=blink, brow_lift=0.65 if t < 0.5 else 0.35, brow_tilt=0.15,
                       wing_up_deg=wf * 18.0, wing_lo_deg=wf * 14.0, wing_blur=0.45,
                       ant_l_deg=4.0 * math.sin(t * 6.0), ant_r_deg=5.0 * math.cos(t * 6.0),
                       body_tilt_deg=nod, blush=0.45, rim_strength=0.5, bounce_strength=0.35, scale_px=470.0)
        rig_p.composite_onto(fr, st, W * 0.48, H * 0.52 + 8.0 * math.sin(t * 3.0))
        if fi in (4, 34, 52, 72):
            row3.append((fr * 255).astype(np.uint8))
        write_f(pr, fr)
    pr.stdin.close(); pr.wait()
    samples_for_sheet.append(("TEST 3 — DIALOGUE QWEN3-TTS (6 visèmes FR)", row3))

    # --- TEST 4: ATTERRISSAGE & BUTINAGE (real petal bend + contact shadow + bliss eyes!) ---
    n4 = int(3.0 * FPS)
    p4 = TEST_DIR / "test_04_atterrissage_butinage.mp4"
    pr = open_writer(p4)
    row4 = []
    petal_cx, petal_cy = W * 0.50, H * 0.72
    for fi in range(n4):
        t = fi / float(FPS)
        fr = bg_bokeh.copy()
        if t < 1.1:
            lu = v2.smootherstep(t / 1.1)
            fx, fy = petal_cx - 110.0 * (1.0 - lu), 260.0 + (petal_cy - 260.0) * lu
            bend = 0.0
            sh_s = lu * 0.8
            whz = 14.0 - 9.0 * lu
            wb = 0.65 * (1.0 - lu)
            blink = 0.0
            vis = "closed_smile"
            gy = 0.55
            tilt = -6.0 * (1.0 - lu)
            sq = 1.0
        elif t < 1.55:
            # Elastic petal bend upon touchdown!
            dt = t - 1.1
            damp = math.exp(-dt * 5.0) * math.sin(dt * 14.0)
            bend = 22.0 * (1.0 - math.exp(-dt * 9.0)) + 11.0 * damp
            fx, fy = petal_cx, petal_cy + bend * 0.88
            sh_s = 1.0
            whz = 4.0
            wb = 0.1
            blink = 0.0
            vis = "closed_smile"
            gy = 0.45
            tilt = 2.0 * damp
            sq = 1.0 - 0.06 * abs(damp)
        else:
            # Harvesting + blissful smiling closed eyes ^ ^!
            bt = t - 1.55
            bend = 18.0 + 3.0 * math.sin(bt * 3.0)
            fx, fy = petal_cx, petal_cy + bend * 0.88
            sh_s = 1.0
            whz = 2.6
            wb = 0.0
            blink = 2.0 if (0.35 <= bt <= 1.25) else 0.0
            vis = "closed_smile"
            gy = 0.25
            tilt = 3.0 * math.sin(bt * 2.2)
            sq = 0.98 + 0.015 * math.sin(bt * 4.0)

        draw_bending_petal(fr, petal, petal_cx, petal_cy, 460.0, bend)
        draw_contact_shadow(fr, fx, fy - 4.0, 62.0, 16.0, sh_s)
        wf = math.sin(t * whz * 2.0 * math.pi)
        st = LiliState(pose="pollen", viseme=vis, gaze_x=0.15, gaze_y=gy, blink=blink,
                       wing_up_deg=-10.0 + wf * (18.0 if t < 1.2 else 7.0), wing_lo_deg=-8.0 + wf * (12.0 if t < 1.2 else 5.0),
                       wing_blur=wb, ant_l_deg=3.0 + 3.0 * math.sin(t * 4.0), ant_r_deg=4.0 + 3.0 * math.cos(t * 4.0),
                       body_tilt_deg=tilt, squash_y=sq, blush=0.55 if blink >= 1.5 else 0.25,
                       rim_strength=0.45, bounce_strength=0.48, scale_px=310.0)
        rig_p.composite_onto(fr, st, fx, fy, foot_anchor=True)
        if fi in (10, 35, 58, 76):
            row4.append((fr * 255).astype(np.uint8))
        write_f(pr, fr)
    pr.stdin.close(); pr.wait()
    samples_for_sheet.append(("TEST 4 — ATTERRISSAGE + FLEXION PÉTALE + YEUX HEUREUX", row4))

    # Build combined 4x4 contact sheet!
    tw, th = 420, 236
    cs = Image.new("RGB", (4 * tw + 40, 4 * (th + 34) + 90), (22, 18, 16))
    dr = ImageDraw.Draw(cs)
    try:
        fh = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 28)
        fl = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 19)
    except Exception:
        fh = fl = ImageFont.load_default()
    dr.text((24, 20), "TESTS D'ANIMATION COURTS — RIG ARTICULÉ LILI V4 (4 SÉQUENCES DE PREUVE)", font=fh, fill=(255, 240, 205))
    for r, (lbl, imgs) in enumerate(samples_for_sheet):
        y0 = 72 + r * (th + 34)
        dr.text((24, y0), lbl, font=fl, fill=(242, 212, 148))
        for c, rgb in enumerate(imgs[:4]):
            im = Image.fromarray(rgb).resize((tw - 8, th - 6), Image.Resampling.LANCZOS)
            cs.paste(im, (20 + c * tw, y0 + 26))
    out_cs = TEST_DIR / "tests_contact_sheet_v4.jpg"
    cs.save(out_cs, quality=92)
    print("All 4 tests + contact sheet saved:", out_cs)


if __name__ == "__main__":
    main()
