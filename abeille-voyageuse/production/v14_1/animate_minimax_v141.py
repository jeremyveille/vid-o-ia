#!/usr/bin/env python3
"""
animate_minimax_v141.py — Targeted MiniMax H3 FL2VA Runner for V14.1 Fixes & Emotional Tired Flower Sequence.

Base verified on AMD Radeon RX 6700 XT (12 Go VRAM):
  - 672x384, 56 frames @ 24 fps (~2.33s), 20 steps res_multistep (~12.2–13.4 min/clip)
  - Checkpoints after every shot; frees VRAM/RAM cleanly afterward.

Shots generated (7 new clips; preserves V14 P02/P03/P05/P06 untouched!):
  Fixes:
    1. P01_dawn_wake_v141     (FL2VA: P01_start -> P01_end_v141, flower locked on LEFT side of hat)
    2. P04_poppy_landing_v141 (FL2VA: P04_start -> P04_end_v141, brown backpack clearly retained)
  Emotional Tired Flower sequence (10 beats total with reused P05 + P06):
    3. TF03_lili_worry_cu     (I2V: intimate close-up of Lili's worried tender empathy)
    4. TF04_flower_weak_cu    (I2V: reverse close-up of exhausted drooping flower explaining fatigue)
    5. TF06_pollen_mid        (FL2VA: P06_start -> TF06_pollen_mid_end, organic half-recovery!)
    6. TF09_flower_thanks_cu  (I2V: radiant reverse close-up of healed flower thanking Lili)
    7. TF10_lili_tender_smile (I2V: warm quiet closing close-up of Lili smiling tenderly)
"""
from __future__ import annotations

import argparse
import json
import subprocess
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

COMFY_URL = "http://127.0.0.1:8188"
V141_DIR = Path(__file__).resolve().parent
V14_KF = V141_DIR.parent / "v14" / "keyframes"
KF_DIR = V141_DIR / "keyframes"
WF_DIR = V141_DIR / "workflows"
OUT_DIR = V141_DIR / "clips_h3"
QA_DIR = V141_DIR / "qa"
CKPT_PATH = V141_DIR / "minimax_v141_checkpoint.json"

for d in (WF_DIR, OUT_DIR, QA_DIR):
    d.mkdir(parents=True, exist_ok=True)

STYLE = (
    "Hand-painted 2D traditional Japanese theatrical cel animation film, matte gouache and watercolor background, "
    "soft warm sepia-brown hand-inked contours, flat two-tone cel shading, subtle paper grain, natural daylight, "
    "organic fluid character acting with real weight, anticipation, inertia, and follow-through. "
    "Keep character identity and painting style 100% consistent. NO 3D, NO CGI, NO plastic gloss, NO neon glow flash, "
    "NO double hat flowers, NO disappearing backpack, NO text, NO subtitles, NO human hair, NO human ears. "
)

SHOTS = [
    {
        "id": "P01_dawn_wake_v141",
        "first": V14_KF / "P01_dawn_wake_start.png",
        "last": KF_DIR / "P01_dawn_wake_end_v141.png",
        "seed": 14911,
        "prompt": (
            f"{STYLE}Cozy carved wooden beehive bedroom at golden sunrise. Lili the tiny round yellow-and-black striped "
            "honeybee stays facing three-quarter-right with her single pink five-petal flower FIXED firmly on the LEFT side "
            "of her straw hat throughout the ENTIRE motion (NO head flip, NO second flower). She gently blinks her sleepy "
            "eyes open warmly toward the golden sunlight streaming through the round window, sits up straighter on the sage "
            "leaf cushion, and stretches both tiny arms upward with a peaceful joyful morning smile while golden dust motes "
            "drift softly in the sunbeam. Audio: quiet cozy wooden room ambience, faint morning bird outside."
        ),
    },
    {
        "id": "P04_poppy_landing_v141",
        "first": V14_KF / "P04_poppy_landing_start.png",
        "last": KF_DIR / "P04_poppy_landing_end_v141.png",
        "seed": 14927,
        "prompt": (
            f"{STYLE}Intimate macro close-up on a single velvety scarlet poppy petal edged with three glistening dew drops. "
            "Lili keeps her brown leather backpack FIRMLY strapped behind her back clearly visible on the left throughout the "
            "entire landing, SEPARATE from the small woven wicker pollen basket held in front of her paws. She decelerates "
            "hovering gently, touches down softly right onto the crimson petal edge; the red petal visibly bends and bobs "
            "downward under her tiny weight while the dew drops shift slightly toward the tip, and her translucent wings "
            "fold relaxed behind her as she smiles happily with a gentle blink. "
            "Audio: delicate wing deceleration, soft papery petal landing tap, faint meadow breeze."
        ),
    },
    {
        "id": "TF03_lili_worry_cu",
        "first": KF_DIR / "TF03_lili_worry_cu_start.png",
        "last": None,
        "seed": 14941,
        "prompt": (
            f"{STYLE}Emotional intimate close-up of Lili hovering softly beside a quiet sunlit creek bank, blurred willow "
            "foliage and rippling water behind. Holding her woven wicker pollen basket close to her chest, her single pink "
            "hat flower firmly on the left, Lili gazes down to the right with genuine worry and tender empathy: she blinks "
            "slowly, breathes softly, tilts her head with concern as her curved antennae droop slightly, tiny mouth gently "
            "parted in quiet compassion. Audio: hushed rippling brook, calm soft wing hover, faint willow breeze."
        ),
    },
    {
        "id": "TF04_flower_weak_cu",
        "first": KF_DIR / "TF04_flower_weak_cu_start.png",
        "last": None,
        "seed": 14957,
        "prompt": (
            f"{STYLE}Quiet emotional two-shot by the misty willow creek bank, matching exact characters and matte gouache style. "
            "On the right, the fragile drooping pale dusty-pink wildflower sighs weakly, gently trembling on its bent green stem "
            "in the cool breeze and faintly opening and closing its mouth as if speaking softly about its fatigue, sleepy eyes "
            "blinking slowly. On the left, Lili hovers gently holding her wicker pollen basket with her single pink hat flower "
            "fixed firmly on the left and brown backpack strapped behind her, listening attentively with worried tender eyes, "
            "soft slow blink and slight head tilt of compassion. Audio: soft gentle creek water, tender faint petal rustle."
        ),
    },
    {
        "id": "TF06_pollen_mid",
        "first": V14_KF / "P06_organic_healing_start.png",
        "last": KF_DIR / "TF06_pollen_mid_end.png",
        "seed": 14973,
        "prompt": (
            f"{STYLE}Quiet mossy creek-bank close-up in natural soft afternoon daylight, NO bright flash or neon glow. "
            "Lili hovers tenderly on the left holding her woven wicker basket and gently sprinkles matte golden pollen specks "
            "downward onto the drooping pink wildflower on the right. As the real pollen specks drift softly onto its petals, "
            "the flower begins waking up organically: its bent green stem lifts halfway upward into a softer gentle curve, "
            "its drooping leaves slowly begin unfolding outward, and its dusty-pink petals soften and open halfway with "
            "sleepy eyes opening slowly in quiet relief. "
            "Audio: soft dusting pollen sprinkle, delicate papery petal unfurling, gentle rippling creek water."
        ),
    },
    {
        "id": "TF09_flower_thanks_cu",
        "first": KF_DIR / "TF09_flower_thanks_cu_start.png",
        "last": None,
        "seed": 14989,
        "prompt": (
            f"{STYLE}Warm sunlit reverse close-up of the healed rosy-pink wildflower standing tall and vigorous by the brook, "
            "NO bee in frame. The joyful flower nods gently toward the left off-camera with genuine gratitude, blinking warm "
            "sparkling dark eyes, smiling and speaking softly with relieved happiness as its rosy petals sway lightly in the "
            "golden afternoon breeze and tiny pollen specks rest naturally on a petal. "
            "Audio: gentle cheerful meadow breeze, soft rippling creek water, delicate warm petal sway."
        ),
    },
    {
        "id": "TF10_lili_tender_smile",
        "first": KF_DIR / "TF10_lili_tender_smile_start.png",
        "last": None,
        "seed": 15007,
        "prompt": (
            f"{STYLE}Warm contemplative close-up of Lili hovering peacefully by the sunlit creek bank, dappled willow light "
            "and softly rippling brook behind. Holding her woven wicker basket, her single pink hat flower fixed firmly on "
            "the left, Lili smiles with quiet heartfelt tenderness and gentle pride, blinking warmly, her antennae perking "
            "softly as her translucent wings beat calmly in a peaceful closing breath. "
            "Audio: peaceful creek water murmuring, soft golden meadow breeze, gentle tender wing hum."
        ),
    },
]


def upload_image(path: Path) -> str:
    boundary = f"----V141H3{uuid.uuid4().hex}"
    data = path.read_bytes()
    body = b"".join([
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"type\"\r\n\r\ninput\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{path.name}\"\r\nContent-Type: image/png\r\n\r\n".encode(),
        data,
        f"\r\n--{boundary}--\r\n".encode(),
    ])
    req = urllib.request.Request(f"{COMFY_URL}/upload/image", data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode())["name"]


def free_comfy_memory(unload: bool = True) -> None:
    try:
        req = urllib.request.Request(f"{COMFY_URL}/free", data=json.dumps({"unload_models": unload, "free_memory": True}).encode(), headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(req, timeout=30).read()
    except Exception:
        pass


def build_h3_wf(prompt: str, first_up: str, last_up: str | None, seed: int, prefix: str, length: int = 56, steps: int = 20) -> dict:
    i2v_inputs: dict = {
        "clip": ["3", 0], "vae": ["4", 0], "first_frame": ["1", 0],
        "prompt": prompt, "width": 672, "height": 384, "length": length,
    }
    wf: dict = {
        "1": {"class_type": "LoadImage", "inputs": {"image": first_up}},
        "2": {"class_type": "UNETLoader", "inputs": {"unet_name": "minimax_h3_fl2va_pruned_int8_convrot.safetensors", "weight_dtype": "default"}},
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors", "type": "minimax", "device": "default"}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_h3_video_vae_int8_convrot.safetensors"}},
        "5": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_h3_audio_vae_fp32.safetensors"}},
        "6": {"class_type": "MiniMaxH3ImageToVideo", "inputs": i2v_inputs},
        "7": {"class_type": "BasicGuider", "inputs": {"model": ["2", 0], "conditioning": ["6", 0]}},
        "8": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "res_multistep"}},
        "9": {"class_type": "BasicScheduler", "inputs": {"model": ["2", 0], "scheduler": "simple", "steps": steps, "denoise": 1.0}},
        "10": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "11": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["10", 0], "guider": ["7", 0], "sampler": ["8", 0], "sigmas": ["9", 0], "latent_image": ["6", 1]}},
        "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["4", 0]}},
        "13": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["11", 0], "vae": ["5", 0]}},
        "14": {"class_type": "CreateVideo", "inputs": {"images": ["12", 0], "audio": ["13", 0], "fps": 24}},
        "15": {"class_type": "SaveVideo", "inputs": {"video": ["14", 0], "filename_prefix": f"video/{prefix}", "format": "auto", "format.codec": "auto"}},
    }
    if last_up:
        wf["16"] = {"class_type": "LoadImage", "inputs": {"image": last_up}}
        i2v_inputs["last_frame"] = ["16", 0]
    return wf


def run_job(wf: dict, dest: Path) -> float:
    t0 = time.time()
    payload = json.dumps({"prompt": wf, "client_id": f"v141h3-{uuid.uuid4().hex[:8]}"}).encode()
    req = urllib.request.Request(f"{COMFY_URL}/prompt", data=payload, headers={"Content-Type": "application/json"}, method="POST")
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
                raise RuntimeError(f"ComfyUI error on {dest.name}: {json.dumps(st)}")
            if st.get("completed") or st.get("status_str") == "success":
                outputs = entry["outputs"]["15"]
                vid_info = None
                for key in ("videos", "gifs", "images"):
                    if key in outputs and outputs[key]:
                        vid_info = outputs[key][0]
                        break
                if not vid_info:
                    raise RuntimeError(f"No video output: {outputs}")
                params = urllib.parse.urlencode({"filename": vid_info["filename"], "subfolder": vid_info.get("subfolder", ""), "type": vid_info.get("type", "output")})
                with urllib.request.urlopen(f"{COMFY_URL}/view?{params}", timeout=120) as r2:
                    dest.write_bytes(r2.read())
                return time.time() - t0
        time.sleep(5.0)


def make_strip(mp4: Path, out_jpg: Path) -> None:
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(mp4),
        "-vf", "fps=4,scale=480:-1,tile=4x3:margin=4:padding=4:color=0x1c1916",
        "-frames:v", "1", "-q:v", "2", str(out_jpg),
    ], check=True)


def save_ckpt(data: dict) -> None:
    tmp = CKPT_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(CKPT_PATH)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", nargs="*", help="Subset of shot ids")
    args = ap.parse_args()

    ckpt = json.loads(CKPT_PATH.read_text(encoding="utf-8")) if CKPT_PATH.exists() else {"shots": {}}
    targets = [s for s in SHOTS if not args.shots or s["id"] in args.shots]
    t_all = time.time()

    for idx, s in enumerate(targets, 1):
        sid = s["id"]
        dest = OUT_DIR / f"{sid}.mp4"
        strip = QA_DIR / f"{sid}_strip.jpg"
        if dest.exists() and dest.stat().st_size > 100_000 and ckpt["shots"].get(sid, {}).get("done"):
            print(f"[SKIP] {sid}.mp4", flush=True)
            continue
        if not s["first"].exists():
            raise FileNotFoundError(f"Missing first keyframe: {s['first']}")
        if s["last"] is not None and not s["last"].exists():
            raise FileNotFoundError(f"Missing last keyframe: {s['last']}")

        mode = "FL2VA" if s["last"] else "I2V"
        print(f"[{idx}/{len(targets)}] {sid} ({mode}, 56f, 20 steps, seed={s['seed']})...", flush=True)
        free_comfy_memory(unload=True)
        first_up = upload_image(s["first"])
        last_up = upload_image(s["last"]) if s["last"] else None
        wf = build_h3_wf(s["prompt"], first_up, last_up, s["seed"], f"v141_{sid}", length=56, steps=20)
        (WF_DIR / f"wf_{sid}.json").write_text(json.dumps(wf, indent=2), encoding="utf-8")

        dt = run_job(wf, dest)
        make_strip(dest, strip)
        ckpt["shots"][sid] = {
            "done": True, "mode": mode.lower(), "seed": s["seed"], "length": 56, "steps": 20,
            "bytes": dest.stat().st_size, "elapsed_s": round(dt, 1), "strip": str(strip),
        }
        save_ckpt(ckpt)
        print(f"    -> saved {dest.name} ({dest.stat().st_size/1e6:.2f} MB) in {dt/60:.1f} min", flush=True)
        free_comfy_memory(unload=False)

    free_comfy_memory(unload=True)
    print(f"ALL {len(targets)} V14.1 SHOTS DONE in {(time.time()-t_all)/60:.1f} min!", flush=True)


if __name__ == "__main__":
    main()
