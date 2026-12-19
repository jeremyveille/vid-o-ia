"""
generate_full_film_assets.py — Generate all HD canonical actors (4x-UltraSharp) and the
7 surgical Qwen-Image 2.1 Turbo (8 steps) lip-sync & blink edits needed to render ALL
10 chapters of L'Abeille Voyageuse in Modern 2D Anime Multi-Voice 1080p!

Preserves 100% canonical Lili l'abeille (lili_fly, lili_pollen, lili_lantern) and
canonical supporting cast (bee_friend, butterfly_orange, butterfly_purple).
Tries CLIPLoader device='default' (fast GPU/DynamicVRAM) first with automatic fallback to 'cpu'.
"""
import json
import shutil
import time
import uuid
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

COMFY_URL = "http://127.0.0.1:8188"
PROJECT_DIR = Path(r"C:\Users\jerem\vidéo ia\abeille-voyageuse")
ACTORS_DIR = PROJECT_DIR / "assets" / "actors"
BGS_DIR = PROJECT_DIR / "assets" / "bgs"
PILOT_DIR = PROJECT_DIR / "assets" / "pilot_ch06"
OUT_DIR = PROJECT_DIR / "assets" / "anime_2d"
OUT_DIR.mkdir(parents=True, exist_ok=True)

TURBO_SIGMAS = "1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568, 0"
NEG = "human child, human hair, human ears, human nose, 3D render, CGI, photorealistic, blurry, text, watermark, extra limbs"


def pad_actor_square(src: Path, size: int = 768) -> tuple[Image.Image, Image.Image]:
    im = Image.open(src).convert("RGBA")
    max_inner = int(size * 0.86)
    im.thumbnail((max_inner, max_inner), Image.Resampling.LANCZOS)
    rgba = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ox = (size - im.width) // 2
    oy = (size - im.height) // 2
    rgba.paste(im, (ox, oy), im)
    white = Image.new("RGB", (size, size), (255, 255, 255))
    white.paste(rgba, (0, 0), rgba)
    return rgba, white


def upload_image(path: Path) -> str:
    boundary = f"----QwenFilm{uuid.uuid4().hex}"
    data = path.read_bytes()
    ctype = "image/jpeg" if path.suffix.lower() in (".jpg", ".jpeg") else "image/png"
    body = b"".join([
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"type\"\r\n\r\ninput\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{path.name}\"\r\nContent-Type: {ctype}\r\n\r\n".encode(),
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


def run_job(wf: dict, dest: Path, save_node_id: str = "9") -> float:
    t0 = time.time()
    payload = json.dumps({"prompt": wf, "client_id": f"film-{uuid.uuid4().hex[:8]}"}).encode()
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
                img_info = entry["outputs"][save_node_id]["images"][0]
                params = urllib.parse.urlencode({
                    "filename": img_info["filename"],
                    "subfolder": img_info.get("subfolder", ""),
                    "type": img_info.get("type", "output"),
                })
                with urllib.request.urlopen(f"{COMFY_URL}/view?{params}", timeout=60) as r2:
                    dest.write_bytes(r2.read())
                return time.time() - t0
        time.sleep(2.0)


def free_comfy_cache(unload: bool = False) -> None:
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


def upscale_actor_hd(src_rgba: Path, out_rgba: Path, target_size: int) -> None:
    if out_rgba.exists() and out_rgba.stat().st_size > 100_000:
        print(f"[SKIP] {out_rgba.name} already exists.", flush=True)
        return
    rgba_sq, white_sq = pad_actor_square(src_rgba, size=768)
    tmp_in = OUT_DIR / f"_tmp_{out_rgba.stem}_in.png"
    tmp_up = OUT_DIR / f"_tmp_{out_rgba.stem}_up.png"
    white_sq.save(tmp_in)
    up_name = upload_image(tmp_in)

    wf = {
        "1": {"class_type": "LoadImage", "inputs": {"image": up_name}},
        "2": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": "4x-UltraSharp.pth"}},
        "3": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["2", 0], "image": ["1", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["3", 0], "filename_prefix": f"film_up_{out_rgba.stem}"}},
    }
    print(f"[UPSCALE] {src_rgba.name} -> {out_rgba.name} ({target_size}x{target_size})...", flush=True)
    dt = run_job(wf, tmp_up)
    up_rgb = Image.open(tmp_up).convert("RGB").resize((target_size, target_size), Image.Resampling.LANCZOS)
    alpha_hd = rgba_sq.split()[3].resize((target_size, target_size), Image.Resampling.LANCZOS)
    rgb_arr = np.array(up_rgb, dtype=np.float32) / 255.0
    a_arr = np.clip((np.array(alpha_hd, dtype=np.float32) / 255.0 - 0.04) / 0.96, 0.0, 1.0)
    fringe = (a_arr > 0.05) & (a_arr < 0.95)
    for ch in range(3):
        c = rgb_arr[:, :, ch]
        recovered = np.clip((c - (1.0 - a_arr)) / np.maximum(a_arr, 0.15), 0.0, 1.0)
        rgb_arr[:, :, ch] = np.where(fringe, recovered * 0.75 + c * 0.25, c)
    out_arr = np.dstack([
        np.clip(rgb_arr * 255.0 + 0.5, 0, 255).astype(np.uint8),
        np.clip(a_arr * 255.0 + 0.5, 0, 255).astype(np.uint8),
    ])
    Image.fromarray(out_arr, mode="RGBA").save(out_rgba)
    tmp_in.unlink(missing_ok=True)
    tmp_up.unlink(missing_ok=True)
    print(f"    -> Saved {out_rgba.name} ({out_rgba.stat().st_size/1e6:.2f} MB) in {dt:.1f}s", flush=True)


def build_turbo_edit_workflow(prompt: str, width: int, height: int, seed: int, prefix: str, ref_name: str, clip_device: str = "default") -> dict:
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "qwen_image_2.1_turbo_int8_convrot.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "QwenImage21Cache", "inputs": {"model": ["1", 0], "device": "gpu", "dtype": "int8"}},
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_8b_int8_convrot.safetensors", "type": "qwen_image", "device": clip_device}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_image_2.1_vae_bf16.safetensors"}},
        "21": {"class_type": "LoadImage", "inputs": {"image": ref_name}},
        "5": {
            "class_type": "TextEncodeQwenImage21",
            "inputs": {
                "clip": ["3", 0],
                "vae": ["4", 0],
                "images.image_1": ["21", 0],
                "prompt": prompt,
                "negative_prompt": NEG,
                "resolution": 1024,
            },
        },
        "6": {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "10": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "11": {"class_type": "CFGGuider", "inputs": {"model": ["2", 0], "positive": ["5", 0], "negative": ["5", 1], "cfg": 1.0}},
        "12": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "13": {"class_type": "ManualSigmas", "inputs": {"sigmas": TURBO_SIGMAS}},
        "7": {
            "class_type": "SamplerCustomAdvanced",
            "inputs": {
                "noise": ["10", 0],
                "guider": ["11", 0],
                "sampler": ["12", 0],
                "sigmas": ["13", 0],
                "latent_image": ["6", 0],
            },
        },
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["4", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": prefix}},
    }


def main() -> None:
    t_all = time.time()

    # 1. Reuse existing lili_fly_hd if available & upscale remaining canonical actors
    fly_dst = OUT_DIR / "lili_fly_hd_talk.png"
    if not fly_dst.exists() and (PILOT_DIR / "lili_fly_hd.png").exists():
        shutil.copy2(PILOT_DIR / "lili_fly_hd.png", fly_dst)
        print("[COPY] Reused lili_fly_hd.png -> lili_fly_hd_talk.png", flush=True)
    else:
        upscale_actor_hd(ACTORS_DIR / "lili_fly.png", fly_dst, target_size=1536)

    upscale_actor_hd(ACTORS_DIR / "lili_lantern.png", OUT_DIR / "lili_lantern_hd_talk.png", target_size=1536)
    upscale_actor_hd(ACTORS_DIR / "bee_friend.png", OUT_DIR / "bee_friend_hd.png", target_size=1024)
    upscale_actor_hd(ACTORS_DIR / "butterfly_orange.png", OUT_DIR / "butterfly_orange_hd.png", target_size=1024)
    upscale_actor_hd(ACTORS_DIR / "butterfly_purple.png", OUT_DIR / "butterfly_purple_hd_talk.png", target_size=1024)
    free_comfy_cache(unload=True)

    # Prepare square white-bg reference images for the actor expression edits
    refs = {}
    for actor_key, src_name in [
        ("lili_fly", "lili_fly.png"),
        ("lili_lantern", "lili_lantern.png"),
        ("butterfly_purple", "butterfly_purple.png"),
    ]:
        _, white_sq = pad_actor_square(ACTORS_DIR / src_name, size=768)
        rp = OUT_DIR / f"{actor_key}_sq_ref.png"
        white_sq.save(rp)
        refs[actor_key] = rp

    # Prepare 1280x720 clean PNG copies of bg_03 and bg_05 for Qwen Edit
    for bg_key, bg_file in [("bg_03", "bg_03.jpg"), ("bg_05", "bg_05.jpg")]:
        im = Image.open(BGS_DIR / bg_file).convert("RGB").resize((1280, 720), Image.Resampling.LANCZOS)
        rp = OUT_DIR / f"{bg_key}_ref_720p.png"
        im.save(rp)
        refs[bg_key] = rp

    # 2. The 7 surgical Qwen-Image 2.1 Turbo 8-step edits covering ALL 9 remaining chapters!
    jobs = [
        {
            "file": "lili_fly_edit_closed.png",
            "ref_path": refs["lili_fly"],
            "w": 768, "h": 768, "seed": 8001,
            "prompt": (
                "Keep the entire cute round yellow cartoon honeybee character, straw sunhat with pink flower, "
                "curved antennae, big sparkling dark brown eyes, rosy cheeks, fluffy cream neck ruff, black-and-yellow striped bee body, "
                "translucent wings, brown explorer backpack, outstretched paws, hand-drawn 2D cartoon style, and pure solid white background "
                "100% identical to the input image. "
                "Only change the honeybee's mouth: close her open red-pink mouth completely into a gentle, sweet, cheerful closed-mouth curved smile line "
                "drawn in dark brown ink on her smooth round golden-yellow bee face. Preserve exact pixel alignment everywhere else."
            ),
        },
        {
            "file": "lili_fly_edit_blink.png",
            "ref_path": refs["lili_fly"],
            "w": 768, "h": 768, "seed": 8002,
            "prompt": (
                "Keep the entire cute round yellow cartoon honeybee character, straw sunhat with pink flower, "
                "curved antennae, rosy cheeks, fluffy cream neck ruff, black-and-yellow striped bee body, "
                "translucent wings, brown explorer backpack, outstretched paws, hand-drawn 2D cartoon style, and pure solid white background "
                "100% identical to the input image. "
                "Only change the honeybee's eyes and mouth: close both of her big eyes into warm joyful upward-curved happy cartoon blinking eyelids "
                "in dark brown ink, and close her mouth into a gentle sweet closed-mouth curved smile line. Preserve exact pixel alignment everywhere else."
            ),
        },
        {
            "file": "lili_lantern_edit_closed.png",
            "ref_path": refs["lili_lantern"],
            "w": 768, "h": 768, "seed": 8003,
            "prompt": (
                "Keep the entire cute round yellow cartoon honeybee character holding the glowing golden lantern, straw sunhat with pink flower, "
                "curved antennae, big sparkling dark brown eyes, rosy cheeks, fluffy cream neck ruff, black-and-yellow striped bee body, "
                "translucent wings, brown explorer backpack, hand-drawn 2D cartoon style, and pure solid white background "
                "100% identical to the input image. "
                "Only change the honeybee's mouth: close her open mouth completely into a gentle, peaceful, dreamy closed-mouth curved smile line "
                "drawn in dark brown ink on her round golden-yellow bee face. Preserve exact pixel alignment everywhere else."
            ),
        },
        {
            "file": "lili_lantern_edit_blink.png",
            "ref_path": refs["lili_lantern"],
            "w": 768, "h": 768, "seed": 8004,
            "prompt": (
                "Keep the entire cute round yellow cartoon honeybee character holding the glowing golden lantern, straw sunhat with pink flower, "
                "curved antennae, rosy cheeks, fluffy cream neck ruff, black-and-yellow striped bee body, "
                "translucent wings, brown explorer backpack, hand-drawn 2D cartoon style, and pure solid white background "
                "100% identical to the input image. "
                "Only change the honeybee's eyes and mouth: close both of her big eyes into peaceful, serene happy blinking eyelids "
                "in dark brown ink, and close her mouth into a gentle peaceful closed-mouth curved smile line. Preserve exact pixel alignment everywhere else."
            ),
        },
        {
            "file": "butterfly_purple_edit_closed.png",
            "ref_path": refs["butterfly_purple"],
            "w": 768, "h": 768, "seed": 8005,
            "prompt": (
                "Keep the entire cute fluffy lavender-purple cartoon butterfly character, large patterned lavender wings, curved antennae, "
                "big sparkling brown eyes, rosy cheeks, tiny paws, hand-drawn 2D cartoon style, and pure solid white background "
                "100% identical to the input image. "
                "Only change the butterfly's mouth: close its open mouth into a gentle, grateful, sweet closed-mouth curved smile line "
                "drawn in dark brown ink on its lavender face. Preserve exact pixel alignment everywhere else."
            ),
        },
        {
            "file": "bg_03_poppies_talk.png",
            "ref_path": refs["bg_03"],
            "w": 1280, "h": 720, "seed": 8006,
            "prompt": (
                "Keep the entire sunlit red poppy meadow, sky, distant hills, lighting, stems, petals, leaves, eyes, and art style "
                "100% identical to the input image. "
                "Only change the mouths of the cute smiling red poppy flowers in the foreground (center-left and center): "
                "open their cute drawn cartoon mouths into joyful, laughing, enthusiastic speaking open smiles as they giggle warmly. "
                "Preserve exact pixel alignment, colors, and lighting everywhere else."
            ),
        },
        {
            "file": "bg_05_tournesol_talk.png",
            "ref_path": refs["bg_05"],
            "w": 1280, "h": 720, "seed": 8007,
            "prompt": (
                "Keep the entire sunlit garden, pink roses, jam jar, grass, sky, golden sunflower petals, eyeglasses, eyebrows, eyes, "
                "white mustache, lighting, and painterly 2D art style 100% identical to the input image. "
                "Only change the giant wise old sunflower's mouth beneath his white mustache: open his mouth into a warm, kind, expressive "
                "grandfatherly speaking open smile as he shares wisdom gently. Preserve exact pixel alignment everywhere else."
            ),
        },
    ]

    uploaded: dict[str, str] = {}
    clip_device = "default"
    for idx, j in enumerate(jobs, 1):
        dest = OUT_DIR / j["file"]
        if dest.exists() and dest.stat().st_size > 50_000:
            print(f"[{idx}/{len(jobs)}] {dest.name} already exists, skipping.", flush=True)
            continue
        rp = j["ref_path"]
        if str(rp) not in uploaded:
            uploaded[str(rp)] = upload_image(rp)

        for attempt_dev in ([clip_device, "cpu"] if clip_device != "cpu" else ["cpu"]):
            wf = build_turbo_edit_workflow(
                prompt=j["prompt"],
                width=j["w"],
                height=j["h"],
                seed=j["seed"],
                prefix=f"film_{dest.stem}",
                ref_name=uploaded[str(rp)],
                clip_device=attempt_dev,
            )
            print(f"[{idx}/{len(jobs)}] Generating {dest.name} (Turbo 8 steps, clip_device={attempt_dev})...", flush=True)
            try:
                dt = run_job(wf, dest)
                free_comfy_cache(unload=False)
                print(f"    -> Saved {dest.name} ({dest.stat().st_size/1e6:.2f} MB) in {dt:.1f}s", flush=True)
                clip_device = attempt_dev
                break
            except Exception as exc:
                print(f"    [WARN] Failed with clip_device={attempt_dev}: {exc}", flush=True)
                free_comfy_cache(unload=True)
                if attempt_dev == "cpu":
                    raise

    print(f"ALL FULL-FILM HD & LIP-SYNC ASSETS READY in {(time.time()-t_all)/60:.1f} min!", flush=True)


if __name__ == "__main__":
    main()
