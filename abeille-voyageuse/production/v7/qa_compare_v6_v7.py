"""
qa_compare_v6_v7.py — Comprehensive Automated QA + Side-by-Side V6 vs V7 Comparison Generator
for L'Abeille Voyageuse Pilot V7.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
V6_MP4 = ROOT / "production" / "masters" / "Pilote_Coquelicots_7Plans_1080p30_V6.mp4"
V7_MP4 = ROOT / "production" / "v7" / "renders" / "Pilote_Coquelicots_V7_1080p30.mp4"
QA_DIR = ROOT / "production" / "v7" / "qa"
OUT_CMP_MP4 = ROOT / "production" / "v7" / "renders" / "Comparatif_Pilote_V6_vs_V7_1080p30.mp4"


def load_font(size: int = 22, bold: bool = True) -> ImageFont.ImageFont:
    cands = ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"] if bold else ["C:/Windows/Fonts/segoeui.ttf"]
    for fp in cands:
        if Path(fp).exists():
            return ImageFont.truetype(fp, size)
    return ImageFont.load_default()


def ffprobe_info(path: Path) -> dict:
    out = subprocess.check_output(
        ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        text=True, encoding="utf-8",
    )
    data = json.loads(out)
    vs = next(s for s in data["streams"] if s["codec_type"] == "video")
    aus = next(s for s in data["streams"] if s["codec_type"] == "audio")
    return {
        "size_mb": round(path.stat().st_size / 1e6, 2),
        "format_dur_s": round(float(data["format"]["duration"]), 4),
        "v_codec": vs["codec_name"],
        "width": int(vs["width"]),
        "height": int(vs["height"]),
        "r_fps": vs["r_frame_rate"],
        "avg_fps": vs["avg_frame_rate"],
        "pix_fmt": vs["pix_fmt"],
        "color_space": vs.get("color_space"),
        "nb_frames": int(vs["nb_frames"]),
        "v_dur_s": round(float(vs["duration"]), 4),
        "a_codec": aus["codec_name"],
        "sample_rate": int(aus["sample_rate"]),
        "channels": int(aus["channels"]),
        "a_dur_s": round(float(aus["duration"]), 4),
        "av_diff_s": round(abs(float(vs["duration"]) - float(aus["duration"])), 5),
    }


def measure_loudness(path: Path) -> dict:
    p = subprocess.run(
        ["ffmpeg", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    txt = p.stderr
    m_i = re.findall(r"I:\s*(-?[\d.]+)\s*LUFS", txt)
    m_lra = re.findall(r"LRA:\s*(-?[\d.]+)\s*LU", txt)
    m_tp = re.findall(r"Peak:\s*(-?[\d.]+)\s*dBFS", txt)
    return {
        "integrated_lufs": float(m_i[-1]) if m_i else None,
        "lra_lu": float(m_lra[-1]) if m_lra else None,
        "true_peak_dbfs": float(m_tp[-1]) if m_tp else None,
    }


def frame_scan(path: Path) -> dict:
    cap = cv2.VideoCapture(str(path))
    prev = None
    diffs = []
    lumas = []
    black_mid = []
    flashes = []
    dup_run = 0
    max_dup_run = 0
    idx = 0
    n_tot = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        g = cv2.cvtColor(cv2.resize(bgr, (320, 180), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY).astype(np.float32)
        lm = float(g.mean())
        lumas.append(lm)
        if 15 <= idx <= n_tot - 25 and lm < 6.0:
            black_mid.append(idx)
        if prev is not None:
            d = float(np.abs(g - prev).mean())
            diffs.append(d)
            if d < 0.08 and 15 <= idx <= n_tot - 25:
                dup_run += 1
                max_dup_run = max(max_dup_run, dup_run)
            else:
                dup_run = 0
            if lm - float(prev.mean()) > 45.0:
                flashes.append(idx)
        prev = g
        idx += 1
    cap.release()
    return {
        "frames_decoded": idx,
        "luma_mean": round(float(np.mean(lumas)) / 255.0, 3),
        "diff_mean": round(float(np.mean(diffs)), 3),
        "diff_p95": round(float(np.percentile(diffs, 95)), 3),
        "diff_max": round(float(np.max(diffs)), 3),
        "mid_black_frames": len(black_mid),
        "unexpected_flashes": len(flashes),
        "max_dup_run": max_dup_run,
    }


def extract_contact_sheet_v7(path: Path) -> None:
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS)
    picks = [
        ("P1 Approche (2.0s)", 2.0),
        ("P2 Découverte (6.2s)", 6.2),
        ("P3 Macro gasp (9.55s)", 9.55),
        ("P3 Clin œil (11.25s)", 11.25),
        ("P4 Slalom 3/4L (15.3s)", 15.3),
        ("P5a Champ Lili (18.4s)", 18.4),
        ("P5b Contrechamp (21.9s)", 21.9),
        ("P6 Prép. pose (25.15s)", 25.15),
        ("P6 Contact pétale (25.7s)", 25.7),
        ("P6 Butinage (27.0s)", 27.0),
        ("P7 Envol (29.8s)", 29.8),
        ("P7 Respiration (31.0s)", 31.0),
    ]
    tiles = []
    tw, th = 480, 270
    fnt = load_font(18, bold=True)
    for lbl, ts in picks:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(ts * fps)))
        ok, bgr = cap.read()
        if not ok:
            continue
        rgb = cv2.cvtColor(cv2.resize(bgr, (tw, th), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
        im = Image.fromarray(rgb)
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, th - 30, tw, th], fill=(22, 18, 14))
        dr.text((10, th - 26), lbl, font=fnt, fill=(255, 236, 186))
        tiles.append(im)
    cap.release()

    cols, rows = 4, 3
    sheet = Image.new("RGB", (cols * tw, rows * th), (18, 14, 12))
    for i, im in enumerate(tiles):
        sheet.paste(im, ((i % cols) * tw, (i // cols) * th))
    out = QA_DIR / "pilot_v7_contact_sheet.jpg"
    sheet.save(out, quality=92)
    print(f"[SAVED] {out}")


def extract_motion_strips_v7(path: Path) -> None:
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS)
    fnt = load_font(16, bold=True)

    def make_strip(start_s: float, count: int, step_f: int, name: str):
        f0 = int(round(start_s * fps))
        ims = []
        tw, th = 440, 248
        for k in range(count):
            fi = f0 + k * step_f
            cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
            ok, bgr = cap.read()
            if not ok:
                continue
            rgb = cv2.cvtColor(cv2.resize(bgr, (tw, th), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
            im = Image.fromarray(rgb)
            dr = ImageDraw.Draw(im)
            dr.rectangle([6, 6, 175, 32], fill=(20, 16, 14))
            dr.text((12, 9), f"f={fi} ({fi/fps:.2f}s)", font=fnt, fill=(255, 238, 190))
            ims.append(im)
        half = (len(ims) + 1) // 2
        st = Image.new("RGB", (half * tw, 2 * th), (16, 12, 10))
        for i, im in enumerate(ims):
            st.paste(im, ((i % half) * tw, (i // half) * th))
        st.save(QA_DIR / f"{name}.jpg", quality=92)
        print(f"[SAVED] {QA_DIR / f'{name}.jpg'}")

    make_strip(9.35, 8, 3, "strip_v7_p3_wonder")
    make_strip(17.50, 8, 4, "strip_v7_p5a_visemes")
    make_strip(25.00, 8, 8, "strip_v7_p6_landing_forage")
    cap.release()


def build_v6_vs_v7_comparison_sheet() -> None:
    c6 = cv2.VideoCapture(str(V6_MP4))
    c7 = cv2.VideoCapture(str(V7_MP4))
    f6 = c6.get(cv2.CAP_PROP_FPS)
    f7 = c7.get(cv2.CAP_PROP_FPS)
    pairs = [
        ("Plan 1 — Continuité (V6 maison-arbre vs V7 collines/rivière)", 1.8, 2.0),
        ("Plan 2 — Découverte (V6 rayons rigides vs V7 lumière douce + vent)", 6.8, 6.2),
        ("Plan 3 — Macro Oh…! (V6 fleurs procédurales vs V7 bokeh peint réel)", 10.3, 9.55),
        ("Plan 5 — Dialogue (V6 plan fixe 7s vs V7 contrechamp P5b)", 22.0, 21.8),
        ("Plan 6 — Butinage (V6 pétale radial vs V7 VRAI coquelicot peint)", 27.6, 26.8),
        ("Plan 7 — Envol arc-en-ciel (V6 rayons blancs vs V7 golden hour)", 32.8, 29.8),
    ]
    tw, th = 640, 360
    header_h = 44
    row_h = th + 36
    canvas = Image.new("RGB", (tw * 2 + 24, header_h + len(pairs) * row_h), (24, 20, 18))
    dr = ImageDraw.Draw(canvas)
    f_h = load_font(22, bold=True)
    f_lbl = load_font(17, bold=True)
    dr.text((12, 10), "AVANT — PILOTE V6 (Référence)", font=f_h, fill=(255, 190, 150))
    dr.text((tw + 20, 10), "APRÈS — PILOTE V7 (Cinéma 2D)", font=f_h, fill=(180, 255, 190))

    for idx, (title, t6, t7) in enumerate(pairs):
        y = header_h + idx * row_h
        dr.text((12, y + 6), title, font=f_lbl, fill=(245, 232, 200))
        c6.set(cv2.CAP_PROP_POS_FRAMES, int(round(t6 * f6)))
        ok6, bgr6 = c6.read()
        c7.set(cv2.CAP_PROP_POS_FRAMES, int(round(t7 * f7)))
        ok7, bgr7 = c7.read()
        if ok6:
            im6 = Image.fromarray(cv2.cvtColor(cv2.resize(bgr6, (tw, th), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB))
            canvas.paste(im6, (8, y + 30))
        if ok7:
            im7 = Image.fromarray(cv2.cvtColor(cv2.resize(bgr7, (tw, th), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB))
            canvas.paste(im7, (tw + 16, y + 30))
    c6.release()
    c7.release()
    out = QA_DIR / "COMPARATIF_V6_VS_V7_PLANS.jpg"
    canvas.save(out, quality=91)
    print(f"[SAVED] {out}")


def build_side_by_side_video() -> None:
    """Create 1920x1080 side-by-side V6 vs V7 video (32s synced with V7 audio)."""
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-t", "32.0", "-i", str(V6_MP4),
        "-t", "32.0", "-i", str(V7_MP4),
        "-filter_complex",
        "[0:v]scale=960:540,drawbox=x=0:y=0:w=960:h=44:color=black@0.65:t=fill,drawtext=fontfile='C\\:/Windows/Fonts/arialbd.ttf':text='V6 REFERENCE':x=20:y=12:fontsize=22:fontcolor=0xFFC090[v6];"
        "[1:v]scale=960:540,drawbox=x=0:y=0:w=960:h=44:color=black@0.65:t=fill,drawtext=fontfile='C\\:/Windows/Fonts/arialbd.ttf':text='V7 CINEMA 2D':x=20:y=12:fontsize=22:fontcolor=0xB0FFC0[v7];"
        "[v6][v7]hstack=inputs=2,pad=1920:1080:0:270:color=0x161210[outv]",
        "-map", "[outv]", "-map", "1:a:0",
        "-c:v", "libx264", "-crf", "19", "-preset", "medium", "-pix_fmt", "yuv420p", "-r", "30",
        "-c:a", "copy", "-movflags", "+faststart",
        str(OUT_CMP_MP4),
    ]
    subprocess.run(cmd, check=True)
    print(f"[SAVED] {OUT_CMP_MP4} ({OUT_CMP_MP4.stat().st_size / 1e6:.2f} MB)")


def main() -> int:
    QA_DIR.mkdir(parents=True, exist_ok=True)
    probe = ffprobe_info(V7_MP4)
    loud = measure_loudness(V7_MP4)
    scan = frame_scan(V7_MP4)
    report = {"probe": probe, "loudness": loud, "scan": scan}
    (QA_DIR / "qa_pilot_v7_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))

    extract_contact_sheet_v7(V7_MP4)
    extract_motion_strips_v7(V7_MP4)
    build_v6_vs_v7_comparison_sheet()
    build_side_by_side_video()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
