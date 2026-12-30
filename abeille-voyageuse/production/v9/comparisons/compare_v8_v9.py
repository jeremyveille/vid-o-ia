"""
compare_v8_v9.py — Build crisp side-by-side comparison videos & contact strips
comparing V8 vs V9 for both pilots:
  1. Poppy sequence (V8 around 1m42–2m09 / sc_05+sc_06 vs V9 Poppy Pilot)
  2. Tired Pink Flower sequence (V8 sc_13 around 4m50–5m16 vs V9 Tired Flower Pilot)
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
V9_DIR = HERE.parent
PROD_DIR = V9_DIR.parent
MASTERS_DIR = PROD_DIR / "masters"
OUT_DIR = V9_DIR / "comparisons"

V8_FILM = MASTERS_DIR / "L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V8_1080p30_Partage.mp4"
V9_POPPY = MASTERS_DIR / "Pilote_Coquelicots_V9_Audio_1080p30.mp4"
V9_TIRED = MASTERS_DIR / "Pilote_Fleur_Fatiguee_V9_Audio_1080p30.mp4"


def build_side_by_side_mp4(
    v8_start_s: float,
    v9_path: Path,
    out_mp4: Path,
    dur_s: float,
    label_v8: str,
    label_v9: str,
) -> None:
    font = "C\\:/Windows/Fonts/segoeuib.ttf"
    fc = (
        f"[0:v]scale=960:1080:force_original_aspect_ratio=decrease,pad=960:1080:(ow-iw)/2:(oh-ih)/2:black,"
        f"drawtext=fontfile='{font}':text='{label_v8}':x=20:y=24:fontsize=28:fontcolor=white:box=1:boxcolor=black@0.65[left];"
        f"[1:v]scale=960:1080:force_original_aspect_ratio=decrease,pad=960:1080:(ow-iw)/2:(oh-ih)/2:black,"
        f"drawtext=fontfile='{font}':text='{label_v9}':x=20:y=24:fontsize=28:fontcolor=0xFFE082:box=1:boxcolor=black@0.65[right];"
        f"[left][right]hstack=inputs=2[v]"
    )
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{v8_start_s:.2f}", "-t", f"{dur_s:.2f}", "-i", str(V8_FILM),
        "-t", f"{dur_s:.2f}", "-i", str(v9_path),
        "-filter_complex", fc,
        "-map", "[v]", "-map", "1:a:0",
        "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", "30", "-fps_mode", "cfr",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart",
        str(out_mp4),
    ], check=True)


def build_strip_comparison(
    v8_times: list[tuple[float, str]],
    v9_path: Path,
    v9_times: list[float],
    out_jpg: Path,
    title: str,
) -> None:
    cap8 = cv2.VideoCapture(str(V8_FILM))
    cap9 = cv2.VideoCapture(str(v9_path))
    tw, th = 640, 360
    rows = len(v8_times)
    sheet = Image.new("RGB", (tw * 2 + 24, rows * (th + 34) + 56), (16, 15, 14))
    dr = ImageDraw.Draw(sheet)
    try:
        fh = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 22)
        fl = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 15)
    except OSError:
        fh = fl = ImageFont.load_default()
    dr.text((14, 12), title, font=fh, fill=(255, 232, 168))

    for i, ((t8, lbl), t9) in enumerate(zip(v8_times, v9_times)):
        cap8.set(cv2.CAP_PROP_POS_FRAMES, int(round(t8 * 30)))
        cap9.set(cv2.CAP_PROP_POS_FRAMES, int(round(t9 * 30)))
        ok8, b8 = cap8.read()
        ok9, b9 = cap9.read()
        y = 52 + i * (th + 34)
        dr.text((12, y), f"{lbl}   |   V8 [{t8:.1f}s]   vs   V9 [{t9:.1f}s]", font=fl, fill=(240, 224, 190))
        if ok8:
            im8 = Image.fromarray(cv2.cvtColor(b8, cv2.COLOR_BGR2RGB)).resize((tw, th), Image.Resampling.LANCZOS)
            sheet.paste(im8, (8, y + 22))
        if ok9:
            im9 = Image.fromarray(cv2.cvtColor(b9, cv2.COLOR_BGR2RGB)).resize((tw, th), Image.Resampling.LANCZOS)
            sheet.paste(im9, (tw + 16, y + 22))
    cap8.release()
    cap9.release()
    sheet.save(out_jpg, quality=92)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if V9_POPPY.exists():
        print("Building Poppy V8 vs V9 comparison...")
        build_side_by_side_mp4(
            102.0, V9_POPPY,
            OUT_DIR / "Comparatif_Poppy_V8_vs_V9_1080p30.mp4",
            26.80, "V8 (Reference)", "V9 (Cinema 2D)"
        )
        build_strip_comparison(
            [
                (103.5, "1. Decouverte vallee (Glide aerien V9)"),
                (106.0, "2. Approche coquelicots (Plongee POV V9)"),
                (108.5, "3. Slalom occlusion + freinage (Downwash V9)"),
                (113.0, "4. Transition 1m52-1m56 -> Atterrissage V9"),
                (116.5, "5. Contact et flexion petale (22px V9)"),
                (120.5, "6. Butinage actif et panier d'or"),
                (124.5, "7. Emerveillement 85mm bokeh + dialogue"),
                (132.8, "8. Decollage anticipe + arc-en-ciel"),
            ],
            V9_POPPY,
            [1.6, 4.2, 6.4, 11.4, 12.8, 18.0, 21.3, 24.4],
            OUT_DIR / "comparatif_poppy_v8_v9_strip.jpg",
            "COMPARATIF V8 vs V9 — SEQUENCE DES COQUELICOTS (Focus 1m52–1m56)",
        )
    if V9_TIRED.exists():
        print("Building Tired Flower V8 vs V9 comparison...")
        build_side_by_side_mp4(
            290.5, V9_TIRED,
            OUT_DIR / "Comparatif_Fleur_Fatiguee_V8_vs_V9_1080p30.mp4",
            24.20, "V8 (sc_13 Statique)", "V9 (Jeu Miyazaki)"
        )
        build_strip_comparison(
            [
                (292.0, "1. Ouverture riviere (Entree en vol V9)"),
                (295.5, "2. 4m56 : Approche compatissante (Roseaux V9)"),
                (298.0, "3. Gros plan fleur fanee (V8 reste large)"),
                (300.5, "4. Reaction d'ecoute Lili CU (Miyazaki V9)"),
                (303.5, "5. Dialogue rassurant et rapprochement"),
                (307.0, "6. Versement pollen arc + reveil organique"),
                (311.0, "7. Fleur radieuse et merci"),
                (314.5, "8. Hold contemplatif au bord de l'eau"),
            ],
            V9_TIRED,
            [2.0, 4.8, 7.2, 9.8, 13.4, 17.2, 20.2, 23.0],
            OUT_DIR / "comparatif_fleur_fatiguee_v8_v9_strip.jpg",
            "COMPARATIF V8 vs V9 — LA FLEUR FATIGUEE PRES DE L'EAU (Focus 4m56)",
        )
    print("Comparisons ready in", OUT_DIR)


if __name__ == "__main__":
    main()
