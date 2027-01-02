#!/usr/bin/env python3
"""
reassemble_pilots_native_fr.py — Rebuild BOTH V14.1 pilots with 100% locked native fr-FR voices.
Preserves previous V14.1 masters untouched; writes *_FR_Natif_1080p30.mp4 with 2-pass -16.0 LUFS.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

V141_DIR = Path(__file__).resolve().parent
V14_H3 = V141_DIR.parent / "v14" / "clips_h3"
V141_H3 = V141_DIR / "clips_h3"
FR_DIR = V141_DIR / "audio_samples_fr_natif"
HD_DIR = V141_DIR / "hd_shots_fr"
MASTER_DIR = V141_DIR / "masters"
TMP_DIR = V141_DIR / "_tmp_fr"
PROJECT_DIR = V141_DIR.parents[1]

for d in (HD_DIR, MASTER_DIR, TMP_DIR):
    d.mkdir(parents=True, exist_ok=True)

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


def render_hd_shot(src: Path, name: str, slow: float, vo: Path | None, vo_delay: float, hold_extra: float) -> tuple[Path, float]:
    dst = HD_DIR / f"{name}.mp4"
    raw_dur = ffprobe_dur(src)
    video_dur = raw_dur * slow
    target_dur = video_dur + hold_extra
    if vo and vo.exists():
        needed = vo_delay + ffprobe_dur(vo) + 0.35
        if needed > target_dur:
            target_dur = needed
    pad_dur = max(0.0, target_dur - video_dur)

    vf = [f"setpts={slow:.4f}*PTS", "scale=1920:1080:flags=lanczos+accurate_rnd", "unsharp=5:5:0.45:5:5:0.0", "noise=alls=4:allf=t+u"]
    if pad_dur > 0.02:
        vf.append(f"tpad=stop_mode=clone:stop_duration={pad_dur:.3f}")
    vf += ["fps=30", "format=yuv420p"]

    inputs = ["-i", str(src)]
    fc = [f"[0:v]{','.join(vf)}[vout]"]
    if has_audio(src):
        fc.append(f"[0:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.25,apad=whole_dur={target_dur:.3f},atrim=0:{target_dur:.3f}[foley]")
    else:
        fc.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{target_dur:.3f}[foley]")
    if vo and vo.exists():
        dms = int(round(vo_delay * 1000))
        inputs += ["-i", str(vo)]
        fc.append(f"[1:a]aresample=48000,aformat=channel_layouts=stereo,adelay={dms}|{dms},volume=1.12,apad=whole_dur={target_dur:.3f},atrim=0:{target_dur:.3f}[vo]")
        fc.append("[foley][vo]amix=inputs=2:duration=longest:dropout_transition=0:normalize=0[aout]")
    else:
        fc.append("[foley]anull[aout]")

    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *inputs,
        "-filter_complex", ";".join(fc),
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "16",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-r", "30", "-fps_mode", "cfr",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-t", f"{target_dur:.3f}", str(dst),
    ], check=True)
    return dst, ffprobe_dur(dst)


def finalize_two_pass(items: list[tuple[Path, float, str]], out_mp4: Path) -> None:
    total = sum(d for _, d, _ in items)
    c_txt = TMP_DIR / f"{out_mp4.stem}_concat.txt"
    c_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p, _, _ in items), encoding="utf-8")
    raw = TMP_DIR / f"{out_mp4.stem}_raw.mp4"
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(c_txt), "-c", "copy", str(raw)], check=True)

    opening_dur = sum(d for _, d, m in items if m == "opening")
    if opening_dur > 0.1:
        meadow_dur = total - opening_dur
        bgm_fc = (
            f"[1:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{opening_dur+0.6:.3f},"
            f"afade=t=in:st=0:d=0.6,afade=t=out:st={max(0.0, opening_dur-0.5):.3f}:d=1.0,volume=0.16[m1];"
            f"[2:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{meadow_dur+0.8:.3f},"
            f"afade=t=in:st=0:d=0.8,afade=t=out:st={max(0.0, meadow_dur-1.2):.3f}:d=1.2,volume=0.16,"
            f"adelay={int(round(opening_dur*1000))}|{int(round(opening_dur*1000))}[m2];"
            f"[m1][m2]amix=inputs=2:duration=longest:normalize=0,apad=whole_dur={total:.3f},atrim=0:{total:.3f}[bgm];"
        )
        m_inputs = ["-i", str(BGM_OPENING), "-i", str(BGM_MEADOW)]
    else:
        bgm_fc = (
            f"[1:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{total+0.5:.3f},"
            f"afade=t=in:st=0:d=1.0,afade=t=out:st={max(0.0, total-1.6):.3f}:d=1.6,volume=0.16,"
            f"apad=whole_dur={total:.3f},atrim=0:{total:.3f}[bgm];"
        )
        m_inputs = ["-i", str(BGM_MEADOW)]

    mix_wav = TMP_DIR / f"{out_mp4.stem}_mix.wav"
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(raw), *m_inputs,
        "-filter_complex",
        f"{bgm_fc}[0:a]asplit=2[fg][sc];"
        "[bgm][sc]sidechaincompress=threshold=0.03:ratio=4:attack=120:release=450[bgm_d];"
        "[fg][bgm_d]amix=inputs=2:duration=first:normalize=0[aout]",
        "-map", "[aout]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(mix_wav),
    ], check=True)

    # 2-pass loudnorm -> exact -16.0 LUFS / -1.5 dBTP!
    p1 = subprocess.run([
        "ffmpeg", "-hide_banner", "-i", str(mix_wav),
        "-af", "loudnorm=I=-16.0:TP=-1.5:LRA=11.0:print_format=json",
        "-f", "null", "-",
    ], capture_output=True, text=True, check=True)
    m = json.loads(re.search(r"\{[^{}]+\}", p1.stderr, re.S).group(0))
    ln2 = (
        f"loudnorm=I=-16.0:TP=-1.5:LRA=11.0:"
        f"measured_I={m['input_i']}:measured_LRA={m['input_lra']}:"
        f"measured_TP={m['input_tp']}:measured_thresh={m['input_thresh']}:"
        f"offset={m['target_offset']}:linear=true"
    )
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(raw), "-i", str(mix_wav),
        "-filter_complex", f"[0:v]fade=t=in:st=0:d=0.45,fade=t=out:st={max(0.0, total-0.7):.3f}:d=0.7,format=yuv420p[vout];[1:a]{ln2}[aout]",
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "16",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-r", "30", "-fps_mode", "cfr", "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2",
        "-metadata:s:a:0", "language=fra",
        str(out_mp4),
    ], check=True)
    print(f"[DONE] {out_mp4.name} ({out_mp4.stat().st_size/1e6:.2f} MB, {total:.2f}s)", flush=True)


def main() -> None:
    pilot_specs = [
        (V141_H3 / "P01_dawn_wake_v141.mp4",     "fr_P01", 1.0,  None,                                 0.0, 0.35, "opening"),
        (V14_H3  / "P02_dawn_departure.mp4",     "fr_P02", 1.0,  FR_DIR / "pilot_s02_lili.wav",        0.2, 0.0,  "opening"),
        (V14_H3  / "P03_poppy_flight.mp4",       "fr_P03", 1.0,  FR_DIR / "pilot_s05_lili.wav",        0.25,0.0,  "meadow"),
        (V141_H3 / "P04_poppy_landing_v141.mp4", "fr_P04", 1.0,  None,                                 0.0, 0.35, "meadow"),
        (V14_H3  / "P05_tired_empathy.mp4",      "fr_P05", 1.0,  FR_DIR / "pilot_s13_lili.wav",        0.25,0.0,  "meadow"),
        (V14_H3  / "P06_organic_healing.mp4",    "fr_P06", 1.15, FR_DIR / "pilot_s13_fleur_merci.wav", 0.3, 0.3,  "meadow"),
    ]
    pilot_hd = [(p, d, m) for s, n, sl, vo, vd, he, m in pilot_specs for p, d in [render_hd_shot(s, n, sl, vo, vd, he)]]
    finalize_two_pass(pilot_hd, MASTER_DIR / "L_Abeille_Voyageuse_Pilote_V14_1_FR_Natif_1080p30.mp4")

    tf_specs = [
        (V14_H3  / "P05_tired_empathy.mp4",       "fr_tf01", 1.25, FR_DIR / "pilot_s13_narratrice.wav",  0.3, 0.0,  "meadow"),
        (V141_H3 / "TF03_lili_worry_cu.mp4",      "fr_tf02", 1.20, FR_DIR / "pilot_s13_lili.wav",        0.35,0.4,  "meadow"),
        (V141_H3 / "TF04_flower_weak_cu.mp4",     "fr_tf03", 1.25, FR_DIR / "pilot_s13_fleur_faible.wav",0.25,0.45, "meadow"),
        (V141_H3 / "TF06_pollen_mid.mp4",         "fr_tf04", 1.35, None,                                 0.0, 0.2,  "meadow"),
        (V14_H3  / "P06_organic_healing.mp4",     "fr_tf05", 1.35, None,                                 0.0, 0.35, "meadow"),
        (V141_H3 / "TF09_flower_thanks_cu.mp4",   "fr_tf06", 1.25, FR_DIR / "pilot_s13_fleur_merci.wav", 0.25,0.4,  "meadow"),
        (V141_H3 / "TF10_lili_tender_smile.mp4",  "fr_tf07", 1.30, None,                                 0.0, 0.8,  "meadow"),
    ]
    tf_hd = [(p, d, m) for s, n, sl, vo, vd, he, m in tf_specs for p, d in [render_hd_shot(s, n, sl, vo, vd, he)]]
    finalize_two_pass(tf_hd, MASTER_DIR / "Pilote_Emotionnel_Fleur_Fatiguee_V14_1_FR_Natif_1080p30.mp4")


if __name__ == "__main__":
    main()
