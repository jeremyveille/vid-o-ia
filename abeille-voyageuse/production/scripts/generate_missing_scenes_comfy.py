"""
generate_missing_scenes_comfy.py — Batch ComfyUI Qwen-Image 2.1 Turbo Generator
for the 12 missing Studio Ghibli background plates of L'Abeille Voyageuse (22-scene feature).

Follows canonical project rules:
  - Uses local ComfyUI Qwen-Image 2.1 Turbo (8 steps, euler, cfg=1.0, ~48s GPU / image on RX 6700 XT)
  - NEVER generates Lili from text alone (pure painted background plates; canonical RGBA sprites composited later!)
  - Atomic JSON checkpointing per plate so generation can resume anytime after interruption.
  - Zero paid API cost.

Usage:
  1. Launch ComfyUI Desktop (http://127.0.0.1:8188)
  2. Run: .venv/Scripts/python.exe abeille-voyageuse/production/scripts/generate_missing_scenes_comfy.py --dry-run
  3. Run: .venv/Scripts/python.exe abeille-voyageuse/production/scripts/generate_missing_scenes_comfy.py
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

ROOT = Path(__file__).resolve().parents[2]  # abeille-voyageuse/
OUT_DIR = ROOT / "production" / "scenes" / "new_plates"
CKPT_FILE = ROOT / "production" / "checkpoints" / "missing_plates_checkpoint.json"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CKPT_FILE.parent.mkdir(parents=True, exist_ok=True)

COMFY_URL = "http://127.0.0.1:8188"
TURBO_SIGMAS = "1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568, 0"

STYLE = (
    "traditional Japanese Studio Ghibli 2D hand-painted anime background art in the style of Kazuo Oga, "
    "rich gouache and watercolor brushwork on textured paper, luminous painted cumulus clouds, "
    "delicate individually painted wildflowers and grass blades, warm golden-hour sunlight with soft violet-blue shadows, "
    "nostalgic 1990s theatrical anime film aesthetic, strictly 2D traditional animation art, no characters, no bees"
)

NEG = (
    "3D render, CGI, Pixar, Blender, plastic glossy highlights, photorealistic photo, "
    "human child, human girl, people, text, watermark, subtitle, logo, UI, blurry, oversaturated neon"
)

PLATES = [
    ("bg_s04_atelier_depart", "S04", "p.4", 7104,
     f"Cozy sunlit wooden interior of a fairytale beehive cottage, small round wooden table by an open arched window with flowers, "
     f"a tiny folded parchment treasure map, a glowing golden glass honey jar, warm dappled morning sunbeams across wood planks, {STYLE}"),
    ("bg_s06_fontaine_jardin", "S06", "p.4", 7106,
     f"Fragrant secret spring garden with an ancient mossy carved stone fountain sparkling with clear water, "
     f"floral stone arches, lavender and wildflowers lining a cobblestone path, gentle dappled sunbeams, {STYLE}"),
    ("bg_s10_tulipes_ballerines", "S10", "p.7", 7110,
     f"Playful enchanted meadow path lined with tall multicolored tulips in pink, yellow, red, and violet gently curving as if dancing in a warm spring breeze, "
     f"luminous soft morning sky and fluttering distant petals, {STYLE}"),
    ("bg_s12_roses_confiture", "S12", "p.8", 7112,
     f"Elegant sun-drenched rose garden filled with soft velvety pink and blush-red roses sparkling with morning dew, "
     f"a small rustic glass jar of glowing amber rose jam resting on a mossy stone bench, {STYLE}"),
    ("bg_s14a_cascade_carte", "S14", "p.8", 7114,
     f"Hidden fairytale forest glade with a sparkling silver waterfall cascading into a crystal pool, soft mist catching a delicate rainbow, "
     f"mossy boulders, wildflowers, lush painted canopy leaves, {STYLE}"),
    ("bg_s14b_piquenique_amis", "S14", "p.2/8", 7115,
     f"Charming sunny meadow picnic blanket with red-and-white gingham cloth, tiny porcelain teapot, teacups, golden honey jar and small pastries, "
     f"surrounded by wildflowers and warm golden afternoon light, open grassy space for woodland friends, {STYLE}"),
    ("bg_s15_fleur_rose_fatiguee", "S15", "p.9", 7116,
     f"Calm meadow beside a gentle sparkling stream with one tall soft pink flower drooping gently in warm afternoon light, "
     f"tender watercolor atmosphere, soft green reeds and sunlit hills in the distance, {STYLE}"),
    ("bg_s18_coucher_soleil_petale", "S18", "p.10", 7118,
     f"Poetic sunset vista viewed from a giant velvety pink flower petal perched on a hilltop overlooking a golden valley and glowing river, "
     f"a tiny glowing honey jar beside the petal edge, coral amber and lilac painted sunset clouds, {STYLE}"),
    ("bg_s21a_printemps_cerisiers", "S21", "p.13", 7121,
     f"Dreamy pastel spring hillside crowned with blooming pink cherry blossom trees, delicate petals drifting across lush emerald meadows, "
     f"bright soft azure sky with fluffy cumulus clouds, {STYLE}"),
    ("bg_s21b_ete_plage_fleurs", "S21", "p.13", 7122,
     f"Radiant summer coastline viewed from a sunny grassy dune blooming with red poppies and lavender overlooking calm turquoise sea and golden sand, "
     f"warm luminous sky and distant white sailboat, {STYLE}"),
    ("bg_s21c_automne_champignons", "S21", "p.13", 7123,
     f"Warm golden autumn woodland clearing carpeted with copper and amber fallen leaves, cute red-capped mushrooms beside mossy roots, "
     f"slanted honey-gold afternoon sunbeams filtering through orange maples, {STYLE}"),
    ("bg_s21d_hiver_neige_bonhomme", "S21", "p.13", 7124,
     f"Peaceful snowy winter meadow at blue-gold twilight, a gentle little smiling snowman wearing a scarf, soft falling snowflakes, "
     f"distant rustic wooden beehive cottage glowing warmly from within, {STYLE}"),
]


def load_ckpt() -> dict:
    if CKPT_FILE.exists():
        return json.loads(CKPT_FILE.read_text(encoding="utf-8"))
    return {"completed": {}}


def save_ckpt(data: dict) -> None:
    CKPT_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def comfy_alive() -> bool:
    try:
        with urllib.request.urlopen(f"{COMFY_URL}/system_stats", timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def build_t2i_workflow(prompt: str, seed: int, prefix: str) -> dict:
    """Minimal verified Qwen-Image 2.1 Turbo 8-step T2I graph (1280x720 16:9)."""
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "qwen_image_2.1_turbo_int8_convrot.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_8b_int8_convrot.safetensors", "type": "qwen_image", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_image_vae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": ["2", 0]}},
        "6": {"class_type": "EmptySD3LatentImage", "inputs": {"width": 1280, "height": 720, "batch_size": 1}},
        "7": {"class_type": "ManualSigmas", "inputs": {"sigmas": TURBO_SIGMAS}},
        "8": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "9": {"class_type": "SamplerCustom", "inputs": {
            "model": ["1", 0], "add_noise": True, "noise_seed": seed, "cfg": 1.0,
            "positive": ["4", 0], "negative": ["5", 0], "sampler": ["8", 0],
            "sigmas": ["7", 0], "latent_image": ["6", 0],
        }},
        "10": {"class_type": "VAEDecode", "inputs": {"samples": ["9", 0], "vae": ["3", 0]}},
        "11": {"class_type": "SaveImage", "inputs": {"images": ["10", 0], "filename_prefix": prefix}},
    }


def submit_and_wait(wf: dict, out_png: Path, timeout_s: int = 900) -> None:
    cid = str(uuid.uuid4())
    body = json.dumps({"prompt": wf, "client_id": cid}).encode("utf-8")
    req = urllib.request.Request(f"{COMFY_URL}/prompt", data=body, headers={"Content-Type": "application/json"})
    pid = json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"))["prompt_id"]
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        hist = json.loads(urllib.request.urlopen(f"{COMFY_URL}/history/{pid}", timeout=30).read().decode("utf-8"))
        if pid in hist:
            outs = hist[pid].get("outputs", {})
            for node_out in outs.values():
                imgs = node_out.get("images", [])
                if imgs:
                    fn = imgs[0]["filename"]
                    sub = imgs[0].get("subfolder", "")
                    q = urllib.parse.urlencode({"filename": fn, "subfolder": sub, "type": "output"})
                    data = urllib.request.urlopen(f"{COMFY_URL}/view?{q}", timeout=60).read()
                    out_png.write_bytes(data)
                    return
            raise RuntimeError(f"Job {pid} finished without image outputs: {hist[pid].get('status')}")
        time.sleep(3.0)
    raise TimeoutError(f"Job {pid} timed out after {timeout_s}s")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", nargs="*", help="Optional subset of plate IDs")
    args = ap.parse_args()

    ckpt = load_ckpt()
    targets = [p for p in PLATES if not args.only or p[0] in args.only]
    if args.dry_run:
        print(f"[DRY-RUN] {len(targets)} plates configured (ComfyUI running={comfy_alive()}):")
        for pid, sc, pg, seed, _ in targets:
            st = "DONE" if pid in ckpt["completed"] else "PENDING"
            print(f"  [{st:7s}] {pid:30s} ({sc}, PDF {pg}, seed={seed})")
        return 0

    if not comfy_alive():
        print(f"[ERROR] ComfyUI is not running at {COMFY_URL}. Launch it first, then re-run.")
        return 2

    for pid, sc, pg, seed, prompt in targets:
        out_png = OUT_DIR / f"{pid}.png"
        if pid in ckpt["completed"] and out_png.exists():
            print(f"[SKIP] {pid} already generated.")
            continue
        print(f"[GEN] {pid} ({sc}, PDF {pg}, seed={seed})...", flush=True)
        t0 = time.time()
        wf = build_t2i_workflow(prompt, seed, f"abeille_22s/{pid}")
        submit_and_wait(wf, out_png)
        dt = time.time() - t0
        ckpt["completed"][pid] = {"file": str(out_png), "scene": sc, "pdf": pg, "seed": seed, "elapsed_s": round(dt, 1)}
        save_ckpt(ckpt)
        print(f"[OK] {pid} -> {out_png.name} ({dt:.1f}s)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
