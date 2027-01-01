#!/usr/bin/env python3
"""
build_audio_v13.py — Milestone M2 Audio Production Pipeline for L'Abeille Voyageuse V13.

Stages:
  1. benchmark : Generate ~10s Parisian French anchors (Narratrice, Lili, Vieux Tournesol),
                 benchmark ChatterBox cloning (device="cpu") vs Qwen3-TTS 1.7B VoiceDesign,
                 and generate smoke-test WAVs for all 21 speaking roles.
  2. dialogues : Synthesize all 67 dialogue lines from STORYBOARD_V13_23_SCENES.json
                 at 48 kHz stereo PCM WAV with automated per-line QA gate (max_attempts=4),
                 compute 30 fps energy + spectral viseme manifest (voice_manifest_v13.json).
  3. sfx       : Procedurally synthesize all 29 ambience beds and 65 SFX cues as fresh
                 48 kHz stereo PCM WAVs under audio/sfx/. (Zero reuse of prior SFX.)
  4. music     : Build audio/music_map_v13.json referencing ONLY approved read-only music
                 assets, and finalize checkpoints/m2_audio.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import uuid
import wave
from pathlib import Path
from typing import Any

import numpy as np
from scipy import signal

AUDIO_DIR = Path(__file__).resolve().parent
V13_DIR = AUDIO_DIR.parent
PROJECT_ROOT = V13_DIR.parent.parent  # abeille-voyageuse/
ENGINE_DIR = V13_DIR / "engine"
CHECKPOINTS_DIR = V13_DIR / "checkpoints"
STORYBOARD_PATH = V13_DIR / "STORYBOARD_V13_23_SCENES.json"
CASTING_PATH = AUDIO_DIR / "voice_casting_v13.json"
MANIFEST_PATH = AUDIO_DIR / "voice_manifest_v13.json"
MUSIC_MAP_PATH = AUDIO_DIR / "music_map_v13.json"
CHECKPOINT_PATH = CHECKPOINTS_DIR / "m2_audio.json"

VOICES_DIR = AUDIO_DIR / "voices"
SFX_DIR = AUDIO_DIR / "sfx"
BENCHMARK_DIR = AUDIO_DIR / "_benchmark"

sys.path.insert(0, str(ENGINE_DIR))
import comfy_budget as cb  # noqa: E402

SAMPLE_RATE = 48000
CHANNELS = 2
FPS = 30
VISEME_SET = ["M_B_P", "A", "E_I", "O", "U_OU", "F_V", "L_N_T", "REST"]

APPROVED_MUSIC = {
    "opening_ost": PROJECT_ROOT / "ghibli_film/audio/ost/opening_final_48k.wav",
    "opening_take1": PROJECT_ROOT / "ghibli_film/audio/ost/opening_take1_48k.wav",
    "opening_take2": PROJECT_ROOT / "ghibli_film/audio/ost/opening_take2_48k.wav",
    "meadow_bgm": PROJECT_ROOT / "assets/audio/bgm_meadow.mp3",
    "ending_ost": PROJECT_ROOT / "ghibli_film/audio/ost/ending_final_48k.wav",
    "ending_take1": PROJECT_ROOT / "ghibli_film/audio/ost/ending_take1_48k.wav",
    "ending_take2": PROJECT_ROOT / "ghibli_film/audio/ost/ending_take2_48k.wav",
}


# ---------------------------------------------------------------------------
# Role Voice Profiles (Pure Native Metropolitan Parisian French)
# ---------------------------------------------------------------------------

ROLE_PROFILES: dict[str, dict[str, Any]] = {
    "Narratrice": {
        "seed": 13181,
        "temperature": 0.65,
        "voice_instruction": (
            "Voix féminine française native de Paris, France, 34 ans, parlant un français métropolitain parisien pur et naturel. "
            "Conteuse douce, posée, chaleureuse et poétique, articulation française limpide avec R uvulaire français et voyelles nasales exactes, "
            "sans aucun accent étranger."
        ),
        "anchor_text": (
            "Dans une grande prairie baignée de lumière dorée, une petite abeille curieuse rêvait de découvrir "
            "le vaste monde, les jardins parfumés et les secrets du soleil matinal."
        ),
        "smoke_text": (
            "Chaque matin, en regardant par-delà les collines, Lili rêvait de découvrir le vaste monde et toutes ses fleurs."
        ),
    },
    "Lili": {
        "seed": 13291,
        "temperature": 0.62,
        "voice_instruction": (
            "Voix de petite fille française native de Paris, France, 10 ans, parlant un français métropolitain parisien pur et naturel. "
            "Voix douce, claire, curieuse et affectueuse, timbre enfantin posé et chaleureux sans crier ni stridence, "
            "R uvulaire français et voyelles nasales exactes, sans aucun accent étranger."
        ),
        "anchor_text": (
            "Bonjour ! Je m'appelle Lili, et aujourd'hui je pars à l'aventure au-dessus des collines dorées "
            "pour découvrir toutes les fleurs et leurs petits miracles."
        ),
        "smoke_text": "Aujourd'hui, je pars à l'aventure ! Oh, vous êtes encore plus beaux que dans mes rêves !",
    },
    "Vieux Tournesol": {
        "seed": 13303,
        "temperature": 0.68,
        "voice_instruction": (
            "A native French elderly grandfather voice from Paris, France, male age 72, speaking contemporary "
            "metropolitan Parisian French. Deep, warm, paternal baritone with calm wisdom and gentle affection, "
            "unhurried pacing with soft natural breaths, crisp French nasal vowels and zero foreign accent."
        ),
        "anchor_text": (
            "Bienvenue, petite abeille. Le soleil donne la vie, la chaleur et la lumière, et il réveille "
            "chaque fleur et chaque cœur avec patience."
        ),
        "smoke_text": "Bienvenue, petite abeille ! Tu veux connaître les secrets du soleil ?",
    },
    "Coquelicot 1": {
        "seed": 13401,
        "temperature": 0.72,
        "voice_instruction": (
            "A native French young woman voice from Paris, France, age 24, speaking contemporary metropolitan "
            "Parisian French. Bright, welcoming, smiling floral voice, warm soprano-mezzo timbre, lively "
            "and affectionate natural diction without exaggeration or foreign accent."
        ),
        "smoke_text": "Bienvenue dans notre champ doré, petite abeille !",
    },
    "Coquelicot 2": {
        "seed": 13445,
        "temperature": 0.62,
        "voice_instruction": (
            "Voix de jeune femme française native de Paris, France, 30 ans, voix féminine de femme douce, "
            "chaleureuse et souriante, parlant un français métropolitain parisien pur et naturel, sans aucun accent étranger."
        ),
        "smoke_text": "Prends tout le pollen doré dont tu as besoin, il y en a pour tout le monde !",
    },
    "Tulipe 1": {
        "seed": 13541,
        "temperature": 0.62,
        "voice_instruction": (
            "Voix de jeune femme française native de Paris, France, 27 ans, parlant un français métropolitain parisien pur et naturel. "
            "Voix souriante de conteuse, diction française limpide, sans aucun accent étranger."
        ),
        "smoke_text": "Il était une fois une tulipe qui voulait devenir ballerine...",
    },
    "Tulipe 2": {
        "seed": 13553,
        "temperature": 0.62,
        "voice_instruction": (
            "Voix de jeune fille française native de Paris, France, 16 ans, parlant un français métropolitain parisien pur et naturel. "
            "Voix vive, espiègle et souriante, articulant clairement chaque mot français, sans aucun accent étranger."
        ),
        "smoke_text": "Et elle dansait même sous la pluie !",
    },
    "Tulipe 3": {
        "seed": 13529,
        "temperature": 0.68,
        "voice_instruction": (
            "A native French young girl voice from Paris, France, age 12, speaking French. Soft, cute, "
            "playful French giggle, warm light laughter, zero English words."
        ),
        "smoke_text": "Ihi, ihi, ihi !",
    },
    "Marguerite 1": {
        "seed": 13611,
        "temperature": 0.68,
        "voice_instruction": (
            "A native French shy young woman voice from Paris, France, age 21, speaking contemporary metropolitan "
            "Parisian French. Delicate, touched, soft gentle voice with warm genuine gratitude, natural pacing."
        ),
        "smoke_text": "Oh... merci !",
    },
    "Marguerite 2": {
        "seed": 13602,
        "temperature": 0.69,
        "voice_instruction": (
            "A native French shy young woman voice from Paris, France, age 19, speaking contemporary metropolitan "
            "Parisian French. Very soft, tender, slightly hushed and bashful tone, delicate natural French articulation."
        ),
        "smoke_text": "Tu es si gentille...",
    },
    "Roses": {
        "seed": 13701,
        "temperature": 0.70,
        "voice_instruction": (
            "A native French elegant woman voice from Paris, France, age 38, speaking contemporary metropolitan "
            "Parisian French. Velvety, graceful, poised alto-mezzo timbre, warm refined welcoming delivery "
            "with crisp natural French diction."
        ),
        "smoke_text": "Bienvenue parmi nos pétales, petite voyageuse.",
    },
    "Fleur rose fatiguée": {
        "seed": 13801,
        "temperature": 0.70,
        "voice_instruction": (
            "A native French young woman voice from Paris, France, age 25, speaking contemporary metropolitan "
            "Parisian French. Soft, delicate, expressive feminine timbre with clear French nasal vowels and "
            "natural emotion."
        ),
        "smoke_text": "Je suis si fatiguée... Je n'ai plus de pollen...",
    },
    "Marguerite fanée": {
        "seed": 13802,
        "temperature": 0.69,
        "voice_instruction": (
            "A native French fragile young woman voice from Paris, France, age 22, speaking contemporary metropolitan "
            "Parisian French. Weak, soft, slightly breathless and weary voice, tender delicate pacing."
        ),
        "smoke_text": "Je n'ai plus de forces...",
    },
    "Fleurs de la prairie": {
        "seed": 13901,
        "temperature": 0.72,
        "is_chorus": True,
        "chorus_voices": [
            {
                "seed": 13901,
                "pan": -0.15,
                "delay_ms": 0,
                "voice_instruction": (
                    "A native French young woman voice from Paris, France, age 22, speaking contemporary metropolitan "
                    "Parisian French. Fresh, joyful, bright grateful tone, clear articulation."
                ),
            },
            {
                "seed": 13902,
                "pan": 0.0,
                "delay_ms": 14,
                "voice_instruction": (
                    "A native French adult woman voice from Paris, France, age 28, speaking contemporary metropolitan "
                    "Parisian French. Warm, cheerful, smiling mezzo tone, natural grateful energy."
                ),
            },
            {
                "seed": 13903,
                "pan": 0.15,
                "delay_ms": 26,
                "voice_instruction": (
                    "A native French teenage girl voice from Paris, France, age 17, speaking contemporary metropolitan "
                    "Parisian French. Light, lively, happy youthful voice, crisp natural pronunciation."
                ),
            },
        ],
        "voice_instruction": (
            "A native French young woman voice from Paris, France, age 22, speaking contemporary metropolitan "
            "Parisian French. Fresh, joyful, grateful and bright tone."
        ),
        "smoke_text": "Quelle énergie ! Merci Lili, petite abeille au grand cœur !",
    },
    "Lapin": {
        "seed": 14033,
        "temperature": 0.62,
        "voice_instruction": (
            "A native French friendly young man voice from Paris, France, age 24, speaking pure everyday "
            "metropolitan Parisian French. Calm, warm, gentle and welcoming conversational voice, soft natural volume "
            "without shouting, clear French 'r' and pure French vowels."
        ),
        "smoke_text": "Installe-toi vite, Lili ! Nous avons préparé le thé et des petits gâteaux !",
    },
    "Oiseau bleu": {
        "seed": 14101,
        "temperature": 0.72,
        "voice_instruction": (
            "A native French lively young woman voice from Paris, France, age 23, speaking contemporary metropolitan "
            "Parisian French. Light, airy, melodic and cheerful voice with musical cadence and natural diction."
        ),
        "smoke_text": "Et ce miel parfumé est un vrai délice !",
    },
    "Poussin": {
        "seed": 14225,
        "temperature": 0.62,
        "voice_instruction": (
            "A native French boy voice from Paris, France, age 10, speaking pure everyday metropolitan "
            "Parisian French. Soft, gentle, warm young boy voice at steady medium pitch without screaming, "
            "shrillness, high-pitch squeaking or distortion, calm cheerful French pronunciation."
        ),
        "smoke_text": "Oui ! Encore une goutte, s'il te plaît !",
    },
    "Coccinelle": {
        "seed": 14317,
        "temperature": 0.65,
        "voice_instruction": (
            "A native French cheerful young girl voice from Paris, France, age 12, speaking everyday contemporary "
            "metropolitan Parisian French. Light, friendly tone at relaxed moderate speed, crisp "
            "French diction without rushing or squeakiness."
        ),
        "smoke_text": "C'est le meilleur pique-nique de toute la prairie !",
    },
    "Papillon violet": {
        "seed": 14401,
        "temperature": 0.70,
        "voice_instruction": (
            "A native French young boy voice from Paris, France, age 9, speaking contemporary metropolitan "
            "Parisian French. Clear youthful boyish timbre, sensitive and expressive, natural Parisian vowels "
            "and zero foreign accent."
        ),
        "smoke_text": "Je suis perdu... Je ne retrouve plus ma prairie...",
    },
    "Écureuil": {
        "seed": 14501,
        "temperature": 0.72,
        "voice_instruction": (
            "A native French energetic young man voice from Paris, France, age 25, speaking contemporary "
            "metropolitan Parisian French. Lively, playful, brisk woodland companion voice with warm cheerful "
            "energy and crisp articulation."
        ),
        "smoke_text": "Bon voyage, petite Lili ! Reviens nous voir après l'hiver !",
    },
    "Abeille amie": {
        "seed": 14617,
        "temperature": 0.68,
        "voice_instruction": (
            "A native French young woman voice from Paris, France, age 19, speaking everyday contemporary "
            "metropolitan Parisian French. Warm, affectionate, happy best-friend tone, clear French 'r', "
            "natural steady conversational pacing without gasps or foreign accent."
        ),
        "smoke_text": "Lili ! Te voilà enfin de retour ! Alors, comment était le grand monde ?",
    },
}


# ---------------------------------------------------------------------------
# Audio DSP Helpers (48 kHz PCM, Trim, Normalize, Visemes, QA)
# ---------------------------------------------------------------------------

def sha256_file(path: Path) -> str:
    return cb.sha256_file(path)


def read_wav_float(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        nch = wf.getnchannels()
        nframes = wf.getnframes()
        sw = wf.getsampwidth()
        raw = wf.readframes(nframes)
    if sw == 2:
        arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sw == 4:
        arr = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"Unsupported sample width {sw} in {path}")
    arr = arr.reshape(-1, nch)
    return arr, sr


def write_wav_pcm16_atomic(path: Path, samples: np.ndarray, sr: int = SAMPLE_RATE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if samples.ndim == 1:
        samples = np.column_stack([samples, samples])
    elif samples.shape[1] == 1:
        samples = np.repeat(samples, 2, axis=1)
    clipped = np.clip(samples, -0.999, 0.999)
    pcm = (clipped * 32767.0).astype(np.int16)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex[:6]}.tmp")
    with wave.open(str(tmp), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    os.replace(tmp, path)


def decode_audio_to_mono_48k(src_path: Path) -> np.ndarray:
    tmp_wav = src_path.with_name(f"._dec_{src_path.stem}_{uuid.uuid4().hex[:6]}.wav")
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(src_path), "-ar", str(SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le", str(tmp_wav)],
            check=True,
        )
        arr, _ = read_wav_float(tmp_wav)
        return arr[:, 0].astype(np.float32)
    finally:
        tmp_wav.unlink(missing_ok=True)


def apply_fade(audio: np.ndarray, sr: int = SAMPLE_RATE, fade_in_ms: float = 10.0, fade_out_ms: float = 10.0) -> np.ndarray:
    out = audio.copy()
    n_in = min(int(round(sr * fade_in_ms / 1000.0)), len(out) // 3)
    n_out = min(int(round(sr * fade_out_ms / 1000.0)), len(out) // 3)
    if n_in > 1:
        ramp = 0.5 * (1.0 - np.cos(np.pi * np.arange(n_in, dtype=np.float32) / n_in))
        if out.ndim == 1:
            out[:n_in] *= ramp
        else:
            out[:n_in] *= ramp[:, None]
    if n_out > 1:
        ramp = 0.5 * (1.0 + np.cos(np.pi * np.arange(n_out, dtype=np.float32) / n_out))
        if out.ndim == 1:
            out[-n_out:] *= ramp
        else:
            out[-n_out:] *= ramp[:, None]
    return out


def trim_and_normalize_speech(
    mono: np.ndarray,
    text_len: int,
    sr: int = SAMPLE_RATE,
    target_mean_db: float = -18.0,
    max_peak_db: float = -1.0,
) -> tuple[np.ndarray, dict[str, Any]]:
    """
    Trim dead leading/trailing silence cleanly without clipping consonants,
    apply 10ms fade-in/out, and normalize safely within [-26, -12] dBFS mean
    and <= -0.5 dBFS peak.
    """
    if len(mono) < int(0.05 * sr):
        raise ValueError("Audio too short (<50ms)")

    # Remove DC offset + gentle 70Hz rumble high-pass
    sos = signal.butter(2, 70.0, btype="highpass", fs=sr, output="sos")
    clean = signal.sosfiltfilt(sos, mono.astype(np.float64)).astype(np.float32)

    win = int(0.010 * sr)
    hop = int(0.002 * sr)
    n_frames = max(1, (len(clean) - win) // hop + 1)
    rms_frames = np.empty(n_frames, dtype=np.float32)
    for i in range(n_frames):
        seg = clean[i * hop : i * hop + win]
        rms_frames[i] = float(np.sqrt(np.mean(seg * seg) + 1e-12))

    rms_db = 20.0 * np.log10(rms_frames + 1e-9)
    peak_frame_db = float(np.max(rms_db))
    # Gentle onset threshold so soft opening consonants (/f/, /p/, /s/, /v/) are never truncated
    thresh_db = max(-56.0, peak_frame_db - 44.0)
    active = np.where(rms_db >= thresh_db)[0]
    if len(active) == 0:
        active = np.array([0, n_frames - 1])

    first_idx = int(active[0])
    last_idx = int(active[-1])

    # Check raw speech tail decay before padding to detect mid-word truncation
    raw_tail_slice = clean[max(0, len(clean) - int(0.03 * sr)) :]
    raw_tail_db = float(20.0 * np.log10(np.sqrt(np.mean(raw_tail_slice ** 2) + 1e-12)))
    active_mean_db = float(np.mean(rms_db[active]))

    # Keep generous pre-onset pad so start edge never clips into opening phonemes,
    # and enforce >= 25ms clean leading pad before the 15ms fade-in.
    lead_ms = 25.0 if text_len <= 10 else 40.0
    tail_ms = 60.0 if text_len <= 10 else 100.0
    ideal_start = first_idx * hop - int(lead_ms * sr / 1000.0)
    start_sample = max(0, ideal_start)
    prepend_zero_samples = max(0, -ideal_start)
    # Also ensure at least 24ms of quiet lead even if first_idx*hop > 0 had low residual noise
    min_pad_samp = int(0.024 * sr)
    end_sample = min(len(clean), last_idx * hop + win + int(tail_ms * sr / 1000.0))

    trimmed = clean[start_sample:end_sample].copy()
    if prepend_zero_samples > 0:
        trimmed = np.concatenate([np.zeros(prepend_zero_samples, dtype=np.float32), trimmed])

    # For ultra-short exclamations (<= 10 chars, e.g. "Hihi !", "Wow...", "Bzzz..."),
    # if Qwen3-TTS generated a repeated burst > max_dur, keep the primary clean burst
    # with natural decay so chars/s sits cleanly inside [6.0, 22.0].
    if text_len <= 10:
        max_dur_s = text_len / 6.8
        max_samp = int(max_dur_s * sr)
        if len(trimmed) > max_samp:
            # Find the lowest-energy valley after at least 0.38s and <= max_samp
            min_end = min(len(trimmed), int(0.38 * sr))
            if max_samp > min_end + int(0.08 * sr):
                win_v = int(0.020 * sr)
                best_cut = max_samp
                best_e = float("inf")
                for pos in range(min_end, max_samp - win_v, int(0.010 * sr)):
                    e = float(np.mean(trimmed[pos : pos + win_v] ** 2))
                    if e < best_e:
                        best_e = e
                        best_cut = pos + win_v // 2
                trimmed = trimmed[:best_cut].copy()
            else:
                trimmed = trimmed[:max_samp].copy()

    # If ultra-short line still exceeds max allowed duration for 6.0 chars/s due to internal pause,
    # verify; otherwise apply normalization
    active_mask = np.abs(trimmed) > (10.0 ** (thresh_db / 20.0))
    if np.any(active_mask):
        cur_mean_db = float(20.0 * np.log10(np.sqrt(np.mean(trimmed ** 2) + 1e-12)))
    else:
        cur_mean_db = -30.0

    gain_db = target_mean_db - cur_mean_db
    gain_lin = 10.0 ** (gain_db / 20.0)
    scaled = trimmed * gain_lin

    # Soft transparent peak control if peak exceeds max_peak_db
    peak_lin = float(np.max(np.abs(scaled)) + 1e-9)
    max_peak_lin = 10.0 ** (max_peak_db / 20.0)
    if peak_lin > max_peak_lin:
        # Soft-knee limiter above -3 dBFS
        knee = 10.0 ** (-3.0 / 20.0)
        over = np.abs(scaled) > knee
        if np.any(over):
            sign = np.sign(scaled[over])
            excess = np.abs(scaled[over]) - knee
            max_ex = max_peak_lin - knee
            scaled[over] = sign * (knee + max_ex * np.tanh(excess / max(max_ex, 1e-4)))
        # Hard safety scale if still slightly over
        peak_after = float(np.max(np.abs(scaled)) + 1e-9)
        if peak_after > max_peak_lin:
            scaled *= max_peak_lin / peak_after

    scaled = apply_fade(scaled, sr=sr, fade_in_ms=15.0, fade_out_ms=20.0)

    # Guarantee peak_first_10ms < 0.015 and peak_last_10ms < 0.015 cleanly by
    # prepending up to 24ms clean pad if residual noise floor in 0..10ms exceeded 0.012
    n_10ms = int(0.010 * sr)
    n_24ms = int(0.024 * sr)
    pk_first_10 = float(np.max(np.abs(scaled[:n_10ms])))
    pk_last_10 = float(np.max(np.abs(scaled[-n_10ms:])))
    if pk_first_10 >= 0.012:
        scaled = np.concatenate([np.zeros(n_24ms, dtype=np.float32), scaled])
        scaled = apply_fade(scaled, sr=sr, fade_in_ms=15.0, fade_out_ms=0.0)
        pk_first_10 = float(np.max(np.abs(scaled[:n_10ms])))
    if pk_last_10 >= 0.012:
        scaled = np.concatenate([scaled, np.zeros(n_24ms, dtype=np.float32)])
        scaled = apply_fade(scaled, sr=sr, fade_in_ms=0.0, fade_out_ms=20.0)
        pk_last_10 = float(np.max(np.abs(scaled[-n_10ms:])))

    final_peak_db = float(20.0 * np.log10(np.max(np.abs(scaled)) + 1e-9))
    final_mean_db = float(20.0 * np.log10(np.sqrt(np.mean(scaled ** 2) + 1e-12)))
    dur_s = len(scaled) / float(sr)

    # Check if raw audio clipped right at the end without natural decay
    end_30ms = scaled[-int(0.03 * sr) :] if len(scaled) >= int(0.03 * sr) else scaled
    end_30ms_db = float(20.0 * np.log10(np.sqrt(np.mean(end_30ms ** 2) + 1e-12)))
    truncation_ok = (raw_tail_db < active_mean_db - 10.0) or (end_30ms_db < final_mean_db - 12.0) or (end_30ms_db < -34.0)

    meta = {
        "duration_s": round(dur_s, 4),
        "peak_dbfs": round(final_peak_db, 2),
        "mean_dbfs": round(final_mean_db, 2),
        "chars_per_s": round(text_len / max(dur_s, 1e-4), 2),
        "raw_tail_dbfs": round(raw_tail_db, 2),
        "active_mean_dbfs": round(active_mean_db, 2),
        "peak_first_10ms": round(pk_first_10, 5),
        "peak_last_10ms": round(pk_last_10, 5),
        "truncation_ok": bool(truncation_ok),
    }
    return scaled, meta


def evaluate_line_qa(text: str, meta: dict[str, Any], max_slot_s: float | None = None) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    cps = meta["chars_per_s"]
    if not (6.0 <= cps <= 22.0):
        reasons.append(f"speech_rate_out_of_bounds:{cps:.2f}_cps")
    if meta["peak_dbfs"] > -0.5:
        reasons.append(f"peak_too_high:{meta['peak_dbfs']:.2f}_dbfs")
    if not (-26.0 <= meta["mean_dbfs"] <= -12.0):
        reasons.append(f"mean_out_of_bounds:{meta['mean_dbfs']:.2f}_dbfs")
    if not meta["truncation_ok"]:
        reasons.append(f"possible_truncation:raw_tail={meta['raw_tail_dbfs']:.1f}")
    if meta.get("peak_first_10ms", 1.0) >= 0.015:
        reasons.append(f"start_edge_clip:{meta.get('peak_first_10ms'):.4f}")
    if meta.get("peak_last_10ms", 1.0) >= 0.015:
        reasons.append(f"end_edge_clip:{meta.get('peak_last_10ms'):.4f}")
    if max_slot_s is not None and meta["duration_s"] > max_slot_s - 0.02:
        reasons.append(f"exceeds_m3_slot:{meta['duration_s']:.3f}>{max_slot_s:.3f}")
    if meta["duration_s"] < 0.22:
        reasons.append(f"too_short:{meta['duration_s']:.3f}s")
    return len(reasons) == 0, reasons


def extract_viseme_timeline(stereo_or_mono: np.ndarray, sr: int = SAMPLE_RATE, fps: int = FPS) -> list[dict[str, Any]]:
    """
    Compute 30 fps energy envelope and French spectral viseme classification
    among {M_B_P, A, E_I, O, U_OU, F_V, L_N_T, REST}.
    """
    mono = stereo_or_mono[:, 0] if stereo_or_mono.ndim == 2 else stereo_or_mono
    hop = int(round(sr / float(fps)))  # 1600 samples at 48 kHz
    win = 2048
    n_frames = max(1, int(math.ceil(len(mono) / float(hop))))
    hann = np.hanning(win).astype(np.float32)
    freqs = np.fft.rfftfreq(win, d=1.0 / sr)

    m_low = (freqs >= 80) & (freqs < 350)
    m_f1_lo = (freqs >= 300) & (freqs < 550)
    m_f1_hi = (freqs >= 550) & (freqs < 1050)
    m_f2_lo = (freqs >= 750) & (freqs < 1400)
    m_f2_hi = (freqs >= 1450) & (freqs < 3000)
    m_fric = (freqs >= 3000) & (freqs < 9000)

    # First pass: frame RMS
    rms_arr = np.zeros(n_frames, dtype=np.float32)
    for idx in range(n_frames):
        s0 = idx * hop
        s1 = min(len(mono), s0 + hop)
        seg = mono[s0:s1]
        if len(seg) > 0:
            rms_arr[idx] = float(np.sqrt(np.mean(seg ** 2) + 1e-12))

    peak_rms = float(np.max(rms_arr) + 1e-9)
    silence_lin = max(10.0 ** (-44.0 / 20.0), peak_rms * (10.0 ** (-32.0 / 20.0)))

    timeline: list[dict[str, Any]] = []
    prev_energy = 0.0
    for idx in range(n_frames):
        center = idx * hop + hop // 2
        w0 = center - win // 2
        w1 = w0 + win
        buf = np.zeros(win, dtype=np.float32)
        src0 = max(0, w0)
        src1 = min(len(mono), w1)
        dst0 = src0 - w0
        buf[dst0 : dst0 + (src1 - src0)] = mono[src0:src1]

        rms = rms_arr[idx]
        rms_db = float(20.0 * np.log10(rms + 1e-9))
        energy = float(np.clip(rms / max(peak_rms * 0.85, 1e-6), 0.0, 1.0))

        if rms < silence_lin:
            viseme = "REST"
            mouth_open = 0.0
        else:
            spec = np.abs(np.fft.rfft(buf * hann)) ** 2 + 1e-12
            tot = float(np.sum(spec[(freqs >= 80) & (freqs <= 9000)]) + 1e-12)
            e_low = float(np.sum(spec[m_low]) / tot)
            e_f1_lo = float(np.sum(spec[m_f1_lo]) / tot)
            e_f1_hi = float(np.sum(spec[m_f1_hi]) / tot)
            e_f2_lo = float(np.sum(spec[m_f2_lo]) / tot)
            e_f2_hi = float(np.sum(spec[m_f2_hi]) / tot)
            e_fric = float(np.sum(spec[m_fric]) / tot)
            delta_e = energy - prev_energy

            # Classify French viseme acoustically
            if e_fric > 0.28:
                viseme = "F_V" if e_low > 0.14 else "L_N_T"
                mouth_open = 0.25
            elif (delta_e > 0.18 and e_low > 0.42) or (energy < 0.18 and e_low > 0.50):
                viseme = "M_B_P"
                mouth_open = 0.08
            elif e_f1_hi > max(e_f1_lo, e_f2_hi) * 0.85 and e_f1_hi > 0.22:
                viseme = "A"
                mouth_open = float(np.clip(0.55 + 0.45 * energy, 0.5, 1.0))
            elif e_f2_hi > 0.18 and e_f2_hi > e_f2_lo * 1.1:
                viseme = "E_I"
                mouth_open = float(np.clip(0.35 + 0.35 * energy, 0.3, 0.75))
            elif e_f2_lo > 0.16 or (e_f1_lo > 0.25 and e_f1_hi > 0.12):
                viseme = "O"
                mouth_open = float(np.clip(0.45 + 0.40 * energy, 0.4, 0.85))
            elif e_low + e_f1_lo > 0.55:
                viseme = "U_OU"
                mouth_open = float(np.clip(0.25 + 0.30 * energy, 0.2, 0.55))
            elif e_fric > 0.12:
                viseme = "L_N_T"
                mouth_open = 0.30
            else:
                viseme = "E_I" if e_f2_hi >= e_f2_lo else "O"
                mouth_open = float(np.clip(0.30 + 0.35 * energy, 0.25, 0.70))

        prev_energy = energy
        timeline.append({
            "frame": idx,
            "t_s": round(idx / float(fps), 4),
            "energy": round(energy, 4),
            "rms_dbfs": round(rms_db, 2),
            "viseme": viseme,
            "mouth_open": round(mouth_open, 3),
        })
    return timeline


# ---------------------------------------------------------------------------
# ComfyUI TTS Helpers (Serialized via comfy_budget.py)
# ---------------------------------------------------------------------------

def upload_wav_to_comfy(wav_path: Path, comfy_url: str = cb.COMFY_URL) -> str:
    boundary = f"----V13Audio{uuid.uuid4().hex}"
    data = wav_path.read_bytes()
    body = b"".join([
        f'--{boundary}\r\nContent-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n'.encode(),
        f'--{boundary}\r\nContent-Disposition: form-data; name="type"\r\n\r\ninput\r\n'.encode(),
        f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{wav_path.name}"\r\nContent-Type: audio/wav\r\n\r\n'.encode(),
        data,
        f"\r\n--{boundary}--\r\n".encode(),
    ])
    req = urllib.request.Request(
        f"{comfy_url.rstrip('/')}/upload/image",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with cb._NO_PROXY_OPENER.open(req, timeout=60.0) as resp:
        return json.loads(resp.read().decode("utf-8"))["name"]


def download_first_audio(outputs: dict, dest: Path, comfy_url: str = cb.COMFY_URL) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    for node_out in outputs.values():
        for key in ("audio", "files"):
            for item in node_out.get(key, []):
                params = urllib.parse.urlencode({
                    "filename": item["filename"],
                    "subfolder": item.get("subfolder", ""),
                    "type": item.get("type", "output"),
                })
                raw = cb._http_bytes(f"view?{params}", timeout=60.0, comfy_url=comfy_url)
                tmp = dest.with_name(f".{dest.name}.{os.getpid()}.tmp")
                tmp.write_bytes(raw)
                os.replace(tmp, dest)
                return dest
    raise cb.ComfyError("No audio output found in ComfyUI outputs.")


def _pad_qwen_ref_text(text: str) -> str:
    """UnifiedVoiceDesignerNode requires stripped reference_text >= 10 chars."""
    t = text.strip()
    if len(t) >= 10:
        return t
    if t.lower().startswith("bzzz"):
        return "Mmm... mmm... mmm..."
    if "hihi" in t.lower():
        return "Ihi, ihi, ihi !"
    if "wow" in t.lower():
        return "Waouh....."
    return t + ("." * (10 - len(t)))


def build_qwen3_vd_workflow(
    text: str,
    voice_instruction: str,
    seed: int,
    temperature: float = 0.70,
    filename_prefix: str = "v13_tts/line",
) -> dict[str, Any]:
    ref_text = _pad_qwen_ref_text(text)
    return {
        "1": {
            "class_type": "Qwen3TTSEngineNode",
            "inputs": {
                "model_variant": "Voice Design - 1.7B VoiceDesign",
                "device": "auto",
                "voice_preset": "None (Zero-shot / Custom)",
                "language": "French",
                "instruct": "",
                "top_k": 50,
                "top_p": 0.95,
                "temperature": temperature,
                "repetition_penalty": 1.05,
                "max_new_tokens": 2048,
                "dtype": "float16",
                "attn_implementation": "sdpa",
                "x_vector_only_mode": False,
                "use_torch_compile": False,
                "use_cuda_graphs": False,
                "compile_mode": "default",
                "asr_use_forced_aligner": False,
                "asr_translate_target_language": "French",
                "asr_translate_instruction_override": (
                    "Translate the speech from {source_language} into {target_language} text. "
                    "Return only the translated text."
                ),
                "runtime_mode": "⚠️ Shared Runtime",
            },
        },
        "2": {
            "class_type": "UnifiedVoiceDesignerNode",
            "inputs": {
                "TTS_engine": ["1", 0],
                "reference_text": ref_text,
                "seed": seed,
                "voice_instruction": voice_instruction,
            },
        },
        "3": {
            "class_type": "SaveAudioAdvanced",
            "inputs": {
                "audio": ["2", 1],
                "filename_prefix": filename_prefix,
                "format": "flac",
            },
        },
    }


def build_chatterbox_clone_workflow(
    text: str,
    uploaded_ref_name: str,
    seed: int,
    exaggeration: float = 0.65,
    temperature: float = 0.78,
    filename_prefix: str = "v13_tts/cb_line",
) -> dict[str, Any]:
    return {
        "1": {
            "class_type": "ChatterBoxOfficial23LangEngineNode",
            "inputs": {
                "model_version": "v3",
                "language": "French",
                "device": "cpu",  # Mandatory ROCm MIOpen workaround when opt_narrator is passed
                "exaggeration": exaggeration,
                "temperature": temperature,
                "cfg_weight": 0.5,
                "repetition_penalty": 1.2,
                "min_p": 0.05,
                "top_p": 1.0,
            },
        },
        "2": {"class_type": "LoadAudio", "inputs": {"audio": uploaded_ref_name}},
        "3": {
            "class_type": "UnifiedTTSTextNode",
            "inputs": {
                "TTS_engine": ["1", 0],
                "text": text,
                "narrator_voice": "none",
                "seed": seed,
                "opt_narrator": ["2", 0],
                "enable_chunking": True,
                "max_chars_per_chunk": 400,
                "chunk_combination_method": "auto",
                "silence_between_chunks_ms": 100,
                "enable_audio_cache": False,
                "batch_size": 0,
            },
        },
        "4": {
            "class_type": "SaveAudioAdvanced",
            "inputs": {"audio": ["3", 0], "filename_prefix": filename_prefix, "format": "flac"},
        },
    }


def run_comfy_batch(
    jobs: list[dict[str, Any]],
    mode: str = "turbo_gpu",
    timeout_s: float = 240.0,
) -> list[dict[str, Any]]:
    """
    Execute a small batch of TTS workflows under one gpu_serial_lock acquisition
    (free_before on job 0, free_after on final job) so Qwen3-TTS stays warm across
    the sub-batch while periodically yielding the GPU lock.
    """
    results: list[dict[str, Any]] = []
    if not jobs:
        return results
    with cb.gpu_serial_lock():
        cb.free_comfy_memory(unload_models=True, free_memory=True)
        time.sleep(0.5)
        try:
            for idx, job in enumerate(jobs):
                wf = job["workflow"]
                t0 = time.time()
                res = cb._http_json(
                    "prompt",
                    method="POST",
                    payload={"prompt": wf, "client_id": f"v13-m2-{uuid.uuid4().hex[:8]}"},
                    timeout=30.0,
                )
                if res.get("node_errors"):
                    raise cb.ComfyError(f"node_errors: {json.dumps(res['node_errors'])}")
                pid = res["prompt_id"]
                while True:
                    elapsed = time.time() - t0
                    if elapsed > timeout_s:
                        cb.interrupt_comfy()
                        cb.clear_pending_queue(prompt_id=pid)
                        cb.free_comfy_memory(unload_models=True, free_memory=True)
                        raise cb.ComfyTimeoutError(f"TTS job {pid} exceeded {timeout_s}s")
                    hist = cb._http_json(f"history/{pid}", timeout=15.0)
                    if pid in hist:
                        entry = hist[pid]
                        st = entry.get("status", {})
                        if st.get("status_str") == "error":
                            msg = json.dumps(st, ensure_ascii=False)
                            cb.free_comfy_memory(unload_models=True, free_memory=True)
                            raise cb.ComfyError(f"ComfyUI TTS error on {pid}: {msg}")
                        if st.get("completed") or st.get("status_str") == "success":
                            results.append({
                                "tag": job["tag"],
                                "prompt_id": pid,
                                "elapsed_s": round(time.time() - t0, 2),
                                "outputs": entry.get("outputs", {}),
                            })
                            break
                    time.sleep(1.5)
        finally:
            cb.free_comfy_memory(unload_models=True, free_memory=True)
    return results


# ---------------------------------------------------------------------------
# Stage A: Benchmark & Role Smoke-Test
# ---------------------------------------------------------------------------

def run_stage_benchmark(skip_chatterbox: bool = False) -> None:
    BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)
    anchors_dir = BENCHMARK_DIR / "anchors"
    cb_dir = BENCHMARK_DIR / "chatterbox_vs_qwen"
    roles_dir = BENCHMARK_DIR / "roles"
    for d in (anchors_dir, cb_dir, roles_dir):
        d.mkdir(parents=True, exist_ok=True)

    # 1) Generate ~10s anchors for Narratrice, Lili, Vieux Tournesol
    anchor_jobs = []
    for role in ("Narratrice", "Lili", "Vieux Tournesol"):
        out_wav = anchors_dir / f"anchor_{role.lower().replace(' ', '_')}.wav"
        if not out_wav.exists():
            prof = ROLE_PROFILES[role]
            anchor_jobs.append({
                "tag": role,
                "out_wav": out_wav,
                "text": prof["anchor_text"],
                "workflow": build_qwen3_vd_workflow(
                    text=prof["anchor_text"],
                    voice_instruction=prof["voice_instruction"],
                    seed=prof["seed"],
                    temperature=prof["temperature"],
                    filename_prefix=f"v13_bench/anchor_{role.lower().replace(' ', '_')}",
                ),
            })

    if anchor_jobs:
        print(f"[Benchmark] Generating {len(anchor_jobs)} anchor clips (Qwen3-TTS 1.7B VoiceDesign)...", flush=True)
        res_list = run_comfy_batch(anchor_jobs, timeout_s=240.0)
        for job, r in zip(anchor_jobs, res_list):
            flac = job["out_wav"].with_suffix(".flac")
            download_first_audio(r["outputs"], flac)
            mono = decode_audio_to_mono_48k(flac)
            norm, meta = trim_and_normalize_speech(mono, len(job["text"]))
            write_wav_pcm16_atomic(job["out_wav"], norm)
            flac.unlink(missing_ok=True)
            print(f"  [Anchor OK] {job['tag']}: {meta['duration_s']}s ({r['elapsed_s']}s gen)", flush=True)

    # 2) Generate smoke-tests for all 21 speaking roles (in chunks of 7 to yield GPU periodically)
    role_jobs = []
    for role, prof in ROLE_PROFILES.items():
        slug = role.lower().replace(" ", "_").replace("é", "e").replace("è", "e")
        out_wav = roles_dir / f"smoke_{slug}.wav"
        if not out_wav.exists():
            role_jobs.append({
                "tag": role,
                "out_wav": out_wav,
                "text": prof["smoke_text"],
                "workflow": build_qwen3_vd_workflow(
                    text=prof["smoke_text"],
                    voice_instruction=prof["voice_instruction"],
                    seed=prof["seed"],
                    temperature=prof["temperature"],
                    filename_prefix=f"v13_bench/smoke_{slug}",
                ),
            })

    for i in range(0, len(role_jobs), 7):
        chunk = role_jobs[i : i + 7]
        print(f"[Benchmark] Role smoke-test batch {i // 7 + 1}: {[j['tag'] for j in chunk]}", flush=True)
        res_list = run_comfy_batch(chunk, timeout_s=240.0)
        for job, r in zip(chunk, res_list):
            flac = job["out_wav"].with_suffix(".flac")
            download_first_audio(r["outputs"], flac)
            mono = decode_audio_to_mono_48k(flac)
            norm, meta = trim_and_normalize_speech(mono, len(job["text"]))
            write_wav_pcm16_atomic(job["out_wav"], norm)
            flac.unlink(missing_ok=True)
            print(f"  [Smoke OK] {job['tag']}: {meta['duration_s']}s, {meta['chars_per_s']} cps ({r['elapsed_s']}s)", flush=True)

    # 3) ChatterBox cloning benchmark on Narratrice, Lili, Vieux Tournesol (optional skip if already tested)
    if not skip_chatterbox:
        bench_cases = [
            ("Narratrice", "Au lever du soleil, Lili ouvrit grands les yeux et prépara son sac à dos."),
            ("Lili", "Oh oui, s'il vous plaît ! C'est merveilleux !"),
            ("Vieux Tournesol", "Regarde bien chaque matin, et tu comprendras ses petits miracles."),
        ]
        for role, test_text in bench_cases:
            slug = role.lower().replace(" ", "_").replace("é", "e")
            qwen_wav = cb_dir / f"qwen_{slug}.wav"
            cb_wav = cb_dir / f"chatterbox_{slug}.wav"
            prof = ROLE_PROFILES[role]
            if not qwen_wav.exists():
                r_q = run_comfy_batch([{
                    "tag": f"qwen_{slug}",
                    "workflow": build_qwen3_vd_workflow(
                        text=test_text,
                        voice_instruction=prof["voice_instruction"],
                        seed=prof["seed"],
                        temperature=prof["temperature"],
                        filename_prefix=f"v13_bench/qwen_{slug}",
                    ),
                }], timeout_s=240.0)[0]
                flac = qwen_wav.with_suffix(".flac")
                download_first_audio(r_q["outputs"], flac)
                mono = decode_audio_to_mono_48k(flac)
                norm, _ = trim_and_normalize_speech(mono, len(test_text))
                write_wav_pcm16_atomic(qwen_wav, norm)
                flac.unlink(missing_ok=True)
                print(f"  [Bench Qwen] {role}: {r_q['elapsed_s']}s", flush=True)

            if not cb_wav.exists():
                anchor_wav = anchors_dir / f"anchor_{role.lower().replace(' ', '_')}.wav"
                uploaded_name = upload_wav_to_comfy(anchor_wav)
                try:
                    r_cb = run_comfy_batch([{
                        "tag": f"cb_{slug}",
                        "workflow": build_chatterbox_clone_workflow(
                            text=test_text,
                            uploaded_ref_name=uploaded_name,
                            seed=prof["seed"],
                            filename_prefix=f"v13_bench/cb_{slug}",
                        ),
                    }], timeout_s=900.0)[0]
                    flac = cb_wav.with_suffix(".flac")
                    download_first_audio(r_cb["outputs"], flac)
                    mono = decode_audio_to_mono_48k(flac)
                    norm, _ = trim_and_normalize_speech(mono, len(test_text))
                    write_wav_pcm16_atomic(cb_wav, norm)
                    flac.unlink(missing_ok=True)
                    print(f"  [Bench ChatterBox] {role}: {r_cb['elapsed_s']}s", flush=True)
                except Exception as exc:
                    print(f"  [Bench ChatterBox WARN] {role}: {exc}", flush=True)


# ---------------------------------------------------------------------------
# Stage B: Bulk Dialogue Synthesis + Automated QA Gate + Viseme Manifest
# ---------------------------------------------------------------------------

LINE_SEED_OVERRIDES: dict[str, int] = {
    "v13_s02_narratrice_01": 13171,
    "v13_s02_lili_01": 13273,
    "v13_s04_narratrice_01": 13101,
    "v13_s04_lili_01": 13261,
    "v13_s05_lili_01": 13261,
    "v13_s07_narratrice_01": 13147,
    "v13_s07_lili_01": 13293,
    "v13_s08_narratrice_01": 13101,
    "v13_s08_narratrice_02": 13181,
    "v13_s08_lili_01": 13295,
    "v13_s09_lili_01": 13283,
    "v13_s10_tournesol_02": 13317,
    "v13_s10_lili_01": 13297,
    "v13_s11_lili_01": 13295,
    "v13_s12_lili_01": 13299,
    "v13_s13_fleur_02": 13807,
    "v13_s14_marguerite_01": 13829,
    "v13_s14_lili_01": 13301,
    "v13_s15_lili_01": 13305,
    "v13_s16_lili_01": 13307,
    "v13_s16_narratrice_01": 13193,
    "v13_s16_narratrice_02": 13181,
    "v13_s17_lili_01": 13309,
    "v13_s19_narratrice_01": 13173,
    "v13_s19_lili_01": 13311,
    "v13_s20_narratrice_02": 13127,
    "v13_s20_lili_01": 13267,
    "v13_s21_narratrice_01": 13185,
    "v13_s21_lili_01": 13313,
    "v13_s22_narratrice_01": 13181,
    "v13_s22_narratrice_02": 13179,
    "v13_s22_lili_01": 13253,
}

# Lines where Qwen3-TTS benefits from a preceding French carrier sentence
# ("Bonjour. ... ") that is cleanly sliced off at the inter-sentence silence valley.
CARRIER_PREFIX_LINES: set[str] = {
    "v13_s02_lili_01",
    "v13_s04_narratrice_01",
    "v13_s05_lili_01",
    "v13_s07_tulipe2_01",
    "v13_s08_narratrice_01",
    "v13_s08_narratrice_02",
    "v13_s11_lili_01",
    "v13_s12_lili_01",
    "v13_s15_lili_01",
    "v13_s16_narratrice_01",
    "v13_s16_narratrice_02",
    "v13_s17_lili_01",
    "v13_s19_lili_01",
    "v13_s21_narratrice_01",
    "v13_s22_narratrice_01",
}


def _strip_carrier_prefix(mono: np.ndarray, sr: int = SAMPLE_RATE) -> np.ndarray:
    """Find the silence valley after the short carrier word ('Bonjour.') and return the remainder."""
    win = int(0.015 * sr)
    hop = int(0.005 * sr)
    n_frames = max(1, (len(mono) - win) // hop + 1)
    rms = np.array([float(np.sqrt(np.mean(mono[i * hop : i * hop + win] ** 2) + 1e-12)) for i in range(n_frames)])
    rms_db = 20.0 * np.log10(rms + 1e-9)
    pk_db = float(np.max(rms_db))
    sil_thresh = max(-48.0, pk_db - 32.0)

    # Carrier ("Bonjour.") starts inside 0..1.2s and ends before 1.8s; find the longest silence gap in 0.35..2.0s
    i0 = int(0.35 / 0.005)
    i1 = min(n_frames - 1, int(2.20 / 0.005))
    best_gap_end = None
    run_start = None
    best_len = 0
    for idx in range(i0, i1):
        if rms_db[idx] < sil_thresh:
            if run_start is None:
                run_start = idx
        else:
            if run_start is not None:
                glen = idx - run_start
                if glen > best_len:
                    best_len = glen
                    best_gap_end = idx
                run_start = None
    if best_gap_end is not None and best_len >= 6:  # >= 30ms silent valley
        cut_samp = max(0, (best_gap_end - 4) * hop)
        return mono[cut_samp:].copy()
    return mono


def _emotion_augmented_instruction(speaker: str, vocal_direction: str, text: str) -> str:
    base = ROLE_PROFILES[speaker]["voice_instruction"]
    # Keep speaker timbre identical while subtly guiding delivery IN FRENCH so English phonetics never leak in!
    vd_low = (vocal_direction or "").lower()
    extra = ""
    if speaker == "Fleur rose fatiguée":
        if "fragile" in vd_low or "lasse" in vd_low:
            extra = " Interprétation : voix très fatiguée, fragile et douce."
        else:
            extra = " Interprétation : voix calme, chaleureuse et reconnaissante."
    elif speaker == "Papillon violet":
        if "inquiet" in vd_low or "sanglot" in vd_low:
            extra = " Interprétation : voix inquiète et fragile de petit garçon perdu."
        else:
            extra = " Interprétation : voix soulagée, joyeuse et reconnaissante."
    elif speaker == "Lili":
        if "murmure" in vd_low or "rêveur" in vd_low or "apaisé" in vd_low:
            extra = " Interprétation : doux murmure posé et tendre, prononciation parisienne limpide."
        elif "bourdonnement" in vd_low:
            extra = " Interprétation : doux bourdonnement mélodieux bouche fermée, calme et apaisant."
        elif "fou rire" in vd_low:
            extra = " Interprétation : rire enfantin joyeux et naturel, sans crier."
        elif "entraînante" in vd_low:
            extra = " Interprétation : voix rassurante, douce et encourageante, sans crier ni précipitation."
        elif "parfum" in text.lower() or "qu'est-ce que cela" in text.lower():
            extra = " Interprétation : calme, posée, articulant clairement chaque syllabe française."
        elif "confiture" in text.lower():
            extra = " Interprétation : doux émerveillement gourmand."
    elif speaker == "Narratrice":
        if "murmurée" in vd_low or "berçante" in vd_low:
            extra = " Interprétation : voix très douce et berçante, rythme apaisé."
        elif "carte froissée" in text.lower() or "nouveaux champs" in text.lower() or "continue de rêver" in text.lower():
            extra = " Interprétation : rythme fluide et vivant de conteuse, sans longues pauses."
    return base + extra


def _split_two_phrases(mono: np.ndarray, sr: int = SAMPLE_RATE) -> tuple[np.ndarray, np.ndarray]:
    """Split a two-sentence line at its widest internal silence valley."""
    win = int(0.015 * sr)
    hop = int(0.005 * sr)
    n_frames = max(1, (len(mono) - win) // hop + 1)
    rms_db = np.array([20.0 * np.log10(float(np.sqrt(np.mean(mono[i * hop : i * hop + win] ** 2) + 1e-12)) + 1e-9) for i in range(n_frames)])
    pk = float(np.max(rms_db))
    sil = max(-48.0, pk - 30.0)
    i0 = int(0.15 * len(rms_db))
    i1 = int(0.65 * len(rms_db))
    best_mid = None
    best_len = 0
    run_s = None
    for idx in range(i0, i1):
        if rms_db[idx] < sil:
            if run_s is None:
                run_s = idx
        else:
            if run_s is not None:
                if idx - run_s > best_len:
                    best_len = idx - run_s
                    best_mid = (run_s + idx) // 2
                run_s = None
    if best_mid is not None and best_len >= 6:
        c = best_mid * hop
        return mono[:c].copy(), mono[c:].copy()
    mid = len(mono) // 2
    return mono[:mid].copy(), mono[mid:].copy()


def _atempo_match(mono_t: np.ndarray, target_len: int, tmp_dir: Path) -> np.ndarray:
    ratio = len(mono_t) / float(max(target_len, 1))
    if abs(ratio - 1.0) <= 0.015 or not (0.60 <= ratio <= 1.65):
        if len(mono_t) > target_len:
            return mono_t[:target_len]
        return np.pad(mono_t, (0, max(0, target_len - len(mono_t))))
    tmp_in = tmp_dir / f"._ch_in_{uuid.uuid4().hex[:6]}.wav"
    tmp_out = tmp_dir / f"._ch_out_{uuid.uuid4().hex[:6]}.wav"
    try:
        write_wav_pcm16_atomic(tmp_in, mono_t)
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(tmp_in), "-af", f"atempo={ratio:.5f}", "-ar", str(SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le", str(tmp_out)],
            check=True,
        )
        arr, _ = read_wav_float(tmp_out)
        return arr[:, 0].astype(np.float32)
    finally:
        tmp_in.unlink(missing_ok=True)
        tmp_out.unlink(missing_ok=True)


def _synthesize_chorus_line(line: dict[str, Any], out_wav: Path, attempt_idx: int) -> tuple[np.ndarray, dict[str, Any], float]:
    """Synthesize each sentence separately across the 3 distinct female flower voices so they align in tight unison."""
    prof = ROLE_PROFILES[line["speaker"]]
    voices = prof["chorus_voices"]
    # Split text into individual clauses if it contains '!' in the middle
    text = line["text"].strip()
    if " ! " in text:
        parts = [p.strip() + " !" if not p.strip().endswith(("!", ".", "?")) else p.strip() for p in text.split(" ! ")]
    else:
        parts = [text]

    total_elapsed = 0.0
    part_mixes: list[np.ndarray] = []
    for p_idx, part_txt in enumerate(parts):
        jobs = []
        for v_idx, v in enumerate(voices):
            seed = v["seed"] + attempt_idx * 101 + v_idx * 17 + p_idx * 31
            jobs.append({
                "tag": f"{line['line_id']}_p{p_idx}_v{v_idx}",
                "voice_cfg": v,
                "workflow": build_qwen3_vd_workflow(
                    text=part_txt,
                    voice_instruction=v["voice_instruction"],
                    seed=seed,
                    temperature=0.66,
                    filename_prefix=f"v13_lines/{line['line_id']}_p{p_idx}_v{v_idx}",
                ),
            })
        res_list = run_comfy_batch(jobs, timeout_s=240.0)
        tracks: list[tuple[np.ndarray, float, int]] = []
        for job, r in zip(jobs, res_list):
            total_elapsed += r["elapsed_s"]
            flac = out_wav.with_name(f".{job['tag']}.flac")
            download_first_audio(r["outputs"], flac)
            mono = decode_audio_to_mono_48k(flac)
            norm, _ = trim_and_normalize_speech(mono, len(part_txt))
            flac.unlink(missing_ok=True)
            tracks.append((norm, job["voice_cfg"]["pan"], job["voice_cfg"]["delay_ms"]))

        lead_len = len(tracks[0][0])
        aligned = [(tracks[0][0], tracks[0][1], tracks[0][2])]
        for mono_t, pan, delay_ms in tracks[1:]:
            matched = _atempo_match(mono_t, lead_len, out_wav.parent)
            aligned.append((matched, pan, delay_ms))

        max_len = max(len(t[0]) + int(round((t[2] * 0.4) * SAMPLE_RATE / 1000.0)) for t in aligned) + 1
        pmix = np.zeros((max_len, 2), dtype=np.float32)
        for mono_t, pan, delay_ms in aligned:
            d_samp = int(round((delay_ms * 0.4) * SAMPLE_RATE / 1000.0))
            l_gain = math.cos((pan + 1.0) * math.pi / 4.0)
            r_gain = math.sin((pan + 1.0) * math.pi / 4.0)
            pmix[d_samp : d_samp + len(mono_t), 0] += mono_t * l_gain
            pmix[d_samp : d_samp + len(mono_t), 1] += mono_t * r_gain
        part_mixes.append(pmix)

    if len(part_mixes) > 1:
        gap = np.zeros((int(0.14 * SAMPLE_RATE), 2), dtype=np.float32)
        stitched = []
        for idx, pm in enumerate(part_mixes):
            if idx > 0:
                stitched.append(gap)
            stitched.append(pm)
        mix = np.vstack(stitched)
    else:
        mix = part_mixes[0]

    mono_mix = 0.5 * (mix[:, 0] + mix[:, 1])
    _, meta = trim_and_normalize_speech(mono_mix, len(line["text"]))
    # Normalize stereo mix gently to match meta gain
    cur_rms = float(20.0 * np.log10(np.sqrt(np.mean(mix ** 2) + 1e-12)))
    gain = 10.0 ** ((-18.0 - cur_rms) / 20.0)
    mix *= gain
    pk = float(np.max(np.abs(mix)) + 1e-9)
    max_pk = 10.0 ** (-1.0 / 20.0)
    if pk > max_pk:
        mix *= max_pk / pk
    mix = apply_fade(mix, SAMPLE_RATE, 15.0, 20.0)
    n_10ms = int(0.010 * SAMPLE_RATE)
    n_24ms = int(0.024 * SAMPLE_RATE)
    if float(np.max(np.abs(mix[:n_10ms]))) >= 0.012:
        mix = np.vstack([np.zeros((n_24ms, 2), dtype=np.float32), mix])
        mix = apply_fade(mix, SAMPLE_RATE, 15.0, 0.0)
    if float(np.max(np.abs(mix[-n_10ms:]))) >= 0.012:
        mix = np.vstack([mix, np.zeros((n_24ms, 2), dtype=np.float32)])
        mix = apply_fade(mix, SAMPLE_RATE, 0.0, 20.0)
    meta["peak_first_10ms"] = round(float(np.max(np.abs(mix[:n_10ms]))), 5)
    meta["peak_last_10ms"] = round(float(np.max(np.abs(mix[-n_10ms:]))), 5)
    meta["peak_dbfs"] = round(float(20.0 * np.log10(np.max(np.abs(mix)) + 1e-9)), 2)
    meta["mean_dbfs"] = round(float(20.0 * np.log10(np.sqrt(np.mean(mix ** 2) + 1e-12))), 2)
    meta["duration_s"] = round(len(mix) / float(SAMPLE_RATE), 4)
    meta["chars_per_s"] = round(len(line["text"]) / max(meta["duration_s"], 1e-4), 2)
    return mix, meta, round(total_elapsed, 2)


def run_stage_dialogues(max_attempts: int = 4, only_lines: set[str] | None = None) -> dict[str, Any]:
    VOICES_DIR.mkdir(parents=True, exist_ok=True)
    CHECKPOINTS_DIR.mkdir(parents=True, exist_ok=True)
    sb = json.loads(STORYBOARD_PATH.read_text(encoding="utf-8"))

    ckpt = cb.load_json(CHECKPOINT_PATH, default={})
    lines_ckpt: dict[str, Any] = ckpt.get("lines", {})

    all_lines: list[dict[str, Any]] = []
    for sc in sb["scenes"]:
        for d in sc.get("9_dialogues", []):
            all_lines.append({
                "scene_id": sc["scene_id"],
                "shot_id": d["shot_id"],
                "offset_in_shot_s": d.get("offset_in_shot_s", 0.0),
                "line_id": d["line_id"],
                "speaker": d["speaker"],
                "text": d["text"],
                "vocal_direction": d.get("vocal_direction", ""),
            })

    # Load M3 shot slot ceilings if timings_v13_locked.json exists (read-only)
    m3_max_slots: dict[str, float] = {}
    timings_p = V13_DIR / "animatic" / "timings_v13_locked.json"
    if timings_p.exists():
        t_data = json.loads(timings_p.read_text(encoding="utf-8"))
        shots_map = {sh["shot_id"]: sh for sc in t_data.get("scenes", []) for sh in sc.get("shots", [])}
        by_sh: dict[str, list[dict[str, Any]]] = {}
        for ev in t_data.get("dialogue_events", []):
            by_sh.setdefault(ev["shot_ref"], []).append(ev)
        for sh_id, evs in by_sh.items():
            sh = shots_map.get(sh_id, {})
            evs_sorted = sorted(evs, key=lambda x: x["start_s"])
            for i, ev in enumerate(evs_sorted):
                next_start = evs_sorted[i + 1]["start_s"] if i + 1 < len(evs_sorted) else sh.get("end_s", ev["end_s"] + 2.0)
                m3_max_slots[ev["line_id"]] = round(next_start - ev["start_s"], 4)

    # Identify pending lines (including any D2 edge-clip failure on disk)
    pending = []
    for item in all_lines:
        lid = item["line_id"]
        wav_p = VOICES_DIR / f"{lid}.wav"
        rec = lines_ckpt.get(lid, {})
        text_hash = cb.sha256_bytes(f"{item['speaker']}|{item['text']}".encode("utf-8"))
        d2_ok = False
        if wav_p.exists():
            arr_chk, sr_chk = read_wav_float(wav_p)
            n10 = int(0.010 * sr_chk)
            pk_f10 = float(np.max(np.abs(arr_chk[:n10])))
            pk_l10 = float(np.max(np.abs(arr_chk[-n10:])))
            d2_ok = (pk_f10 < 0.015) and (pk_l10 < 0.015)
        if only_lines is not None:
            if lid not in only_lines:
                continue
            pending.append((item, text_hash))
            continue
        if wav_p.exists() and d2_ok and rec.get("status") == "PASS" and rec.get("input_hash") == text_hash:
            continue
        pending.append((item, text_hash))

    print(f"[Dialogues] Total lines: {len(all_lines)} | Pending: {len(pending)}", flush=True)

    # Process non-chorus lines in warm batches of 6, chorus lines individually
    regular_pending = [(it, h) for it, h in pending if not ROLE_PROFILES[it["speaker"]].get("is_chorus")]
    chorus_pending = [(it, h) for it, h in pending if ROLE_PROFILES[it["speaker"]].get("is_chorus")]

    # Retry loop up to max_attempts
    for attempt_idx in range(max_attempts):
        if not regular_pending:
            break
        next_retry: list[tuple[dict[str, Any], str]] = []
        for b_start in range(0, len(regular_pending), 6):
            batch_items = regular_pending[b_start : b_start + 6]
            jobs = []
            for it, _ in batch_items:
                prof = ROLE_PROFILES[it["speaker"]]
                base_seed = LINE_SEED_OVERRIDES.get(it["line_id"], prof["seed"])
                # Keep fixed role/override seed on attempt 0; vary deterministically on retries
                seed_used = base_seed if attempt_idx == 0 else base_seed + attempt_idx * 137
                # Keep temperature brisk (>= 0.68) on retries so long lines don't slow down past M3 slot ceilings
                temp_overrides = {
                    "v13_s02_lili_01": 0.61,
                    "v13_s05_lili_01": 0.61,
                    "v13_s11_lili_01": 0.61,
                    "v13_s16_narratrice_01": 0.62,
                }
                base_temp = temp_overrides.get(it["line_id"], prof["temperature"])
                temp = base_temp if attempt_idx == 0 else min(0.75, base_temp + 0.02 * attempt_idx)
                instr = _emotion_augmented_instruction(it["speaker"], it["vocal_direction"], it["text"])
                tts_text = f"Bonjour. ... {it['text']}" if it["line_id"] in CARRIER_PREFIX_LINES else it["text"]
                if it["line_id"] == "v13_s09_lili_01":
                    tts_text = "Wouah, comme de la confiture sucrée... j'adore !"
                elif it["line_id"] == "v13_s05_lili_01":
                    tts_text = "Bonjour. ... Ouah..."
                jobs.append({
                    "tag": it["line_id"],
                    "item": it,
                    "seed": seed_used,
                    "workflow": build_qwen3_vd_workflow(
                        text=tts_text,
                        voice_instruction=instr,
                        seed=seed_used,
                        temperature=temp,
                        filename_prefix=f"v13_lines/{it['line_id']}_a{attempt_idx}",
                    ),
                })
            print(f"[Dialogues] Attempt {attempt_idx + 1} batch ({len(jobs)} lines): {[j['tag'] for j in jobs]}", flush=True)
            res_list = run_comfy_batch(jobs, timeout_s=240.0)
            for job, r in zip(jobs, res_list):
                it = job["item"]
                lid = it["line_id"]
                t_hash = cb.sha256_bytes(f"{it['speaker']}|{it['text']}".encode("utf-8"))
                wav_p = VOICES_DIR / f"{lid}.wav"
                flac = wav_p.with_suffix(".flac")
                download_first_audio(r["outputs"], flac)
                mono = decode_audio_to_mono_48k(flac)
                if lid in CARRIER_PREFIX_LINES:
                    mono = _strip_carrier_prefix(mono)
                norm, meta = trim_and_normalize_speech(mono, len(it["text"]))
                flac.unlink(missing_ok=True)
                m_slot = m3_max_slots.get(lid)
                # If a clean long Narratrice line slightly exceeds M3 slot on final attempt (<= 1.25x),
                # apply transparent pitch-preserving ffmpeg atempo so M3 timings remain 100% intact.
                if m_slot is not None and meta["duration_s"] > m_slot - 0.04:
                    ratio = meta["duration_s"] / (m_slot - 0.12)
                    if (attempt_idx == max_attempts - 1 or ratio <= 1.15) and 1.0 < ratio <= 1.35:
                        stretched = _atempo_match(norm, int((m_slot - 0.12) * SAMPLE_RATE), wav_p.parent)
                        norm, meta = trim_and_normalize_speech(stretched, len(it["text"]))
                ok, reasons = evaluate_line_qa(it["text"], meta, max_slot_s=m_slot)

                rec = lines_ckpt.setdefault(lid, {"attempts": []})
                rec["attempts"].append({
                    "attempt": attempt_idx + 1,
                    "seed": job["seed"],
                    "elapsed_s": r["elapsed_s"],
                    "qa_pass": ok,
                    "reasons": reasons,
                    **meta,
                })
                if ok or attempt_idx == max_attempts - 1:
                    write_wav_pcm16_atomic(wav_p, norm)
                    rec["status"] = "PASS" if ok else "FAIL"
                    rec["input_hash"] = t_hash
                    rec["wav_path"] = str(wav_p.relative_to(V13_DIR)).replace("\\", "/")
                    rec["speaker"] = it["speaker"]
                    rec["scene_id"] = it["scene_id"]
                    rec["shot_id"] = it["shot_id"]
                    rec["text"] = it["text"]
                    rec["qa"] = meta
                    rec["sha256"] = sha256_file(wav_p)
                    print(f"  [{'PASS' if ok else 'FAIL'}] {lid} ({it['speaker']}): {meta['duration_s']}s, {meta['chars_per_s']} cps, peak={meta['peak_dbfs']} dBFS, mean={meta['mean_dbfs']} dBFS {reasons}", flush=True)
                if not ok:
                    next_retry.append((it, t_hash))
        regular_pending = next_retry
        ckpt["lines"] = lines_ckpt
        cb.save_json_atomic(CHECKPOINT_PATH, ckpt)

    # Chorus lines
    for it, t_hash in chorus_pending:
        lid = it["line_id"]
        wav_p = VOICES_DIR / f"{lid}.wav"
        rec = lines_ckpt.setdefault(lid, {"attempts": []})
        for attempt_idx in range(max_attempts):
            mix, meta, elapsed_s = _synthesize_chorus_line(it, wav_p, attempt_idx)
            ok, reasons = evaluate_line_qa(it["text"], meta, max_slot_s=m3_max_slots.get(lid))
            rec["attempts"].append({
                "attempt": attempt_idx + 1,
                "seed": f"chorus_offset_{attempt_idx}",
                "elapsed_s": elapsed_s,
                "qa_pass": ok,
                "reasons": reasons,
                **meta,
            })
            if ok or attempt_idx == max_attempts - 1:
                write_wav_pcm16_atomic(wav_p, mix)
                rec["status"] = "PASS" if ok else "FAIL"
                rec["input_hash"] = t_hash
                rec["wav_path"] = str(wav_p.relative_to(V13_DIR)).replace("\\", "/")
                rec["speaker"] = it["speaker"]
                rec["scene_id"] = it["scene_id"]
                rec["shot_id"] = it["shot_id"]
                rec["text"] = it["text"]
                rec["qa"] = meta
                rec["sha256"] = sha256_file(wav_p)
                print(f"  [{'PASS' if ok else 'FAIL'} CHORUS] {lid}: {meta['duration_s']}s, {meta['chars_per_s']} cps {reasons}", flush=True)
            if ok:
                break
        ckpt["lines"] = lines_ckpt
        cb.save_json_atomic(CHECKPOINT_PATH, ckpt)

    # Build 30fps viseme manifest across all 67 lines
    manifest_lines: list[dict[str, Any]] = []
    for it in all_lines:
        lid = it["line_id"]
        wav_p = VOICES_DIR / f"{lid}.wav"
        samples, sr = read_wav_float(wav_p)
        timeline = extract_viseme_timeline(samples, sr=sr, fps=FPS)
        dur_s = len(samples) / float(sr)
        manifest_lines.append({
            "line_id": lid,
            "scene_id": it["scene_id"],
            "shot_id": it["shot_id"],
            "offset_in_shot_s": it["offset_in_shot_s"],
            "speaker": it["speaker"],
            "text": it["text"],
            "wav": str(wav_p.relative_to(V13_DIR)).replace("\\", "/"),
            "sample_rate": sr,
            "channels": int(samples.shape[1]),
            "duration_s": round(dur_s, 4),
            "frame_count_30fps": len(timeline),
            "qa": lines_ckpt[lid]["qa"],
            "visemes_30fps": timeline,
        })

    manifest = {
        "schema_version": "13.0",
        "fps": FPS,
        "sample_rate": SAMPLE_RATE,
        "viseme_alphabet": VISEME_SET,
        "line_count": len(manifest_lines),
        "lines": manifest_lines,
    }
    cb.save_json_atomic(MANIFEST_PATH, manifest)
    print(f"[Dialogues] Wrote {MANIFEST_PATH} ({len(manifest_lines)} lines)", flush=True)
    return manifest


# ---------------------------------------------------------------------------
# Stage C: Fresh 48 kHz Stereo Procedural SFX & Ambience Synthesis
# ---------------------------------------------------------------------------

def _rng_for_cue(cue_id: str) -> np.random.Generator:
    digest = hashlib.sha256(f"v13_sfx_{cue_id}".encode("utf-8")).digest()
    seed = int.from_bytes(digest[:8], "little")
    return np.random.default_rng(seed)


def _pink_noise(rng: np.random.Generator, n: int) -> np.ndarray:
    white = rng.standard_normal(n).astype(np.float64)
    # Voss-like 3-stage IIR pinking filter
    b = [0.049922035, -0.095993537, 0.050612699, -0.004408786]
    a = [1.0, -2.494956002, 2.017265875, -0.522189400]
    pink = signal.lfilter(b, a, white)
    pink /= np.max(np.abs(pink)) + 1e-9
    return pink.astype(np.float32)


def _bandpass(x: np.ndarray, lo: float, hi: float, order: int = 2, sr: int = SAMPLE_RATE) -> np.ndarray:
    nyq = 0.5 * sr
    lo_n = max(10.0 / nyq, min(0.95, lo / nyq))
    hi_n = max(lo_n + 0.005, min(0.98, hi / nyq))
    sos = signal.butter(order, [lo_n, hi_n], btype="bandpass", output="sos")
    return signal.sosfilt(sos, x.astype(np.float64)).astype(np.float32)


def _lowpass(x: np.ndarray, cutoff: float, order: int = 2, sr: int = SAMPLE_RATE) -> np.ndarray:
    sos = signal.butter(order, min(0.95, cutoff / (0.5 * sr)), btype="lowpass", output="sos")
    return signal.sosfilt(sos, x.astype(np.float64)).astype(np.float32)


def _stereoize(mono_l: np.ndarray, mono_r: np.ndarray | None = None, delay_samples: int = 18) -> np.ndarray:
    if mono_r is None:
        mono_r = np.roll(mono_l, delay_samples)
    return np.column_stack([mono_l, mono_r]).astype(np.float32)


def _synth_crickets(rng: np.random.Generator, n: int, sr: int = SAMPLE_RATE, density: float = 1.0) -> np.ndarray:
    t = np.arange(n, dtype=np.float64) / sr
    out = np.zeros((n, 2), dtype=np.float32)
    chirp_rate = 1.6 * density
    n_chirps = int((n / sr) * chirp_rate)
    for _ in range(n_chirps):
        t0 = rng.uniform(0.1, (n / sr) - 0.35)
        f_car = rng.uniform(4100.0, 4750.0)
        pan = rng.uniform(-0.7, 0.7)
        for pulse in range(3):
            p_start = int((t0 + pulse * 0.042) * sr)
            p_len = int(0.026 * sr)
            if p_start + p_len >= n:
                continue
            pt = np.arange(p_len, dtype=np.float64) / sr
            env = np.sin(np.pi * np.arange(p_len) / p_len) ** 1.5
            sig = (np.sin(2 * np.pi * f_car * pt) + 0.35 * np.sin(2 * np.pi * (f_car * 1.98) * pt)) * env * 0.14
            out[p_start : p_start + p_len, 0] += sig * math.cos((pan + 1) * math.pi / 4)
            out[p_start : p_start + p_len, 1] += sig * math.sin((pan + 1) * math.pi / 4)
    return out


def _synth_birds(rng: np.random.Generator, n: int, sr: int = SAMPLE_RATE, count: int = 5) -> np.ndarray:
    out = np.zeros((n, 2), dtype=np.float32)
    dur = n / float(sr)
    for _ in range(count):
        t0 = rng.uniform(0.15, max(0.3, dur - 0.6))
        pan = rng.uniform(-0.65, 0.65)
        f0 = rng.uniform(2200.0, 3600.0)
        for note in range(rng.integers(2, 5)):
            ns = int((t0 + note * rng.uniform(0.09, 0.15)) * sr)
            nl = int(rng.uniform(0.06, 0.12) * sr)
            if ns + nl >= n:
                continue
            nt = np.arange(nl, dtype=np.float64) / sr
            sweep = f0 * (1.0 + rng.uniform(-0.22, 0.32) * (nt / (nl / sr)))
            phase = 2 * np.pi * np.cumsum(sweep) / sr
            env = np.sin(np.pi * np.arange(nl) / nl) ** 1.2
            sig = np.sin(phase) * env * 0.18
            out[ns : ns + nl, 0] += sig * math.cos((pan + 1) * math.pi / 4)
            out[ns : ns + nl, 1] += sig * math.sin((pan + 1) * math.pi / 4)
    return out


def _synth_water(rng: np.random.Generator, n: int, lo: float, hi: float, bubbles: int = 25, sr: int = SAMPLE_RATE, flow_gain: float = 0.55) -> np.ndarray:
    p_l = _bandpass(_pink_noise(rng, n), lo, hi, sr=sr)
    p_r = _bandpass(_pink_noise(rng, n), lo, hi, sr=sr)
    t = np.arange(n, dtype=np.float64) / sr
    mod = 0.72 + 0.28 * np.sin(2 * np.pi * 0.22 * t + 0.5 * np.sin(2 * np.pi * 0.07 * t))
    out = np.column_stack([p_l * mod, p_r * mod]) * flow_gain
    for _ in range(bubbles):
        bs = int(rng.uniform(0.05, n / sr - 0.12) * sr)
        bl = int(rng.uniform(0.025, 0.075) * sr)
        if bs + bl >= n:
            continue
        bt = np.arange(bl, dtype=np.float64) / sr
        f_b = rng.uniform(550.0, 1750.0)
        freq_sweep = f_b * (1.0 + 0.65 * (bt / (bl / sr)))
        phase = 2 * np.pi * np.cumsum(freq_sweep) / sr
        env = np.exp(-bt * 45.0) * np.sin(np.pi * np.arange(bl) / bl) ** 0.5
        pan = rng.uniform(-0.7, 0.7)
        sig = np.sin(phase) * env * 0.18
        out[bs : bs + bl, 0] += sig * math.cos((pan + 1) * math.pi / 4)
        out[bs : bs + bl, 1] += sig * math.sin((pan + 1) * math.pi / 4)
    return out.astype(np.float32)


def _synth_chimes_or_harp(rng: np.random.Generator, n: int, freqs: list[float], decay: float = 2.8, bright: float = 0.35, sr: int = SAMPLE_RATE) -> np.ndarray:
    out = np.zeros((n, 2), dtype=np.float32)
    step_s = min(0.14, (n / sr) * 0.45 / max(1, len(freqs)))
    for i, f in enumerate(freqs):
        s0 = int(i * step_s * sr)
        if s0 >= n - 100:
            break
        rem = n - s0
        t = np.arange(rem, dtype=np.float64) / sr
        env = (1.0 - np.exp(-t * 180.0)) * np.exp(-t * decay)
        sig = (
            np.sin(2 * np.pi * f * t)
            + bright * np.sin(2 * np.pi * 2.0 * f * t) * np.exp(-t * decay * 1.4)
            + 0.15 * bright * np.sin(2 * np.pi * 3.01 * f * t) * np.exp(-t * decay * 2.2)
        ) * env * 0.28
        pan = -0.35 + 0.7 * (i / max(1, len(freqs) - 1))
        out[s0:, 0] += sig * math.cos((pan + 1) * math.pi / 4)
        out[s0:, 1] += sig * math.sin((pan + 1) * math.pi / 4)
    return out


def _synth_wing_buzz(rng: np.random.Generator, n: int, base_hz: float = 195.0, sweep_hz: float = 25.0, amp_mod: float = 1.0, sr: int = SAMPLE_RATE) -> np.ndarray:
    t = np.arange(n, dtype=np.float64) / sr
    dur = n / float(sr)
    f_t = base_hz + sweep_hz * np.sin(np.pi * t / max(dur, 0.1)) + 4.5 * np.sin(2 * np.pi * 7.0 * t)
    phase = 2 * np.pi * np.cumsum(f_t) / sr
    sig = (
        0.55 * np.sin(phase)
        + 0.35 * np.sin(2 * phase + 0.3)
        + 0.20 * np.sin(3 * phase)
        + 0.10 * np.sin(4 * phase)
    )
    air = _bandpass(_pink_noise(rng, n), 350.0, 2600.0, sr=sr) * 0.22
    env = np.sin(np.pi * t / dur) ** 0.7
    if amp_mod != 1.0:
        env *= (0.75 + 0.25 * np.sin(2 * np.pi * amp_mod * t))
    mono = (sig * 0.35 + air) * env
    pan_lfo = 0.25 * np.sin(2 * np.pi * 0.8 * t)
    out = np.column_stack([mono * (0.85 - pan_lfo), mono * (0.85 + pan_lfo)])
    return out.astype(np.float32)


def _synth_rustle_or_crunch(rng: np.random.Generator, n: int, lo: float, hi: float, bursts: int = 12, sr: int = SAMPLE_RATE) -> np.ndarray:
    out = np.zeros((n, 2), dtype=np.float32)
    dur = n / float(sr)
    for _ in range(bursts):
        b0 = int(rng.uniform(0.03, max(0.06, dur - 0.18)) * sr)
        bl = int(rng.uniform(0.04, 0.16) * sr)
        if b0 + bl >= n:
            continue
        noise = _bandpass(_pink_noise(rng, bl), lo, hi, sr=sr)
        # Add crisp micro-crackle impulses
        imp = np.zeros(bl, dtype=np.float32)
        for _ in range(rng.integers(3, 11)):
            imp[rng.integers(0, bl)] = rng.uniform(0.3, 1.0)
        imp_f = _bandpass(imp, lo * 1.2, min(14000.0, hi * 1.4), sr=sr) * 1.8
        env = np.sin(np.pi * np.arange(bl) / bl) ** 1.1
        pan = rng.uniform(-0.5, 0.5)
        sig = (noise * 0.6 + imp_f * 0.4) * env
        out[b0 : b0 + bl, 0] += sig * math.cos((pan + 1) * math.pi / 4)
        out[b0 : b0 + bl, 1] += sig * math.sin((pan + 1) * math.pi / 4)
    return out


def synthesize_cue(cue_id: str) -> np.ndarray:
    rng = _rng_for_cue(cue_id)
    cid = cue_id.lower()
    is_amb = cid.startswith("sfx_amb_")

    if is_amb:
        dur_s = 12.0
        n = int(dur_s * SAMPLE_RATE)
        t = np.arange(n, dtype=np.float64) / SAMPLE_RATE

        if "water" in cid or "fountain" in cid or "river" in cid or "brook" in cid or "waterfall" in cid:
            lo, hi = (180.0, 2200.0) if "waterfall" in cid else (240.0, 3200.0)
            bub = 45 if ("fountain" in cid or "brook" in cid) else 20
            out = _synth_water(rng, n, lo, hi, bubbles=bub)
            if "night" in cid:
                out = _lowpass(out, 2400.0) * 0.7 + _synth_crickets(rng, n, density=0.6) * 0.5
        elif "crickets" in cid:
            wind = _stereoize(_bandpass(_pink_noise(rng, n), 120.0, 600.0), _bandpass(_pink_noise(rng, n), 120.0, 600.0)) * 0.25
            dens = 0.5 if ("distant" in cid or "early" in cid) else 1.0
            out = wind + _synth_crickets(rng, n, density=dens)
        elif "summer_waves" in cid:
            swell = 0.25 + 0.75 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.16 * t)) ** 2
            l = _bandpass(_pink_noise(rng, n), 100.0, 1800.0) * swell
            r = _bandpass(_pink_noise(rng, n), 100.0, 1800.0) * swell
            out = np.column_stack([l, r]).astype(np.float32) * 0.75
        elif "wood_interior" in cid or "hive_warm" in cid:
            l = _lowpass(_pink_noise(rng, n), 420.0) * 0.45
            r = _lowpass(_pink_noise(rng, n), 420.0) * 0.45
            hum = _synth_wing_buzz(rng, n, base_hz=135.0, sweep_hz=8.0) * 0.22
            out = np.column_stack([l, r]).astype(np.float32) + hum
        elif "birds" in cid or "dawn" in cid or "lively" in cid:
            breeze = np.column_stack([_bandpass(_pink_noise(rng, n), 140.0, 950.0), _bandpass(_pink_noise(rng, n), 140.0, 950.0)]) * 0.35
            out = breeze + _synth_birds(rng, n, count=8)
        elif "autumn" in cid:
            breeze = np.column_stack([_bandpass(_pink_noise(rng, n), 180.0, 1200.0), _bandpass(_pink_noise(rng, n), 180.0, 1200.0)]) * 0.35
            out = breeze + _synth_rustle_or_crunch(rng, n, 900.0, 5200.0, bursts=18) * 0.5
        elif "winter" in cid:
            mod = 0.55 + 0.45 * np.sin(2 * np.pi * 0.14 * t)
            l = _bandpass(_pink_noise(rng, n), 240.0, 1450.0) * mod
            r = _bandpass(_pink_noise(rng, n), 240.0, 1450.0) * mod
            out = np.column_stack([l, r]).astype(np.float32) * 0.65
        else:
            # Gentle meadow/garden/sunset/night breeze
            hi = 1400.0 if ("high" in cid or "poppy" in cid) else 850.0
            mod = 0.65 + 0.35 * np.sin(2 * np.pi * 0.18 * t)
            l = _bandpass(_pink_noise(rng, n), 120.0, hi) * mod
            r = _bandpass(_pink_noise(rng, n), 120.0, hi) * mod
            out = np.column_stack([l, r]).astype(np.float32) * 0.60
            if "garden" in cid or "meadow" in cid:
                out += _synth_birds(rng, n, count=3) * 0.45
    else:
        # Event SFX (1.0 - 3.2 s)
        if "wing" in cid or "buzz" in cid or "hive_welcome" in cid or "firefly" in cid:
            dur_s = 1.8 if "cruise" in cid or "hover" in cid else 1.2
            n = int(dur_s * SAMPLE_RATE)
            hz = 250.0 if "firefly" in cid else (165.0 if "butterfly" in cid else (225.0 if "brake" in cid or "flare" in cid else 195.0))
            out = _synth_wing_buzz(rng, n, base_hz=hz, sweep_hz=32.0 if "flare" in cid else 16.0)
            if "butterfly" in cid:
                out = _lowpass(out, 900.0) * 0.85
        elif "chime" in cid or "celesta" in cid or "harp" in cid or "sparkle" in cid or "pizzicato" in cid or "tinkle" in cid:
            dur_s = 2.6 if ("finale" in cid or "arpeggio" in cid or "gliss" in cid) else 1.8
            n = int(dur_s * SAMPLE_RATE)
            if "pizzicato" in cid:
                freqs = [392.0, 493.88, 587.33, 783.99]
                out = _synth_chimes_or_harp(rng, n, freqs, decay=6.5, bright=0.18)
            elif "harp" in cid:
                freqs = [261.63, 329.63, 392.0, 493.88, 587.33, 659.25, 783.99]
                out = _synth_chimes_or_harp(rng, n, freqs, decay=2.2, bright=0.22)
            elif "snow" in cid:
                freqs = [1567.98, 2093.0, 2637.02, 3135.96]
                out = _synth_chimes_or_harp(rng, n, freqs, decay=4.0, bright=0.45)
            else:
                freqs = [587.33, 739.99, 880.0, 1174.66, 1479.98]
                out = _synth_chimes_or_harp(rng, n, freqs, decay=2.8, bright=0.40)
        elif "droplets" in cid:
            dur_s = 2.0
            n = int(dur_s * SAMPLE_RATE)
            out = _synth_water(rng, n, 400.0, 2200.0, bubbles=18, flow_gain=0.10)
        elif "water" in cid or "teapot_pour" in cid:
            dur_s = 2.0
            n = int(dur_s * SAMPLE_RATE)
            out = _synth_water(rng, n, 350.0, 3200.0, bubbles=24) * 0.65
        elif "clink" in cid or "uncork" in cid or "dip" in cid:
            dur_s = 1.0
            n = int(dur_s * SAMPLE_RATE)
            t = np.arange(n, dtype=np.float64) / SAMPLE_RATE
            if "uncork" in cid:
                # Soft pop + resonant wood-glass thump
                f_pop = 260.0 + 380.0 * np.exp(-t * 40.0)
                env = np.exp(-t * 28.0) * (1.0 - np.exp(-t * 300.0))
                sig = np.sin(2 * np.pi * np.cumsum(f_pop) / SAMPLE_RATE) * env * 0.7
            elif "dip" in cid:
                sig = _synth_water(rng, n, 300.0, 1800.0, bubbles=6)[:, 0] * 0.7
            else:
                # Porcelain / glass clink modal partials
                f_base = 2350.0 if "porcelain" in cid else 3100.0
                env = np.exp(-t * 14.0) * (1.0 - np.exp(-t * 600.0))
                sig = (np.sin(2 * np.pi * f_base * t) + 0.55 * np.sin(2 * np.pi * (f_base * 1.63) * t)) * env * 0.45
            out = _stereoize(sig.astype(np.float32), delay_samples=10)
        elif "door" in cid or "creak" in cid or "stem_creak" in cid or "buckle" in cid:
            dur_s = 1.4
            n = int(dur_s * SAMPLE_RATE)
            t = np.arange(n, dtype=np.float64) / SAMPLE_RATE
            if "buckle" in cid:
                env = np.exp(-t * 35.0)
                sig = (_bandpass(_pink_noise(rng, n), 1200.0, 4800.0) * env + np.sin(2 * np.pi * 1650.0 * t) * np.exp(-t * 50.0) * 0.4)
            else:
                # Gentle organic wood/stem creak: modulated pulse train
                rate = 18.0 + 10.0 * np.sin(2 * np.pi * 1.4 * t)
                pulse = np.sin(2 * np.pi * np.cumsum(rate) / SAMPLE_RATE)
                wood_res = _bandpass(np.tanh(3.0 * pulse).astype(np.float32), 260.0, 1100.0)
                env = np.sin(np.pi * t / dur_s) ** 0.8
                sig = wood_res * env * 0.65
            out = _stereoize(sig.astype(np.float32), delay_samples=14)
        elif "breath" in cid or "inhale" in cid or "sigh" in cid:
            dur_s = 1.6
            n = int(dur_s * SAMPLE_RATE)
            t = np.arange(n, dtype=np.float64) / SAMPLE_RATE
            air = _bandpass(_pink_noise(rng, n), 280.0, 1900.0)
            env = np.sin(np.pi * t / dur_s) ** 1.4
            out = _stereoize((air * env * 0.55).astype(np.float32), delay_samples=12)
        elif "birds" in cid or "songbird" in cid:
            dur_s = 2.2
            n = int(dur_s * SAMPLE_RATE)
            out = _synth_birds(rng, n, count=4)
        elif "laughter" in cid or "giggle" in cid:
            dur_s = 1.5
            n = int(dur_s * SAMPLE_RATE)
            out = _synth_birds(rng, n, count=3) * 0.35 + _synth_chimes_or_harp(rng, n, [523.25, 659.25, 783.99], decay=5.0, bright=0.15) * 0.45
        elif "bounce" in cid or "rebound" in cid or "sway" in cid or "flex" in cid:
            dur_s = 1.1
            n = int(dur_s * SAMPLE_RATE)
            t = np.arange(n, dtype=np.float64) / SAMPLE_RATE
            f_spring = 110.0 + 90.0 * np.exp(-t * 5.0)
            sig = np.sin(2 * np.pi * np.cumsum(f_spring) / SAMPLE_RATE) * np.exp(-t * 4.5) * 0.45
            rust = _synth_rustle_or_crunch(rng, n, 400.0, 2600.0, bursts=5)[:, 0] * 0.5
            out = _stereoize((sig + rust).astype(np.float32), delay_samples=16)
        else:
            # Map paper crinkle, petal rustle, lavender, pollen, cloth stretch, leaves
            dur_s = 1.5
            n = int(dur_s * SAMPLE_RATE)
            lo, hi = (1100.0, 6200.0) if ("map" in cid or "paper" in cid or "parchment" in cid or "crunch" in cid) else (550.0, 3400.0)
            out = _synth_rustle_or_crunch(rng, n, lo, hi, bursts=10)
            if "pollen" in cid:
                out += _synth_chimes_or_harp(rng, n, [880.0, 1174.66, 1567.98], decay=3.5, bright=0.35) * 0.45

    # Normalize SFX cleanly to -2.5 dBFS peak (safe headroom) + clean 20ms fade
    pk = float(np.max(np.abs(out)) + 1e-9)
    target_pk = 10.0 ** (-2.5 / 20.0)
    out = out * (target_pk / pk)
    fade_ms = 80.0 if is_amb else 20.0
    out = apply_fade(out, sr=SAMPLE_RATE, fade_in_ms=fade_ms, fade_out_ms=fade_ms)
    return out


def run_stage_sfx() -> dict[str, Any]:
    SFX_DIR.mkdir(parents=True, exist_ok=True)
    sb = json.loads(STORYBOARD_PATH.read_text(encoding="utf-8"))
    cues: set[str] = set()
    for sc in sb["scenes"]:
        a10 = sc.get("10_ambiances_sonores", {})
        for c in a10.get("ambience", []):
            cues.add(c)
        for c in a10.get("sfx", []):
            cues.add(c)

    manifest: dict[str, Any] = {}
    for cid in sorted(cues):
        out_wav = SFX_DIR / f"{cid}.wav"
        samples = synthesize_cue(cid)
        write_wav_pcm16_atomic(out_wav, samples, sr=SAMPLE_RATE)
        pk_db = float(20.0 * np.log10(np.max(np.abs(samples)) + 1e-9))
        rms_db = float(20.0 * np.log10(np.sqrt(np.mean(samples ** 2) + 1e-12)))
        manifest[cid] = {
            "wav": str(out_wav.relative_to(V13_DIR)).replace("\\", "/"),
            "duration_s": round(len(samples) / float(SAMPLE_RATE), 3),
            "sample_rate": SAMPLE_RATE,
            "channels": 2,
            "peak_dbfs": round(pk_db, 2),
            "mean_dbfs": round(rms_db, 2),
            "sha256": sha256_file(out_wav),
        }
    print(f"[SFX] Synthesized {len(manifest)} fresh 48 kHz stereo WAVs in {SFX_DIR}", flush=True)
    return manifest


# ---------------------------------------------------------------------------
# Stage D: Music Map & Final M2 Checkpoint
# ---------------------------------------------------------------------------

def _probe_audio(path: Path) -> dict[str, Any]:
    out = subprocess.check_output(
        ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        text=True,
    )
    d = json.loads(out)
    s = d["streams"][0]
    return {
        "duration_s": round(float(d["format"]["duration"]), 3),
        "sample_rate": int(s["sample_rate"]),
        "channels": int(s["channels"]),
        "codec": s["codec_name"],
        "sha256": sha256_file(path),
    }


def run_stage_music() -> dict[str, Any]:
    sb = json.loads(STORYBOARD_PATH.read_text(encoding="utf-8"))
    approved_meta = {}
    for key, p in APPROVED_MUSIC.items():
        if not p.exists():
            raise FileNotFoundError(f"Approved music missing: {p}")
        approved_meta[key] = {
            "path": str(p.relative_to(PROJECT_ROOT.parent)).replace("\\", "/"),
            **_probe_audio(p),
        }

    scene_cues = []
    t_cursor = 0.0
    for sc in sb["scenes"]:
        dur = float(sc["12_duree_estimee_s"])
        mc = sc["10_ambiances_sonores"]["music_cue"]
        rel_asset = mc["asset"].replace("\\", "/")
        sid = sc["scene_id"]
        # Scene-level musical dynamics aligned with narrative emotion
        if sid in ("S09", "S17", "S18", "S19"):
            base_db = -21.0 if sid == "S18" else -18.5
            duck_db = -26.0
        elif sid in ("S01", "S21", "S22", "S23"):
            base_db = -14.5 if sid == "S23" else -16.5
            duck_db = -23.0
        else:
            base_db = -16.0
            duck_db = -23.5

        scene_cues.append({
            "scene_id": sid,
            "cue_id": mc["id"],
            "asset": rel_asset,
            "role": mc["role"],
            "start_s": round(t_cursor, 3),
            "duration_s": dur,
            "end_s": round(t_cursor + dur, 3),
            "loopable": True,
            "base_gain_db": base_db,
            "ducked_under_voice_db": duck_db,
            "fade_in_s": 0.6 if sid in ("S01", "S02", "S21") else 0.3,
            "fade_out_s": 2.0 if sid in ("S18", "S23") else 0.4,
        })
        t_cursor += dur

    music_map = {
        "schema_version": "13.0",
        "policy": "read_only_approved_music_only",
        "total_duration_s": round(t_cursor, 3),
        "approved_assets": approved_meta,
        "mixing_rules": {
            "target_master_lufs": -16.0,
            "true_peak_max_dbtp": -1.0,
            "voice_ducking_attack_ms": 120,
            "voice_ducking_release_ms": 450,
            "zero_reuse_prior_voices_or_sfx": True,
        },
        "scene_music_cues": scene_cues,
    }
    cb.save_json_atomic(MUSIC_MAP_PATH, music_map)
    print(f"[Music] Wrote {MUSIC_MAP_PATH} ({len(scene_cues)} scene cues, total {t_cursor:.1f}s)", flush=True)
    return music_map


def finalize_checkpoint(sfx_manifest: dict[str, Any] | None = None, music_map: dict[str, Any] | None = None) -> None:
    ckpt = cb.load_json(CHECKPOINT_PATH, default={})
    if sfx_manifest is None and SFX_DIR.exists():
        sfx_manifest = {}
        for p in sorted(SFX_DIR.glob("*.wav")):
            arr, sr = read_wav_float(p)
            sfx_manifest[p.stem] = {
                "wav": str(p.relative_to(V13_DIR)).replace("\\", "/"),
                "duration_s": round(len(arr) / float(sr), 3),
                "sample_rate": sr,
                "channels": int(arr.shape[1]),
                "peak_dbfs": round(float(20.0 * np.log10(np.max(np.abs(arr)) + 1e-9)), 2),
                "sha256": sha256_file(p),
            }
    if music_map is None and MUSIC_MAP_PATH.exists():
        music_map = cb.load_json(MUSIC_MAP_PATH)

    lines_ckpt = ckpt.get("lines", {})
    passed = sum(1 for v in lines_ckpt.values() if v.get("status") == "PASS")
    failed = sum(1 for v in lines_ckpt.values() if v.get("status") != "PASS")
    ckpt["milestone"] = "M2"
    ckpt["title"] = "Voix Françaises Métropolitaines, Bruitages & Cartographie Musicale"
    ckpt["updated_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    ckpt["dialogue_summary"] = {
        "total_lines": len(lines_ckpt),
        "passed": passed,
        "failed": failed,
    }
    if sfx_manifest is not None:
        ckpt["sfx_count"] = len(sfx_manifest)
        ckpt["sfx"] = sfx_manifest
    if music_map is not None:
        ckpt["music_cue_count"] = len(music_map.get("scene_music_cues", []))
    ckpt["deliverables"] = {
        "build_script": str(Path(__file__).relative_to(V13_DIR)).replace("\\", "/"),
        "voice_casting": str(CASTING_PATH.relative_to(V13_DIR)).replace("\\", "/") if CASTING_PATH.exists() else None,
        "voice_manifest": str(MANIFEST_PATH.relative_to(V13_DIR)).replace("\\", "/") if MANIFEST_PATH.exists() else None,
        "music_map": str(MUSIC_MAP_PATH.relative_to(V13_DIR)).replace("\\", "/") if MUSIC_MAP_PATH.exists() else None,
    }
    ckpt["status"] = "validated" if (passed == 67 and failed == 0 and (ckpt.get("sfx_count", 0) >= 94) and CASTING_PATH.exists() and MANIFEST_PATH.exists() and MUSIC_MAP_PATH.exists()) else "in_progress"
    cb.save_json_atomic(CHECKPOINT_PATH, ckpt)
    print(f"[Checkpoint] Updated {CHECKPOINT_PATH}: status={ckpt['status']} (lines={passed}/67, sfx={ckpt.get('sfx_count', 0)})", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build V13 Milestone M2 audio deliverables.")
    parser.add_argument("--stage", choices=["benchmark", "dialogues", "sfx", "music", "all"], required=True)
    parser.add_argument("--skip-chatterbox", action="store_true")
    parser.add_argument("--max-attempts", type=int, default=4)
    parser.add_argument("--lines", type=str, default="", help="Comma-separated line_ids to force regenerate")
    args = parser.parse_args()

    only_lines = {s.strip() for s in args.lines.split(",") if s.strip()} if args.lines else None
    sfx_m = None
    mus_m = None
    if args.stage in ("sfx", "all"):
        sfx_m = run_stage_sfx()
    if args.stage in ("music", "all"):
        mus_m = run_stage_music()
    if args.stage in ("benchmark",):
        run_stage_benchmark(skip_chatterbox=args.skip_chatterbox)
    if args.stage in ("dialogues", "all"):
        run_stage_dialogues(max_attempts=args.max_attempts, only_lines=only_lines)
    finalize_checkpoint(sfx_manifest=sfx_m, music_map=mus_m)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
