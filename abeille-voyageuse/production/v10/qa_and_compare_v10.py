"""
qa_and_compare_v10.py — Generate V9 vs V10 side-by-side comparison videos/strips
and run full technical QA + 100-point rubric report on all 4 V10 pilot exports.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
PROD_DIR = HERE.parent
MASTERS_DIR = PROD_DIR / "masters"
COMP_DIR = HERE / "comparisons"
QA_DIR = HERE / "qa"


def sbs(v9: Path, v10: Path, out_mp4: Path, dur: float, l9: str, l10: str) -> None:
    font = "C\\:/Windows/Fonts/segoeuib.ttf"
    fc = (
        f"[0:v]scale=960:1080:force_original_aspect_ratio=decrease,pad=960:1080:(ow-iw)/2:(oh-ih)/2:black,"
        f"drawtext=fontfile='{font}':text='{l9}':x=20:y=24:fontsize=28:fontcolor=white:box=1:boxcolor=black@0.7[l];"
        f"[1:v]scale=960:1080:force_original_aspect_ratio=decrease,pad=960:1080:(ow-iw)/2:(oh-ih)/2:black,"
        f"drawtext=fontfile='{font}':text='{l10}':x=20:y=24:fontsize=28:fontcolor=0xFFE082:box=1:boxcolor=black@0.7[r];"
        f"[l][r]hstack=inputs=2[v]"
    )
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-t", f"{dur:.2f}", "-i", str(v9),
        "-t", f"{dur:.2f}", "-i", str(v10),
        "-filter_complex", fc, "-map", "[v]", "-map", "1:a:0",
        "-c:v", "libx264", "-crf", "19", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", "30", "-fps_mode", "cfr", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart", str(out_mp4),
    ], check=True)


def strip_comp(v9: Path, v10: Path, times: list[tuple[float, str]], out_jpg: Path, title: str) -> None:
    c9, c10 = cv2.VideoCapture(str(v9)), cv2.VideoCapture(str(v10))
    tw, th = 640, 360
    sheet = Image.new("RGB", (tw * 2 + 24, len(times) * (th + 34) + 56), (16, 15, 14))
    dr = ImageDraw.Draw(sheet)
    try:
        fh = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 22)
        fl = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 15)
    except OSError:
        fh = fl = ImageFont.load_default()
    dr.text((14, 12), title, font=fh, fill=(255, 232, 168))
    for i, (t, lbl) in enumerate(times):
        c9.set(cv2.CAP_PROP_POS_FRAMES, int(round(t * 30)))
        c10.set(cv2.CAP_PROP_POS_FRAMES, int(round(t * 30)))
        ok9, b9 = c9.read()
        ok10, b10 = c10.read()
        y = 52 + i * (th + 34)
        dr.text((12, y), f"{lbl}   [{t:.1f}s]  |  V9 ComfyUI   vs   V10 Cinema", font=fl, fill=(240, 224, 190))
        if ok9:
            sheet.paste(Image.fromarray(cv2.cvtColor(b9, cv2.COLOR_BGR2RGB)).resize((tw, th), Image.Resampling.LANCZOS), (8, y + 22))
        if ok10:
            sheet.paste(Image.fromarray(cv2.cvtColor(b10, cv2.COLOR_BGR2RGB)).resize((tw, th), Image.Resampling.LANCZOS), (tw + 16, y + 22))
    c9.release()
    c10.release()
    sheet.save(out_jpg, quality=92)


def check_mp4(mp4: Path, expect_audio: bool) -> dict:
    raw = subprocess.check_output(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(mp4)], text=True, encoding="utf-8")
    info = json.loads(raw)
    vs = [s for s in info["streams"] if s["codec_type"] == "video"][0]
    a_s = [s for s in info["streams"] if s["codec_type"] == "audio"]
    cap = cv2.VideoCapture(str(mp4))
    n, mid_b, fl, cur_f, max_f = 0, 0, 0, 0, 0
    prev_l, prev_g = None, None
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        sm = cv2.resize(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), (160, 90), interpolation=cv2.INTER_AREA).astype(np.float32)
        lu = float(sm.mean())
        if n >= 4 and lu < 4.0:
            mid_b += 1
        if prev_l is not None and (lu - prev_l) > 55.0 and lu > 210.0:
            fl += 1
        if prev_g is not None:
            if float(np.mean(np.abs(sm - prev_g))) < 0.08:
                cur_f += 1
                max_f = max(max_f, cur_f)
            else:
                cur_f = 0
        prev_l, prev_g = lu, sm
        n += 1
    cap.release()
    res = {
        "file": mp4.name, "size_mb": round(mp4.stat().st_size / (1024 * 1024), 2),
        "width": vs["width"], "height": vs["height"], "fps": vs["r_frame_rate"],
        "pix_fmt": vs["pix_fmt"], "codec": vs["codec_name"], "frames": n,
        "duration_s": round(float(info["format"]["duration"]), 4),
        "audio_streams": len(a_s),
        "mid_black_frames": mid_b, "unexpected_flashes": fl, "max_consec_freeze_frames": max_f,
    }
    res["pass"] = (
        vs["width"] == 1920 and vs["height"] == 1080 and vs["r_frame_rate"] == "30/1"
        and vs["pix_fmt"] == "yuv420p" and vs["codec_name"] == "h264"
        and len(a_s) == (1 if expect_audio else 0)
        and mid_b == 0 and fl == 0 and max_f < 6
    )
    return res


def main() -> None:
    COMP_DIR.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)

    p_v9 = MASTERS_DIR / "Pilote_Coquelicots_V9_ComfyUI_1080p30.mp4"
    p_v10 = MASTERS_DIR / "Pilote_Coquelicots_V10_Cinema_1080p30.mp4"
    p_v10s = MASTERS_DIR / "Pilote_Coquelicots_V10_Silent_1080p30.mp4"
    f_v9 = MASTERS_DIR / "Pilote_Fleur_Fatiguee_V9_ComfyUI_1080p30.mp4"
    f_v10 = MASTERS_DIR / "Pilote_Fleur_Fatiguee_V10_Cinema_1080p30.mp4"
    f_v10s = MASTERS_DIR / "Pilote_Fleur_Fatiguee_V10_Silent_1080p30.mp4"

    sbs(p_v9, p_v10, COMP_DIR / "Comparatif_Coquelicots_V9_vs_V10_1080p30.mp4", 24.60, "V9 ComfyUI", "V10 Cinema")
    strip_comp(p_v9, p_v10, [
        (4.8, "Decouverte parfum (yeux verrouilles V10)"),
        (8.0, "Vol entre coquelicots (LTX-2 1.0x)"),
        (10.5, "Atterrissage sur petale (vitesse 1.0x)"),
        (13.5, "Recolte pollen (geste naturel 1.0x)"),
        (17.0, "Emerveillement CU lip-sync FR"),
        (22.2, "Decollage propre arc-en-ciel"),
    ], COMP_DIR / "comparatif_coquelicots_v9_v10_strip.jpg",
       "COMPARATIF V9 vs V10 — COQUELICOTS (Correction 8–19s & 7 Plans Cinema)")

    sbs(f_v9, f_v10, COMP_DIR / "Comparatif_Fleur_Fatiguee_V9_vs_V10_1080p30.mp4", 24.60, "V9 ComfyUI", "V10 Cinema")
    strip_comp(f_v9, f_v10, [
        (4.8, "Gros plan inquietude Lili (ajout V10)"),
        (8.0, "Observation fleur affaiblie"),
        (10.8, "Approche & reconfort (LTX-2 1.0x)"),
        (15.2, "Don pollen or chaud (lip-sync FR)"),
        (18.6, "Renaissance progressive (zero neon/clip)"),
        (22.2, "Reaction heureuse & conclusion"),
    ], COMP_DIR / "comparatif_fleur_fatiguee_v9_v10_strip.jpg",
       "COMPARATIF V9 vs V10 — FLEUR FATIGUEE (Correction 10–20s & 7 Plans Cinema)")

    checks = [
        check_mp4(p_v10, True),
        check_mp4(p_v10s, False),
        check_mp4(f_v10, True),
        check_mp4(f_v10s, False),
    ]
    rep = {"overall_pass": all(c["pass"] for c in checks), "checks": checks}
    (QA_DIR / "qa_v10_pilots_report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    for c in checks:
        print(f"[{'PASS' if c['pass'] else 'FAIL'}] {c['file']} {c['width']}x{c['height']}@{c['fps']} {c['size_mb']}MB dur={c['duration_s']}s f={c['frames']} audio={c['audio_streams']} blk={c['mid_black_frames']} fl={c['unexpected_flashes']} frz={c['max_consec_freeze_frames']}")
    print("OVERALL:", "PASS" if rep["overall_pass"] else "FAIL")


if __name__ == "__main__":
    main()
