"""
generate_ch06_pilot_assets.py — Generate all 9 consistent 2D Modern Anime assets for Chapter 6 Pilot
(Le pollen magique) 100% locally via ComfyUI using Qwen-Image 2.1 FULL (non-turbo, 25 steps)
and Qwen-Image 2.1 Image Edit (for pixel-locked lip-sync & blink frames!).
"""
import json
import sys
import time
import uuid
import urllib.parse
import urllib.request
from pathlib import Path

COMFY_URL = "http://127.0.0.1:8188"
OUT_DIR = Path(r"C:\Users\jerem\vidéo ia\abeille-voyageuse\assets\pilot_ch06")
OUT_DIR.mkdir(parents=True, exist_ok=True)

STYLE_PREFIX = (
    "Modern 2D Japanese anime film still in vibrant Studio Ghibli and contemporary European 2D TV cartoon style, "
    "crisp hand-drawn dark brown ink outlines, smooth warm cel shading, painterly sunlit gouache backgrounds, "
    "rich natural colors, flat 2D hand-drawn animation aesthetic, no 3D, no CGI, no text, no subtitles, no watermark. "
)
NEG = "3D render, CGI, Pixar 3D, plastic sheen, photorealistic photo, blurry, text, captions, subtitles, watermark, extra limbs"


def upload_image(path: Path) -> str:
    boundary = f"----QwenBound{uuid.uuid4().hex}"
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


def build_workflow(prompt: str, width: int, height: int, seed: int, prefix: str, ref_names: list[str] | None = None, steps: int = 20) -> dict:
    wf = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "qwen_image_2.1_int8_convrot.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "QwenImage21Cache", "inputs": {"model": ["1", 0], "device": "gpu", "dtype": "int8"}},
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_8b_int8_convrot.safetensors", "type": "qwen_image", "device": "cpu"}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_image_2.1_vae_bf16.safetensors"}},
        "5": {
            "class_type": "TextEncodeQwenImage21",
            "inputs": {
                "clip": ["3", 0],
                "prompt": prompt,
                "negative_prompt": NEG,
                "resolution": 1024,
            },
        },
        "6": {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "7": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["2", 0],
                "positive": ["5", 0],
                "negative": ["5", 1],
                "latent_image": ["6", 0],
                "seed": seed,
                "steps": steps,
                "cfg": 1.0,
                "sampler_name": "euler",
                "scheduler": "simple",
                "denoise": 1.0,
            },
        },
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["4", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": prefix}},
    }
    if ref_names:
        wf["5"]["inputs"]["vae"] = ["4", 0]
        for idx, name in enumerate(ref_names, 1):
            lid = str(20 + idx)
            wf[lid] = {"class_type": "LoadImage", "inputs": {"image": name}}
            wf["5"]["inputs"][f"images.image_{idx}"] = [lid, 0]
    return wf


def run_job(wf: dict, dest: Path) -> float:
    t0 = time.time()
    payload = json.dumps({"prompt": wf, "client_id": f"ch06-{uuid.uuid4().hex[:8]}"}).encode()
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
                params = urllib.parse.urlencode({
                    "filename": img_info["filename"],
                    "subfolder": img_info.get("subfolder", ""),
                    "type": img_info.get("type", "output"),
                })
                with urllib.request.urlopen(f"{COMFY_URL}/view?{params}", timeout=60) as r2:
                    dest.write_bytes(r2.read())
                try:
                    free_req = urllib.request.Request(
                        f"{COMFY_URL}/free",
                        data=json.dumps({"unload_models": False, "free_memory": True}).encode(),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    urllib.request.urlopen(free_req, timeout=20).read()
                except Exception:
                    pass
                return time.time() - t0
        time.sleep(2.0)


TASKS = [
    {
        "file": "lili_master.png",
        "w": 1024, "h": 1024, "seed": 6001, "refs": [],
        "prompt": (
            STYLE_PREFIX
            + "Full-body character sheet illustration of an adorable little 2D anime honeybee girl named Lili centered on a completely flat, solid, uniform bright magenta (#FF00FF) chroma-key background with zero shadows on the background. "
            "She is hovering in three-quarter right-facing flight pose, carrying a tiny woven straw basket overflowing with glowing golden pollen sparkles with both little hands. "
            "She has big sparkling warm dark brown anime eyes, rosy cheeks, a gentle cheerful closed-mouth smile, honey-yellow and dark-chocolate-brown striped bee body, tiny dark-brown legs, "
            "delicate translucent white-outlined dragonfly-like bee wings spread behind her, a cute woven straw sunhat with a brown ribbon and a small pink wildflower on the side, "
            "two curved dark antennae, and a tiny brown leather explorer backpack on her back. Clean crisp ink lines around the entire silhouette, solid flat magenta background."
        ),
    },
    {
        "file": "shot1_meadow_tired.png",
        "w": 1280, "h": 720, "seed": 6002, "refs": [],
        "prompt": (
            STYLE_PREFIX
            + "Wide macro insect-eye-level establishing background of a lush sunlit wildflower meadow beside a sparkling blue brook, with NO bees or insects in the frame. "
            "Soft golden morning sunlight filters through distant green trees under a bright blue sky with fluffy white clouds. "
            "Out-of-focus soft green grass blades and blurred wildflowers frame the extreme foreground edges. "
            "In the lower-right mid-ground, two adorable 2D cartoon flowers — one tall white daisy and one pink daisy with cute little drawn anime faces — stand side by side looking slightly tired and sleepy, "
            "their petals gently drooping downward and eyes half-closed in fatigue, leaving open sunlit space on the left and upper-center of the meadow."
        ),
    },
    {
        "file": "shot2_lili_closed.png",
        "w": 1280, "h": 720, "seed": 6003, "refs": ["lili_master.png", "shot1_meadow_tired.png"],
        "prompt": (
            STYLE_PREFIX
            + "Expressive 2D anime medium close-up shot of the exact little honeybee girl Lili from <image1>, keeping her exact face, big sparkling brown eyes, honey-and-brown stripes, straw sunhat with pink flower, tiny brown backpack, translucent white-outlined wings, and tiny woven basket of glowing golden pollen. "
            "Place her centered-left in the sunlit meadow setting from <image2>, hovering mid-air at close camera distance, looking warmly toward the lower-right with a kind, reassuring, confident closed-mouth smile and eyes wide open. "
            "Rich creamy green-and-gold sunlit meadow bokeh with the sparkling stream softly blurred behind her, soft golden sunlight rim-lighting her straw hat and wings."
        ),
    },
    {
        "file": "shot2_lili_talk.png",
        "w": 1280, "h": 720, "seed": 6003, "refs": ["shot2_lili_closed.png"],
        "prompt": (
            "Keep the entire image, composition, background, sunlit bokeh, straw sunhat, antennae, eyes, eyebrows, rosy cheeks, body, wings, hands, and glowing pollen basket 100% identical to the input image. "
            "Only change Lili's mouth: open her mouth into a lively, cheerful, enthusiastic 2D anime speaking smile showing a warm bright open mouth as she speaks happily. "
            "Preserve exact pixel alignment, lineart weight, colors, and lighting everywhere else."
        ),
    },
    {
        "file": "shot2_lili_blink.png",
        "w": 1280, "h": 720, "seed": 6003, "refs": ["shot2_lili_closed.png"],
        "prompt": (
            "Keep the entire image, composition, background, sunlit bokeh, straw sunhat, antennae, mouth, rosy cheeks, body, wings, hands, and glowing pollen basket 100% identical to the input image. "
            "Only change Lili's eyes: gently close both of her eyes into warm, joyful upward-curved happy anime blinking eyelids. "
            "Preserve exact pixel alignment, lineart weight, colors, and lighting everywhere else."
        ),
    },
    {
        "file": "shot3_flowers_tired.png",
        "w": 1280, "h": 720, "seed": 6006, "refs": ["shot1_meadow_tired.png"],
        "prompt": (
            STYLE_PREFIX
            + "Macro medium close-up camera shot focusing closely on the two adorable 2D anime daisies (the white daisy on the left and the pink daisy on the right) from the meadow in the input image, with NO bees in frame. "
            "Both flowers fill the center of the frame, looking tired and low on energy: their petals droop softly downward, their cute drawn anime faces have sleepy half-closed eyes and gentle weary little expressions. "
            "Soft sunlit green meadow grass and shimmering blue brook softly out of focus in the background, warm morning light."
        ),
    },
    {
        "file": "shot3_flowers_awake.png",
        "w": 1280, "h": 720, "seed": 6006, "refs": ["shot3_flowers_tired.png"],
        "prompt": (
            "Keep the exact same sunlit meadow background, sparkling brook bokeh, camera angle, grass stems, and 2D anime art style as the input image. "
            "Transform the two daisies (white daisy on the left and pink daisy on the right) so they are now fully refreshed and bursting with energy: "
            "their petals perk upright and spread wide and radiant, their cute anime faces glow with rosy cheeks, wide sparkling happy eyes, and bright cheerful closed-mouth smiles, "
            "while delicate glowing golden pollen sparkles drift gently down around their petals in warm golden sunbeams."
        ),
    },
    {
        "file": "shot4_thanks_closed.png",
        "w": 1280, "h": 720, "seed": 6008, "refs": ["shot3_flowers_awake.png", "lili_master.png"],
        "prompt": (
            STYLE_PREFIX
            + "Heartwarming joyful 2D anime medium close-up shot. In the lower-right and center foreground, the exact two radiant, perked-up white and pink daisies from <image1> beam happily upward toward the upper-left with wide sparkling eyes, rosy cheeks, and joyful closed-mouth smiles. "
            "Hovering warmly in the upper-left mid-ground against the sunlit meadow and sparkling stream bokeh, the exact little honeybee Lili from <image2> (straw sunhat with pink flower, brown backpack, translucent white-outlined wings, holding her empty little woven basket) smiles proudly and tenderly down at the two flowers. "
            "Floating golden pollen sparkles shimmer softly in the warm sunlit air."
        ),
    },
    {
        "file": "shot4_thanks_talk.png",
        "w": 1280, "h": 720, "seed": 6008, "refs": ["shot4_thanks_closed.png"],
        "prompt": (
            "Keep the entire background, lighting, golden pollen sparkles, Lili hovering in the upper-left, stems, petals, and eyes 100% identical to the input image. "
            "Only change the mouths of BOTH foreground daisies (the white daisy and the pink daisy): open both of their mouths into joyful, grateful, enthusiastic 2D anime speaking smiles as they thank Lili together. "
            "Preserve exact pixel alignment, lineart weight, colors, and lighting everywhere else."
        ),
    },
]


def main() -> None:
    uploaded_cache: dict[str, str] = {}
    total = len(TASKS)
    t_all = time.time()
    for idx, task in enumerate(TASKS, 1):
        dest = OUT_DIR / task["file"]
        if dest.exists() and dest.stat().st_size > 50_000:
            print(f"[{idx}/{total}] {task['file']} already exists, skipping.", flush=True)
            continue
        ref_names = []
        for rf in task["refs"]:
            if rf not in uploaded_cache:
                uploaded_cache[rf] = upload_image(OUT_DIR / rf)
            ref_names.append(uploaded_cache[rf])
        wf = build_workflow(
            prompt=task["prompt"],
            width=task["w"],
            height=task["h"],
            seed=task["seed"],
            prefix=f"ch06_{dest.stem}",
            ref_names=ref_names,
            steps=20,
        )
        print(f"[{idx}/{total}] Generating {task['file']} (Qwen-Image 2.1 FULL non-turbo, 20 steps, refs={task['refs']})...", flush=True)
        dt = run_job(wf, dest)
        print(f"    -> Saved {dest.name} ({dest.stat().st_size/1e6:.2f} MB) in {dt:.1f}s", flush=True)
    print(f"ALL {total} CHAPTER 6 ASSETS GENERATED in {(time.time()-t_all)/60:.1f} min!", flush=True)


if __name__ == "__main__":
    main()
