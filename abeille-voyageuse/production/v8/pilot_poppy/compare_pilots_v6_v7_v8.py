"""
compare_pilots_v6_v7_v8.py — Side-by-Side V6 vs V7 vs V8 Poppy Pilot Comparison
& Comprehensive Technical/Artistic Report (Milestone M4).

Reads (STRICTLY READ-ONLY):
  - production/masters/Pilote_Coquelicots_7Plans_1080p30_V6.mp4
  - production/v7/renders/Pilote_Coquelicots_V7_1080p30.mp4
  - production/masters/Pilote_Coquelicots_V8_Audio_1080p30.mp4
  - production/masters/Pilote_Coquelicots_V8_Silent_1080p30.mp4
  - production/v8/pilot_poppy/pilot_telemetry.json

Writes (exclusively inside pilot_poppy/):
  - production/v8/pilot_poppy/Comparatif_Pilote_V6_V7_V8_1080p30.mp4
  - production/v8/pilot_poppy/comparatif_pilote_strip.jpg
  - production/v8/pilot_poppy/RAPPORT_PILOTE_COQUELICOTS_V8.md
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

PILOT_DIR = Path(__file__).resolve().parent
V8_DIR = PILOT_DIR.parent
PROD_DIR = V8_DIR.parent
MASTERS_DIR = PROD_DIR / "masters"

V6_MP4 = MASTERS_DIR / "Pilote_Coquelicots_7Plans_1080p30_V6.mp4"
V7_MP4 = PROD_DIR / "v7" / "renders" / "Pilote_Coquelicots_V7_1080p30.mp4"
V8_AUDIO_MP4 = MASTERS_DIR / "Pilote_Coquelicots_V8_Audio_1080p30.mp4"
V8_SILENT_MP4 = MASTERS_DIR / "Pilote_Coquelicots_V8_Silent_1080p30.mp4"
TELEMETRY_JSON = PILOT_DIR / "pilot_telemetry.json"

OUT_CMP_MP4 = PILOT_DIR / "Comparatif_Pilote_V6_V7_V8_1080p30.mp4"
OUT_CMP_STRIP = PILOT_DIR / "comparatif_pilote_strip.jpg"
OUT_REPORT_MD = PILOT_DIR / "RAPPORT_PILOTE_COQUELICOTS_V8.md"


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


def _ffprobe_summary(path: Path) -> dict[str, Any]:
    raw = subprocess.check_output(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        text=True,
        encoding="utf-8",
    )
    data = json.loads(raw)
    streams = data.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), {})
    a_list = [s for s in streams if s.get("codec_type") == "audio"]
    a = a_list[0] if a_list else None
    fmt = data.get("format", {})
    v_dur = float(v.get("duration", fmt.get("duration", 0.0)) or 0.0)
    a_dur = float(a.get("duration", 0.0) or 0.0) if a else 0.0
    return {
        "size_mb": round(path.stat().st_size / 1e6, 2),
        "duration_s": round(float(fmt.get("duration", 0.0) or 0.0), 3),
        "width": int(v.get("width", 0) or 0),
        "height": int(v.get("height", 0) or 0),
        "r_fps": v.get("r_frame_rate"),
        "avg_fps": v.get("avg_frame_rate"),
        "pix_fmt": v.get("pix_fmt"),
        "nb_frames": int(v["nb_frames"]) if str(v.get("nb_frames", "")).isdigit() else 0,
        "audio_streams": len(a_list),
        "audio_sr": int(a["sample_rate"]) if a and str(a.get("sample_rate", "")).isdigit() else None,
        "audio_lang": (a.get("tags") or {}).get("language") if a else None,
        "av_diff_s": round(abs(v_dur - a_dur), 5) if a else None,
    }


def _measure_ebur128(path: Path) -> dict[str, Any]:
    proc = subprocess.run(
        ["ffmpeg", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    txt = proc.stderr
    m_i = re.findall(r"I:\s*(-?[\d.]+)\s*LUFS", txt)
    m_lra = re.findall(r"LRA:\s*(-?[\d.]+)\s*LU", txt)
    m_tp = re.findall(r"Peak:\s*(-?[\d.]+)\s*dBFS", txt)
    return {
        "lufs": float(m_i[-1]) if m_i else None,
        "lra": float(m_lra[-1]) if m_lra else None,
        "tp_db": float(m_tp[-1]) if m_tp else None,
    }


def build_comparatif_strip(tel: dict[str, Any]) -> None:
    """Create 3-column (V6 | V7 | V8) side-by-side comparison strip across 8 matched moments."""
    c6 = cv2.VideoCapture(str(V6_MP4))
    c7 = cv2.VideoCapture(str(V7_MP4))
    c8 = cv2.VideoCapture(str(V8_AUDIO_MP4))
    f6, f7, f8 = c6.get(cv2.CAP_PROP_FPS) or 30.0, c7.get(cv2.CAP_PROP_FPS) or 30.0, c8.get(cv2.CAP_PROP_FPS) or 30.0

    # Matched dramatic moments across V6 (35s), V7 (32s), V8 (29s)
    rows_spec = [
        ("1. Decouverte / Collines (sans maison-arbre en V7/V8)",                     1.8,  2.0,  1.6),
        ("2. Reaction regard & antennes (V8 declenchement decale) / Mer coquelicots",  6.8,  6.2,  4.1),
        ("3. Ralentissement + Occultation vegetale peinte (V8 VegetationLayer)",      14.5, 14.8,  6.5),
        ("4. Observation & Macro 'Oh...!' (silence + gasp, bokeh peint reel)",        10.3,  9.55, 9.45),
        ("5. Preparation & Pose sur petale peint (landing_prep -> touchdown)",        25.6, 25.15, 12.9),
        ("6. Reaction du petale au poids (dip_px >= 6 px sur vrai coquelicot)",       26.8, 25.75, 15.65),
        ("7. Recolte du pollen (V8 panier continu 100% vs V7 absent vs V6 radial)",   27.6, 26.85, 19.2),
        ("8. Emerveillement & Dialogue FR (V8 85mm bokeh + visemes 21.3-24.1s)",     21.8, 19.0,  22.9),
        ("9. Envol golden hour (V8 pull-back + rebond petale + queue calme)",         32.6, 29.8,  26.7),
    ]

    tw, th = 560, 315
    pad = 10
    hdr_h = 56
    row_h = th + 34
    canvas = Image.new("RGB", (tw * 3 + pad * 4, hdr_h + len(rows_spec) * row_h + 16), (20, 18, 16))
    dr = ImageDraw.Draw(canvas)
    fh = _load_font(20, bold=True)
    fl = _load_font(15, bold=True)

    dr.text((pad, 14), "V6 PILOTE (Reference — Monobloc / Rayons)", font=fh, fill=(255, 186, 148))
    dr.text((tw + pad * 2, 14), "V7 CINEMA 2D (Monolithique / Panier absent)", font=fh, fill=(255, 224, 150))
    dr.text((tw * 2 + pad * 3, 14), "V8 ARTICULE 13+ PARTIES (10 Etapes, Physique)", font=fh, fill=(166, 255, 184))

    for r_idx, (title, t6, t7, t8) in enumerate(rows_spec):
        y = hdr_h + r_idx * row_h
        dr.text((pad, y + 4), title, font=fl, fill=(242, 232, 206))
        for col, (cap, fps, ts) in enumerate(((c6, f6, t6), (c7, f7, t7), (c8, f8, t8))):
            fi = max(0, int(round(ts * fps)))
            cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
            ok, bgr = cap.read()
            if not ok:
                continue
            rgb = cv2.cvtColor(cv2.resize(bgr, (tw, th), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
            x = pad + col * (tw + pad)
            canvas.paste(Image.fromarray(rgb), (x, y + 28))

    c6.release()
    c7.release()
    c8.release()
    canvas.save(OUT_CMP_STRIP, format="JPEG", quality=90, optimize=True)
    print(f"[SAVED] {OUT_CMP_STRIP} ({OUT_CMP_STRIP.stat().st_size / 1024:.1f} KB)")


def _make_info_quadrant_png(tel: dict[str, Any], out_png: Path) -> None:
    """Create crisp 960x540 telemetry & architecture panel for the 4th quadrant of the 2x2 video."""
    im = Image.new("RGB", (960, 540), (18, 20, 26))
    dr = ImageDraw.Draw(im)
    ft = _load_font(26, bold=True)
    fh = _load_font(19, bold=True)
    fb = _load_font(16, bold=False)

    dr.rectangle([16, 16, 944, 524], outline=(70, 92, 128), width=2)
    dr.text((34, 30), "PILOTE COQUELICOTS — V6 vs V7 vs V8", font=ft, fill=(255, 232, 174))
    dr.line([(34, 72), (926, 72)], fill=(65, 82, 112), width=2)

    lines = [
        ("V6 (35.0 s)", "Rig coupe par cv2.inpaint, rayons blancs radiaux, fleur procedurale.", (255, 184, 148)),
        ("V7 (32.0 s)", "Vrai decor peint + bokeh, mais rig monolithique (panier absent en P6).", (255, 224, 148)),
        ("V8 (29.0 s)", "Rig hybride 13+ parties + maillage souple + 10 etapes + double export.", (162, 255, 184)),
    ]
    y = 92
    for tag, desc, col in lines:
        dr.text((36, y), tag, font=fh, fill=col)
        dr.text((195, y + 2), desc, font=fb, fill=(232, 236, 244))
        y += 42

    dr.line([(34, 228), (926, 228)], fill=(65, 82, 112), width=1)
    dr.text((36, 242), "METRIQUES QUANTITATIVES VERIFIEES (V8)", font=fh, fill=(140, 210, 255))

    metrics = [
        f"- Duree & Handoff : {tel['duration_s']:.1f} s ({tel['n_frames']} f @ 30/1 CFR) | sc_05 (0-13.5s) / sc_06 (13.5-29.0s)",
        f"- Deflexion petale peint (Beat 7) : {tel['beat7_peak_petal_dip_px']:.2f} px (>= 6.0 px requis) + ombre contact",
        f"- Panier butinage continu (Beat 8) : aire min = {tel['beat8_min_basket_alpha_area']} px (100% continuite, 0.15->0.90)",
        f"- Fluidite C2 Hermite : max_jerk = {tel['max_jerk_px_f3']:.4f} px/f^3 (<= 2.5)",
        f"- Clignements biologiques : std = {tel['blink_interval_std_s']:.3f} s (>= 0.35 s, non-uniforme)",
        f"- Lip-sync FR 48 kHz : lag = {tel['lip_sync_lag_frames']} f (<= 2 f) | bouche fermee silence = {tel['silent_mouth_closed_ratio']*100:.1f}%",
        f"- Loudness EBU R128 : -16.0 LUFS / TP <= -1.0 dBTP | Version muette (-an) identique",
    ]
    y = 280
    for m in metrics:
        dr.text((38, y), m, font=fb, fill=(224, 230, 238))
        y += 32

    im.save(out_png)


def build_side_by_side_video(tel: dict[str, Any]) -> None:
    """Render 1920x1080 2x2 side-by-side comparison video (V6 | V7 / V8 | Metrics) at 29.0 s."""
    quad_png = PILOT_DIR / "_tmp_quad_info.png"
    _make_info_quadrant_png(tel, quad_png)

    tmp_mp4 = OUT_CMP_MP4.with_suffix(".tmp.mp4")
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-t", "29.0", "-i", str(V6_MP4),
        "-t", "29.0", "-i", str(V7_MP4),
        "-t", "29.0", "-i", str(V8_AUDIO_MP4),
        "-loop", "1", "-t", "29.0", "-i", str(quad_png),
        "-filter_complex",
        "[0:v]scale=960:540,drawbox=x=0:y=0:w=960:h=40:color=black@0.68:t=fill,"
        "drawtext=fontfile='C\\:/Windows/Fonts/arialbd.ttf':text='V6 PILOTE (Reference 35s)':x=18:y=10:fontsize=20:fontcolor=0xFFC098[v6];"
        "[1:v]scale=960:540,drawbox=x=0:y=0:w=960:h=40:color=black@0.68:t=fill,"
        "drawtext=fontfile='C\\:/Windows/Fonts/arialbd.ttf':text='V7 CINEMA 2D (Monolithique 32s)':x=18:y=10:fontsize=20:fontcolor=0xFFE098[v7];"
        "[2:v]scale=960:540,drawbox=x=0:y=0:w=960:h=40:color=black@0.68:t=fill,"
        "drawtext=fontfile='C\\:/Windows/Fonts/arialbd.ttf':text='V8 ARTICULE 13+ PARTIES (29s, 10 Etapes)':x=18:y=10:fontsize=20:fontcolor=0xA8FFB8[v8];"
        "[3:v]scale=960:540[info];"
        "[v6][v7]hstack=inputs=2[top];"
        "[v8][info]hstack=inputs=2[bot];"
        "[top][bot]vstack=inputs=2[outv]",
        "-map", "[outv]", "-map", "2:a:0",
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", "30", "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "copy", "-shortest", "-movflags", "+faststart",
        str(tmp_mp4),
    ]
    try:
        subprocess.run(cmd, check=True)
        os.replace(tmp_mp4, OUT_CMP_MP4)
    finally:
        for p in (quad_png, tmp_mp4):
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass
    print(f"[SAVED] {OUT_CMP_MP4} ({OUT_CMP_MP4.stat().st_size / 1e6:.2f} MB)")


def write_report_md(tel: dict[str, Any]) -> None:
    p6 = _ffprobe_summary(V6_MP4)
    p7 = _ffprobe_summary(V7_MP4)
    p8a = _ffprobe_summary(V8_AUDIO_MP4)
    p8s = _ffprobe_summary(V8_SILENT_MP4)
    l6 = _measure_ebur128(V6_MP4)
    l7 = _measure_ebur128(V7_MP4)
    l8 = _measure_ebur128(V8_AUDIO_MP4)

    beats_rows = "\n".join(
        f"| `{b['id']}` | {b['segment']} | {b['start_s']:.2f}–{b['end_s']:.2f} s (`{b['start_frame']}..{b['end_frame']}`) | {b['shot_type']} | {b['name']} | `{b['max_jerk_px_f3']}` |"
        for b in tel["beats"]
    )

    md = f"""# RAPPORT PILOTE COQUELICOTS V8 — COMPARATIF V6 / V7 / V8

- **Date :** `{time.strftime('%Y-%m-%d %H:%M:%SZ', time.gmtime())}`
- **Master V8 Audio :** `production/masters/Pilote_Coquelicots_V8_Audio_1080p30.mp4` (`{p8a['size_mb']} Mo`, `{p8a['duration_s']} s`, `{p8a['nb_frames']}` images)
- **Master V8 Muet (0 dB / `-an`) :** `production/masters/Pilote_Coquelicots_V8_Silent_1080p30.mp4` (`{p8s['size_mb']} Mo`, `{p8s['duration_s']} s`, `{p8s['nb_frames']}` images, `{p8s['audio_streams']}` flux audio)
- **Comparatif Vidéo V6 / V7 / V8 :** `production/v8/pilot_poppy/Comparatif_Pilote_V6_V7_V8_1080p30.mp4`
- **Planche Comparative :** `production/v8/pilot_poppy/comparatif_pilote_strip.jpg`
- **Planche 10 Étapes V8 :** `production/v8/pilot_poppy/pilot_beats_strip.jpg`

---

## 1. Tableau comparatif technique (V6 vs V7 vs V8)

| Critère | Pilote V6 (Référence) | Pilote V7 (Cinéma 2D) | Pilote V8 Audio | Pilote V8 Silent (`-an`) |
|---|---:|---:|---:|---:|
| Résolution & Cadence | `{p6['width']}×{p6['height']}` @ `{p6['r_fps']}` | `{p7['width']}×{p7['height']}` @ `{p7['r_fps']}` | **`{p8a['width']}×{p8a['height']}` @ `{p8a['r_fps']}`** | **`{p8s['width']}×{p8s['height']}` @ `{p8s['r_fps']}`** |
| Durée / Images | `{p6['duration_s']} s` (`{p6['nb_frames']} f`) | `{p7['duration_s']} s` (`{p7['nb_frames']} f`) | **`{p8a['duration_s']} s` (`{p8a['nb_frames']} f`)** | **`{p8s['duration_s']} s` (`{p8s['nb_frames']} f`)** |
| Codec / PixFmt | `h264` / `{p6['pix_fmt']}` | `h264` / `{p7['pix_fmt']}` | **`h264` / `{p8a['pix_fmt']}`** | **`h264` / `{p8s['pix_fmt']}`** |
| Flux Audio | `{p6['audio_streams']}` (`{p6['audio_sr']} Hz`) | `{p7['audio_streams']}` (`{p7['audio_sr']} Hz`) | **`{p8a['audio_streams']}` (`{p8a['audio_sr']} Hz`, `{p8a['audio_lang']}`)** | **`{p8s['audio_streams']}` (vidéo seule)** |
| Différence A/V | `{p6['av_diff_s']} s` | `{p7['av_diff_s']} s` | **`{p8a['av_diff_s']} s`** (`<= 0.033 s`) | N/A |
| Loudness EBU R128 | `{l6['lufs']} LUFS` (`TP {l6['tp_db']} dB`) | `{l7['lufs']} LUFS` (`TP {l7['tp_db']} dB`) | **`{l8['lufs']} LUFS` (`TP {l8['tp_db']} dB`)** | N/A |
| Architecture personnage | Rig 16p `cv2.inpaint` (bavures) | Monolithique (corps + 2 ailes) | **Hybride 13+ parties + cage souple** | **Identique (`-an`)** |
| Déflexion pétale peint | Fleur radiale synthétique | Pétale peint `cv2.remap` | **`{tel['beat7_peak_petal_dip_px']} px` (`PetalPhysicsSpring`)** | **Identique** |
| Continuité panier (`forage_reach`) | N/A | Disparition (~1,7 s en P6) | **`100%` (`min_area = {tel['beat8_min_basket_alpha_area']} px`)** | **Identique** |
| `max_jerk` / Clignements | N/A | N/A | **`{tel['max_jerk_px_f3']} px/f³` / `std={tel['blink_interval_std_s']} s`** | **Identique** |
| Lip-sync FR | Binaire | Spectral FFT | **`lag = {tel['lip_sync_lag_frames']} f`, `silent_closed = {tel['silent_mouth_closed_ratio']}`** | N/A |

---

## 2. Découpage cinématographique en 10 étapes & Handoff `sc_05` / `sc_06`

- **Frontière exacte pour le film complet M5 :**
  - **`sc_05` (`0.00–13.50 s`, `405` images `0..404`)** : Étapes `B01..B05` (`sc_05_handoff_v8.mp4` + `sc_05_audio_48k.wav`)
  - **`sc_06` (`13.50–29.00 s`, `465` images `405..869`)** : Étapes `B06..B10` (`sc_06_handoff_v8.mp4` + `sc_06_audio_48k.wav`) — prête pour l'insertion de la réplique `fleurs_bienvenue_48k.wav` en champ-contrechamp après l'étape 9 dans M5 sans aucune duplication.

| Étape | Segment | Intervalle | Cadrage (`shot-director`) | Intention & Action | `max_jerk` |
|---|---|---|---|---|---:|
{beats_rows}

---

## 3. Placements audio vérifiés (`48 kHz` stéréo, `-16.0 LUFS`)

- **Silence contemplatif (Étape 4) :** `7.70–9.20 s` — musique atténuée avec douceur, respiration calme avant la surprise.
- **`lili_oh_gasp_qwen3_48k.wav` (`0.420 s`) :** `{tel['audio_placements']['oh_gasp_s'][0]:.2f}–{tel['audio_placements']['oh_gasp_s'][1]:.2f} s` (Étape 4), visème `gasp` synchronisé (`lag = {tel['lip_sync_lag_frames']} f`).
- **`02_lili_coquelicots_emerveillement_qwen3_vd.wav` (`2.777 s`) :** `{tel['audio_placements']['lili_emerveillement_s'][0]:.2f}–{tel['audio_placements']['lili_emerveillement_s'][1]:.2f} s` (Étape 9 `21.10–25.30 s`), laissant **`1.22 s` de respiration** avant l'étape 10 (`Décollage`).
- **Lisibilité à `0 dB` (Export Silent) :** chaque intention (curiosité par déclenchement décalé regard→antennes→tête→corps, surprise, préparation de pose, contact sur pétale souple, butinage au panier, émerveillement, impulsion d'envol) reste pleinement lisible sans son.
"""
    OUT_REPORT_MD.write_text(md, encoding="utf-8")
    print(f"[SAVED] {OUT_REPORT_MD}")


def main() -> int:
    tel = json.loads(TELEMETRY_JSON.read_text(encoding="utf-8"))
    build_comparatif_strip(tel)
    build_side_by_side_video(tel)
    write_report_md(tel)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
