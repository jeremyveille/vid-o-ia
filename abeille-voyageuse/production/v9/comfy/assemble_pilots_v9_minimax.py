"""
assemble_pilots_v9_minimax.py — Assemble final HYBRID V9 Cinema Pilots combining:
  - Hand-drawn 2D Studio Ghibli motion generated locally on AMD RX 6700 XT via
    ComfyUI MiniMax H3 non-turbo 20-step (`outputs_minimax/*.mp4`, 672x384@24)
  - Seamless multiplane V9 shots (POV poppy dive, macro & French spectral lip-sync CU)
  - 100% Parisian French native voices (48 kHz, EBU R128 -16.0 LUFS, zero clipping)
  - Side-by-side comparison videos & contact strips (V8 vs V9 MiniMax H3, LTX-2 vs MiniMax H3)

Outputs:
  - production/masters/Pilote_Coquelicots_V9_MiniMax_H3_1080p30.mp4
  - production/masters/Pilote_Fleur_Fatiguee_V9_MiniMax_H3_1080p30.mp4
  - production/v9/comparisons/Comparatif_Poppy_V8_vs_V9_MiniMax_1080p30.mp4
  - production/v9/comparisons/Comparatif_Fleur_Fatiguee_V8_vs_V9_MiniMax_1080p30.mp4
  - production/v9/comparisons/Comparatif_Poppy_LTX2_vs_MiniMax_1080p30.mp4
  - production/v9/comparisons/Comparatif_Fleur_Fatiguee_LTX2_vs_MiniMax_1080p30.mp4
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import cv2
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
V9_DIR = HERE.parent
PROD_DIR = V9_DIR.parent
MASTERS_DIR = PROD_DIR / "masters"
MM_DIR = V9_DIR / "comfy" / "outputs_minimax"
COMP_DIR = V9_DIR / "comparisons"
TMP_DIR = V9_DIR / "comfy" / "_assemble_tmp_minimax"

V8_FILM = MASTERS_DIR / "L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V8_1080p30_Partage.mp4"
LTX_POPPY_MASTER = MASTERS_DIR / "Pilote_Coquelicots_V9_ComfyUI_1080p30.mp4"
LTX_TIRED_MASTER = MASTERS_DIR / "Pilote_Fleur_Fatiguee_V9_ComfyUI_1080p30.mp4"
POPPY_V9_AUDIO = V9_DIR / "pilots" / "poppy" / "_tmp" / "poppy_v9_master_48k.wav"
TIRED_V9_AUDIO = V9_DIR / "pilots" / "tired_flower" / "_tmp" / "tired_v9_master_48k.wav"

POPPY_DET_S01 = V9_DIR / "pilots" / "poppy" / "_cache" / "S01.mkv"
POPPY_POV_MKV = V9_DIR / "pilots" / "poppy" / "_cache" / "S02.mkv"
POPPY_DET_S09 = V9_DIR / "pilots" / "poppy" / "_cache" / "S09.mkv"
TIRED_DET_S03 = V9_DIR / "pilots" / "tired_flower" / "_cache" / "S03.mkv"
TIRED_DET_S05 = V9_DIR / "pilots" / "tired_flower" / "_cache" / "S05.mkv"
TIRED_DET_S08 = V9_DIR / "pilots" / "tired_flower" / "_cache" / "S08.mkv"

# Crisp 1080p30 normalization filter for 672x384@24 MiniMax H3 clips (preserves painterly cel edges)
MM_VF = (
    "fps=30,scale=1920:1080:flags=lanczos,"
    "hqdn3d=1.0:1.0:1.5:1.5,"
    "unsharp=5:5:0.45:3:3:0.0,"
    "setsar=1,format=yuv420p"
)


def normalize_clip(src: Path, dst: Path, dur_s: float, is_mm: bool = True) -> None:
    vf = MM_VF if is_mm else "fps=30,scale=1920:1080:flags=lanczos,setsar=1,format=yuv420p"
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", str(src),
    ], text=True, encoding="utf-8"))
    src_dur = float(info["format"]["duration"])
    if dur_s > src_dur + 0.05:
        factor = dur_s / max(0.1, src_dur)
        vf = f"setpts={factor:.5f}*PTS," + vf
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(src),
        "-t", f"{dur_s:.3f}",
        "-vf", vf,
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", "30", "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-an", str(dst),
    ], check=True)


def concat_and_mux(parts: list[Path], audio_wav: Path, out_mp4: Path, label: str) -> None:
    ct = TMP_DIR / f"concat_{label}.txt"
    ct.write_text("\n".join(f"file '{p.as_posix()}'" for p in parts), encoding="utf-8")
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "concat", "-safe", "0", "-i", str(ct),
        "-i", str(audio_wav),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-metadata:s:a:0", "language=fra",
        "-shortest", "-movflags", "+faststart",
        str(out_mp4),
    ], check=True)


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


def build_side_by_side(
    left_mp4: Path, left_start: float, right_mp4: Path, out_mp4: Path,
    dur: float, lbl_l: str, lbl_r: str,
) -> None:
    font = "C\\:/Windows/Fonts/segoeuib.ttf"
    fc = (
        f"[0:v]scale=960:1080:force_original_aspect_ratio=decrease,pad=960:1080:(ow-iw)/2:(oh-ih)/2:black,"
        f"drawtext=fontfile='{font}':text='{lbl_l}':x=20:y=24:fontsize=28:fontcolor=white:box=1:boxcolor=black@0.65[l];"
        f"[1:v]scale=960:1080:force_original_aspect_ratio=decrease,pad=960:1080:(ow-iw)/2:(oh-ih)/2:black,"
        f"drawtext=fontfile='{font}':text='{lbl_r}':x=20:y=24:fontsize=28:fontcolor=0xFFE082:box=1:boxcolor=black@0.65[r];"
        f"[l][r]hstack=inputs=2[v]"
    )
    cmd = ["ffmpeg", "-y", "-v", "error"]
    if left_start > 0:
        cmd += ["-ss", f"{left_start:.2f}"]
    cmd += [
        "-t", f"{dur:.2f}", "-i", str(left_mp4),
        "-t", f"{dur:.2f}", "-i", str(right_mp4),
        "-filter_complex", fc,
        "-map", "[v]", "-map", "1:a:0",
        "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", "30", "-fps_mode", "cfr",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart", str(out_mp4),
    ]
    subprocess.run(cmd, check=True)


def main() -> None:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    COMP_DIR.mkdir(parents=True, exist_ok=True)

    # 1. POPPY PILOT V9 MINIMAX H3 HYBRID (26.80 s)
    # Synced to poppy_v9_master_48k.wav: oh_gasp @ 9.10s, wonder @ 20.00-22.78s!
    poppy_seq = [
        (POPPY_DET_S01,                                          3.20, False, "p_01_hills"),
        (POPPY_POV_MKV,                                          2.10, False, "p_02_pov"),
        (MM_DIR / "minimax_poppy_fly.mp4",                       2.20, True,  "p_03_mm_fly"),
        (MM_DIR / "minimax_poppy_react.mp4",                     2.90, True,  "p_04_mm_react"),
        (MM_DIR / "test_minimax_h3_i2v_noturbo_poppy_land.mp4",  4.60, True,  "p_05_mm_land"),
        (MM_DIR / "minimax_poppy_forage.mp4",                    4.60, True,  "p_06_mm_forage"),
        (POPPY_DET_S09,                                          3.80, False, "p_07_lipsync_cu"),
        (MM_DIR / "minimax_poppy_takeoff.mp4",                   3.40, True,  "p_08_mm_takeoff"),
    ]
    if all(src.exists() for src, _, _, _ in poppy_seq) and POPPY_V9_AUDIO.exists():
        parts = []
        for src, dur, is_mm, tag in poppy_seq:
            dst = TMP_DIR / f"{tag}.mp4"
            normalize_clip(src, dst, dur, is_mm=is_mm)
            parts.append(dst)
        out_p = MASTERS_DIR / "Pilote_Coquelicots_V9_MiniMax_H3_1080p30.mp4"
        concat_and_mux(parts, POPPY_V9_AUDIO, out_p, "poppy_minimax")
        save_strip(
            out_p, COMP_DIR / "pilote_coquelicots_v9_minimax_strip.jpg",
            "PILOTE COQUELICOTS V9 FINAL — MiniMax H3 20-step + Multiplan V9 + Lip-Sync FR Parisien",
        )
        if V8_FILM.exists():
            build_side_by_side(
                V8_FILM, 102.0, out_p,
                COMP_DIR / "Comparatif_Poppy_V8_vs_V9_MiniMax_1080p30.mp4",
                26.80, "V8 (Reference)", "V9 MiniMax H3",
            )
        if LTX_POPPY_MASTER.exists():
            build_side_by_side(
                LTX_POPPY_MASTER, 0.0, out_p,
                COMP_DIR / "Comparatif_Poppy_LTX2_vs_MiniMax_1080p30.mp4",
                26.80, "V9 LTX-2 19B", "V9 MiniMax H3",
            )
        print(f"[DONE] {out_p.name} ({round(out_p.stat().st_size / 1048576, 2)} MB)")
    else:
        print("[SKIP] Poppy missing inputs:", [str(s) for s, _, _, _ in poppy_seq if not s.exists()])

    # 2. TIRED FLOWER PILOT V9 MINIMAX H3 HYBRID (24.20 s)
    # Synced to tired_v9_master_48k.wav: narratrice 0.45-5.33s, fleur 6.00-10.85s, lili 11.40-15.70s, merci 19.00-21.32s!
    tired_seq = [
        (MM_DIR / "minimax_tired_approach.mp4",  5.90, True,  "t_01_mm_approach"),
        (TIRED_DET_S03,                          2.70, False, "t_02_flower_cu"),
        (MM_DIR / "minimax_tired_listen.mp4",    2.60, True,  "t_03_mm_listen"),
        (TIRED_DET_S05,                          4.50, False, "t_04_lili_lipsync"),
        (MM_DIR / "minimax_tired_awaken.mp4",    5.90, True,  "t_05_mm_awaken"),
        (TIRED_DET_S08,                          2.60, False, "t_06_hold"),
    ]
    if all(src.exists() for src, _, _, _ in tired_seq) and TIRED_V9_AUDIO.exists():
        parts = []
        for src, dur, is_mm, tag in tired_seq:
            dst = TMP_DIR / f"{tag}.mp4"
            normalize_clip(src, dst, dur, is_mm=is_mm)
            parts.append(dst)
        out_t = MASTERS_DIR / "Pilote_Fleur_Fatiguee_V9_MiniMax_H3_1080p30.mp4"
        concat_and_mux(parts, TIRED_V9_AUDIO, out_t, "tired_minimax")
        save_strip(
            out_t, COMP_DIR / "pilote_fleur_fatiguee_v9_minimax_strip.jpg",
            "PILOTE FLEUR FATIGUEE V9 FINAL — MiniMax H3 20-step + Ecoute + Reveil + FR Parisien",
        )
        if V8_FILM.exists():
            build_side_by_side(
                V8_FILM, 290.5, out_t,
                COMP_DIR / "Comparatif_Fleur_Fatiguee_V8_vs_V9_MiniMax_1080p30.mp4",
                24.20, "V8 (Statique)", "V9 MiniMax H3",
            )
        if LTX_TIRED_MASTER.exists():
            build_side_by_side(
                LTX_TIRED_MASTER, 0.0, out_t,
                COMP_DIR / "Comparatif_Fleur_Fatiguee_LTX2_vs_MiniMax_1080p30.mp4",
                24.20, "V9 LTX-2 19B", "V9 MiniMax H3",
            )
        print(f"[DONE] {out_t.name} ({round(out_t.stat().st_size / 1048576, 2)} MB)")
    else:
        print("[SKIP] Tired Flower missing inputs:", [str(s) for s, _, _, _ in tired_seq if not s.exists()])


if __name__ == "__main__":
    main()
