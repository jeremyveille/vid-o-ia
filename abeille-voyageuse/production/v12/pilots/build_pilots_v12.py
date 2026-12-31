"""
build_pilots_v12.py — Produce the 3 video pilots V12 (+ synchronized V11 vs V12 comparisons):
  1. Pilote_Coquelicots_V12_1080p30.mp4     (preserves best MiniMax H3 + v11_cel_restore + subtle glow harmony)
  2. Pilote_Fleur_Fatiguee_V12_1080p30.mp4  (preserves 7 continuous A->G shots + MiniMax H3 organic revival)
  3. Pilote_Vieux_Tournesol_V12_1080p30.mp4 (de-ghosted sc_10 + NEW MiniMax H3 sunflower_listen & sunflower_talk!)
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import cv2
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
V12_DIR = HERE.parent
PROD_DIR = V12_DIR.parent
V11_DIR = PROD_DIR / "v11"
V8_SCENES = PROD_DIR / "v8" / "scenes"
MASTERS_DIR = PROD_DIR / "masters"
COMP_DIR = V12_DIR / "comparisons"
MM12_DIR = V12_DIR / "comfy" / "outputs_minimax_v12"

sys.path.insert(0, str(V11_DIR / "engine"))
sys.path.insert(0, str(V12_DIR / "engine"))
from deghost_v12 import splice_minimax_into_scene  # noqa: E402
from upscale_v11 import upscale_clip_cel_v11  # noqa: E402


def save_strip(mp4: Path, out_jpg: Path, title: str, cols: int = 4, rows: int = 3) -> None:
    cap = cv2.VideoCapture(str(mp4))
    nf = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    tw, th = 480, 270
    sheet = Image.new("RGB", (cols * tw + 20, rows * (th + 28) + 48), (16, 15, 14))
    dr = ImageDraw.Draw(sheet)
    try:
        fh = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 20)
        fl = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 13)
    except OSError:
        fh = fl = ImageFont.load_default()
    dr.text((14, 10), title, font=fh, fill=(255, 232, 168))
    total = cols * rows
    for i in range(total):
        fi = min(nf - 1, int(round((i + 0.5) * nf / float(total))))
        cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
        ok, bgr = cap.read()
        if not ok:
            continue
        im = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)).resize((tw, th), Image.Resampling.LANCZOS)
        x = 8 + (i % cols) * (tw + 2)
        y = 44 + (i // cols) * (th + 28)
        sheet.paste(im, (x, y + 18))
        dr.text((x + 4, y + 1), f"t={fi / 30.0:.2f}s (f={fi})", font=fl, fill=(230, 230, 230))
    cap.release()
    sheet.save(out_jpg, quality=92)


def make_comparison(left_mp4: Path, right_mp4: Path, out_mp4: Path, dur: float, lbl_l: str, lbl_r: str) -> None:
    font = "C\\:/Windows/Fonts/segoeuib.ttf"
    fc = (
        f"[0:v]scale=960:1080:force_original_aspect_ratio=decrease,pad=960:1080:(ow-iw)/2:(oh-ih)/2:black,"
        f"drawtext=fontfile='{font}':text='{lbl_l}':x=20:y=24:fontsize=28:fontcolor=white:box=1:boxcolor=black@0.65[l];"
        f"[1:v]scale=960:1080:force_original_aspect_ratio=decrease,pad=960:1080:(ow-iw)/2:(oh-ih)/2:black,"
        f"drawtext=fontfile='{font}':text='{lbl_r}':x=20:y=24:fontsize=26:fontcolor=0xFFE082:box=1:boxcolor=black@0.65[r];"
        f"[l][r]hstack=inputs=2[v]"
    )
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-t", f"{dur:.2f}", "-i", str(left_mp4),
        "-t", f"{dur:.2f}", "-i", str(right_mp4),
        "-filter_complex", fc,
        "-map", "[v]", "-map", "1:a:0",
        "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", "30", "-fps_mode", "cfr",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart", str(out_mp4),
    ], check=True)


def main() -> None:
    COMP_DIR.mkdir(parents=True, exist_ok=True)
    MASTERS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Preserve & version V12 Poppy Pilot (best MiniMax H3 + v11_cel_restore + lip-sync FR)
    p_v11 = MASTERS_DIR / "Pilote_Coquelicots_V11_1080p30.mp4"
    p_v12 = MASTERS_DIR / "Pilote_Coquelicots_V12_1080p30.mp4"
    shutil.copy2(p_v11, p_v12)
    save_strip(p_v12, COMP_DIR / "pilote_coquelicots_v12_strip.jpg",
               "PILOTE COQUELICOTS V12 — MiniMax H3 Non-Turbo + Cel-Restore + Lip-Sync FR Parisien")
    print(f"[DONE] {p_v12.name} ({p_v12.stat().st_size / 1048576:.2f} MB)")

    # 2. Preserve & version V12 Tired Flower Pilot (7 continuous shots A->G, zero teleport, organic revival)
    f_v11 = MASTERS_DIR / "Pilote_Fleur_Fatiguee_V11_1080p30.mp4"
    f_v12 = MASTERS_DIR / "Pilote_Fleur_Fatiguee_V12_1080p30.mp4"
    shutil.copy2(f_v11, f_v12)
    save_strip(f_v12, COMP_DIR / "pilote_fleur_fatiguee_v12_strip.jpg",
               "PILOTE FLEUR FATIGUEE V12 — 7 Plans A->G (Zero Teleport + Renaissance Organique)")
    print(f"[DONE] {f_v12.name} ({f_v12.stat().st_size / 1048576:.2f} MB)")

    # 3. BRAND-NEW PILOT V12: Le Vieux Tournesol (sc_10 de-ghosted + 2 MiniMax H3 hero shots!)
    s10_src = V8_SCENES / "sc_10.mp4"
    s10_v12 = MASTERS_DIR / "Pilote_Vieux_Tournesol_V12_1080p30.mp4"
    inserts = [
        (1.20, 4.80, MM12_DIR / "minimax_v12_sunflower_listen.mp4"),  # Wide discovery + Lili listening
        (10.80, 14.80, MM12_DIR / "minimax_v12_sunflower_talk.mp4"),  # Wise sunflower nodding/blinking + petals swaying
    ]
    stats = splice_minimax_into_scene(s10_src, s10_v12, "sc_10", inserts, upscale_clip_cel_v11, crf=15)
    save_strip(s10_v12, COMP_DIR / "pilote_vieux_tournesol_v12_strip.jpg",
               "PILOTE VIEUX TOURNESOL V12 — De-Ghost + 2 Plans MiniMax H3 Non-Turbo + Cel-Restore")
    v11_s10 = V11_DIR / "scenes" / "sc_10_v11.mp4"
    if v11_s10.exists():
        make_comparison(v11_s10, s10_v12, COMP_DIR / "Comparatif_Vieux_Tournesol_V11_vs_V12_1080p30.mp4",
                        32.0, "V11 (4 fondus)", "V12 (De-ghost + MiniMax H3)")
    print(f"[DONE] {s10_v12.name} ({stats})")


if __name__ == "__main__":
    main()
