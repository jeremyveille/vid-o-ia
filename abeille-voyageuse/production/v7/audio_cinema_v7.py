"""
audio_cinema_v7.py — Cinematic 48 kHz Audio Engine, French Spectral Viseme Analyzer & Spatial Panning (V7)
for L'Abeille Voyageuse.

Pure Python stdlib + NumPy + FFmpeg/FFprobe (zero scipy/librosa/torch dependency).
Features:
  - Preserves all validated local French Qwen3-TTS / ChatterBox 48 kHz voice files intact.
  - Real FFT spectral-band French viseme analyzer (`closed`, `smile`, `M_B_P`, `E_I`, `A`, `O_U`, `gasp`, `laugh`)
    with hysteresis smoothing and natural minimum hold (no jittery binary chatter!).
  - Constant-power stereo spatial panning tied to character screen X coordinate.
  - Subtle organic foley synthesizers (airy wing flutter, delicate petal rustle, soft meadow wind swell,
    warm acoustic celesta shimmer).
  - Two-pass EBU R128 mastering (-16.0 LUFS, TP <= -1.0 dBTP).
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import tempfile
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

SR_48K = 48000
FPS_DEFAULT = 30


# ---------------------------------------------------------------------------
# WAV / Audio I/O
# ---------------------------------------------------------------------------

def read_audio_f32(path: Path | str, target_sr: int = SR_48K) -> tuple[np.ndarray, int]:
    """Read WAV/MP3/FLAC as float32 stereo (N, 2) at target_sr."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Audio file not found: {p}")

    if p.suffix.lower() == ".wav":
        try:
            with wave.open(str(p), "rb") as wf:
                sr = wf.getframerate()
                ch = wf.getnchannels()
                sw = wf.getsampwidth()
                if sr == target_sr and sw == 2 and ch in (1, 2):
                    raw = wf.readframes(wf.getnframes())
                    pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
                    stereo = np.column_stack([pcm, pcm]) if ch == 1 else pcm.reshape(-1, 2)
                    return stereo, sr
        except wave.Error:
            pass

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
        tmp_wav = Path(tf.name)
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(p),
             "-ar", str(target_sr), "-ac", "2", "-c:a", "pcm_s16le", str(tmp_wav)],
            check=True,
        )
        with wave.open(str(tmp_wav), "rb") as wf:
            raw = wf.readframes(wf.getnframes())
            pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            return pcm.reshape(-1, 2), target_sr
    finally:
        if tmp_wav.exists():
            tmp_wav.unlink()


def write_wav_pcm16(path: Path | str, audio_f32: np.ndarray, sr: int = SR_48K) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    arr = np.asarray(audio_f32, dtype=np.float32)
    if arr.ndim == 1:
        arr = np.column_stack([arr, arr])
    elif arr.shape[1] == 1:
        arr = np.repeat(arr, 2, axis=1)
    pcm = np.clip(arr * 32767.0, -32767.0, 32767.0).astype(np.int16)
    tmp = out.with_suffix(".wav.tmp")
    with wave.open(str(tmp), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(int(sr))
        wf.writeframes(pcm.ravel().tobytes())
    os.replace(tmp, out)
    return out


def pad_or_trim(audio: np.ndarray, n_samples: int) -> np.ndarray:
    n = audio.shape[0]
    if n == n_samples:
        return audio
    if n > n_samples:
        out = audio[:n_samples].copy()
        fade = min(240, n_samples)
        if fade > 0:
            out[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)[:, None]
        return out
    return np.pad(audio, ((0, n_samples - n), (0, 0)), mode="constant")


def apply_fades(audio: np.ndarray, sr: int = SR_48K, fade_in_s: float = 0.0, fade_out_s: float = 0.0) -> np.ndarray:
    out = audio.copy()
    n = out.shape[0]
    fi = min(n, int(round(fade_in_s * sr)))
    fo = min(n, int(round(fade_out_s * sr)))
    if fi > 1:
        out[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
    if fo > 1:
        out[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]
    return out


def get_audio_duration_s(path: Path | str) -> float:
    p = Path(path)
    if p.suffix.lower() == ".wav":
        try:
            with wave.open(str(p), "rb") as wf:
                return wf.getnframes() / float(max(1, wf.getframerate()))
        except wave.Error:
            pass
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(p)],
        text=True,
    ).strip()
    return float(out)


def pan_stereo(audio_stereo: np.ndarray, pan: float | np.ndarray) -> np.ndarray:
    """
    Constant-power stereo panning. pan in [-1.0 (left), +1.0 (right)].
    Supports static float or per-sample envelope array.
    """
    mono = audio_stereo.mean(axis=1)
    p = np.clip(pan, -1.0, 1.0)
    ang = (p + 1.0) * (math.pi * 0.25)
    l_gain = np.cos(ang).astype(np.float32)
    r_gain = np.sin(ang).astype(np.float32)
    return np.column_stack([mono * l_gain * 1.12, mono * r_gain * 1.12]).astype(np.float32)


def place_in_mix(buf: np.ndarray, clip: np.ndarray, start_s: float, gain: float = 1.0, sr: int = SR_48K) -> None:
    s0 = int(round(start_s * sr))
    if s0 >= buf.shape[0]:
        return
    if s0 < 0:
        clip = clip[-s0:]
        s0 = 0
    n = min(clip.shape[0], buf.shape[0] - s0)
    if n > 0:
        buf[s0:s0 + n] += clip[:n] * float(gain)


# ---------------------------------------------------------------------------
# French Spectral Viseme Analyzer (Real FFT formant-band classification!)
# ---------------------------------------------------------------------------

def analyze_french_visemes(
    wav_path: Path | str,
    start_s: float,
    total_frames: int,
    fps: int = FPS_DEFAULT,
    mode: str = "speech",  # "speech" | "gasp" | "laugh"
) -> tuple[list[str], list[float]]:
    """
    Analyze actual French 48 kHz voice audio frame-by-frame using FFT spectral bands:
      - Low band  (180–520 Hz)  : rounded / closed vowels (O, OU, U, M/B/P)
      - Mid band  (520–1350 Hz) : open vowels (A, AN, E ouvert)
      - High band (1350–3200 Hz): spread vowels / sibilants (I, É, E, S, F, V)
    Returns (visemes[total_frames], openness[total_frames]) locked to exact timeline frames.
    """
    stereo, sr = read_audio_f32(wav_path, target_sr=SR_48K)
    mono = stereo.mean(axis=1)
    hop = max(1, int(round(sr / float(fps))))
    win_n = hop * 2
    hann = np.hanning(win_n).astype(np.float32)
    freqs = np.fft.rfftfreq(win_n, d=1.0 / float(sr))

    m_low = (freqs >= 180.0) & (freqs < 520.0)
    m_mid = (freqs >= 520.0) & (freqs < 1350.0)
    m_hi = (freqs >= 1350.0) & (freqs < 3200.0)
    m_sib = (freqs >= 3200.0) & (freqs < 7500.0)

    n_clip_frames = max(1, int(math.ceil(len(mono) / float(hop))))
    rms_list = np.zeros(n_clip_frames, dtype=np.float32)
    low_r = np.zeros(n_clip_frames, dtype=np.float32)
    mid_r = np.zeros(n_clip_frames, dtype=np.float32)
    hi_r = np.zeros(n_clip_frames, dtype=np.float32)
    sib_r = np.zeros(n_clip_frames, dtype=np.float32)

    for i in range(n_clip_frames):
        s0 = max(0, i * hop - hop // 2)
        seg = mono[s0:s0 + win_n]
        if seg.size < win_n:
            seg = np.pad(seg, (0, win_n - seg.size), mode="constant")
        rms_list[i] = float(np.sqrt(np.mean(seg * seg)))
        spec = np.abs(np.fft.rfft(seg * hann)) ** 2
        tot = float(spec.sum()) + 1e-10
        low_r[i] = float(spec[m_low].sum() / tot)
        mid_r[i] = float(spec[m_mid].sum() / tot)
        hi_r[i] = float(spec[m_hi].sum() / tot)
        sib_r[i] = float(spec[m_sib].sum() / tot)

    peak_rms = float(rms_list.max()) if rms_list.size else 1.0
    norm_rms = np.clip(rms_list / max(1e-4, peak_rms * 0.68), 0.0, 1.0)

    vis_out = ["closed"] * total_frames
    open_out = [0.0] * total_frames
    start_f = int(round(start_s * fps))

    prev_v = "closed"
    hold = 0
    prev_op = 0.0
    for i in range(n_clip_frames):
        fi = start_f + i
        if fi < 0 or fi >= total_frames:
            continue
        nv = float(norm_rms[i])
        sm_op = 0.28 * prev_op + 0.72 * nv
        prev_op = sm_op

        if sm_op < 0.14:
            cand = "closed"
        elif mode == "gasp":
            cand = "gasp" if sm_op > 0.22 else "O_U"
        elif mode == "laugh":
            cand = "laugh" if sm_op > 0.30 else "E_I"
        else:
            # Classify French phonetic shape from spectral energy ratios
            lr, mr, hr, sr_e = float(low_r[i]), float(mid_r[i]), float(hi_r[i]), float(sib_r[i])
            if sm_op < 0.28 and (lr > 0.55 or sr_e > 0.28):
                cand = "M_B_P" if lr > 0.55 else "E_I"
            elif sr_e > 0.30 and mr < 0.22:
                cand = "E_I"
            elif mr > max(lr * 0.78, hr * 1.10) and sm_op >= 0.42:
                cand = "A"
            elif lr > mr * 1.25 and lr > hr * 1.35:
                cand = "O_U"
            elif hr >= mr * 0.85:
                cand = "E_I"
            else:
                cand = "A" if sm_op >= 0.52 else "E_I"

        # Enforce minimum 2-frame hold so animation stays clean on 2s without frantic flicker
        if hold > 0 and cand != "closed":
            hold -= 1
            chosen = prev_v
        else:
            chosen = cand
            if chosen != prev_v:
                hold = 1
            prev_v = chosen

        vis_out[fi] = chosen
        open_out[fi] = 0.0 if chosen == "closed" else sm_op

    return vis_out, open_out


# ---------------------------------------------------------------------------
# Subtle Organic 48 kHz Foley Synthesizers
# ---------------------------------------------------------------------------

def _lowpass_smooth(x: np.ndarray, kernel_len: int) -> np.ndarray:
    k = max(3, int(kernel_len))
    win = np.hanning(k).astype(np.float32)
    win /= win.sum()
    return np.convolve(x, win, mode="same").astype(np.float32)


def synth_wing_flutter_v7(dur: float, hz_start: float = 132.0, hz_end: float = 132.0,
                          amp_env: np.ndarray | None = None, sr: int = SR_48K, seed: int = 101) -> np.ndarray:
    """Soft, organic airy bee wing hum + feathered airflow texture (never harsh buzzing)."""
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float32) / float(sr)
    rng = np.random.default_rng(seed)

    # Smooth frequency glide
    freq = hz_start + (hz_end - hz_start) * (t / max(1e-4, dur))
    phase = 2.0 * np.pi * np.cumsum(freq) / float(sr)
    # Soft fundamental + gentle warm harmonic + sub-flutter amplitude modulation
    mod = 0.62 + 0.38 * np.sin(2.0 * np.pi * 11.5 * t)
    tone = (0.65 * np.sin(phase) + 0.22 * np.sin(2.0 * phase) + 0.08 * np.sin(3.0 * phase)) * mod

    # Airy swoosh component
    air = _lowpass_smooth(rng.normal(0.0, 0.30, n).astype(np.float32), 28)
    sig = tone * 0.055 + air * 0.045 * mod

    # Fade in/out
    if amp_env is not None and amp_env.size == n:
        sig *= amp_env
    else:
        fi = min(n, int(0.18 * sr))
        fo = min(n, int(0.24 * sr))
        if fi > 1:
            sig[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
        if fo > 1:
            sig[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)

    return np.column_stack([sig, sig * 0.96]).astype(np.float32)


def synth_petal_rustle_v7(dur: float = 0.65, sr: int = SR_48K, seed: int = 202) -> np.ndarray:
    """Delicate velvety petal brush/rustle on landing or pollen harvest."""
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float32) / float(sr)
    rng = np.random.default_rng(seed)
    noise = rng.normal(0.0, 0.45, n).astype(np.float32)
    band = _lowpass_smooth(noise, 10) - _lowpass_smooth(noise, 55)
    env = np.sin(np.clip(t / max(1e-4, dur), 0.0, 1.0) * math.pi) ** 1.6
    sig = band * env * 0.28
    return np.column_stack([sig * 0.94, sig * 1.06]).astype(np.float32)


def synth_soft_chime_v7(dur: float = 2.6, notes: list[tuple[float, float, float]] | None = None,
                        sr: int = SR_48K) -> np.ndarray:
    """Warm delicate celesta-like shimmer (softer, more acoustic than V6 pure sine)."""
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float32) / float(sr)
    left = np.zeros(n, dtype=np.float32)
    right = np.zeros(n, dtype=np.float32)
    if notes is None:
        # Warm G major 9 poetic harp/celesta arpeggio
        notes = [
            (0.00, 783.99, 0.14),   # G5
            (0.14, 987.77, 0.13),   # B5
            (0.28, 1174.66, 0.14),  # D6
            (0.45, 1479.98, 0.12),  # F#6
            (0.64, 1760.00, 0.11),  # A6
        ]
    for idx, (t0, freq, amp) in enumerate(notes):
        m = t >= t0
        dt = t[m] - t0
        env = np.exp(-dt * 2.15) * np.minimum(1.0, dt / 0.022)
        tone = np.sin(2.0 * np.pi * freq * dt) + 0.18 * np.sin(4.0 * np.pi * freq * dt) * np.exp(-dt * 5.0)
        pan = -0.35 + 0.17 * idx
        left[m] += amp * env * tone * (0.5 - pan * 0.4)
        right[m] += amp * env * tone * (0.5 + pan * 0.4)
    return np.column_stack([left * 0.42, right * 0.42]).astype(np.float32)


def synth_meadow_breeze_v7(dur: float, sr: int = SR_48K, seed: int = 303) -> np.ndarray:
    """Gentle swaying grass breeze stereo bed with slow organic swells."""
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float32) / float(sr)
    rng = np.random.default_rng(seed)
    nl = _lowpass_smooth(rng.normal(0.0, 0.18, n).astype(np.float32), 68)
    nr = _lowpass_smooth(rng.normal(0.0, 0.18, n).astype(np.float32), 74)
    swell_l = 0.55 + 0.45 * np.sin(2.0 * np.pi * 0.14 * t + 0.2)
    swell_r = 0.55 + 0.45 * np.sin(2.0 * np.pi * 0.11 * t + 1.4)
    return np.column_stack([nl * swell_l * 0.42, nr * swell_r * 0.42]).astype(np.float32)


# ---------------------------------------------------------------------------
# Two-Pass EBU R128 Loudnorm Mastering
# ---------------------------------------------------------------------------

def master_loudnorm_two_pass(
    in_wav: Path,
    out_wav: Path,
    target_i: float = -16.0,
    target_tp: float = -1.0,
    target_lra: float = 11.0,
    exact_duration_s: float | None = None,
) -> dict[str, Any]:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    # Pass 1: measure
    p1 = subprocess.run(
        ["ffmpeg", "-y", "-i", str(in_wav),
         "-af", f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:print_format=json",
         "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    m = re.findall(r"\{[\s\S]*?\}", p1.stderr)
    if not m:
        raise RuntimeError(f"loudnorm pass 1 returned no JSON: {p1.stderr[-500:]}")
    stats = json.loads(m[-1])

    af = (
        f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}"
        f":measured_I={stats['input_i']}:measured_TP={stats['input_tp']}"
        f":measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}"
        f":offset={stats['target_offset']}:linear=true:print_format=json"
    )
    tmp_wav = out_wav.with_suffix(".tmp.wav")
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(in_wav), "-af", af,
           "-ar", str(SR_48K), "-ac", "2", "-c:a", "pcm_s16le"]
    if exact_duration_s is not None:
        cmd.extend(["-t", f"{exact_duration_s:.6f}"])
    cmd.append(str(tmp_wav))
    subprocess.run(cmd, check=True)
    os.replace(tmp_wav, out_wav)
    return {
        "input_stats": stats,
        "duration_s": get_audio_duration_s(out_wav),
        "target_i": target_i,
        "target_tp": target_tp,
    }
