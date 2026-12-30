"""
make_ltx2_workflows.py — Generate fast, AMD RX 6700 XT-proven LTX-2 19B Distilled FP8
I2V workflows (768x448, 73f = 2.92s @ 25fps, 8 steps, VAEDecodeTiled, 100% local & free)
for all hero shots of both V9 pilots of L'Abeille Voyageuse.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
BASE_WF = REPO / "abeille-voyageuse" / "workflows" / "ltx2_1stage_i2v.json"
OUT_DIR = HERE / "workflows"

LILI_ID = (
    "Lili, a tiny adorable round chibi cartoon honeybee mascot (NOT a human child, NO human hair, NO human ears: "
    "round yellow and black striped bee body, fluffy cream fur collar, original large glossy dark brown eyes, "
    "tiny smiling mouth, two curved black antennae, straw sun hat with a pink five-petal flower, "
    "translucent pale blue-white wings, tiny brown leather backpack, woven wicker basket)"
)

STYLE = (
    "Hand-drawn 2D Studio Ghibli theatrical cel animation film style, painterly watercolor background, "
    "soft golden sunlight, fluid 2D character acting with real weight, inertia, squash and stretch, and secondary motion. "
    "Keep Lili's exact round cartoon honeybee design and glossy dark brown eyes consistent. "
    "NO 3D, NO CGI, NO text, NO subtitles, NO human hair, NO human ears."
)

NEG_PROMPT = (
    "3D, CGI, human child, human girl, human hair, human ears, distorted eyes, extra limbs, morphing face, "
    "text, subtitles, watermark, blurry, flickering"
)

SHOTS = [
    {
        "name": "ltx2_poppy_fly",
        "image": "poppy_fly_start.png",
        "seed": 9101,
        "frames": 73,
        "prompt": (
            f"{STYLE} Wide sunlit meadow of rolling hills covered in red poppies. {LILI_ID} flies joyfully "
            "from left to right in a smooth curved S-arc over the swaying red poppies. Her translucent wings flap briskly, "
            "then briefly spread wide into a graceful soaring glide, banking gently into the turn with her backpack and basket "
            "swinging naturally. Rolling wind waves sweep across the crimson flowers while the camera pans smoothly rightward "
            "following her flight."
        ),
    },
    {
        "name": "ltx2_poppy_react",
        "image": "poppy_react_start.png",
        "seed": 9102,
        "frames": 73,
        "prompt": (
            f"{STYLE} Close-up emotional shot against a softly blurred bokeh meadow of red poppies. {LILI_ID} hovers gently "
            "in golden sunlight, her translucent wings fluttering calmly. First her big glossy brown eyes look slightly upward "
            "in wonder, then her two curved black antennae perk eagerly forward, her head tilts warmly with a soft inhale, "
            "she blinks once naturally, and her cute face breaks into a radiant delighted smile of amazement. "
            "Tiny golden pollen motes drift softly through the air, subtle slow camera push-in."
        ),
    },
    {
        "name": "ltx2_poppy_forage",
        "image": "poppy_forage_start.png",
        "seed": 9103,
        "frames": 73,
        "prompt": (
            f"{STYLE} Close-up inside the giant open red poppy blossom. {LILI_ID} is perched inside the crimson petals, "
            "leaning forward eagerly toward the golden flower stamens. She scoops sparkling golden pollen playfully with her tiny paw "
            "into her woven wicker basket, shifting her weight so the giant red poppy gently dips and sways under her. "
            "Her straw hat flower and antennae bob naturally, golden pollen dust sparkles in the warm sunlight, and she smiles warmly."
        ),
    },
    {
        "name": "ltx2_poppy_takeoff",
        "image": "poppy_takeoff_start.png",
        "seed": 9104,
        "frames": 73,
        "prompt": (
            f"{STYLE} Wide sunlit rainbow poppy valley. {LILI_ID} crouches low in anticipation on the giant open red poppy cup. "
            "Suddenly her translucent wings burst open in an energetic wing-clap takeoff! As she launches upward and flies diagonally "
            "across the rainbow sky in a graceful curved arc, the giant red poppy rebounds elastically upward releasing a delicate puff "
            "of golden pollen and tiny red petals. Wind ripples across the meadow hills as the camera holds steady on the soaring ascent."
        ),
    },
    {
        "name": "ltx2_tired_approach",
        "image": "tired_approach_start.png",
        "seed": 9105,
        "frames": 73,
        "prompt": (
            f"{STYLE} Poetic riverside watercolor scene with a drooping tired pink bell flower on the left above a shimmering blue stream. "
            f"{LILI_ID} flies softly from right to left across the sparkling river, her translucent wings slowing from a graceful glide "
            "into a gentle fluttering hover as she curves down close to the drooping pink flower. Her head tilts compassionately, "
            "her antennae dip softly with concern, and she gazes tenderly at the tired blossom. Tall green reeds sway softly in the breeze "
            "and sunlight shimmers across the flowing water."
        ),
    },
    {
        "name": "ltx2_tired_listen",
        "image": "tired_approach_end.png",
        "seed": 9106,
        "frames": 73,
        "prompt": (
            f"{STYLE} Tender riverside watercolor two-shot. {LILI_ID} hovers quietly facing the drooping pink bell flower on the left "
            "beside lush tall green reeds and a sparkling blue stream. Her wings flutter very gently as she listens closely with deep empathy: "
            "her head tilts softly, she blinks slowly and warmly, her curved antennae droop gently then lift slightly as she nods reassuringly "
            "with a kind encouraging smile while gently holding her woven basket of golden pollen. Soft breeze sways the reeds and flower."
        ),
    },
    {
        "name": "ltx2_tired_awaken",
        "image": "tired_awaken_start.png",
        "seed": 9107,
        "frames": 73,
        "prompt": (
            f"{STYLE} Magical poetic riverside watercolor scene. {LILI_ID} hovers tenderly beside the drooping tired pink flower on the left, "
            "tilting her woven wicker basket gently forward to pour a graceful arcing shower of sparkling golden pollen onto the wilted pink petals. "
            "As the warm golden sparkles touch the blossom, the flower glows softly with renewed life, its slender green stem lifts gracefully upward "
            "with organic strength, and its pink petals unfurl open toward the sunlit blue sky! Lili drifts back slightly with a delighted proud smile "
            "looking up at the healthy blooming flower, while sunlit ripples sparkle across the river."
        ),
    },
]


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    base = json.loads(BASE_WF.read_text(encoding="utf-8"))
    for spec in SHOTS:
        wf = copy.deepcopy(base)
        wf["1"]["inputs"]["image"] = spec["image"]
        wf["6"]["inputs"]["text"] = spec["prompt"]
        wf["9"]["inputs"]["length"] = spec["frames"]
        wf["15"]["inputs"]["noise_seed"] = spec["seed"]
        wf["22"]["inputs"]["filename_prefix"] = f"video/v9_{spec['name']}"
        out_p = OUT_DIR / f"wf_{spec['name']}.json"
        out_p.write_text(json.dumps(wf, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Wrote {out_p.name}")


if __name__ == "__main__":
    main()
