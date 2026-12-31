"""
make_minimax_workflows.py — Generate clean non-turbo (20-step) MiniMax H3 I2V
API-format ComfyUI workflows (672x384, 56f = 2.33s @ 24fps + native stereo audio)
validated on AMD Radeon RX 6700 XT (12 GB VRAM / 47.77 GB RAM) for L'Abeille Voyageuse V9.
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT_DIR = HERE / "workflows"

LILI_ID = (
    "Lili, a cute tiny round chibi cartoon honeybee mascot (NOT a human child, NO human hair, NO human ears: "
    "round yellow-and-black striped bee body, fluffy cream fur collar, original large glossy dark brown eyes, "
    "tiny smiling mouth, two curved black antennae, straw sun hat with a pink five-petal flower, "
    "translucent pale blue-white wings, tiny brown leather backpack, woven wicker basket)"
)

STYLE = (
    "Hand-drawn 2D Studio Ghibli theatrical cel animation film style, painterly watercolor background, "
    "soft golden natural sunlight, fluid 2D character acting with real weight, inertia, squash and stretch, "
    "and delicate secondary motion. Keep Lili's exact round cartoon honeybee design, straw hat, pink flower, "
    "and glossy dark brown eyes identical from start to finish. NO 3D, NO CGI, NO text, NO subtitles, "
    "NO human hair, NO human ears."
)

SHOTS = [
    {
        "name": "minimax_poppy_fly",
        "image": "poppy_fly_start.png",
        "seed": 9201,
        "width": 672,
        "height": 384,
        "length": 56,
        "prompt": (
            f"{STYLE} Wide sunlit meadow of rolling green hills blanketed in red poppies. {LILI_ID} flies joyfully "
            "from left to right in a smooth curved S-arc over the swaying crimson poppies. Her translucent wings "
            "alternate between brisk flapping and a brief graceful soaring glide, banking gently into the turn "
            "with her tiny backpack and woven basket swinging naturally. Soft rolling wind waves ripple across the "
            "field of red poppies while the camera tracks smoothly rightward following her flight. "
            "Audio: soft buzzing wings sweeping left to right, gentle summer meadow breeze."
        ),
    },
    {
        "name": "minimax_poppy_react",
        "image": "poppy_react_start.png",
        "seed": 9202,
        "width": 672,
        "height": 384,
        "length": 56,
        "prompt": (
            f"{STYLE} Intimate close-up shot against a softly blurred bokeh meadow of red poppies. {LILI_ID} hovers "
            "gently in warm golden sunlight, her translucent wings fluttering softly. First her big glossy brown eyes "
            "look slightly upward in quiet wonder, then her two curved black antennae perk eagerly forward, her head "
            "tilts warmly with a gentle inhale, she blinks once naturally, and her expression blossoms into delighted "
            "awe and a bright tender smile. Tiny golden pollen motes drift slowly in the sunlight, subtle slow camera push-in. "
            "Audio: whisper-soft wing murmur, light breeze, delicate warm meadow ambience."
        ),
    },
    {
        "name": "minimax_poppy_forage",
        "image": "poppy_forage_start.png",
        "seed": 9203,
        "width": 672,
        "height": 384,
        "length": 56,
        "prompt": (
            f"{STYLE} Close-up inside the giant open red poppy blossom. {LILI_ID} is perched inside the crimson petals, "
            "leaning forward eagerly toward the dark and golden stamens. She scoops sparkling golden pollen gently "
            "with her tiny paw into her woven wicker basket in rhythmic playful motions, shifting her weight so the "
            "red poppy petals flex and sway softly beneath her. Her straw hat flower and antennae bob naturally, "
            "golden pollen motes sparkle in the warm sun, and she beams happily. "
            "Audio: delicate papery petal rustles, soft shimmering pollen sprinkle, gentle summer breeze."
        ),
    },
    {
        "name": "minimax_poppy_takeoff",
        "image": "poppy_takeoff_start.png",
        "seed": 9204,
        "width": 672,
        "height": 384,
        "length": 56,
        "prompt": (
            f"{STYLE} Wide sunlit rainbow poppy valley. {LILI_ID} crouches low in anticipation on the giant open red "
            "poppy cup, antennae leaning forward. Then her translucent wings burst open in an energetic wing-clap takeoff, "
            "lifting her smoothly upward across the rainbow sky in a graceful curved S-arc! The giant red poppy rebounds "
            "elastically upward beneath her, releasing a delicate puff of golden pollen and a loose red petal. "
            "Rolling wind waves sweep gently through the distant poppies as she soars upward. "
            "Audio: soft energetic wing-clap launch, elastic poppy petal rustle, airy valley breeze."
        ),
    },
    {
        "name": "minimax_tired_approach",
        "image": "tired_approach_start.png",
        "seed": 9205,
        "width": 672,
        "height": 384,
        "length": 56,
        "prompt": (
            f"{STYLE} Poetic riverside watercolor scene with a drooping tired pink bell flower on the left beside "
            f"lush tall green reeds above a shimmering blue stream. {LILI_ID} glides gently from right to left across "
            "the sparkling water, her translucent wings slowing from a soft glide into a calm tender fluttering hover "
            "as she arcs down closer to the drooping pink flower. Her head tilts compassionately, her antennae dip "
            "softly with empathy, reeds sway gently in the breeze, and sunlight ripples across the flowing stream. "
            "Audio: gentle babbling brook, soft rustling reeds, slow tender wing flutter coming to a quiet hover."
        ),
    },
    {
        "name": "minimax_tired_listen",
        "image": "tired_approach_end.png",
        "seed": 9206,
        "width": 672,
        "height": 384,
        "length": 56,
        "prompt": (
            f"{STYLE} Tender riverside watercolor two-shot. {LILI_ID} hovers quietly facing the drooping pink bell "
            "flower on the left beside tall green reeds and a sparkling blue stream. Her wings flutter very gently as "
            "she listens closely with deep empathy: her head tilts softly, she blinks slowly and warmly, her curved "
            "antennae droop gently then lift slightly as she nods reassuringly with a kind comforting smile while "
            "holding her woven basket filled with golden pollen. Gentle breeze sways the reeds and shimmering water. "
            "Audio: peaceful babbling river, whisper-soft breeze in the reeds, calm delicate wing murmur."
        ),
    },
    {
        "name": "minimax_tired_awaken",
        "image": "tired_awaken_start.png",
        "seed": 9207,
        "width": 672,
        "height": 384,
        "length": 56,
        "prompt": (
            f"{STYLE} Magical poetic riverside watercolor scene. {LILI_ID} hovers tenderly next to the drooping tired "
            "pink flower on the left, tilting her woven wicker basket slightly forward to pour a graceful arcing shower "
            "of sparkling golden pollen onto the wilted pink petals. As the warm glowing dust touches the blossom, "
            "the flower radiates soft golden warmth, its slender green stem lifts gracefully upward with living strength, "
            "and its pink petals unfurl wide and vibrant toward the sunlit blue sky! Lili drifts back a touch looking up "
            "with pride and joy while ripples sparkle across the stream below. "
            "Audio: gentle babbling brook, delicate magical pollen chimes, soft unfurling petal rustle, warm breeze."
        ),
    },
]


def build_workflow(spec: dict) -> dict:
    return {
        "1": {
            "class_type": "LoadImage",
            "inputs": {"image": spec["image"]},
            "_meta": {"title": "Load First Frame"},
        },
        "2": {
            "class_type": "UNETLoader",
            "inputs": {
                "unet_name": "minimax_h3_fl2va_pruned_int8_convrot.safetensors",
                "weight_dtype": "default",
            },
            "_meta": {"title": "Load MiniMax H3 UNET"},
        },
        "3": {
            "class_type": "CLIPLoader",
            "inputs": {
                "clip_name": "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
                "type": "minimax",
                "device": "default",
            },
            "_meta": {"title": "Load Qwen3-VL Text Encoder"},
        },
        "4": {
            "class_type": "VAELoader",
            "inputs": {"vae_name": "minimax_h3_video_vae_int8_convrot.safetensors"},
            "_meta": {"title": "Load Video VAE"},
        },
        "5": {
            "class_type": "VAELoader",
            "inputs": {"vae_name": "minimax_h3_audio_vae_fp32.safetensors"},
            "_meta": {"title": "Load Audio VAE"},
        },
        "6": {
            "class_type": "MiniMaxH3ImageToVideo",
            "inputs": {
                "clip": ["3", 0],
                "vae": ["4", 0],
                "first_frame": ["1", 0],
                "prompt": spec["prompt"],
                "width": spec["width"],
                "height": spec["height"],
                "length": spec["length"],
            },
            "_meta": {"title": "MiniMax H3 I2V"},
        },
        "7": {
            "class_type": "BasicGuider",
            "inputs": {"model": ["2", 0], "conditioning": ["6", 0]},
            "_meta": {"title": "Basic Guider"},
        },
        "8": {
            "class_type": "KSamplerSelect",
            "inputs": {"sampler_name": "res_multistep"},
            "_meta": {"title": "Sampler Select"},
        },
        "9": {
            "class_type": "BasicScheduler",
            "inputs": {
                "model": ["2", 0],
                "scheduler": "simple",
                "steps": 20,
                "denoise": 1.0,
            },
            "_meta": {"title": "Scheduler (20 steps non-turbo)"},
        },
        "10": {
            "class_type": "RandomNoise",
            "inputs": {"noise_seed": spec["seed"]},
            "_meta": {"title": "Random Noise"},
        },
        "11": {
            "class_type": "SamplerCustomAdvanced",
            "inputs": {
                "noise": ["10", 0],
                "guider": ["7", 0],
                "sampler": ["8", 0],
                "sigmas": ["9", 0],
                "latent_image": ["6", 1],
            },
            "_meta": {"title": "Sample 20 Steps"},
        },
        "12": {
            "class_type": "VAEDecode",
            "inputs": {"samples": ["11", 0], "vae": ["4", 0]},
            "_meta": {"title": "Decode Video"},
        },
        "13": {
            "class_type": "VAEDecodeAudio",
            "inputs": {"samples": ["11", 0], "vae": ["5", 0]},
            "_meta": {"title": "Decode Audio"},
        },
        "14": {
            "class_type": "CreateVideo",
            "inputs": {
                "images": ["12", 0],
                "audio": ["13", 0],
                "fps": 24,
            },
            "_meta": {"title": "Create Video (24fps)"},
        },
        "15": {
            "class_type": "SaveVideo",
            "inputs": {
                "video": ["14", 0],
                "filename_prefix": f"video/v9_{spec['name']}",
                "format": "auto",
                "format.codec": "auto",
            },
            "_meta": {"title": "Save Video"},
        },
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for spec in SHOTS:
        wf = build_workflow(spec)
        out_p = OUT_DIR / f"wf_{spec['name']}.json"
        out_p.write_text(json.dumps(wf, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Wrote {out_p.name}")


if __name__ == "__main__":
    main()
