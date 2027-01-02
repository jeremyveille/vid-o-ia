#!/usr/bin/env python3
"""
generate_voices_v141.py — Parisian Metropolitan French Voice Casting Suite (V14.1).

Generates via local ComfyUI Qwen3-TTS 1.7B VoiceDesign (GPU ROCm):
  - 3 comparative Narratrice takes (48 kHz stereo PCM WAV)
  - 3 comparative Lili takes (48 kHz stereo PCM WAV)
  - 11 distinct secondary character samples (incl. Tired Flower weak & healed states)

Outputs under: abeille-voyageuse/production/v14_1/audio_samples/
Manifest:      abeille-voyageuse/production/v14_1/audio_samples/casting_manifest_v141.json
"""
from __future__ import annotations

import json
import subprocess
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

COMFY_URL = "http://127.0.0.1:8188"
V141_DIR = Path(__file__).resolve().parent
OUT_DIR = V141_DIR / "audio_samples"
OUT_DIR.mkdir(parents=True, exist_ok=True)
MANIFEST = OUT_DIR / "casting_manifest_v141.json"

SAMPLES = [
    # --- 3 Comparative Narratrice Takes ---
    {
        "id": "narratrice_essai_1",
        "role": "Narratrice",
        "seed": 14101,
        "temperature": 0.62,
        "instruction": (
            "Native Metropolitan French female storyteller with an authentic contemporary Parisian French accent. "
            "Warm, gentle, expressive and emotionally nuanced voice. Natural French vowels, consonants, liaison, "
            "phrasing, breathing and prosody. Professional animated feature film narration. Intimate, poetic and "
            "reassuring delivery. No foreign accent, no robotic cadence, no exaggerated theatrical pronunciation."
        ),
        "text": (
            "Au lever du soleil, Lili ouvrit grand les yeux. Dans le silence doré de la prairie, "
            "chaque fleur semblait lui murmurer un secret venu d'ailleurs."
        ),
    },
    {
        "id": "narratrice_essai_2",
        "role": "Narratrice",
        "seed": 14117,
        "temperature": 0.66,
        "instruction": (
            "Native French woman from Paris, France, age 36, speaking natural everyday metropolitan Parisian French. "
            "Soft velvety storybook narrator timbre, cinematic warmth, clear natural French uvular R and exact "
            "nasal vowels, unhurried poetic rhythm with gentle real breaths. Zero English accent, zero theatrical stiffness."
        ),
        "text": (
            "Au lever du soleil, Lili ouvrit grand les yeux. Dans le silence doré de la prairie, "
            "chaque fleur semblait lui murmurer un secret venu d'ailleurs."
        ),
    },
    {
        "id": "narratrice_essai_3",
        "role": "Narratrice",
        "seed": 14131,
        "temperature": 0.60,
        "instruction": (
            "Voix féminine adulte française native de Paris, France, 35 ans, conteuse professionnelle de cinéma d'animation. "
            "Accent parisien contemporain naturel et discret, timbre doux, chaleureux et enveloppant, "
            "diction française limpide, liaisons naturelles, respirations fines et émotion sincère. Aucun accent étranger."
        ),
        "text": (
            "Au lever du soleil, Lili ouvrit grand les yeux. Dans le silence doré de la prairie, "
            "chaque fleur semblait lui murmurer un secret venu d'ailleurs."
        ),
    },
    # --- 3 Comparative Lili Takes ---
    {
        "id": "lili_essai_1",
        "role": "Lili",
        "seed": 14201,
        "temperature": 0.62,
        "instruction": (
            "Young expressive female character speaking native Metropolitan French with a natural Parisian accent. "
            "Bright, charming, curious, playful and compassionate. Natural spontaneous delivery, subtle emotional "
            "reactions, clear French articulation and believable breathing. Animated feature film voice acting. "
            "No foreign accent, no robotic intonation, not squeaky or overly high-pitched."
        ),
        "text": (
            "Oh, regarde comme le soleil brille ce matin ! Ne t'inquiète pas, petite fleur, "
            "je vais partager mon pollen doré avec toi."
        ),
    },
    {
        "id": "lili_essai_2",
        "role": "Lili",
        "seed": 14219,
        "temperature": 0.58,
        "instruction": (
            "French girl age 11 from Paris, France, speaking authentic contemporary Parisian French. "
            "Warm, tender, endearing and steady medium-light youthful voice, heartfelt curiosity and gentle courage. "
            "Natural spoken French prosody and soft breaths, no squeaking, no baby talk, no foreign accent."
        ),
        "text": (
            "Oh, regarde comme le soleil brille ce matin ! Ne t'inquiète pas, petite fleur, "
            "je vais partager mon pollen doré avec toi."
        ),
    },
    {
        "id": "lili_essai_3",
        "role": "Lili",
        "seed": 14237,
        "temperature": 0.64,
        "instruction": (
            "Voix de jeune fille française native de Paris, France, 10 à 11 ans, parlant un français métropolitain "
            "parisien spontané et naturel. Pétillante, curieuse, tendre et sincère, timbre clair sans être criard "
            "ni nasillard, R français naturel et voyelles nasales exactes, aucun accent étranger."
        ),
        "text": (
            "Oh, regarde comme le soleil brille ce matin ! Ne t'inquiète pas, petite fleur, "
            "je vais partager mon pollen doré avec toi."
        ),
    },
    # --- Secondary Characters (Distinct Parisian Timbres) ---
    {
        "id": "vieux_tournesol_v141",
        "role": "Vieux Tournesol",
        "seed": 14303,
        "temperature": 0.65,
        "instruction": (
            "Native Metropolitan French mature man age 72 from Paris, France, with a natural contemporary Parisian accent. "
            "Deep warm reassuring grandfather baritone, calm wisdom, gentle smile in the voice, unhurried phrasing, "
            "natural breaths, crisp French nasal vowels and zero foreign accent."
        ),
        "text": "Bienvenue, petite voyageuse. Le soleil réveille chaque fleur avec patience et douceur.",
    },
    {
        "id": "fleur_fatiguee_faible_v141",
        "role": "Fleur fatiguée (affaiblie)",
        "seed": 14351,
        "temperature": 0.64,
        "instruction": (
            "Native Metropolitan French young woman age 22 from Paris, France, speaking natural Parisian French. "
            "Soft fragile tired voice, slightly breathy and low energy yet tender and sincere, never melodramatic, "
            "natural French articulation, zero foreign accent."
        ),
        "text": "Je suis si fatiguée… mes pétales n'ont plus la force de s'ouvrir vers la lumière.",
    },
    {
        "id": "fleur_fatiguee_guerie_v141",
        "role": "Fleur fatiguée (guérie)",
        "seed": 14351,
        "temperature": 0.66,
        "instruction": (
            "Same native Metropolitan French young woman age 22 from Paris, France, speaking natural Parisian French. "
            "Warm relieved joyful voice blooming back to life, grateful gentle smile, clear bright French diction, "
            "spontaneous tender emotion, zero foreign accent."
        ),
        "text": "Oh… merci infiniment, Lili ! Je sens la vie revenir doucement jusqu'au bout de mes pétales.",
    },
    {
        "id": "coquelicot_v141",
        "role": "Coquelicot",
        "seed": 14401,
        "temperature": 0.68,
        "instruction": (
            "Native Metropolitan French young woman age 24 from Paris, France, natural Parisian accent. "
            "Bright, luminous, welcoming and enthusiastic tone, smiling warmth, effortless French rhythm, zero foreign accent."
        ),
        "text": "Bonjour Lili ! Viens te reposer un instant sur nos pétales tout chauds de soleil !",
    },
    {
        "id": "rose_v141",
        "role": "Rose",
        "seed": 14421,
        "temperature": 0.62,
        "instruction": (
            "Native Metropolitan French woman age 30 from Paris, France, natural Parisian accent. "
            "Delicate, silky, warm and refined voice, gentle peaceful elegance, clear French diction, zero foreign accent."
        ),
        "text": "Respire doucement notre parfum sucré… il garde le souvenir des matinées d'été.",
    },
    {
        "id": "marguerite_v141",
        "role": "Marguerite",
        "seed": 14441,
        "temperature": 0.65,
        "instruction": (
            "Native Metropolitan French young woman age 21 from Paris, France, natural Parisian accent. "
            "Sweet, fresh, grateful and sincere voice, gentle smile, natural French phrasing, zero foreign accent."
        ),
        "text": "Merci d'être passée par ici, Lili, toute la prairie rayonne grâce à toi !",
    },
    {
        "id": "lapin_v141",
        "role": "Lapin",
        "seed": 14501,
        "temperature": 0.66,
        "instruction": (
            "Native Metropolitan French young man age 25 from Paris, France, authentic everyday Parisian accent. "
            "Lively, friendly, warm and cheerful companion voice, relaxed natural conversation, zero foreign accent."
        ),
        "text": "Salut Lili ! On a préparé un super pique-nique à l'ombre du grand chêne, tu viens ?",
    },
    {
        "id": "oiseau_v141",
        "role": "Oiseau",
        "seed": 14521,
        "temperature": 0.66,
        "instruction": (
            "Native Metropolitan French young woman age 20 from Paris, France, natural Parisian accent. "
            "Light, airy, lively and expressive voice with gentle optimism, crisp French articulation, zero foreign accent."
        ),
        "text": "Suis-moi au-dessus des arbres, le vent est parfait pour voler aujourd'hui !",
    },
    {
        "id": "poussin_v141",
        "role": "Poussin",
        "seed": 14541,
        "temperature": 0.62,
        "instruction": (
            "Native Metropolitan French young child age 8 from Paris, France, natural Parisian accent. "
            "Innocent, spontaneous, cheerful and adorable youthful voice, clear articulation, never shrill or squeaky, zero foreign accent."
        ),
        "text": "Regarde ! J'ai gardé une petite goutte de rosée toute brillante rien que pour toi !",
    },
    {
        "id": "coccinelle_v141",
        "role": "Coccinelle",
        "seed": 14561,
        "temperature": 0.67,
        "instruction": (
            "Native Metropolitan French young woman age 23 from Paris, France, authentic Parisian accent. "
            "Mischievous, playful, lively and endearing voice with a sly smile, natural rhythm, zero foreign accent."
        ),
        "text": "Chut… suis le sentier derrière les feuilles, j'ai trouvé une surprise incroyable !",
    },
    {
        "id": "papillon_v141",
        "role": "Papillon",
        "seed": 14581,
        "temperature": 0.62,
        "instruction": (
            "Native Metropolitan French young woman age 26 from Paris, France, natural Parisian accent. "
            "Dreamy, calm, delicate and poetic voice, unhurried graceful delivery, zero foreign accent."
        ),
        "text": "Chaque fleur que tu écoutes garde un rêve secret au creux de ses pétales.",
    },
]


def build_qwen3_wf(text: str, instruction: str, seed: int, temperature: float, prefix: str) -> dict:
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
                "reference_text": text,
                "seed": seed,
                "voice_instruction": instruction,
            },
        },
        "3": {
            "class_type": "SaveAudioAdvanced",
            "inputs": {
                "audio": ["2", 1],
                "filename_prefix": f"v141_tts/{prefix}",
                "format": "flac",
            },
        },
    }


def run_tts_job(wf: dict, tmp_flac: Path) -> float:
    t0 = time.time()
    payload = json.dumps({"prompt": wf, "client_id": f"v141tts-{uuid.uuid4().hex[:8]}"}).encode()
    req = urllib.request.Request(
        f"{COMFY_URL}/prompt",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        res = json.loads(resp.read().decode())
    if res.get("node_errors"):
        raise RuntimeError(f"Node errors: {res['node_errors']}")
    pid = res["prompt_id"]
    while True:
        with urllib.request.urlopen(f"{COMFY_URL}/history/{pid}", timeout=30) as resp:
            hist = json.loads(resp.read().decode())
        if pid in hist:
            entry = hist[pid]
            st = entry.get("status", {})
            if st.get("status_str") == "error":
                raise RuntimeError(f"TTS error: {json.dumps(st)}")
            if st.get("completed") or st.get("status_str") == "success":
                ainfo = entry["outputs"]["3"]["audio"][0]
                params = urllib.parse.urlencode({
                    "filename": ainfo["filename"],
                    "subfolder": ainfo.get("subfolder", ""),
                    "type": ainfo.get("type", "output"),
                })
                with urllib.request.urlopen(f"{COMFY_URL}/view?{params}", timeout=60) as r2:
                    tmp_flac.write_bytes(r2.read())
                return time.time() - t0
        time.sleep(2.0)


def free_comfy_memory(unload: bool = False) -> None:
    try:
        req = urllib.request.Request(
            f"{COMFY_URL}/free",
            data=json.dumps({"unload_models": unload, "free_memory": True}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=20).read()
    except Exception:
        pass


def main() -> None:
    t_all = time.time()
    records = []
    for idx, s in enumerate(SAMPLES, 1):
        wav_out = OUT_DIR / f"{s['id']}.wav"
        if wav_out.exists() and wav_out.stat().st_size > 20_000:
            print(f"[SKIP] {wav_out.name}", flush=True)
            records.append({**s, "wav": str(wav_out), "status": "cached"})
            continue
        tmp_flac = OUT_DIR / f"._{s['id']}.flac"
        print(f"[{idx}/{len(SAMPLES)}] Generating {wav_out.name} ({s['role']}, seed={s['seed']})...", flush=True)
        wf = build_qwen3_wf(s["text"], s["instruction"], s["seed"], s["temperature"], s["id"])
        dt = run_tts_job(wf, tmp_flac)
        # Convert cleanly to 48 kHz stereo PCM WAV normalized to -18 LUFS
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(tmp_flac),
            "-af", "highpass=f=70,loudnorm=I=-18.0:TP=-1.5:LRA=11.0",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(wav_out),
        ], check=True)
        tmp_flac.unlink(missing_ok=True)
        dur = float(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(wav_out)
        ], text=True).strip())
        print(f"    -> saved {wav_out.name} ({dur:.2f}s) in {dt:.1f}s", flush=True)
        records.append({**s, "wav": str(wav_out), "duration_s": round(dur, 3), "gen_s": round(dt, 1), "status": "ok"})

    free_comfy_memory(unload=True)
    MANIFEST.write_text(json.dumps({"samples": records, "total_s": round(time.time() - t_all, 1)}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"ALL {len(records)} VOICE SAMPLES READY in {(time.time()-t_all)/60:.1f} min -> {MANIFEST}", flush=True)


if __name__ == "__main__":
    main()
