#!/usr/bin/env python3
"""
animate_minimax_v14.py — True Painted 2D Animation Generator (MiniMax H3 FL2VA, 20 steps).

Animates the 6 approved V14 pilot shots:
  - FL2VA shots (first_frame + last_frame): P01_dawn_wake, P04_poppy_landing, P06_organic_healing
  - I2V shots (first_frame):                P02_dawn_departure, P03_poppy_flight, P05_tired_empathy

Zero procedural SVG puppets. Zero PNG sliding. Native audio preserved inside H3 MP4s.
Creates a 4x3 frame strip per shot for mandatory human/director visual review.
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
V14_DIR = Path(__file__).resolve().parent
KF_DIR = V14_DIR / "keyframes"
WF_DIR = V14_DIR / "workflows"
OUT_DIR = V14_DIR / "clips_h3"
QA_DIR = V14_DIR / "qa"
CKPT_PATH = V14_DIR / "minimax_v14_checkpoint.json"

for d in (WF_DIR, OUT_DIR, QA_DIR):
    d.mkdir(parents=True, exist_ok=True)

LILI_DESC = (
    "Lili, the exact tiny round chibi cartoon honeybee (NOT a human child, NO human hair, NO human ears: "
    "round yellow-and-black striped body, fluffy cream fur collar, warm dark brown eyes, curved black antennae, "
    "straw sun hat with pink five-petal flower, translucent veined blue-white wings, tiny brown leather backpack)"
)

STYLE_PREFIX = (
    "Hand-painted 2D traditional Japanese theatrical cel animation film, matte gouache and watercolor background, "
    "soft warm sepia-brown hand-inked contours, flat two-tone cel shading, subtle paper grain, natural lighting, "
    "organic fluid character acting with real weight, inertia, anticipation, and follow-through. "
    "Keep character identity and painting style 100% consistent. NO 3D, NO CGI, NO plastic gloss, NO glow flash, "
    "NO text, NO subtitles, NO human hair, NO human ears. "
)

MOTION_PROMPTS = {
    "P01_dawn_wake": (
        f"{STYLE_PREFIX}Cozy carved wooden beehive bedroom at golden sunrise. "
        f"{LILI_DESC} (with her straw hat resting beside her on the sage-green leaf blanket) wakes up softly: "
        "her closed sleepy eyes blink open warmly toward the golden sunlight streaming through the round window, "
        "she sits up stretching both tiny paws overhead in a genuine natural morning stretch, breathing deeply with "
        "a peaceful joyful smile as her wings gently perk open and golden dust motes drift slowly in the sunbeams. "
        "Audio: quiet cozy wooden room morning ambience, soft bird chirping far outside, gentle rustle of leaf blanket."
    ),
    "P02_dawn_departure": (
        f"{STYLE_PREFIX}Golden sunrise framing the carved-wood beehive window overlooking misty lavender hills. "
        f"{LILI_DESC} stands poised on the sunlit windowsill, takes a tiny breath bending gently downward in anticipation, "
        "her curved antennae perking up excitedly, then lifts off smoothly into the warm morning breeze with fluttering "
        "translucent wings, flying out toward the sunlit valley as distant clouds and wild grass sway gently. "
        "Audio: fresh morning meadow breeze, soft gentle wing flutter lifting off, distant morning birds."
    ),
    "P03_poppy_flight": (
        f"{STYLE_PREFIX}Dramatic low bee-eye macroscopic shot inside a towering sunlit scarlet poppy field. "
        f"{LILI_DESC} glides gracefully forward in a curved arc between the giant translucent red poppy petals and "
        "fuzzy dew-dotted green stems, banking naturally with real momentum and wing inertia while the massive red "
        "petals and tall grass sway softly in the warm morning draft and tiny dew drops catch the golden backlight. "
        "Audio: soft breeze rushing past towering petals, warm gentle buzzing wing murmur, meadow morning stillness."
    ),
    "P04_poppy_landing": (
        f"{STYLE_PREFIX}Intimate macro close-up on a single velvety scarlet poppy petal edged with glistening dew drops. "
        f"{LILI_DESC} holding her small woven wicker pollen basket decelerates hovering carefully above the petal edge, "
        "lowers her feet gently and touches down right on the crimson petal; the red petal visibly bends and bobs downward "
        "under her tiny weight, two dew drops slide slightly toward the tip, and her translucent wings fold softly as she "
        "steadies herself with a happy warm smile and gentle blink. "
        "Audio: delicate wing deceleration, tiny soft tap landing on papery petal, faint meadow breeze."
    ),
    "P05_tired_empathy": (
        f"{STYLE_PREFIX}Quiet poetic creek-bank meadow with rippling shallow brook and misty distant willows. "
        f"{LILI_DESC} holding her woven wicker basket filled with golden pollen hovers softly closer toward the drooping "
        "pale-pink tired wildflower bending low toward the grass. The tired flower sighs weakly blinking sleepy eyes and "
        "swaying faintly; Lili tilts her head with sincere tenderness and concern, antennae drooping softly with empathy "
        "as cool water ripples quietly and grass blades bend gently in the calm breeze. "
        "Audio: soft rippling creek brook, hushed gentle breeze through willow grass, calm delicate wing hover."
    ),
    "P06_organic_healing": (
        f"{STYLE_PREFIX}Quiet mossy creek-bank close-up in natural soft afternoon daylight, NO bright flash or neon glow. "
        f"{LILI_DESC} hovers tenderly on the left holding her woven wicker basket and gently sprinkles matte golden pollen "
        "specks downward onto the drooping tired pink wildflower on the right. As the real pollen specks touch it, the "
        "flower physically straightens its bent green stem upward fibre by fibre, unfurls its leaves crisply, and opens "
        "its rosy-pink petals wide into a joyful smiling healthy bloom looking gratefully at Lili, while Lili smiles warmly "
        "with relieved happiness. "
        "Audio: gentle creek water, delicate papery petal unfurling rustle, soft dusting sprinkle, warm tender wing murmur."
    ),
}


def upload_image(path: Path) -> str:
    boundary = f"----V14H3{uuid.uuid4().hex}"
    data = path.read_bytes()
    body = b"".join([
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"type\"\r\n\r\ninput\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{path.name}\"\r\nContent-Type: image/png\r\n\r\n".encode(),
        data,
        f"\r\n--{boundary}--\r\n".encode(),
    ])
    req = urllib.request.Request(
        f"{COMFY_URL}/upload/image",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode())["name"]


def free_comfy_memory(unload: bool = True) -> None:
    try:
        req = urllib.request.Request(
            f"{COMFY_URL}/free",
            data=json.dumps({"unload_models": unload, "free_memory": True}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=30).read()
    except Exception:
        pass


def build_h3_workflow(
    prompt: str,
    first_name: str,
    last_name: str | None,
    seed: int,
    prefix: str,
    width: int = 672,
    height: int = 384,
    length: int = 73,
    steps: int = 20,
) -> dict:
    i2v_inputs: dict = {
        "clip": ["3", 0],
        "vae": ["4", 0],
        "first_frame": ["1", 0],
        "prompt": prompt,
        "width": width,
        "height": height,
        "length": length,
    }
    wf: dict = {
        "1": {"class_type": "LoadImage", "inputs": {"image": first_name}},
        "2": {"class_type": "UNETLoader", "inputs": {"unet_name": "minimax_h3_fl2va_pruned_int8_convrot.safetensors", "weight_dtype": "default"}},
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors", "type": "minimax", "device": "default"}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_h3_video_vae_int8_convrot.safetensors"}},
        "5": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_h3_audio_vae_fp32.safetensors"}},
        "6": {"class_type": "MiniMaxH3ImageToVideo", "inputs": i2v_inputs},
        "7": {"class_type": "BasicGuider", "inputs": {"model": ["2", 0], "conditioning": ["6", 0]}},
        "8": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "res_multistep"}},
        "9": {"class_type": "BasicScheduler", "inputs": {"model": ["2", 0], "scheduler": "simple", "steps": steps, "denoise": 1.0}},
        "10": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "11": {
            "class_type": "SamplerCustomAdvanced",
            "inputs": {"noise": ["10", 0], "guider": ["7", 0], "sampler": ["8", 0], "sigmas": ["9", 0], "latent_image": ["6", 1]},
        },
        "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["4", 0]}},
        "13": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["11", 0], "vae": ["5", 0]}},
        "14": {"class_type": "CreateVideo", "inputs": {"images": ["12", 0], "audio": ["13", 0], "fps": 24}},
        "15": {"class_type": "SaveVideo", "inputs": {"video": ["14", 0], "filename_prefix": f"video/{prefix}", "format": "auto", "format.codec": "auto"}},
    }
    if last_name:
        wf["16"] = {"class_type": "LoadImage", "inputs": {"image": last_name}}
        i2v_inputs["last_frame"] = ["16", 0]
    return wf


def run_video_job(wf: dict, dest: Path) -> float:
    t0 = time.time()
    payload = json.dumps({"prompt": wf, "client_id": f"v14h3-{uuid.uuid4().hex[:8]}"}).encode()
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
                raise RuntimeError(f"ComfyUI error on {dest.name}: {json.dumps(st)}")
            if st.get("completed") or st.get("status_str") == "success":
                outputs = entry["outputs"]["15"]
                vid_info = None
                for key in ("videos", "gifs", "images"):
                    if key in outputs and outputs[key]:
                        vid_info = outputs[key][0]
                        break
                if vid_info is None:
                    raise RuntimeError(f"No video output found in node 15: {outputs}")
                params = urllib.parse.urlencode({
                    "filename": vid_info["filename"],
                    "subfolder": vid_info.get("subfolder", ""),
                    "type": vid_info.get("type", "output"),
                })
                with urllib.request.urlopen(f"{COMFY_URL}/view?{params}", timeout=120) as r2:
                    dest.write_bytes(r2.read())
                return time.time() - t0
        time.sleep(5.0)


def make_strip(mp4: Path, out_jpg: Path) -> None:
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(mp4),
        "-vf", "fps=4,scale=480:-1,tile=4x3:margin=4:padding=4:color=0x1c1916",
        "-frames:v", "1", "-q:v", "2",
        str(out_jpg),
    ]
    subprocess.run(cmd, check=True)


def save_ckpt(data: dict) -> None:
    tmp = CKPT_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(CKPT_PATH)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--shots", nargs="*", help="Optional subset of shot_ids")
    parser.add_argument("--length", type=int, default=56, help="17k+5 grid: 56 (~2.3s, proven 12.7m/shot on RX 6700 XT)")
    parser.add_argument("--steps", type=int, default=20)
    args = parser.parse_args()

    sb = json.loads((V14_DIR / "PILOT_STORYBOARD_V14.json").read_text(encoding="utf-8"))
    ckpt = json.loads(CKPT_PATH.read_text(encoding="utf-8")) if CKPT_PATH.exists() else {"shots": {}}

    targets = [s for s in sb["shots"] if not args.shots or s["shot_id"] in args.shots]
    t_all = time.time()

    for idx, shot in enumerate(targets, 1):
        sid = shot["shot_id"]
        dest = OUT_DIR / f"{sid}.mp4"
        strip = QA_DIR / f"{sid}_strip.jpg"
        if dest.exists() and dest.stat().st_size > 100_000 and ckpt["shots"].get(sid, {}).get("done"):
            print(f"[SKIP] {sid}.mp4 already done.", flush=True)
            continue

        start_png = KF_DIR / f"{sid}_start.png"
        if not start_png.exists():
            raise FileNotFoundError(f"Missing start keyframe: {start_png}")
        end_png = KF_DIR / f"{sid}_end.png"
        use_fl2va = shot.get("mode") == "fl2va" and end_png.exists()

        print(f"[{idx}/{len(targets)}] {sid} (mode={'FL2VA' if use_fl2va else 'I2V'}, {args.length}f, {args.steps} steps)...", flush=True)
        free_comfy_memory(unload=True)
        first_up = upload_image(start_png)
        last_up = upload_image(end_png) if use_fl2va else None

        wf = build_h3_workflow(
            prompt=MOTION_PROMPTS[sid],
            first_name=first_up,
            last_name=last_up,
            seed=14900 + idx * 31,
            prefix=f"v14_{sid}",
            width=672,
            height=384,
            length=args.length,
            steps=args.steps,
        )
        (WF_DIR / f"wf_{sid}.json").write_text(json.dumps(wf, indent=2), encoding="utf-8")

        dt = run_video_job(wf, dest)
        make_strip(dest, strip)
        ckpt["shots"][sid] = {
            "done": True,
            "mode": "fl2va" if use_fl2va else "i2v",
            "length": args.length,
            "steps": args.steps,
            "bytes": dest.stat().st_size,
            "elapsed_s": round(dt, 1),
            "strip": str(strip),
        }
        save_ckpt(ckpt)
        print(f"    -> saved {dest.name} ({dest.stat().st_size/1e6:.2f} MB) in {dt/60:.1f} min | strip={strip.name}", flush=True)
        free_comfy_memory(unload=False)

    print(f"ALL PILOT SHOTS DONE in {(time.time() - t_all)/60:.1f} min!", flush=True)


if __name__ == "__main__":
    main()
