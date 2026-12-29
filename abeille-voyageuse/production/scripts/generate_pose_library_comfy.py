"""
generate_pose_library_comfy.py — Reusable 2D Drawing & 16-Part Pose Library Generator
for L'Abeille Voyageuse V6 (`abeille-voyageuse/production/pose_library/`).

Strict Canonical Rules:
  - ALWAYS conditioned on canonical Lili sprites (`assets/actors/lili_pollen.png`,
    `lili_fly.png`, `lili_lantern.png`, `assets/pilot_ch06/lili_pollen_hd_talk.png`,
    `assets/pilot_ch06/lili_fly_hd.png`).
  - NEVER text-only, NEVER "honeybee girl", NEVER geometric eye replacement!
  - Uses local ComfyUI Qwen-Image 2.1 Turbo (8 steps, ManualSigmas, euler, cfg=1.0,
    QwenImage21Cache(gpu, int8), CLIPLoader(cpu), qwen_image_2.1_vae_bf16, 4x-UltraSharp).
  - Pure #FFFFFF matting + edge un-premultiplication de-fringing.
  - Segments every orientation into 16 independent RGBA parts on a common 1024x1024
    canvas with occlusion inpainting (cv2.inpaint) behind rotating joints and explicit
    per-orientation z_order.
  - Writes pinned `manifest.json` matching SPEC.md §6.1.1 and compressed review contact
    sheet `pose_library_review.jpg` (<= 250 KB).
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
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]  # abeille-voyageuse/
ACTORS_DIR = ROOT / "assets" / "actors"
PILOT_DIR = ROOT / "assets" / "pilot_ch06"
ANIME_DIR = ROOT / "assets" / "anime_2d"
POSE_DIR = ROOT / "production" / "pose_library"
CKPT_FILE = ROOT / "production" / "checkpoints" / "v6_pose_library.json"

POSE_DIR.mkdir(parents=True, exist_ok=True)
CKPT_FILE.parent.mkdir(parents=True, exist_ok=True)

COMFY_URL = "http://127.0.0.1:8188"
TURBO_SIGMAS = "1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568, 0"
REF_SIZE = 1024

CANONICAL_IDENTITY_LOCK = (
    "Keep the exact cute round yellow-and-black striped chibi cartoon honeybee character Lili, "
    "round chibi proportions (~2 heads tall), fluffy cream neck ruff, golden straw sunhat with pink flower and green leaves, "
    "two curved dark brown antennae with round tips, translucent pale-blue veined double wings, brown leather explorer backpack, "
    "big sparkling dark amber-brown cartoon eyes with double white catchlights, rosy cheeks, warm brown 2D ink outlines, "
    "hand-drawn Japanese storybook gouache anime style, and pure solid flat #FFFFFF white background 100% faithful to the input image. "
    "Never turn her into a human girl, never add human hair or human ears."
)

NEG_POSE = (
    "human child, human girl, honeybee girl, girl in bee costume, human hair, human ears, human nose, "
    "3D render, CGI, Pixar, Blender, photorealistic, blurry, multiple characters, scenery, grass, floor shadow, text, watermark"
)

# 10 Required Orientations
ORIENTATION_SPECS = [
    {
        "name": "three_quarter_r",
        "source_mode": "canonical_direct",
        "eyes_visible": True,
        "seed": 8001,
        "eye_roi_norm": [0.44, 0.40, 0.725, 0.519],
        "mouth_roi_norm": [0.57, 0.525, 0.685, 0.598],
        "z_order": [
            "wing_lo", "wing_up", "leg_l", "leg_r", "torso", "backpack",
            "collar", "arm_l", "head", "eyelids", "mouth_visemes", "hat", "hat_flower",
            "ant_l", "ant_r", "arm_r", "basket",
        ],
    },
    {
        "name": "front",
        "source_mode": "comfy_edit",
        "ref_key": "pollen",
        "eyes_visible": True,
        "seed": 8002,
        "eye_roi_norm": [0.32, 0.34, 0.68, 0.54],
        "mouth_roi_norm": [0.42, 0.50, 0.58, 0.63],
        "z_order": [
            "wing_lo", "wing_up", "backpack", "leg_l", "leg_r", "torso",
            "collar", "arm_l", "arm_r", "basket", "head", "eyelids", "mouth_visemes",
            "hat", "hat_flower", "ant_l", "ant_r",
        ],
        "prompt": (
            f"{CANONICAL_IDENTITY_LOCK} "
            "Turn the exact same chibi honeybee character to face straight forward toward the camera in a symmetrical front view (face). "
            "Both big sparkling dark amber-brown eyes and rosy cheeks are evenly visible frontally, sweet closed smile, straw hat with pink flower on the right side of the brim, "
            "both translucent wings peeking symmetrically behind her shoulders, brown backpack straps visible at her shoulders, both little brown paws relaxed at her sides, pure solid #FFFFFF background."
        ),
    },
    {
        "name": "three_quarter_l",
        "source_mode": "comfy_edit",
        "ref_key": "pollen",
        "eyes_visible": True,
        "seed": 8003,
        "eye_roi_norm": [0.16, 0.34, 0.61, 0.54],
        "mouth_roi_norm": [0.27, 0.50, 0.46, 0.63],
        "z_order": [
            "wing_lo", "wing_up", "leg_l", "leg_r", "torso", "backpack",
            "collar", "arm_r", "head", "eyelids", "mouth_visemes", "hat", "hat_flower",
            "ant_l", "ant_r", "arm_l", "basket",
        ],
        "prompt": (
            f"{CANONICAL_IDENTITY_LOCK} "
            "Turn the exact same chibi honeybee character to a gentle three-quarter view facing LEFT (three-quarter left). "
            "Preserve her exact non-mirrored straw hat with the pink flower on the right side of her hat (viewer's right/back side), "
            "brown leather backpack on her back to the right, translucent wings trailing to the right, "
            "and her exact big sparkling dark amber-brown eyes with double white catchlights looking warmly toward the left, sweet closed smile, pure solid #FFFFFF background."
        ),
    },
    {
        "name": "profile_r",
        "source_mode": "comfy_edit",
        "ref_key": "fly",
        "eyes_visible": True,
        "seed": 8004,
        "eye_roi_norm": [0.52, 0.33, 0.78, 0.53],
        "mouth_roi_norm": [0.62, 0.49, 0.80, 0.62],
        "z_order": [
            "wing_lo", "wing_up", "leg_l", "leg_r", "torso", "backpack",
            "collar", "arm_l", "head", "eyelids", "mouth_visemes", "hat", "hat_flower",
            "ant_l", "ant_r", "arm_r", "basket",
        ],
        "prompt": (
            f"{CANONICAL_IDENTITY_LOCK} "
            "Rotate the exact same chibi honeybee character into a clean right-facing side profile view (pure profile looking RIGHT). "
            "Show one big sparkling dark amber-brown eye with white catchlights on the right cheek, cute rounded cheek contour, sweet closed smile, "
            "straw sunhat with pink flower visible on the side facing viewer, brown leather backpack cleanly resting on her left/back, "
            "translucent wings extending behind to the left, pure solid #FFFFFF background."
        ),
    },
    {
        "name": "profile_l",
        "source_mode": "comfy_edit",
        "ref_key": "fly",
        "eyes_visible": True,
        "seed": 8005,
        "eye_roi_norm": [0.22, 0.33, 0.48, 0.53],
        "mouth_roi_norm": [0.23, 0.49, 0.38, 0.62],
        "z_order": [
            "wing_lo", "wing_up", "leg_l", "leg_r", "torso", "backpack",
            "collar", "arm_r", "head", "eyelids", "mouth_visemes", "hat", "hat_flower",
            "ant_l", "ant_r", "arm_l", "basket",
        ],
        "prompt": (
            f"{CANONICAL_IDENTITY_LOCK} "
            "Rotate the exact same chibi honeybee character into a clean left-facing side profile view (pure profile looking LEFT). "
            "Show one big sparkling dark amber-brown eye with white catchlights on the left cheek, cute rounded cheek contour, sweet closed smile, "
            "straw sunhat with pink flower, brown leather backpack cleanly resting on her right/back, "
            "translucent wings extending behind to the right, pure solid #FFFFFF background."
        ),
    },
    {
        "name": "three_quarter_back_r",
        "source_mode": "comfy_edit",
        "ref_key": "fly",
        "eyes_visible": False,
        "seed": 8006,
        "eye_roi_norm": None,
        "mouth_roi_norm": None,
        "z_order": [
            "arm_r", "leg_l", "leg_r", "head", "collar", "torso",
            "hat", "hat_flower", "ant_l", "ant_r", "arm_l", "basket",
            "backpack", "wing_lo", "wing_up",
        ],
        "prompt": (
            f"{CANONICAL_IDENTITY_LOCK} "
            "Show the exact same chibi honeybee character from a three-quarter rear view facing away toward the upper RIGHT (eyes NOT visible, showing back of head and shoulders). "
            "The golden straw sunhat crown with pink flower and two curved antennae are clearly visible, the brown leather explorer backpack with brass buckle sits prominently on her striped yellow-and-black back, "
            "and both translucent veined wings unfold cleanly behind her shoulders, pure solid #FFFFFF background."
        ),
    },
    {
        "name": "three_quarter_back_l",
        "source_mode": "comfy_edit",
        "ref_key": "fly",
        "eyes_visible": False,
        "seed": 8007,
        "eye_roi_norm": None,
        "mouth_roi_norm": None,
        "z_order": [
            "arm_l", "leg_l", "leg_r", "head", "collar", "torso",
            "hat", "hat_flower", "ant_l", "ant_r", "arm_r", "basket",
            "backpack", "wing_lo", "wing_up",
        ],
        "prompt": (
            f"{CANONICAL_IDENTITY_LOCK} "
            "Show the exact same chibi honeybee character from a three-quarter rear view facing away toward the upper LEFT (eyes NOT visible, showing back of head and shoulders). "
            "The golden straw sunhat crown with pink flower and two curved antennae are clearly visible, the brown leather explorer backpack with brass buckle sits prominently on her striped yellow-and-black back, "
            "and both translucent veined wings unfold cleanly behind her shoulders, pure solid #FFFFFF background."
        ),
    },
    {
        "name": "back",
        "source_mode": "comfy_edit",
        "ref_key": "fly",
        "eyes_visible": False,
        "seed": 8008,
        "eye_roi_norm": None,
        "mouth_roi_norm": None,
        "z_order": [
            "arm_l", "arm_r", "leg_l", "leg_r", "head", "collar", "torso",
            "hat", "hat_flower", "ant_l", "ant_r", "basket",
            "backpack", "wing_lo", "wing_up",
        ],
        "prompt": (
            f"{CANONICAL_IDENTITY_LOCK} "
            "Show the exact same chibi honeybee character from a pure rear view directly from behind (vue de dos, looking straight away from the camera, face and eyes completely hidden). "
            "Show the round woven straw sunhat crown with pink band and pink flower on the right edge, two curved brown antennae rising above, "
            "the brown leather backpack with buckle centered on her striped yellow-and-black back, fluffy cream collar peeking at neck, "
            "two translucent pale-blue wings spread gracefully on her back, and two small brown feet below, pure solid #FFFFFF background."
        ),
    },
    {
        "name": "high_angle",
        "source_mode": "comfy_edit",
        "ref_key": "fly",
        "eyes_visible": True,
        "seed": 8009,
        "eye_roi_norm": [0.43, 0.47, 0.76, 0.588],
        "mouth_roi_norm": [0.55, 0.592, 0.66, 0.642],
        "z_order": [
            "wing_lo", "wing_up", "backpack", "leg_l", "leg_r", "torso",
            "collar", "arm_l", "arm_r", "basket", "head", "eyelids", "mouth_visemes",
            "hat", "hat_flower", "ant_l", "ant_r",
        ],
        "prompt": (
            f"{CANONICAL_IDENTITY_LOCK} "
            "Show the exact same chibi honeybee character from a cinematic high-angle overhead camera perspective looking down ~35 degrees (plongée). "
            "The woven straw sunhat crown with pink flower and antennae is closer to the camera while her big sparkling dark amber-brown eyes peek upward warmly from beneath the hat brim, "
            "foreshortened striped round bee body, brown backpack, and translucent wings spread below, sweet closed smile, pure solid #FFFFFF background."
        ),
    },
    {
        "name": "low_angle",
        "source_mode": "comfy_edit",
        "ref_key": "fly",
        "eyes_visible": True,
        "seed": 8010,
        "eye_roi_norm": [0.35, 0.30, 0.74, 0.50],
        "mouth_roi_norm": [0.46, 0.46, 0.64, 0.59],
        "z_order": [
            "wing_lo", "wing_up", "backpack", "leg_l", "leg_r", "torso",
            "collar", "arm_l", "arm_r", "basket", "head", "eyelids", "mouth_visemes",
            "hat", "hat_flower", "ant_l", "ant_r",
        ],
        "prompt": (
            f"{CANONICAL_IDENTITY_LOCK} "
            "Show the exact same chibi honeybee character from a heroic low-angle perspective looking slightly upward ~30 degrees (contre-plongée). "
            "Her striped round yellow-and-black belly, fluffy cream neck collar, big sparkling dark amber-brown eyes gazing up with wonder, "
            "underside of the straw sunhat brim with pink flower, and translucent wings behind are clearly seen, sweet closed smile, pure solid #FFFFFF background."
        ),
    },
]

# Action & Emotion Key Variants
ACTION_VARIANT_SPECS = [
    {
        "name": "fly",
        "source_mode": "canonical_direct",
        "base_orientation": "three_quarter_r",
        "eyes_visible": True,
        "seed": 8101,
        "description": "Canonical active flying pose (lili_fly_hd)",
    },
    {
        "name": "hold_lantern",
        "source_mode": "canonical_direct",
        "base_orientation": "three_quarter_r",
        "eyes_visible": True,
        "seed": 8102,
        "description": "Canonical night lantern pose (lili_lantern_hd)",
    },
    {
        "name": "winter_bonnet",
        "source_mode": "comfy_edit",
        "ref_key": "pollen",
        "base_orientation": "three_quarter_r",
        "eyes_visible": True,
        "seed": 8120,
        "description": "BD p. 13 winter snow blue wool knit cap & scarf",
        "prompt": (
            "Keep the exact cute round yellow-and-black striped cartoon honeybee character, exact big sparkling dark amber-brown eyes with double white catchlights, "
            "rosy cheeks, smiling face, brown leather backpack, translucent wings, 2D gouache cartoon style, and pure solid #FFFFFF white background 100% identical to the input image. "
            "ONLY replace the straw sunhat with a cozy ribbed sky-blue wool winter knit beanie cap with a fluffy pom-pom (with her two curved antennae poking out cleanly) "
            "and wrap a matching soft sky-blue knitted wool scarf snugly around her neck over the cream collar. Remove the woven basket and make BOTH little brown paws completely clean and empty "
            "(no golden pollen clumps, no yellow crumbs, no floating dots anywhere in the air or near her paws). Keep face, eyes, cheeks, and stripes completely intact."
        ),
    },
    {
        "name": "laugh",
        "source_mode": "comfy_edit",
        "ref_key": "pollen",
        "base_orientation": "three_quarter_r",
        "eyes_visible": True,
        "seed": 8104,
        "description": "BD p. 7 hearty amused laugh",
        "prompt": (
            f"{CANONICAL_IDENTITY_LOCK} "
            "Pose the exact same chibi honeybee laughing heartily with pure joy (head tilted back slightly, eyes squeezed happily into warm curved upward arcs, "
            "wide joyful open laughing mouth, little brown paws raised cheerfully near her belly/cheeks), pure solid #FFFFFF background."
        ),
    },
    {
        "name": "read_map",
        "source_mode": "comfy_edit",
        "ref_key": "pollen",
        "base_orientation": "three_quarter_r",
        "eyes_visible": True,
        "seed": 8105,
        "description": "BD pp. 4/8/12 reading crumpled travel map",
        "prompt": (
            f"{CANONICAL_IDENTITY_LOCK} "
            "Pose the exact same chibi honeybee hovering gently while holding an unfolded crumpled parchment travel map in both little brown paws in front of her, "
            "her big sparkling dark amber-brown eyes looking intently and curiously down at the map with a gentle smile, pure solid #FFFFFF background."
        ),
    },
    {
        "name": "hug_poppy",
        "source_mode": "comfy_edit",
        "ref_key": "pollen",
        "base_orientation": "three_quarter_r",
        "eyes_visible": True,
        "seed": 8106,
        "description": "BD p. 11 tender hugging pose for poppy",
        "prompt": (
            f"{CANONICAL_IDENTITY_LOCK} "
            "Pose the exact same chibi honeybee leaning warmly forward with both little brown arms outstretched gently for a loving hug, "
            "happy closed curved eyes, tender rosy-cheeked smile, no basket, pure solid #FFFFFF background."
        ),
    },
    {
        "name": "landing_prep",
        "source_mode": "comfy_edit",
        "ref_key": "pollen",
        "base_orientation": "three_quarter_r",
        "eyes_visible": True,
        "seed": 8107,
        "description": "Gate 1 landing anticipation with legs extended downward",
        "prompt": (
            f"{CANONICAL_IDENTITY_LOCK} "
            "Pose the exact same chibi honeybee upright in hover-braking landing preparation: torso upright, both little brown legs extended downward ready to touch down softly on a flower petal, "
            "translucent wings flared upward, holding her woven pollen basket securely, focused happy eyes looking slightly down-right, pure solid #FFFFFF background."
        ),
    },
    {
        "name": "forage_reach",
        "source_mode": "comfy_edit",
        "ref_key": "pollen",
        "base_orientation": "three_quarter_r",
        "eyes_visible": True,
        "seed": 8108,
        "description": "Gate 1 reaching forward to scoop golden pollen into basket",
        "prompt": (
            f"{CANONICAL_IDENTITY_LOCK} "
            "Pose the exact same chibi honeybee leaning gracefully forward and slightly downward in a foraging scoop posture: "
            "extend one little brown arm forward and downward toward a flower stamen in an open reaching scoop gesture while her other arm holds her woven basket steady at her hip. "
            "Clean paws with NO floating pollen dots or yellow crumbs anywhere in the air, focused warm happy expression with big sparkling original eyes, pure solid #FFFFFF background."
        ),
    },
    {
        "name": "sleep",
        "source_mode": "comfy_edit",
        "ref_key": "pollen",
        "base_orientation": "three_quarter_r",
        "eyes_visible": True,
        "seed": 8109,
        "description": "BD p. 10 peaceful resting/sleeping eyes closed",
        "prompt": (
            "Keep the exact cute round yellow-and-black striped cartoon honeybee character, straw sunhat with pink flower, curved antennae, rosy cheeks, "
            "fluffy cream neck ruff, brown leather backpack, translucent wings, 2D gouache style, and pure solid #FFFFFF white background 100% identical to the input image. "
            "ONLY edit her eyes into peaceful serene gently closed sleeping eyelids curved softly downward with long gentle lashes, a calm peaceful closed-mouth smile, "
            "and relaxed paws resting quietly. Preserve exact face shape and proportions."
        ),
    },
]

ALL_ACTIONS_INDEX = [
    "rest", "walk", "takeoff_anticipation", "takeoff_launch", "cruise_flight", "fast_flight",
    "bank_turn", "brake_flare", "landing_prep", "landed_flex", "forage_reach", "forage_basket_fill",
    "carry_basket", "read_map", "dialogue", "observe", "contemplate", "sleep", "wake", "laugh",
    "hug_poppy", "hold_lantern", "winter_bonnet",
]

ALL_EMOTIONS_INDEX = [
    "neutral_warm", "curiosity", "joy", "surprise_gasp", "wonder", "tenderness",
    "amusement_laugh", "concentration", "compassion", "concern", "relief", "serenity",
]


# ---------------------------------------------------------------------------
# ComfyUI HTTP & Matting Utilities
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
    boundary = f"----V6Pose{uuid.uuid4().hex}"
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


def build_turbo_edit_workflow(prompt: str, ref_name: str, seed: int, prefix: str,
                              w: int = 768, h: int = 768, clip_device: str = "cpu",
                              upscale: bool = True) -> dict:
    wf = {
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
                "negative_prompt": NEG_POSE,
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


def run_job_with_retry(wf: dict, dest: Path, timeout_s: int = 1200, retries: int = 1) -> float:
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            t0 = time.time()
            payload = json.dumps({"prompt": wf, "client_id": f"v6pose-{uuid.uuid4().hex[:8]}"}).encode()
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
                print(f"    [RETRY] {dest.name} attempt {attempt + 1} failed ({exc}), retrying...", flush=True)
                free_comfy_cache(unload_models=False)
                time.sleep(3.0)
    raise RuntimeError(f"Failed {dest.name} after {retries + 1} attempts: {last_err}")


def defringe_and_clean_rgba(arr: np.ndarray, remove_specks: bool = True) -> np.ndarray:
    """
    Eliminate 1-2 px white edge halos on #FFFFFF mattes by replacing semi-transparent
    exterior boundary RGBs with nearest opaque interior color (zero white re-injection)
    and optionally removing stray floating specks disconnected from the character.
    """
    out = arr.copy().astype(np.float32)
    h, w = out.shape[:2]
    rgb = out[:, :, :3]
    alpha = out[:, :, 3]

    if remove_specks:
        fg_u8 = (alpha > 0.14).astype(np.uint8) * 255
        n_lbl, lbls, stats, _ = cv2.connectedComponentsWithStats(fg_u8)
        if n_lbl > 2:
            main_lbl = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
            main_dil = cv2.dilate((lbls == main_lbl).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (29, 29)))
            keep = (lbls == main_lbl)
            for l in range(1, n_lbl):
                if l == main_lbl:
                    continue
                comp = (lbls == l)
                if stats[l, cv2.CC_STAT_AREA] >= 450 or np.any(comp & (main_dil > 0)):
                    keep |= comp
            alpha = np.where(keep, alpha, 0.0)

    # Nearest opaque interior pixel RGB extension for boundary decontamination
    opaque = (alpha >= 0.88).astype(np.uint8)
    if np.any(opaque):
        inv_opaque = (1 - opaque).astype(np.uint8)
        _, nearest_idx = cv2.distanceTransformWithLabels(inv_opaque, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
        # Map distanceTransform labels back to opaque pixel coordinates
        ys_op, xs_op = np.where(opaque > 0)
        # distanceTransformWithLabels assigns 1..N to each zero pixel in raster order
        flat_idx = np.clip(nearest_idx - 1, 0, len(ys_op) - 1)
        nearest_rgb = rgb[ys_op[flat_idx], xs_op[flat_idx]]

        # Exterior boundary: semi-transparent pixels touching transparent background
        bg_dil = cv2.dilate((alpha < 0.03).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
        ext_edge = (bg_dil > 0) & (alpha > 0.01) & (alpha < 0.90)
        lum = rgb.mean(axis=2)
        # Replace white-contaminated exterior anti-aliasing with true nearest interior RGB
        contamin = ext_edge & ((lum > 0.50) | (alpha < 0.65))
        rgb = np.where(contamin[:, :, None], nearest_rgb, rgb)
        # Tighten ultra-faint white-tail edge alpha cleanly
        alpha = np.where(ext_edge, np.clip((alpha - 0.14) / 0.86, 0.0, 1.0), alpha)

    # Zero out RGB in fully transparent pixels so downstream operations never read white
    rgb = np.where(alpha[:, :, None] > 0.005, rgb, 0.0)
    return np.dstack([np.clip(rgb, 0.0, 1.0), np.clip(alpha, 0.0, 1.0)]).astype(np.float32)


def matte_white_to_rgba_defringed(src_rgb_path: Path, size: int = REF_SIZE) -> np.ndarray:
    """Pure #FFFFFF flood-fill matting + strict zero-white-halo edge decontamination -> float32 RGBA (H,W,4)."""
    im = Image.open(src_rgb_path).convert("RGB").resize((size, size), Image.Resampling.LANCZOS)
    rgb = np.array(im, dtype=np.float32) / 255.0
    u8 = (rgb * 255.0).astype(np.uint8)
    dist_white = np.max(255.0 - u8.astype(np.float32), axis=2)
    bg_cand = (dist_white < 30.0).astype(np.uint8) * 255
    ff = np.zeros((size + 2, size + 2), dtype=np.uint8)
    for sx, sy in [(0, 0), (size - 1, 0), (0, size - 1), (size - 1, size - 1),
                   (size // 2, 0), (0, size // 2), (size - 1, size // 2)]:
        if bg_cand[sy, sx] > 0 and ff[sy + 1, sx + 1] == 0:
            cv2.floodFill(bg_cand, ff, (sx, sy), 128, loDiff=(12,), upDiff=(12,), flags=cv2.FLOODFILL_MASK_ONLY | (255 << 8))
    ext_bg = (ff[1:-1, 1:-1] > 0).astype(np.float32)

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
    return defringe_and_clean_rgba(np.dstack([rgb, alpha]).astype(np.float32), remove_specks=True)


def normalize_rgba_to_canvas(rgba_u8: Image.Image, size: int = REF_SIZE, margin: float = 0.84) -> np.ndarray:
    """Crop tight alpha and center cleanly onto REF_SIZE x REF_SIZE canvas."""
    arr = np.array(rgba_u8.convert("RGBA"), dtype=np.float32) / 255.0
    ys, xs = np.where(arr[:, :, 3] > 0.04)
    if len(ys) == 0:
        return arr
    cropped = rgba_u8.convert("RGBA").crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    inner = int(size * margin)
    cropped.thumbnail((inner, inner), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(cropped, ((size - cropped.width) // 2, (size - cropped.height) // 2), cropped)
    return np.array(canvas, dtype=np.float32) / 255.0


def save_rgba_f32(arr: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    u8 = np.clip(arr * 255.0 + 0.5, 0, 255).astype(np.uint8)
    Image.fromarray(u8, mode="RGBA").save(path)


def load_rgba_f32(path: Path) -> np.ndarray:
    return np.array(Image.open(path).convert("RGBA"), dtype=np.float32) / 255.0


def prepare_sq_ref(src_rgba: Path, out_rgb: Path, size: int = 768) -> Path:
    im = Image.open(src_rgba).convert("RGBA")
    im.thumbnail((int(size * 0.86), int(size * 0.86)), Image.Resampling.LANCZOS)
    white = Image.new("RGB", (size, size), (255, 255, 255))
    white.paste(im, ((size - im.width) // 2, (size - im.height) // 2), im)
    white.save(out_rgb)
    return out_rgb


# ---------------------------------------------------------------------------
# 16-Part Anatomical Segmentation & Occlusion Inpainting
# ---------------------------------------------------------------------------

def _ellipse_mask(h: int, w: int, cx: float, cy: float, rx: float, ry: float, feather: int = 9) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = ((xx - cx) / max(1.0, rx)) ** 2 + ((yy - cy) / max(1.0, ry)) ** 2
    m = np.clip(1.35 - d * 0.95, 0.0, 1.0)
    if feather > 1:
        m = cv2.GaussianBlur(m, (feather | 1, feather | 1), feather * 0.35)
    return np.clip(m, 0.0, 1.0)


def _rect_mask(h: int, w: int, x0: float, y0: float, x1: float, y1: float, feather: int = 9) -> np.ndarray:
    m = np.zeros((h, w), dtype=np.float32)
    ix0, iy0 = max(0, int(x0)), max(0, int(y0))
    ix1, iy1 = min(w, int(x1)), min(h, int(y1))
    if ix1 > ix0 and iy1 > iy0:
        m[iy0:iy1, ix0:ix1] = 1.0
    if feather > 1:
        m = cv2.GaussianBlur(m, (feather | 1, feather | 1), feather * 0.35)
    return np.clip(m, 0.0, 1.0)


def _inpaint_rgba(base: np.ndarray, hole_mask: np.ndarray, radius: int = 7,
                  silhouette_limit: np.ndarray | None = None,
                  fill_full_silhouette: bool = False) -> np.ndarray:
    """
    Fill occluded overlap zones behind rotating joints using ONLY valid interior pixels
    of the kept part (NEVER sampling #FFFFFF or erased transparent edges!).
    """
    out = base.copy()
    hole_bool = np.clip(hole_mask, 0.0, 1.0) > 0.18
    if silhouette_limit is not None:
        hole_bool &= (silhouette_limit > 0.25)
    if not np.any(hole_bool):
        return out

    # Only clean interior pixels (eroded 3x3 away from hole/alpha fringes) are valid color donors
    valid_donor = (out[:, :, 3] >= 0.78) & (~hole_bool)
    eroded_donor = (cv2.erode(valid_donor.astype(np.uint8) * 255, np.ones((3, 3), np.uint8)) > 0)
    if np.any(eroded_donor):
        valid_donor = eroded_donor
    if not np.any(valid_donor):
        return out

    rgb = out[:, :, :3].copy()
    inv_donor = (1 - valid_donor.astype(np.uint8)).astype(np.uint8)
    _, nearest_idx = cv2.distanceTransformWithLabels(inv_donor, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    ys_d, xs_d = np.where(valid_donor)
    flat_idx = np.clip(nearest_idx - 1, 0, len(ys_d) - 1)
    prefill_rgb = rgb[ys_d[flat_idx], xs_d[flat_idx]]

    hole_u8 = hole_bool.astype(np.uint8) * 255
    bgr_pre = cv2.cvtColor(np.clip(prefill_rgb * 255.0, 0, 255).astype(np.uint8), cv2.COLOR_RGB2BGR)
    inpainted_rgb = cv2.cvtColor(cv2.inpaint(bgr_pre, hole_u8, radius, cv2.INPAINT_NS), cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    # Gently diffuse deep inpaint interior to eliminate Voronoi polygon shocks without blurring outer edges
    deep_hole = cv2.erode(hole_u8, np.ones((5, 5), np.uint8)).astype(np.float32) / 255.0
    inpainted_soft = cv2.GaussianBlur(inpainted_rgb, (9, 9), 2.2)
    inpainted_rgb = inpainted_rgb * (1.0 - deep_hole[:, :, None]) + inpainted_soft * deep_hole[:, :, None]

    if fill_full_silhouette and silhouette_limit is not None:
        fill_zone = hole_bool & (silhouette_limit > 0.25)
    else:
        dil_body = cv2.dilate(valid_donor.astype(np.uint8) * 255, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (33, 33))) > 0
        fill_zone = hole_bool & dil_body
        if silhouette_limit is not None:
            fill_zone &= (silhouette_limit > 0.25)
    blend = cv2.GaussianBlur(fill_zone.astype(np.float32), (7, 7), 1.8)
    out[:, :, :3] = np.where(blend[:, :, None] > 0.02, out[:, :, :3] * (1.0 - blend[:, :, None]) + inpainted_rgb * blend[:, :, None], out[:, :, :3])
    out[:, :, 3] = np.maximum(out[:, :, 3], np.clip(blend * 1.15, 0.0, 1.0))
    return np.clip(out, 0.0, 1.0)


def extract_canonical_basket_patch(canonical_pollen_1024: np.ndarray) -> tuple[np.ndarray, tuple[int, int]]:
    """Extract canonical woven pollen basket for orientations where basket isn't drawn."""
    h, w = canonical_pollen_1024.shape[:2]
    ys, xs = np.where(canonical_pollen_1024[:, :, 3] > 0.1)
    bx0, by0, bx1, by1 = int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
    bw, bh = bx1 - bx0, by1 - by0
    m = _ellipse_mask(h, w, bx0 + bw * 0.56, by0 + bh * 0.87, bw * 0.13, bh * 0.13, feather=7)
    r, g, b, a = [canonical_pollen_1024[:, :, i] for i in range(4)]
    warm_tan = np.clip((r - b - 0.08) / 0.15, 0.0, 1.0)
    bm = m * warm_tan * a
    bm = cv2.GaussianBlur(bm, (5, 5), 1.0)
    out = canonical_pollen_1024.copy()
    out[:, :, 3] *= bm
    pivot = (int(bx0 + bw * 0.55), int(by0 + bh * 0.77))
    return out, pivot


def segment_orientation_16_parts(
    name: str,
    spec: dict,
    base_1024: np.ndarray,
    closed_1024: np.ndarray | None,
    blink_1024: np.ndarray | None,
    fallback_basket: tuple[np.ndarray, tuple[int, int]],
    parts_dir: Path,
) -> dict:
    """
    Segment an orientation's 1024x1024 RGBA into the 16 independent RGBA parts +
    eyelids/mouth_visemes (when eyes_visible), inpaint occluded overlaps behind rotating
    joints, save PNGs, and return manifest orientation entry.
    """
    parts_dir.mkdir(parents=True, exist_ok=True)
    h, w = base_1024.shape[:2]
    r, g, b, a = [base_1024[:, :, i] for i in range(4)]
    lum = (r + g + b) / 3.0

    ys, xs = np.where(a > 0.10)
    bx0, by0, bx1, by1 = int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
    bw, bh = max(10, bx1 - bx0), max(10, by1 - by0)
    cx = (bx0 + bx1) * 0.5

    def px_x(fx: float) -> float:
        return bx0 + bw * fx

    def px_y(fy: float) -> float:
        return by0 + bh * fy

    def _poly_norm(pts_norm: list[tuple[float, float]], feather: int = 5) -> np.ndarray:
        m = np.zeros((h, w), dtype=np.float32)
        pts = np.array([[int(px_x(fx)), int(px_y(fy))] for fx, fy in pts_norm], dtype=np.int32)
        cv2.fillPoly(m, [pts], 1.0)
        return cv2.GaussianBlur(m, (feather | 1, feather | 1), feather * 0.35)

    # Orientation direction cue
    is_left = name.endswith("_l")
    is_front_sym = name in ("front", "back", "high_angle", "low_angle")
    is_back = name in ("back", "three_quarter_back_r", "three_quarter_back_l")
    dir_sign = -1.0 if is_left else 1.0  # +1 facing right, -1 facing left

    # Color cues (strictly separate magenta-pink petals from yellow/orange/coral straw & ribbon!)
    warm_solid = np.clip((r - b - 0.12) / 0.16, 0.0, 1.0) * (a > 0.55)
    pink_flower_col = (
        np.clip((r - g - 0.12) / 0.14, 0.0, 1.0)
        * np.clip((b - g + 0.06) / 0.12, 0.0, 1.0)
        * np.clip((0.36 - (r - b)) / 0.14, 0.0, 1.0)
        * (a > 0.55)
    )
    green_leaf_col = np.clip((np.minimum(g - r + 0.025, g - b - 0.03)) / 0.09, 0.0, 1.0) * (lum < 0.78) * (a > 0.40)
    dark_stroke = np.clip((0.55 - lum) / 0.22, 0.0, 1.0) * (a > 0.20)
    face_yellow = np.clip((r - 0.68) / 0.15, 0.0, 1.0) * np.clip((g - 0.48) / 0.18, 0.0, 1.0) * np.clip((r - b - 0.36) / 0.14, 0.0, 1.0) * (a > 0.5)

    # Isolate TRUE face interior from golden straw brim underside via dark brim ink line separation!
    if spec.get("eyes_visible") and spec.get("eye_roi_norm") and spec.get("mouth_roi_norm"):
        er_f = spec["eye_roi_norm"]
        mr_f = spec["mouth_roi_norm"]
        face_seed_box = _rect_mask(
            h, w,
            min(er_f[0], mr_f[0]) * w, er_f[1] * h,
            max(er_f[2], mr_f[2]) * w, mr_f[3] * h, feather=1,
        ) > 0.5
        # Bridge tiny gaps in dark hat-brim ink border so straw underside never leaks into face component
        brim_barrier = cv2.dilate((lum < 0.42).astype(np.uint8) * 255, np.ones((3, 3), np.uint8)) > 0
        warm_open = (face_yellow > 0.30) & (~brim_barrier) & (a > 0.5)
        n_fc, fc_lbl, fc_st, _ = cv2.connectedComponentsWithStats(warm_open.astype(np.uint8) * 255)
        true_face_bin = np.zeros((h, w), dtype=np.uint8)
        for fl in range(1, n_fc):
            comp_f = (fc_lbl == fl)
            if int(fc_st[fl, cv2.CC_STAT_AREA]) >= 120 and np.any(comp_f & face_seed_box):
                true_face_bin[comp_f] = 255
        # Slightly dilate inside face (3x3) to cover anti-aliased edge up to the dark outline
        true_face_mask = (cv2.dilate(true_face_bin, np.ones((5, 5), np.uint8)).astype(np.float32) / 255.0) * face_yellow
        # Never extend true_face_mask above eye_roi top - 0.10*bh (hat crown territory!)
        true_face_mask *= _rect_mask(h, w, 0, max(0.0, er_f[1] * h - bh * 0.11), w, by1, feather=3)
    else:
        true_face_mask = np.zeros((h, w), dtype=np.float32)

    not_straw_warm = 1.0 - np.clip((r - b - 0.05) / 0.12, 0.0, 1.0) * (lum > 0.45)
    wing_col = (
        (((lum > 0.58) & ((r - b) < 0.17) & ((not_straw_warm > 0.4) if is_back else True)) | ((b >= r - 0.06) & (lum > 0.20)))
        * (1.0 - np.clip(warm_solid + pink_flower_col + true_face_mask, 0.0, 1.0))
        * (a > 0.05)
    )
    # Never allow eye highlights inside eye_roi_norm to be classified as wing pixels!
    if spec.get("eyes_visible") and spec.get("eye_roi_norm"):
        er_w = spec["eye_roi_norm"]
        wing_col[max(0, int(er_w[1] * h) - 8):min(h, int(er_w[3] * h) + 8), max(0, int(er_w[0] * w) - 8):min(w, int(er_w[2] * w) + 8)] = 0.0

    # 1. Wings (upper & lower — keep full inner wing attachment cleanly!)
    if name == "three_quarter_r":
        wing_up_m = _poly_norm([(0.0, 0.12), (0.38, 0.14), (0.40, 0.33), (0.35, 0.45), (0.0, 0.45)], feather=5) * wing_col
        wing_lo_m = _poly_norm([(0.0, 0.43), (0.36, 0.43), (0.39, 0.54), (0.37, 0.67), (0.0, 0.67)], feather=5) * wing_col
    else:
        if is_front_sym:
            wing_side = np.maximum(
                _rect_mask(h, w, 0, px_y(0.12), px_x(0.45), px_y(0.82), feather=7),
                _rect_mask(h, w, px_x(0.55), px_y(0.12), w, px_y(0.82), feather=7),
            )
        elif is_left:
            wing_side = _rect_mask(h, w, px_x(0.45), px_y(0.12), w, px_y(0.82), feather=7)
        else:
            wing_side = _rect_mask(h, w, 0, px_y(0.12), px_x(0.55), px_y(0.82), feather=7)
        wing_up_band = _rect_mask(h, w, 0, 0, w, px_y(0.57 if is_back else (0.63 if name == "front" else 0.51)), feather=7)
        wing_lo_band = _rect_mask(h, w, 0, px_y(0.55 if is_back else (0.61 if name == "front" else 0.49)), w, px_y(0.82), feather=7)
        wing_up_m = wing_col * wing_side * wing_up_band
        wing_lo_m = wing_col * wing_side * wing_lo_band
    # Keep wings strictly OUTSIDE true head/cheek interior (prevents white highlight holes in head.png!)
    inner_face_ban = cv2.dilate((true_face_mask > 0.35).astype(np.uint8) * 255, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))).astype(np.float32) / 255.0
    wing_up_m *= (1.0 - inner_face_ban)
    wing_lo_m *= (1.0 - inner_face_ban)

    # 2. Hat & Hat Flower FIRST (so dilated hat+flower cleanly separates antennae stalks!)
    flower_roi = _rect_mask(h, w, px_x(0.08), px_y(0.10), px_x(0.92), px_y(0.46), feather=1) > 0.5
    pink_core = (pink_flower_col > 0.28) & flower_roi
    if np.any(pink_core):
        p_er = cv2.erode(pink_core.astype(np.uint8) * 255, np.ones((3, 3), np.uint8))
        n_lbl, lbls, stats, _ = cv2.connectedComponentsWithStats(p_er)
        if n_lbl > 1:
            # Keep ALL real pink petal blobs (area >= 40) so split petals around yellow center stay grouped
            p_blob = np.zeros((h, w), dtype=np.uint8)
            for pl in range(1, n_lbl):
                if int(stats[pl, cv2.CC_STAT_AREA]) >= 40:
                    p_blob[lbls == pl] = 255
            if not np.any(p_blob):
                best_lbl = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
                p_blob = (lbls == best_lbl).astype(np.uint8) * 255
            p_nbhd = cv2.dilate(p_blob, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (65, 65))).astype(np.float32) / 255.0
            green_strict = (g - r > -0.02) & (g - b > 0.035) & (lum < 0.78) & (a > 0.35)
            fg_fl = (((pink_flower_col > 0.18) | green_strict) & (p_nbhd > 0.5) & flower_roi).astype(np.uint8) * 255
            fg_fl = cv2.morphologyEx(fg_fl, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
            # Fill interior yellow flower center holes solidly & keep single main flower+leaves contour!
            cnts, _ = cv2.findContours(fg_fl, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            fg_filled = np.zeros_like(fg_fl)
            if cnts:
                best_cnt = max(cnts, key=cv2.contourArea)
                if cv2.contourArea(best_cnt) >= 60:
                    cv2.drawContours(fg_filled, [best_cnt], -1, 255, cv2.FILLED)
            fg_fl_edge = cv2.dilate(fg_filled, np.ones((3, 3), np.uint8)).astype(np.float32) / 255.0
            hat_flower_m = np.clip(fg_fl_edge * (a > 0.30), 0.0, 1.0)
        else:
            hat_flower_m = np.zeros((h, w), dtype=np.float32)
    else:
        hat_flower_m = np.zeros((h, w), dtype=np.float32)
    hat_flower_m = cv2.GaussianBlur(hat_flower_m, (3, 3), 0.7)

    brim_default_y = px_y(0.44 if is_back else (0.39 if name == "high_angle" else (0.28 if name == "low_angle" else 0.37)))
    brim_y_col = np.full(w, np.nan, dtype=np.float32)
    y_scan_lo = int(px_y(0.24))
    y_scan_hi = int(px_y(0.55))
    if not is_back:
        for x_col in range(bx0, bx1 + 1):
            fy_slice = true_face_mask[y_scan_lo:y_scan_hi, x_col]
            hits = np.where(fy_slice > 0.45)[0]
            if len(hits) > 0:
                brim_y_col[x_col] = float(y_scan_lo + hits[0] - 2)
    valid_cols = np.where(~np.isnan(brim_y_col))[0]
    if len(valid_cols) >= 5:
        all_cols = np.arange(w)
        # Slope cleanly down to rear brim default beyond valid face columns (for profile_r/profile_l!)
        interp_y = np.interp(all_cols, valid_cols, brim_y_col[valid_cols]).astype(np.float32)
        left_ramp = np.clip((valid_cols[0] - all_cols) / max(1.0, bw * 0.14), 0.0, 1.0)
        right_ramp = np.clip((all_cols - valid_cols[-1]) / max(1.0, bw * 0.14), 0.0, 1.0)
        rear_ramp = np.maximum(left_ramp, right_ramp)
        brim_y_col = np.maximum(interp_y, interp_y * (1.0 - rear_ramp) + px_y(0.43) * rear_ramp)
    else:
        brim_y_col = np.full(w, brim_default_y, dtype=np.float32)
    brim_y_col = cv2.GaussianBlur(brim_y_col.reshape(1, -1), (25, 1), 6.0).ravel()
    yy_grid = np.arange(h, dtype=np.float32)[:, None]
    above_brim = np.clip((brim_y_col[None, :] - yy_grid) / 5.0, 0.0, 1.0)
    hat_zone = _ellipse_mask(h, w, cx + dir_sign * bw * (0.04 if not is_front_sym else 0.0), px_y(0.22), bw * 0.45, bh * 0.20, feather=7)

    # 3. Antennae (strictly outside dilated straw/flower crown & rejecting green leaves & hat crown arcs!)
    if name == "three_quarter_r":
        ant_l_zone = _poly_norm([(0.46, 0.24), (0.45, 0.12), (0.51, 0.0), (0.67, 0.0), (0.64, 0.09), (0.51, 0.16), (0.51, 0.24)], feather=5)
        ant_r_zone = _poly_norm([(0.72, 0.20), (0.76, 0.09), (0.87, 0.04), (0.98, 0.07), (0.98, 0.17), (0.85, 0.17), (0.76, 0.21)], feather=5)
        hat_protect_ant = np.clip((r - b - 0.16) / 0.14, 0.0, 1.0) * (a > 0.78)
        ant_l_m = ant_l_zone * dark_stroke * (1.0 - hat_protect_ant)
        ant_r_m = ant_r_zone * dark_stroke * (1.0 - hat_protect_ant)
        ant_raw = np.clip(ant_l_m + ant_r_m, 0.0, 1.0)
    else:
        straw_core = ((r - b > 0.16) & (lum > 0.38) & (a > 0.55) & (above_brim > 0.5)).astype(np.uint8)
        straw_closed = cv2.morphologyEx(straw_core, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
        # Guard straw crown + dark crown edge (5px) + flower/leaves (9px)
        crown_outline_guard = cv2.dilate(straw_closed, np.ones((5, 5), np.uint8))
        flower_guard = cv2.dilate((hat_flower_m > 0.18).astype(np.uint8), np.ones((9, 9), np.uint8))
        hat_crown_guard = np.maximum(crown_outline_guard, flower_guard).astype(np.float32)
        ys_st, _ = np.where(straw_closed > 0)
        hat_top_y = int(ys_st.min()) if len(ys_st) > 0 else int(px_y(0.16))
        ant_band_bot = min(px_y(0.40 if name == "high_angle" else 0.34), hat_top_y + bh * (0.28 if name == "high_angle" else 0.18))
        ant_band = _rect_mask(h, w, bx0 - 15, by0 - 15, bx1 + 15, ant_band_bot, feather=1)
        not_green_or_pink = (g - r < 0.025) & (r - g < 0.14)
        ant_stroke = np.clip((0.58 - lum) / 0.22, 0.0, 1.0) * (a > 0.20)
        ant_cand = (ant_stroke > 0.28) & (ant_band > 0.5) & (hat_crown_guard < 0.5) & not_green_or_pink
        ant_dil = cv2.dilate(ant_cand.astype(np.uint8) * 255, np.ones((5, 5), np.uint8))
        n_lbl, lbls, stats, cents = cv2.connectedComponentsWithStats(ant_dil)
        comps = []
        max_top_y = hat_top_y + int(bh * (0.25 if name == "high_angle" else 0.16))
        for l in range(1, n_lbl):
            area = int(stats[l, cv2.CC_STAT_AREA])
            top_y = int(stats[l, cv2.CC_STAT_TOP])
            comp_h = int(stats[l, cv2.CC_STAT_HEIGHT])
            comp_w = int(stats[l, cv2.CC_STAT_WIDTH])
            if area >= 25 and top_y < max_top_y and (comp_h >= 10 or comp_w >= 12):
                comps.append((area, float(cents[l][0]), comp_w, l))
        comps.sort(key=lambda t: t[0], reverse=True)
        top2 = comps[:2]

        def _fill_ant_comp(comp_bool: np.ndarray) -> np.ndarray:
            raw_c = (comp_bool.astype(np.float32) * ant_stroke * (1.0 - hat_crown_guard))
            u8 = cv2.morphologyEx((raw_c > 0.22).astype(np.uint8) * 255, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
            cnts_a, _ = cv2.findContours(u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            filled_a = np.zeros_like(u8)
            for ca in cnts_a:
                if cv2.contourArea(ca) >= 16:
                    cv2.drawContours(filled_a, [ca], -1, 255, cv2.FILLED)
            return np.clip(np.maximum(raw_c, (filled_a.astype(np.float32) / 255.0) * (a > 0.25) * (1.0 - hat_crown_guard)), 0.0, 1.0)

        ant_l_m = np.zeros((h, w), dtype=np.float32)
        ant_r_m = np.zeros((h, w), dtype=np.float32)
        if len(top2) == 2:
            top2.sort(key=lambda t: t[1])
            ant_l_m = _fill_ant_comp(lbls == top2[0][3])
            ant_r_m = _fill_ant_comp(lbls == top2[1][3])
        elif len(top2) == 1:
            c_mask = _fill_ant_comp(lbls == top2[0][3])
            if top2[0][2] > bw * 0.14:
                mid_x = top2[0][1]
                ant_l_m = c_mask * _rect_mask(h, w, 0, 0, mid_x + 2, h, feather=3)
                ant_r_m = c_mask * _rect_mask(h, w, mid_x - 2, 0, w, h, feather=3)
            elif top2[0][1] <= cx:
                ant_l_m = c_mask
            else:
                ant_r_m = c_mask
        ant_raw = np.clip(ant_l_m + ant_r_m, 0.0, 1.0)

    ant_erase = cv2.dilate((ant_raw > 0.14).astype(np.uint8) * 255, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))).astype(np.float32) / 255.0
    hat_flower_m = np.clip(hat_flower_m * (1.0 - ant_erase), 0.0, 1.0)
    hat_brim_ext = np.clip(((brim_y_col[None, :] + 14.0) - yy_grid) / 5.0, 0.0, 1.0) * (1.0 - true_face_mask)
    hat_above_eff = np.maximum(above_brim, hat_brim_ext * (yy_grid < px_y(0.45)))
    # On side profiles, rear hat brim slopes down behind the ear to ~py(0.57)
    if name in ("profile_r", "profile_l"):
        rear_x = _rect_mask(h, w, 0, 0, cx + bw * 0.02, h, feather=9) if name == "profile_r" else _rect_mask(h, w, cx - bw * 0.02, 0, w, h, feather=9)
        rear_straw = rear_x * _rect_mask(h, w, 0, px_y(0.20), w, px_y(0.57), feather=5) * np.clip((r - b - 0.12) / 0.12, 0.0, 1.0) * np.clip((lum - 0.30) / 0.15, 0.0, 1.0) * (1.0 - true_face_mask)
        hat_zone = np.maximum(hat_zone, rear_straw)
        hat_above_eff = np.maximum(hat_above_eff, rear_straw)
    # Capture full straw hat brim & pale cream underside (r - b > 0.04, excluding blue wings & TRUE face!) connected to hat crown!
    not_wing_blue = ~((b >= r - 0.01) & (lum > 0.45))
    hat_straw_cand = ((r - b > 0.04) & (lum > 0.30) & not_wing_blue & (a > 0.25) & (true_face_mask < 0.25) & (wing_up_m < 0.20) & (wing_lo_m < 0.20) & (yy_grid < px_y(0.55))).astype(np.uint8)
    n_hs, hs_lbl, _, _ = cv2.connectedComponentsWithStats(cv2.dilate(hat_straw_cand * 255, np.ones((5, 5), np.uint8)))
    hat_crown_seed = (hat_zone > 0.45) & (above_brim > 0.35)
    hat_conn = np.zeros((h, w), dtype=np.float32)
    for hsl in range(1, n_hs):
        comp_hs = (hs_lbl == hsl)
        if np.any(comp_hs & hat_crown_seed):
            hat_conn[comp_hs] = 1.0
    hat_conn = cv2.GaussianBlur(hat_conn, (5, 5), 1.0) * (1.0 - np.clip(true_face_mask * 1.4, 0.0, 1.0)) * (1.0 - wing_up_m) * (1.0 - wing_lo_m)
    hat_zone = np.maximum(hat_zone, hat_conn)
    hat_above_eff = np.maximum(hat_above_eff, hat_conn)
    hat_m = np.clip(hat_zone * hat_above_eff * (a > 0.25) * (1.0 - ant_erase) * (1.0 - wing_up_m) * (1.0 - wing_lo_m) * (1.0 - hat_flower_m), 0.0, 1.0)

    # 4. Collar (strictly below chin / mouth, above first dark belly stripe!)
    if spec["eyes_visible"] and spec["mouth_roi_norm"]:
        mouth_bot_y = spec["mouth_roi_norm"][3] * h
        collar_top_y = max(px_y(0.53), mouth_bot_y + 2.0)
    else:
        collar_top_y = px_y(0.52)
    collar_cy = max(collar_top_y + bh * 0.028, px_y(0.64 if name == "high_angle" else (0.55 if name == "low_angle" else 0.585)))
    collar_band = _rect_mask(h, w, cx - bw * 0.26, collar_top_y, cx + bw * 0.28, collar_cy + bh * 0.065, feather=5)
    collar_ell = _ellipse_mask(h, w, cx + dir_sign * bw * (0.04 if not is_front_sym else 0.0), collar_cy, bw * 0.22, bh * 0.052, feather=5)
    collar_m = np.clip(collar_band * collar_ell * np.clip((lum - 0.46) / 0.14, 0.0, 1.0) * (a > 0.45) * (1.0 - hat_m) * (1.0 - dark_stroke) * (1.0 - wing_lo_m), 0.0, 1.0)

    # 5. Backpack (warm medium brown leather + full straps/outline; keep bright yellow belly stripes clean!)
    if name == "back":
        bp_cx, bp_cy, bp_rx, bp_ry = cx, px_y(0.68), bw * 0.225, bh * 0.175
    elif name in ("three_quarter_back_r", "three_quarter_back_l"):
        bp_cx, bp_cy, bp_rx, bp_ry = cx - dir_sign * bw * 0.07, px_y(0.68), bw * 0.21, bh * 0.155
    elif is_front_sym:
        bp_cx, bp_cy, bp_rx, bp_ry = cx, px_y(0.68), bw * 0.36, bh * 0.16
    elif name == "three_quarter_r":
        bp_cx, bp_cy, bp_rx, bp_ry = cx - bw * 0.31, px_y(0.71), bw * 0.125, bh * 0.155
    else:
        bp_cx, bp_cy, bp_rx, bp_ry = cx - dir_sign * bw * 0.27, px_y(0.71), bw * 0.145, bh * 0.15
    bp_zone = _ellipse_mask(h, w, bp_cx, bp_cy, bp_rx, bp_ry, feather=5)
    if name == "three_quarter_r":
        strap_poly = _poly_norm([(0.24, 0.62), (0.37, 0.62), (0.51, 0.78), (0.43, 0.85), (0.27, 0.73)], feather=5)
        bp_zone = np.maximum(bp_zone, strap_poly * np.clip(1.0 - (face_yellow > 0.35).astype(np.float32), 0.0, 1.0))
    elif name == "three_quarter_l":
        strap_poly_l = _poly_norm([(0.78, 0.61), (0.62, 0.61), (0.47, 0.78), (0.58, 0.87), (0.78, 0.76)], feather=5)
        bp_zone = np.maximum(bp_zone, strap_poly_l * np.clip(1.0 - (face_yellow > 0.35).astype(np.float32), 0.0, 1.0))
    if is_front_sym and name != "back":
        bp_zone *= (1.0 - _ellipse_mask(h, w, cx, px_y(0.72), bw * 0.19, bh * 0.18, feather=5))
    bright_yellow_stripe = (r > 0.76) & (g > 0.56) & ((r - b) > 0.42)
    leather_interior = (r - b > 0.06) & (lum > 0.12) & (lum < 0.64) & (~bright_yellow_stripe) & (a > 0.40) & (bp_zone > 0.30)
    leather_dil = cv2.dilate(leather_interior.astype(np.uint8) * 255, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))).astype(np.float32) / 255.0
    backpack_m = np.clip(leather_dil * bp_zone * (a > 0.20) * (1.0 - wing_lo_m) * (1.0 - collar_m) * (1.0 - hat_m), 0.0, 1.0)

    # 6. Basket (drawn directly in three_quarter_r, else canonical fallback)
    if name == "three_quarter_r":
        basket_zone = _ellipse_mask(h, w, px_x(0.585), px_y(0.875), bw * 0.125, bh * 0.125, feather=5)
        basket_m = np.clip(basket_zone * (a > 0.25) * (1.0 - collar_m), 0.0, 1.0)
        basket_part = base_1024.copy()
        basket_part[:, :, 3] *= basket_m
        basket_pivot = (int(px_x(0.56)), int(px_y(0.77)))
    else:
        basket_m = np.zeros((h, w), dtype=np.float32)
        basket_part, basket_pivot = fallback_basket[0].copy(), fallback_basket[1]

    # 7. Legs (bottom dark rounded feet)
    if name == "three_quarter_r":
        leg_l_zone = _ellipse_mask(h, w, px_x(0.32), px_y(0.92), bw * 0.065, bh * 0.07, feather=5)
        leg_r_zone = _ellipse_mask(h, w, px_x(0.41), px_y(0.93), bw * 0.06, bh * 0.07, feather=5)
    else:
        leg_l_zone = _ellipse_mask(h, w, cx - bw * 0.095, px_y(0.93), bw * 0.085, bh * 0.075, feather=5)
        leg_r_zone = _ellipse_mask(h, w, cx + bw * 0.095, px_y(0.93), bw * 0.085, bh * 0.075, feather=5)
    leg_l_m = np.clip(leg_l_zone * dark_stroke * (1.0 - backpack_m) * (1.0 - basket_m), 0.0, 1.0)
    leg_r_m = np.clip(leg_r_zone * dark_stroke * (1.0 - backpack_m) * (1.0 - basket_m) * (1.0 - leg_l_m), 0.0, 1.0)

    # 8. Arms (left and right bee paws; NEVER overlap face/eyes!)
    eye_roi_ban = np.zeros((h, w), dtype=np.float32)
    if spec.get("eyes_visible") and spec.get("eye_roi_norm"):
        er_b = spec["eye_roi_norm"]
        eye_roi_ban = _rect_mask(h, w, er_b[0] * w - 10, er_b[1] * h - 10, er_b[2] * w + 10, er_b[3] * h + 10, feather=5)
    tight_face_ban = np.clip((true_face_mask > 0.35).astype(np.float32) + eye_roi_ban, 0.0, 1.0)
    arm_dark = np.clip((0.54 - lum) / 0.22, 0.0, 1.0) * (a > 0.22)
    if name == "three_quarter_r":
        arm_l_zone = _ellipse_mask(h, w, px_x(0.485), px_y(0.695), bw * 0.088, bh * 0.068, feather=5)
        arm_r_zone = _ellipse_mask(h, w, px_x(0.80), px_y(0.64), bw * 0.14, bh * 0.095, feather=5) * _rect_mask(h, w, px_x(0.70), px_y(0.54), bx1, px_y(0.75), feather=5)
        paw_pollen = (r > 0.74) & (g > 0.54) & ((r - b) > 0.34) & (_rect_mask(h, w, px_x(0.83), px_y(0.58), bx1 + 5, px_y(0.74), feather=1) > 0.5)
        paw_pollen_edge = (cv2.dilate(paw_pollen.astype(np.uint8) * 255, np.ones((5, 5), np.uint8)) > 0) & (lum > 0.46)
        face_collar_guard = cv2.dilate(((true_face_mask > 0.25) | (collar_m > 0.15)).astype(np.uint8) * 255, np.ones((7, 7), np.uint8)).astype(np.float32) / 255.0
        arm_r_cand = np.clip(arm_r_zone * (a > 0.25) * (1.0 - basket_m) * (1.0 - tight_face_ban) * (1.0 - face_collar_guard) * (1.0 - paw_pollen_edge.astype(np.float32)), 0.0, 1.0)
        n_ar, ar_lbl, ar_st, _ = cv2.connectedComponentsWithStats((arm_r_cand > 0.20).astype(np.uint8) * 255)
        if n_ar > 1:
            best_ar = 1 + int(np.argmax(ar_st[1:, cv2.CC_STAT_AREA]))
            arm_r_m = arm_r_cand * cv2.GaussianBlur((ar_lbl == best_ar).astype(np.float32), (3, 3), 0.6)
        else:
            arm_r_m = arm_r_cand
    elif name == "high_angle":
        arm_l_zone = _ellipse_mask(h, w, cx - bw * 0.18, px_y(0.73), bw * 0.10, bh * 0.085, feather=5)
        arm_r_zone = _ellipse_mask(h, w, cx + bw * 0.20, px_y(0.73), bw * 0.10, bh * 0.085, feather=5)
        arm_r_m = np.clip(arm_r_zone * arm_dark * (1.0 - backpack_m) * (1.0 - collar_m) * (1.0 - tight_face_ban), 0.0, 1.0)
    elif name == "three_quarter_l":
        arm_l_zone = _ellipse_mask(h, w, cx - bw * 0.24, px_y(0.68), bw * 0.10, bh * 0.08, feather=5)
        arm_r_zone = _ellipse_mask(h, w, cx + bw * 0.08, px_y(0.68), bw * 0.11, bh * 0.085, feather=5)
        arm_r_m = np.clip(arm_r_zone * arm_dark * (1.0 - backpack_m) * (1.0 - collar_m) * (1.0 - basket_m) * (1.0 - tight_face_ban), 0.0, 1.0)
    else:
        arm_l_zone = _ellipse_mask(h, w, cx - bw * 0.20, px_y(0.70), bw * 0.095, bh * 0.08, feather=5)
        arm_r_zone = _ellipse_mask(h, w, cx + bw * 0.22, px_y(0.70), bw * 0.10, bh * 0.08, feather=5)
        arm_r_m = np.clip(arm_r_zone * arm_dark * (1.0 - backpack_m) * (1.0 - collar_m) * (1.0 - basket_m) * (1.0 - tight_face_ban), 0.0, 1.0)
    arm_l_m = np.clip(arm_l_zone * arm_dark * (1.0 - backpack_m) * (1.0 - collar_m) * (1.0 - basket_m) * (1.0 - tight_face_ban), 0.0, 1.0)

    # 9. Partition remaining body cleanly into Head vs Torso + Smooth Stripe Continuation & INPAINT_NS!
    appendages = np.clip(
        wing_up_m + wing_lo_m + ant_l_m + ant_r_m + hat_m + hat_flower_m
        + collar_m + backpack_m + leg_l_m + leg_r_m + arm_l_m + arm_r_m + basket_m,
        0.0, 1.0,
    )
    core = base_1024.copy()
    core[:, :, 3] *= np.clip(1.0 - appendages, 0.0, 1.0)

    neck_split_y = collar_cy
    head_split = _rect_mask(h, w, 0, px_y(0.18), w, neck_split_y + bh * 0.025, feather=5)
    torso_split = _rect_mask(h, w, 0, neck_split_y - bh * 0.025, w, by1 + 10, feather=5)

    brim_mid = float(np.median(brim_y_col[max(0, int(cx - bw * 0.15)):min(w, int(cx + bw * 0.15))]))
    head_cy = max(px_y(0.43), (brim_mid + collar_cy) * 0.5)
    head_ry = max(bh * 0.195, (collar_cy - brim_mid) * 0.60)
    head_ell = _ellipse_mask(h, w, cx + dir_sign * bw * (0.04 if not is_front_sym else 0.0), head_cy, bw * 0.25, head_ry, feather=5)
    face_sil = ((true_face_mask > 0.18) & (yy_grid >= brim_y_col[None, :] - 4.0) & (yy_grid <= collar_cy + bh * 0.045)).astype(np.float32)
    face_sil_dil = cv2.dilate(face_sil, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)))
    head_hull = np.clip(np.maximum(head_ell, face_sil_dil * _rect_mask(h, w, cx - bw * 0.38, brim_mid - 10, cx + bw * 0.38, collar_cy + bh * 0.04, feather=5)), 0.0, 1.0)
    straw_guard = (r - b > 0.08) & (lum > 0.32) & (above_brim > 0.30) & (true_face_mask < 0.25) & (yy_grid < px_y(0.52))
    brim_guard = (hat_conn > 0.20) | ((yy_grid < brim_y_col[None, :] + 10.0) & (true_face_mask < 0.28))
    head_occ_bin = ((hat_m > 0.08) | (hat_flower_m > 0.12) | straw_guard | brim_guard | (arm_l_m > 0.10) | (arm_r_m > 0.10) | (wing_up_m > 0.10) | (wing_lo_m > 0.10) | (ant_l_m > 0.10) | (ant_r_m > 0.10)).astype(np.uint8)
    head_erase = np.maximum(
        (hat_m > 0.08).astype(np.float32),
        cv2.dilate(head_occ_bin * 255, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))).astype(np.float32) / 255.0,
    )
    # Never erase inside true_face_mask eyes/forehead via brim_guard/straw_guard
    head_erase *= (1.0 - np.clip(true_face_mask * 1.4, 0.0, 1.0))
    head_raw = core.copy()
    head_raw[:, :, 3] *= head_split * (head_hull > 0.15).astype(np.float32) * (1.0 - head_erase)
    head_part = _inpaint_rgba(head_raw, np.clip(collar_m * 0.40, 0.0, 1.0), radius=5, silhouette_limit=head_hull)
    head_part[:, :, 3] = np.clip(head_part[:, :, 3] * (head_hull > 0.15).astype(np.float32) * (1.0 - head_erase), 0.0, 1.0)
    head_part = defringe_and_clean_rgba(head_part, remove_specks=True)

    # Real solid abdomen hull (INCLUDE leg_l/leg_r/arm/backpack inside MORPH_CLOSE 35x35 -> ZERO white oval holes!)
    pale_wing_haze = (b > r - 0.02) & (lum > 0.56)
    body_sil = ((a > 0.25) & (~pale_wing_haze) & (wing_up_m < 0.15) & (wing_lo_m < 0.15) & (hat_m < 0.15)).astype(np.uint8)
    if name == "three_quarter_r":
        body_sil = (body_sil * (_poly_norm([(0.0, 0.40), (0.36, 0.40), (0.36, 0.67), (0.0, 0.67)], feather=5) < 0.5)).astype(np.uint8)
    if is_front_sym and name != "back":
        body_sil = (body_sil * (backpack_m < 0.35)).astype(np.uint8)
    body_closed = cv2.morphologyEx((body_sil * (torso_split > 0.3)).astype(np.uint8) * 255, cv2.MORPH_CLOSE, np.ones((35, 35), np.uint8)).astype(np.float32) / 255.0
    torso_hull = cv2.GaussianBlur(body_closed, (15, 15), 4.0)
    torso_hull = np.clip(torso_hull * _ellipse_mask(h, w, cx - dir_sign * bw * (0.02 if not is_front_sym else 0.0), px_y(0.75), bw * 0.27, bh * 0.20, feather=5), 0.0, 1.0)

    # Inpaint first (guarantees ZERO #000000 black!); blend horizontal stripes ONLY on upright horizontal-stripe views (front/back)
    torso_occ_bin = ((backpack_m > 0.10) | (arm_l_m > 0.10) | (arm_r_m > 0.10) | (leg_l_m > 0.12) | (leg_r_m > 0.12) | (basket_m > 0.10) | (wing_lo_m > 0.10) | pale_wing_haze).astype(np.uint8)
    torso_erase = cv2.dilate(torso_occ_bin * 255, np.ones((5, 5), np.uint8)).astype(np.float32) / 255.0
    collar_donor_ban = cv2.dilate((collar_m > 0.12).astype(np.uint8) * 255, np.ones((9, 9), np.uint8)).astype(np.float32) / 255.0
    torso_raw = core.copy()
    torso_raw[:, :, 3] *= torso_split * (torso_hull > 0.18).astype(np.float32) * (1.0 - torso_erase)
    t_hole = ((torso_erase > 0.15) | (torso_raw[:, :, 3] < 0.45)) & (torso_hull > 0.22)
    t_valid = (torso_raw[:, :, 3] >= 0.80) & (~t_hole) & (collar_donor_ban < 0.2) & (~pale_wing_haze) & (torso_raw[:, :, :3].sum(axis=2) > 0.04)
    t_valid_f = cv2.erode(t_valid.astype(np.uint8) * 255, np.ones((3, 3), np.uint8)).astype(np.float32) / 255.0
    if not np.any(t_valid_f > 0.5):
        t_valid_f = t_valid.astype(np.float32)

    torso_inp = _inpaint_rgba(torso_raw, t_hole.astype(np.float32), radius=13, silhouette_limit=torso_hull, fill_full_silhouette=True)
    # Never allow synthetic #000000 black pixels inside torso_inp
    torso_inp[:, :, :3] = np.where((torso_inp[:, :, 3:4] > 0.15) & (torso_inp[:, :, :3].sum(axis=2, keepdims=True) < 0.04), np.array([0.16, 0.10, 0.06], dtype=np.float32), torso_inp[:, :, :3])
    if name in ("front", "back", "high_angle", "low_angle"):
        num_rgb = cv2.GaussianBlur(torso_raw[:, :, :3] * t_valid_f[:, :, None], (121, 9), 34.0, sigmaY=2.2)
        den_w = cv2.GaussianBlur(t_valid_f, (121, 9), 34.0, sigmaY=2.2)
        stripe_fill = np.where(den_w[:, :, None] > 0.12, num_rgb / np.maximum(den_w[:, :, None], 1e-4), torso_inp[:, :, :3])
        h_blend = cv2.GaussianBlur(t_hole.astype(np.float32), (7, 7), 1.8)[:, :, None]
        torso_part = torso_inp.copy()
        torso_part[:, :, :3] = np.clip(torso_part[:, :, :3] * (1.0 - h_blend) + stripe_fill * h_blend, 0.0, 1.0)
        torso_part[:, :, :3] = np.where((torso_part[:, :, 3:4] > 0.15) & (torso_part[:, :, :3].sum(axis=2, keepdims=True) < 0.03), torso_inp[:, :, :3], torso_part[:, :, :3])
    else:
        torso_part = torso_inp.copy()
    torso_part[:, :, 3] = np.where(t_hole, torso_hull, torso_part[:, :, 3])
    torso_part[:, :, 3] = np.clip(torso_part[:, :, 3] * (torso_hull > 0.22).astype(np.float32), 0.0, 1.0)
    tb_opened = cv2.morphologyEx((torso_part[:, :, 3] > 0.25).astype(np.uint8) * 255, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    n_tb, tb_lbl, tb_st, _ = cv2.connectedComponentsWithStats(tb_opened)
    if n_tb > 1:
        best_tb = 1 + int(np.argmax(tb_st[1:, cv2.CC_STAT_AREA]))
        keep_tb = cv2.GaussianBlur((tb_lbl == best_tb).astype(np.float32), (5, 5), 1.0)
        torso_part[:, :, 3] *= keep_tb
    torso_part = defringe_and_clean_rgba(torso_part, remove_specks=True)

    # Inpaint hat straw behind hat_flower + crown-overlapping antennae; erase antennae OUTSIDE straw crown!
    # Exclude dark hair/cheek pixels along bottom-left edge so flower inpaint only samples clean golden straw!
    hat_raw = base_1024.copy()
    hat_straw_only = hat_m * np.clip((r - 0.42) / 0.14, 0.0, 1.0) * np.clip((lum - 0.28) / 0.12, 0.0, 1.0)
    hat_raw[:, :, 3] *= hat_m
    straw_hull = cv2.GaussianBlur(cv2.morphologyEx(((hat_m > 0.14) | ((hat_flower_m > 0.25) & (hat_zone > 0.40))).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((19, 19), np.uint8)).astype(np.float32), (9, 9), 2.5)
    hat_flower_dil = cv2.dilate((hat_flower_m > 0.20).astype(np.uint8) * 255, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))).astype(np.float32) / 255.0
    non_straw_in_flower = ((hat_straw_only < 0.25) & (hat_flower_dil > 0.15)).astype(np.float32)
    hat_holes = np.clip(hat_flower_dil + non_straw_in_flower + ant_erase * (straw_hull > 0.35).astype(np.float32), 0.0, 1.0)
    hat_part = _inpaint_rgba(hat_raw, hat_holes, radius=9, silhouette_limit=straw_hull, fill_full_silhouette=True)
    wing_hat_ban = cv2.dilate(((wing_up_m > 0.08) | (wing_lo_m > 0.08)).astype(np.uint8) * 255, np.ones((7, 7), np.uint8)).astype(np.float32) / 255.0
    hat_part[:, :, 3] *= np.clip((straw_hull > 0.25).astype(np.float32) * (1.0 - ant_erase * (straw_hull <= 0.35).astype(np.float32)) * (1.0 - np.clip(true_face_mask * 1.3, 0.0, 1.0)) * (1.0 - wing_hat_ban), 0.0, 1.0)
    # Drop all small detached specks (< 1200 px) while keeping real brim/crown halves intact!
    n_ht, ht_lbl, ht_st, _ = cv2.connectedComponentsWithStats((hat_part[:, :, 3] > 0.12).astype(np.uint8) * 255)
    if n_ht > 1:
        keep_hat = np.zeros((h, w), dtype=np.float32)
        for hl in range(1, n_ht):
            if int(ht_st[hl, cv2.CC_STAT_AREA]) >= 1200:
                keep_hat[ht_lbl == hl] = 1.0
        if np.any(keep_hat > 0):
            hat_part[:, :, 3] *= cv2.GaussianBlur(keep_hat, (3, 3), 0.6)
    hat_part = defringe_and_clean_rgba(hat_part, remove_specks=True)

    # Strictly strip any straw-hat / flower overlap out of head_part (keeps clean 2px anti-aliased tuck only!)
    hat_solid_interior = cv2.erode((hat_part[:, :, 3] > 0.35).astype(np.uint8) * 255, np.ones((5, 5), np.uint8)).astype(np.float32) / 255.0
    head_part[:, :, 3] *= (1.0 - np.clip(hat_solid_interior + (hat_flower_m > 0.25).astype(np.float32), 0.0, 1.0))
    head_part[:, :, :3] = np.where(head_part[:, :, 3:4] > 0.005, head_part[:, :, :3], 0.0)

    # Build individual RGBA parts (zero out RGB where alpha == 0)
    def make_part(mask: np.ndarray) -> np.ndarray:
        p = base_1024.copy()
        p[:, :, 3] *= np.clip(mask, 0.0, 1.0)
        p[:, :, :3] = np.where(p[:, :, 3:4] > 0.005, p[:, :, :3], 0.0)
        return p

    part_arrays = {
        "torso": torso_part,
        "head": head_part,
        "arm_l": make_part(arm_l_m),
        "arm_r": make_part(arm_r_m),
        "leg_l": make_part(leg_l_m),
        "leg_r": make_part(leg_r_m),
        "wing_up": make_part(wing_up_m),
        "wing_lo": make_part(wing_lo_m),
        "ant_l": make_part(ant_l_m),
        "ant_r": make_part(ant_r_m),
        "hat": hat_part,
        "hat_flower": make_part(hat_flower_m),
        "collar": make_part(collar_m),
        "backpack": make_part(backpack_m),
        "basket": basket_part,
    }
    for pk in ("torso", "head", "hat", "basket"):
        part_arrays[pk][:, :, :3] = np.where(part_arrays[pk][:, :, 3:4] > 0.005, part_arrays[pk][:, :, :3], 0.0)

    # Ensure non-empty articulated arms & antennae (>= 240 px) on occluded/profile views
    for arm_k, opp_k, flip_offset in (("arm_l", "arm_r", -0.20), ("arm_r", "arm_l", 0.20)):
        if int((part_arrays[arm_k][:, :, 3] > 0.20).sum()) < 240:
            opp_arr = part_arrays[opp_k]
            oy, ox = np.where(opp_arr[:, :, 3] > 0.20)
            if len(ox) >= 240:
                tx_arm = int(cx + flip_offset * bw)
                ox_c = int(0.5 * (ox.min() + ox.max()))
                mir_x = cv2.flip(opp_arr, 1)
                mx_ys, mx_xs = np.where(mir_x[:, :, 3] > 0.20)
                dx = tx_arm - int(0.5 * (mx_xs.min() + mx_xs.max()))
                M_arm = np.array([[1.0, 0.0, float(dx)], [0.0, 1.0, 0.0]], dtype=np.float32)
                part_arrays[arm_k] = cv2.warpAffine(mir_x, M_arm, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    for ant_k, opp_ant, flip_off in (("ant_l", "ant_r", -0.10), ("ant_r", "ant_l", 0.10)):
        if int((part_arrays[ant_k][:, :, 3] > 0.20).sum()) < 200:
            opp_a = part_arrays[opp_ant]
            oy, ox = np.where(opp_a[:, :, 3] > 0.20)
            if len(ox) >= 200:
                mir_a = cv2.flip(opp_a, 1)
                mx_ys, mx_xs = np.where(mir_a[:, :, 3] > 0.20)
                dx = int(cx + flip_off * bw) - int(0.5 * (mx_xs.min() + mx_xs.max()))
                M_ant = np.array([[1.0, 0.0, float(dx)], [0.0, 1.0, 0.0]], dtype=np.float32)
                part_arrays[ant_k] = cv2.warpAffine(mir_a, M_ant, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))

    # Nearest-Part Foreground Partition Closure: ensure ZERO foreground wedges of base_1024 are dropped!
    comp_check = np.zeros((h, w), dtype=np.float32)
    for pk in spec["z_order"]:
        if pk in part_arrays:
            pa_a = part_arrays[pk][:, :, 3]
            comp_check = pa_a + comp_check * (1.0 - pa_a)
    uncovered = (a > 0.08) & (comp_check < a * 0.90)
    if name == "three_quarter_r":
        # Never re-attach detached falling golden pollen crumbs or paw pollen clump into any rig part!
        xx_grid = np.arange(w, dtype=np.float32)[None, :]
        pollen_drop_zone = (xx_grid > px_x(0.82)) & (yy_grid > px_y(0.56))
        uncovered &= (~pollen_drop_zone)
    if np.any(uncovered):
        owner_keys = [
            "head", "torso", "hat", "hat_flower", "collar", "backpack",
            "arm_l", "arm_r", "leg_l", "leg_r", "wing_up", "wing_lo", "ant_l", "ant_r",
        ]
        # Build per-pixel distance fields to each non-empty solid part
        dist_stack = []
        for ok in owner_keys:
            solid_ok = (part_arrays[ok][:, :, 3] > 0.35).astype(np.uint8)
            if np.any(solid_ok):
                d_map = cv2.distanceTransform(1 - solid_ok, cv2.DIST_L2, 5)
            else:
                d_map = np.full((h, w), 1e6, dtype=np.float32)
            # Semantic constraints so warm/body pixels never route to wings, straw brims never route to head, and torso stays inside abdomen
            if ok in ("wing_up", "wing_lo"):
                d_map = np.where((b >= r - 0.09) | (lum > 0.62), d_map, 1e6)
            if ok in ("hat", "hat_flower", "ant_l", "ant_r"):
                d_map = np.where((yy_grid <= px_y(0.58)) & not_wing_blue, d_map, 1e6)
            if ok == "head":
                d_map = np.where((hat_conn > 0.20) | (hat_part[:, :, 3] > 0.25) | ((yy_grid < brim_y_col[None, :] + 10.0) & (true_face_mask < 0.28)), 1e6, d_map)
            if ok in ("torso", "leg_l", "leg_r", "backpack"):
                d_map = np.where(yy_grid >= px_y(0.45), d_map, 1e6)
            if ok == "arm_r" and name == "three_quarter_r":
                d_map = np.where((yy_grid <= px_y(0.73)) & (xx_grid >= px_x(0.70)), d_map, 1e6)
            if ok == "torso":
                d_map = np.where(torso_erase > 0.15, 1e6, d_map)
            dist_stack.append(d_map)
        dist_arr = np.stack(dist_stack, axis=0)
        best_owner = np.argmin(dist_arr, axis=0)
        res_alpha = np.clip(a - comp_check, 0.0, 1.0)
        for idx_o, ok in enumerate(owner_keys):
            assign = uncovered & (best_owner == idx_o) & (res_alpha > 0.02)
            if np.any(assign):
                cur = part_arrays[ok]
                new_a = np.clip(cur[:, :, 3] + np.where(assign, res_alpha, 0.0), 0.0, 1.0)
                cur[:, :, :3] = np.where(assign[:, :, None] & (cur[:, :, 3:4] < 0.2), base_1024[:, :, :3], cur[:, :, :3])
                cur[:, :, 3] = new_a
                cur[:, :, :3] = np.where(cur[:, :, 3:4] > 0.005, cur[:, :, :3], 0.0)

    pivots = {
        "torso": [round(cx, 1), round(px_y(0.74), 1)],
        "head": [round(cx + dir_sign * bw * (0.04 if not is_front_sym else 0.0), 1), round(collar_cy, 1)],
        "arm_l": [round(cx - bw * 0.14, 1), round(px_y(0.64), 1)],
        "arm_r": [round(cx + bw * 0.16, 1), round(px_y(0.64), 1)],
        "leg_l": [round(cx - bw * 0.08, 1), round(px_y(0.88), 1)],
        "leg_r": [round(cx + bw * 0.08, 1), round(px_y(0.88), 1)],
        "wing_up": [round(cx - dir_sign * bw * (0.16 if not is_front_sym else 0.20), 1), round(px_y(0.38), 1)],
        "wing_lo": [round(cx - dir_sign * bw * (0.15 if not is_front_sym else 0.18), 1), round(px_y(0.56), 1)],
        "ant_l": [round(cx - bw * 0.08, 1), round(px_y(0.20), 1)],
        "ant_r": [round(cx + bw * 0.12, 1), round(px_y(0.18), 1)],
        "hat": [round(cx + dir_sign * bw * (0.03 if not is_front_sym else 0.0), 1), round(px_y(0.27), 1)],
        "hat_flower": [round(px_x(0.36 if not is_left else 0.64), 1), round(px_y(0.24), 1)],
        "collar": [round(cx + dir_sign * bw * (0.03 if not is_front_sym else 0.0), 1), round(collar_cy, 1)],
        "backpack": [round(bp_cx, 1), round(bp_cy - bh * 0.04, 1)],
        "basket": [round(float(basket_pivot[0]), 1), round(float(basket_pivot[1]), 1)],
    }

    parts_meta: dict[str, dict] = {}
    for pk, arr in part_arrays.items():
        rel_p = Path("orientations") / name / "parts" / f"{pk}.png"
        save_rgba_f32(arr, POSE_DIR / rel_p)
        parts_meta[pk] = {"file": rel_p.as_posix(), "pivot": pivots[pk]}

    # 10. Strictly Contour-Isolated Eyelids & Mouth Visemes (ZERO neighbor bleed, ZERO ghosting!)
    eyelids_meta: dict[str, str] = {}
    mouth_meta: dict[str, str] = {}
    if spec["eyes_visible"]:
        er = spec["eye_roi_norm"]
        mr = spec["mouth_roi_norm"]
        ex0, ey0, ex1, ey1 = int(er[0] * w), int(er[1] * h), int(er[2] * w), int(er[3] * h)
        mx0, my0, mx1, my1 = int(mr[0] * w), int(mr[1] * h), int(mr[2] * w), int(mr[3] * h)

        def _align_to_open(src_arr: np.ndarray) -> np.ndarray:
            def _face_bbox(arr: np.ndarray):
                fy = (arr[:, :, 0] > 0.68) & (arr[:, :, 1] > 0.48) & ((arr[:, :, 0] - arr[:, :, 2]) > 0.36) & (arr[:, :, 3] > 0.5)
                yy_f, xx_f = np.where(fy)
                if len(xx_f) < 200:
                    yy_f, xx_f = np.where(arr[:, :, 3] > 0.15)
                if len(xx_f) == 0:
                    return None
                return float(xx_f.min()), float(yy_f.min()), float(xx_f.max()), float(yy_f.max())

            sb = _face_bbox(src_arr)
            ob = _face_bbox(base_1024)
            if sb is None or ob is None:
                return src_arr
            sbx0, sby0, sbx1, sby1 = sb
            obx0, oby0, obx1, oby1 = ob
            sbw, sbh = max(1.0, sbx1 - sbx0), max(1.0, sby1 - sby0)
            obw, obh = max(1.0, obx1 - obx0), max(1.0, oby1 - oby0)
            if abs(sbw - obw) <= 3 and abs(sbh - obh) <= 3 and abs(sbx0 - obx0) <= 3 and abs(sby0 - oby0) <= 3:
                return src_arr
            sc = 0.5 * (obw / sbw + obh / sbh)
            scx, scy = 0.5 * (sbx0 + sbx1), 0.5 * (sby0 + sby1)
            ocx, ocy = 0.5 * (obx0 + obx1), 0.5 * (oby0 + oby1)
            M_al = np.array([[sc, 0.0, ocx - sc * scx], [0.0, sc, ocy - sc * scy]], dtype=np.float32)
            return cv2.warpAffine(src_arr, M_al, (w, h), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))

        open_src = base_1024
        closed_src = _align_to_open(closed_1024) if closed_1024 is not None else base_1024
        blink_src = _align_to_open(blink_1024) if blink_1024 is not None else closed_src

        # Strict per-eye tight ellipses locked INSIDE face interior (ZERO cheek outline diff, ZERO mouth notch, ZERO hat brim!)
        eye_box_m = np.zeros((h, w), dtype=np.float32)
        eye_box_m[ey0:ey1, ex0:ex1] = 1.0
        mouth_box_m = np.zeros((h, w), dtype=np.float32)
        mouth_box_m[my0:my1, mx0:mx1] = 1.0

        open_lum = open_src[:, :, :3].mean(axis=2)
        hat_guard = cv2.dilate(((hat_m > 0.10) | (hat_flower_m > 0.10) | (wing_up_m > 0.10) | (above_brim > 0.20) | (yy_grid <= brim_y_col[None, :] + 8.0) | straw_guard).astype(np.uint8), np.ones((15, 15), np.uint8)).astype(np.float32)
        face_interior = cv2.erode((open_src[:, :, 3] > 0.85).astype(np.uint8) * 255, np.ones((25, 25), np.uint8)) > 0
        eye_seed = (open_lum < 0.36) & (open_src[:, :, 3] > 0.82) & (eye_box_m > 0.5) & face_interior & (hat_guard < 0.5)
        eye_cc_u8 = cv2.dilate(eye_seed.astype(np.uint8) * 255, np.ones((3, 3), np.uint8))
        n_ec, e_lbl, e_st, e_cent = cv2.connectedComponentsWithStats(eye_cc_u8)
        eye_comps = sorted(
            [(int(e_st[l, cv2.CC_STAT_AREA]), l) for l in range(1, n_ec) if e_st[l, cv2.CC_STAT_AREA] >= 65],
            reverse=True,
        )[:(1 if name in ("profile_r", "profile_l") else 2)]
        eye_mask = np.zeros((h, w), dtype=np.float32)
        for _, el in eye_comps:
            ex_c, ey_c = float(e_cent[el][0]), float(e_cent[el][1])
            erx = min(44.0, max(16.0, float(e_st[el, cv2.CC_STAT_WIDTH]) * 0.52))
            ery = min(38.0, max(16.0, float(e_st[el, cv2.CC_STAT_HEIGHT]) * 0.50))
            eye_mask = np.maximum(eye_mask, _ellipse_mask(h, w, ex_c, ey_c, erx, ery, feather=7))
        eye_safe = cv2.GaussianBlur((cv2.erode((open_src[:, :, 3] > 0.85).astype(np.uint8) * 255, np.ones((15, 15), np.uint8)) > 0).astype(np.float32), (5, 5), 1.0)
        eye_mask = np.clip(eye_mask * eye_safe * (1.0 - hat_guard) * (head_hull > 0.25).astype(np.float32), 0.0, 1.0)

        # Strict single tight mouth ellipse (ZERO square border, ZERO collar, ZERO brown arm/paw!)
        mouth_diff = np.max(np.abs(open_src[:, :, :3] - closed_src[:, :, :3]), axis=2)
        open_rg = open_src[:, :, 0] - open_src[:, :, 1]
        closed_lum = closed_src[:, :, :3].mean(axis=2)
        non_mouth_guard = cv2.dilate(((collar_m + arm_l_m + arm_r_m + eye_mask) > 0.12).astype(np.uint8), np.ones((11, 11), np.uint8)).astype(np.float32)
        mouth_seed_raw = ((mouth_diff > 0.08) | (open_rg > 0.16) | ((open_lum < 0.44) & (open_src[:, :, 3] > 0.7)) | ((closed_lum < 0.44) & (closed_src[:, :, 3] > 0.7))) & (mouth_box_m > 0.5) & (non_mouth_guard < 0.5)
        n_mc, m_lbl, m_st, m_cent = cv2.connectedComponentsWithStats(cv2.dilate(mouth_seed_raw.astype(np.uint8) * 255, np.ones((5, 5), np.uint8)))
        if n_mc > 1:
            best_mc = 1 + int(np.argmax(m_st[1:, cv2.CC_STAT_AREA]))
            mouth_seed = mouth_seed_raw & (m_lbl == best_mc)
            mcx, mcy = float(m_cent[best_mc][0]), float(m_cent[best_mc][1])
            mrx = max(24.0, min(52.0, float(m_st[best_mc, cv2.CC_STAT_WIDTH]) * 0.72))
            mry = max(18.0, min(42.0, float(m_st[best_mc, cv2.CC_STAT_HEIGHT]) * 0.72))
        else:
            mouth_seed = mouth_seed_raw
            mcx, mcy = (mx0 + mx1) * 0.5, (my0 + my1) * 0.5
            mrx, mry = 34.0, 26.0
        mouth_mask = np.clip(_ellipse_mask(h, w, mcx, mcy, mrx, mry, feather=9) * (1.0 - non_mouth_guard) * (1.0 - eye_box_m) * (open_src[:, :, 3] > 0.35).astype(np.float32), 0.0, 1.0)
        eye_mask = np.clip(eye_mask * (1.0 - mouth_mask), 0.0, 1.0)

        def save_roi_overlay(src_arr: np.ndarray, mask_2d: np.ndarray, rel_name: str) -> str:
            ov = src_arr.copy()
            ov[:, :, 3] = np.clip(ov[:, :, 3] * mask_2d, 0.0, 1.0)
            ov[:, :, :3] = np.where(ov[:, :, 3:4] > 0.005, ov[:, :, :3], 0.0)
            rel_p = Path("orientations") / name / rel_name
            save_rgba_f32(ov, POSE_DIR / rel_p)
            return rel_p.as_posix()

        # Half blink: uniform warm honey-yellow face skin tone on BOTH eyes (never brown hat/lash!),
        # keeping full face pixels across bridge (no white hole!)
        warm_face_pts = closed_src[:, :, :3][
            (closed_src[:, :, 3] > 0.85)
            & (closed_src[:, :, 0] > 0.76)
            & (closed_src[:, :, 1] > 0.56)
            & ((closed_src[:, :, 0] - closed_src[:, :, 2]) > 0.36)
            & (head_hull > 0.5)
        ]
        uniform_skin_rgb = np.median(warm_face_pts, axis=0) if len(warm_face_pts) > 0 else np.array([0.96, 0.78, 0.30], dtype=np.float32)

        # Prevent any white/transparent boundary sliver inside blink_src eye ellipses
        blink_clean = blink_src.copy()
        blink_gap = (eye_mask > 0.05) & (blink_clean[:, :, 3] < 0.90)
        if np.any(blink_gap):
            blink_clean[:, :, :3] = np.where(blink_gap[:, :, None], open_src[:, :, :3], blink_clean[:, :, :3])
            blink_clean[:, :, 3] = np.where(blink_gap, np.maximum(blink_clean[:, :, 3], open_src[:, :, 3]), blink_clean[:, :, 3])

        half_arr = open_src.copy()
        for _, el in eye_comps:
            ex_i = int(e_st[el, cv2.CC_STAT_LEFT])
            ey_i = int(e_st[el, cv2.CC_STAT_TOP])
            ew_i = int(e_st[el, cv2.CC_STAT_WIDTH])
            eh_i = int(e_st[el, cv2.CC_STAT_HEIGHT])
            lid_drop = ey_i + int(eh_i * 0.48)
            eye_comp = (e_lbl == el)
            for xx in range(max(0, ex_i - 2), min(w, ex_i + ew_i + 2)):
                col_ys = np.where(eye_comp[:, xx])[0]
                if len(col_ys) == 0:
                    continue
                top_c = int(col_ys.min())
                u = (xx - (ex_i + ew_i * 0.5)) / max(1.0, ew_i * 0.54)
                curve_y = lid_drop - int(3.0 * (u * u))
                if curve_y > top_c + 1:
                    half_arr[max(0, top_c - 2):curve_y, xx, :3] = uniform_skin_rgb
                    half_arr[max(0, curve_y - 2):curve_y + 1, xx, :3] = np.array([0.20, 0.13, 0.09], dtype=np.float32)

        eyelids_meta = {
            "open": save_roi_overlay(open_src, eye_mask, "eyelids_open.png"),
            "half": save_roi_overlay(half_arr, eye_mask, "eyelids_half.png"),
            "closed_happy": save_roi_overlay(blink_clean, eye_mask, "eyelids_closed_happy.png"),
            "sleep": save_roi_overlay(blink_clean, eye_mask, "eyelids_sleep.png"),
            "wide": save_roi_overlay(open_src, eye_mask, "eyelids_wide.png"),
        }

        # Clean single-cel mouth visemes on natural gradient chin (cv2.inpaint removes closed line without square patch!)
        if np.any(mouth_seed):
            chin_hole = cv2.dilate(mouth_seed.astype(np.uint8) * 255, np.ones((7, 7), np.uint8))
            chin_bgr = cv2.cvtColor(np.clip(closed_src[:, :, :3] * 255.0, 0, 255).astype(np.uint8), cv2.COLOR_RGB2BGR)
            clean_chin_rgb = cv2.cvtColor(cv2.inpaint(chin_bgr, chin_hole, 7, cv2.INPAINT_NS), cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0

            def _scale_mouth(sx: float, sy: float) -> np.ndarray:
                cavity = ((open_rg > 0.14) | (open_lum < 0.44)) & (mouth_box_m > 0.5) & (non_mouth_guard < 0.5)
                cav_soft = cv2.GaussianBlur(cavity.astype(np.float32), (3, 3), 0.7)
                M = np.array([[sx, 0.0, mcx * (1.0 - sx)], [0.0, sy, mcy * (1.0 - sy)]], dtype=np.float32)
                w_rgb = cv2.warpAffine(open_src[:, :, :3], M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
                w_cav = cv2.warpAffine(cav_soft, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0.0)
                out_m = closed_src.copy()
                out_m[:, :, :3] = clean_chin_rgb * (1.0 - w_cav[:, :, None]) + w_rgb * w_cav[:, :, None]
                return out_m

            gasp_arr = _scale_mouth(0.58, 0.82)
            laugh_arr = _scale_mouth(1.36, 1.24)
        else:
            gasp_arr = open_src.copy()
            laugh_arr = open_src.copy()

        mouth_meta = {
            "closed": save_roi_overlay(closed_src, mouth_mask, "mouth_closed.png"),
            "gasp": save_roi_overlay(gasp_arr, mouth_mask, "mouth_gasp.png"),
            "talk": save_roi_overlay(open_src, mouth_mask, "mouth_talk.png"),
            "laugh": save_roi_overlay(laugh_arr, mouth_mask, "mouth_laugh.png"),
        }

    if not spec["eyes_visible"]:
        canon_ref = None
    elif name == "three_quarter_r":
        canon_ref = "orientations/three_quarter_r/full_talk.png"
    else:
        canon_ref = f"orientations/{name}/full_closed.png"
    return {
        "eyes_visible": spec["eyes_visible"],
        "canonical_eye_ref": canon_ref,
        "eye_roi_norm": spec["eye_roi_norm"],
        "mouth_roi_norm": spec["mouth_roi_norm"],
        "z_order": spec["z_order"],
        "parts": parts_meta,
        "eyelids": eyelids_meta,
        "mouth_visemes": mouth_meta,
        "variants": {},
    }


def build_contact_sheet(manifest: dict, out_jpg: Path) -> None:
    """Create compressed contact sheet pose_library_review.jpg (<= 250 KB) showing
    all 10 orientations, action/emotion variants, and 16-part exploded breakdowns."""
    def fnt(sz: int, bold: bool = False):
        p = "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf"
        return ImageFont.truetype(p, sz) if Path(p).exists() else ImageFont.load_default()

    W_c, H_c = 1800, 1740
    board = Image.new("RGB", (W_c, H_c), (247, 241, 228))
    dr = ImageDraw.Draw(board)
    dr.rectangle([0, 0, W_c, 74], fill=(52, 35, 24))
    dr.text((28, 12), "L'ABEILLE VOYAGEUSE V6 — BIBLIOTHEQUE DE POSES 2D & RIG 16 PARTIES", font=fnt(28, True), fill=(255, 243, 210))
    dr.text((28, 46), "10 orientations + variantes + decoupage 16 parties RGBA + reassemblage sur fond sombre #10182A", font=fnt(16), fill=(230, 206, 168))

    def paste_tile(x: int, y: int, tw: int, th: int, img_path: Path | None, label: str, bg=(255, 253, 248), tight_crop: bool = False, pil_override: Image.Image | None = None):
        dr.rounded_rectangle([x, y, x + tw, y + th], radius=8, fill=bg, outline=(190, 168, 134), width=2)
        im = pil_override
        if im is None and img_path is not None and img_path.exists():
            im = Image.open(img_path).convert("RGBA")
        if im is not None:
            if tight_crop:
                bb = im.getbbox()
                if bb:
                    pad = 12
                    im = im.crop((max(0, bb[0] - pad), max(0, bb[1] - pad), min(im.width, bb[2] + pad), min(im.height, bb[3] + pad)))
            im.thumbnail((tw - 14, th - 32), Image.Resampling.LANCZOS)
            board.paste(im, (x + (tw - im.width) // 2, y + 4 + (th - 28 - im.height) // 2), im)
        dr.rectangle([x + 2, y + th - 24, x + tw - 2, y + th - 2], fill=(66, 46, 30))
        dr.text((x + 8, y + th - 21), label, font=fnt(13, True), fill=(255, 245, 220))

    # Row 1 & 2: 10 Orientations (5x2)
    dr.text((24, 84), "1. ORIENTATIONS CANONIQUES (10 VUES)", font=fnt(19, True), fill=(66, 46, 30))
    ori_names = list(manifest["orientations"].keys())
    for i, oname in enumerate(ori_names[:10]):
        col, row = i % 5, i // 5
        tx, ty = 24 + col * 352, 114 + row * 212
        img_p = POSE_DIR / "orientations" / oname / "full_talk.png"
        if not img_p.exists():
            img_p = POSE_DIR / "orientations" / oname / "full_closed.png"
        paste_tile(tx, ty, 340, 202, img_p, oname)

    # Row 3: Key Action / Emotion Variants
    dr.text((24, 548), "2. VARIANTES D'ACTION & EMOTIONS CLES (BD pp. 4-13)", font=fnt(19, True), fill=(66, 46, 30))
    var_items = list(manifest.get("action_poses", {}).items())[:9]
    for i, (vname, vinfo) in enumerate(var_items):
        tx = 24 + i * 195
        paste_tile(tx, 578, 186, 200, POSE_DIR / vinfo["file"], vname)

    # Row 4 & 5: Exploded 16-Part Breakdown (three_quarter_r + back)
    dr.text((24, 796), "3. DECOUPAGE 16 PARTIES INDEPENDANTES RGBA (EXEMPLE: three_quarter_r & back)", font=fnt(19, True), fill=(66, 46, 30))
    part_keys = ["torso", "head", "hat", "hat_flower", "collar", "backpack", "basket", "wing_up", "wing_lo", "arm_l", "arm_r", "leg_l", "leg_r", "ant_l", "ant_r"]
    for i, pk in enumerate(part_keys):
        col, row = i % 8, i // 8
        tx, ty = 24 + col * 220, 828 + row * 196
        tbg = (118, 132, 156) if "wing" in pk else ((185, 192, 206) if "collar" in pk else (236, 232, 224))
        paste_tile(tx, ty, 210, 186, POSE_DIR / "orientations" / "three_quarter_r" / "parts" / f"{pk}.png", f"3/4R:{pk}", bg=tbg, tight_crop=True)
    # Last slot in row 5: back torso inpainted
    paste_tile(24 + 7 * 220, 828 + 196, 210, 186, POSE_DIR / "orientations" / "back" / "parts" / "torso.png", "back:torso(inp)", bg=(236, 232, 224), tight_crop=True)

    # Row 6: Eyelids & Mouth Visemes check (strictly contour-isolated!)
    dr.text((24, 1228), "4. PAUPIERES & VISEMES PIXEL-LOCKED (three_quarter_r — sans bavure ni ghosting)", font=fnt(18, True), fill=(66, 46, 30))
    vis_tiles = [
        ("eye:open", POSE_DIR / "orientations" / "three_quarter_r" / "eyelids_open.png"),
        ("eye:half", POSE_DIR / "orientations" / "three_quarter_r" / "eyelids_half.png"),
        ("eye:closed_happy", POSE_DIR / "orientations" / "three_quarter_r" / "eyelids_closed_happy.png"),
        ("mouth:closed", POSE_DIR / "orientations" / "three_quarter_r" / "mouth_closed.png"),
        ("mouth:gasp", POSE_DIR / "orientations" / "three_quarter_r" / "mouth_gasp.png"),
        ("mouth:talk", POSE_DIR / "orientations" / "three_quarter_r" / "mouth_talk.png"),
        ("mouth:laugh", POSE_DIR / "orientations" / "three_quarter_r" / "mouth_laugh.png"),
        ("back:wings", POSE_DIR / "orientations" / "back" / "parts" / "wing_up.png"),
    ]
    for i, (lbl, pth) in enumerate(vis_tiles):
        tbg = (118, 132, 156) if "wing" in lbl else (238, 234, 226)
        paste_tile(24 + i * 220, 1258, 210, 198, pth, lbl, bg=tbg, tight_crop=True)

    # Row 7: Dark-Background (#10182A) 16-Part Reassembly Verification Strip
    dr.text((24, 1474), "5. REASSEMBLAGE 16 PARTIES & DETOURAGE SUR FOND SOMBRE #10182A (ZERO HALO BLANC)", font=fnt(18, True), fill=(66, 46, 30))

    def reassemble_orientation(oname: str, var_name: str | None = None) -> Image.Image:
        om = manifest["orientations"][oname]
        comp = Image.new("RGBA", (REF_SIZE, REF_SIZE), (0, 0, 0, 0))
        vparts = om.get("variants", {}).get(var_name, {}).get("parts", {}) if var_name else {}
        for pk in om["z_order"]:
            if pk in ("eyelids", "mouth_visemes", "basket") and var_name == "winter_bonnet" and pk == "basket":
                continue
            if pk == "eyelids":
                pth = om["eyelids"].get("open")
            elif pk == "mouth_visemes":
                pth = om["mouth_visemes"].get("closed")
            else:
                pmeta = vparts.get(pk) or om["parts"].get(pk)
                pth = pmeta["file"] if pmeta else None
            if pth and (POSE_DIR / pth).exists():
                layer = Image.open(POSE_DIR / pth).convert("RGBA")
                comp = Image.alpha_composite(comp, layer)
        return comp

    dark_checks = [
        ("reasm:3/4R", reassemble_orientation("three_quarter_r")),
        ("reasm:front", reassemble_orientation("front")),
        ("reasm:3/4L", reassemble_orientation("three_quarter_l")),
        ("reasm:profile_r", reassemble_orientation("profile_r")),
        ("reasm:back", reassemble_orientation("back")),
        ("reasm:high_angle", reassemble_orientation("high_angle")),
        ("reasm:winter_bonnet", reassemble_orientation("three_quarter_r", "winter_bonnet")),
    ]
    for i, (lbl, comp_im) in enumerate(dark_checks):
        paste_tile(24 + i * 252, 1504, 240, 214, None, lbl, bg=(16, 24, 42), pil_override=comp_im)

    # Save compressed JPEG strictly <= 245 KB
    for q in (80, 72, 64, 56, 48, 40):
        board.save(out_jpg, format="JPEG", quality=q, optimize=True)
        if out_jpg.stat().st_size <= 245_000:
            return
    for sc in (0.85, 0.76, 0.68):
        scaled = board.resize((int(W_c * sc), int(H_c * sc)), Image.Resampling.LANCZOS)
        for q in (72, 62, 54):
            scaled.save(out_jpg, format="JPEG", quality=q, optimize=True)
            if out_jpg.stat().st_size <= 245_000:
                return


# ---------------------------------------------------------------------------
# Checkpoint & Main Execution
# ---------------------------------------------------------------------------

def load_ckpt() -> dict:
    if CKPT_FILE.exists():
        return json.loads(CKPT_FILE.read_text(encoding="utf-8"))
    return {"completed": {}}


def save_ckpt(data: dict) -> None:
    tmp = CKPT_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(CKPT_FILE)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="List pose library plan without calling ComfyUI")
    ap.add_argument("--only", nargs="*", help="Subset of orientation or variant names")
    ap.add_argument("--segment-only", action="store_true", help="Re-run 16-part segmentation, manifest.json & review sheet from existing full PNGs")
    ap.add_argument("--force", action="store_true", help="Regenerate images even if cached")
    ap.add_argument("--clip-device", default="cpu", choices=["cpu", "default"])
    ap.add_argument("--timeout", type=int, default=1200)
    args = ap.parse_args()

    if args.dry_run:
        print(f"[DRY-RUN] V6 Pose Library (ComfyUI alive={comfy_alive()}):")
        print("  Orientations (10):")
        for sp in ORIENTATION_SPECS:
            out_f = POSE_DIR / "orientations" / sp["name"] / "full_talk.png"
            st = "DONE" if out_f.exists() and not args.force else "PENDING"
            print(f"    [{st:7s}] {sp['name']:22s} | mode={sp['source_mode']:16s} | eyes_visible={sp['eyes_visible']}")
        print("  Action/Emotion Variants (9):")
        for vp in ACTION_VARIANT_SPECS:
            out_f = POSE_DIR / "variants" / f"{vp['name']}.png"
            st = "DONE" if out_f.exists() and not args.force else "PENDING"
            print(f"    [{st:7s}] {vp['name']:22s} | mode={vp['source_mode']:16s} | {vp['description']}")
        return 0

    tmp_dir = POSE_DIR / "_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    ckpt = load_ckpt()

    # Prepare canonical white-matted square references
    ref_files = {
        "pollen": prepare_sq_ref(ACTORS_DIR / "lili_pollen.png", tmp_dir / "ref_pollen_sq.png"),
        "fly": prepare_sq_ref(ACTORS_DIR / "lili_fly.png", tmp_dir / "ref_fly_sq.png"),
        "lantern": prepare_sq_ref(ACTORS_DIR / "lili_lantern.png", tmp_dir / "ref_lantern_sq.png"),
    }

    uploaded_cache: dict[str, str] = {}

    def get_up(p: Path) -> str:
        k = str(p.resolve())
        if k not in uploaded_cache:
            uploaded_cache[k] = upload_image(p)
        return uploaded_cache[k]

    if not args.segment_only:
        if not comfy_alive():
            print(f"[ERROR] ComfyUI is not running at {COMFY_URL}.", file=sys.stderr)
            return 2

        # 1. Generate / copy base orientations + surgical closed/blink edits
        for sp in ORIENTATION_SPECS:
            oname = sp["name"]
            if args.only and oname not in args.only:
                continue
            odir = POSE_DIR / "orientations" / oname
            odir.mkdir(parents=True, exist_ok=True)
            talk_png = odir / "full_talk.png"
            closed_png = odir / "full_closed.png"
            blink_png = odir / "full_blink.png"

            if sp["source_mode"] == "canonical_direct":
                if not talk_png.exists() or args.force:
                    arr = normalize_rgba_to_canvas(Image.open(PILOT_DIR / "lili_pollen_hd_talk.png"))
                    save_rgba_f32(arr, talk_png)
                if not closed_png.exists() or args.force:
                    arr_c = normalize_rgba_to_canvas(Image.open(PILOT_DIR / "lili_pollen_edit_closed.png"))
                    save_rgba_f32(arr_c, closed_png)
                if not blink_png.exists() or args.force:
                    arr_b = normalize_rgba_to_canvas(Image.open(PILOT_DIR / "lili_pollen_edit_blink.png"))
                    save_rgba_f32(arr_b, blink_png)
                print(f"[CANONICAL] {oname} normalized directly from HD pixel-locked canonical sprites.", flush=True)
                continue

            # ComfyUI generation conditioned on canonical ref -> base has sweet closed smile!
            ref_white_768 = odir / "_base_white768.png"
            base_out = odir / ("full_closed.png" if sp["eyes_visible"] else "full_talk.png")
            if not base_out.exists() or args.force:
                print(f"[GEN ORIENTATION] {oname} (seed={sp['seed']})...", flush=True)
                raw_tmp = tmp_dir / f"{oname}_raw.png"
                wf = build_turbo_edit_workflow(
                    sp["prompt"], get_up(ref_files[sp["ref_key"]]), sp["seed"],
                    f"v6_pose/{oname}", clip_device=args.clip_device, upscale=False,
                )
                dt = run_job_with_retry(wf, raw_tmp, timeout_s=args.timeout, retries=1)
                Image.open(raw_tmp).convert("RGB").resize((768, 768), Image.Resampling.LANCZOS).save(ref_white_768)
                arr = matte_white_to_rgba_defringed(raw_tmp, size=REF_SIZE)
                save_rgba_f32(arr, base_out)
                raw_tmp.unlink(missing_ok=True)
                free_comfy_cache(unload_models=True)
                time.sleep(1.5)
                print(f"    -> {oname} base saved ({dt:.1f}s)", flush=True)

            # Surgical open-mouth talk & blink edits for eyes_visible orientations
            if sp["eyes_visible"]:
                if not ref_white_768.exists():
                    prepare_sq_ref(base_out, ref_white_768, size=768)
                if not talk_png.exists() or args.force:
                    print(f"[EDIT TALK] {oname}...", flush=True)
                    raw_t = tmp_dir / f"{oname}_talk_raw.png"
                    wf_t = build_turbo_edit_workflow(
                        "Keep the entire cute round yellow-and-black striped cartoon honeybee character, straw sunhat with pink flower, "
                        "curved antennae, big sparkling dark amber-brown eyes, rosy cheeks, fluffy cream neck ruff, brown backpack, "
                        "translucent wings, 2D cartoon style, and pure solid #FFFFFF white background 100% identical to the input image. "
                        "ONLY edit the mouth: gently open her smiling mouth cheerfully showing a cute warm pink interior as if speaking happily. "
                        "Preserve exact pixel alignment everywhere else.",
                        get_up(ref_white_768), sp["seed"] + 50, f"v6_pose/{oname}_talk",
                        clip_device=args.clip_device, upscale=False,
                    )
                    run_job_with_retry(wf_t, raw_t, timeout_s=args.timeout, retries=1)
                    save_rgba_f32(matte_white_to_rgba_defringed(raw_t, size=REF_SIZE), talk_png)
                    raw_t.unlink(missing_ok=True)
                    free_comfy_cache(unload_models=True)
                    time.sleep(1.5)

                if not blink_png.exists() or args.force:
                    print(f"[EDIT BLINK] {oname}...", flush=True)
                    raw_b = tmp_dir / f"{oname}_blink_raw.png"
                    if oname in ("profile_r", "profile_l"):
                        blink_prompt = (
                            "Keep the exact strict side-profile head angle, straw sunhat with pink flower, curved antennae, rosy cheek, "
                            "fluffy cream neck ruff, brown backpack, translucent wings, 2D cartoon style, and pure solid #FFFFFF white background "
                            "100% identical to the input image. Do NOT rotate the head and do NOT show a second eye. "
                            "ONLY close the single visible side-profile eye into one warm joyful upward-curved happy blinking eyelid in dark brown ink "
                            "and keep the sweet closed-mouth smile. Preserve exact pixel alignment everywhere else."
                        )
                    else:
                        blink_prompt = (
                            "Keep the entire cute round yellow-and-black striped cartoon honeybee character, straw sunhat with pink flower, "
                            "curved antennae, rosy cheeks, fluffy cream neck ruff, brown backpack, translucent wings, 2D cartoon style, "
                            "and pure solid #FFFFFF white background 100% identical to the input image. "
                            "ONLY close both eyes into warm, joyful upward-curved happy cartoon blinking eyelids in dark brown ink and keep a sweet closed-mouth smile. "
                            "Preserve exact pixel alignment everywhere else."
                        )
                    wf_b = build_turbo_edit_workflow(
                        blink_prompt,
                        get_up(ref_white_768), sp["seed"] + 60, f"v6_pose/{oname}_blink",
                        clip_device=args.clip_device, upscale=False,
                    )
                    run_job_with_retry(wf_b, raw_b, timeout_s=args.timeout, retries=1)
                    save_rgba_f32(matte_white_to_rgba_defringed(raw_b, size=REF_SIZE), blink_png)
                    raw_b.unlink(missing_ok=True)
                    free_comfy_cache(unload_models=True)
                    time.sleep(1.5)

        # 2. Generate / normalize Action & Emotion Key Variants
        vdir = POSE_DIR / "variants"
        vdir.mkdir(parents=True, exist_ok=True)
        for vp in ACTION_VARIANT_SPECS:
            vname = vp["name"]
            if args.only and vname not in args.only:
                continue
            v_png = vdir / f"{vname}.png"
            if vp["source_mode"] == "canonical_direct":
                src = (PILOT_DIR / "lili_fly_hd.png") if vname == "fly" else (ANIME_DIR / "lili_lantern_hd_talk.png")
                if not src.exists():
                    src = ACTORS_DIR / ("lili_fly.png" if vname == "fly" else "lili_lantern.png")
                if not v_png.exists() or args.force:
                    save_rgba_f32(normalize_rgba_to_canvas(Image.open(src)), v_png)
                print(f"[CANONICAL VARIANT] {vname} -> {v_png.name}", flush=True)
                continue

            if not v_png.exists() or args.force:
                print(f"[GEN VARIANT] {vname} ({vp['description']})...", flush=True)
                raw_v = tmp_dir / f"var_{vname}_raw.png"
                wf_v = build_turbo_edit_workflow(
                    vp["prompt"], get_up(ref_files[vp["ref_key"]]), vp["seed"],
                    f"v6_pose/var_{vname}", clip_device=args.clip_device, upscale=False,
                )
                dt = run_job_with_retry(wf_v, raw_v, timeout_s=args.timeout, retries=1)
                save_rgba_f32(defringe_and_clean_rgba(matte_white_to_rgba_defringed(raw_v, size=REF_SIZE), remove_specks=True), v_png)
                raw_v.unlink(missing_ok=True)
                free_comfy_cache(unload_models=True)
                time.sleep(1.5)
                print(f"    -> {v_png.name} saved ({dt:.1f}s)", flush=True)

    # 3. Clean existing full poses (tight #FFFFFF de-fringe + speck cleanup) + 16-Part Anatomical Segmentation
    for sp in ORIENTATION_SPECS:
        odir = POSE_DIR / "orientations" / sp["name"]
        for fn in ("full_talk.png", "full_closed.png", "full_blink.png"):
            fp = odir / fn
            if fp.exists() and sp["source_mode"] != "canonical_direct":
                save_rgba_f32(defringe_and_clean_rgba(load_rgba_f32(fp), remove_specks=True), fp)
    for vp in ACTION_VARIANT_SPECS:
        vp_p = POSE_DIR / "variants" / f"{vp['name']}.png"
        if vp_p.exists() and vp["source_mode"] != "canonical_direct":
            save_rgba_f32(defringe_and_clean_rgba(load_rgba_f32(vp_p), remove_specks=True), vp_p)

    tq_talk = load_rgba_f32(POSE_DIR / "orientations" / "three_quarter_r" / "full_talk.png")
    fallback_basket = extract_canonical_basket_patch(tq_talk)

    orientations_manifest: dict[str, dict] = {}
    for sp in ORIENTATION_SPECS:
        oname = sp["name"]
        odir = POSE_DIR / "orientations" / oname
        talk_p = odir / "full_talk.png"
        closed_p = odir / "full_closed.png"
        if not talk_p.exists() and not closed_p.exists():
            if args.only:
                continue
            raise FileNotFoundError(f"Missing generated orientation {talk_p}")
        base_arr = load_rgba_f32(talk_p if talk_p.exists() else closed_p)
        closed_arr = load_rgba_f32(closed_p) if closed_p.exists() else None
        blink_arr = load_rgba_f32(odir / "full_blink.png") if (odir / "full_blink.png").exists() else None
        orientations_manifest[oname] = segment_orientation_16_parts(
            oname, sp, base_arr, closed_arr, blink_arr, fallback_basket, odir / "parts",
        )

    # Segment special swap parts for winter_bonnet (strictly blue knit cap+pom-pom & full hanging blue scarf!)
    wb_path = POSE_DIR / "variants" / "winter_bonnet.png"
    if wb_path.exists():
        wb_arr = load_rgba_f32(wb_path)
        wb_dir = POSE_DIR / "variants" / "winter_bonnet_parts"
        wb_dir.mkdir(parents=True, exist_ok=True)
        r_w, g_w, b_w, a_w = [wb_arr[:, :, i] for i in range(4)]
        lum_w = (r_w + g_w + b_w) / 3.0
        ys, xs = np.where(a_w > 0.1)
        bx0, by0, bx1, by1 = int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
        bw, bh = bx1 - bx0, by1 - by0

        # Sky-blue knit wool pixels (clearly saturated blue; excludes yellow face, brown backpack/antennae, pale wings!)
        sky_blue = (b_w - r_w > 0.11) & (b_w > 0.42) & (a_w > 0.35)
        blue_dil = cv2.dilate(sky_blue.astype(np.uint8) * 255, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))).astype(np.float32) / 255.0

        # Subtract dilated dark antennae strokes above/across cap AND pale wing pixels on left
        ant_dark_w = (lum_w < 0.42) & (b_w - r_w < 0.05) & (_rect_mask(REF_SIZE, REF_SIZE, 0, 0, REF_SIZE, by0 + bh * 0.34, feather=1) > 0.5)
        ant_guard_w = cv2.dilate(ant_dark_w.astype(np.uint8) * 255, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))).astype(np.float32) / 255.0
        wing_pale_w = ((lum_w > 0.54) & (b_w - r_w < 0.22) & (_rect_mask(REF_SIZE, REF_SIZE, 0, by0 + bh * 0.12, bx0 + bw * 0.34, by1, feather=1) > 0.5))
        wing_guard_w = cv2.dilate(wing_pale_w.astype(np.uint8) * 255, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))).astype(np.float32) / 255.0

        # Cap + top fluffy pom-pom: blue cap above py(0.47) + top pom-pom connected directly to cap
        cap_zone = _rect_mask(REF_SIZE, REF_SIZE, bx0 + bw * 0.22, by0 - 5, bx1 - bw * 0.08, by0 + bh * 0.47, feather=3)
        pom_zone = ((_ellipse_mask(REF_SIZE, REF_SIZE, bx0 + bw * 0.56, by0 + bh * 0.09, bw * 0.16, bh * 0.12, feather=3) > 0.35) & (b_w > r_w + 0.04) & (lum_w > 0.42)).astype(np.float32)
        cap_raw_m = (blue_dil * cap_zone + pom_zone) * (a_w > 0.22) * (1.0 - ant_guard_w) * (1.0 - wing_guard_w)
        # Keep strictly largest connected knit cap component (zero left wing tips!)
        n_cp, cp_lbl, cp_st, _ = cv2.connectedComponentsWithStats((cap_raw_m > 0.38).astype(np.uint8) * 255)
        if n_cp > 1:
            best_cp = 1 + int(np.argmax(cp_st[1:, cv2.CC_STAT_AREA]))
            cap_m = cv2.GaussianBlur((cp_lbl == best_cp).astype(np.float32), (3, 3), 0.7)
        else:
            cap_m = np.clip(cap_raw_m, 0.0, 1.0)
        cap_hull = cv2.GaussianBlur(cv2.morphologyEx((cap_m > 0.22).astype(np.uint8), cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (37, 37))).astype(np.float32), (7, 7), 1.5)

        # Full Scarf including hanging fringed tails all the way to bottom (by1 + 5), zero cap brim!
        cap_guard_dil = cv2.dilate((cap_m > 0.18).astype(np.uint8) * 255, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 21))).astype(np.float32) / 255.0
        scarf_zone = _rect_mask(REF_SIZE, REF_SIZE, bx0 + bw * 0.24, by0 + bh * 0.53, bx0 + bw * 0.84, by1 + 8, feather=3)
        face_guard_w = np.clip((r_w - 0.62) / 0.15, 0.0, 1.0) * np.clip((r_w - b_w - 0.12) / 0.15, 0.0, 1.0)
        scarf_cand = (blue_dil * scarf_zone * (a_w > 0.25) * (1.0 - face_guard_w) * (1.0 - cap_guard_dil) * (1.0 - wing_guard_w)) > 0.35
        n_sc, sc_lbl, sc_st, _ = cv2.connectedComponentsWithStats(scarf_cand.astype(np.uint8) * 255)
        if n_sc > 1:
            best_sc = 1 + int(np.argmax(sc_st[1:, cv2.CC_STAT_AREA]))
            scarf_m = cv2.GaussianBlur((sc_lbl == best_sc).astype(np.float32), (3, 3), 0.7)
        else:
            scarf_m = scarf_cand.astype(np.float32)

        wb_arm_r_m = _ellipse_mask(REF_SIZE, REF_SIZE, bx0 + bw * 0.75, by0 + bh * 0.63, bw * 0.10, bh * 0.075, feather=5) * (lum_w < 0.52) * (a_w > 0.25) * (1.0 - scarf_m)
        cap_raw = wb_arr.copy(); cap_raw[:, :, 3] *= cap_m; cap_raw[:, :, :3] = np.where(cap_raw[:, :, 3:4] > 0.005, cap_raw[:, :, :3], 0.0)
        cap_arr = _inpaint_rgba(cap_raw, ant_guard_w * (cap_hull > 0.35).astype(np.float32), radius=9, silhouette_limit=cap_hull, fill_full_silhouette=True)
        cap_arr[:, :, 3] *= np.clip(cap_hull, 0.0, 1.0)
        scarf_arr = wb_arr.copy(); scarf_arr[:, :, 3] *= scarf_m; scarf_arr[:, :, :3] = np.where(scarf_arr[:, :, 3:4] > 0.005, scarf_arr[:, :, :3], 0.0)
        arm_r_wb = wb_arr.copy(); arm_r_wb[:, :, 3] *= wb_arm_r_m; arm_r_wb[:, :, :3] = np.where(arm_r_wb[:, :, 3:4] > 0.005, arm_r_wb[:, :, :3], 0.0)
        cap_arr = defringe_and_clean_rgba(cap_arr, remove_specks=True)
        scarf_arr = defringe_and_clean_rgba(scarf_arr, remove_specks=True)
        save_rgba_f32(cap_arr, wb_dir / "hat.png")
        save_rgba_f32(scarf_arr, wb_dir / "collar.png")
        save_rgba_f32(arm_r_wb, wb_dir / "arm_r.png")
        orientations_manifest["three_quarter_r"]["variants"]["winter_bonnet"] = {
            "full_pose_ref": "variants/winter_bonnet.png",
            "parts": {
                "hat": {"file": "variants/winter_bonnet_parts/hat.png", "pivot": orientations_manifest["three_quarter_r"]["parts"]["hat"]["pivot"]},
                "collar": {"file": "variants/winter_bonnet_parts/collar.png", "pivot": orientations_manifest["three_quarter_r"]["parts"]["collar"]["pivot"]},
                "arm_r": {"file": "variants/winter_bonnet_parts/arm_r.png", "pivot": orientations_manifest["three_quarter_r"]["parts"]["arm_r"]["pivot"]},
            },
        }

    # Add hold_lantern variant with segmented swinging lantern prop
    hl_path = POSE_DIR / "variants" / "hold_lantern.png"
    if hl_path.exists():
        hl_arr = load_rgba_f32(hl_path)
        hl_dir = POSE_DIR / "variants" / "hold_lantern_parts"
        hl_dir.mkdir(parents=True, exist_ok=True)
        ys, xs = np.where(hl_arr[:, :, 3] > 0.1)
        bx0, by0, bx1, by1 = int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
        bw, bh = bx1 - bx0, by1 - by0
        lan_m = _rect_mask(REF_SIZE, REF_SIZE, bx0 + bw * 0.70, by0 + bh * 0.55, bx1 + 10, by1 + 10, feather=7)
        lan_arr = hl_arr.copy(); lan_arr[:, :, 3] *= lan_m
        save_rgba_f32(lan_arr, hl_dir / "prop_lantern.png")
        orientations_manifest["three_quarter_r"]["variants"]["hold_lantern"] = {
            "full_pose_ref": "variants/hold_lantern.png",
            "parts": {
                "prop_lantern": {"file": "variants/hold_lantern_parts/prop_lantern.png", "pivot": [round(bx0 + bw * 0.85, 1), round(by0 + bh * 0.57, 1)]},
            },
        }

    # Register remaining action variants on three_quarter_r
    for vp in ACTION_VARIANT_SPECS:
        vname = vp["name"]
        if vname not in orientations_manifest["three_quarter_r"]["variants"]:
            orientations_manifest["three_quarter_r"]["variants"][vname] = {
                "full_pose_ref": f"variants/{vname}.png",
            }

    # Also register sleep eyelid alias across eyes_visible orientations
    manifest = {
        "version": "6.0",
        "scale_ref_px": REF_SIZE,
        "canonical_refs": [
            "assets/actors/lili_pollen.png",
            "assets/actors/lili_fly.png",
            "assets/actors/lili_lantern.png",
            "assets/pilot_ch06/lili_pollen_hd_talk.png",
            "assets/pilot_ch06/lili_fly_hd.png",
        ],
        "orientations": orientations_manifest,
        "action_poses": {
            vp["name"]: {
                "file": f"variants/{vp['name']}.png",
                "base_orientation": vp["base_orientation"],
                "description": vp["description"],
            }
            for vp in ACTION_VARIANT_SPECS
        },
        "action_coverage": ALL_ACTIONS_INDEX,
        "emotion_coverage": ALL_EMOTIONS_INDEX,
    }

    manifest_path = POSE_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[MANIFEST] Written {manifest_path} ({len(orientations_manifest)} orientations, {len(ACTION_VARIANT_SPECS)} variants)", flush=True)

    # Mandatory Self-Assertion Gate (all 10 orientations: part completeness, reassembly MAE, zero pitch-black torso)
    req_parts = ["torso", "head", "arm_l", "arm_r", "leg_l", "leg_r", "wing_up", "wing_lo", "ant_l", "ant_r", "hat", "hat_flower", "collar", "backpack", "basket"]
    gate_failures: list[str] = []
    print("[SELF-GATE] Orientation Audit Table:", flush=True)
    for oname, odata in orientations_manifest.items():
        talk_p = POSE_DIR / "orientations" / oname / "full_talk.png"
        closed_p = POSE_DIR / "orientations" / oname / "full_closed.png"
        ref_arr = load_rgba_f32(talk_p if talk_p.exists() else closed_p)
        min_px, min_pk = 10**9, ""
        for pk in req_parts:
            pa = load_rgba_f32(POSE_DIR / odata["parts"][pk]["file"])
            px_n = int((pa[:, :, 3] > 0.20).sum())
            if px_n < min_px:
                min_px, min_pk = px_n, pk
            if px_n < 200:
                gate_failures.append(f"{oname}.{pk}: only {px_n} px < 200")
            if pk == "torso":
                # Check for synthetic pitch-black (#000000) artifacts that aren't in the original dark stripes
                ref_bk = (ref_arr[:, :, 3] > 0.50) & (ref_arr[:, :, :3].sum(axis=2) < 0.025)
                black_px = int(((pa[:, :, 3] > 0.50) & (pa[:, :, :3].sum(axis=2) < 0.025) & (~ref_bk)).sum())
                if black_px > 40:
                    gate_failures.append(f"{oname}.torso: {black_px} synthetic pitch-black #000000 pixels")
        comp = Image.new("RGBA", (REF_SIZE, REF_SIZE), (0, 0, 0, 0))
        for pk in odata["z_order"]:
            if pk == "basket" and oname != "three_quarter_r":
                continue  # fallback canonical basket isn't in full_talk.png reference
            if pk == "eyelids":
                pth = odata["eyelids"].get("open")
            elif pk == "mouth_visemes":
                pth = odata["mouth_visemes"].get("talk")
            else:
                pth = odata["parts"][pk]["file"]
            if pth and (POSE_DIR / pth).exists():
                comp = Image.alpha_composite(comp, Image.open(POSE_DIR / pth).convert("RGBA"))
        c_arr = np.array(comp, dtype=np.float32) / 255.0
        a_mae = float(np.abs(c_arr[:, :, 3] - ref_arr[:, :, 3]).mean())
        fg = (ref_arr[:, :, 3] > 0.50) & (c_arr[:, :, 3] > 0.50)
        r_mae = float(np.abs(c_arr[:, :, :3][fg] - ref_arr[:, :, :3][fg]).mean()) if np.any(fg) else 1.0
        print(f"  {oname:22s} alpha_mae={a_mae:.4f} rgb_mae={r_mae:.4f} min_part={min_pk}({min_px}px)", flush=True)
        if a_mae > 0.020:
            gate_failures.append(f"{oname}: alpha_mae={a_mae:.4f} > 0.020")
        if r_mae > 0.020:
            gate_failures.append(f"{oname}: rgb_mae={r_mae:.4f} > 0.020")

    review_jpg = POSE_DIR / "pose_library_review.jpg"
    build_contact_sheet(manifest, review_jpg)
    print(f"[REVIEW SHEET] Written {review_jpg} ({review_jpg.stat().st_size / 1024:.1f} KB)", flush=True)

    if gate_failures:
        print("[SELF-GATE FAIL]", gate_failures, file=sys.stderr)
        return 1

    ckpt["completed"] = {"orientations": list(orientations_manifest.keys()), "variants": [v["name"] for v in ACTION_VARIANT_SPECS]}
    save_ckpt(ckpt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
