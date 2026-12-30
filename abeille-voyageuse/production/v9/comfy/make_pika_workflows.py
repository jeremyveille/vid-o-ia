"""
make_pika_workflows.py — Generate ComfyUI Pika H3 Flex FL2VA workflows (local, free, 6-step)
for the hero 2D animated shots of L'Abeille Voyageuse V9.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TPL_PATH = HERE / "tpl_pika_h3_fl2va.json"
OUT_DIR = HERE / "workflows"

LILI_ID = (
    "Lili, a tiny adorable round chibi cartoon honeybee mascot (NOT a human child, NO human hair, NO human ears: "
    "round yellow-and-black striped bee body, fluffy cream fur collar, original large glossy dark brown eyes, "
    "cute tiny smile, two curved black antennae, straw sun hat with a pink five-petal flower, "
    "translucent pale blue-white wings, tiny brown leather backpack, woven wicker basket)"
)

STYLE = (
    "Hand-drawn 2D Studio Ghibli theatrical cel animation film style, painterly watercolor background, "
    "soft natural sunlight, subtle warm grain, fluid 2D character acting with real weight and overlap. "
    "NO 3D, NO CGI, NO plastic look, NO text, NO subtitles, NO human hair, NO human ears."
)

SHOT_SPECS = [
    {
        "name": "poppy_land",
        "first": "poppy_land_start.png",
        "last": "poppy_land_end.png",
        "duration_s": 3,
        "width": 896,
        "height": 512,
        "seed": 9012026,
        "desc": (
            f"The shot begins exactly on Picture 1: {LILI_ID} is descending in mid-air above the giant open red poppy blossom. "
            "Her translucent wings flutter rapidly as air-brakes while she curves gracefully downward in a soft S-arc, "
            "tiny dark legs reaching down toward the crimson petal lip, straw hat and pink flower lagging gently behind her motion, "
            "woven basket swinging with inertia. At about 1.3 seconds her tiny feet touch down gently onto the red poppy petal; "
            "she crouches in a cute squash-and-stretch absorb while the giant red poppy blossom dips downward organically under her weight "
            "and sways slightly on its green stem. A delicate puff of golden pollen floats outward from her wing downwash. "
            "She settles happily inside the poppy cup holding golden pollen grains, wings folding calmly behind her back, antennae bobbing "
            "with overshoot, while a soft breeze ripples the distant poppies and the shot rests cleanly on Picture 2."
        ),
        "sound": "Soft airy wing fluttering slowing to a gentle brush, delicate papery petal rustle on landing, light meadow breeze.",
    },
    {
        "name": "poppy_react",
        "first": "poppy_react_start.png",
        "last": "poppy_react_end.png",
        "duration_s": 3,
        "width": 896,
        "height": 512,
        "seed": 9022026,
        "desc": (
            f"Intimate close-up on {LILI_ID} hovering gently against a softly blurred bokeh meadow of red poppies. "
            "The shot starts calmly on Picture 1: her wings flutter softly while her big glossy brown eyes look forward in quiet wonder. "
            "First her gaze shifts slightly upward toward something beautiful ahead, then her curved antennae perk eagerly upward, "
            "then her head tilts gently to the side with a soft chest inhale. She blinks once naturally and smoothly, "
            "and her expression warms into delighted awe and a bright smile, pink flower on her straw hat bouncing subtly, "
            "golden pollen motes drifting slowly through the soft sunlight, ending gracefully on Picture 2."
        ),
        "sound": "Whisper-soft wing murmur, light breeze, gentle warm meadow ambience.",
    },
    {
        "name": "poppy_forage",
        "first": "poppy_forage_start.png",
        "last": "poppy_forage_end.png",
        "duration_s": 3,
        "width": 896,
        "height": 512,
        "seed": 9032026,
        "desc": (
            f"Close-up inside the giant open red poppy blossom where {LILI_ID} is perched. "
            "Beginning on Picture 1, she leans forward gently toward the golden flower stamens, "
            "delicately gathering sparkling golden pollen with her tiny paw in three gentle rhythmic scoops "
            "and placing it into her woven wicker basket, which gradually fills to the brim with glowing pollen. "
            "The crimson poppy petals flex and sway gently under her weight as she shifts balance playfully. "
            "Her straw hat flower and antennae bob naturally, golden pollen dust floats in the sunlit air, "
            "and she finishes beaming with joy holding her brimming basket, resting smoothly on Picture 2."
        ),
        "sound": "Delicate papery petal rustles, soft magical pollen sprinkle, gentle summer breeze.",
    },
    {
        "name": "poppy_takeoff",
        "first": "poppy_takeoff_start.png",
        "last": "poppy_takeoff_end.png",
        "duration_s": 3,
        "width": 896,
        "height": 512,
        "seed": 9042026,
        "desc": (
            f"Wide sunlit rainbow poppy valley matching Picture 1 and Picture 2. "
            f"At the start on Picture 1, {LILI_ID} crouches low on the giant red poppy cup in anticipation, "
            "body slightly compressed, antennae leaning forward toward the bright sky. "
            "At about 0.5 seconds her translucent wings burst open in a strong energetic wing-clap launch, "
            "lifting her upward while the red poppy blossom rebounds elastically upward and releases a tiny puff of golden pollen and a loose red petal! "
            "She climbs dynamically across the rainbow sky in a graceful curved S-arc, banking slightly into the turn, "
            "backpack and woven basket swinging smoothly beneath her as she transitions into a joyous soaring glide, "
            "while rolling wind waves sweep through the distant poppies, ending gracefully on Picture 2."
        ),
        "sound": "Soft energetic wing clap takeoff, poppy petal spring rustle, airy climbing breeze across the valley.",
    },
    {
        "name": "poppy_fly",
        "first": "poppy_fly_start.png",
        "last": "poppy_fly_end.png",
        "duration_s": 3,
        "width": 896,
        "height": 512,
        "seed": 9052026,
        "desc": (
            f"Sweeping wide meadow shot of rolling hills blanketed in red poppies. Starting on Picture 1, {LILI_ID} flies joyfully "
            "from left to right in a fluid curved S-arc over the swaying red poppies, her translucent wings alternating between "
            "brisk flapping and a brief graceful soaring glide. She swoops past gentle wind waves moving across the sea of red flowers, "
            "slowing near the right side as she banks smoothly toward a large poppy bloom, flaring her wings softly to brake. "
            "Distant clouds drift gently, tiny petals float in the sunlit breeze, camera pans smoothly rightward following her motion, "
            "settling cleanly on Picture 2."
        ),
        "sound": "Gentle buzzing wings sweeping left to right, soft wind over a vast poppy field.",
    },
    {
        "name": "tired_approach",
        "first": "tired_approach_start.png",
        "last": "tired_approach_end.png",
        "duration_s": 3,
        "width": 896,
        "height": 512,
        "seed": 9062026,
        "desc": (
            f"Poetic riverside watercolor scene matching Picture 1 and Picture 2. On the left, a drooping pink bell flower bends sadly "
            "above lush green grass by a shimmering blue stream. Starting on Picture 1, {LILI_ID} glides gently from the right over the rippling river, "
            "her wings slowing from a soft glide into a calm tender hover as she arcs closer to the drooping pink flower. "
            "Tall green reeds sway softly in the breeze on the left, sunlit ripples shimmer across the blue water, "
            "and as she settles near the blossom her head tilts compassionately, her curved antennae droop slightly with empathy, "
            "and she blinks warmly while gazing gently at the tired flower, resting smoothly on Picture 2."
        ),
        "sound": "Gentle babbling brook, soft rustling reeds, slow tender wing flutter coming to a quiet hover.",
    },
    {
        "name": "tired_awaken",
        "first": "tired_awaken_start.png",
        "last": "tired_awaken_end.png",
        "duration_s": 3,
        "width": 896,
        "height": 512,
        "seed": 9072026,
        "desc": (
            f"Poetic riverside watercolor scene matching Picture 1 and Picture 2. Starting on Picture 1, {LILI_ID} hovers tenderly "
            "next to the drooping tired pink flower on the left, tilting her woven wicker basket slightly forward to pour a graceful "
            "arcing shower of sparkling golden pollen onto the wilted petals. As the glowing golden dust touches the flower, "
            "the pink blossom begins to glow warmly, its slender green stem lifts gracefully upward with living strength, "
            "and its pink petals unfurl wide and radiant toward the sunlit blue sky! Meanwhile Lili drifts happily back a touch, "
            "looking up warmly at the newly awakened flower with pride and joy, antennae perking up, ripples sparkling on the stream below, "
            "reeds swaying softly, finishing peacefully on Picture 2."
        ),
        "sound": "Gentle babbling stream, delicate magical pollen sparkle chimes, soft petal unfurling rustle, warm breeze.",
    },
]


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    base = json.loads(TPL_PATH.read_text(encoding="utf-8"))

    for spec in SHOT_SPECS:
        wf = copy.deepcopy(base)
        dur = spec["duration_s"]
        prompt = (
            f"How the reference pictures align with the target video — Picture 1 (from Shot 1) aligns with the 0.00-second mark of the target video; "
            f"Picture 2 (from Shot 1) aligns with the {dur:.2f}-second mark of the target video.\n\n"
            f"integrated_multimodal_description: [Shot 1] {STYLE} {spec['desc']}\n\n"
            f"overall_soundscape: {spec['sound']}\n\n"
            f"non_diegetic_music: None."
        )
        for node in wf["nodes"]:
            nid = node["id"]
            if nid == 148:
                node["widgets_values"][0] = spec["first"]
            elif nid == 147:
                node["widgets_values"][0] = spec["last"]
            elif nid == 92:
                node["widgets_values"][0] = f"video/v9_{spec['name']}"
            elif nid == 140:
                node["widgets_values"][0] = prompt
                node["widgets_values"][1] = spec["width"]
                node["widgets_values"][2] = spec["height"]
                node["widgets_values"][3] = dur
                node["widgets_values"][4] = spec["seed"]
        out_path = OUT_DIR / f"wf_{spec['name']}.json"
        out_path.write_text(json.dumps(wf, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Wrote {out_path.name}")


if __name__ == "__main__":
    main()
