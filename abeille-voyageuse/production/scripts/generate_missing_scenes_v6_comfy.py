"""
generate_missing_scenes_v6_comfy.py — V6 Local ComfyUI Generator for ALL missing BD plates,
p. 12 dream medallions & still life, p. 13 props, p. 15 canonical still, and secondary cast
sprites (closed / talk / blink RGBA with #FFFFFF matting & de-fringing).

Pipeline (matching verified generate_ch06_canonical_lili.py):
  - qwen_image_2.1_turbo_int8_convrot.safetensors (8 steps, ManualSigmas, euler, cfg=1.0)
  - QwenImage21Cache(device="gpu", dtype="int8")
  - CLIPLoader("qwen3vl_8b_int8_convrot.safetensors", type="qwen_image", device="cpu")
  - VAELoader("qwen_image_2.1_vae_bf16.safetensors")
  - TextEncodeQwenImage21 + SamplerCustomAdvanced + VAEDecode + 4x-UltraSharp.pth
  - Atomic checkpointing in production/checkpoints/v6_plates.json
  - Per-job timeout + 1 retry on transient error
  - Uses ONLY .venv packages (cv2, PIL, numpy, stdlib).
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

ROOT = Path(__file__).resolve().parents[2]  # abeille-voyageuse/
OUT_DIR = ROOT / "production" / "scenes" / "new_plates"
CKPT_FILE = ROOT / "production" / "checkpoints" / "v6_plates.json"
ACTORS_DIR = ROOT / "assets" / "actors"
PILOT_DIR = ROOT / "assets" / "pilot_ch06"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CKPT_FILE.parent.mkdir(parents=True, exist_ok=True)

COMFY_URL = "http://127.0.0.1:8188"
TURBO_SIGMAS = "1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568, 0"

STYLE_BG = (
    "traditional Japanese Studio Ghibli 2D hand-painted anime background art in the style of Kazuo Oga, "
    "rich gouache and watercolor brushwork on textured paper, luminous painted cumulus clouds, "
    "delicate individually painted wildflowers and grass blades, warm golden-hour sunlight with soft violet-blue shadows, "
    "nostalgic 1990s theatrical anime film aesthetic, strictly 2D traditional animation art, no characters, no bees"
)

STYLE_SPRITE = (
    "charming 2D hand-drawn fairytale anime illustration matching traditional gouache storybook art, "
    "warm brown ink outlines, soft cel-shaded watercolor coloring, expressive cute cartoon proportions, "
    "isolated centered full-body subject on a pure solid flat #FFFFFF white background, no cast shadow on floor, no text"
)

NEG_BG = (
    "3D render, CGI, Pixar, Blender, plastic glossy highlights, photorealistic photo, "
    "human child, human girl, people, text, watermark, subtitle, logo, UI, blurry, oversaturated neon"
)

NEG_SPRITE = (
    "3D render, CGI, photorealistic, human child, human girl, honeybee girl, multiple characters, "
    "background scenery, grass floor, sky, shadow on floor, text, watermark, blurry, cropped"
)


# ---------------------------------------------------------------------------
# Asset Catalogs
# ---------------------------------------------------------------------------

BG_PLATES = [
    ("bg_s04_atelier_depart", "S02", "p.4", 7104, (1280, 720),
     f"Cozy sunlit wooden interior of a fairytale beehive cottage, small round wooden table by an open arched window with flowers, "
     f"a tiny folded parchment treasure map, a glowing golden glass honey jar, warm dappled morning sunbeams across wood planks, {STYLE_BG}"),
    ("bg_s06_fontaine_jardin", "S04", "p.4", 7106, (1280, 720),
     f"Fragrant secret spring garden with an ancient mossy carved stone fountain sparkling with clear water, "
     f"floral stone arches, lavender and wildflowers lining a cobblestone path, gentle dappled sunbeams, {STYLE_BG}"),
    ("bg_s10_tulipes_ballerines", "S07", "p.7", 7110, (1280, 720),
     f"Playful enchanted meadow path lined with tall multicolored tulips in pink, yellow, red, and violet gently curving in a warm spring breeze, "
     f"luminous soft morning sky and fluttering distant petals, open center space for foreground flower sprites, {STYLE_BG}"),
    ("bg_s12_roses_confiture", "S09", "p.8", 7112, (1280, 720),
     f"Elegant sun-drenched rose garden filled with soft velvety pink and blush-red roses sparkling with morning dew, "
     f"a small rustic glass jar of glowing amber rose jam resting on a mossy stone bench, {STYLE_BG}"),
    ("bg_s14a_cascade_carte", "S11", "p.8", 7114, (1280, 720),
     f"Hidden fairytale forest glade with a sparkling silver waterfall cascading into a crystal pool, soft mist catching a delicate rainbow, "
     f"mossy boulders, wildflowers, lush painted canopy leaves, {STYLE_BG}"),
    ("bg_s14b_piquenique_amis", "S12", "p.2/8", 7115, (1280, 720),
     f"Charming sunny meadow picnic blanket with red-and-white gingham cloth, tiny porcelain teapot, teacups, golden honey jar and small pastries, "
     f"surrounded by wildflowers and warm golden afternoon light, open grassy space for woodland friends, {STYLE_BG}"),
    ("bg_s15_fleur_rose_fatiguee", "S13", "p.9", 7116, (1280, 720),
     f"Calm meadow beside a gentle sparkling stream with one tall soft pink flower drooping gently and tiredly in warm afternoon light, "
     f"tender watercolor atmosphere, soft green reeds and sunlit hills in the distance, {STYLE_BG}"),
    ("bg_s18_coucher_soleil_petale", "S16", "p.10", 7118, (1280, 720),
     f"Poetic sunset vista viewed from a giant velvety pink flower petal perched on a hilltop overlooking a golden valley and glowing river, "
     f"a tiny glowing honey jar beside the petal edge, coral amber and lilac painted sunset clouds, {STYLE_BG}"),
    ("bg_s21a_printemps_cerisiers", "S19", "p.13", 7121, (1280, 720),
     f"Dreamy pastel spring hillside crowned with blooming pink cherry blossom trees, delicate petals drifting across lush emerald meadows, "
     f"bright soft azure sky with fluffy cumulus clouds, {STYLE_BG}"),
    ("bg_s21b_ete_plage_fleurs", "S19", "p.13", 7122, (1280, 720),
     f"Radiant summer coastline viewed from a sunny grassy dune blooming with red poppies and lavender overlooking calm turquoise sea and golden sand, "
     f"warm luminous sky and distant white sailboat, {STYLE_BG}"),
    ("bg_s21c_automne_champignons", "S19", "p.13", 7123, (1280, 720),
     f"Warm golden autumn woodland clearing carpeted with copper and amber fallen leaves, cute red-capped mushrooms beside mossy roots, "
     f"slanted honey-gold afternoon sunbeams filtering through orange maples, {STYLE_BG}"),
    ("bg_s21d_hiver_neige_bonhomme", "S19", "p.13", 7124, (1280, 720),
     f"Peaceful snowy winter meadow at blue-gold twilight, a gentle little smiling snowman wearing a scarf, soft falling snowflakes, "
     f"distant rustic wooden beehive cottage glowing warmly from within, {STYLE_BG}"),
    ("still_p12_chapeau_carte_miel", "S18", "p.12", 7125, (1280, 720),
     f"Poetic twilight close-up still life resting on lush meadow grass and wildflowers: a golden woven straw sunhat decorated with a pink flower, "
     f"a small folded parchment map beside it, and a glowing glass honey jar with beige label, soft starlight and warm firefly glow, {STYLE_BG}"),
]

BG_EDITS = [
    ("bg_s15_fleur_rose_eveillee", "bg_s15_fleur_rose_fatiguee", "S13", "p.9", 7119, (1280, 720),
     "Keep the entire hand-painted Studio Ghibli meadow, sparkling blue stream, distant sunlit hills, reeds, grass, and sky 100% identical to the input image. "
     "ONLY transform the single drooping pink flower on the left into a tall, straight, upright blooming pink fairytale flower standing proudly vertical "
     "with its open radiant pink petals lifted joyfully toward the warm golden sunlight and surrounded by subtle glowing golden pollen sparkles. "
     "Remove the downward droop completely; no bees, no new characters."),
]

MEDALLIONS = [
    ("medallion_tournesols", "S18", "p.12", 7131, (768, 768),
     f"Circular fairytale vignette of a radiant golden sunflower field under warm summer sky, hand-painted Studio Ghibli gouache brushwork, "
     f"luminous golden petals, soft glowing edges, strictly 2D traditional animation art, no characters, no text"),
    ("medallion_muguet_papillon", "S18", "p.12", 7132, (768, 768),
     f"Circular fairytale vignette of delicate white lily-of-the-valley flower bells in morning dew with one tiny luminous sky-blue butterfly hovering gently, "
     f"hand-painted Studio Ghibli watercolor gouache, soft emerald foliage, strictly 2D traditional animation art, no text"),
    ("medallion_cerisiers_roses", "S18", "p.12", 7133, (768, 768),
     f"Circular fairytale vignette of a dreamy pink cherry blossom and blooming garden rose bower bathed in warm evening light, drifting petals, "
     f"hand-painted Studio Ghibli gouache brushwork, strictly 2D traditional animation art, no characters, no text"),
]

P13_PROPS = [
    ("prop_p13_glace_fleur", "S19", "p.13", 7141, (768, 768),
     f"A cute waffle ice cream cone with creamy vanilla and strawberry scoops resting upright inside a soft pink seaside flower blossom, {STYLE_SPRITE}"),
    ("prop_p13_ecureuil_champignons", "S19", "p.13", 7142, (768, 768),
     f"A cluster of charming red-capped autumn fairytale mushrooms nestled among golden-orange fallen maple leaves and mossy twigs, {STYLE_SPRITE}"),
]

# Secondary cast: (base_id, scene, pdf, seed, prompt, speak_states)
SECONDARY_SPRITES = [
    ("tulipes", "S07", "p.7", 7201,
     f"Three cheerful anthropomorphic fairytale tulips (pink, golden-yellow, violet) on slender green stems dancing like playful ballerinas, "
     f"cute smiling cartoon eyes and gently closed sweet smiling mouths, {STYLE_SPRITE}", True),
    ("marguerites", "S08", "p.7", 7202,
     f"Two sweet shy white cartoon daisies with golden centers, rosy blushing cheeks, expressive gentle eyes, and cute gently closed sweet smiling mouths, "
     f"warm green leaves and stems, {STYLE_SPRITE}", True),
    ("roses", "S09", "p.8", 7203,
     f"Two elegant velvety pink-coral fairytale roses sparkling with tiny dewdrops, gentle expressive cartoon eyes and sweet closed smiling mouths, {STYLE_SPRITE}", True),
    ("fleur_rose", "S13", "p.9", 7204,
     f"One tall charming soft-pink fairytale flower with layered rounded petals, warm green stem and leaves, cute expressive eyes and gentle closed mouth, {STYLE_SPRITE}", True),
    ("lapin", "S12", "p.2/8", 7205,
     f"Cute fluffy cream-white fairytale woodland rabbit sitting warmly facing slightly left, gentle big sparkling eyes, rosy cheeks, sweet closed smile, {STYLE_SPRITE}", True),
    ("oiseau_bleu", "S12", "p.2/8", 7206,
     f"Charming plump little sky-blue fairytale songbird with soft cream chest, gentle sparkling dark eyes, cute closed beak in a warm smile, {STYLE_SPRITE}", True),
    ("poussin", "S12", "p.2", 7207,
     f"Tiny fluffy golden-yellow baby chick with round soft feathers, cute dark sparkling eyes, rosy cheeks, tiny closed orange beak smiling warmly, {STYLE_SPRITE}", True),
    ("coccinelle", "S12/S17", "p.2/8/11", 7208,
     f"Tiny adorable glossy red ladybug with black polka dots, cute expressive cartoon eyes and gentle smile, {STYLE_SPRITE}", False),
    ("ecureuil", "S19", "p.13", 7209,
     f"Cute fluffy russet-orange autumn woodland squirrel sitting with bushy curved tail holding a tiny acorn, sparkling eyes and sweet closed smile, {STYLE_SPRITE}", "blink_only"),
]


# ---------------------------------------------------------------------------
# ComfyUI HTTP & Image Helpers
# ---------------------------------------------------------------------------

def comfy_alive() -> bool:
    try:
        with urllib.request.urlopen(f"{COMFY_URL}/system_stats", timeout=4) as r:
            return r.status == 200
    except Exception:
        return False


def free_comfy_cache(unload_models: bool = False) -> None:
    try:
        req = urllib.request.Request(
            f"{COMFY_URL}/free",
            data=json.dumps({"unload_models": unload_models, "free_memory": True}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=20).read()
    except Exception:
        pass


def upload_image(path: Path) -> str:
    boundary = f"----V6Plates{uuid.uuid4().hex}"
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


def build_turbo_t2i_workflow(prompt: str, neg: str, w: int, h: int, seed: int, prefix: str,
                             clip_device: str = "cpu", upscale: bool = False) -> dict:
    wf = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "qwen_image_2.1_turbo_int8_convrot.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "QwenImage21Cache", "inputs": {"model": ["1", 0], "device": "gpu", "dtype": "int8"}},
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_8b_int8_convrot.safetensors", "type": "qwen_image", "device": clip_device}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_image_2.1_vae_bf16.safetensors"}},
        "5": {
            "class_type": "TextEncodeQwenImage21",
            "inputs": {
                "clip": ["3", 0],
                "prompt": prompt,
                "negative_prompt": neg,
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
    }
    if upscale:
        wf["14"] = {"class_type": "UpscaleModelLoader", "inputs": {"model_name": "4x-UltraSharp.pth"}}
        wf["15"] = {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["14", 0], "image": ["8", 0]}}
        wf["9"] = {"class_type": "SaveImage", "inputs": {"images": ["15", 0], "filename_prefix": prefix}}
    else:
        wf["9"] = {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": prefix}}
    return wf


def build_turbo_edit_workflow(prompt: str, neg: str, ref_name: str, w: int, h: int, seed: int, prefix: str,
                              clip_device: str = "cpu", upscale: bool = False) -> dict:
    wf = build_turbo_t2i_workflow(prompt, neg, w, h, seed, prefix, clip_device=clip_device, upscale=upscale)
    wf["21"] = {"class_type": "LoadImage", "inputs": {"image": ref_name}}
    wf["5"]["inputs"]["vae"] = ["4", 0]
    wf["5"]["inputs"]["images.image_1"] = ["21", 0]
    return wf


def build_upscale_only_workflow(ref_name: str, prefix: str) -> dict:
    return {
        "1": {"class_type": "LoadImage", "inputs": {"image": ref_name}},
        "2": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": "4x-UltraSharp.pth"}},
        "3": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["2", 0], "image": ["1", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["3", 0], "filename_prefix": prefix}},
    }


def run_job_with_retry(wf: dict, dest: Path, timeout_s: int = 1200, retries: int = 1) -> float:
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            t0 = time.time()
            payload = json.dumps({"prompt": wf, "client_id": f"v6p-{uuid.uuid4().hex[:8]}"}).encode()
            req = urllib.request.Request(f"{COMFY_URL}/prompt", data=payload, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=60) as resp:
                res = json.loads(resp.read().decode())
            if res.get("node_errors"):
                raise RuntimeError(f"Node errors: {res['node_errors']}")
            pid = res["prompt_id"]
            while time.time() - t0 < timeout_s:
                with urllib.request.urlopen(f"{COMFY_URL}/history/{pid}", timeout=30) as r:
                    hist = json.loads(r.read().decode())
                if pid in hist:
                    entry = hist[pid]
                    st = entry.get("status", {})
                    if st.get("status_str") == "error":
                        raise RuntimeError(f"ComfyUI error on {dest.name}: {json.dumps(st)[:500]}")
                    if st.get("completed") or st.get("status_str") == "success":
                        img_info = entry["outputs"]["9"]["images"][0]
                        q = urllib.parse.urlencode({
                            "filename": img_info["filename"],
                            "subfolder": img_info.get("subfolder", ""),
                            "type": img_info.get("type", "output"),
                        })
                        with urllib.request.urlopen(f"{COMFY_URL}/view?{q}", timeout=60) as r2:
                            dest.write_bytes(r2.read())
                        return time.time() - t0
                time.sleep(2.5)
            raise TimeoutError(f"Timed out after {timeout_s}s on {dest.name}")
        except Exception as exc:
            last_err = exc
            if attempt < retries:
                print(f"    [RETRY] {dest.name} attempt {attempt + 1} failed ({exc}), retrying after cache free...", flush=True)
                free_comfy_cache(unload_models=False)
                time.sleep(3.0)
    raise RuntimeError(f"Failed {dest.name} after {retries + 1} attempts: {last_err}")


def matte_white_to_rgba_defringed(src_rgb_path: Path, out_rgba_path: Path, target_size: tuple[int, int] = (1024, 1024)) -> None:
    """
    Extract clean RGBA from a solid #FFFFFF background using flood-fill + chroma-distance
    soft matte and edge un-premultiplication de-fringing (zero white halos!).
    """
    im = Image.open(src_rgb_path).convert("RGB").resize(target_size, Image.Resampling.LANCZOS)
    rgb = np.array(im, dtype=np.float32) / 255.0
    h, w = rgb.shape[:2]

    # Flood-fill from corners on near-white background to avoid punching out interior white petals/eyes!
    u8 = (rgb * 255.0).astype(np.uint8)
    dist_white = np.max(255.0 - u8.astype(np.float32), axis=2)
    bg_cand = (dist_white < 26.0).astype(np.uint8) * 255
    ff = np.zeros((h + 2, w + 2), dtype=np.uint8)
    for sx, sy in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (w // 2, 0), (0, h // 2), (w - 1, h // 2)]:
        if bg_cand[sy, sx] > 0 and ff[sy + 1, sx + 1] == 0:
            cv2.floodFill(bg_cand, ff, (sx, sy), 128, loDiff=(10,), upDiff=(10,), flags=cv2.FLOODFILL_MASK_ONLY | (255 << 8))
    ext_bg = (ff[1:-1, 1:-1] > 0).astype(np.float32)

    # Soft boundary transition along exterior background border (zero white re-injection)
    bg_dil = cv2.dilate(ext_bg, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    border = (bg_dil > 0) & (ext_bg == 0)
    alpha = 1.0 - ext_bg
    edge_a = np.clip((dist_white - 10.0) / 30.0, 0.0, 1.0)
    alpha = np.where(border, np.minimum(alpha, edge_a), alpha)
    alpha = np.clip((alpha - 0.06) / 0.94, 0.0, 1.0)

    fringe = (alpha > 0.03) & (alpha < 0.92)
    for ch in range(3):
        c = rgb[:, :, ch]
        rec = np.clip((c - (1.0 - alpha)) / np.maximum(alpha, 0.12), 0.0, 1.0)
        rgb[:, :, ch] = np.where(fringe, rec, c)

    opaque = (alpha >= 0.88).astype(np.uint8)
    if np.any(opaque):
        _, nearest_idx = cv2.distanceTransformWithLabels((1 - opaque).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
        ys_op, xs_op = np.where(opaque > 0)
        flat_idx = np.clip(nearest_idx - 1, 0, len(ys_op) - 1)
        nearest_rgb = rgb[ys_op[flat_idx], xs_op[flat_idx]]
        bg_edge = (cv2.dilate((alpha < 0.03).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))) > 0) & (alpha > 0.01) & (alpha < 0.90)
        contamin = bg_edge & ((rgb.mean(axis=2) > 0.50) | (alpha < 0.65))
        rgb = np.where(contamin[:, :, None], nearest_rgb, rgb)
        alpha = np.where(bg_edge, np.clip((alpha - 0.12) / 0.88, 0.0, 1.0), alpha)

    rgb = np.where(alpha[:, :, None] > 0.005, rgb, 0.0)

    out_arr = np.dstack([
        np.clip(rgb * 255.0 + 0.5, 0, 255).astype(np.uint8),
        np.clip(alpha * 255.0 + 0.5, 0, 255).astype(np.uint8),
    ])
    Image.fromarray(out_arr, mode="RGBA").save(out_rgba_path)


def make_circular_medallion_rgba(src_rgb_path: Path, out_rgba_path: Path, size: int = 768) -> None:
    im = Image.open(src_rgb_path).convert("RGB").resize((size, size), Image.Resampling.LANCZOS)
    rgb = np.array(im, dtype=np.uint8)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    r = np.sqrt((xx - size * 0.5) ** 2 + (yy - size * 0.5) ** 2) / (size * 0.47)
    alpha = np.clip((1.0 - r) / 0.08, 0.0, 1.0)
    alpha = (alpha * 255.0).astype(np.uint8)
    rgba = np.dstack([rgb, alpha])
    Image.fromarray(rgba, mode="RGBA").save(out_rgba_path)


def prepare_canonical_p15_ref(tmp_dir: Path) -> Path:
    """Square white-matted canonical Lili ref for p. 15 waving still."""
    src = ACTORS_DIR / "lili_pollen.png"
    im = Image.open(src).convert("RGBA")
    size = 768
    im.thumbnail((int(size * 0.84), int(size * 0.84)), Image.Resampling.LANCZOS)
    white = Image.new("RGB", (size, size), (255, 255, 255))
    ox, oy = (size - im.width) // 2, (size - im.height) // 2
    white.paste(im, (ox, oy), im)
    out = tmp_dir / "_ref_p15_lili.png"
    white.save(out)
    return out


# ---------------------------------------------------------------------------
# Checkpoint & Manifest Planning
# ---------------------------------------------------------------------------

def load_ckpt() -> dict:
    if CKPT_FILE.exists():
        return json.loads(CKPT_FILE.read_text(encoding="utf-8"))
    return {"completed": {}}


def save_ckpt(data: dict) -> None:
    tmp = CKPT_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(CKPT_FILE)


def enumerate_all_items() -> list[dict]:
    items: list[dict] = []
    for pid, sc, pg, seed, (w, h), prompt in BG_PLATES:
        items.append({"id": pid, "kind": "bg_t2i", "scene": sc, "pdf": pg, "seed": seed, "w": w, "h": h, "prompt": prompt})
    for pid, ref_id, sc, pg, seed, (w, h), prompt in BG_EDITS:
        items.append({"id": pid, "kind": "bg_edit", "ref_id": ref_id, "scene": sc, "pdf": pg, "seed": seed, "w": w, "h": h, "prompt": prompt})
    for pid, sc, pg, seed, (w, h), prompt in MEDALLIONS:
        items.append({"id": pid, "kind": "medallion", "scene": sc, "pdf": pg, "seed": seed, "w": w, "h": h, "prompt": prompt})
    for pid, sc, pg, seed, (w, h), prompt in P13_PROPS:
        items.append({"id": pid, "kind": "prop_rgba", "scene": sc, "pdf": pg, "seed": seed, "w": w, "h": h, "prompt": prompt})
    items.append({
        "id": "still_p15_lili_generique",
        "kind": "p15_canonical_still",
        "scene": "credits_final",
        "pdf": "p.15",
        "seed": 7150,
        "w": 768,
        "h": 768,
        "prompt": (
            "Keep the exact cute round yellow-and-black striped cartoon honeybee Lili, exact big sparkling dark amber-brown eyes "
            "with double white catchlights, rosy cheeks, fluffy cream neck ruff, golden straw sunhat with pink flower, "
            "two curved antennae, brown leather backpack, translucent wings, 2D gouache cartoon style, and pure solid #FFFFFF white background "
            "100% identical to the input image. "
            "Remove the woven pollen basket from her paws and pose her happily waving her right paw outward in a cheerful friendly farewell gesture "
            "matching a classic illustrated book closing portrait. Preserve face, eyes, and proportions strictly."
        ),
    })
    for base, sc, pg, seed, prompt, speak in SECONDARY_SPRITES:
        if speak is False:
            items.append({"id": f"sprite_{base}", "kind": "sprite_base", "base": base, "scene": sc, "pdf": pg, "seed": seed, "w": 768, "h": 768, "prompt": prompt})
        else:
            base_id = f"sprite_{base}_closed"
            items.append({"id": base_id, "kind": "sprite_base", "base": base, "scene": sc, "pdf": pg, "seed": seed, "w": 768, "h": 768, "prompt": prompt})
            if speak is True:
                items.append({
                    "id": f"sprite_{base}_talk", "kind": "sprite_edit", "ref_id": base_id, "state": "talk",
                    "scene": sc, "pdf": pg, "seed": seed + 100, "w": 768, "h": 768,
                    "prompt": (
                        "Keep the entire 2D cartoon character/flower, eyes, outline, colors, pose, and pure solid #FFFFFF white background "
                        "100% identical to the input image. ONLY open the mouth/beak cheerfully as if speaking happily. "
                        "Preserve exact pixel alignment everywhere else."
                    ),
                })
            items.append({
                "id": f"sprite_{base}_blink", "kind": "sprite_edit", "ref_id": base_id, "state": "blink",
                "scene": sc, "pdf": pg, "seed": seed + 200, "w": 768, "h": 768,
                "prompt": (
                    "Keep the entire 2D cartoon character/flower, mouth, outline, colors, pose, and pure solid #FFFFFF white background "
                    "100% identical to the input image. ONLY close the eyes into warm, happy upward-curved blinking eyelids in dark brown ink. "
                    "Preserve exact pixel alignment everywhere else."
                ),
            })
    return items


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="Print generation plan without calling ComfyUI")
    ap.add_argument("--only", nargs="*", help="Subset of item IDs to generate")
    ap.add_argument("--force", action="store_true", help="Regenerate even if already completed")
    ap.add_argument("--clip-device", default="cpu", choices=["cpu", "default"], help="CLIPLoader device (default: cpu per SPEC.md)")
    ap.add_argument("--timeout", type=int, default=1200, help="Per-job ComfyUI timeout in seconds")
    args = ap.parse_args()

    ckpt = load_ckpt()
    all_items = enumerate_all_items()
    targets = [it for it in all_items if not args.only or it["id"] in args.only]

    if args.dry_run:
        print(f"[DRY-RUN] V6 Missing Plates & Secondary Sprites ({len(targets)} items, ComfyUI alive={comfy_alive()}):")
        for it in targets:
            out_png = OUT_DIR / f"{it['id']}.png"
            done = (it["id"] in ckpt["completed"]) and out_png.exists() and not args.force
            st = "DONE" if done else "PENDING"
            print(f"  [{st:7s}] {it['id']:34s} | {it['kind']:20s} | {it['scene']:13s} ({it['pdf']}) seed={it['seed']}")
        return 0

    if not comfy_alive():
        print(f"[ERROR] ComfyUI is not running at {COMFY_URL}. Start ComfyUI first.", file=sys.stderr)
        return 2

    tmp_dir = OUT_DIR / "_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    uploaded_cache: dict[str, str] = {}

    def get_uploaded(path: Path) -> str:
        k = str(path.resolve())
        if k not in uploaded_cache:
            uploaded_cache[k] = upload_image(path)
        return uploaded_cache[k]

    for idx, it in enumerate(targets, 1):
        pid = it["id"]
        out_png = OUT_DIR / f"{pid}.png"
        if not args.force and pid in ckpt["completed"] and out_png.exists() and out_png.stat().st_size > 20_000:
            print(f"[{idx}/{len(targets)}] [SKIP] {pid} already exists.", flush=True)
            continue

        kind = it["kind"]
        print(f"[{idx}/{len(targets)}] [GEN] {pid} ({kind}, {it['scene']}, {it['pdf']})...", flush=True)
        raw_tmp = tmp_dir / f"{pid}_raw.png"
        t0 = time.time()

        if kind == "bg_t2i":
            wf = build_turbo_t2i_workflow(
                it["prompt"], NEG_BG, it["w"], it["h"], it["seed"],
                f"v6_plates/{pid}", clip_device=args.clip_device, upscale=False,
            )
            run_job_with_retry(wf, raw_tmp, timeout_s=args.timeout, retries=1)
            Image.open(raw_tmp).convert("RGB").resize((1920, 1080), Image.Resampling.LANCZOS).save(out_png)

        elif kind == "bg_edit":
            ref_png = OUT_DIR / f"{it['ref_id']}.png"
            if not ref_png.exists():
                raise FileNotFoundError(f"Missing reference plate {ref_png} for {pid}")
            ref_small = tmp_dir / f"{it['ref_id']}_1280.png"
            Image.open(ref_png).convert("RGB").resize((1280, 720), Image.Resampling.LANCZOS).save(ref_small)
            wf = build_turbo_edit_workflow(
                it["prompt"], NEG_BG, get_uploaded(ref_small), it["w"], it["h"], it["seed"],
                f"v6_plates/{pid}", clip_device=args.clip_device, upscale=False,
            )
            run_job_with_retry(wf, raw_tmp, timeout_s=args.timeout, retries=1)
            Image.open(raw_tmp).convert("RGB").resize((1920, 1080), Image.Resampling.LANCZOS).save(out_png)

        elif kind == "medallion":
            wf = build_turbo_t2i_workflow(
                it["prompt"], NEG_BG, it["w"], it["h"], it["seed"],
                f"v6_plates/{pid}", clip_device=args.clip_device, upscale=False,
            )
            run_job_with_retry(wf, raw_tmp, timeout_s=args.timeout, retries=1)
            make_circular_medallion_rgba(raw_tmp, out_png, size=768)

        elif kind == "prop_rgba":
            wf = build_turbo_t2i_workflow(
                it["prompt"], NEG_SPRITE, it["w"], it["h"], it["seed"],
                f"v6_plates/{pid}", clip_device=args.clip_device, upscale=False,
            )
            run_job_with_retry(wf, raw_tmp, timeout_s=args.timeout, retries=1)
            matte_white_to_rgba_defringed(raw_tmp, out_png, target_size=(1024, 1024))

        elif kind == "p15_canonical_still":
            ref_p15 = prepare_canonical_p15_ref(tmp_dir)
            wf = build_turbo_edit_workflow(
                it["prompt"], NEG_SPRITE, get_uploaded(ref_p15), it["w"], it["h"], it["seed"],
                f"v6_plates/{pid}", clip_device=args.clip_device, upscale=False,
            )
            run_job_with_retry(wf, raw_tmp, timeout_s=args.timeout, retries=1)
            matte_white_to_rgba_defringed(raw_tmp, out_png, target_size=(1280, 1280))

        elif kind == "sprite_base":
            wf = build_turbo_t2i_workflow(
                it["prompt"], NEG_SPRITE, it["w"], it["h"], it["seed"],
                f"v6_plates/{pid}", clip_device=args.clip_device, upscale=False,
            )
            run_job_with_retry(wf, raw_tmp, timeout_s=args.timeout, retries=1)
            # Keep raw white-background 768 ref for surgical talk/blink edits
            Image.open(raw_tmp).convert("RGB").resize((768, 768), Image.Resampling.LANCZOS).save(tmp_dir / f"{pid}_white768.png")
            matte_white_to_rgba_defringed(raw_tmp, out_png, target_size=(1024, 1024))

        elif kind == "sprite_edit":
            ref_white = tmp_dir / f"{it['ref_id']}_white768.png"
            if not ref_white.exists():
                base_rgba = Image.open(OUT_DIR / f"{it['ref_id']}.png").convert("RGBA").resize((768, 768), Image.Resampling.LANCZOS)
                wbg = Image.new("RGB", (768, 768), (255, 255, 255))
                wbg.paste(base_rgba, (0, 0), base_rgba)
                wbg.save(ref_white)
            wf = build_turbo_edit_workflow(
                it["prompt"], NEG_SPRITE, get_uploaded(ref_white), it["w"], it["h"], it["seed"],
                f"v6_plates/{pid}", clip_device=args.clip_device, upscale=False,
            )
            run_job_with_retry(wf, raw_tmp, timeout_s=args.timeout, retries=1)
            matte_white_to_rgba_defringed(raw_tmp, out_png, target_size=(1024, 1024))

        dt = time.time() - t0
        raw_tmp.unlink(missing_ok=True)
        ckpt["completed"][pid] = {
            "file": str(out_png.relative_to(ROOT)),
            "kind": kind,
            "scene": it["scene"],
            "pdf": it["pdf"],
            "seed": it["seed"],
            "elapsed_s": round(dt, 1),
        }
        save_ckpt(ckpt)
        free_comfy_cache(unload_models=True)
        time.sleep(1.5)
        print(f"    [OK] {pid} -> {out_png.name} ({dt:.1f}s)", flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
