"""
audio_v6.py — 48 kHz PCM Multi-Layer Audio Mixer, Lip-Sync Telemetry & Two-Pass Loudnorm (V6)
for L'Abeille Voyageuse.

Strictly uses ONLY Python stdlib (`wave`, `json`, `math`, `os`, `re`, `subprocess`, `tempfile`)
+ `numpy` + `ffmpeg`/`ffprobe` subprocesses. Zero `scipy`, `torch`, `librosa`, `soundfile`, or `pydub`.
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
# WAV / Audio I/O Helpers
# ---------------------------------------------------------------------------

def read_wav_f32(path: Path | str, target_sr: int = SR_48K) -> tuple[np.ndarray, int]:
    """
    Read any WAV/MP3/FLAC file as float32 stereo `(N, 2)` at `target_sr`.
    Uses stdlib `wave` directly when 48 kHz 16-bit PCM WAV; converts via `ffmpeg` otherwise.
    """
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
                    if ch == 1:
                        stereo = np.column_stack([pcm, pcm])
                    else:
                        stereo = pcm.reshape(-1, 2)
                    return stereo, sr
        except wave.Error:
            pass

    # Fallback: decode via ffmpeg to temporary 48 kHz 16-bit stereo WAV
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
        tmp_wav = Path(tf.name)
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(p),
                "-ar", str(target_sr), "-ac", "2", "-c:a", "pcm_s16le",
                str(tmp_wav),
            ],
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
    """Atomically write `(N, 2)` or `(N,)` float32 audio in [-1, 1] as 48 kHz 16-bit PCM WAV."""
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


def pad_or_trim_samples(audio: np.ndarray, target_samples: int) -> np.ndarray:
    """Ensure exact sample count so `abs(a_dur - v_dur) <= 1/30 s` is strictly satisfied."""
    n = audio.shape[0]
    if n == target_samples:
        return audio
    if n > target_samples:
        out = audio[:target_samples].copy()
        # Apply gentle 5ms tail micro-fade if trimming non-silent audio
        fade_n = min(240, target_samples)
        if fade_n > 0 and float(np.max(np.abs(out[-fade_n:]))) > 1e-4:
            ramp = np.linspace(1.0, 0.0, fade_n, dtype=np.float32)[:, None]
            out[-fade_n:] *= ramp
        return out
    pad_n = target_samples - n
    if audio.ndim == 1:
        return np.pad(audio, (0, pad_n), mode="constant")
    return np.pad(audio, ((0, pad_n), (0, 0)), mode="constant")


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


# ---------------------------------------------------------------------------
# Lip-Sync Envelope & Dialogue Telemetry Export
# ---------------------------------------------------------------------------

def load_smooth_amp(path: Path | str, n_out: int, fps: int = FPS_DEFAULT, alpha: float = 0.45) -> list[float]:
    """
    Compute smoothed normalized RMS envelope at `fps` over `n_out` frames.
    Matches V5's proven `load_smooth_amp` contract while supporting non-WAV inputs.
    """
    stereo, sr = read_wav_f32(path, target_sr=SR_48K)
    mono = stereo.mean(axis=1)
    hop = max(1, int(round(sr / float(fps))))
    raw_vals: list[float] = []
    for i in range(n_out):
        s0 = i * hop
        s1 = min(len(mono), (i + 1) * hop)
        if s0 < len(mono) and s1 > s0:
            raw_vals.append(float(np.sqrt(np.mean(mono[s0:s1] ** 2))))
        else:
            raw_vals.append(0.0)

    mx = max(raw_vals) if raw_vals else 1.0
    denom = max(1e-4, mx * 0.62)
    out: list[float] = []
    prev = 0.0
    for v in raw_vals:
        nv = min(1.0, v / denom) if mx > 1e-5 else 0.0
        prev = alpha * prev + (1.0 - alpha) * nv
        out.append(float(prev))
    return out


def hysteresis_gate(vals: list[float], hi: float = 0.28, lo: float = 0.14, min_hold: int = 5) -> list[bool]:
    """Hysteresis gate preventing rapid mouth chatter on animated characters & flowers."""
    out: list[bool] = []
    state = False
    hold = 0
    for v in vals:
        if hold > 0:
            hold -= 1
        elif not state and v >= hi:
            state = True
            hold = min_hold
        elif state and v <= lo:
            state = False
            hold = min_hold
        out.append(state)
    return out


def export_dialogue_telemetry(
    tracks: list[dict[str, Any]],
    total_frames: int,
    fps: int = FPS_DEFAULT,
    out_path: Path | str | None = None,
    hi: float = 0.28,
    lo: float = 0.14,
    min_hold: int = 4,
) -> dict[str, Any]:
    """
    Build per-frame lip-sync telemetry and dialogue interval list for automated lip-sync QA.

    Each item in `tracks`:
      {"speaker": str, "wav_path": Path|str, "start_s": float, "end_s": float|None, "viseme_open": str (opt)}
    """
    per_frame_rms = [0.0] * total_frames
    per_frame_gate = [False] * total_frames
    per_frame_viseme = ["closed"] * total_frames
    per_frame_speaker = [""] * total_frames
    dialogue_intervals: list[dict[str, Any]] = []

    for tr in tracks:
        spk = str(tr["speaker"])
        wav_p = Path(tr["wav_path"])
        start_s = float(tr.get("start_s", 0.0))
        dur_s = get_audio_duration_s(wav_p)
        end_s = float(tr["end_s"]) if tr.get("end_s") is not None else (start_s + dur_s)
        viseme_open = str(tr.get("viseme_open", "talk"))

        start_f = max(0, int(round(start_s * fps)))
        end_f = min(total_frames, int(round(end_s * fps)))
        n_clip = max(1, end_f - start_f)

        amp = load_smooth_amp(wav_p, n_clip, fps=fps, alpha=0.45)
        gate = hysteresis_gate(amp, hi=hi, lo=lo, min_hold=min_hold)

        dialogue_intervals.append({
            "speaker": spk,
            "start_s": round(start_s, 4),
            "end_s": round(end_s, 4),
            "start_frame": start_f,
            "end_frame": end_f,
            "audio_path": str(wav_p),
        })

        for local_i in range(n_clip):
            fi = start_f + local_i
            if fi >= total_frames:
                break
            if amp[local_i] >= per_frame_rms[fi]:
                per_frame_rms[fi] = round(amp[local_i], 4)
                per_frame_gate[fi] = bool(gate[local_i])
                per_frame_viseme[fi] = viseme_open if gate[local_i] else "closed"
                per_frame_speaker[fi] = spk

    frames = [
        {
            "frame": fi,
            "rms": per_frame_rms[fi],
            "gate_open": per_frame_gate[fi],
            "viseme": per_frame_viseme[fi],
            "speaker": per_frame_speaker[fi],
        }
        for fi in range(total_frames)
    ]

    payload = {
        "version": "6.0",
        "fps": int(fps),
        "total_frames": int(total_frames),
        "dialogue_intervals": dialogue_intervals,
        "frames": frames,
    }
    if out_path is not None:
        op = Path(out_path)
        op.parent.mkdir(parents=True, exist_ok=True)
        tmp = op.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, op)
    return payload


# ---------------------------------------------------------------------------
# Procedural 48 kHz Foley & Ambience Synthesizers (Pure NumPy + Wave)
# ---------------------------------------------------------------------------

def synthesize_chime(path: Path | str, variant: str = "magic", dur: float = 2.6, sr: int = SR_48K) -> Path:
    out = Path(path)
    n = int(round(sr * dur))
    t = np.arange(n, dtype=np.float32) / float(sr)
    buf = np.zeros(n, dtype=np.float32)
    if variant == "night":
        notes = [(0.00, 783.99, 0.16), (0.20, 987.77, 0.16), (0.42, 1174.66, 0.17), (0.66, 1567.98, 0.19)]
    else:
        notes = [(0.00, 1046.50, 0.18), (0.11, 1318.51, 0.17), (0.22, 1567.98, 0.18), (0.35, 1975.53, 0.15), (0.48, 2093.00, 0.18)]
    for t0, freq, amp in notes:
        mask = t >= t0
        dt = t[mask] - t0
        env = np.exp(-dt * 2.5) * np.minimum(1.0, dt / 0.015)
        tone = np.sin(2.0 * np.pi * freq * dt) + 0.25 * np.sin(4.0 * np.pi * freq * dt) * np.exp(-dt * 4.5)
        buf[mask] += amp * env * tone
    stereo = np.column_stack([buf * 0.45, buf * 0.45])
    return write_wav_pcm16(out, stereo, sr=sr)


def synthesize_night_crickets(path: Path | str, dur: float = 18.0, sr: int = SR_48K) -> Path:
    out = Path(path)
    n = int(round(sr * dur))
    t = np.arange(n, dtype=np.float32) / float(sr)
    rng = np.random.default_rng(7709)
    left = np.zeros(n, dtype=np.float32)
    right = np.zeros(n, dtype=np.float32)

    noise = rng.normal(0.0, 0.007, n).astype(np.float32)
    kernel = np.ones(45, dtype=np.float32) / 45.0
    air = np.convolve(noise, kernel, mode="same")
    left += air * (0.8 + 0.2 * np.sin(2.0 * np.pi * 0.14 * t))
    right += air * (0.8 + 0.2 * np.cos(2.0 * np.pi * 0.11 * t))

    for start in np.arange(0.8, max(1.0, dur - 1.2), 2.3):
        pan = float(rng.uniform(0.25, 0.80))
        freq = float(rng.uniform(3950.0, 4450.0))
        for pulse in range(3):
            i0 = int((start + pulse * 0.095) * sr)
            plen = int(0.055 * sr)
            if i0 + plen >= n:
                continue
            pt = np.arange(plen, dtype=np.float32) / float(sr)
            env = np.sin(np.pi * pt / 0.055) ** 2
            trill = 0.018 * env * np.sin(2.0 * np.pi * freq * pt) * (0.65 + 0.35 * np.sin(2.0 * np.pi * 42.0 * pt))
            left[i0:i0 + plen] += trill * (1.0 - pan)
            right[i0:i0 + plen] += trill * pan
    return write_wav_pcm16(out, np.column_stack([left, right]), sr=sr)


def synthesize_wing_flutter(path: Path | str, dur: float = 2.0, wing_hz: float = 135.0, sr: int = SR_48K) -> Path:
    """Soft animated honeybee wing hum modulated smoothly (never harsh buzz)."""
    out = Path(path)
    n = int(round(sr * dur))
    t = np.arange(n, dtype=np.float32) / float(sr)
    rng = np.random.default_rng(4206)
    env = np.sin(np.pi * np.clip(t / max(1e-3, dur), 0.0, 1.0)) ** 0.7
    fm = wing_hz + 8.0 * np.sin(2.0 * np.pi * 3.8 * t)
    phase = 2.0 * np.pi * np.cumsum(fm) / float(sr)
    hum = 0.065 * np.sin(phase) + 0.025 * np.sin(2.0 * phase)
    breeze = np.convolve(rng.normal(0.0, 0.012, n).astype(np.float32), np.ones(64, dtype=np.float32) / 64.0, mode="same")
    sig = (hum + breeze) * env
    return write_wav_pcm16(out, np.column_stack([sig * 0.96, sig * 1.04]), sr=sr)


def synthesize_petal_rustle(path: Path | str, dur: float = 0.9, sr: int = SR_48K) -> Path:
    """Soft organic petal touch / leaf rustle foley for landing & foraging."""
    out = Path(path)
    n = int(round(sr * dur))
    t = np.arange(n, dtype=np.float32) / float(sr)
    rng = np.random.default_rng(8812)
    noise = rng.normal(0.0, 0.04, n).astype(np.float32)
    # Band-limited soft rustle via difference of moving averages
    low = np.convolve(noise, np.ones(35, dtype=np.float32) / 35.0, mode="same")
    very_low = np.convolve(noise, np.ones(160, dtype=np.float32) / 160.0, mode="same")
    band = low - very_low
    env = np.exp(-t * 4.5) * np.minimum(1.0, t / 0.04)
    sig = band * env * 1.8
    return write_wav_pcm16(out, np.column_stack([sig, sig * 0.92]), sr=sr)


def synthesize_brook_ambience(path: Path | str, dur: float = 10.0, sr: int = SR_48K) -> Path:
    """Gentle babbling brook / waterfall shimmer ambience."""
    out = Path(path)
    n = int(round(sr * dur))
    t = np.arange(n, dtype=np.float32) / float(sr)
    rng = np.random.default_rng(5150)
    noise = rng.normal(0.0, 0.025, n).astype(np.float32)
    smooth = np.convolve(noise, np.ones(30, dtype=np.float32) / 30.0, mode="same")
    mod = 0.70 + 0.30 * np.sin(2.0 * np.pi * 0.45 * t) * np.cos(2.0 * np.pi * 0.27 * t)
    sig_l = smooth * mod
    sig_r = np.roll(smooth, 180) * (1.2 - mod * 0.4)
    return write_wav_pcm16(out, np.column_stack([sig_l, sig_r]), sr=sr)


# ---------------------------------------------------------------------------
# Multi-Layer Mixing & Two-Pass Loudnorm Mastering
# ---------------------------------------------------------------------------

@dataclass
class AudioLayerSpec:
    path: Path | str
    delay_s: float = 0.0
    offset_s: float = 0.0
    duration_s: float | None = None
    gain: float = 1.0
    loop: bool = False
    fade_in_s: float = 0.0
    fade_out_s: float = 0.0
    is_voice: bool = False


def mix_multilayer_audio(
    layers: list[AudioLayerSpec],
    duration_s: float,
    out_wav: Path | str,
    sample_rate: int = SR_48K,
    duck_bgm_on_voice: bool = True,
    bgm_duck_gain: float = 0.55,
) -> Path:
    """
    Sample-accurate multi-layer 48 kHz stereo PCM mixing with automatic BGM ducking under
    voice layers and exact sample count locking (`abs(a_dur - v_dur) <= 1/30 s`).
    """
    total_samples = max(1, int(round(float(duration_s) * sample_rate)))
    voice_buf = np.zeros((total_samples, 2), dtype=np.float32)
    bed_buf = np.zeros((total_samples, 2), dtype=np.float32)

    for layer in layers:
        stereo, _ = read_wav_f32(layer.path, target_sr=sample_rate)
        off_idx = max(0, int(round(layer.offset_s * sample_rate)))
        if off_idx > 0 and off_idx < stereo.shape[0]:
            stereo = stereo[off_idx:]
        elif off_idx >= stereo.shape[0]:
            if layer.loop and stereo.shape[0] > 0:
                stereo = np.roll(stereo, -(off_idx % stereo.shape[0]), axis=0)
            else:
                continue

        if layer.loop and stereo.shape[0] > 0 and stereo.shape[0] < total_samples:
            reps = int(math.ceil(total_samples / float(stereo.shape[0]))) + 1
            stereo = np.tile(stereo, (reps, 1))

        if layer.duration_s is not None:
            clip_n = max(1, int(round(layer.duration_s * sample_rate)))
            stereo = stereo[:clip_n]

        start_idx = max(0, int(round(layer.delay_s * sample_rate)))
        if start_idx >= total_samples:
            continue
        avail = total_samples - start_idx
        seg = stereo[:avail].copy() * float(layer.gain)

        if layer.fade_in_s > 0.0:
            fn = min(seg.shape[0], int(round(layer.fade_in_s * sample_rate)))
            if fn > 1:
                seg[:fn] *= np.linspace(0.0, 1.0, fn, dtype=np.float32)[:, None]
        if layer.fade_out_s > 0.0:
            fn = min(seg.shape[0], int(round(layer.fade_out_s * sample_rate)))
            if fn > 1:
                seg[-fn:] *= np.linspace(1.0, 0.0, fn, dtype=np.float32)[:, None]

        if layer.is_voice:
            voice_buf[start_idx:start_idx + seg.shape[0]] += seg
        else:
            bed_buf[start_idx:start_idx + seg.shape[0]] += seg

    if duck_bgm_on_voice and float(np.max(np.abs(voice_buf))) > 1e-4:
        # Smooth block-RMS envelope over 150ms windows for gentle natural ducking
        win = max(1, int(0.15 * sample_rate))
        mono_v = np.abs(voice_buf.mean(axis=1))
        kernel = np.ones(win, dtype=np.float32) / float(win)
        env = np.convolve(mono_v, kernel, mode="same")
        duck = np.where(env > 0.015, bgm_duck_gain, 1.0).astype(np.float32)
        duck = np.convolve(duck, np.ones(win, dtype=np.float32) / float(win), mode="same")
        bed_buf *= np.clip(duck, bgm_duck_gain, 1.0)[:, None]

    mixed = voice_buf + bed_buf
    peak = float(np.max(np.abs(mixed)))
    if peak > 0.92:
        mixed *= 0.92 / peak
    mixed = pad_or_trim_samples(mixed, total_samples)
    return write_wav_pcm16(out_wav, mixed, sr=sample_rate)


def measure_loudnorm(wav_path: Path | str, target_i: float = -16.0, target_tp: float = -1.0, target_lra: float = 11.0) -> dict[str, Any]:
    """Run ffmpeg pass-1 loudnorm measurement and return parsed JSON stats."""
    res = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-nostats",
            "-i", str(wav_path),
            "-af", f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:print_format=json",
            "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    matches = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", res.stderr, flags=re.DOTALL)
    if not matches:
        raise RuntimeError(f"Failed to parse loudnorm JSON from ffmpeg stderr:\n{res.stderr[-500:]}")
    return json.loads(matches[-1])


def master_loudnorm_two_pass(
    in_wav: Path | str,
    out_wav: Path | str,
    target_i: float = -16.0,
    target_tp: float = -1.0,
    target_lra: float = 11.0,
    exact_duration_s: float | None = None,
) -> dict[str, Any]:
    """
    Master 48 kHz WAV via ffmpeg two-pass `loudnorm` + `alimiter` (`-16 LUFS`, `TP <= -1.0 dBTP`)
    and lock final sample count to exact target duration.
    """
    src = Path(in_wav)
    dst = Path(out_wav)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dur_s = get_audio_duration_s(src)
    target_dur = exact_duration_s if exact_duration_s is not None else dur_s

    stats = measure_loudnorm(src, target_i=target_i, target_tp=target_tp, target_lra=target_lra)
    in_i = str(stats.get("input_i", "-24.0"))
    in_tp = str(stats.get("input_tp", "-6.0"))
    in_lra = str(stats.get("input_lra", "6.0"))
    in_th = str(stats.get("input_thresh", "-34.0"))
    offset = str(stats.get("target_offset", "0.0"))

    can_linear = (
        dur_s >= 3.0
        and "-inf" not in in_i.lower()
        and "-inf" not in in_tp.lower()
        and "nan" not in offset.lower()
    )

    if can_linear:
        af = (
            f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:"
            f"measured_I={in_i}:measured_TP={in_tp}:measured_LRA={in_lra}:"
            f"measured_thresh={in_th}:offset={offset}:linear=true,"
            f"alimiter=limit=0.88:level=false"
        )
    else:
        af = f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra},alimiter=limit=0.88:level=false"

    tmp_wav = dst.with_suffix(".master.tmp.wav")
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(src),
            "-af", af,
            "-ar", str(SR_48K), "-ac", "2", "-c:a", "pcm_s16le",
            str(tmp_wav),
        ],
        check=True,
    )

    # Lock exact sample duration after loudnorm resampling
    stereo, sr = read_wav_f32(tmp_wav, target_sr=SR_48K)
    if tmp_wav.exists():
        tmp_wav.unlink()
    locked = pad_or_trim_samples(stereo, max(1, int(round(target_dur * SR_48K))))
    write_wav_pcm16(dst, locked, sr=SR_48K)

    post_stats = measure_loudnorm(dst, target_i=target_i, target_tp=target_tp, target_lra=target_lra)
    return {
        "input_stats": stats,
        "output_stats": post_stats,
        "linear_used": can_linear,
        "duration_s": get_audio_duration_s(dst),
        "out_wav": str(dst),
    }


def load_tts_manifest(manifest_path: Path | str) -> dict[str, Any]:
    """Load local TTS voice manifest JSON generated by M5 (`generate_voices_v6.py`)."""
    p = Path(manifest_path)
    if not p.exists():
        raise FileNotFoundError(f"TTS voice manifest not found: {p}")
    return json.loads(p.read_text(encoding="utf-8"))
