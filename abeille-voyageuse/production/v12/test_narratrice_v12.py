"""
test_narratrice_v12.py — Generate the 3 mandatory Parisian French narrator audition clips
(Douceur, Émerveillement, Émotion) via ComfyUI TTS-Audio-Suite (Qwen3-TTS 1.7B VoiceDesign),
using the exact Section 10 VoiceDesign prompt and language="French", and assemble
`Test_Narratrice_Accent_Parisien_V12.wav` (48 kHz stereo PCM, -16 LUFS).
"""
from __future__ import annotations

import json
import subprocess
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT_DIR = HERE / "audio"
COMFY_URL = "http://127.0.0.1:8188"

VOICE_INSTRUCT = (
    "A native French female professional storyteller from Paris, France, speaking contemporary "
    "metropolitan Parisian French with an authentic, natural and subtle Parisian accent. Warm, gentle, "
    "mature, reassuring and emotionally expressive voice, suitable for a beautifully animated children's "
    "fairy tale. Clear natural French pronunciation, accurate nasal vowels, appropriate French liaisons, "
    "expressive sentence melody, soft breathing, natural pauses and delicate emotional variations. "
    "The performance should sound human, intimate, poetic and cinematic. Never robotic, monotonous, "
    "theatrical to excess, caricatural or foreign-accented. Maintain the same recognizable vocal identity "
    "throughout the entire film."
)

TRIALS = [
    (
        "essai_1_douceur",
        "Lili l’abeille, que fait-elle ? Dans les prés, elle déploie ses ailes. "
        "Tandis que les ruches bourdonnent au matin, elle rêve de fleurs et de nouveaux chemins.",
        5201,
    ),
    (
        "essai_2_emerveillement",
        "Un délicieux parfum de roses l’appelle. Elles sentent la confiture et les fruits sucrés. "
        "Lili ferme les yeux pour savourer cet instant.",
        5201,
    ),
    (
        "essai_3_emotion",
        "Une petite fleur fatiguée l’appelle. Elle lui offre du pollen, aussi précieux que l’or, "
        "et la fleur reconnaissante lui sourit encore.",
        5201,
    ),
]


def build_wf(text: str, seed: int, prefix: str) -> dict:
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
                "temperature": 0.72,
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
                "asr_translate_instruction_override": "Translate the speech from {source_language} into {target_language} text. Return only the translated text.",
                "runtime_mode": "⚠️ Shared Runtime",
            },
        },
        "2": {
            "class_type": "UnifiedVoiceDesignerNode",
            "inputs": {
                "TTS_engine": ["1", 0],
                "reference_text": text,
                "seed": seed,
                "voice_instruction": VOICE_INSTRUCT,
            },
        },
        "3": {
            "class_type": "SaveAudioAdvanced",
            "inputs": {
                "audio": ["2", 1],
                "filename_prefix": f"tts_v12/{prefix}",
                "format": "flac",
            },
        },
    }


def run_prompt(wf: dict, timeout_s: float = 300.0) -> dict:
    payload = json.dumps({"prompt": wf, "client_id": str(uuid.uuid4())}).encode("utf-8")
    req = urllib.request.Request(
        f"{COMFY_URL}/api/prompt", data=payload,
        headers={"Content-Type": "application/json"}, method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        pid = json.loads(r.read().decode("utf-8"))["prompt_id"]
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        with urllib.request.urlopen(f"{COMFY_URL}/api/history/{pid}", timeout=15) as r:
            h = json.loads(r.read().decode("utf-8"))
        if pid in h:
            return h[pid]
        time.sleep(2.5)
    raise TimeoutError(f"TTS timeout {pid}")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    wavs: list[Path] = []
    for name, text, seed in TRIALS:
        print(f"[TTS V12] Generating {name}...", flush=True)
        h = run_prompt(build_wf(text, seed, name))
        ainfo = None
        for node_out in h.get("outputs", {}).values():
            for key in ("audio", "files"):
                for item in node_out.get(key, []):
                    ainfo = item
                    break
            if ainfo:
                break
        if not ainfo:
            print(f"[FAIL] {name}: {h.get('status')}", flush=True)
            continue
        flac_p = OUT_DIR / f"{name}.flac"
        wav_p = OUT_DIR / f"{name}_48k.wav"
        qs = urllib.parse.urlencode({
            "filename": ainfo["filename"],
            "subfolder": ainfo.get("subfolder", ""),
            "type": ainfo.get("type", "output"),
        })
        urllib.request.urlretrieve(f"{COMFY_URL}/api/view?{qs}", str(flac_p))
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", str(flac_p),
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(wav_p),
        ], check=True)
        wavs.append(wav_p)
        print(f"  [OK] {wav_p.name} ({wav_p.stat().st_size // 1024} KB)", flush=True)

    if len(wavs) == 3:
        sil = OUT_DIR / "_pause_08s.wav"
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
            "-t", "0.8", "-c:a", "pcm_s16le", str(sil),
        ], check=True)
        ct = OUT_DIR / "_concat_audition.txt"
        ct.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in (wavs[0], sil, wavs[1], sil, wavs[2])),
            encoding="utf-8",
        )
        raw_out = OUT_DIR / "_audition_raw.wav"
        final_out = OUT_DIR / "Test_Narratrice_Accent_Parisien_V12.wav"
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(ct),
            "-c:a", "pcm_s16le", str(raw_out),
        ], check=True)
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", str(raw_out),
            "-af", "loudnorm=I=-16.0:TP=-1.5:LRA=9.0",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(final_out),
        ], check=True)
        print(f"[DONE] {final_out.name} ({final_out.stat().st_size // 1024} KB)", flush=True)


if __name__ == "__main__":
    main()
