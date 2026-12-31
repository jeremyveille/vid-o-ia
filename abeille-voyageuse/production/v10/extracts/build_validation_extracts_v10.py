"""
build_validation_extracts_v10.py — Produce the 3 mandatory V10 Validation Extracts (3–5 s each)
comparing animation methods side-by-side before full pilot assembly:
  - Extrait A (2.92s + comparison): Vol et changement de direction de Lili
      (LTX-2 1.0x natif vs Multiplan V10 Rig)
  - Extrait B (4.60s + comparison): Atterrissage et récolte du pollen
      (LTX-2 1.0x natif snappier cut vs Multiplan V10 Rig petal bend)
  - Extrait C (4.50s + comparison): Expression émotionnelle et renaissance de la fleur
      (V9 LTX-2 defect [neon green + clip] vs V10 Hybride [yeux verrouillés + botanique or chaud])
"""
from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
V10_DIR = HERE.parent
PROD_DIR = V10_DIR.parent
V9_DIR = PROD_DIR / "v9"
OUT_DIR = HERE
TMP_DIR = HERE / "_tmp"

for _p in (V10_DIR / "engine", V9_DIR / "engine", PROD_DIR / "v8" / "rig", PROD_DIR / "v8" / "motion", PROD_DIR / "v7"):
    if _p.exists() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from botanical_v10 import animate_flower_renaissance_v10, draw_warm_honey_pollen_arc_v10  # noqa: E402
from clips_v10 import normalize_ltx2_natural, normalize_mkv_shot  # noqa: E402
from lili_rig_v8 import FPS, H, LIGHT_MORNING_HILLS, LiliCinemaRigV8, LiliPoseV8, W  # noqa: E402
from living_world_v7 import apply_cinema_grade, draw_subtle_petals_and_pollen, load_rgb_1080p, smoothstep  # noqa: E402
from micro_v8 import micro_blink, micro_breath  # noqa: E402
from world_v9 import add_directional_sun_haze_v9, add_riverside_water_shimmer_v9, detect_riverside_water_mask_v9, render_multiplane_camera_v9  # noqa: E402

LTX_DIR = V9_DIR / "comfy" / "outputs_ltx2"
PLATES_DIR = PROD_DIR / "scenes" / "new_plates"


def make_sbs(left: Path, right: Path, out_mp4: Path, lbl_l: str, lbl_r: str, dur: float) -> None:
    font = "C\\:/Windows/Fonts/segoeuib.ttf"
    fc = (
        f"[0:v]scale=960:540:flags=lanczos,pad=960:1080:0:270:black,"
        f"drawtext=fontfile='{font}':text='{lbl_l}':x=20:y=220:fontsize=24:fontcolor=white:box=1:boxcolor=black@0.7[l];"
        f"[1:v]scale=960:540:flags=lanczos,pad=960:1080:0:270:black,"
        f"drawtext=fontfile='{font}':text='{lbl_r}':x=20:y=220:fontsize=24:fontcolor=0xFFE082:box=1:boxcolor=black@0.7[r];"
        f"[l][r]hstack=inputs=2[v]"
    )
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-t", f"{dur:.3f}", "-i", str(left),
        "-t", f"{dur:.3f}", "-i", str(right),
        "-filter_complex", fc, "-map", "[v]",
        "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", "30", "-fps_mode", "cfr", "-an", "-movflags", "+faststart", str(out_mp4),
    ], check=True)


def save_sbs_strip(mp4: Path, out_jpg: Path, title: str, n: int = 4) -> None:
    cap = cv2.VideoCapture(str(mp4))
    nf = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    tw, th = 960, 540
    sheet = Image.new("RGB", (tw * 2 + 12, (n // 2) * (th + 24) + 48), (16, 15, 14))
    dr = ImageDraw.Draw(sheet)
    try:
        fh = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 20)
        fl = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 13)
    except OSError:
        fh = fl = ImageFont.load_default()
    dr.text((14, 10), title, font=fh, fill=(255, 232, 168))
    for i in range(n):
        fi = min(nf - 1, int(round((i + 0.5) * nf / float(n))))
        cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
        ok, bgr = cap.read()
        if not ok:
            continue
        # Crop out the black top/bottom letterbox from 1920x1080 hstack
        rgb = cv2.cvtColor(bgr[270:810, :, :], cv2.COLOR_BGR2RGB)
        im = Image.fromarray(rgb).resize((tw, 270), Image.Resampling.LANCZOS)
        x = 6 + (i % 2) * (tw + 2)
        y = 44 + (i // 2) * (294)
        sheet.paste(im, (x, y + 18))
        dr.text((x + 4, y + 1), f"t={fi / 30.0:.2f}s (f={fi})", font=fl, fill=(230, 230, 230))
    cap.release()
    sheet = sheet.crop((0, 0, sheet.width, 44 + ((n + 1) // 2) * 294 + 8))
    sheet.save(out_jpg, quality=92)


def render_v10_renaissance_extract(out_mp4: Path, dur_s: float = 4.50) -> None:
    """Render Extract C Right: Clean V10 progressive botanical awakening (warm golden pollen, ZERO green neon!)."""
    rig = LiliCinemaRigV8()
    tired = load_rgb_1080p(PLATES_DIR / "bg_s15_fleur_rose_fatiguee.png")
    awake = load_rgb_1080p(PLATES_DIR / "bg_s15_fleur_rose_eveillee.png")
    water_m = detect_riverside_water_mask_v9(tired)
    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :]
    dp = cv2.GaussianBlur(np.clip(0.08 + 0.72 * (yy ** 1.35) + 0.25 * (1.0 - xx) * (yy > 0.25), 0.0, 1.0), (0, 0), 18.0)

    nf = int(round(dur_s * FPS))
    m_blink = micro_blink(nf, fps=FPS, mean_interval_s=2.0, seed=1033)
    m_breath = micro_breath(nf, fps=FPS, rate_hz=0.35, seed=1031)

    proc = subprocess.Popen([
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", "30", "-fps_mode", "cfr", "-an", "-movflags", "+faststart", str(out_mp4),
    ], stdin=subprocess.PIPE)

    for fi in range(nf):
        t = fi / float(FPS)
        u = fi / float(max(1, nf - 1))
        rev_u = smoothstep(0.24, 0.86, u)
        pollen_u = (u - 0.06) / 0.62 if 0.06 <= u <= 0.68 else -1.0

        base = animate_flower_renaissance_v10(tired, awake, rev_u, t, stem_base_xy=(655.0, 610.0))
        frame = render_multiplane_camera_v9(base, dp, t, cam_x=-10.0 + 20.0 * u, zoom=1.08 + 0.03 * u, wind_amp_px=2.6, sky_cutoff_y=0.22, breath_amp=0.3)
        add_riverside_water_shimmer_v9(frame, water_m, t)

        # Lili stays comfortably clear of the blossom (ZERO head clipping!)
        lx = 1135.0 + 55.0 * smoothstep(0.22, 0.85, u)
        ly = 472.0 + 10.0 * math.sin(t * 2.1)
        p_fill = 0.88 - 0.43 * smoothstep(0.08, 0.68, u)
        wing_u = 10.0 + 14.0 * math.sin(t * 28.0)
        pose = LiliPoseV8(
            pose_key="three_quarter_l", scale_px=312.0, frame_idx=fi, acting_step_frames=2,
            torso_lean_deg=-7.5 * (1.0 - smoothstep(0.55, 0.90, u)),
            body_tilt_deg=-4.5 + 4.5 * smoothstep(0.50, 0.90, u),
            head_tilt_deg=-5.0 + 10.5 * smoothstep(0.55, 0.92, u),
            gaze_x=-0.72, gaze_y=0.20 - 0.38 * smoothstep(0.42, 0.86, u),
            eyelid_state="open" if u < 0.72 else "closed_happy",
            blink_amt=float(m_blink["values"][fi]),
            breath=float(m_breath[fi]),
            wing_up_deg=wing_u, wing_lo_deg=wing_u * 0.78,
            arm_r_deg=-15.0 * math.sin(min(1.0, max(0.0, u / 0.7)) * math.pi),
            arm_r_extend=0.45 * math.sin(min(1.0, max(0.0, u / 0.7)) * math.pi),
            basket_attached=True, pollen_fill=p_fill,
        )
        telem = rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_MORNING_HILLS)
        if pollen_u >= 0.0:
            sb = telem.get("subject_bbox", [lx - 90, ly - 90, lx + 90, ly + 90])
            start_xy = (sb[0] + 40.0, (sb[1] + sb[3]) * 0.5 + 30.0)
            tgt_xy = (735.0, 415.0 - 110.0 * rev_u)
            draw_warm_honey_pollen_arc_v10(frame, start_xy, tgt_xy, pollen_u, t, n_grains=32)

        add_directional_sun_haze_v9(frame, (0.42, 0.22), (1.0, 0.92, 0.64), 0.07 + 0.05 * math.sin(rev_u * math.pi))
        draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=14, seed=1030, wind_vx=18.0)
        frame = apply_cinema_grade(frame, fi, mood="morning_hills")
        proc.stdin.write(np.clip(frame * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8).tobytes())

    proc.stdin.close()
    proc.wait()


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)

    # EXTRACT A: Vol et changement de direction (LTX-2 1.0x vs V10 Multiplan Rig)
    a_ltx = TMP_DIR / "extA_ltx.mp4"
    a_rig = TMP_DIR / "extA_rig.mp4"
    normalize_ltx2_natural(LTX_DIR / "ltx2_poppy_fly.mp4", a_ltx, 0.0, 2.92)
    normalize_mkv_shot(V9_DIR / "pilots" / "poppy" / "_cache" / "S01.mkv", a_rig, 0.0, 2.92)
    make_sbs(a_ltx, a_rig, OUT_DIR / "Extrait_A_Vol_Comparatif_V10.mp4", "LTX-2 1.0x (Retenu)", "Rig Multiplan V10", 2.92)
    save_sbs_strip(OUT_DIR / "Extrait_A_Vol_Comparatif_V10.mp4", OUT_DIR / "Extrait_A_strip.jpg",
                   "EXTRAIT A — Vol & virage : LTX-2 1.0x (gauche, retenu) vs Rig Multiplan (droite)")
    print("[DONE] Extrait A")

    # EXTRACT B: Atterrissage et recolte du pollen (LTX-2 1.0x snappy vs V9 Det Rig)
    b_land = TMP_DIR / "extB_ltx_land.mp4"
    b_for = TMP_DIR / "extB_ltx_forage.mp4"
    normalize_ltx2_natural(LTX_DIR / "ltx2_poppy_land.mp4", b_land, 0.45, 2.40)
    normalize_ltx2_natural(LTX_DIR / "ltx2_poppy_forage.mp4", b_for, 0.35, 2.20)
    b_ltx = TMP_DIR / "extB_ltx_full.mp4"
    ct = TMP_DIR / "ct_b.txt"
    ct.write_text(f"file '{b_land.as_posix()}'\nfile '{b_for.as_posix()}'\n", encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(ct), "-c", "copy", str(b_ltx)], check=True)
    b_rig = TMP_DIR / "extB_rig.mp4"
    normalize_mkv_shot(V9_DIR / "pilots" / "poppy" / "_cache" / "S06.mkv", b_rig, 0.0, 2.10)
    b_rig2 = TMP_DIR / "extB_rig2.mp4"
    normalize_mkv_shot(V9_DIR / "pilots" / "poppy" / "_cache" / "S08.mkv", b_rig2, 0.0, 2.50)
    ct2 = TMP_DIR / "ct_b2.txt"
    ct2.write_text(f"file '{b_rig.as_posix()}'\nfile '{b_rig2.as_posix()}'\n", encoding="utf-8")
    b_rig_all = TMP_DIR / "extB_rig_full.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(ct2), "-c", "copy", str(b_rig_all)], check=True)
    make_sbs(b_ltx, b_rig_all, OUT_DIR / "Extrait_B_Atterrissage_Pollen_V10.mp4", "LTX-2 1.0x Natif (Retenu)", "Rig V10 Multiplan", 4.60)
    save_sbs_strip(OUT_DIR / "Extrait_B_Atterrissage_Pollen_V10.mp4", OUT_DIR / "Extrait_B_strip.jpg",
                   "EXTRAIT B — Atterrissage & Pollen : LTX-2 1.0x natif (gauche) vs Rig V10 (droite)")
    print("[DONE] Extrait B")

    # EXTRACT C: Expression emotionnelle & renaissance de la fleur (V9 defect vs V10 clean golden!)
    c_v9 = TMP_DIR / "extC_v9_defect.mp4"
    normalize_ltx2_natural(LTX_DIR / "ltx2_tired_awaken.mp4", c_v9, 0.0, 2.92)
    c_v10 = TMP_DIR / "extC_v10_clean.mp4"
    render_v10_renaissance_extract(c_v10, dur_s=4.50)
    make_sbs(c_v9, c_v10, OUT_DIR / "Extrait_C_Renaissance_Fleur_V10.mp4", "V9 LTX-2 (Neon vert/clip)", "V10 Botanique Or Chaud", 2.92)
    save_sbs_strip(OUT_DIR / "Extrait_C_Renaissance_Fleur_V10.mp4", OUT_DIR / "Extrait_C_strip.jpg",
                   "EXTRAIT C — Renaissance Fleur : V9 defect (gauche) vs V10 Botanique Or Chaud (droite)")
    print("[DONE] Extrait C")


if __name__ == "__main__":
    main()
