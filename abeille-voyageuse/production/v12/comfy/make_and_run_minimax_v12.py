"""
make_and_run_minimax_v12.py — Generate 5 NEW theatrical MiniMax H3 non-turbo (20-step)
hero shots (672x384, 56f = 2.33s @ 24fps + native stereo audio) on AMD Radeon RX 6700 XT:
  1. minimax_v12_sunflower_talk   (sc_10 Pilote Vieux Tournesol)
  2. minimax_v12_sunflower_listen (sc_10 Pilote Vieux Tournesol)
  3. minimax_v12_roses_scent      (sc_09 Découverte parfum confiture de roses)
  4. minimax_v12_picnic_alive     (sc_12 Pique-nique vivant avec lapin, oiseau, poussin)
  5. minimax_v12_sunset_sleep     (sc_16 Repos & endormissement paisible au coucher de soleil)

Frees TTS/GPU memory first, runs sequentially with checkpoints & 4x3 inspection strips.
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
WF_DIR = HERE / "workflows"
OUT_DIR = HERE / "outputs_minimax_v12"
CKPT = HERE / "minimax_v12_checkpoint.json"
COMFY_URL = "http://127.0.0.1:8188"

LILI_ID = (
    "Lili, a cute tiny round chibi cartoon honeybee mascot (NOT a human child, NO human hair, NO human ears: "
    "round yellow-and-black striped bee body, fluffy cream fur collar, original large glossy dark brown eyes, "
    "tiny smiling mouth, two curved black antennae, straw sun hat with a pink five-petal flower, "
    "translucent pale blue-white wings, tiny brown leather backpack, woven wicker basket)"
)

STYLE = (
    "Hand-drawn 2D Studio Ghibli theatrical cel animation film style, painterly watercolor background, "
    "soft natural sunlight, fluid 2D character acting with real weight, inertia, squash and stretch, "
    "and delicate secondary motion. Keep Lili's exact round cartoon honeybee design, straw hat, pink flower, "
    "and glossy dark brown eyes identical from start to finish. NO 3D, NO CGI, NO text, NO subtitles, "
    "NO human hair, NO human ears."
)

SHOTS = [
    {
        "name": "minimax_v12_sunflower_talk",
        "image": "v12_sunflower_talk_start.png",
        "seed": 12001,
        "prompt": (
            f"{STYLE} Warm sunlit golden meadow scene with a giant wise grandfather sunflower wearing round gold glasses "
            f"and a white moustache on the right, and {LILI_ID} hovering gently on the left listening closely. "
            "The wise sunflower blinks slowly behind his glasses, gently nods his big golden head with kind warmth, "
            "smiles tenderly and speaks softly while his large yellow petals sway individually in the warm afternoon breeze. "
            "Lili hovers calmly with soft fluttering wings, tilting her head with curiosity and admiration, her antennae "
            "perking slightly forward, blinking naturally. Subtle golden pollen motes drift peacefully across the sunlit hills. "
            "Audio: soft warm meadow breeze, delicate rustle of large sunflower petals, gentle faint wing murmur."
        ),
    },
    {
        "name": "minimax_v12_sunflower_listen",
        "image": "v12_sunflower_listen_start.png",
        "seed": 12002,
        "prompt": (
            f"{STYLE} Sunlit wide golden meadow framing pink roses and honey jar on the left, the giant wise grandfather "
            f"sunflower wearing round gold glasses on the right, and {LILI_ID} hovering gracefully between them. "
            "Lili drifts softly closer to listen attentively to the sunflower, her wings slowing into a calm tender hover, "
            "head tilting thoughtfully, blinking warmly with a soft smile and lively curved antennae. "
            "Meanwhile the grandfather sunflower nods gently, smiling warmly as pink roses and lavender sway in a gentle "
            "summer breeze and tiny golden pollen motes drift lazily in the sunlit air. "
            "Audio: peaceful summer breeze, soft swaying flowers, gentle tender wing murmur."
        ),
    },
    {
        "name": "minimax_v12_roses_scent",
        "image": "v12_roses_scent_start.png",
        "seed": 12003,
        "prompt": (
            f"{STYLE} Poetic sunlit rose garden with lush pink roses, two tiny smiling rosebuds on the right, and a glowing "
            f"amber jar of rose jam on a mossy stone pedestal in the center. {LILI_ID} hovers gently beside the jar and "
            "drifts slowly closer toward the fragrant roses, taking a soft delicate breath of the sweet scent: "
            "she gradually closes her big dark eyes in blissful happiness, tilts her head fondly with a warm serene smile, "
            "her antennae bobbing gently, translucent wings fluttering softly in the golden sun. The lush pink roses and "
            "tiny smiling rosebuds sway playfully out of phase in the warm breeze as delicate pink petals drift through the air. "
            "Audio: gentle rose garden breeze, soft papery petal rustle, tender whisper-soft wing flutter."
        ),
    },
    {
        "name": "minimax_v12_picnic_alive",
        "image": "v12_picnic_alive_start.png",
        "seed": 12004,
        "prompt": (
            f"{STYLE} Joyful sunlit meadow picnic on a red-and-white checkered blanket with a floral teapot, teacups, "
            f"honey jar, tiny ladybug, small blue bird on the left, fluffy yellow chick, cute cream rabbit on the right, "
            f"and {LILI_ID} hovering happily above the center holding her wicker basket of golden pollen. "
            "Every friend comes alive naturally with independent timing: the blue bird tilts its head and hops happily, "
            "the little yellow chick bobs playfully, the cream rabbit twitches its long ears, blinks warmly and smiles, "
            "the ladybug creeps gently along the teacup edge, and Lili floats joyously scattering a tiny shimmer of golden "
            "pollen while exchanging warm smiles with her friends. Meadow grass and wildflowers sway gently in the breeze. "
            "Audio: cheerful soft birdsong, gentle summer breeze in meadow grass, soft fluttering wings."
        ),
    },
    {
        "name": "minimax_v12_sunset_sleep",
        "image": "v12_sunset_sleep_start.png",
        "seed": 12005,
        "prompt": (
            f"{STYLE} Serene poetic golden sunset hilltop with a glowing sun reflecting over a distant valley lake. "
            f"{LILI_ID} rests cozily inside the giant soft pink blossom beside a glowing golden jar of honey. "
            "She settles deeper and more comfortably into the velvety pink petals, exhaling with a gentle slow breath: "
            "her translucent wings fold softly down to rest behind her back, her head leans slightly sideways against the "
            "warm petal, her curved antennae droop peacefully, and her big dark eyes blink slowly once before closing softly "
            "into a blissful, tender sleeping smile. Warm sunset clouds drift imperceptibly while the giant pink flower "
            "and meadow grasses sway very softly in the warm evening breeze, tiny golden motes glowing gently in the dusk. "
            "Audio: tranquil warm evening breeze, faint soft crickets, tender whisper-quiet flower rustle."
        ),
    },
]


def build_wf(spec: dict) -> dict:
    return {
        "1": {"class_type": "LoadImage", "inputs": {"image": spec["image"]}, "_meta": {"title": "Load First Frame"}},
        "2": {"class_type": "UNETLoader", "inputs": {"unet_name": "minimax_h3_fl2va_pruned_int8_convrot.safetensors", "weight_dtype": "default"}, "_meta": {"title": "Load MiniMax H3 UNET"}},
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors", "type": "minimax", "device": "default"}, "_meta": {"title": "Load Qwen3-VL Text Encoder"}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_h3_video_vae_int8_convrot.safetensors"}, "_meta": {"title": "Load Video VAE"}},
        "5": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_h3_audio_vae_fp32.safetensors"}, "_meta": {"title": "Load Audio VAE"}},
        "6": {"class_type": "MiniMaxH3ImageToVideo", "inputs": {"clip": ["3", 0], "vae": ["4", 0], "first_frame": ["1", 0], "prompt": spec["prompt"], "width": 672, "height": 384, "length": 56}, "_meta": {"title": "MiniMax H3 I2V"}},
        "7": {"class_type": "BasicGuider", "inputs": {"model": ["2", 0], "conditioning": ["6", 0]}, "_meta": {"title": "Basic Guider"}},
        "8": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "res_multistep"}, "_meta": {"title": "Sampler Select"}},
        "9": {"class_type": "BasicScheduler", "inputs": {"model": ["2", 0], "scheduler": "simple", "steps": 20, "denoise": 1.0}, "_meta": {"title": "Scheduler (20 steps)"}},
        "10": {"class_type": "RandomNoise", "inputs": {"noise_seed": spec["seed"]}, "_meta": {"title": "Random Noise"}},
        "11": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["10", 0], "guider": ["7", 0], "sampler": ["8", 0], "sigmas": ["9", 0], "latent_image": ["6", 1]}, "_meta": {"title": "Sample 20 Steps"}},
        "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["4", 0]}, "_meta": {"title": "Decode Video"}},
        "13": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["11", 0], "vae": ["5", 0]}, "_meta": {"title": "Decode Audio"}},
        "14": {"class_type": "CreateVideo", "inputs": {"images": ["12", 0], "audio": ["13", 0], "fps": 24}, "_meta": {"title": "Create Video (24fps)"}},
        "15": {"class_type": "SaveVideo", "inputs": {"video": ["14", 0], "filename_prefix": f"video/{spec['name']}", "format": "auto", "format.codec": "auto"}, "_meta": {"title": "Save Video"}},
    }


def free_memory() -> None:
    try:
        req = urllib.request.Request(
            f"{COMFY_URL}/api/free",
            data=json.dumps({"unload_models": True, "free_memory": True}).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        urllib.request.urlopen(req, timeout=15).read()
    except Exception:
        pass


def post_prompt(wf: dict) -> str:
    req = urllib.request.Request(
        f"{COMFY_URL}/api/prompt",
        data=json.dumps({"prompt": wf, "client_id": str(uuid.uuid4())}).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))["prompt_id"]


def wait_history(prompt_id: str, timeout_s: float = 1800.0) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        try:
            with urllib.request.urlopen(f"{COMFY_URL}/api/history/{prompt_id}", timeout=15) as r:
                hist = json.loads(r.read().decode("utf-8"))
            if prompt_id in hist:
                return hist[prompt_id]
        except Exception:
            pass
        time.sleep(5.0)
    raise TimeoutError(f"Timeout {prompt_id}")


def save_strip(mp4: Path, strip: Path) -> None:
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", str(mp4),
        "-vf", "fps=4,scale=480:-1,tile=4x3", "-frames:v", "1", str(strip),
    ], check=True)


def main() -> None:
    WF_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ckpt = json.loads(CKPT.read_text(encoding="utf-8")) if CKPT.exists() else {}
    free_memory()
    time.sleep(2.0)

    for idx, spec in enumerate(SHOTS, 1):
        name = spec["name"]
        wf = build_wf(spec)
        (WF_DIR / f"wf_{name}.json").write_text(json.dumps(wf, indent=2, ensure_ascii=False), encoding="utf-8")
        out_mp4 = OUT_DIR / f"{name}.mp4"
        if ckpt.get(name, {}).get("status") == "done" and out_mp4.exists():
            print(f"[SKIP] ({idx}/{len(SHOTS)}) {name} already done", flush=True)
            continue

        t0 = time.time()
        print(f"[SUBMIT] ({idx}/{len(SHOTS)}) {name}...", flush=True)
        pid = post_prompt(wf)
        hist = wait_history(pid, timeout_s=1800.0)
        elapsed = round(time.time() - t0, 1)

        vinfo = None
        for node_out in hist.get("outputs", {}).values():
            for key in ("images", "videos", "gifs"):
                for item in node_out.get(key, []):
                    if str(item.get("filename", "")).endswith(".mp4"):
                        vinfo = item
                        break
                if vinfo:
                    break
            if vinfo:
                break

        if not vinfo:
            status_info = hist.get("status", {})
            print(f"[FAIL] ({idx}/{len(SHOTS)}) {name}: {status_info}", flush=True)
            ckpt[name] = {"status": "failed", "prompt_id": pid, "elapsed_s": elapsed, "info": status_info}
            CKPT.write_text(json.dumps(ckpt, indent=2), encoding="utf-8")
            free_memory()
            continue

        qs = urllib.parse.urlencode({"filename": vinfo["filename"], "subfolder": vinfo.get("subfolder", ""), "type": vinfo.get("type", "output")})
        urllib.request.urlretrieve(f"{COMFY_URL}/api/view?{qs}", str(out_mp4))
        strip = OUT_DIR / f"{name}_strip.jpg"
        save_strip(out_mp4, strip)
        sz_mb = round(out_mp4.stat().st_size / 1048576, 2)
        print(f"[DONE] ({idx}/{len(SHOTS)}) {name} -> {out_mp4.name} ({sz_mb} MB) in {elapsed}s", flush=True)
        ckpt[name] = {"status": "done", "prompt_id": pid, "elapsed_s": elapsed, "size_mb": sz_mb, "mp4": str(out_mp4), "strip": str(strip)}
        CKPT.write_text(json.dumps(ckpt, indent=2), encoding="utf-8")
        free_memory()
        time.sleep(2.0)

    print("[MINIMAX V12 BATCH COMPLETE]", flush=True)


if __name__ == "__main__":
    main()
