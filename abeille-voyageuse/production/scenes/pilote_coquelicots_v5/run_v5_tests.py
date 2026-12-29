"""
run_v5_tests.py — Produces all 8 mandatory pre-production verification tests (Section 15):
  TEST A — Restauration du visage original (pollen + fly)
  TEST B — Clignement naturel non-fantôme avec les yeux originaux (3.0s)
  TEST C — Vol horizontal fluide (3.0s, Hermite C2 + ailes 5.5 Hz sans aliasing + antennes ressort)
  TEST D — Changement de direction courbe (3.0s, inclinaison progressive + arc + follow-through)
  TEST E — Vol stationnaire naturel (3.0s, dérive organique non mécanique)
  TEST F — Atterrissage sur un coquelicot (5.0s, décélération douce + contact + flexion élastique)
  TEST G — Expression et dialogue (5.0s, vrai lip-sync Qwen3-TTS avec bouches peintes originales)
  TEST H — Butinage et interaction panier (3.0s, respiration + yeux heureux peints originaux)

Outputs all 8 MP4s + tests_contact_sheet_v5.jpg for direct frame-by-frame visual inspection!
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
from lili_rig_v5 import LiliRigV5, LiliPoseV5, Spring1D, hermite_eval

sys.path.insert(0, str(ROOT / "ghibli_film" / "scripts"))
import render_ghibli_film as v2

W, H, FPS = 1280, 720, 30
QWEN_LINE = REPO / "tts-audio-suite-studio" / "outputs_abeille_voyageuse" / "02_lili_coquelicots_emerveillement_qwen3_vd.wav"


def open_writer(out_mp4: Path, audio_wav: Path | None = None) -> subprocess.Popen:
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "pipe:0"]
    if audio_wav and audio_wav.exists():
        cmd += ["-i", str(audio_wav), "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_mp4)]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def wf(proc: subprocess.Popen, frame: np.ndarray) -> None:
    proc.stdin.write((np.clip(frame, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8).tobytes())


def natural_blink_curve(t: float, centers: list[float]) -> float:
    """Authentic snappy Japanese 2D cel blink: 2f close, 2f hold, 3f open (ZERO ghost fade!)."""
    for c in centers:
        dt = t - c
        if -0.07 <= dt < 0.0:
            return min(1.0, (dt + 0.07) / 0.07)
        elif 0.0 <= dt < 0.075:
            return 1.0
        elif 0.075 <= dt < 0.175:
            return max(0.0, 1.0 - (dt - 0.075) / 0.10)
    return 0.0


def load_lipsync_amp(wav_path: Path, n_frames: int) -> list[float]:
    with wave.open(str(wav_path), "rb") as w_f:
        sr, ch = w_f.getframerate(), w_f.getnchannels()
        pcm = np.frombuffer(w_f.readframes(w_f.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        if ch == 2:
            pcm = pcm.reshape(-1, 2).mean(axis=1)
    hop = max(1, sr // FPS)
    vals = [float(np.sqrt(np.mean(pcm[i * hop:(i + 1) * hop] ** 2))) if i * hop < len(pcm) else 0.0 for i in range(n_frames)]
    mx = max(vals) if vals else 1.0
    # Gentle low-pass smoothing so mouth never chatters frame-to-frame!
    sm = []
    prev = 0.0
    for v in vals:
        nv = min(1.0, v / max(1e-4, mx * 0.62))
        prev = 0.45 * prev + 0.55 * nv
        sm.append(prev)
    return sm


def extract_pure_petal(bg_rgb: np.ndarray) -> np.ndarray:
    bh, bw = bg_rgb.shape[:2]
    x0, y0, x1, y1 = int(bw * 0.72), int(bh * 0.60), int(bw * 0.90), int(bh * 0.84)
    patch = bg_rgb[y0:y1, x0:x1].copy()
    ph, pw = patch.shape[:2]
    r, g, b = patch[:, :, 0], patch[:, :, 1], patch[:, :, 2]
    red_m = np.clip((r - np.maximum(g, b) - 0.12) / 0.24, 0.0, 1.0)
    yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
    ell = np.clip(1.45 - (((xx - pw * 0.5) / (pw * 0.46)) ** 2 + ((yy - ph * 0.52) / (ph * 0.44)) ** 2) * 1.15, 0.0, 1.0)
    alpha = cv2.GaussianBlur(red_m * ell, (11, 11), 3.0)
    return np.concatenate([patch, alpha[:, :, None]], axis=2)


def draw_bending_petal(canvas: np.ndarray, petal: np.ndarray, cx: float, cy: float, width: float, bend_px: float) -> None:
    ph, pw = petal.shape[:2]
    sc = width / float(pw)
    nh, nw = max(8, int(ph * sc)), max(8, int(pw * sc))
    p_r = cv2.resize(petal, (nw, nh), interpolation=cv2.INTER_LINEAR)
    xx = np.linspace(-1.0, 1.0, nw, dtype=np.float32)
    sag = (1.0 - xx ** 2) * bend_px
    map_x = np.tile(np.arange(nw, dtype=np.float32), (nh, 1))
    map_y = np.arange(nh, dtype=np.float32)[:, None] - sag[None, :]
    bent = cv2.remap(p_r, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    x0, y0 = int(cx - nw * 0.5), int(cy - nh * 0.40)
    x1, y1 = min(W, x0 + nw), min(H, y0 + nh)
    cx0, cy0 = max(0, x0), max(0, y0)
    if x1 <= cx0 or y1 <= cy0:
        return
    src = bent[cy0 - y0:y1 - y0, cx0 - x0:x1 - x0]
    a = src[:, :, 3:4]
    canvas[cy0:y1, cx0:x1] = canvas[cy0:y1, cx0:x1] * (1.0 - a) + src[:, :, :3] * a


def main() -> None:
    print("[TESTS V5] Building pure original-eyes canonical rigs...")
    rp = LiliRigV5("pollen")
    rf = LiliRigV5("fly")
    bg_hills_raw, _ = v2.load_ghibli_plate("ghibli_bg_02", ROOT / "assets" / "bgs" / "bg_02.jpg")
    bg_pop_raw, _ = v2.load_ghibli_plate("ghibli_bg_03", ROOT / "assets" / "bgs" / "bg_03.jpg")
    bg_hills = cv2.resize(bg_hills_raw, (W, H), interpolation=cv2.INTER_AREA)
    bg_pop = cv2.resize(bg_pop_raw, (W, H), interpolation=cv2.INTER_AREA)
    bg_bokeh = cv2.GaussianBlur(bg_pop, (0, 0), 10.0)
    petal = extract_pure_petal(bg_pop_raw)

    rows: list[tuple[str, list[np.ndarray]]] = []

    # TEST A — Restauration visage original (pollen + fly)
    fr_a = bg_bokeh.copy()
    rp.composite_onto(fr_a, LiliPoseV5(scale_px=430.0, rim_strength=0.45), W * 0.34, H * 0.52)
    rf.composite_onto(fr_a, LiliPoseV5(scale_px=430.0, rim_strength=0.45), W * 0.68, H * 0.52)
    cv2.imwrite(str(TEST_DIR / "test_A_visage_original.png"), cv2.cvtColor((np.clip(fr_a, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2BGR))
    rows.append(("TEST A — Restauration visage original (pollen + fly)", [(fr_a * 255).astype(np.uint8)] * 4))

    # TEST B — Clignement naturel non-fantôme (3.0s)
    pr = open_writer(TEST_DIR / "test_B_clignement.mp4")
    r_b = []
    for fi in range(90):
        t = fi / 30.0
        fr = bg_bokeh.copy()
        bl = natural_blink_curve(t, [0.95, 2.25])
        w_ang = math.sin(t * 5.0 * 2 * math.pi) * 18.0  # alias-free 5.0 Hz!
        rp.composite_onto(fr, LiliPoseV5(blink_amt=bl, wing_up_deg=w_ang, wing_lo_deg=w_ang * 0.78, wing_blur=0.35, breath=math.sin(t * 2.5), rim_strength=0.45, scale_px=480.0), W * 0.5, H * 0.52 + 5 * math.sin(t * 1.8))
        if fi in (15, 28, 30, 34):
            r_b.append((fr * 255).astype(np.uint8))
        wf(pr, fr)
    pr.stdin.close(); pr.wait()
    rows.append(("TEST B — Clignement naturel (open→sweep→closed→open)", r_b))

    # TEST C — Vol horizontal fluide (3.0s, Hermite C2 + ailes 5.5 Hz sans aliasing + ressort antennes!)
    pr = open_writer(TEST_DIR / "test_C_vol_horizontal.mp4")
    r_c = []
    ant_l, ant_r, tilt_sp = Spring1D(10.0, 0.60), Spring1D(9.2, 0.58), Spring1D(7.5, 0.72)
    keys_c = [(0.0, 180.0, 370.0), (0.9, 490.0, 325.0), (1.9, 820.0, 395.0), (3.0, 1110.0, 345.0)]
    prev_vx = 0.0
    for fi in range(90):
        t = fi / 30.0
        x, y, vx, vy = hermite_eval(keys_c, t)
        ax = (vx - prev_vx) * 30.0
        prev_vx = vx
        tilt = tilt_sp.step(max(-11.0, min(11.0, vy * 0.04 + vx * 0.015)), 1.0 / 30.0)
        al = ant_l.step(-ax * 0.025, 1.0 / 30.0)
        ar = ant_r.step(-ax * 0.028, 1.0 / 30.0)
        w_ang = math.sin(t * 5.8 * 2 * math.pi) * 22.0
        fr = bg_hills.copy()
        rf.composite_onto(fr, LiliPoseV5(wing_up_deg=w_ang, wing_lo_deg=w_ang * 0.8, wing_blur=0.65, ant_l_deg=al, ant_r_deg=ar, body_tilt_deg=tilt, breath=math.sin(t * 3.0), rim_strength=0.42, scale_px=250.0), x, y)
        if fi in (8, 30, 58, 82):
            r_c.append((fr * 255).astype(np.uint8))
        wf(pr, fr)
    pr.stdin.close(); pr.wait()
    rows.append(("TEST C — Vol horizontal fluide C² + ailes 5.8 Hz", r_c))

    # TEST D — Changement de direction courbe (3.0s)
    pr = open_writer(TEST_DIR / "test_D_virage_courbe.mp4")
    r_d = []
    ant_l, ant_r, tilt_sp = Spring1D(10.0, 0.56), Spring1D(9.2, 0.54), Spring1D(6.8, 0.72)
    keys_d = [(0.0, 260.0, 230.0), (1.0, 680.0, 190.0), (2.0, 940.0, 420.0), (3.0, 520.0, 520.0)]
    prev_vx = 0.0
    for fi in range(90):
        t = fi / 30.0
        x, y, vx, vy = hermite_eval(keys_d, t)
        ax = (vx - prev_vx) * 30.0; prev_vx = vx
        facing = 1.0 if vx >= -15.0 else -1.0
        tilt = tilt_sp.step(max(-13.0, min(13.0, vy * 0.035)), 1.0 / 30.0)
        al = ant_l.step(-ax * 0.018, 1.0 / 30.0); ar = ant_r.step(-ax * 0.022, 1.0 / 30.0)
        w_ang = math.sin(t * 6.0 * 2 * math.pi) * 23.0
        fr = bg_hills.copy()
        rf.composite_onto(fr, LiliPoseV5(wing_up_deg=w_ang, wing_lo_deg=w_ang * 0.8, wing_blur=0.68, ant_l_deg=al, ant_r_deg=ar, body_tilt_deg=tilt, facing=facing, rim_strength=0.45, scale_px=260.0), x, y)
        if fi in (12, 34, 60, 84):
            r_d.append((fr * 255).astype(np.uint8))
        wf(pr, fr)
    pr.stdin.close(); pr.wait()
    rows.append(("TEST D — Virage en courbe S + banking continu", r_d))

    # TEST E — Vol stationnaire naturel (3.0s, non mécanique!)
    pr = open_writer(TEST_DIR / "test_E_stationnaire.mp4")
    r_e = []
    for fi in range(90):
        t = fi / 30.0
        # Layered incommensurate frequencies (no robotic ping-pong!)
        hx = W * 0.50 + 9.0 * math.sin(t * 1.37) + 4.0 * math.sin(t * 2.91)
        hy = H * 0.50 + 7.5 * math.sin(t * 1.93) + 3.0 * math.cos(t * 3.17)
        tilt = 2.6 * math.sin(t * 1.13) + 1.2 * math.cos(t * 2.41)
        bl = natural_blink_curve(t, [1.55])
        w_ang = math.sin(t * 5.2 * 2 * math.pi) * 19.0
        fr = bg_bokeh.copy()
        rp.composite_onto(fr, LiliPoseV5(blink_amt=bl, wing_up_deg=w_ang, wing_lo_deg=w_ang * 0.78, wing_blur=0.42, ant_l_deg=2.5 * math.sin(t * 2.3), ant_r_deg=2.5 * math.cos(t * 2.7), body_tilt_deg=tilt, breath=math.sin(t * 2.1), rim_strength=0.45, scale_px=430.0), hx, hy)
        if fi in (10, 35, 50, 75):
            r_e.append((fr * 255).astype(np.uint8))
        wf(pr, fr)
    pr.stdin.close(); pr.wait()
    rows.append(("TEST E — Vol stationnaire organique (non mécanique)", r_e))

    # TEST F — Atterrissage sur pétale pur (5.0s, Hermite ease-in -> contact -> flexion élastique!)
    pr = open_writer(TEST_DIR / "test_F_atterrissage.mp4")
    r_f = []
    px, py = W * 0.50, H * 0.73
    land_keys = [(0.0, px - 220.0, 210.0), (1.4, px - 55.0, 415.0), (2.4, px, py)]
    for fi in range(150):
        t = fi / 30.0
        fr = bg_bokeh.copy()
        if t < 2.4:
            fx, fy, vx, vy = hermite_eval(land_keys, t)
            bend = 0.0
            sh = max(0.0, (t - 0.8) / 1.6) * 0.85
            whz = 5.8 - 2.4 * (t / 2.4)
            tilt = max(-8.0, min(8.0, -vy * 0.015 + 3.0))
            bl = 0.0
        else:
            dt = t - 2.4
            bend = 24.0 * (1.0 - math.exp(-dt * 6.0)) + 10.0 * math.exp(-dt * 4.2) * math.sin(dt * 9.5)
            fx, fy = px, py + bend * 0.85
            sh = 1.0
            whz = 2.6
            tilt = 1.5 * math.exp(-dt * 3.5) * math.sin(dt * 7.0)
            bl = natural_blink_curve(t, [3.65])
        draw_bending_petal(fr, petal, px, py, 460.0, bend)
        # Contact shadow
        yy, xx = np.mgrid[max(0, int(fy-40)):min(H, int(fy+40)), max(0, int(fx-100)):min(W, int(fx+100))].astype(np.float32)
        if yy.size:
            sm = np.exp(-(((xx - fx) / 62.0) ** 2 + ((yy - fy + 4.0) / 15.0) ** 2) * 1.8) * sh * 0.48
            fr[max(0, int(fy-40)):min(H, int(fy+40)), max(0, int(fx-100)):min(W, int(fx+100))] *= (1.0 - sm[:, :, None])
        w_ang = math.sin(t * whz * 2 * math.pi) * (18.0 if t < 2.4 else 8.0)
        rp.composite_onto(fr, LiliPoseV5(blink_amt=bl, wing_up_deg=w_ang, wing_lo_deg=w_ang * 0.78, wing_blur=0.35 if t < 2.4 else 0.05, body_tilt_deg=tilt, breath=math.sin(t * 2.0), rim_strength=0.45, bounce_strength=0.45, scale_px=320.0), fx, fy, foot_anchor=True)
        if fi in (15, 62, 78, 118):
            r_f.append((fr * 255).astype(np.uint8))
        wf(pr, fr)
    pr.stdin.close(); pr.wait()
    rows.append(("TEST F — Atterrissage + flexion pétale élastique", r_f))

    # TEST G — Expression & dialogue Qwen3-TTS (5.0s -> 2.78s line + calm listen!)
    pr = open_writer(TEST_DIR / "test_G_dialogue.mp4", QWEN_LINE)
    amps = load_lipsync_amp(QWEN_LINE, 150)
    r_g = []
    for fi in range(84):
        t = fi / 30.0
        fr = bg_bokeh.copy()
        bl = natural_blink_curve(t, [1.55])
        w_ang = math.sin(t * 5.0 * 2 * math.pi) * 17.0
        rp.composite_onto(fr, LiliPoseV5(mouth_open=amps[fi], blink_amt=bl, wing_up_deg=w_ang, wing_lo_deg=w_ang * 0.8, wing_blur=0.35, ant_l_deg=3.0 * math.sin(t * 3.1), ant_r_deg=3.0 * math.cos(t * 3.3), body_tilt_deg=2.2 * math.sin(t * 1.9), breath=math.sin(t * 2.4), rim_strength=0.45, bounce_strength=0.35, scale_px=470.0), W * 0.5, H * 0.52 + 6 * math.sin(t * 2.0))
        if fi in (4, 34, 48, 68):
            r_g.append((fr * 255).astype(np.uint8))
        wf(pr, fr)
    pr.stdin.close(); pr.wait()
    rows.append(("TEST G — Dialogue Qwen3-TTS (bouche & yeux originaux)", r_g))

    # TEST H — Butinage & satisfaction (3.0s)
    pr = open_writer(TEST_DIR / "test_H_butinage.mp4")
    r_h = []
    for fi in range(90):
        t = fi / 30.0
        fr = bg_bokeh.copy()
        bend = 21.0 + 2.5 * math.sin(t * 2.1)
        draw_bending_petal(fr, petal, px, py, 460.0, bend)
        bl = 1.0 if (1.05 <= t <= 2.35) else (natural_blink_curve(t, [1.05]) if t < 1.05 else max(0.0, 1.0 - (t - 2.35) / 0.14))
        w_ang = math.sin(t * 2.8 * 2 * math.pi) * 6.5
        rp.composite_onto(fr, LiliPoseV5(blink_amt=bl, wing_up_deg=-8 + w_ang, wing_lo_deg=-6 + w_ang * 0.8, body_tilt_deg=2.0 * math.sin(t * 1.6), breath=math.sin(t * 2.4), rim_strength=0.45, bounce_strength=0.45, scale_px=330.0), px, py + bend * 0.85, foot_anchor=True)
        if fi in (12, 38, 60, 82):
            r_h.append((fr * 255).astype(np.uint8))
        wf(pr, fr)
    pr.stdin.close(); pr.wait()
    rows.append(("TEST H — Butinage & satisfaction (yeux peints orig.)", r_h))

    # Assemble 8-row contact sheet!
    tw, th = 360, 202
    cs = Image.new("RGB", (4 * tw + 40, len(rows) * (th + 30) + 84), (22, 18, 16))
    dr = ImageDraw.Draw(cs)
    fh = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 28) if Path("C:/Windows/Fonts/segoeuib.ttf").exists() else ImageFont.load_default()
    fl = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 17) if Path("C:/Windows/Fonts/segoeuib.ttf").exists() else ImageFont.load_default()
    dr.text((22, 18), "8 TESTS PRÉALABLES OBLIGATOIRES — LILI V5 (YEUX ORIGINAUX + FLUIDITÉ C²)", font=fh, fill=(255, 240, 205))
    for r, (lbl, imgs) in enumerate(rows):
        y0 = 66 + r * (th + 30)
        dr.text((22, y0), lbl, font=fl, fill=(242, 212, 148))
        for c, rgb in enumerate(imgs[:4]):
            cs.paste(Image.fromarray(rgb).resize((tw - 6, th - 4), Image.Resampling.LANCZOS), (20 + c * tw, y0 + 24))
    out_cs = TEST_DIR / "tests_contact_sheet_v5.jpg"
    cs.save(out_cs, quality=92)
    print("Saved all 8 tests + contact sheet:", out_cs)


if __name__ == "__main__":
    main()
