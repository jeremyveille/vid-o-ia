"""
generate_voices_v6.py — M5 Phase 1 Local TTS Voice Synthesis (V6) for L'Abeille Voyageuse.

Synthesizes all missing / new / updated French BD dialogue lines in
`DECOUPAGE_20_SCENES_FINAL.json` locally via ComfyUI `TTS-Audio-Suite`
(`Qwen3TTSEngineNode` — `Voice Design - 1.7B VoiceDesign`, `language="French"`),
while preserving and 48 kHz-normalizing validated lines from
`tts-audio-suite-studio/outputs_abeille_voyageuse/*.wav` and
`pilote_coquelicots_v4/audio/`.

Features:
  - `--only` subset filter (by `v6_tts_id` or `scene_id`, comma-separated)
  - `--force` to regenerate existing checkpointed entries
  - `--dry-run` to inspect voice plan without hitting ComfyUI
  - Atomic JSON checkpointing (`production/checkpoints/v6_voices.json`)
  - Per-job timeout + 1 retry on transient ComfyUI error
  - Explicit `.flac -> 48 kHz 16-bit PCM mono WAV` export + gentle voice presence
    normalization (`-17.0 dB` speech mean, peak <= -1.5 dB, zero clipping)
  - `ffprobe` + `ffmpeg volumedetect` validation + `audio_v6/voice_manifest.json`

Exclusively uses `.venv` packages + stdlib + `ffmpeg`/`ffprobe` + local ComfyUI HTTP.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
import uuid
import wave
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]  # abeille-voyageuse/
REPO = ROOT.parent

DECOUPAGE_PATH = ROOT / "production" / "scenario" / "DECOUPAGE_20_SCENES_FINAL.json"
AUDIO_V6_DIR = ROOT / "production" / "audio_v6"
VOICES_DIR = AUDIO_V6_DIR / "voices"
RAW_FLAC_DIR = AUDIO_V6_DIR / "_raw_flac"
VOICE_MANIFEST_PATH = AUDIO_V6_DIR / "voice_manifest.json"
CKPT_PATH = ROOT / "production" / "checkpoints" / "v6_voices.json"

STUDIO_WAV_DIR = REPO / "tts-audio-suite-studio" / "outputs_abeille_voyageuse"
PILOT_V4_AUDIO_DIR = ROOT / "production" / "scenes" / "pilote_coquelicots_v4" / "audio"

COMFY_URL = "http://127.0.0.1:8188"
SR_48K = 48000

# Consistent English voice_instruction profiles matching TTS_Abeille_Voyageuse_Workflow.json
SPEAKER_PROFILES: dict[str, dict[str, Any]] = {
    "Lili": {
        "base_seed": 5101,
        "instruction": (
            "Cute cheerful young French girl voice, female child age 8, "
            "pure native Parisian French accent with completely natural French pronunciation, "
            "bright sweet lively cartoon heroine tone, warm encouraging joyful energy."
        ),
        "emotion_overrides": {
            "tts_s04_lili_curiosite": (
                "Cute curious young French girl voice, female child age 8, pure native Parisian French accent, "
                "bright animated cartoon heroine tone, gentle wonder and playful curiosity."
            ),
            "tts_s07_lili_rire": (
                "Cute cheerful young French girl voice, female child age 8, pure native Parisian French accent, "
                "bright bursting joyful laughter and amused lively cartoon heroine energy."
            ),
            "tts_s09_lili_roses": (
                "Cute cheerful young French girl voice, female child age 8, pure native Parisian French accent, "
                "delighted enchanted warm cartoon heroine tone, smelling sweet flowers with joy."
            ),
            "tts_s16_lili_miel": (
                "Cute gentle young French girl voice, female child age 8, pure native Parisian French accent, "
                "soft blissful warm relaxed evening tone savoring sweet honey at sunset."
            ),
            "tts_s17_lili_1": (
                "Cute tender young French girl voice, female child age 8, pure native Parisian French accent, "
                "warm affectionate sincere cartoon heroine tone full of gentle emotion."
            ),
            "tts_s18_lili_monde": (
                "Cute dreamy young French girl voice, female child age 8, pure native Parisian French accent, "
                "soft contemplative starry-night wonder, calm gentle poetic pacing."
            ),
            "tts_s19_lili_bzzz": (
                "Cute playful young French girl voice, female child age 8, pure native Parisian French accent, "
                "soft gentle happy bee humming sound at twilight."
            ),
        },
    },
    "Narratrice": {
        "base_seed": 5104,
        "instruction": (
            "Warm adult French woman storyteller voice, female age 34, "
            "pure native Parisian French accent with completely natural French pronunciation, "
            "soft poetic cinema narrator, gentle welcoming feminine voice with subtle fairy-tale wonder and clear articulation."
        ),
        "emotion_overrides": {
            "tts_s17_narratrice_1": (
                "Warm adult French woman storyteller voice, female age 34, pure native Parisian French accent, "
                "tender emotional poetic cinema narrator, gentle heartfelt pacing."
            ),
            "tts_s18_narratrice_1": (
                "Warm adult French woman storyteller voice, female age 34, pure native Parisian French accent, "
                "soft dreamy starry-night fairytale narrator, calm soothing articulation."
            ),
            "tts_s20_narratrice_2": (
                "Warm adult French woman storyteller voice, female age 34, pure native Parisian French accent, "
                "uplifting affectionate fairytale cinema narrator, warm inspiring closing message."
            ),
        },
    },
    "Vieux Tournesol": {
        "base_seed": 5103,
        "instruction": (
            "Warm elderly French grandfather voice, male age 75, deep gentle baritone, "
            "pure native Parisian French accent with crisp natural French pronunciation and zero foreign accent, "
            "wise affectionate storyteller, slow calm pacing with gentle pauses."
        ),
        "emotion_overrides": {},
    },
    "Tulipe 1": {
        "base_seed": 5201,
        "instruction": (
            "Playful cheerful young French woman voice, female age 20, "
            "pure native Parisian French accent, bright smiling fairytale flower storyteller tone, lively comedic pacing."
        ),
        "emotion_overrides": {},
    },
    "Tulipe 2": {
        "base_seed": 5202,
        "instruction": (
            "Bubbly mischievous young French girl voice, female age 15, "
            "pure native Parisian French accent, light sparkling cheerful tone with a playful giggle."
        ),
        "emotion_overrides": {},
    },
    "Marguerite 1": {
        "base_seed": 5301,
        "instruction": (
            "Soft shy sweet young French girl voice, female age 12, "
            "pure native Parisian French accent, gentle timid blushing fairytale flower tone, tender warm gratitude."
        ),
        "emotion_overrides": {},
    },
    "Marguerite": {
        "base_seed": 5302,
        "instruction": (
            "Soft tired young French girl voice, female age 12, "
            "pure native Parisian French accent, weak gentle exhausted tone needing rest, slow breathy pacing."
        ),
        "emotion_overrides": {},
    },
    "Fleur rose": {
        "base_seed": 5401,
        "instruction": (
            "Gentle delicate young French woman voice, female age 22, "
            "pure native Parisian French accent, soft poetic fairytale flower tone."
        ),
        "emotion_overrides": {
            "tts_s13_fleur_fatiguee": (
                "Gentle delicate young French woman voice, female age 22, pure native Parisian French accent, "
                "soft weary tired low-energy tone, slow fragile pacing."
            ),
            "tts_s13_fleur_merci": (
                "Gentle bright young French woman voice, female age 22, pure native Parisian French accent, "
                "warm refreshed grateful joyful tone full of renewed energy."
            ),
        },
    },
    "Papillon violet": {
        "base_seed": 5501,
        "instruction": (
            "Gentle young French boy voice, male child age 10, "
            "pure native Parisian French accent, soft expressive fairytale character tone."
        ),
        "emotion_overrides": {
            "tts_s15_papillon_perdu": (
                "Gentle anxious young French boy voice, male child age 10, pure native Parisian French accent, "
                "worried slightly teary lost childlike tone seeking help."
            ),
            "tts_s15_papillon_merci": (
                "Cheerful relieved young French boy voice, male child age 10, pure native Parisian French accent, "
                "happy grateful warm enthusiastic tone after reunion."
            ),
        },
    },
}

# Exact mapping for validated pre-existing studio / pilot audio files (text-verified!)
VALIDATED_REUSE_MAP: dict[str, dict[str, Any]] = {
    "tts_s01_narratrice_1": {
        "source": STUDIO_WAV_DIR / "04_narratrice_conte_prairie_qwen3_vd.wav",
        "spoken_text": "Au milieu d'une immense prairie couverte de fleurs sauvages vivait une petite abeille nommée Lili.",
        "engine": "Qwen3-TTS-1.7B-VD (validated)",
    },
    "pilot_oh_gasp": {
        "source": PILOT_V4_AUDIO_DIR / "lili_oh_gasp_qwen3_48k.wav",
        "spoken_text": "Oh… !",
        "engine": "Qwen3-TTS-1.7B-VD (pilote_v6_handoff)",
        "handoff_baked": True,
    },
    "pilot_lili_poppies": {
        "source": STUDIO_WAV_DIR / "02_lili_coquelicots_emerveillement_qwen3_vd.wav",
        "spoken_text": "Oh ! Vous êtes encore plus beaux que dans mes rêves !",
        "engine": "Qwen3-TTS-1.7B-VD (pilote_v6_handoff)",
        "handoff_baked": True,
    },
    "pilot_fleurs_bienvenue": {
        "source": PILOT_V4_AUDIO_DIR / "fleurs_bienvenue_48k.wav",
        "spoken_text": "Bienvenue dans notre champ doré, petite abeille !",
        "engine": "ChatterBox-23L-v3 (pilote_v6_handoff)",
        "handoff_baked": True,
    },
    "tts_s10_tournesol_2": {
        "source": STUDIO_WAV_DIR / "03_vieux_tournesol_sagesse_qwen3_vd.wav",
        "spoken_text": "Le soleil donne la vie, la chaleur et la lumière... Regarde bien chaque matin, petite Lili, et tu comprendras ses petits miracles.",
        "engine": "Qwen3-TTS-1.7B-VD (validated)",
    },
    "tts_s13_lili_aide": {
        "source": STUDIO_WAV_DIR / "01_lili_pollen_magique_qwen3_vd.wav",
        "spoken_text": "Ne t'inquiète pas, je vais t'aider ! Un peu de pollen magique, et hop !",
        "engine": "Qwen3-TTS-1.7B-VD (validated)",
    },
    "tts_s14_fleurs_merci": {
        "source": STUDIO_WAV_DIR / "05_fleurs_merci_chatterbox23l_v3.wav",
        "spoken_text": "Merci Lili, petite abeille au grand cœur !",
        "engine": "ChatterBox-23L-v3 (validated)",
    },
}


# ---------------------------------------------------------------------------
# Helpers: Atomic I/O, Audio Validation & Normalization
# ---------------------------------------------------------------------------

def atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def load_checkpoint() -> dict[str, Any]:
    if CKPT_PATH.exists():
        return json.loads(CKPT_PATH.read_text(encoding="utf-8"))
    return {"version": "6.0", "entries": {}}


def save_checkpoint(ckpt: dict[str, Any]) -> None:
    atomic_write_json(CKPT_PATH, ckpt)


def ffprobe_audio(wav_path: Path) -> dict[str, Any]:
    raw = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-print_format", "json",
            "-show_format", "-show_streams", str(wav_path),
        ],
        text=True,
    )
    data = json.loads(raw)
    a = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), {})
    fmt = data.get("format", {})
    return {
        "codec_name": a.get("codec_name"),
        "sample_rate": int(a["sample_rate"]) if str(a.get("sample_rate", "")).isdigit() else 0,
        "channels": int(a.get("channels", 0) or 0),
        "duration_s": round(float(a.get("duration", fmt.get("duration", 0.0)) or 0.0), 4),
    }


def ffmpeg_volumedetect(wav_path: Path) -> dict[str, float | None]:
    res = subprocess.run(
        ["ffmpeg", "-i", str(wav_path), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    m_mean = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", res.stderr)
    m_max = re.search(r"max_volume:\s*([-\d.]+)\s*dB", res.stderr)
    return {
        "mean_volume_db": float(m_mean.group(1)) if m_mean else None,
        "max_volume_db": float(m_max.group(1)) if m_max else None,
    }


def convert_and_normalize_to_48k_wav(
    src_path: Path,
    dst_wav: Path,
    target_mean_db: float = -17.0,
    max_peak_db: float = -1.5,
    trim_silence: bool = True,
) -> dict[str, Any]:
    """
    Convert input `.flac`/`.wav` to 48 kHz 16-bit PCM mono WAV cleanly:
      - optional gentle leading/trailing silence trim (< -48 dB with 70 ms safety pad)
      - RMS speech-presence gain adjustment into `-18..-16 dB` without clipping
      - soft limiter safety (`max_peak <= -1.5 dB`)
      - atomic `.tmp.wav` -> `ffprobe`/`volumedetect` verify -> `os.replace`
    """
    dst_wav.parent.mkdir(parents=True, exist_ok=True)
    tmp_raw = dst_wav.with_suffix(".raw.tmp.wav")
    tmp_out = dst_wav.with_suffix(".tmp.wav")

    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(src_path),
                "-ar", str(SR_48K), "-ac", "1", "-c:a", "pcm_s16le",
                str(tmp_raw),
            ],
            check=True,
        )

        with wave.open(str(tmp_raw), "rb") as wf:
            raw = wf.readframes(wf.getnframes())
            pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0

        if trim_silence and pcm.size > int(0.2 * SR_48K):
            abs_p = np.abs(pcm)
            win = max(1, int(0.025 * SR_48K))
            env = np.convolve(abs_p, np.ones(win, dtype=np.float32) / float(win), mode="same")
            active = np.where(env > 0.004)[0]
            if active.size > int(0.08 * SR_48K):
                pad = int(0.07 * SR_48K)
                i0 = max(0, int(active[0]) - pad)
                i1 = min(pcm.size, int(active[-1]) + pad)
                pcm = pcm[i0:i1]

        fade_n = min(pcm.size // 4, int(0.008 * SR_48K))
        if fade_n > 1:
            pcm[:fade_n] *= np.linspace(0.0, 1.0, fade_n, dtype=np.float32)
            pcm[-fade_n:] *= np.linspace(1.0, 0.0, fade_n, dtype=np.float32)

        rms = float(np.sqrt(np.mean(pcm * pcm))) if pcm.size else 0.0
        if rms > 1e-5:
            cur_db = 20.0 * np.log10(rms)
            gain_db = max(-10.0, min(14.0, target_mean_db - cur_db))
            pcm = pcm * float(10.0 ** (gain_db / 20.0))

        lim = float(10.0 ** (max_peak_db / 20.0))
        pk = float(np.max(np.abs(pcm))) if pcm.size else 0.0
        if pk > lim:
            pcm = pcm * (lim / pk)

        pcm16 = np.clip(pcm * 32767.0, -32767.0, 32767.0).astype(np.int16)
        with wave.open(str(tmp_out), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(SR_48K)
            wf.writeframes(pcm16.tobytes())

        probe = ffprobe_audio(tmp_out)
        vol = ffmpeg_volumedetect(tmp_out)
        if probe["sample_rate"] != SR_48K or probe["channels"] != 1 or probe["duration_s"] <= 0.15:
            raise RuntimeError(f"Invalid converted WAV {dst_wav.name}: {probe}")
        if vol["max_volume_db"] is not None and vol["max_volume_db"] > -0.5:
            raise RuntimeError(f"Clipping detected on {dst_wav.name}: {vol}")

        os.replace(tmp_out, dst_wav)
        return {"probe": probe, "volumedetect": vol}
    finally:
        for t in (tmp_raw, tmp_out):
            if t.exists():
                t.unlink()


# ---------------------------------------------------------------------------
# ComfyUI HTTP API Client (Local Qwen3-TTS 1.7B VoiceDesign)
# ---------------------------------------------------------------------------

# Bypass any sandbox HTTP_PROXY env var for local loopback 127.0.0.1:8188
_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def comfy_get_json(endpoint: str, timeout: float = 10.0) -> dict[str, Any]:
    req = urllib.request.Request(f"{COMFY_URL}{endpoint}")
    with _NO_PROXY_OPENER.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def comfy_post_json(endpoint: str, payload: dict[str, Any], timeout: float = 20.0) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{COMFY_URL}{endpoint}",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with _NO_PROXY_OPENER.open(req, timeout=timeout) as resp:
        txt = resp.read().decode("utf-8")
        return json.loads(txt) if txt.strip() else {}


def wait_for_comfy_ready(max_wait_s: float = 90.0) -> dict[str, Any]:
    deadline = time.time() + max_wait_s
    last_err = ""
    while time.time() < deadline:
        try:
            stats = comfy_get_json("/system_stats", timeout=4.0)
            return stats
        except Exception as exc:
            last_err = str(exc)
            time.sleep(2.0)
    raise RuntimeError(f"ComfyUI at {COMFY_URL} did not respond HTTP 200 within {max_wait_s}s: {last_err}")


def build_qwen3_tts_workflow(text: str, voice_instruction: str, seed: int, prefix: str) -> dict[str, Any]:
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
                "temperature": 0.78,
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
                "reference_text": text,
                "seed": int(seed),
                "voice_instruction": voice_instruction,
            },
        },
        "3": {
            "class_type": "SaveAudioAdvanced",
            "inputs": {
                "audio": ["2", 1],
                "filename_prefix": prefix,
                "format": "flac",
            },
        },
    }


def submit_and_fetch_flac(workflow: dict[str, Any], out_flac: Path, timeout_s: float = 180.0) -> Path:
    client_id = uuid.uuid4().hex
    resp = comfy_post_json("/prompt", {"prompt": workflow, "client_id": client_id}, timeout=20.0)
    prompt_id = resp.get("prompt_id")
    if not prompt_id:
        raise RuntimeError(f"ComfyUI /prompt did not return prompt_id: {resp}")

    deadline = time.time() + timeout_s
    while time.time() < deadline:
        hist = comfy_get_json(f"/history/{prompt_id}", timeout=10.0)
        if prompt_id in hist:
            item = hist[prompt_id]
            status = item.get("status", {})
            if status.get("status_str") == "error":
                raise RuntimeError(f"ComfyUI job {prompt_id} failed: {status.get('messages')}")
            outputs = item.get("outputs", {})
            for node_out in outputs.values():
                audio_list = node_out.get("audio") or node_out.get("audios") or []
                if audio_list:
                    meta = audio_list[0]
                    q = urllib.parse.urlencode({
                        "filename": meta["filename"],
                        "subfolder": meta.get("subfolder", ""),
                        "type": meta.get("type", "output"),
                    })
                    out_flac.parent.mkdir(parents=True, exist_ok=True)
                    tmp_flac = out_flac.with_suffix(".tmp.flac")
                    with _NO_PROXY_OPENER.open(f"{COMFY_URL}/view?{q}", timeout=30.0) as r:
                        tmp_flac.write_bytes(r.read())
                    os.replace(tmp_flac, out_flac)
                    return out_flac
            raise RuntimeError(f"ComfyUI job {prompt_id} completed without audio output: {outputs}")
        time.sleep(1.0)
    raise TimeoutError(f"ComfyUI job {prompt_id} timed out after {timeout_s}s")


# ---------------------------------------------------------------------------
# Dialogue Job Collection & Runner
# ---------------------------------------------------------------------------

def get_voice_instruction(speaker: str, tts_id: str) -> tuple[str, int]:
    prof = SPEAKER_PROFILES.get(speaker)
    if prof is None:
        for k, v in SPEAKER_PROFILES.items():
            if speaker.lower().startswith(k.lower()):
                prof = v
                break
    if prof is None:
        prof = SPEAKER_PROFILES["Narratrice"]
    inst = prof["emotion_overrides"].get(tts_id, prof["instruction"])
    seed = int(prof["base_seed"]) + (sum(ord(c) for c in tts_id) % 47)
    return inst, seed


def collect_dialogue_tasks() -> list[dict[str, Any]]:
    dec = json.loads(DECOUPAGE_PATH.read_text(encoding="utf-8"))
    tasks: list[dict[str, Any]] = []
    for sc in dec["scenes"]:
        sid = sc["scene_id"]
        for idx, line in enumerate(sc.get("dialogue_lines", [])):
            tid = line["v6_tts_id"]
            tasks.append({
                "scene_id": sid,
                "scene_number": sc["scene_number"],
                "line_index": idx,
                "v6_tts_id": tid,
                "speaker": line["speaker"],
                "text": line["text"],
                "orig_asset": line.get("asset"),
                "orig_status": line.get("status"),
            })
    return tasks


def main() -> int:
    parser = argparse.ArgumentParser(description="M5 Local TTS Voice Synthesis (V6)")
    parser.add_argument("--only", type=str, default="", help="Comma-separated scene_ids or v6_tts_ids to process")
    parser.add_argument("--force", action="store_true", help="Regenerate even if already in checkpoint")
    parser.add_argument("--dry-run", action="store_true", help="Print plan and exit without ComfyUI calls")
    parser.add_argument("--timeout", type=float, default=180.0, help="Per-job ComfyUI timeout in seconds")
    args = parser.parse_args()

    only_set = {x.strip() for x in args.only.split(",") if x.strip()}
    tasks = collect_dialogue_tasks()
    if only_set:
        tasks = [t for t in tasks if t["scene_id"] in only_set or t["v6_tts_id"] in only_set]

    print(f"=== M5 PHASE 1: LOCAL TTS VOICES V6 ({len(tasks)} dialogue lines) ===", flush=True)

    if args.dry_run:
        for t in tasks:
            mode = "REUSE_VALIDATED" if t["v6_tts_id"] in VALIDATED_REUSE_MAP else "GENERATE_QWEN3"
            print(f"  [{mode}] {t['scene_id']} | {t['v6_tts_id']} ({t['speaker']}): {t['text']}", flush=True)
        return 0

    VOICES_DIR.mkdir(parents=True, exist_ok=True)
    RAW_FLAC_DIR.mkdir(parents=True, exist_ok=True)
    ckpt = load_checkpoint()
    entries: dict[str, Any] = ckpt.setdefault("entries", {})

    needs_comfy = any(
        (t["v6_tts_id"] not in VALIDATED_REUSE_MAP)
        and (
            args.force
            or t["v6_tts_id"] not in entries
            or not (VOICES_DIR / f"{t['v6_tts_id']}.wav").exists()
        )
        for t in tasks
    )

    if needs_comfy:
        stats = wait_for_comfy_ready(max_wait_s=60.0)
        dev = (stats.get("devices") or [{}])[0]
        print(f"  ComfyUI ready | device={dev.get('name')} | vram_free={dev.get('vram_free', 0) / 1e9:.2f} GB", flush=True)
        try:
            comfy_post_json("/free", {"unload_models": True, "free_memory": True})
        except Exception:
            pass

    for idx, t in enumerate(tasks, 1):
        tid = t["v6_tts_id"]
        speaker = t["speaker"]
        text = t["text"]

        if tid in VALIDATED_REUSE_MAP and VALIDATED_REUSE_MAP[tid].get("handoff_baked"):
            src = VALIDATED_REUSE_MAP[tid]["source"]
            probe = ffprobe_audio(src)
            vol = ffmpeg_volumedetect(src)
            entries[tid] = {
                **t,
                "mode": "handoff_baked",
                "wav_path": str(src),
                "spoken_text": VALIDATED_REUSE_MAP[tid]["spoken_text"],
                "engine": VALIDATED_REUSE_MAP[tid]["engine"],
                "duration_s": probe["duration_s"],
                "probe": probe,
                "volumedetect": vol,
            }
            save_checkpoint(ckpt)
            print(f"  [{idx}/{len(tasks)}] [HANDOFF] {tid} -> {src.name} ({probe['duration_s']:.2f}s)", flush=True)
            continue

        out_wav = VOICES_DIR / f"{tid}.wav"

        if not args.force and tid in entries and out_wav.exists():
            info = entries[tid]
            if info.get("duration_s", 0) > 0.15:
                print(f"  [{idx}/{len(tasks)}] [SKIP-CKPT] {tid} ({info['duration_s']:.2f}s)", flush=True)
                continue

        if tid in VALIDATED_REUSE_MAP:
            rmeta = VALIDATED_REUSE_MAP[tid]
            src = rmeta["source"]
            res = convert_and_normalize_to_48k_wav(src, out_wav, target_mean_db=-17.0, max_peak_db=-1.5, trim_silence=True)
            entries[tid] = {
                **t,
                "mode": "reused_validated",
                "source_path": str(src),
                "wav_path": str(out_wav),
                "spoken_text": rmeta["spoken_text"],
                "engine": rmeta["engine"],
                "duration_s": res["probe"]["duration_s"],
                "probe": res["probe"],
                "volumedetect": res["volumedetect"],
            }
            save_checkpoint(ckpt)
            print(
                f"  [{idx}/{len(tasks)}] [REUSE] {tid} -> {out_wav.name} "
                f"({res['probe']['duration_s']:.2f}s, mean={res['volumedetect']['mean_volume_db']}dB)",
                flush=True,
            )
            continue

        inst, seed = get_voice_instruction(speaker, tid)
        synth_text = "Bzzz... bzzz..." if tid == "tts_s19_lili_bzzz" else text
        flac_out = RAW_FLAC_DIR / f"{tid}.flac"
        last_err: Exception | None = None
        for attempt in (1, 2):
            try:
                wf = build_qwen3_tts_workflow(
                    text=synth_text,
                    voice_instruction=inst,
                    seed=seed + (attempt - 1) * 100,
                    prefix=f"tts_v6/{tid}",
                )
                submit_and_fetch_flac(wf, flac_out, timeout_s=args.timeout)
                res = convert_and_normalize_to_48k_wav(
                    flac_out, out_wav, target_mean_db=-17.0, max_peak_db=-1.5, trim_silence=True
                )
                entries[tid] = {
                    **t,
                    "mode": "generated_qwen3_vd",
                    "flac_path": str(flac_out),
                    "wav_path": str(out_wav),
                    "spoken_text": synth_text,
                    "voice_instruction": inst,
                    "seed": seed + (attempt - 1) * 100,
                    "engine": "Qwen3-TTS-1.7B-VoiceDesign",
                    "duration_s": res["probe"]["duration_s"],
                    "probe": res["probe"],
                    "volumedetect": res["volumedetect"],
                }
                save_checkpoint(ckpt)
                print(
                    f"  [{idx}/{len(tasks)}] [GEN] {tid} ({speaker}) -> {out_wav.name} "
                    f"({res['probe']['duration_s']:.2f}s, mean={res['volumedetect']['mean_volume_db']}dB, "
                    f"max={res['volumedetect']['max_volume_db']}dB)",
                    flush=True,
                )
                last_err = None
                break
            except Exception as exc:
                last_err = exc
                print(f"  [RETRY {attempt}/2] {tid} error: {exc}", flush=True)
                time.sleep(2.5)
        if last_err is not None:
            raise RuntimeError(f"Failed generating TTS line {tid} after 2 attempts: {last_err}") from last_err

    manifest = {
        "version": "6.0",
        "sample_rate": SR_48K,
        "channels": 1,
        "pcm_format": "pcm_s16le",
        "total_lines": len(entries),
        "lines": entries,
    }
    atomic_write_json(VOICE_MANIFEST_PATH, manifest)
    print(f"=== VOICE MANIFEST SAVED: {VOICE_MANIFEST_PATH} ({len(entries)} lines) ===", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
