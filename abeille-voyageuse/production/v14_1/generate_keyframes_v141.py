#!/usr/bin/env python3
"""
generate_keyframes_v141.py — Targeted Keyframes for V14.1 Fixes & Emotional Tired Flower Sequence.

Generates 7 unified hand-painted keyframes (Qwen-Image 2.1 Turbo, GPU CLIP):
  Fixes (2):
    - P01_dawn_wake_end_v141.png     (flower LOCKED on LEFT side of straw hat — fixes double flower!)
    - P04_poppy_landing_end_v141.png (brown leather backpack CLEARLY visible behind back — fixes morph!)
  Emotional Tired Flower sequence (5 new beats complementing existing P05 & P06):
    - TF03_lili_worry_cu_start.png       (close-up on Lili's worried tender expression)
    - TF04_flower_weak_cu_start.png      (intimate close-up on the exhausted drooping flower speaking)
    - TF06_pollen_mid_end.png            (locked edit from P06_start: mid-way organic straightening!)
    - TF09_flower_thanks_cu_start.png    (radiant close-up on healed flower thanking Lili)
    - TF10_lili_tender_smile_start.png   (warm quiet closing close-up of Lili smiling tenderly)
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from PIL import Image, ImageDraw

COMFY_URL = "http://127.0.0.1:8188"
V141_DIR = Path(__file__).resolve().parent
V14_DIR = V141_DIR.parent / "v14"
V14_KF = V14_DIR / "keyframes"
V14_REF = V14_KF / "_refs"
KF_DIR = V141_DIR / "keyframes"
QA_DIR = V141_DIR / "qa"
KF_DIR.mkdir(parents=True, exist_ok=True)
QA_DIR.mkdir(parents=True, exist_ok=True)

TURBO_SIGMAS = "1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568, 0"
NEG = (
    "human child, human girl, girl in bee costume, human hair, human ears, human nose, "
    "3D render, CGI, plastic toy, figurine, glossy shiny eyes, airbrushed gradient, "
    "vector clip art, MS Paint, sticker pasted on background, neon glow, lens flare, "
    "double flower on hat, two pink flowers on hat, missing backpack, deformed pouch, "
    "oversaturated, text, subtitle, watermark, signature, blurry, deformed wings"
)

STYLE = (
    "Hand-painted 2D traditional Japanese theatrical animated film frame, matte gouache and watercolor background, "
    "soft warm sepia-brown hand-inked outlines with subtle varying line weight, flat two-tone painted cel shading, "
    "subtle cold-pressed paper grain, natural lighting. Unified brush texture across character and environment. "
    "NO 3D, NO CGI, NO plastic gloss, NO neon glow, NO vector clip-art, NO text, NO subtitles."
)

JOBS = [
    # --- 1. P01 FIX: Keep pink flower strictly on LEFT side of straw hat ---
    {
        "file": "P01_dawn_wake_end_v141.png",
        "ref": V14_KF / "P01_dawn_wake_start.png",
        "seed": 14161,
        "prompt": (
            "Keep the exact same cozy carved wooden beehive bedroom interior, round window with misty lavender sunrise hills, "
            "wooden table with glass honey jar, sage-green leaf cushion, straw beehive on the right, camera angle, "
            "golden dawn lighting, matte gouache watercolor style and sepia-brown hand-inked outlines 100% identical to the input image. "
            "Keep Lili facing the SAME three-quarter-right orientation with her single pink five-petal flower pinned firmly on the "
            "LEFT side of her straw hat (EXACT same hat position and left-side pink flower as the input image — do NOT move the flower "
            "to the right side, do NOT add a second flower). Only wake Lili up gently: she sits up straighter on the sage-green cushion "
            "with her big warm dark brown eyes wide open looking lovingly toward the sunlit morning, stretching both tiny arms upward "
            "with a joyful cheerful morning smile, translucent veined wings perked open behind her, brown backpack still strapped "
            "neatly behind her back, painted contact shadow on the cushion underneath."
        ),
    },
    # --- 2. P04 FIX: Keep brown leather backpack clearly strapped behind Lili's back ---
    {
        "file": "P04_poppy_landing_end_v141.png",
        "ref": V14_KF / "P04_poppy_landing_start.png",
        "seed": 14173,
        "prompt": (
            "Keep the exact same close-up camera framing, giant velvety scarlet-red poppy flower with dark purple-black stamen center, "
            "three glistening dew drops, sunlit blurred green meadow background, warm morning light, matte gouache painting and "
            "sepia-brown hand-inked outlines 100% identical to the input image. "
            "Keep Lili's brown leather backpack CLEARLY visible and firmly strapped behind her back (EXACT same brown backpack behind "
            "her left shoulder and yellow-black striped body as the input image — NEVER hide it, NEVER merge it with the basket). "
            "Keep her small woven wicker pollen basket filled with yellow pollen held SEPARATELY in front of her body with both tiny paws. "
            "Change only Lili's vertical position and the poppy petal physically: Lili has gently touched down standing solidly right on "
            "the crimson petal edge with a soft dark crimson contact shadow under her feet, translucent wings folded relaxed behind her, "
            "smiling sweetly with happy warm eyes; and the curved scarlet poppy petal bends noticeably downward under her tiny weight "
            "while the three dew drops shift slightly toward the right tip."
        ),
    },
    # --- 3. TF03: Close-up revealing Lili's worried tender empathy ---
    {
        "file": "TF03_lili_worry_cu_start.png",
        "ref": V14_REF / "lili_pollen_sq.png",
        "seed": 14211,
        "prompt": (
            f"{STYLE} Emotional intimate close-up shot of Lili hovering beside a quiet sunlit creek bank, softly blurred cool blue-green "
            "rippling water and gentle mossy willow foliage behind her. Lili is the exact cute tiny round chibi honeybee from the "
            "reference image (NO human hair, NO human ears: round yellow-and-black striped body, fluffy cream fur collar, single pink "
            "five-petal flower pinned on the LEFT side of her straw sun hat, two curved black antennae drooping slightly with sadness, "
            "translucent veined wings beating gently, tiny brown leather backpack behind her back, holding her woven wicker pollen basket "
            "close to her chest). Deeply tender worried expression: eyebrows tilted softly upward in concern, warm dark brown eyes glistening "
            "with quiet compassion looking slightly down to the right off-camera toward a tired flower, tiny mouth softly parted in empathy."
        ),
    },
    # --- 4. TF04: Intimate close-up of the exhausted drooping wildflower ---
    {
        "file": "TF04_flower_weak_cu_start.png",
        "ref": V14_KF / "P05_tired_empathy_start.png",
        "seed": 14229,
        "prompt": (
            f"{STYLE} Quiet emotional reverse-angle close-up on the mossy creek bank matching the exact pale dusty-pink drooping wildflower "
            "from the reference image (same gentle wilting bent green stem, curled tired dusty-pink petals, muted yellow center with tiny "
            "sleepy downcast drawn eyes and faint weak sighing mouth). Blurred sparkling shallow creek water and soft drooping willow leaves "
            "behind in muted gentle afternoon daylight. The fragile tired flower hangs softly in the frame, trembling slightly in the cool "
            "breeze. Keep only the flower — NO bee in this close-up reverse shot, pure cinematic shot/reverse-shot storytelling."
        ),
    },
    # --- 5. TF06: Mid-recovery locked keyframe for 3-stage organic healing! ---
    {
        "file": "TF06_pollen_mid_end.png",
        "ref": V14_KF / "P06_organic_healing_start.png",
        "seed": 14247,
        "prompt": (
            "Keep the exact same mossy green creek bank, softly blurred shallow brook, camera angle, natural afternoon light, "
            "Lili's exact pose, brown backpack, straw hat with left-side pink flower, woven pollen basket, and matte gouache sepia-ink style "
            "100% identical to the input image. "
            "Transform ONLY the pink wildflower halfway toward recovery (INTERMEDIATE stage, NOT fully bloomed yet): its bent green stem "
            "has begun lifting halfway upward into a gentler soft arc, its two drooping green leaves have started unfolding halfway outward, "
            "and its dusty-pink petals are just starting to brighten slightly and open halfway around its yellow center as tiny matte golden "
            "pollen specks settle softly on them, while the flower's sleepy eyes half-open slowly with quiet relief and wonder. NO bright flash, "
            "NO neon glow, pure organic physical vitality."
        ),
    },
    # --- 6. TF09: Radiant healed flower thanking Lili (reverse close-up) ---
    {
        "file": "TF09_flower_thanks_cu_start.png",
        "ref": V14_KF / "P06_organic_healing_end.png",
        "seed": 14265,
        "prompt": (
            f"{STYLE} Warm sunlit close-up reverse-angle shot of the exact healed rosy-pink wildflower from the reference image: "
            "tall upright vigorous green stem, crisp unfurled green leaves, wide luminous rosy-pink petals, warm sunny-yellow center "
            "with big joyful grateful drawn eyes and a happy open smiling mouth looking warmly to the left off-camera toward Lili. "
            "Soft sunlit dappled brook water and lush green meadow softly blurred behind, a couple of tiny matte golden pollen specks "
            "resting naturally on one petal. NO bee in frame — pure cinematic reverse close-up reaction."
        ),
    },
    # --- 7. TF10: Tender quiet closing smile of Lili ---
    {
        "file": "TF10_lili_tender_smile_start.png",
        "ref": V14_REF / "lili_pollen_sq.png",
        "seed": 14283,
        "prompt": (
            f"{STYLE} Warm contemplative close-up shot of Lili hovering peacefully by the sunlit creek bank, warm golden afternoon light "
            "filtering through willow leaves and sparkling gently on the softly blurred brook behind her. Lili is the exact cute tiny round "
            "chibi honeybee from the reference image (NO human hair, NO human ears: round yellow-and-black striped body, fluffy cream collar, "
            "single pink five-petal flower pinned on the LEFT side of her straw sun hat, curved black antennae perking softly upward, "
            "translucent veined wings resting gently in calm hover, tiny brown leather backpack strapped behind her back, holding her woven "
            "wicker basket). Quiet, heartfelt, proud tender smile with soft happy curved cheeks and warm glistening dark brown eyes gazing "
            "affectionately slightly downward to the right toward her healed flower friend."
        ),
    },
]


def upload_image(path: Path) -> str:
    boundary = f"----V141KF{uuid.uuid4().hex}"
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


def build_turbo_wf(prompt: str, ref_name: str, seed: int, prefix: str, w: int = 1024, h: int = 576) -> dict:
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
        "6": {"class_type": "EmptyLatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "10": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "11": {"class_type": "CFGGuider", "inputs": {"model": ["2", 0], "positive": ["5", 0], "negative": ["5", 1], "cfg": 1.0}},
        "12": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "13": {"class_type": "ManualSigmas", "inputs": {"sigmas": TURBO_SIGMAS}},
        "7": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["10", 0], "guider": ["11", 0], "sampler": ["12", 0], "sigmas": ["13", 0], "latent_image": ["6", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["4", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": prefix}},
    }


def run_job(wf: dict, dest: Path) -> float:
    t0 = time.time()
    payload = json.dumps({"prompt": wf, "client_id": f"v141kf-{uuid.uuid4().hex[:8]}"}).encode()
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
                img_info = entry["outputs"]["9"]["images"][0]
                params = urllib.parse.urlencode({"filename": img_info["filename"], "subfolder": img_info.get("subfolder", ""), "type": img_info.get("type", "output")})
                with urllib.request.urlopen(f"{COMFY_URL}/view?{params}", timeout=60) as r2:
                    dest.write_bytes(r2.read())
                return time.time() - t0
        time.sleep(2.5)


def free_comfy_cache(unload: bool = False) -> None:
    try:
        req = urllib.request.Request(f"{COMFY_URL}/free", data=json.dumps({"unload_models": unload, "free_memory": True}).encode(), headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(req, timeout=20).read()
    except Exception:
        pass


def main() -> None:
    t_all = time.time()
    uploaded: dict[str, str] = {}
    outs: list[Path] = []
    for idx, j in enumerate(JOBS, 1):
        dst = KF_DIR / j["file"]
        if dst.exists() and dst.stat().st_size > 50_000:
            print(f"[SKIP] {dst.name}", flush=True)
            outs.append(dst)
            continue
        rp = str(j["ref"])
        if rp not in uploaded:
            uploaded[rp] = upload_image(j["ref"])
        print(f"[{idx}/{len(JOBS)}] Generating {dst.name} (ref={j['ref'].name})...", flush=True)
        wf = build_turbo_wf(j["prompt"], uploaded[rp], j["seed"], f"v141_{dst.stem}")
        dt = run_job(wf, dst)
        free_comfy_cache(unload=False)
        print(f"    -> saved {dst.name} ({dst.stat().st_size/1e6:.2f} MB) in {dt:.1f}s", flush=True)
        outs.append(dst)

    free_comfy_cache(unload=True)
    # Build inspection contact sheet
    tw, th, cols = 640, 360, 3
    rows = (len(outs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * (th + 28)), (26, 23, 20))
    draw = ImageDraw.Draw(sheet)
    for i, p in enumerate(outs):
        r, c = divmod(i, cols)
        sheet.paste(Image.open(p).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS), (c * tw, r * (th + 28)))
        draw.text((c * tw + 10, r * (th + 28) + th + 7), p.name, fill=(242, 234, 218))
    cs = QA_DIR / "v141_keyframes_sheet.png"
    sheet.save(cs)
    print(f"ALL {len(outs)} V14.1 KEYFRAMES READY in {(time.time()-t_all)/60:.1f} min -> {cs}", flush=True)


if __name__ == "__main__":
    main()
