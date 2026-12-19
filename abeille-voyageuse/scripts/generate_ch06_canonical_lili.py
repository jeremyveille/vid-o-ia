"""
generate_ch06_canonical_lili.py — Generate canonical Lili l'abeille HD sprites,
expression edits (closed mouth, happy blink), and clean Shot 4 background (removing
the wrong human-faced bee character) via local ComfyUI using 4x-UltraSharp +
Qwen-Image 2.1 Turbo (8 steps).
"""
import json
import time
import uuid
import urllib.parse
import urllib.request
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

COMFY_URL = "http://127.0.0.1:8188"
PROJECT_DIR = Path(r"C:\Users\jerem\vidéo ia\abeille-voyageuse")
ACTORS_DIR = PROJECT_DIR / "assets" / "actors"
OUT_DIR = PROJECT_DIR / "assets" / "pilot_ch06"
OUT_DIR.mkdir(parents=True, exist_ok=True)

TURBO_SIGMAS = "1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568, 0"
NEG = "human child, human hair, human ears, human nose, boy, girl in bee costume, 3D render, CGI, photorealistic, blurry, text, watermark"


def pad_actor_square(src: Path, size: int = 768) -> tuple[Image.Image, Image.Image]:
    """Center RGBA actor inside a square canvas (size x size) returning (rgba, rgb_on_white)."""
    im = Image.open(src).convert("RGBA")
    # Preserve generous margin (~8% each side) so wings/antennae never clip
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
    boundary = f"----QwenLili{uuid.uuid4().hex}"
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


def run_job(wf: dict, dest: Path, save_node_id: str = "9") -> float:
    t0 = time.time()
    payload = json.dumps({"prompt": wf, "client_id": f"lili-{uuid.uuid4().hex[:8]}"}).encode()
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


def free_comfy_cache() -> None:
    try:
        req = urllib.request.Request(
            f"{COMFY_URL}/free",
            data=json.dumps({"unload_models": False, "free_memory": True}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=20).read()
    except Exception:
        pass


def upscale_actor_hd(src_rgba: Path, out_rgba: Path, target_size: int = 1536) -> None:
    """Upscale canonical RGBA actor cleanly via 4x-UltraSharp RGB + smooth Lanczos alpha."""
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
        "9": {"class_type": "SaveImage", "inputs": {"images": ["3", 0], "filename_prefix": f"up_{out_rgba.stem}"}},
    }
    print(f"[UPSCALE] {src_rgba.name} -> {out_rgba.name} (4x-UltraSharp -> {target_size}x{target_size})...", flush=True)
    dt = run_job(wf, tmp_up)
    up_rgb = Image.open(tmp_up).convert("RGB").resize((target_size, target_size), Image.Resampling.LANCZOS)
    alpha_hd = rgba_sq.split()[3].resize((target_size, target_size), Image.Resampling.LANCZOS)
    # Remove tiny white halo on semi-transparent outer edge via slight un-premultiply toward subject color
    rgb_arr = np.array(up_rgb, dtype=np.float32) / 255.0
    a_arr = np.array(alpha_hd, dtype=np.float32) / 255.0
    # Slight clean alpha threshold on ultra-faint edge
    a_arr = np.clip((a_arr - 0.04) / 0.96, 0.0, 1.0)
    # De-fringe white background matte on anti-aliased edge (0.05 < a < 0.95)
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


def build_turbo_edit_workflow(prompt: str, width: int, height: int, seed: int, prefix: str, ref_name: str) -> dict:
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "qwen_image_2.1_turbo_int8_convrot.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "QwenImage21Cache", "inputs": {"model": ["1", 0], "device": "gpu", "dtype": "int8"}},
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_8b_int8_convrot.safetensors", "type": "qwen_image", "device": "cpu"}},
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

    # 1. Prepare canonical square reference on pure white & upscale HD RGBA actors
    _, white_pollen = pad_actor_square(ACTORS_DIR / "lili_pollen.png", size=768)
    sq_ref_path = OUT_DIR / "lili_canonical_sq_ref.png"
    white_pollen.save(sq_ref_path)

    upscale_actor_hd(ACTORS_DIR / "lili_pollen.png", OUT_DIR / "lili_pollen_hd_talk.png", target_size=1536)
    upscale_actor_hd(ACTORS_DIR / "lili_fly.png", OUT_DIR / "lili_fly_hd.png", target_size=1536)

    # 2. Qwen-Image 2.1 Turbo 8-step surgical edits (only 3 fast jobs!)
    jobs = [
        {
            "file": "lili_pollen_edit_closed.png",
            "ref_path": sq_ref_path,
            "w": 768, "h": 768, "seed": 7001,
            "prompt": (
                "Keep the entire cute round yellow cartoon honeybee character, straw sunhat with pink flower, "
                "curved antennae, big sparkling dark brown eyes, rosy cheeks, fluffy cream neck ruff, black-and-yellow striped bee body, "
                "translucent wings, brown explorer backpack, woven pollen basket, paws, hand-drawn 2D cartoon style, and pure solid white background "
                "100% identical to the input image. "
                "Only change the honeybee's mouth: close her open red-pink mouth completely into a gentle, sweet, cheerful closed-mouth curved smile line "
                "drawn in dark brown ink on her smooth round golden-yellow bee face. Preserve exact pixel alignment everywhere else."
            ),
        },
        {
            "file": "lili_pollen_edit_blink.png",
            "ref_path": sq_ref_path,
            "w": 768, "h": 768, "seed": 7002,
            "prompt": (
                "Keep the entire cute round yellow cartoon honeybee character, straw sunhat with pink flower, "
                "curved antennae, rosy cheeks, fluffy cream neck ruff, black-and-yellow striped bee body, "
                "translucent wings, brown explorer backpack, woven pollen basket, paws, hand-drawn 2D cartoon style, and pure solid white background "
                "100% identical to the input image. "
                "Only change the honeybee's eyes and mouth: close both of her big eyes into warm, joyful upward-curved happy cartoon blinking eyelids "
                "in dark brown ink, and close her mouth into a gentle sweet closed-mouth curved smile line. Preserve exact pixel alignment everywhere else."
            ),
        },
        {
            "file": "shot4_bg_clean.png",
            "ref_path": OUT_DIR / "shot4_thanks_closed.png",
            "w": 1280, "h": 720, "seed": 7003,
            "prompt": (
                "Keep the two joyful 2D anime daisies in the lower-right and center foreground (the white daisy and the pink daisy), "
                "their faces, eyes, smiles, petals, stems, the meadow grass, the sparkling blue brook, the distant sunlit hills, trees, and blue sky "
                "100% identical to the input image. "
                "Completely remove the little bee character hovering on the upper-left side of the image, replacing that upper-left area seamlessly "
                "with the natural continuation of the sunlit green meadow, sparkling blue stream, wildflowers, distant green hillside, and bright sky "
                "with soft floating golden pollen sparkles."
            ),
        },
    ]

    uploaded: dict[str, str] = {}
    for idx, j in enumerate(jobs, 1):
        dest = OUT_DIR / j["file"]
        if dest.exists() and dest.stat().st_size > 50_000:
            print(f"[{idx}/{len(jobs)}] {dest.name} already exists, skipping.", flush=True)
            continue
        rp = j["ref_path"]
        if str(rp) not in uploaded:
            uploaded[str(rp)] = upload_image(rp)
        wf = build_turbo_edit_workflow(
            prompt=j["prompt"],
            width=j["w"],
            height=j["h"],
            seed=j["seed"],
            prefix=f"ch06v2_{dest.stem}",
            ref_name=uploaded[str(rp)],
        )
        print(f"[{idx}/{len(jobs)}] Generating {dest.name} (Qwen-Image 2.1 Turbo 8 steps)...", flush=True)
        dt = run_job(wf, dest)
        free_comfy_cache()
        print(f"    -> Saved {dest.name} ({dest.stat().st_size/1e6:.2f} MB) in {dt:.1f}s", flush=True)

    print(f"ALL CANONICAL LILI ASSETS READY in {(time.time()-t_all)/60:.1f} min!", flush=True)


if __name__ == "__main__":
    main()
