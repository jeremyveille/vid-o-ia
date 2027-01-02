#!/usr/bin/env python3
"""
assemble_v141.py — Assemble ALL V14.1 Video Deliverables (preserving V14 untouched!):

  1. Side-by-side Before/After comparisons for P01 and P04:
       comparisons/P01_before_after_v14_vs_v141.mp4 & .jpg
       comparisons/P04_before_after_v14_vs_v141.mp4 & .jpg
  2. Corrected V14.1 Pilot (1080p30 CFR, -16 LUFS):
       masters/L_Abeille_Voyageuse_Pilote_V14_1_1080p30.mp4
  3. Emotional "La Fleur Fatiguée" Sequence Pilot (25-35s, 10 beats, 1080p30 CFR, -16 LUFS):
       masters/Pilote_Emotionnel_Fleur_Fatiguee_V14_1_1080p30.mp4
       qa/v141_fleur_fatiguee_contact_sheet.jpg
       qa/v141_pilot_contact_sheet.jpg
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

V141_DIR = Path(__file__).resolve().parent
V14_DIR = V141_DIR.parent / "v14"
PROJECT_DIR = V141_DIR.parents[1]

V14_H3 = V14_DIR / "clips_h3"
V141_H3 = V141_DIR / "clips_h3"
HD_DIR = V141_DIR / "hd_shots"
COMP_DIR = V141_DIR / "comparisons"
MASTER_DIR = V141_DIR / "masters"
QA_DIR = V141_DIR / "qa"
TMP_DIR = V141_DIR / "_tmp_assemble"

for d in (HD_DIR, COMP_DIR, MASTER_DIR, QA_DIR, TMP_DIR):
    d.mkdir(parents=True, exist_ok=True)

V13_VOICES = PROJECT_DIR / "production" / "v13" / "audio" / "voices"
V141_SAMPLES = V141_DIR / "audio_samples"
BGM_OPENING = PROJECT_DIR / "ghibli_film" / "audio" / "ost" / "opening_final_48k.wav"
BGM_MEADOW = PROJECT_DIR / "assets" / "audio" / "bgm_meadow.mp3"


def ffprobe_dur(path: Path) -> float:
    return float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path),
    ], text=True).strip())


def has_audio(path: Path) -> bool:
    return bool(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
        "-of", "csv=p=0", str(path),
    ], text=True).strip())


def make_before_after(name: str, old_mp4: Path, new_mp4: Path, frames_to_show: list[int]) -> None:
    """Create side-by-side MP4 + labeled JPG strip comparing V14 vs V14.1."""
    out_mp4 = COMP_DIR / f"{name}_before_after_v14_vs_v141.mp4"
    out_jpg = COMP_DIR / f"{name}_before_after_v14_vs_v141.jpg"
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(old_mp4), "-i", str(new_mp4),
        "-filter_complex",
        "[0:v]scale=960:540:flags=lanczos[l];[1:v]scale=960:540:flags=lanczos[r];"
        "[l][r]hstack=inputs=2,fps=30,format=yuv420p[v]",
        "-map", "[v]", "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "17",
        "-r", "30", "-fps_mode", "cfr", str(out_mp4),
    ], check=True)

    import cv2
    cap_l = cv2.VideoCapture(str(old_mp4))
    cap_r = cv2.VideoCapture(str(new_mp4))
    fl, fr = [], []
    while True:
        ok, im = cap_l.read()
        if not ok:
            break
        fl.append(cv2.cvtColor(im, cv2.COLOR_BGR2RGB))
    while True:
        ok, im = cap_r.read()
        if not ok:
            break
        fr.append(cv2.cvtColor(im, cv2.COLOR_BGR2RGB))
    cap_l.release()
    cap_r.release()

    tw, th = 480, 274
    rows = len(frames_to_show)
    sheet = Image.new("RGB", (tw * 2 + 12, rows * (th + 26) + 34), (24, 21, 18))
    d = ImageDraw.Draw(sheet)
    d.text((16, 8), f"{name} — V14 ORIGINAL (AVANT)", fill=(255, 160, 120))
    d.text((tw + 24, 8), f"{name} — V14.1 CORRIGE (APRES)", fill=(140, 240, 160))
    for ri, fi in enumerate(frames_to_show):
        y = 32 + ri * (th + 26)
        idx_l = min(fi, len(fl) - 1)
        idx_r = min(fi, len(fr) - 1)
        sheet.paste(Image.fromarray(fl[idx_l]).resize((tw, th), Image.Resampling.LANCZOS), (4, y))
        sheet.paste(Image.fromarray(fr[idx_r]).resize((tw, th), Image.Resampling.LANCZOS), (tw + 8, y))
        d.text((10, y + th + 4), f"Frame {idx_l} ({idx_l/24:.2f}s)", fill=(230, 224, 210))
        d.text((tw + 14, y + th + 4), f"Frame {idx_r} ({idx_r/24:.2f}s)", fill=(230, 224, 210))
    sheet.save(out_jpg, quality=92)
    print(f"[COMPARE] {out_mp4.name} & {out_jpg.name}", flush=True)


def render_hd_shot(src: Path, out_name: str, slow: float = 1.0, vo: Path | None = None, vo_delay: float = 0.25, hold_extra: float = 0.0) -> tuple[Path, float]:
    dst = HD_DIR / f"{out_name}.mp4"
    raw_dur = ffprobe_dur(src)
    video_dur = raw_dur * slow
    target_dur = video_dur + hold_extra
    if vo and vo.exists():
        needed = vo_delay + ffprobe_dur(vo) + 0.35
        if needed > target_dur:
            target_dur = needed
    pad_dur = max(0.0, target_dur - video_dur)

    vf_parts = [
        f"setpts={slow:.4f}*PTS",
        "scale=1920:1080:flags=lanczos+accurate_rnd",
        "unsharp=5:5:0.45:5:5:0.0",
        "noise=alls=4:allf=t+u",
    ]
    if pad_dur > 0.02:
        vf_parts.append(f"tpad=stop_mode=clone:stop_duration={pad_dur:.3f}")
    vf_parts += ["fps=30", "format=yuv420p"]

    inputs = ["-i", str(src)]
    fc = [f"[0:v]{','.join(vf_parts)}[vout]"]
    if has_audio(src):
        fc.append(f"[0:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.28,apad=whole_dur={target_dur:.3f},atrim=0:{target_dur:.3f}[foley]")
    else:
        fc.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{target_dur:.3f}[foley]")

    if vo and vo.exists():
        d_ms = int(round(vo_delay * 1000))
        inputs += ["-i", str(vo)]
        fc.append(f"[1:a]aresample=48000,aformat=channel_layouts=stereo,adelay={d_ms}|{d_ms},volume=1.08,apad=whole_dur={target_dur:.3f},atrim=0:{target_dur:.3f}[vo]")
        fc.append("[foley][vo]amix=inputs=2:duration=longest:dropout_transition=0:normalize=0[aout]")
    else:
        fc.append("[foley]anull[aout]")

    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        *inputs,
        "-filter_complex", ";".join(fc),
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "16",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-r", "30", "-fps_mode", "cfr",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-t", f"{target_dur:.3f}",
        str(dst),
    ], check=True)
    return dst, ffprobe_dur(dst)


def finalize_film(hd_items: list[tuple[Path, float, str]], out_mp4: Path, sheet_jpg: Path, grid: str = "4x5") -> None:
    total = sum(d for _, d, _ in hd_items)
    c_txt = TMP_DIR / f"{out_mp4.stem}_concat.txt"
    c_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p, _, _ in hd_items), encoding="utf-8")
    raw = TMP_DIR / f"{out_mp4.stem}_raw.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(c_txt), "-c", "copy", str(raw),
    ], check=True)

    opening_dur = sum(d for _, d, m in hd_items if m == "opening")
    if opening_dur > 0.1:
        meadow_dur = total - opening_dur
        bgm_fc = (
            f"[1:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{opening_dur+0.6:.3f},"
            f"afade=t=in:st=0:d=0.6,afade=t=out:st={max(0.0, opening_dur-0.5):.3f}:d=1.0,volume=0.17[m1];"
            f"[2:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{meadow_dur+0.8:.3f},"
            f"afade=t=in:st=0:d=0.8,afade=t=out:st={max(0.0, meadow_dur-1.2):.3f}:d=1.2,volume=0.17,"
            f"adelay={int(round(opening_dur*1000))}|{int(round(opening_dur*1000))}[m2];"
            f"[m1][m2]amix=inputs=2:duration=longest:normalize=0,apad=whole_dur={total:.3f},atrim=0:{total:.3f}[bgm];"
        )
        m_inputs = ["-i", str(BGM_OPENING), "-i", str(BGM_MEADOW)]
    else:
        bgm_fc = (
            f"[1:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{total+0.5:.3f},"
            f"afade=t=in:st=0:d=1.0,afade=t=out:st={max(0.0, total-1.6):.3f}:d=1.6,volume=0.17,"
            f"apad=whole_dur={total:.3f},atrim=0:{total:.3f}[bgm];"
        )
        m_inputs = ["-i", str(BGM_MEADOW)]

    fc = (
        f"[0:v]fade=t=in:st=0:d=0.45,fade=t=out:st={max(0.0, total-0.7):.3f}:d=0.7,format=yuv420p[vout];"
        f"{bgm_fc}"
        "[0:a]asplit=2[fg][sc];"
        "[bgm][sc]sidechaincompress=threshold=0.03:ratio=4:attack=120:release=450[bgm_d];"
        "[fg][bgm_d]amix=inputs=2:duration=first:normalize=0,"
        "loudnorm=I=-16.0:TP=-1.5:LRA=11.0[aout]"
    )
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(raw), *m_inputs,
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "16",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-r", "30", "-fps_mode", "cfr", "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2",
        "-metadata:s:a:0", "language=fra",
        str(out_mp4),
    ], check=True)

    fps_sample = 1.0 / max(1.0, total / 16.0)
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(out_mp4),
        "-vf", f"fps={fps_sample:.4f},scale=480:-1,tile={grid}:margin=4:padding=4:color=0x1c1916",
        "-frames:v", "1", "-q:v", "2", str(sheet_jpg),
    ], check=True)
    print(f"[MASTER] {out_mp4.name} ({out_mp4.stat().st_size/1e6:.2f} MB, {total:.2f}s) | {sheet_jpg.name}", flush=True)


def main() -> None:
    # 1. Before / After comparisons (P01 & P04)
    make_before_after("P01", V14_H3 / "P01_dawn_wake.mp4", V141_H3 / "P01_dawn_wake_v141.mp4", [18, 24, 28, 34, 48])
    make_before_after("P04", V14_H3 / "P04_poppy_landing.mp4", V141_H3 / "P04_poppy_landing_v141.mp4", [14, 18, 22, 26, 40])

    # 2. Corrected V14.1 Pilot (uses new P01 & P04 + preserved V14 P02/P03/P05/P06 + fresh V14.1 French voices where available!)
    def pick_vo(v141_name: str | None, fallback_v13: str | None) -> Path | None:
        if v141_name and (V141_SAMPLES / v141_name).exists():
            return V141_SAMPLES / v141_name
        if fallback_v13 and (V13_VOICES / fallback_v13).exists():
            return V13_VOICES / fallback_v13
        return None

    pilot_specs = [
        (V141_H3 / "P01_dawn_wake_v141.mp4",     "v141_P01", 1.0,  None,                                         0.0, 0.35, "opening"),
        (V14_H3  / "P02_dawn_departure.mp4",     "v141_P02", 1.0,  pick_vo(None, "v13_s02_lili_01.wav"),         0.2, 0.0,  "opening"),
        (V14_H3  / "P03_poppy_flight.mp4",       "v141_P03", 1.0,  pick_vo(None, "v13_s05_lili_01.wav"),         0.25,0.0,  "meadow"),
        (V141_H3 / "P04_poppy_landing_v141.mp4", "v141_P04", 1.0,  None,                                         0.0, 0.35, "meadow"),
        (V14_H3  / "P05_tired_empathy.mp4",      "v141_P05", 1.0,  pick_vo(None, "v13_s13_lili_01.wav"),         0.25,0.0,  "meadow"),
        (V14_H3  / "P06_organic_healing.mp4",    "v141_P06", 1.15, pick_vo("fleur_fatiguee_guerie_v141.wav", "v13_s13_fleur_02.wav"), 0.3, 0.3, "meadow"),
    ]
    pilot_hd = [(p, d, m) for src, nm, sl, vo, vd, he, m in pilot_specs for p, d in [render_hd_shot(src, nm, sl, vo, vd, he)]]
    finalize_film(pilot_hd, MASTER_DIR / "L_Abeille_Voyageuse_Pilote_V14_1_1080p30.mp4", QA_DIR / "v141_pilot_contact_sheet.jpg", grid="4x4")

    # 3. Emotional "La Fleur Fatiguée" Sequence Pilot (25-35s, all 10 dramatic beats!)
    tf_specs = [
        # Beats 1-2: Discover drooping flower & slow down
        (V14_H3  / "P05_tired_empathy.mp4",       "tf_01_discover",  1.25, pick_vo(None, "v13_s13_narratrice_01.wav"),                        0.3, 0.0,  "meadow"),
        # Beat 3: Intimate close-up revealing Lili's worry
        (V141_H3 / "TF03_lili_worry_cu.mp4",      "tf_02_worry_cu",  1.20, pick_vo(None, "v13_s13_lili_01.wav"),                              0.35,0.4,  "meadow"),
        # Beat 4: Reverse close-up — flower explains its fatigue
        (V141_H3 / "TF04_flower_weak_cu.mp4",     "tf_03_weak_cu",   1.25, pick_vo("fleur_fatiguee_faible_v141.wav", "v13_s13_fleur_01.wav"), 0.25,0.45, "meadow"),
        # Beats 5-7: Offer pollen & FIRST half of organic straightening (FL2VA start -> mid!)
        (V141_H3 / "TF06_pollen_mid.mp4",         "tf_04_offer_mid", 1.35, None,                                                                0.0, 0.2,  "meadow"),
        # Beat 8: SECOND half — petals visibly finish opening tall (reusing P06!)
        (V14_H3  / "P06_organic_healing.mp4",     "tf_05_full_bloom",1.35, None,                                                                0.0, 0.35, "meadow"),
        # Beat 9: Reverse close-up — radiant healed flower thanks Lili
        (V141_H3 / "TF09_flower_thanks_cu.mp4",   "tf_06_thanks_cu", 1.25, pick_vo("fleur_fatiguee_guerie_v141.wav", "v13_s13_fleur_02.wav"), 0.25,0.4,  "meadow"),
        # Beat 10: Contemplative quiet closing smile of Lili
        (V141_H3 / "TF10_lili_tender_smile.mp4",  "tf_07_tender_end",1.30, None,                                                                0.0, 0.8,  "meadow"),
    ]
    tf_hd = [(p, d, m) for src, nm, sl, vo, vd, he, m in tf_specs for p, d in [render_hd_shot(src, nm, sl, vo, vd, he)]]
    finalize_film(tf_hd, MASTER_DIR / "Pilote_Emotionnel_Fleur_Fatiguee_V14_1_1080p30.mp4", QA_DIR / "v141_fleur_fatiguee_contact_sheet.jpg", grid="4x4")


if __name__ == "__main__":
    main()
