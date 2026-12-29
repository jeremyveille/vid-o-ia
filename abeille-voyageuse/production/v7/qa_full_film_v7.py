"""
qa_full_film_v7.py — Full 21-Scene Automated QA & V6 vs V7 Visual Comparison Generator
for L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V7_1080p30.mp4.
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
V6_MP4 = ROOT / "production" / "masters" / "L_Abeille_Voyageuse_Film_Animation_2D_1080p30_V6_Partage.mp4"
V7_MP4 = ROOT / "production" / "masters" / "L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V7_1080p30.mp4"
QA_DIR = ROOT / "production" / "v7" / "qa"


def load_font(size: int = 18, bold: bool = True) -> ImageFont.ImageFont:
    cands = ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"] if bold else ["C:/Windows/Fonts/segoeui.ttf"]
    for fp in cands:
        if Path(fp).exists():
            return ImageFont.truetype(fp, size)
    return ImageFont.load_default()


def ffprobe_full(path: Path) -> dict:
    out = subprocess.check_output(
        ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", "-show_chapters", str(path)],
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
        "chapters_count": len(data.get("chapters", [])),
        "chapters": data.get("chapters", []),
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


def make_21_scene_sheets(v7_probe: dict) -> None:
    cap = cv2.VideoCapture(str(V7_MP4))
    fps = cap.get(cv2.CAP_PROP_FPS)
    chs = v7_probe["chapters"]
    tw, th = 420, 236
    fnt = load_font(15, bold=True)
    f_h = load_font(22, bold=True)

    rows = []
    for idx, ch in enumerate(chs):
        t0, t1 = float(ch["start_time"]), float(ch["end_time"])
        title = ch["tags"]["title"]
        imgs = []
        for frac in (0.18, 0.52, 0.85):
            fi = int(round((t0 + (t1 - t0) * frac) * fps))
            cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
            ok, bgr = cap.read()
            if not ok:
                continue
            im = Image.fromarray(cv2.cvtColor(cv2.resize(bgr, (tw, th), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB))
            dr = ImageDraw.Draw(im)
            dr.rectangle([0, th - 24, tw, th], fill=(20, 16, 12))
            dr.text((8, th - 21), f"SC{idx+1:02d} {int(frac*100)}% ({fi/fps:.1f}s)", font=fnt, fill=(255, 238, 190))
            imgs.append(im)
        if len(imgs) == 3:
            row = Image.new("RGB", (tw * 3, th + 28), (22, 18, 14))
            dr = ImageDraw.Draw(row)
            dr.text((10, 4), f"{title[:72]} ({t1-t0:.1f}s)", font=fnt, fill=(255, 224, 152))
            for k, im in enumerate(imgs):
                row.paste(im, (k * tw, 26))
            rows.append(row)
    cap.release()

    for part, sl in ((1, rows[:11]), (2, rows[11:])):
        sheet = Image.new("RGB", (tw * 3, len(sl) * (th + 28) + 40), (18, 14, 12))
        dr = ImageDraw.Draw(sheet)
        dr.text((12, 8), f"FILM COMPLET V7 CINÉMA 2D — SCÈNES {'01–11' if part==1 else '12–21'}", font=f_h, fill=(255, 238, 190))
        for i, r in enumerate(sl):
            sheet.paste(r, (0, 40 + i * (th + 28)))
        out = QA_DIR / f"full_film_v7_part{part}.jpg"
        sheet.save(out, quality=88)
        print(f"[SAVED] {out}")


def make_key_v6_vs_v7_comparison(v7_probe: dict) -> None:
    c6 = cv2.VideoCapture(str(V6_MP4))
    c7 = cv2.VideoCapture(str(V7_MP4))
    f6 = c6.get(cv2.CAP_PROP_FPS)
    f7 = c7.get(cv2.CAP_PROP_FPS)
    chs6 = json.loads(subprocess.check_output(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_chapters", str(V6_MP4)], text=True, encoding="utf-8"))["chapters"]
    chs7 = v7_probe["chapters"]

    # Highlight 8 dramatic film-wide upgrades
    picks = [
        (0, 0.16, "SC01 — Ouverture & Titre (aube douce, lisibilité)"),
        (1, 0.45, "SC02 — Atelier (Lili ancrée sur table + lumière bois)"),
        (2, 0.50, "SC03 — Collines (continuité sans maison-arbre)"),
        (4, 0.62, "SC05 — Macro Coquelicots (bokeh peint réel)"),
        (5, 0.62, "SC06 — Butinage (VRAI coquelicot peint + panier)"),
        (9, 0.40, "SC10 — Vieux Tournesol (contrechamp cinéma)"),
        (17, 0.90, "SC18 — Nuit & Lanterne (éclairage nocturne réel)"),
        (20, 0.50, "SC21 — Générique (typographie élégante, zéro boîte beige)"),
    ]
    tw, th = 640, 360
    canvas = Image.new("RGB", (tw * 2 + 24, 46 + len(picks) * (th + 34)), (22, 18, 16))
    dr = ImageDraw.Draw(canvas)
    fh = load_font(22, bold=True)
    fl = load_font(17, bold=True)
    dr.text((12, 10), "AVANT — FILM V6", font=fh, fill=(255, 190, 150))
    dr.text((tw + 20, 10), "APRÈS — FILM V7 CINÉMA 2D", font=fh, fill=(180, 255, 190))

    for i, (idx, frac, lbl) in enumerate(picks):
        y = 46 + i * (th + 34)
        dr.text((12, y + 4), lbl, font=fl, fill=(245, 232, 200))
        t6 = float(chs6[idx]["start_time"]) + (float(chs6[idx]["end_time"]) - float(chs6[idx]["start_time"])) * frac
        t7 = float(chs7[idx]["start_time"]) + (float(chs7[idx]["end_time"]) - float(chs7[idx]["start_time"])) * frac
        c6.set(cv2.CAP_PROP_POS_FRAMES, int(round(t6 * f6)))
        ok6, b6 = c6.read()
        c7.set(cv2.CAP_PROP_POS_FRAMES, int(round(t7 * f7)))
        ok7, b7 = c7.read()
        if ok6:
            canvas.paste(Image.fromarray(cv2.cvtColor(cv2.resize(b6, (tw, th), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)), (8, y + 28))
        if ok7:
            canvas.paste(Image.fromarray(cv2.cvtColor(cv2.resize(b7, (tw, th), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)), (tw + 16, y + 28))
    c6.release()
    c7.release()
    out = QA_DIR / "COMPARATIF_FILM_COMPLET_V6_VS_V7.jpg"
    canvas.save(out, quality=90)
    print(f"[SAVED] {out}")


def main() -> int:
    QA_DIR.mkdir(parents=True, exist_ok=True)
    probe = ffprobe_full(V7_MP4)
    loud = measure_loudness(V7_MP4)
    # Full fast decode check
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(V7_MP4), "-f", "null", "-"], check=True)
    report = {"probe": {k: v for k, v in probe.items() if k != "chapters"}, "loudness": loud, "decode_ok": True,
              "chapters_summary": [{"title": c["tags"]["title"], "start_s": round(float(c["start_time"]), 2), "end_s": round(float(c["end_time"]), 2)} for c in probe["chapters"]]}
    (QA_DIR / "qa_full_film_v7_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    make_21_scene_sheets(probe)
    make_key_v6_vs_v7_comparison(probe)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
