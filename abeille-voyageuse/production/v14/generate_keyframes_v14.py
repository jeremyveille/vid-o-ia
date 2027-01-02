#!/usr/bin/env python3
"""
generate_keyframes_v14.py — Unified Hand-Painted 2D Keyframe Generator (Qwen-Image 2.1 Turbo).

Generates ALL 9 keyframes (6 start frames + 3 locked end frames for MiniMax H3 FL2VA)
with canonical Lili identity conditioned directly on assets/actors/{lili_fly,lili_pollen}.png.
Zero procedural SVG puppets; zero pasted PNG characters.
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from PIL import Image

COMFY_URL = "http://127.0.0.1:8188"
V14_DIR = Path(__file__).resolve().parent
PROJECT_DIR = V14_DIR.parents[1]
ACTORS_DIR = PROJECT_DIR / "assets" / "actors"
KF_DIR = V14_DIR / "keyframes"
KF_DIR.mkdir(parents=True, exist_ok=True)
REF_DIR = KF_DIR / "_refs"
REF_DIR.mkdir(parents=True, exist_ok=True)

STORYBOARD_PATH = V14_DIR / "PILOT_STORYBOARD_V14.json"

TURBO_SIGMAS = "1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568, 0"
NEG = (
    "human child, human girl, girl in bee costume, human hair, human ears, human nose, "
    "3D render, CGI, plastic toy, figurine, glossy shiny eyes, airbrushed gradient, "
    "vector clip art, MS Paint, sticker pasted on background, neon glow, lens flare, "
    "oversaturated, text, subtitle, watermark, signature, blurry, deformed wings"
)


def make_square_white_ref(src: Path, dst: Path, size: int = 768) -> Path:
    if dst.exists() and dst.stat().st_size > 10_000:
        return dst
    im = Image.open(src).convert("RGBA")
    inner = int(size * 0.86)
    im.thumbnail((inner, inner), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (size, size), (255, 255, 255))
    ox = (size - im.width) // 2
    oy = (size - im.height) // 2
    canvas.paste(im, (ox, oy), im)
    canvas.save(dst)
    return dst


def upload_image(path: Path) -> str:
    boundary = f"----V14KF{uuid.uuid4().hex}"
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


def build_turbo_wf(prompt: str, width: int, height: int, seed: int, prefix: str, ref_name: str) -> dict:
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "qwen_image_2.1_turbo_int8_convrot.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "QwenImage21Cache", "inputs": {"model": ["1", 0], "device": "gpu", "dtype": "int8"}},
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_8b_int8_convrot.safetensors", "type": "qwen_image", "device": "default"}},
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
                "resolution": 768,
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


def run_job(wf: dict, dest: Path, save_node_id: str = "9") -> float:
    t0 = time.time()
    payload = json.dumps({"prompt": wf, "client_id": f"v14kf-{uuid.uuid4().hex[:8]}"}).encode()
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
                img_info = entry["outputs"][save_node_id]["images"][0]
                params = urllib.parse.urlencode({
                    "filename": img_info["filename"],
                    "subfolder": img_info.get("subfolder", ""),
                    "type": img_info.get("type", "output"),
                })
                with urllib.request.urlopen(f"{COMFY_URL}/view?{params}", timeout=60) as r2:
                    dest.write_bytes(r2.read())
                return time.time() - t0
        time.sleep(2.5)


def make_contact_sheet(paths: list[Path], out_path: Path) -> None:
    if not paths:
        return
    tw, th = 640, 360
    cols = 3
    rows = (len(paths) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * (th + 28)), (28, 25, 22))
    from PIL import ImageDraw
    draw = ImageDraw.Draw(sheet)
    for i, p in enumerate(paths):
        r, c = divmod(i, cols)
        x, y = c * tw, r * (th + 28)
        im = Image.open(p).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        sheet.paste(im, (x, y))
        draw.text((x + 10, y + th + 7), p.name, fill=(240, 232, 215))
    sheet.save(out_path)


def main() -> None:
    sb = json.loads(STORYBOARD_PATH.read_text(encoding="utf-8"))
    ref_fly = make_square_white_ref(ACTORS_DIR / "lili_fly.png", REF_DIR / "lili_fly_sq.png")
    ref_pollen = make_square_white_ref(ACTORS_DIR / "lili_pollen.png", REF_DIR / "lili_pollen_sq.png")
    uploaded_refs: dict[str, str] = {}

    def get_uploaded(p: Path) -> str:
        k = str(p)
        if k not in uploaded_refs:
            uploaded_refs[k] = upload_image(p)
        return uploaded_refs[k]

    generated: list[Path] = []
    t_all = time.time()
    w, h = 1024, 576

    for idx, shot in enumerate(sb["shots"], 1):
        sid = shot["shot_id"]
        start_dst = KF_DIR / f"{sid}_start.png"
        canon_src = ref_pollen if "pollen" in shot["canon_ref"] else ref_fly

        if start_dst.exists() and start_dst.stat().st_size > 50_000:
            print(f"[SKIP] {start_dst.name}", flush=True)
        else:
            ref_name = get_uploaded(canon_src)
            wf = build_turbo_wf(
                prompt=shot["start_prompt"],
                width=w,
                height=h,
                seed=14100 + idx * 17,
                prefix=f"v14_{sid}_start",
                ref_name=ref_name,
            )
            print(f"[GEN START] {start_dst.name} ({w}x{h}, ref={canon_src.name})...", flush=True)
            dt = run_job(wf, start_dst)
            free_comfy_cache()
            print(f"    -> saved {start_dst.name} ({start_dst.stat().st_size/1e6:.2f} MB) in {dt:.1f}s", flush=True)
        generated.append(start_dst)

        if shot.get("mode") == "fl2va" and shot.get("end_edit_prompt"):
            end_dst = KF_DIR / f"{sid}_end.png"
            if end_dst.exists() and end_dst.stat().st_size > 50_000:
                print(f"[SKIP] {end_dst.name}", flush=True)
            else:
                start_up = upload_image(start_dst)
                wf_end = build_turbo_wf(
                    prompt=shot["end_edit_prompt"],
                    width=w,
                    height=h,
                    seed=14500 + idx * 19,
                    prefix=f"v14_{sid}_end",
                    ref_name=start_up,
                )
                print(f"[GEN END]   {end_dst.name} (locked edit from {start_dst.name})...", flush=True)
                dt = run_job(wf_end, end_dst)
                free_comfy_cache()
                print(f"    -> saved {end_dst.name} ({end_dst.stat().st_size/1e6:.2f} MB) in {dt:.1f}s", flush=True)
            generated.append(end_dst)

    cs_path = V14_DIR / "qa" / "v14_pilot_keyframes_sheet.png"
    cs_path.parent.mkdir(parents=True, exist_ok=True)
    make_contact_sheet(generated, cs_path)
    print(f"ALL {len(generated)} KEYFRAMES READY in {(time.time() - t_all)/60:.1f} min -> {cs_path}", flush=True)


if __name__ == "__main__":
    main()
