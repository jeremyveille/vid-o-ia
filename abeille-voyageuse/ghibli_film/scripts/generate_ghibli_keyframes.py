"""
generate_ghibli_keyframes.py — Studio Ghibli Gouache Keyframes & Multiplane Depth Maps Generator
for L'Abeille Voyageuse (ATOM method: Start/End coherent 2D keyframes + anti-3D lock + depth maps).

Uses local ComfyUI Qwen-Image 2.1 Turbo (8 steps, ~70s/image on RX 6700 XT) with strict
Studio Ghibli / Kazuo Oga hand-painted gouache & watercolor aesthetic and zero 3D CGI drift.
Preserves 100% canonical Lili l'abeille sprites (never regenerates Lili as a human child!).
Integrates shutdown_guard.py (5-min pre-shutdown safe cutoff) + atomic checkpointing per keyframe.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shutdown_guard as sg

COMFY_URL = "http://127.0.0.1:8188"
BGS_DIR = sg.PROJECT_DIR / "assets" / "bgs"
PILOT_DIR = sg.PROJECT_DIR / "assets" / "pilot_ch06"
KF_DIR = sg.GHIBLI_DIR / "keyframes"
DEPTH_DIR = sg.GHIBLI_DIR / "depth_maps"
KF_DIR.mkdir(parents=True, exist_ok=True)
DEPTH_DIR.mkdir(parents=True, exist_ok=True)

TURBO_SIGMAS = "1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568, 0"

GHIBLI_STYLE_CORE = (
    "traditional Japanese Studio Ghibli 2D hand-painted anime background art in the style of Kazuo Oga, "
    "rich gouache and watercolor brushwork on textured paper, luminous painted cumulus clouds, "
    "delicate individually painted wildflowers and grass blades, warm golden-hour sunlight with cool violet-blue shadows, "
    "nostalgic 1990s theatrical anime film aesthetic, flat matte hand-painted cel look, subtle 35mm film grain, "
    "strictly 2D traditional animation art"
)

GHIBLI_NEG = (
    "3D render, CGI, Pixar, Blender, plastic shiny specular highlights, glossy 3D, photorealistic photo, "
    "human child, human girl, people, text, watermark, subtitle, logo, UI, blurry, oversaturated neon"
)

KEYFRAME_SPECS = [
    {
        "id": "ghibli_bg_01",
        "src": BGS_DIR / "bg_01.jpg",
        "seed": 6101,
        "prompt": (
            f"Repaint this exact meadow and lavender field composition as {GHIBLI_STYLE_CORE}. "
            "Keep the exact sweeping sunny wildflower meadow, distant rustic beehives, rolling lavender hills, "
            "and bright spring sky with towering fluffy painted Ghibli cumulus clouds. No characters, no bees."
        ),
    },
    {
        "id": "ghibli_bg_02",
        "src": BGS_DIR / "bg_02.jpg",
        "seed": 6102,
        "prompt": (
            f"Repaint this exact sunlit valley, golden hills, and sparkling winding river composition as {GHIBLI_STYLE_CORE}. "
            "Keep the exact sweeping panoramic view of golden meadows, sunlit glistening stream painted with white gouache sparkles, "
            "fragrant spring gardens, and grand Miyazaki sky full of drifting cumulus clouds. No characters."
        ),
    },
    {
        "id": "ghibli_bg_03",
        "src": BGS_DIR / "bg_03.jpg",
        "seed": 6103,
        "prompt": (
            f"Repaint this exact vast scarlet red poppy field composition as {GHIBLI_STYLE_CORE}. "
            "Keep the exact composition of cute expressive smiling red poppies with gentle cartoon faces in the foreground "
            "and an endless undulating crimson sea of poppies swaying in the warm spring breeze under a soft azure Ghibli sky. "
            "Keep the foreground poppies' mouths gently closed in a sweet smile. Pure 2D cel and gouache painting."
        ),
    },
    {
        "id": "ghibli_bg_03_open",
        "src_kf": "ghibli_bg_03",
        "seed": 6133,
        "prompt": (
            "Keep the entire hand-painted Studio Ghibli red poppy field, sky, clouds, stems, eyes, and framing 100% identical. "
            "ONLY edit the mouths of the foreground smiling red poppies so they are cheerfully open laughing and speaking ('Hihi!'). "
            "Same warm brown ink lines, same gouache colors, zero change to background or sky."
        ),
    },
    {
        "id": "ghibli_bg_04",
        "src": BGS_DIR / "bg_04.jpg",
        "seed": 6104,
        "prompt": (
            f"Repaint this exact colorful tulip and shy daisy garden composition as {GHIBLI_STYLE_CORE}. "
            "Keep the vibrant hand-painted multicolored tulips, charming shy white daisies, soft mossy path, "
            "and dappled spring sunlight filtering through leafy branches in rich watercolor gouache. No bees."
        ),
    },
    {
        "id": "ghibli_bg_05",
        "src": BGS_DIR / "bg_05.jpg",
        "seed": 6105,
        "prompt": (
            f"Repaint this exact rose garden and giant wise old sunflower composition as {GHIBLI_STYLE_CORE}. "
            "Keep the exact position and benevolent grandfatherly cartoon face of the giant golden sunflower surrounded by elegant pink roses "
            "under warm morning sunbeams. Keep the giant sunflower's mouth gently closed in a serene wise smile. "
            "Warm brown 2D ink outlines, Kazuo Oga gouache textures."
        ),
    },
    {
        "id": "ghibli_bg_05_open",
        "src_kf": "ghibli_bg_05",
        "seed": 6155,
        "prompt": (
            "Keep the entire hand-painted Studio Ghibli giant wise sunflower, golden petals, eyes, eyebrows, pink roses, sunlight, "
            "and background 100% identical. ONLY edit the giant sunflower's mouth so it is gently open speaking warmly and wisely. "
            "Same warm brown ink outlines and gouache colors, zero change to anything else."
        ),
    },
    {
        "id": "ghibli_bg_06",
        "src": PILOT_DIR / "shot4_bg_clean.png",
        "seed": 6106,
        "prompt": (
            f"Repaint this exact sunny meadow stream and smiling white daisies composition as {GHIBLI_STYLE_CORE}. "
            "Keep the exact bright cheerful smiling white daisies in the foreground with gentle closed smiles, "
            "sparkling shallow brook, sunlit green hills, and luminous Ghibli sky. Strictly no character in the upper left sky."
        ),
    },
    {
        "id": "ghibli_bg_06_open",
        "src_kf": "ghibli_bg_06",
        "seed": 6166,
        "prompt": (
            "Keep the entire hand-painted Studio Ghibli meadow, brook, hills, sky, daisy petals, and eyes 100% identical. "
            "ONLY edit the mouths of the foreground white daisies so they are happily open saying thank you. "
            "Zero change to sky, hills, or flowers outside their mouths."
        ),
    },
    {
        "id": "ghibli_bg_07",
        "src": BGS_DIR / "bg_07.jpg",
        "seed": 6107,
        "prompt": (
            f"Repaint this exact golden sunset meadow composition as {GHIBLI_STYLE_CORE}. "
            "Rich amber, peach, apricot, and soft lavender twilight sky with glowing sunset cumulus clouds, "
            "warm silhouetted meadow grass and flowers bathed in golden-hour breeze. Pure Kazuo Oga watercolor gouache, no characters."
        ),
    },
    {
        "id": "ghibli_bg_08",
        "src": BGS_DIR / "bg_08.jpg",
        "seed": 6108,
        "prompt": (
            f"Repaint this exact poetic sunlit poppy meadow composition as {GHIBLI_STYLE_CORE}. "
            "Delicate crimson poppies glowing with translucent backlit petals in soft golden afternoon light, "
            "dreamy distant valley haze, painterly gouache brushwork, calm poetic Miyazaki atmosphere. No characters."
        ),
    },
    {
        "id": "ghibli_bg_09",
        "src": BGS_DIR / "bg_09.jpg",
        "seed": 6109,
        "prompt": (
            f"Repaint this exact starry summer night meadow composition as {GHIBLI_STYLE_CORE}. "
            "Deep indigo and Prussian blue hand-painted night sky sprinkled with delicate gouache stars and soft Milky Way glow, "
            "moonlit wildflowers, warm firefly ambience, poetic Studio Ghibli nocturnal atmosphere. No characters."
        ),
    },
    {
        "id": "ghibli_bg_10",
        "src": BGS_DIR / "bg_10.jpg",
        "seed": 6110,
        "prompt": (
            f"Repaint this exact breezy sunlit poppy field and bright horizon composition as {GHIBLI_STYLE_CORE}. "
            "Sweeping joyful breeze bending tall scarlet poppies and lush green grass toward a luminous horizon of white cumulus clouds "
            "and warm golden sunbeams, hopeful Studio Ghibli finale painting. No characters."
        ),
    },
    {
        "id": "ghibli_opening_dawn",
        "src": BGS_DIR / "bg_02.jpg",
        "seed": 6201,
        "prompt": (
            f"Repaint this panoramic meadow valley as a breathtaking spring sunrise opening shot in {GHIBLI_STYLE_CORE}. "
            "Soft rose-gold dawn sunlight spilling over green rolling hills, morning mist in the river valley, "
            "vivid wildflower foreground and majestic pastel clouds opening space in the upper center sky for a film title. No characters, no text."
        ),
    },
]


def upload_image(path: Path) -> str:
    boundary = f"----GhibliKF{uuid.uuid4().hex}"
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


def build_turbo_wf(prompt: str, ref_name: str, seed: int, prefix: str, w: int = 1280, h: int = 720, clip_device: str = "default") -> dict:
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
                "negative_prompt": GHIBLI_NEG,
                "resolution": 1024,
            },
        },
        "6": {"class_type": "EmptyLatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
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


def run_job(wf: dict, dest: Path, timeout_s: int = 1200) -> float:
    t0 = time.time()
    payload = json.dumps({"prompt": wf, "client_id": f"ghibli-{uuid.uuid4().hex[:8]}"}).encode()
    req = urllib.request.Request(f"{COMFY_URL}/prompt", data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:
        res = json.loads(resp.read().decode())
    if res.get("node_errors"):
        raise RuntimeError(f"Node errors: {res['node_errors']}")
    pid = res["prompt_id"]
    while time.time() - t0 < timeout_s:
        with urllib.request.urlopen(f"{COMFY_URL}/history/{pid}", timeout=30) as resp:
            hist = json.loads(resp.read().decode())
        if pid in hist:
            entry = hist[pid]
            st = entry.get("status", {})
            if st.get("status_str") == "error":
                raise RuntimeError(f"ComfyUI error on {dest.name}: {json.dumps(st)[:600]}")
            if st.get("completed") or st.get("status_str") == "success":
                img_info = entry["outputs"]["9"]["images"][0]
                params = urllib.parse.urlencode({
                    "filename": img_info["filename"],
                    "subfolder": img_info.get("subfolder", ""),
                    "type": img_info.get("type", "output"),
                })
                with urllib.request.urlopen(f"{COMFY_URL}/view?{params}", timeout=60) as r2:
                    dest.write_bytes(r2.read())
                return time.time() - t0
        time.sleep(2.0)
    raise TimeoutError(f"Timed out waiting for {dest.name}")


def build_multiplane_depth_map(img_path: Path, depth_path: Path) -> None:
    """
    Build a smooth 16-bit-feel multiplane depth map (0=far sky, 255=near foreground flowers)
    combining vertical perspective, local texture detail, saturation, and sky/cloud detection
    for authentic Miyazaki multiplane 2.5D camera parallax.
    """
    im = Image.open(img_path).convert("RGB")
    rgb = np.array(im, dtype=np.float32) / 255.0
    h, w = rgb.shape[:2]

    # Base perspective ramp (top=far sky 0.05, horizon ~0.42, bottom=near foreground 0.96)
    y_norm = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    base_depth = np.clip((y_norm - 0.12) / 0.88, 0.0, 1.0) ** 1.25
    base_depth = np.repeat(base_depth, w, axis=1)

    # HSV sky/haze cue: bright low-saturation upper regions are distant sky/clouds
    hsv = cv2.cvtColor((rgb * 255).astype(np.uint8), cv2.COLOR_RGB2HSV).astype(np.float32) / 255.0
    sat = hsv[:, :, 1]
    val = hsv[:, :, 2]

    # High-frequency brushstroke/flower detail cue (nearer elements have crisper detail)
    gray = cv2.cvtColor((rgb * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    edge_mag = np.sqrt(gx * gx + gy * gy)
    detail = cv2.GaussianBlur(edge_mag, (41, 41), 15.0)
    detail = np.clip(detail / max(1e-4, float(np.percentile(detail, 95))), 0.0, 1.0)

    # Sky mask in upper 58%
    upper = np.clip((0.58 - y_norm) / 0.25, 0.0, 1.0)
    sky_like = upper * np.clip(1.0 - sat * 1.15, 0.0, 1.0) * np.clip(val * 1.1, 0.0, 1.0)
    sky_like = cv2.GaussianBlur(sky_like, (51, 51), 18.0)

    depth = base_depth * 0.72 + detail * 0.22 + sat * 0.14 * np.clip((y_norm - 0.30) * 2.0, 0.0, 1.0)
    depth = depth * (1.0 - 0.75 * sky_like)
    # Strong smooth bilateral/gaussian pass so 2.5D warping never tears pixels!
    depth = cv2.GaussianBlur(depth.astype(np.float32), (61, 61), 22.0)
    lo, hi = float(depth.min()), float(depth.max())
    depth = np.clip((depth - lo) / max(1e-4, hi - lo), 0.0, 1.0)
    Image.fromarray((depth * 255.0).astype(np.uint8), mode="L").save(depth_path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", nargs="*", default=[], help="Specific keyframe IDs to generate")
    parser.add_argument("--force", action="store_true", help="Regenerate existing keyframes")
    args = parser.parse_args()

    ckpt = sg.load_checkpoint()
    done_kf = ckpt.get("completed_items", {}).get("keyframes", {})

    targets = [k for k in KEYFRAME_SPECS if not args.only or k["id"] in args.only]
    for spec in targets:
        kid = spec["id"]
        out_png = KF_DIR / f"{kid}.png"
        depth_png = DEPTH_DIR / f"{kid}_depth.png"
        is_mouth_variant = kid.endswith("_open")

        if not args.force and kid in done_kf and out_png.exists() and (is_mouth_variant or depth_png.exists()):
            print(f"[SKIP] {kid} already generated.", flush=True)
            continue

        if not sg.ensure_time_for(150, f"Keyframe {kid}"):
            return 2

        if "src_kf" in spec:
            src_path = KF_DIR / f"{spec['src_kf']}.png"
        else:
            src_path = spec["src"]
        if not src_path.exists():
            raise FileNotFoundError(f"Missing reference image for {kid}: {src_path}")

        # Prepare clean 1280x720 PNG input
        tmp_ref = KF_DIR / f"_ref_{kid}.png"
        Image.open(src_path).convert("RGB").resize((1280, 720), Image.Resampling.LANCZOS).save(tmp_ref)
        ref_name = upload_image(tmp_ref)

        print(f"[GEN] Painting Studio Ghibli keyframe {kid} (from {src_path.name})...", flush=True)
        wf = build_turbo_wf(spec["prompt"], ref_name=ref_name, seed=spec["seed"], prefix=f"ghibli_kf/{kid}")
        dt_s = run_job(wf, out_png)
        tmp_ref.unlink(missing_ok=True)

        info = {"file": str(out_png), "elapsed_s": round(dt_s, 1)}
        if not is_mouth_variant:
            build_multiplane_depth_map(out_png, depth_png)
            info["depth_map"] = str(depth_png)

        sg.mark_item_done("keyframes", kid, info)
        sg.update_project_state_ghibli_section(f"Keyframe Ghibli peinte : {kid} ({dt_s:.1f}s)")
        print(f"[OK] {kid} painted in {dt_s:.1f}s -> {out_png.name}", flush=True)
        # Flush ComfyUI cache after each painting so 15.8 GB RAM never fragments/swaps
        try:
            req_free = urllib.request.Request(
                f"{COMFY_URL}/free",
                data=json.dumps({"unload_models": True, "free_memory": True}).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            urllib.request.urlopen(req_free, timeout=15).read()
        except Exception:
            pass

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
