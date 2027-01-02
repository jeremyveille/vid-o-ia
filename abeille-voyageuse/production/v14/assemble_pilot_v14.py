#!/usr/bin/env python3
"""
assemble_pilot_v14.py — Clean 1080p30 CFR Assembly & Cinema Sound Mix for V14 Pilot.

- Upscales every MiniMax H3 painted clip cleanly (Lanczos + subtle edge-aware unsharp + fine film grain)
  to 1920x1080, 30/1 FPS CFR (NO morphing optical-flow distortion, NO crossfade ghosts).
- Gentle pacing with slight breathing margin (hard cuts on action, short fade-in/out only at film head/tail).
- Mixes approved V13 metropolitan French voices + native H3 subtle foley + approved music
  (opening_final_48k.wav / bgm_meadow.mp3) with smooth ducking -> -16.0 LUFS, TP <= -1.0 dBTP.
- Outputs:
    masters/L_Abeille_Voyageuse_Pilote_V14_1080p30.mp4
    qa/v14_pilot_film_contact_sheet.jpg
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

V14_DIR = Path(__file__).resolve().parent
PROJECT_DIR = V14_DIR.parents[1]
H3_DIR = V14_DIR / "clips_h3"
HD_DIR = V14_DIR / "hd_shots"
MASTER_DIR = V14_DIR / "masters"
QA_DIR = V14_DIR / "qa"
TMP_DIR = V14_DIR / "_tmp_assemble"

for d in (HD_DIR, MASTER_DIR, QA_DIR, TMP_DIR):
    d.mkdir(parents=True, exist_ok=True)

V13_VOICES = PROJECT_DIR / "production" / "v13" / "audio" / "voices"
BGM_OPENING = PROJECT_DIR / "ghibli_film" / "audio" / "ost" / "opening_final_48k.wav"
BGM_MEADOW = PROJECT_DIR / "assets" / "audio" / "bgm_meadow.mp3"

# Shot order & optional dialogue cues (aligned after natural breathing pauses)
SHOT_PLAN = [
    {"id": "P01_dawn_wake",      "slow": 1.0,  "vo": None,                          "vo_delay": 0.4, "music": "opening"},
    {"id": "P02_dawn_departure", "slow": 1.0,  "vo": "v13_s02_lili_01.wav",         "vo_delay": 0.2, "music": "opening"},
    {"id": "P03_poppy_flight",   "slow": 1.0,  "vo": "v13_s05_lili_01.wav",         "vo_delay": 0.3, "music": "meadow"},
    {"id": "P04_poppy_landing",  "slow": 1.0,  "vo": None,                          "vo_delay": 0.0, "music": "meadow"},
    {"id": "P05_tired_empathy",  "slow": 1.0,  "vo": "v13_s13_lili_01.wav",         "vo_delay": 0.3, "music": "meadow"},
    {"id": "P06_organic_healing","slow": 1.15, "vo": "v13_s13_fleur_02.wav",        "vo_delay": 0.4, "music": "meadow"},
]


def ffprobe_dur(path: Path) -> float:
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)
    ], text=True).strip()
    return float(out)


def has_audio(path: Path) -> bool:
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
        "-of", "csv=p=0", str(path)
    ], text=True).strip()
    return bool(out)


def render_hd_shot(plan: dict) -> tuple[Path, float]:
    sid = plan["id"]
    src = H3_DIR / f"{sid}.mp4"
    if not src.exists():
        raise FileNotFoundError(f"Missing H3 clip: {src}")
    dst = HD_DIR / f"{sid}_1080p30.mp4"

    # Match shot length gently if dialogue is slightly longer than raw clip (max 1.25x hold on last frame)
    raw_dur = ffprobe_dur(src)
    slow = float(plan.get("slow", 1.0))
    video_dur = raw_dur * slow
    vo_path = (V13_VOICES / plan["vo"]) if plan.get("vo") else None
    target_dur = video_dur
    pad_dur = 0.0
    if vo_path and vo_path.exists():
        vo_dur = ffprobe_dur(vo_path)
        needed = float(plan.get("vo_delay", 0.2)) + vo_dur + 0.35
        if needed > target_dur:
            pad_dur = round(needed - target_dur, 3)
            target_dur = round(needed, 3)

    # Video filter: gentle organic 2D upscaling + subtle cel grain + crisp 24->30 CFR pulldown (no optical-flow morph)
    vf_parts = [
        f"setpts={slow:.4f}*PTS",
        "scale=1920:1080:flags=lanczos+accurate_rnd",
        "unsharp=5:5:0.45:5:5:0.0",
        "noise=alls=4:allf=t+u",
        "fps=30",
        "format=yuv420p",
    ]
    if pad_dur > 0.02:
        vf_parts.insert(-2, f"tpad=stop_mode=clone:stop_duration={pad_dur:.3f}")

    # Audio filter: subtle H3 native foley (-14 dB) + clean French dialogue if assigned
    inputs = ["-i", str(src)]
    fc_parts = []
    if has_audio(src):
        fc_parts.append(f"[0:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.28,apad=whole_dur={target_dur:.3f},atrim=0:{target_dur:.3f}[foley]")
    else:
        fc_parts.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{target_dur:.3f}[foley]")

    if vo_path and vo_path.exists():
        delay_ms = int(round(float(plan.get("vo_delay", 0.2)) * 1000))
        inputs += ["-i", str(vo_path)]
        fc_parts.append(
            f"[1:a]aresample=48000,aformat=channel_layouts=stereo,"
            f"adelay={delay_ms}|{delay_ms},volume=1.05,apad=whole_dur={target_dur:.3f},atrim=0:{target_dur:.3f}[vo]"
        )
        fc_parts.append("[foley][vo]amix=inputs=2:duration=longest:dropout_transition=0:normalize=0[aout]")
    else:
        fc_parts.append("[foley]anull[aout]")

    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        *inputs,
        "-filter_complex", f"[0:v]{','.join(vf_parts)}[vout];{';'.join(fc_parts)}",
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "16",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-r", "30", "-fps_mode", "cfr",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-t", f"{target_dur:.3f}",
        str(dst),
    ]
    subprocess.run(cmd, check=True)
    return dst, ffprobe_dur(dst)


def main() -> None:
    hd_files: list[tuple[Path, float, str]] = []
    total_dur = 0.0
    for p in SHOT_PLAN:
        out, dur = render_hd_shot(p)
        print(f"[HD] {out.name}: {dur:.2f}s", flush=True)
        hd_files.append((out, dur, p["music"]))
        total_dur += dur

    # Concat video+shot-audio cleanly (hard cuts, 0 crossfade ghosts)
    concat_txt = TMP_DIR / "concat.txt"
    concat_txt.write_text("\n".join(f"file '{f.as_posix()}'" for f, _, _ in hd_files), encoding="utf-8")
    raw_film = TMP_DIR / "raw_pilot.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-c", "copy", str(raw_film),
    ], check=True)

    # Mix subtle music bed (opening -> meadow) + loudnorm -16 LUFS
    opening_dur = sum(d for _, d, m in hd_files if m == "opening")
    meadow_dur = total_dur - opening_dur
    master_mp4 = MASTER_DIR / "L_Abeille_Voyageuse_Pilote_V14_1080p30.mp4"

    fc = (
        f"[1:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{opening_dur + 0.6:.3f},"
        f"afade=t=in:st=0:d=0.6,afade=t=out:st={max(0.0, opening_dur - 0.5):.3f}:d=1.0,volume=0.18[m1];"
        f"[2:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{meadow_dur + 0.8:.3f},"
        f"afade=t=in:st=0:d=0.8,afade=t=out:st={max(0.0, meadow_dur - 1.2):.3f}:d=1.2,volume=0.18,"
        f"adelay={int(round(opening_dur * 1000))}|{int(round(opening_dur * 1000))}[m2];"
        f"[m1][m2]amix=inputs=2:duration=longest:normalize=0,apad=whole_dur={total_dur:.3f},atrim=0:{total_dur:.3f}[bgm];"
        f"[0:a]asplit=2[fg][sc];"
        f"[bgm][sc]sidechaincompress=threshold=0.03:ratio=4:attack=120:release=450[bgm_d];"
        f"[fg][bgm_d]amix=inputs=2:duration=first:normalize=0,"
        f"loudnorm=I=-16.0:TP=-1.5:LRA=11.0[aout]"
    )

    vf_final = f"fade=t=in:st=0:d=0.45,fade=t=out:st={max(0.0, total_dur - 0.6):.3f}:d=0.6,format=yuv420p"

    fc_final = f"[0:v]{vf_final}[vout];{fc}"

    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(raw_film),
        "-i", str(BGM_OPENING),
        "-i", str(BGM_MEADOW),
        "-filter_complex", fc_final,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "16",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-r", "30", "-fps_mode", "cfr", "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2",
        "-metadata:s:a:0", "language=fra",
        str(master_mp4),
    ], check=True)

    # Full film visual contact sheet (1 frame every 1.5s -> 6x4 grid)
    sheet = QA_DIR / "v14_pilot_film_contact_sheet.jpg"
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(master_mp4),
        "-vf", "fps=1/1.2,scale=480:-1,tile=4x5:margin=4:padding=4:color=0x1c1916",
        "-frames:v", "1", "-q:v", "2",
        str(sheet),
    ], check=True)

    print(f"PILOT MASTER READY: {master_mp4} ({master_mp4.stat().st_size/1e6:.2f} MB, {total_dur:.2f}s)", flush=True)
    print(f"CONTACT SHEET: {sheet}", flush=True)


if __name__ == "__main__":
    main()
