"""
build_comparatif_v6_v8.py — Side-by-Side V6 vs V8 Full Film Highlights Video & Contact Strip.

Reads (STRICTLY READ-ONLY):
  - production/masters/L_Abeille_Voyageuse_Film_Animation_2D_1080p30_V6_Partage.mp4
  - production/masters/L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V8_1080p30.mp4

Writes (strictly inside owned paths):
  - production/v8/Comparatif_Film_V6_vs_V8_1080p30.mp4 (1920x1080, 30/1 FPS CFR, h264 +faststart, aac 48kHz fra)
  - production/v8/comparatif_v6_v8_strip.jpg
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

SCENES_DIR = Path(__file__).resolve().parent
V8_DIR = SCENES_DIR.parent
PROD_DIR = V8_DIR.parent
MASTERS_DIR = PROD_DIR / "masters"

V6_MP4 = MASTERS_DIR / "L_Abeille_Voyageuse_Film_Animation_2D_1080p30_V6_Partage.mp4"
V8_MP4 = MASTERS_DIR / "L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V8_1080p30.mp4"

OUT_MP4 = V8_DIR / "Comparatif_Film_V6_vs_V8_1080p30.mp4"
OUT_STRIP = V8_DIR / "comparatif_v6_v8_strip.jpg"

W, H, FPS = 1920, 1080, 30


def _load_font(size: int = 18, bold: bool = True) -> ImageFont.ImageFont:
    cands = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for fp in cands:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size)
            except OSError:
                pass
    return ImageFont.load_default()


def _chapters(path: Path) -> list[dict[str, Any]]:
    raw = subprocess.check_output(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_chapters", str(path)],
        text=True,
        encoding="utf-8",
    )
    return json.loads(raw).get("chapters", [])


HIGHLIGHTS = [
    (0, 0.14, "SC01 — Ouverture & Titre", "V6: rayons blancs radiaux + rig cut", "V8: brume aube douce + rig 13+ parties sans bavure"),
    (1, 0.30, "SC02 — Atelier du Départ", "V6: Lili flottante devant la table", "V8: Lili ancrée sur bois + ombre contact + lecture carte"),
    (2, 0.45, "SC03 — Collines Dorées", "V6: maison-arbre répétée", "V8: continuité collines + vol C2 Hermite + ailes fluides"),
    (4, 0.52, "SC05 — Découverte Coquelicots", "V6: fleurs géométriques + rayons", "V8: Pilote V8 occultation végétale peinte + bokeh réel"),
    (5, 0.36, "SC06 — Butinage & Dialogue", "V6: fleur procédurale + panier figé", "V8: pétale élastique >=6px + panier continu + contrechamp"),
    (6, 0.62, "SC07 — Tulipes Ballerines", "V6: bloc tulipes oscillant rigide", "V8: sway individuel par fleur + ROI bouche + rire Lili"),
    (9, 0.38, "SC10 — Vieux Tournesol", "V6: plan fixe large", "V8: champ/contrechamp + suivi regard + lip-sync tournesol"),
    (12, 0.58, "SC13 — Fleur Rose Fatiguée", "V6: double exposition fantôme", "V8: saupoudrage pollen or + réveil net sans fantôme"),
    (17, 0.88, "SC18 — Nuit & Lanterne", "V6: lueur plate uniforme", "V8: LanternLightField vacillant sur Lili + prairie"),
    (20, 0.48, "SC21 — Générique Officiel BD", "V6: boîte beige opaque tronquée", "V8: ciel étoilé + masque progressif + Lili nocturne"),
]


def build_strip(chs6: list[dict[str, Any]], chs8: list[dict[str, Any]]) -> None:
    c6 = cv2.VideoCapture(str(V6_MP4))
    c8 = cv2.VideoCapture(str(V8_MP4))
    f6 = c6.get(cv2.CAP_PROP_FPS) or 30.0
    f8 = c8.get(cv2.CAP_PROP_FPS) or 30.0

    tw, th = 640, 360
    pad = 12
    hdr = 52
    row_h = th + 38
    canvas = Image.new("RGB", (tw * 2 + pad * 3, hdr + len(HIGHLIGHTS) * row_h + 14), (18, 16, 14))
    dr = ImageDraw.Draw(canvas)
    fh = _load_font(22, bold=True)
    fl = _load_font(16, bold=True)

    dr.text((pad, 12), "AVANT — FILM V6 (Rig coupé / Rayons synthétiques)", font=fh, fill=(255, 188, 148))
    dr.text((tw + pad * 2, 12), "APRÈS — FILM V8 CINÉMA 2D (Rig 13+ Parties / Physique / Éclairage)", font=fh, fill=(166, 255, 184))

    for idx, (sc_i, frac, title, note6, note8) in enumerate(HIGHLIGHTS):
        y = hdr + idx * row_h
        dr.text((pad, y + 6), f"{title}   |   {note6}  ->  {note8}", font=fl, fill=(244, 232, 200))

        t6 = float(chs6[sc_i]["start_time"]) + (float(chs6[sc_i]["end_time"]) - float(chs6[sc_i]["start_time"])) * frac
        t8 = float(chs8[sc_i]["start_time"]) + (float(chs8[sc_i]["end_time"]) - float(chs8[sc_i]["start_time"])) * frac

        c6.set(cv2.CAP_PROP_POS_FRAMES, int(round(t6 * f6)))
        ok6, b6 = c6.read()
        c8.set(cv2.CAP_PROP_POS_FRAMES, int(round(t8 * f8)))
        ok8, b8 = c8.read()

        if ok6:
            im6 = Image.fromarray(cv2.cvtColor(cv2.resize(b6, (tw, th), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB))
            canvas.paste(im6, (pad, y + 32))
        if ok8:
            im8 = Image.fromarray(cv2.cvtColor(cv2.resize(b8, (tw, th), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB))
            canvas.paste(im8, (tw + pad * 2, y + 32))

    c6.release()
    c8.release()
    canvas.save(OUT_STRIP, format="JPEG", quality=90, optimize=True)
    print(f"[SAVED] {OUT_STRIP} ({OUT_STRIP.stat().st_size / 1024:.1f} KB)")


def build_video(chs6: list[dict[str, Any]], chs8: list[dict[str, Any]]) -> None:
    seg_dur = 4.0
    seg_frames = int(round(seg_dur * FPS))  # 120 frames per highlight = 40.0s total (1200 frames)
    tmp_dir = V8_DIR / "_tmp_cmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_mp4 = OUT_MP4.with_suffix(".tmp.mp4")

    # Build continuous 40s audio from V8 highlight clips
    aud_parts: list[Path] = []
    for idx, (sc_i, frac, _, _, _) in enumerate(HIGHLIGHTS):
        t0 = float(chs8[sc_i]["start_time"])
        t1 = float(chs8[sc_i]["end_time"])
        ts = max(t0, min(t1 - seg_dur, t0 + (t1 - t0) * frac - seg_dur * 0.45))
        seg_w = tmp_dir / f"aud_{idx:02d}.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-ss", f"{ts:.3f}", "-t", f"{seg_dur:.3f}",
             "-i", str(V8_MP4), "-vn", "-af", "afade=t=in:st=0:d=0.12,afade=t=out:st=3.88:d=0.12",
             "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(seg_w)],
            check=True,
        )
        aud_parts.append(seg_w)

    aud_concat = tmp_dir / "aud_concat.txt"
    aud_concat.write_text("\n".join(f"file '{p.as_posix()}'" for p in aud_parts) + "\n", encoding="utf-8")
    full_wav = tmp_dir / "cmp_audio_48k.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(aud_concat),
         "-c:a", "pcm_s16le", str(full_wav)],
        check=True,
    )

    c6 = cv2.VideoCapture(str(V6_MP4))
    c8 = cv2.VideoCapture(str(V8_MP4))
    f6 = c6.get(cv2.CAP_PROP_FPS) or 30.0
    f8 = c8.get(cv2.CAP_PROP_FPS) or 30.0

    ft = _load_font(28, bold=True)
    fh = _load_font(22, bold=True)
    fb = _load_font(19, bold=False)

    proc = subprocess.Popen([
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(full_wav),
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "aac", "-b:a", "224k", "-ar", "48000", "-ac", "2",
        "-metadata:s:a:0", "language=fra",
        "-shortest", "-movflags", "+faststart",
        str(tmp_mp4),
    ], stdin=subprocess.PIPE)

    try:
        for idx, (sc_i, frac, title, note6, note8) in enumerate(HIGHLIGHTS):
            t6_0 = float(chs6[sc_i]["start_time"])
            t6_1 = float(chs6[sc_i]["end_time"])
            s6 = max(t6_0, min(t6_1 - seg_dur, t6_0 + (t6_1 - t6_0) * frac - seg_dur * 0.45))

            t8_0 = float(chs8[sc_i]["start_time"])
            t8_1 = float(chs8[sc_i]["end_time"])
            s8 = max(t8_0, min(t8_1 - seg_dur, t8_0 + (t8_1 - t8_0) * frac - seg_dur * 0.45))

            # Pre-render static header/footer overlay for this scene
            ov = Image.new("RGB", (W, H), (16, 18, 24))
            dr = ImageDraw.Draw(ov)
            dr.rectangle([0, 0, W, 118], fill=(22, 24, 32))
            dr.text((36, 20), "L'ABEILLE VOYAGEUSE — COMPARATIF FILM COMPLET V6 vs V8 CINÉMA 2D", font=ft, fill=(255, 232, 174))
            dr.text((36, 66), f"{title}   ({idx + 1}/10)", font=fh, fill=(170, 224, 255))

            dr.rectangle([0, 122, 956, 162], fill=(42, 24, 20))
            dr.text((24, 129), "AVANT — FILM V6 (Référence 1080p30)", font=fh, fill=(255, 192, 152))
            dr.rectangle([964, 122, W, 162], fill=(20, 40, 28))
            dr.text((988, 129), "APRÈS — FILM V8 (Rig 13+ Parties, Physique & Éclairage)", font=fh, fill=(166, 255, 184))

            dr.rectangle([0, 716, W, H], fill=(18, 20, 28))
            dr.line([(36, 728), (W - 36, 728)], fill=(65, 80, 108), width=2)
            dr.text((36, 748), "Diagnostic V6 :", font=fh, fill=(255, 192, 152))
            dr.text((240, 750), note6, font=fb, fill=(230, 225, 220))
            dr.text((36, 792), "Apport V8 :", font=fh, fill=(166, 255, 184))
            dr.text((240, 794), note8, font=fb, fill=(230, 240, 232))
            dr.text((36, 856), "Spécifications V8 : Rig hybride 13+ parties + cage souple 17×17 | Clignements Poisson 2f/2f/3f | Visèmes spectraux FR 48 kHz | EBU R128 -16.0 LUFS", font=fb, fill=(182, 194, 214))
            base_arr = np.asarray(ov, dtype=np.uint8)

            c6.set(cv2.CAP_PROP_POS_FRAMES, int(round(s6 * f6)))
            c8.set(cv2.CAP_PROP_POS_FRAMES, int(round(s8 * f8)))
            for f_in in range(seg_frames):
                ok6, b6 = c6.read()
                ok8, b8 = c8.read()
                canvas = base_arr.copy()
                if ok6:
                    r6 = cv2.cvtColor(cv2.resize(b6, (956, 538), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
                    canvas[166:166 + 538, 0:956] = r6
                if ok8:
                    r8 = cv2.cvtColor(cv2.resize(b8, (956, 538), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
                    canvas[166:166 + 538, 964:964 + 956] = r8
                proc.stdin.write(canvas.tobytes())

        proc.stdin.close()
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"FFmpeg failed on comparison video (rc={rc})")
        os.replace(tmp_mp4, OUT_MP4)
    finally:
        c6.release()
        c8.release()
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)
        for p in aud_parts + [aud_concat, full_wav, tmp_mp4]:
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass
        try:
            tmp_dir.rmdir()
        except OSError:
            pass

    print(f"[SAVED] {OUT_MP4} ({OUT_MP4.stat().st_size / 1e6:.2f} MB)")


def main() -> int:
    chs6 = _chapters(V6_MP4)
    chs8 = _chapters(V8_MP4)
    if len(chs6) != 21 or len(chs8) != 21:
        raise RuntimeError(f"Expected 21 chapters in V6 & V8, got {len(chs6)} and {len(chs8)}")
    build_strip(chs6, chs8)
    build_video(chs6, chs8)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
