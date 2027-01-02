#!/usr/bin/env python3
"""
build_audio_v142.py — V14.2 Cinema Sound Design & Locked Native fr-FR Dialogue Builder.

- Zero external narration in both pilots (0.0%).
- 100% native Metropolitan French (Parisian) locked voices via edge-tts:
    Lili           = fr-FR-EloiseNeural
    Fleur fatiguée = fr-FR-VivienneMultilingualNeural (same voice weak & healed!)
- Procedural 48 kHz stereo cinema nature ambience & foley beds (layered, airy, organic):
    hive_dawn_amb.wav        (warm wood room tone + gentle breeze + distant morning birds)
    meadow_poppy_amb.wav     (tall grass breeze + soft distant birds + warm open air)
    creek_willow_amb.wav     (rippling shallow brook + willow leaf rustle + hushed calm)
    wing_flutter_soft.wav    (delicate translucent bee wing hum for takeoff/flight)
    pollen_sprinkle_sfx.wav  (soft delicate dry matte pollen dust patter)
    petal_unfurl_sfx.wav     (subtle warm papery petal/stem straightening rustle)
    petal_tap_sfx.wav        (tiny soft touch-down tap on crimson poppy petal)
"""
from __future__ import annotations

import asyncio
import json
import subprocess
from pathlib import Path

import edge_tts
import numpy as np
from scipy import signal
import wave

V142_DIR = Path(__file__).resolve().parent
VO_DIR = V142_DIR / "audio_fr"
AMB_DIR = V142_DIR / "ambience"
VO_DIR.mkdir(parents=True, exist_ok=True)
AMB_DIR.mkdir(parents=True, exist_ok=True)

SR = 48000


def write_wav(path: Path, stereo: np.ndarray) -> None:
    arr = np.clip(stereo, -0.98, 0.98)
    pcm = (arr * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def bp_noise(n: int, lo: float, hi: float, rng: np.random.Generator) -> np.ndarray:
    x = rng.standard_normal(n).astype(np.float32)
    sos = signal.butter(3, [lo, hi], btype="bandpass", fs=SR, output="sos")
    return signal.sosfiltfilt(sos, x).astype(np.float32)


def lp_noise(n: int, cutoff: float, rng: np.random.Generator) -> np.ndarray:
    x = rng.standard_normal(n).astype(np.float32)
    sos = signal.butter(3, cutoff, btype="lowpass", fs=SR, output="sos")
    return signal.sosfiltfilt(sos, x).astype(np.float32)


def add_bird_chirp(buf: np.ndarray, t_s: float, f0: float, f1: float, dur_s: float, gain: float, pan: float) -> None:
    i0 = int(t_s * SR)
    m = int(dur_s * SR)
    if i0 + m >= len(buf):
        return
    t = np.linspace(0, dur_s, m, endpoint=False, dtype=np.float32)
    freq = f0 + (f1 - f0) * (t / dur_s) + 180.0 * np.sin(2 * np.pi * 16.0 * t)
    phase = 2 * np.pi * np.cumsum(freq) / SR
    env = np.sin(np.pi * t / dur_s) ** 2
    chirp = (np.sin(phase) + 0.18 * np.sin(2 * phase)) * env * gain
    buf[i0:i0 + m, 0] += chirp * (1.0 - pan)
    buf[i0:i0 + m, 1] += chirp * pan


def build_ambience_and_sfx() -> None:
    rng = np.random.default_rng(142027)

    # 1. Cozy wooden beehive dawn ambience (12s)
    n = 12 * SR
    t = np.arange(n, dtype=np.float32) / SR
    room = np.column_stack([lp_noise(n, 220, rng) * 0.035, lp_noise(n, 220, rng) * 0.035])
    breeze_env = 0.55 + 0.45 * np.sin(2 * np.pi * 0.13 * t)
    breeze = np.column_stack([
        bp_noise(n, 260, 1100, rng) * 0.018 * breeze_env,
        bp_noise(n, 280, 1200, rng) * 0.018 * breeze_env,
    ])
    hive = room + breeze
    for ts, f0, f1, d, p in [(1.1, 2900, 3800, 0.14, 0.25), (1.32, 3400, 4200, 0.11, 0.25), (4.6, 2600, 3200, 0.16, 0.78), (8.2, 3100, 3900, 0.13, 0.35), (8.45, 3600, 2900, 0.15, 0.35)]:
        add_bird_chirp(hive, ts, f0, f1, d, 0.022, p)
    write_wav(AMB_DIR / "hive_dawn_amb.wav", hive)

    # 2. Meadow poppy breeze & open morning sky (14s)
    n = 14 * SR
    t = np.arange(n, dtype=np.float32) / SR
    gust_l = 0.5 + 0.5 * np.sin(2 * np.pi * 0.17 * t) * np.cos(2 * np.pi * 0.05 * t)
    gust_r = 0.5 + 0.5 * np.sin(2 * np.pi * 0.17 * t + 0.6) * np.cos(2 * np.pi * 0.05 * t)
    meadow = np.column_stack([
        bp_noise(n, 320, 2400, rng) * 0.032 * gust_l + lp_noise(n, 180, rng) * 0.025,
        bp_noise(n, 340, 2500, rng) * 0.032 * gust_r + lp_noise(n, 180, rng) * 0.025,
    ])
    for ts, f0, f1, d, p in [(0.8, 3200, 4400, 0.13, 0.72), (1.0, 3700, 4600, 0.10, 0.72), (5.5, 2800, 3600, 0.15, 0.22), (10.3, 3000, 3900, 0.14, 0.6)]:
        add_bird_chirp(meadow, ts, f0, f1, d, 0.018, p)
    write_wav(AMB_DIR / "meadow_poppy_amb.wav", meadow)

    # 3. Quiet willow creek brook ambience (42s — generous continuous bed for Tired Flower!)
    n = 42 * SR
    t = np.arange(n, dtype=np.float32) / SR
    w_env = 0.65 + 0.20 * np.sin(2 * np.pi * 0.42 * t) + 0.15 * np.sin(2 * np.pi * 1.15 * t + 0.9)
    brook_l = bp_noise(n, 480, 3200, rng) * 0.036 * w_env + lp_noise(n, 320, rng) * 0.026
    brook_r = bp_noise(n, 520, 3400, rng) * 0.036 * np.roll(w_env, 12000) + lp_noise(n, 320, rng) * 0.026
    leaves_env = 0.4 + 0.6 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.09 * t))
    leaves_l = bp_noise(n, 1800, 5200, rng) * 0.012 * leaves_env
    leaves_r = bp_noise(n, 1800, 5200, rng) * 0.012 * leaves_env
    creek = np.column_stack([brook_l + leaves_l, brook_r + leaves_r])
    # Gentle water droplets/bubbles
    for k in range(36):
        ts = float(rng.uniform(0.3, 41.2))
        f_b = float(rng.uniform(680, 1450))
        add_bird_chirp(creek, ts, f_b, f_b * 1.35, 0.045, 0.010, float(rng.uniform(0.2, 0.8)))
    # Distant quiet songbirds
    for ts, f0, f1, d, p in [(2.2, 2700, 3500, 0.14, 0.8), (11.5, 3100, 3800, 0.12, 0.2), (24.0, 2900, 3600, 0.15, 0.75), (35.5, 3300, 4100, 0.12, 0.25)]:
        add_bird_chirp(creek, ts, f0, f1, d, 0.013, p)
    write_wav(AMB_DIR / "creek_willow_amb.wav", creek)

    # 4. Delicate bee wing flutter hum (3.5s)
    n = int(3.5 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    f = 195.0 + 18.0 * np.sin(2 * np.pi * 2.2 * t)
    hum = (0.65 * np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.25 * np.sin(4 * np.pi * np.cumsum(f) / SR))
    env = np.sin(np.pi * np.clip(t / 3.5, 0, 1)) ** 0.7
    wing = hum * env * 0.032 + bp_noise(n, 350, 950, rng) * 0.010 * env
    write_wav(AMB_DIR / "wing_flutter_soft.wav", np.column_stack([wing * 0.9, wing * 1.0]))

    # 5. Soft golden pollen sprinkle (2.2s)
    n = int(2.2 * SR)
    pollen = np.zeros((n, 2), dtype=np.float32)
    for _ in range(95):
        i0 = int(rng.uniform(0.05, 2.05) * SR)
        m = int(0.012 * SR)
        if i0 + m < n:
            grain = bp_noise(m, 3200, 8200, rng) * np.hanning(m) * float(rng.uniform(0.015, 0.045))
            pan = float(rng.uniform(0.35, 0.75))
            pollen[i0:i0 + m, 0] += grain * (1.0 - pan)
            pollen[i0:i0 + m, 1] += grain * pan
    write_wav(AMB_DIR / "pollen_sprinkle_sfx.wav", pollen)

    # 6. Subtle papery petal unfurling rustle (2.8s)
    n = int(2.8 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    env = np.sin(np.pi * t / 2.8) ** 1.4
    rustle = bp_noise(n, 1400, 5600, rng) * 0.022 * env
    write_wav(AMB_DIR / "petal_unfurl_sfx.wav", np.column_stack([rustle * 0.75, rustle * 1.0]))

    # 7. Tiny soft landing tap on poppy petal (0.5s)
    n = int(0.5 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    tap = (np.sin(2 * np.pi * 165 * t) * np.exp(-28.0 * t) * 0.14 +
           bp_noise(n, 500, 2200, rng) * np.exp(-42.0 * t) * 0.06)
    write_wav(AMB_DIR / "petal_tap_sfx.wav", np.column_stack([tap, tap]))

    print(f"[SFX] Built 7 stereo 48kHz nature ambience & foley WAVs in {AMB_DIR}")


async def synth_line(fid: str, voice: str, rate: str, pitch: str, text: str) -> dict:
    tmp_mp3 = VO_DIR / f"._{fid}.mp3"
    out_wav = VO_DIR / f"{fid}.wav"
    await edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch).save(str(tmp_mp3))
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(tmp_mp3),
        "-af", "highpass=f=70,silenceremove=start_periods=1:start_threshold=-42dB:start_silence=0.05,"
               "areverse,silenceremove=start_periods=1:start_threshold=-42dB:start_silence=0.08,areverse,"
               "loudnorm=I=-18.0:TP=-1.5:LRA=11.0",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
        str(out_wav),
    ], check=True)
    tmp_mp3.unlink(missing_ok=True)
    dur = float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(out_wav),
    ], text=True).strip())
    print(f"  [VO] {out_wav.name:28s} | {voice:32s} | {dur:4.2f}s | {text}")
    return {"id": fid, "voice": voice, "rate": rate, "pitch": pitch, "duration_s": round(dur, 3), "text": text, "wav": str(out_wav)}


async def main() -> None:
    build_ambience_and_sfx()

    # Exact V14.2 cinematic dialogues (0.0% external narration!)
    lines = [
        # Main Pilot (only 2 tiny spontaneous exclamations!)
        ("p02_lili_go",          "fr-FR-EloiseNeural",               "-4%",  "+1Hz", "Allez… c'est parti !"),
        ("p03_lili_oh",          "fr-FR-EloiseNeural",               "-10%", "+2Hz", "Oh… comme c'est beau…"),
        # Tired Flower (Section 8 natural dialogue exchange — 0% narration!)
        ("tf03_lili_worry",      "fr-FR-EloiseNeural",               "-9%",  "-2Hz", "Oh… Mais qu'est-ce qui t'arrive ?"),
        ("tf04_fleur_tired",     "fr-FR-VivienneMultilingualNeural", "-16%", "-3Hz", "Je suis tellement fatiguée…"),
        ("tf06_lili_idea",       "fr-FR-EloiseNeural",               "-4%",  "+0Hz", "Attends… J'ai peut-être quelque chose pour toi !"),
        ("tf09_fleur_merci",     "fr-FR-VivienneMultilingualNeural", "-8%",  "+2Hz", "Merci, Lili…"),
        ("tf10_lili_care",       "fr-FR-EloiseNeural",               "-6%",  "-1Hz", "Prends bien soin de toi !"),
    ]
    manifest = []
    for item in lines:
        manifest.append(await synth_line(*item))
    (VO_DIR / "v142_dialogue_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"DONE: {len(manifest)} V14.2 native fr-FR lines (0 narration!)")


if __name__ == "__main__":
    asyncio.run(main())
