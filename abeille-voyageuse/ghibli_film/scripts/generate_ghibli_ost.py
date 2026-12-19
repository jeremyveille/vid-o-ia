"""
generate_ghibli_ost.py — Local French Opening & Ending Song Generator (ACE-Step 1.5 Turbo AIO)
for L'Abeille Voyageuse — Studio Ghibli Edition.

Generates:
  - Opening FR ("Envole-toi, Lili !", 112 BPM, G major, 50s) — 2 takes
  - Ending FR  ("Sous les étoiles de la prairie", 84 BPM, F major, 50s) — 2 takes
Grounded faithfully in the book 'L'Abeille Voyageuse' by P. SWILLE.V (Anjou Édition).
Includes pre-shutdown 5-min guard checks + atomic checkpointing after every take.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shutdown_guard as sg

COMFY_URL = "http://127.0.0.1:8188"
COMFY_OUTPUT_DIR = Path(r"C:\Users\jerem\AppData\Local\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI\output")
OST_DIR = sg.GHIBLI_DIR / "audio" / "ost"
OST_DIR.mkdir(parents=True, exist_ok=True)

TRACKS = [
    {
        "id": "opening_take1",
        "kind": "opening",
        "title": "Envole-toi, Lili ! (Take 1)",
        "seed": 492026,
        "bpm": 112,
        "duration": 50.0,
        "keyscale": "G major",
        "timesignature": "4",
        "language": "fr",
        "tags": (
            "Studio Ghibli orchestral anime opening song in French, inspired by Joe Hisaishi, "
            "bright acoustic piano arpeggios, warm soaring strings, lively transverse flute, "
            "light poetic French musette accordion accent, gentle acoustic guitar, "
            "clear joyful sweet French female lead vocal singing distinct French lyrics, "
            "magical spring meadow adventure, crisp studio mix, warm acoustic reverb"
        ),
        "lyrics": (
            "[Intro]\n"
            "\n"
            "[Verse]\n"
            "Au cœur de la grande prairie sauvage,\n"
            "Près des champs de lavande en été,\n"
            "Petite Lili rêve de longs voyages,\n"
            "Chapeau fleuri et carte froissée.\n"
            "\n"
            "[Chorus]\n"
            "Envole-toi, Lili, petite abeille au cœur en or,\n"
            "Au-dessus des collines et des rivières qui brillent encore,\n"
            "Dans la mer de coquelicots rouges qui dansent sous le vent,\n"
            "Le monde entier t'appelle à chaque printemps !\n"
            "\n"
            "[Outro]\n"
            "Envole-toi, Lili !\n"
        ),
    },
    {
        "id": "opening_take2",
        "kind": "opening",
        "title": "Envole-toi, Lili ! (Take 2)",
        "seed": 771122,
        "bpm": 112,
        "duration": 50.0,
        "keyscale": "G major",
        "timesignature": "4",
        "language": "fr",
        "tags": (
            "Studio Ghibli orchestral chanson francaise anime opening, joyful fairy-tale orchestra, "
            "sparkling grand piano, expressive violin melody, wooden flute, gentle harp glissando, "
            "soft orchestral percussion, clear bright natural Parisian French female vocalist, "
            "uplifting, tender, adventurous, studio recording"
        ),
        "lyrics": (
            "[Intro]\n"
            "\n"
            "[Verse]\n"
            "Au cœur de la grande prairie sauvage,\n"
            "Près des champs de lavande en été,\n"
            "Petite Lili rêve de longs voyages,\n"
            "Chapeau fleuri et carte froissée.\n"
            "\n"
            "[Chorus]\n"
            "Envole-toi, Lili, petite abeille au cœur en or,\n"
            "Au-dessus des collines et des rivières qui brillent encore,\n"
            "Dans la mer de coquelicots rouges qui dansent sous le vent,\n"
            "Le monde entier t'appelle à chaque printemps !\n"
            "\n"
            "[Outro]\n"
            "Envole-toi, Lili !\n"
        ),
    },
    {
        "id": "ending_take1",
        "kind": "ending",
        "title": "Sous les etoiles de la prairie (Take 1)",
        "seed": 842026,
        "bpm": 84,
        "duration": 50.0,
        "keyscale": "F major",
        "timesignature": "4",
        "language": "fr",
        "tags": (
            "Studio Ghibli anime ending ballad in French, poetic gentle lullaby, "
            "warm felt piano, soft fingerpicked acoustic guitar, tender solo cello, delicate harp, "
            "intimate sweet clear Parisian French female lead vocal singing distinct French lyrics, "
            "nostalgic, peaceful starry summer night, warm analog studio sound"
        ),
        "lyrics": (
            "[Intro]\n"
            "\n"
            "[Verse]\n"
            "Quand le soleil s'endort sur les collines dorées,\n"
            "Une goutte de miel dans la brise d'été,\n"
            "Sous les étoiles bleues, Lili ferme les yeux,\n"
            "Chaque fleur du chemin garde un secret merveilleux.\n"
            "\n"
            "[Chorus]\n"
            "Printemps, été, automne et doux hiver,\n"
            "Le bonheur est partout quand on ouvre son cœur,\n"
            "Dans les coquelicots, écoute le vent léger,\n"
            "C'est le chant de Lili qui continue de rêver.\n"
            "\n"
            "[Outro]\n"
            "À bientôt, petite Lili...\n"
        ),
    },
    {
        "id": "ending_take2",
        "kind": "ending",
        "title": "Sous les etoiles de la prairie (Take 2)",
        "seed": 993344,
        "bpm": 84,
        "duration": 50.0,
        "keyscale": "F major",
        "timesignature": "4",
        "language": "fr",
        "tags": (
            "French acoustic cinema ending theme inspired by Studio Ghibli, "
            "delicate grand piano, warm acoustic guitar arpeggios, soft chamber strings, "
            "gentle French female singing voice with clear pronunciation, emotional, bittersweet, "
            "hopeful, lullaby ending credits, high fidelity"
        ),
        "lyrics": (
            "[Intro]\n"
            "\n"
            "[Verse]\n"
            "Quand le soleil s'endort sur les collines dorées,\n"
            "Une goutte de miel dans la brise d'été,\n"
            "Sous les étoiles bleues, Lili ferme les yeux,\n"
            "Chaque fleur du chemin garde un secret merveilleux.\n"
            "\n"
            "[Chorus]\n"
            "Printemps, été, automne et doux hiver,\n"
            "Le bonheur est partout quand on ouvre son cœur,\n"
            "Dans les coquelicots, écoute le vent léger,\n"
            "C'est le chant de Lili qui continue de rêver.\n"
            "\n"
            "[Outro]\n"
            "À bientôt, petite Lili...\n"
        ),
    },
]


def build_ace_step_prompt(track: dict) -> dict:
    return {
        "97": {
            "class_type": "CheckpointLoaderSimple",
            "inputs": {"ckpt_name": "ace_step_1.5_turbo_aio.safetensors"},
        },
        "94": {
            "class_type": "TextEncodeAceStepAudio1.5",
            "inputs": {
                "clip": ["97", 1],
                "tags": track["tags"],
                "lyrics": track["lyrics"],
                "seed": track["seed"],
                "bpm": track["bpm"],
                "duration": track["duration"],
                "timesignature": track["timesignature"],
                "language": track["language"],
                "keyscale": track["keyscale"],
                "generate_audio_codes": True,
                "cfg_scale": 2.0,
                "temperature": 0.85,
                "top_p": 0.9,
                "top_k": 0,
                "min_p": 0.0,
            },
        },
        "47": {
            "class_type": "ConditioningZeroOut",
            "inputs": {"conditioning": ["94", 0]},
        },
        "78": {
            "class_type": "ModelSamplingAuraFlow",
            "inputs": {"model": ["97", 0], "shift": 3.0},
        },
        "98": {
            "class_type": "EmptyAceStep1.5LatentAudio",
            "inputs": {"seconds": track["duration"], "batch_size": 1},
        },
        "3": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["78", 0],
                "positive": ["94", 0],
                "negative": ["47", 0],
                "latent_image": ["98", 0],
                "seed": track["seed"],
                "steps": 8,
                "cfg": 1.0,
                "sampler_name": "euler",
                "scheduler": "simple",
                "denoise": 1.0,
            },
        },
        "18": {
            "class_type": "VAEDecodeAudio",
            "inputs": {"samples": ["3", 0], "vae": ["97", 2]},
        },
        "106": {
            "class_type": "SaveAudioAdvanced",
            "inputs": {
                "audio": ["18", 0],
                "filename_prefix": f"ghibli_ost/{track['id']}",
                "format": "flac",
            },
        },
    }


def submit_and_wait(prompt: dict, timeout_s: int = 420) -> dict:
    payload = json.dumps({"prompt": prompt}).encode("utf-8")
    req = urllib.request.Request(
        f"{COMFY_URL}/prompt",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    pid = res["prompt_id"]
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        time.sleep(2.0)
        with urllib.request.urlopen(f"{COMFY_URL}/history/{pid}", timeout=15) as r:
            hist = json.loads(r.read().decode("utf-8"))
        if pid in hist:
            status = hist[pid].get("status", {})
            if status.get("status_str") == "error":
                raise RuntimeError(f"ComfyUI error: {json.dumps(status)[:800]}")
            if status.get("completed", False) or hist[pid].get("outputs"):
                return hist[pid]
    raise TimeoutError(f"Timed out waiting for ComfyUI prompt {pid}")


def postprocess_audio(src_flac: Path, track_id: str) -> dict:
    dst_flac = OST_DIR / f"{track_id}.flac"
    dst_wav = OST_DIR / f"{track_id}_48k.wav"
    dst_mp3 = OST_DIR / f"{track_id}_preview.mp3"
    shutil.copy2(src_flac, dst_flac)

    # Broadcast-clean 48kHz stereo PCM WAV with gentle loudnorm & 1.8s smooth fade-out at end
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(dst_flac),
            "-af", "loudnorm=I=-14:TP=-1.0:LRA=9,afade=t=in:st=0:d=0.15,afade=t=out:st=48.0:d=2.0",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(dst_wav),
        ],
        check=True,
    )
    # Compact mono 48kbps MP3 preview (~300 KB) for quick ear check within media budget
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(dst_wav),
            "-ar", "24000", "-ac", "1", "-b:a", "48k",
            str(dst_mp3),
        ],
        check=True,
    )
    # Probe duration and peak
    probe = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(dst_wav)],
        text=True,
    ).strip()
    return {
        "flac": str(dst_flac),
        "wav_48k": str(dst_wav),
        "preview_mp3": str(dst_mp3),
        "preview_bytes": dst_mp3.stat().st_size,
        "duration_s": round(float(probe), 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", nargs="*", default=[], help="Track IDs to generate (default: all missing)")
    parser.add_argument("--force", action="store_true", help="Regenerate even if checkpoint exists")
    args = parser.parse_args()

    ckpt = sg.load_checkpoint()
    done_ost = ckpt.get("completed_items", {}).get("ost", {})

    targets = [t for t in TRACKS if not args.only or t["id"] in args.only]
    for t in targets:
        tid = t["id"]
        wav_path = OST_DIR / f"{tid}_48k.wav"
        if not args.force and tid in done_ost and wav_path.exists():
            print(f"[SKIP] {tid} already done ({wav_path})", flush=True)
            continue

        if not sg.ensure_time_for(240, f"OST {tid}"):
            return 2

        print(f"[GEN] Generating {tid} ({t['title']}, {t['bpm']} BPM, {t['keyscale']}, {t['duration']}s)...", flush=True)
        t0 = time.time()
        prompt = build_ace_step_prompt(t)
        hist = submit_and_wait(prompt)
        elapsed = round(time.time() - t0, 1)

        audio_outs = hist["outputs"]["106"]["audio"]
        info = audio_outs[0]
        src_file = COMFY_OUTPUT_DIR / info.get("subfolder", "") / info["filename"]
        meta = postprocess_audio(src_file, tid)
        meta["elapsed_s"] = elapsed
        meta["bpm"] = t["bpm"]
        meta["keyscale"] = t["keyscale"]
        meta["kind"] = t["kind"]

        sg.mark_item_done("ost", tid, meta)
        sg.update_project_state_ghibli_section(f"Musique OST générée : {tid} ({elapsed}s)")
        print(f"[OK] {tid} finished in {elapsed}s -> {meta['wav_48k']} ({meta['duration_s']}s)", flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
