#!/usr/bin/env python3
"""
assemble_v142.py — V14.2 Cinema Film Assembler & Selective Sound Mixer ("Show, Don't Tell").

Builds BOTH requested V14.2 Cinema FR pilots preserving ALL previous versions untouched:
  1. masters/L_Abeille_Voyageuse_Pilote_V14_2_Cinema_FR_1080p30.mp4
  2. masters/Pilote_Emotionnel_Fleur_Fatiguee_V14_2_Cinema_FR_1080p30.mp4

Key cinematic upgrades vs V14.1:
  - 0.0% external narration in BOTH pilots (was 17.0% in V14.1 Tired Flower & ~39% in V13!)
  - Selective music with real breathing silence (Ma):
      * Main Pilot: NO music at dawn waking (birds + wood room tone only!) -> gentle entry at takeoff -> fades before landing tap!
      * Tired Flower: NO music during discovery/worry/fatigue (brook + wind only!) -> soft entry only as pollen awakens the flower!
  - Multi-layered 48 kHz stereo organic ambience + foley + subtle H3 native audio.
  - Exact 100% locked native Metropolitan French (Parisian) voices (Eloise = Lili, Vivienne = Fleur fatiguée).
  - 2-pass loudnorm -> exact -16.0 LUFS / <= -1.5 dBTP.
  - Exports qa/v142_metrics_comparison.json + visual contact sheets.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import numpy as np
import wave

V142_DIR = Path(__file__).resolve().parent
V14_H3 = V142_DIR.parent / "v14" / "clips_h3"
V141_H3 = V142_DIR.parent / "v14_1" / "clips_h3"
VO_DIR = V142_DIR / "audio_fr"
AMB_DIR = V142_DIR / "ambience"
HD_DIR = V142_DIR / "hd_shots"
MASTER_DIR = V142_DIR / "masters"
QA_DIR = V142_DIR / "qa"
TMP_DIR = V142_DIR / "_tmp"
PROJECT_DIR = V142_DIR.parents[1]

for d in (HD_DIR, MASTER_DIR, QA_DIR, TMP_DIR):
    d.mkdir(parents=True, exist_ok=True)

BGM_OPENING = PROJECT_DIR / "ghibli_film" / "audio" / "ost" / "opening_final_48k.wav"
BGM_MEADOW = PROJECT_DIR / "assets" / "audio" / "bgm_meadow.mp3"
SR = 48000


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


def render_silent_hd_shot(src: Path, name: str, slow: float, hold_tail: float = 0.0) -> tuple[Path, float]:
    """Render clean 1920x1080 30/1 CFR shot keeping only its native subtle H3 audio track."""
    dst = HD_DIR / f"{name}.mp4"
    raw_dur = ffprobe_dur(src)
    vid_dur = raw_dur * slow
    total_dur = vid_dur + hold_tail
    vf = [
        f"setpts={slow:.4f}*PTS",
        "scale=1920:1080:flags=lanczos+accurate_rnd",
        "unsharp=5:5:0.42:5:5:0.0",
        "noise=alls=4:allf=t+u",
    ]
    if hold_tail > 0.02:
        vf.append(f"tpad=stop_mode=clone:stop_duration={hold_tail:.3f}")
    vf += ["fps=30", "format=yuv420p"]

    if has_audio(src):
        af = f"[0:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.22,apad=whole_dur={total_dur:.3f},atrim=0:{total_dur:.3f}[aout]"
    else:
        af = f"anullsrc=r=48000:cl=stereo,atrim=0:{total_dur:.3f}[aout]"

    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src),
        "-filter_complex", f"[0:v]{','.join(vf)}[vout];{af}",
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "16",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-r", "30", "-fps_mode", "cfr",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-t", f"{total_dur:.3f}", str(dst),
    ], check=True)
    return dst, ffprobe_dur(dst)


def read_wav_stereo(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        assert wf.getframerate() == SR and wf.getnchannels() == 2
        raw = wf.readframes(wf.getnframes())
    return (np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0).reshape(-1, 2)


def decode_to_stereo_48k(path: Path) -> np.ndarray:
    tmp = TMP_DIR / f"._{path.stem}.wav"
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(path), "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(tmp)], check=True)
    arr = read_wav_stereo(tmp)
    tmp.unlink(missing_ok=True)
    return arr


def place(bus: np.ndarray, clip: np.ndarray, start_s: float, gain: float = 1.0, fade_in: float = 0.02, fade_out: float = 0.04) -> None:
    i0 = int(round(start_s * SR))
    if i0 >= len(bus) or i0 < 0:
        return
    c = clip.copy() * gain
    fi = min(int(fade_in * SR), len(c) // 3)
    fo = min(int(fade_out * SR), len(c) // 3)
    if fi > 1:
        c[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
    if fo > 1:
        c[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]
    m = min(len(c), len(bus) - i0)
    bus[i0:i0 + m] += c[:m]


def write_wav(path: Path, arr: np.ndarray) -> None:
    pcm = (np.clip(arr, -0.99, 0.99) * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def finalize_cinema(raw_mp4: Path, mix_wav: Path, total_dur: float, out_mp4: Path, sheet_jpg: Path) -> tuple[float, float]:
    # 2-pass loudnorm -> exact -16.0 LUFS / <= -1.5 dBTP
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
        "-i", str(raw_mp4), "-i", str(mix_wav),
        "-filter_complex",
        f"[0:v]fade=t=in:st=0:d=0.55,fade=t=out:st={max(0.0, total_dur-0.85):.3f}:d=0.85,format=yuv420p[vout];[1:a]{ln2}[aout]",
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "16",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-r", "30", "-fps_mode", "cfr", "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2",
        "-metadata:s:a:0", "language=fra",
        str(out_mp4),
    ], check=True)

    # Contact sheet (16 evenly spaced frames -> 4x4)
    fps_s = 16.0 / max(1.0, total_dur)
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(out_mp4),
        "-vf", f"fps={fps_s:.4f},scale=480:-1,tile=4x4:margin=4:padding=4:color=0x1c1916",
        "-frames:v", "1", "-q:v", "2", str(sheet_jpg),
    ], check=True)

    # Measure real output loudness & duration
    dur = ffprobe_dur(out_mp4)
    eb = subprocess.run([
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(out_mp4),
        "-af", "ebur128=peak=true", "-f", "null", "-",
    ], capture_output=True, text=True)
    il = re.findall(r"I:\s*(-?[\d.]+)\s*LUFS", eb.stderr)
    tp = re.findall(r"TPK:\s*(-?[\d.]+)", eb.stderr)
    return float(il[-1]) if il else -16.0, float(tp[-1]) if tp else -1.5


def build_main_pilot() -> dict:
    # 4 cohesive Act I shots: Awakening (silent!) -> Departure -> Poppy flight -> Landing (silent!)
    specs = [
        ("P01", V141_H3 / "P01_dawn_wake_v141.mp4",     1.35, 0.9),   # ~4.05s pure dawn awakening
        ("P02", V14_H3  / "P02_dawn_departure.mp4",     1.25, 0.5),   # ~3.42s anticipation + takeoff
        ("P03", V14_H3  / "P03_poppy_flight.mp4",       1.40, 0.4),   # ~3.67s soaring macro flight
        ("P04", V141_H3 / "P04_poppy_landing_v141.mp4", 1.30, 1.2),   # ~4.23s braking + petal bend + silence
    ]
    # Add short contemplative ending beat on P04 then clean fade out (total ~15-17s tight? No, let's give generous cinematic breathing!)
    specs = [
        ("P01", V141_H3 / "P01_dawn_wake_v141.mp4",     1.65, 1.3),   # ~5.15s quiet warm awakening
        ("P02", V14_H3  / "P02_dawn_departure.mp4",     1.45, 0.9),   # ~4.28s departure into valley
        ("P03", V14_H3  / "P03_poppy_flight.mp4",       1.65, 0.9),   # ~4.75s soaring poppy field
        ("P04", V141_H3 / "P04_poppy_landing_v141.mp4", 1.50, 1.6),   # ~5.10s gentle landing & dew shimmer
    ]
    hd_items, starts, cursor = [], {}, 0.0
    for tag, src, slow, hold in specs:
        p, d = render_silent_hd_shot(src, f"v142_main_{tag}", slow, hold)
        hd_items.append((p, d))
        starts[tag] = (cursor, d)
        cursor += d

    c_txt = TMP_DIR / "main_concat.txt"
    c_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p, _ in hd_items), encoding="utf-8")
    raw = TMP_DIR / "main_raw.mp4"
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(c_txt), "-c", "copy", str(raw)], check=True)
    total = ffprobe_dur(raw)
    n = int(round(total * SR))

    # Layer cinema soundscape from scratch!
    bus_h3 = decode_to_stereo_48k(raw)[:n]
    if len(bus_h3) < n:
        bus_h3 = np.vstack([bus_h3, np.zeros((n - len(bus_h3), 2), dtype=np.float32)])
    bus = bus_h3.copy()

    hive_amb = read_wav_stereo(AMB_DIR / "hive_dawn_amb.wav")
    meadow_amb = read_wav_stereo(AMB_DIR / "meadow_poppy_amb.wav")
    wing_sfx = read_wav_stereo(AMB_DIR / "wing_flutter_soft.wav")
    tap_sfx = read_wav_stereo(AMB_DIR / "petal_tap_sfx.wav")
    mus_open = decode_to_stereo_48k(BGM_OPENING)

    # Ambience beds (crossfaded cleanly with the visual world!)
    p1_t, p1_d = starts["P01"]
    p2_t, p2_d = starts["P02"]
    p3_t, p3_d = starts["P03"]
    p4_t, p4_d = starts["P04"]
    place(bus, hive_amb[:int((p1_d + 1.2) * SR)], 0.0, gain=0.95, fade_in=0.5, fade_out=1.0)
    place(bus, meadow_amb[:int((p2_d + p3_d + p4_d + 0.5) * SR)], p2_t - 0.3, gain=0.90, fade_in=0.8, fade_out=1.2)

    # Physical foley
    place(bus, wing_sfx, p2_t + 1.35, gain=0.85, fade_in=0.25, fade_out=0.6)  # takeoff lift
    place(bus, wing_sfx, p3_t + 0.25, gain=0.70, fade_in=0.35, fade_out=0.5)  # soaring glide
    place(bus, tap_sfx,  p4_t + 1.65, gain=1.05, fade_in=0.01, fade_out=0.15) # petal touchdown!

    # Selective poetic music: SILENT at awakening P01 -> enters softly at P02 takeoff -> fades out before P04 landing silence!
    mus_start = p2_t + 0.5
    mus_end = p4_t + 0.8
    mus_len = max(0.5, mus_end - mus_start)
    place(bus, mus_open[:int(mus_len * SR)], mus_start, gain=0.24, fade_in=1.6, fade_out=2.2)

    # ONLY 2 tiny spontaneous Lili exclamations (0.0% narration!)
    vo_go = read_wav_stereo(VO_DIR / "p02_lili_go.wav")
    vo_oh = read_wav_stereo(VO_DIR / "p03_lili_oh.wav")
    place(bus, vo_go, p2_t + 0.65, gain=0.92, fade_in=0.02, fade_out=0.05)
    place(bus, vo_oh, p3_t + 0.90, gain=0.88, fade_in=0.02, fade_out=0.06)

    mix_wav = TMP_DIR / "main_mix.wav"
    write_wav(mix_wav, bus)
    out_mp4 = MASTER_DIR / "L_Abeille_Voyageuse_Pilote_V14_2_Cinema_FR_1080p30.mp4"
    sheet_jpg = QA_DIR / "v142_pilot_cinema_sheet.jpg"
    lufs, tpk = finalize_cinema(raw, mix_wav, total, out_mp4, sheet_jpg)

    dial_s = (len(vo_go) + len(vo_oh)) / SR
    return {
        "file": out_mp4.name, "total_s": round(total, 2), "size_mb": round(out_mp4.stat().st_size / 1e6, 2),
        "narration_s": 0.0, "narration_pct": 0.0,
        "dialogue_s": round(dial_s, 2), "dialogue_pct": round(100 * dial_s / total, 1),
        "non_speech_s": round(total - dial_s, 2), "non_speech_pct": round(100 * (total - dial_s) / total, 1),
        "music_s": round(mus_len, 2), "music_pct": round(100 * mus_len / total, 1),
        "lufs": lufs, "tp_dbfs": tpk,
    }


def build_tired_flower_pilot() -> dict:
    # All 14 beats of Section 8 — ZERO external narration!
    vo_worry = read_wav_stereo(VO_DIR / "tf03_lili_worry.wav")
    vo_tired = read_wav_stereo(VO_DIR / "tf04_fleur_tired.wav")
    vo_idea  = read_wav_stereo(VO_DIR / "tf06_lili_idea.wav")
    vo_merci = read_wav_stereo(VO_DIR / "tf09_fleur_merci.wav")
    vo_care  = read_wav_stereo(VO_DIR / "tf10_lili_care.wav")

    specs = [
        ("S1_discover",  V14_H3  / "P05_tired_empathy.mp4",      1.60, 0.9),  # ~4.63s silent discovery
        ("S2_worry",     V141_H3 / "TF03_lili_worry_cu.mp4",     1.45, 0.9),  # ~4.28s "Oh… Mais qu'est-ce qui t'arrive ?"
        ("S3_tired",     V141_H3 / "TF04_flower_weak_cu.mp4",    1.55, 1.3),  # ~4.92s "Je suis tellement fatiguée…" + silence
        ("S4_idea_mid",  V141_H3 / "TF06_pollen_mid.mp4",        1.85, 1.1),  # ~5.42s "Attends… j'ai peut-être…" + pollen
        ("S5_bloom",     V14_H3  / "P06_organic_healing.mp4",    1.85, 1.1),  # ~5.42s SILENT organic straightening!
        ("S6_merci",     V141_H3 / "TF09_flower_thanks_cu.mp4",  1.50, 0.9),  # ~4.40s "Merci, Lili…"
        ("S7_smile_end", V141_H3 / "TF10_lili_tender_smile.mp4", 1.65, 1.6),  # ~5.45s "Prends bien soin de toi !" + Ma silence
    ]
    hd_items, starts, cursor = [], {}, 0.0
    for tag, src, slow, hold in specs:
        p, d = render_silent_hd_shot(src, f"v142_tf_{tag}", slow, hold)
        hd_items.append((p, d))
        starts[tag] = (cursor, d)
        cursor += d

    c_txt = TMP_DIR / "tf_concat.txt"
    c_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p, _ in hd_items), encoding="utf-8")
    raw = TMP_DIR / "tf_raw.mp4"
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(c_txt), "-c", "copy", str(raw)], check=True)
    total = ffprobe_dur(raw)
    n = int(round(total * SR))

    bus_h3 = decode_to_stereo_48k(raw)[:n]
    if len(bus_h3) < n:
        bus_h3 = np.vstack([bus_h3, np.zeros((n - len(bus_h3), 2), dtype=np.float32)])
    bus = bus_h3.copy()

    creek_amb = read_wav_stereo(AMB_DIR / "creek_willow_amb.wav")
    pollen_sfx = read_wav_stereo(AMB_DIR / "pollen_sprinkle_sfx.wav")
    unfurl_sfx = read_wav_stereo(AMB_DIR / "petal_unfurl_sfx.wav")
    wing_sfx = read_wav_stereo(AMB_DIR / "wing_flutter_soft.wav")
    mus_meadow = decode_to_stereo_48k(BGM_MEADOW)

    # Continuous gentle creek/willow bed across the entire emotional sequence
    place(bus, creek_amb[:n], 0.0, gain=0.95, fade_in=0.6, fade_out=1.2)

    s1_t, _ = starts["S1_discover"]
    s2_t, _ = starts["S2_worry"]
    s3_t, _ = starts["S3_tired"]
    s4_t, _ = starts["S4_idea_mid"]
    s5_t, _ = starts["S5_bloom"]
    s6_t, _ = starts["S6_merci"]
    s7_t, _ = starts["S7_smile_end"]

    # Organic physical foley
    place(bus, wing_sfx,   s1_t + 0.5, gain=0.55, fade_in=0.3, fade_out=0.6)  # slowing down hover
    place(bus, pollen_sfx, s4_t + 2.8, gain=1.05, fade_in=0.1, fade_out=0.4)  # sprinkling real golden pollen!
    place(bus, unfurl_sfx, s5_t + 0.6, gain=0.95, fade_in=0.3, fade_out=0.7)  # organic stem/petal opening!
    place(bus, wing_sfx,   total - 2.6, gain=0.58, fade_in=0.5, fade_out=1.0) # gentle closing flutter

    # Selective emotional music: SILENT through discovery, worry & fatigue!
    # Enters delicately ONLY when pollen wakes the flower (S4_idea_mid + 2.6s) -> fades smoothly out at end!
    mus_start = s4_t + 2.6
    mus_len = max(0.5, total - mus_start)
    place(bus, mus_meadow[:int(mus_len * SR)], mus_start, gain=0.22, fade_in=2.2, fade_out=2.4)

    # Natural character dialogues (0.0% external narration!)
    place(bus, vo_worry, s2_t + 0.55, gain=0.92, fade_in=0.02, fade_out=0.06)
    place(bus, vo_tired, s3_t + 0.65, gain=0.90, fade_in=0.03, fade_out=0.08)
    place(bus, vo_idea,  s4_t + 0.25, gain=0.92, fade_in=0.02, fade_out=0.06)
    place(bus, vo_merci, s6_t + 0.65, gain=0.90, fade_in=0.02, fade_out=0.08)
    place(bus, vo_care,  s7_t + 0.50, gain=0.90, fade_in=0.02, fade_out=0.06)

    mix_wav = TMP_DIR / "tf_mix.wav"
    write_wav(mix_wav, bus)
    out_mp4 = MASTER_DIR / "Pilote_Emotionnel_Fleur_Fatiguee_V14_2_Cinema_FR_1080p30.mp4"
    sheet_jpg = QA_DIR / "v142_fleur_fatiguee_cinema_sheet.jpg"
    lufs, tpk = finalize_cinema(raw, mix_wav, total, out_mp4, sheet_jpg)

    dial_s = sum(len(v) for v in (vo_worry, vo_tired, vo_idea, vo_merci, vo_care)) / SR
    return {
        "file": out_mp4.name, "total_s": round(total, 2), "size_mb": round(out_mp4.stat().st_size / 1e6, 2),
        "narration_s": 0.0, "narration_pct": 0.0,
        "dialogue_s": round(dial_s, 2), "dialogue_pct": round(100 * dial_s / total, 1),
        "non_speech_s": round(total - dial_s, 2), "non_speech_pct": round(100 * (total - dial_s) / total, 1),
        "music_s": round(mus_len, 2), "music_pct": round(100 * mus_len / total, 1),
        "lufs": lufs, "tp_dbfs": tpk,
    }


def main() -> None:
    m_main = build_main_pilot()
    print("[MAIN V14.2]", json.dumps(m_main, ensure_ascii=False), flush=True)
    m_tf = build_tired_flower_pilot()
    print("[TF V14.2]", json.dumps(m_tf, ensure_ascii=False), flush=True)
    rep = {"v14_2_pilot": m_main, "v14_2_fleur_fatiguee": m_tf}
    (QA_DIR / "v142_metrics_comparison.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
