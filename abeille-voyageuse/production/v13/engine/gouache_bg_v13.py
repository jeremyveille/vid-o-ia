#!/usr/bin/env python3
"""
gouache_bg_v13.py — Traditional Japanese 2D Gouache & Watercolor Multiplane Background Engine (V13).

Generates fresh empty scenic master plates via ComfyUI (Qwen-Image 2.1 using comfy_budget.py),
applies subtle cold-press watercolor paper grain without digital oversaturation,
and separates each scene/shot plate into 4 aligned 1920x1080 multiplane layers:
  - sky.png  (atmosphere / sky extended behind horizon)
  - far.png  (distant hills & atmospheric haze)
  - mid.png  (midground painted landscape)
  - fg.png   (clean-alpha foreground framing flora for parallax)
"""

from __future__ import annotations

import argparse
import gc
import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image

V13_DIR = Path(__file__).resolve().parents[1]
if str(V13_DIR) not in sys.path:
    sys.path.insert(0, str(V13_DIR))

from engine.comfy_budget import (
    build_qwen21_full_workflow,
    build_qwen21_turbo_workflow,
    download_first_image,
    free_comfy_memory,
    run_prompt_serialized,
    sha256_json,
)

SCENES_DIR = V13_DIR / "scenes"
WIDTH = 1920
HEIGHT = 1080
GEN_W = 1024
GEN_H = 576

BASE_STYLE = (
    "Traditional Japanese 2D cel animation background painting, hand-painted gouache and soft watercolor "
    "on cold-press textured paper, atmospheric depth, gentle natural lighting, harmonious muted natural colors, "
    "expressive painterly brushwork, completely empty landscape"
)

NEGATIVE_EMPTY_BG = (
    "bee, honeybee, insect, butterfly, ladybug, bird, rabbit, squirrel, chick, person, girl, boy, human, "
    "character, creature, face on flower, eyes, mouth, smiling flower, 3D render, CGI, plastic, glossy, "
    "neon, oversaturated, digital airbrush, photo, realistic photograph, text, watermark, signature, border, frame"
)

# Empty landscape master plate specs per scene (plus optional secondary shot-angle plates)
SCENE_BG_SPECS: Dict[str, List[Dict[str, Any]]] = {
    "S05": [
        {
            "plate_id": "S05_crest",
            "mode": "full",
            "seed": 13501,
            "horizon_y": 0.36,
            "fg_palette": [(48, 92, 54), (66, 114, 64), (186, 56, 46)],
            "prompt": (
                f"{BASE_STYLE}, wide sunlit spring meadow crest overlooking a vast sea of red poppies "
                "stretching toward soft blue-green rolling hills under a clear azure sky with wispy white clouds, "
                "warm noon sunlight filtering through translucent red petals, NO insects, NO bees, NO faces on flowers"
            ),
        },
        {
            "plate_id": "S05_stems",
            "mode": "full",
            "seed": 13503,
            "horizon_y": 0.0,
            "fg_palette": [(42, 82, 46), (58, 102, 56), (178, 52, 44)],
            "prompt": (
                f"{BASE_STYLE}, macro bee-eye low-angle view looking upward from ground level through tall "
                "fuzzy green poppy stems and wild meadow grasses toward glowing red poppy petals overhead against "
                "a bright pale blue sky, soft dappled sunlight, empty botanical forest, NO insects, NO characters"
            ),
        },
    ],
    "S06": [
        {
            "plate_id": "S06_meadow",
            "mode": "full",
            "seed": 13601,
            "horizon_y": 0.34,
            "fg_palette": [(46, 88, 52), (68, 112, 62), (184, 58, 48)],
            "prompt": (
                f"{BASE_STYLE}, intimate bee-height meadow clearing among blooming wild grass and soft distant "
                "red poppies bathed in warm afternoon golden light, gentle out-of-focus meadow hills and warm blue sky "
                "in upper background, uncluttered open center stage, NO characters, NO bees, NO faces on flowers"
            ),
        },
    ],
    "S13": [
        {
            "plate_id": "S13_brook",
            "mode": "full",
            "seed": 13131,
            "horizon_y": 0.32,
            "fg_palette": [(44, 84, 50), (66, 106, 62), (110, 140, 152)],
            "prompt": (
                f"{BASE_STYLE}, peaceful grassy bank beside a clear shallow meadow brook with smooth mossy stones, "
                "soft afternoon light dappling the gentle water and distant green willow hills, uncluttered soft earth "
                "bank in center foreground, NO flowers with faces, NO characters, NO bees, NO insects"
            ),
        },
    ],
    "S19": [
        {
            "plate_id": "S19_night",
            "mode": "full",
            "seed": 13191,
            "horizon_y": 0.40,
            "fg_palette": [(24, 34, 62), (34, 48, 82), (46, 62, 92)],
            "prompt": (
                f"{BASE_STYLE}, serene starry night over a wildflower meadow and winding calm river, deep indigo "
                "velvet night sky with delicate painted stars and a pearlescent full moon reflecting softly on the water, "
                "gentle dark blue-green meadow hills, NO lanterns, NO characters, NO bees, NO fireflies"
            ),
        },
        {
            "plate_id": "S19_dream_sunflowers",
            "mode": "turbo",
            "seed": 13193,
            "horizon_y": 0.38,
            "fg_palette": [(64, 96, 52), (218, 174, 68), (222, 168, 178)],
            "prompt": (
                f"{BASE_STYLE}, dreamy soft watercolor wash landscape combining sunlit golden sunflower hills, "
                "delicate pale lily-of-the-valley bells, and drifting pink cherry blossom petals in warm morning mist, "
                "gentle impressionistic wet-on-wet watercolor edges, completely empty scenery, NO characters, NO insects"
            ),
        },
    ],
    # Full S01..S23 registry for Phase 4B rollout
    "S01": [{"plate_id": "S01_hives", "mode": "full", "seed": 13011, "horizon_y": 0.35, "fg_palette": [(54, 86, 48), (118, 96, 152)], "prompt": f"{BASE_STYLE}, golden sunrise over lavender hills with rustic wooden beehives in a peaceful wildflower meadow, soft morning mist, NO bees, NO characters"}],
    "S02": [{"plate_id": "S02_interior", "mode": "full", "seed": 13021, "horizon_y": 0.0, "fg_palette": [(126, 86, 52), (96, 64, 38)], "prompt": f"{BASE_STYLE}, cozy warm wooden interior inside a hollow beehive cottage with a small round window letting in golden morning sunbeams over wild meadow outside, wooden table, NO characters, NO bees"}],
    "S03": [{"plate_id": "S03_hills", "mode": "full", "seed": 13031, "horizon_y": 0.36, "fg_palette": [(64, 108, 58), (186, 148, 72)], "prompt": f"{BASE_STYLE}, panoramic golden hills and sparkling winding river in morning sunlight under soft blue sky with puffy clouds, NO characters, NO birds, NO bees"}],
    "S04": [{"plate_id": "S04_fountain", "mode": "full", "seed": 13041, "horizon_y": 0.32, "fg_palette": [(58, 96, 54), (118, 124, 118)], "prompt": f"{BASE_STYLE}, lush sunlit botanical garden with an ancient mossy carved stone fountain and clear sparkling water basin, climbing greenery, NO characters, NO insects"}],
    "S07": [{"plate_id": "S07_tulips", "mode": "full", "seed": 13071, "horizon_y": 0.34, "fg_palette": [(52, 98, 56), (210, 122, 142)], "prompt": f"{BASE_STYLE}, bright spring garden bed with soft distant sunlit meadow and blurred pastel garden hedges, uncluttered foreground lawn, NO characters, NO faces on flowers"}],
    "S08": [{"plate_id": "S08_daisies", "mode": "full", "seed": 13081, "horizon_y": 0.35, "fg_palette": [(62, 104, 58), (234, 228, 212)], "prompt": f"{BASE_STYLE}, gentle clover and grass sunlit meadow clearing with warm morning haze and soft distant trees, uncluttered foreground, NO characters, NO bees"}],
    "S09": [{"plate_id": "S09_roses", "mode": "full", "seed": 13091, "horizon_y": 0.30, "fg_palette": [(54, 92, 52), (196, 98, 120)], "prompt": f"{BASE_STYLE}, romantic sunlit rose arbor garden with mossy stone path and climbing green rosebush foliage, warm soft daylight, NO characters, NO bees"}],
    "S10": [{"plate_id": "S10_sunflower", "mode": "full", "seed": 13101, "horizon_y": 0.38, "fg_palette": [(64, 102, 56), (218, 168, 56)], "prompt": f"{BASE_STYLE}, warm golden afternoon hillside meadow with soft distant orchard trees and warm cream sky, uncluttered open grass patch, NO characters, NO faces"}],
    "S11": [{"plate_id": "S11_waterfall", "mode": "full", "seed": 13111, "horizon_y": 0.0, "fg_palette": [(48, 86, 56), (138, 178, 198)], "prompt": f"{BASE_STYLE}, tall sparkling forest waterfall cascading over mossy rocks into misty turquoise pool with sunlit fern cliffs, NO characters, NO bees"}],
    "S12": [{"plate_id": "S12_picnic", "mode": "full", "seed": 13121, "horizon_y": 0.34, "fg_palette": [(58, 100, 56), (196, 74, 68)], "prompt": f"{BASE_STYLE}, cozy sunlit forest glade clearing with soft dappled oak shade and warm meadow grass, uncluttered flat grass area in center, NO characters, NO animals"}],
    "S14": [{"plate_id": "S14_meadow", "mode": "full", "seed": 13141, "horizon_y": 0.35, "fg_palette": [(62, 104, 58), (228, 214, 140)], "prompt": f"{BASE_STYLE}, broad sunny meadow slope beside a gentle brook under warm afternoon sky, lush open meadow grass, NO characters, NO faces"}],
    "S15": [{"plate_id": "S15_butterflies", "mode": "full", "seed": 13151, "horizon_y": 0.36, "fg_palette": [(56, 98, 58), (156, 128, 188)], "prompt": f"{BASE_STYLE}, quiet woodland edge opening into a sunlit valley of soft pastel wildflowers and lavender haze, NO insects, NO butterflies, NO bees"}],
    "S16": [{"plate_id": "S16_rainbow", "mode": "full", "seed": 13161, "horizon_y": 0.38, "fg_palette": [(64, 96, 52), (186, 62, 52)], "prompt": f"{BASE_STYLE}, golden late afternoon meadow of red poppies after light rain with a soft pastel rainbow arcing through warm mist, NO characters, NO bees"}],
    "S17": [{"plate_id": "S17_sunset", "mode": "full", "seed": 13171, "horizon_y": 0.42, "fg_palette": [(96, 68, 58), (218, 134, 86)], "prompt": f"{BASE_STYLE}, serene sunset over gentle valley hills, glowing amber and coral sky with soft evening clouds and warm silhouette meadow, NO characters, NO bees"}],
    "S18": [{"plate_id": "S18_twilight", "mode": "full", "seed": 13181, "horizon_y": 0.40, "fg_palette": [(46, 54, 78), (128, 86, 108)], "prompt": f"{BASE_STYLE}, quiet dusk twilight settling over soft meadow grass, muted violet-rose horizon fading into peaceful evening blue, NO characters, NO bees"}],
    "S20": [
        {"plate_id": "S20_spring", "mode": "turbo", "seed": 13201, "horizon_y": 0.36, "fg_palette": [(196, 134, 152), (72, 108, 62)], "prompt": f"{BASE_STYLE}, blooming spring cherry blossom garden path with soft pink sakura petals and sunlit green grass under clear blue sky, NO characters, NO bees"},
        {"plate_id": "S20_summer", "mode": "turbo", "seed": 13202, "horizon_y": 0.38, "fg_palette": [(78, 148, 182), (218, 196, 148)], "prompt": f"{BASE_STYLE}, bright sunlit summer seaside meadow overlooking calm turquoise ocean and sandy cove under warm blue sky, NO characters, NO bees"},
        {"plate_id": "S20_autumn", "mode": "turbo", "seed": 13203, "horizon_y": 0.34, "fg_palette": [(176, 94, 48), (128, 72, 42)], "prompt": f"{BASE_STYLE}, warm autumn forest clearing with russet maple trees, mossy log, red spotted mushrooms and fallen amber leaves, NO characters, NO animals"},
        {"plate_id": "S20_winter", "mode": "turbo", "seed": 13204, "horizon_y": 0.38, "fg_palette": [(164, 188, 212), (222, 232, 244)], "prompt": f"{BASE_STYLE}, serene snowy winter meadow hillside with snow-dusted pine trees and soft pale blue-gray winter sky, uncluttered snowy clearing in center, NO snowman, NO characters, NO bees"},
        {"plate_id": "S20_dusk", "mode": "turbo", "seed": 13205, "horizon_y": 0.36, "fg_palette": [(96, 62, 54), (192, 68, 52)], "prompt": f"{BASE_STYLE}, golden dusk twilight over a peaceful red poppy field bathed in warm sunset glow, NO characters, NO bees"},
    ],
    "S21": [{"plate_id": "S21_home_hives", "mode": "full", "seed": 13211, "horizon_y": 0.36, "fg_palette": [(68, 92, 54), (168, 124, 78)], "prompt": f"{BASE_STYLE}, warm golden evening return over lavender meadow and cozy wooden beehives glowing softly in sunset light, NO bees, NO characters"}],
    "S22": [{"plate_id": "S22_finale_sky", "mode": "full", "seed": 13221, "horizon_y": 0.44, "fg_palette": [(78, 84, 58), (222, 164, 92)], "prompt": f"{BASE_STYLE}, expansive golden sunset sky above peaceful flowering hills with warm apricot and rose clouds, wide open sky, NO characters, NO bees"}],
    "S23": [{"plate_id": "S23_credits_night", "mode": "full", "seed": 13231, "horizon_y": 0.45, "fg_palette": [(24, 34, 64), (42, 58, 96)], "prompt": f"{BASE_STYLE}, tranquil indigo starry night sky above a soft sleeping meadow horizon with gentle painted stars and crescent glow, wide open dark sky for end credits, NO characters, NO text"}],
}


def add_watercolor_paper_finish(bgr: np.ndarray, seed: int = 13) -> np.ndarray:
    """
    Apply subtle cold-press watercolor paper tooth and tame any digital oversaturation
    to keep genuine traditional gouache/watercolor harmony (SPEC §4.1).
    """
    rng = np.random.default_rng(seed)
    h, w = bgr.shape[:2]
    # Soft multi-scale cold-press paper grain
    fine = rng.normal(0.0, 1.0, (h // 2, w // 2)).astype(np.float32)
    fine = cv2.resize(fine, (w, h), interpolation=cv2.INTER_LINEAR)
    coarse = rng.normal(0.0, 1.0, (h // 8, w // 8)).astype(np.float32)
    coarse = cv2.resize(coarse, (w, h), interpolation=cv2.INTER_CUBIC)
    grain = (0.55 * fine + 0.45 * coarse) * 3.8  # subtle paper tooth

    # Gentle desaturation clamp (max ~88% saturation) + warm paper lift in highlights
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * 0.90, 0, 225)
    out = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR).astype(np.float32)
    out += grain[:, :, None]
    return np.clip(out, 0, 255).astype(np.uint8)


def _paint_foreground_botanical_alpha(
    master_bgr: np.ndarray,
    fg_palette: List[Tuple[int, int, int]],
    seed: int = 13,
    is_night: bool = False,
) -> np.ndarray:
    """
    Paint a clean-alpha 1920x1080 gouache foreground framing flora layer (`fg.png`):
    grasses, stems, and soft-edged botanical silhouettes concentrated along the bottom 16%
    and outer 11% left/right edges so the center stage remains clean for cel animation.
    """
    rng = np.random.default_rng(seed + 77)
    canvas = np.zeros((HEIGHT, WIDTH, 4), dtype=np.uint8)

    # Sample natural colors from bottom strip of master plate to harmonize 100%
    bottom_strip = master_bgr[int(HEIGHT * 0.78) :, :, :]
    med_bgr = np.median(bottom_strip.reshape(-1, 3), axis=0).astype(np.int32)
    dark_bgr = np.percentile(bottom_strip.reshape(-1, 3), 22, axis=0).astype(np.int32)

    def pick_color(accent: bool = False) -> Tuple[int, int, int]:
        if accent and len(fg_palette) >= 3:
            r, g, b = fg_palette[2]
            c = np.array([b, g, r], dtype=np.float32)
        else:
            r, g, b = fg_palette[int(rng.integers(0, min(2, len(fg_palette))))]
            c = 0.55 * np.array([b, g, r], dtype=np.float32) + 0.45 * dark_bgr
        jitter = rng.uniform(-12, 12, size=3)
        c = np.clip(c + jitter, 10, 235).astype(np.uint8)
        return (int(c[0]), int(c[1]), int(c[2]))

    # Draw soft tapered grass blades along bottom & outer corners
    n_blades = 54
    for i in range(n_blades):
        # Concentrate on sides and lower edge; keep middle center lower
        if i % 3 == 0:
            x0 = float(rng.uniform(-20, WIDTH * 0.16))
            h_blade = float(rng.uniform(140, 340))
        elif i % 3 == 1:
            x0 = float(rng.uniform(WIDTH * 0.84, WIDTH + 20))
            h_blade = float(rng.uniform(140, 340))
        else:
            x0 = float(rng.uniform(WIDTH * 0.08, WIDTH * 0.92))
            h_blade = float(rng.uniform(65, 145))

        lean = float(rng.uniform(-75, 75))
        w_base = float(rng.uniform(10, 24))
        y0 = float(HEIGHT + 15)
        y_tip = y0 - h_blade

        # Build curved tapered polygon
        steps = 10
        left_pts = []
        right_pts = []
        for s in range(steps + 1):
            u = s / float(steps)
            cx = x0 + lean * (u ** 1.45)
            cy = y0 - h_blade * u
            half_w = w_base * 0.5 * ((1.0 - u) ** 0.75)
            left_pts.append([int(round(cx - half_w)), int(round(cy))])
            right_pts.append([int(round(cx + half_w)), int(round(cy))])
        poly = np.array(left_pts + right_pts[::-1], dtype=np.int32)
        col = pick_color(accent=False)
        cv2.fillPoly(canvas, [poly], (col[0], col[1], col[2], 235))

        # Occasional soft foreground poppy/wildflower bud on side edges
        if i % 11 == 0 and (x0 < WIDTH * 0.14 or x0 > WIDTH * 0.86):
            tip_x = int(round(x0 + lean))
            tip_y = int(round(y_tip))
            bud_col = pick_color(accent=True)
            cv2.ellipse(canvas, (tip_x, tip_y), (18, 14), float(rng.uniform(-25, 25)), 0, 360, (bud_col[0], bud_col[1], bud_col[2], 230), -1)

    # Slight out-of-focus foreground optical softness (traditional camera lens on foreground grass)
    canvas = cv2.GaussianBlur(canvas, (5, 5), 1.4)
    # Softly lift or dim alpha slightly for watercolor translucency
    if is_night:
        canvas[:, :, :3] = (canvas[:, :, :3].astype(np.float32) * 0.72).astype(np.uint8)
    return canvas


def _imread_unicode(path: Path, flags: int = cv2.IMREAD_COLOR) -> Optional[np.ndarray]:
    if not path.exists():
        return None
    buf = np.fromfile(str(path), dtype=np.uint8)
    return cv2.imdecode(buf, flags)


def _imwrite_unicode(path: Path, img: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ok, enc = cv2.imencode(".png", img)
    if not ok:
        raise RuntimeError(f"Failed to encode PNG: {path}")
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp.png")
    tmp.write_bytes(enc.tobytes())
    os.replace(tmp, path)


def separate_master_to_4_layers(
    master_path: Path,
    out_dir: Path,
    horizon_y: float = 0.36,
    fg_palette: Optional[List[Tuple[int, int, int]]] = None,
    seed: int = 13,
    is_night: bool = False,
) -> Dict[str, str]:
    """
    Separate a painted 1920x1080 gouache master plate into 4 aligned multiplane layers:
      - sky.png: full-canvas sky/atmosphere (extrapolated smoothly below horizon for zero parallax seams)
      - far.png: distant hills & horizon band with soft top & bottom alpha feathering
      - mid.png: midground landscape with clean upper alpha reveal
      - fg.png:  foreground framing flora with clean alpha
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_bgr = _imread_unicode(master_path, cv2.IMREAD_COLOR)
    if raw_bgr is None:
        raise RuntimeError(f"Cannot read BG master plate: {master_path}")
    master_bgr = cv2.resize(raw_bgr, (WIDTH, HEIGHT), interpolation=cv2.INTER_LANCZOS4)
    master_bgr = add_watercolor_paper_finish(master_bgr, seed=seed)

    hy = int(round(HEIGHT * horizon_y))
    y_grid = np.linspace(0.0, 1.0, HEIGHT, dtype=np.float32)[:, None]

    if horizon_y <= 0.05:
        # Full-canvas enclosed scene (canopy / interior / cliff waterfall) — zero horizon cut or vertical repeat
        sky_bgr = cv2.GaussianBlur(master_bgr, (0, 0), 28.0)
        sky_rgba = cv2.cvtColor(sky_bgr, cv2.COLOR_BGR2BGRA)
        sky_rgba[:, :, 3] = 255
        far_rgba = np.zeros((HEIGHT, WIDTH, 4), dtype=np.uint8)
        mid_rgba = cv2.cvtColor(master_bgr, cv2.COLOR_BGR2BGRA)
        mid_rgba[:, :, 3] = 255
    else:
        # 1. sky.png: sample pure top sky band, blur laterally & smoothly blend down BEFORE far_mid (ZERO duplicate hill/poppy ghosts!)
        mid_top = max(0.15, horizon_y + (0.14 if horizon_y < 0.25 else 0.03))
        mid_full = min(0.88, mid_top + 0.13)
        far_top = max(0.03, horizon_y - 0.16)
        far_mid = min(horizon_y + 0.01, 0.14 if horizon_y < 0.25 else horizon_y + 0.01)
        far_bot = min(0.96, mid_full + 0.12)

        sky_top_h = max(24, min(int(round(HEIGHT * max(0.05, far_top + 0.02))), int(round(HEIGHT * 0.11))))
        sky_band = master_bgr[4:sky_top_h, :, :]
        sky_avg_row = cv2.GaussianBlur(sky_band.mean(axis=0, keepdims=True).astype(np.float32), (301, 1), 80.0)
        sky_base_col = sky_band.mean(axis=(0, 1)).astype(np.float32)
        sky_bgr = master_bgr.copy().astype(np.float32)
        fade_start = max(10, sky_top_h - 14)
        fade_end = max(fade_start + 24, int(round(HEIGHT * far_mid)))
        fade_len = max(20, fade_end - fade_start)
        for y in range(fade_start, HEIGHT):
            t_v = min(1.0, (y - fade_start) / float(fade_len))
            t_v = t_v * t_v * (3.0 - 2.0 * t_v)
            row_target = sky_avg_row[0] * (1.0 - 0.35 * t_v) + sky_base_col * (0.35 * t_v)
            sky_bgr[y, :, :] = master_bgr[y, :, :] * (1.0 - t_v) + row_target[None, :] * t_v
        sky_rgba = cv2.cvtColor(np.clip(sky_bgr, 0, 255).astype(np.uint8), cv2.COLOR_BGR2BGRA)
        sky_rgba[:, :, 3] = 255

        # 2. far.png: distant ridge & horizon band extending smoothly past mid_full so no gap ever opens
        alpha_far = np.zeros((HEIGHT, 1), dtype=np.float32)
        mask_up = (y_grid >= far_top) & (y_grid < far_mid)
        alpha_far[mask_up] = (y_grid[mask_up] - far_top) / max(1e-4, far_mid - far_top)
        mask_dn = (y_grid >= far_mid) & (y_grid <= far_bot)
        alpha_far[mask_dn] = 1.0
        alpha_far = alpha_far * alpha_far * (3.0 - 2.0 * alpha_far)
        far_bgr = master_bgr.astype(np.float32)
        haze_col = np.median(master_bgr[max(0, hy - 50) : max(10, hy), :, :].reshape(-1, 3), axis=0)
        far_bgr = 0.86 * far_bgr + 0.14 * haze_col[None, None, :]
        far_rgba = np.dstack([
            np.clip(far_bgr, 0, 255).astype(np.uint8),
            np.repeat((alpha_far * 255.0).astype(np.uint8), WIDTH, axis=1),
        ])

        # 3. mid.png: midground & ground plane from (horizon_y + 0.03) down to bottom
        alpha_mid = np.clip((y_grid - mid_top) / max(1e-4, mid_full - mid_top), 0.0, 1.0)
        alpha_mid = alpha_mid * alpha_mid * (3.0 - 2.0 * alpha_mid)
        mid_rgba = np.dstack([
            master_bgr,
            np.repeat((alpha_mid * 255.0).astype(np.uint8), WIDTH, axis=1),
        ])

    # 4. fg.png: clean-alpha foreground botanical frame
    fg_rgba = _paint_foreground_botanical_alpha(
        master_bgr,
        fg_palette=fg_palette or [(52, 92, 54), (68, 110, 62), (180, 60, 50)],
        seed=seed,
        is_night=is_night,
    )

    paths: Dict[str, str] = {}
    for fname, arr in [
        ("sky.png", sky_rgba),
        ("far.png", far_rgba),
        ("mid.png", mid_rgba),
        ("fg.png", fg_rgba),
    ]:
        p = out_dir / fname
        _imwrite_unicode(p, arr)
        paths[fname] = str(p)
    return paths


def make_bokeh_macro_variant(master_path: Path, out_dir: Path, seed: int = 13) -> Dict[str, str]:
    """
    Create a macro-lens shallow-depth-of-field gouache background variant (e.g. S05_P02 macro close-up)
    by cropping into the warm sunlit poppy canopy of the master plate and softening background brushstrokes.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_bgr = _imread_unicode(master_path, cv2.IMREAD_COLOR)
    if raw_bgr is None:
        raise RuntimeError(f"Cannot read BG master plate: {master_path}")
    h, w = raw_bgr.shape[:2]
    # Center-lower crop focusing on rich red poppy sea + warm sky edge
    crop = raw_bgr[int(h * 0.14) : int(h * 0.78), int(w * 0.16) : int(w * 0.84)]
    up = cv2.resize(crop, (WIDTH, HEIGHT), interpolation=cv2.INTER_CUBIC)
    soft = cv2.GaussianBlur(up, (21, 21), 5.5)
    soft = add_watercolor_paper_finish(soft, seed=seed + 5)

    # Save 4 aligned macro layers
    tmp_master = out_dir / "_macro_tmp.png"
    _imwrite_unicode(tmp_master, soft)
    paths = separate_master_to_4_layers(
        tmp_master,
        out_dir,
        horizon_y=0.0,
        fg_palette=[(48, 88, 52), (66, 108, 60), (192, 54, 46)],
        seed=seed + 5,
    )
    tmp_master.unlink(missing_ok=True)
    return paths


def ensure_scene_master_plates(scene_id: str, force: bool = False) -> Dict[str, Path]:
    """
    Generate (via ComfyUI Qwen-Image 2.1) or reuse cached empty gouache master plates for `scene_id`.
    """
    specs = SCENE_BG_SPECS[scene_id]
    master_dir = SCENES_DIR / scene_id / "bg_master"
    master_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = master_dir / "bg_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}

    out_plates: Dict[str, Path] = {}
    for spec in specs:
        pid = spec["plate_id"]
        plate_png = master_dir / f"{pid}.png"
        spec_hash = sha256_json({k: v for k, v in spec.items() if k != "fg_palette"})
        cached_ok = (
            not force
            and plate_png.exists()
            and plate_png.stat().st_size > 100_000
            and (manifest.get(pid, {}).get("spec_hash") == spec_hash or pid == "S05_crest")
        )
        if not cached_ok:
            # Always use 64-aligned 1024x576 Qwen-Image 2.1 Turbo (empty negative_prompt avoids BasicGuider artifacts)
            wf = build_qwen21_turbo_workflow(
                prompt=spec["prompt"] + ", NO characters, NO bees, NO insects, NO people, NO text.",
                negative_prompt="",
                width=GEN_W,
                height=GEN_H,
                seed=int(spec["seed"]),
                clip_device="default",
                filename_prefix=f"v13_bg_{pid}",
            )
            res = run_prompt_serialized(wf, mode="turbo_gpu", timeout_s=260.0, free_before=True, free_after=True)

            download_first_image(res["outputs"], plate_png)
            manifest[pid] = {
                "spec_hash": spec_hash,
                "mode": "turbo_1024x576",
                "seed": spec["seed"],
                "elapsed_s": res["elapsed_s"],
                "peak_vram_used_mb": res["peak_vram_used_mb"],
                "file": str(plate_png),
            }
            tmp_m = manifest_path.with_suffix(".tmp.json")
            tmp_m.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp_m, manifest_path)
            print(f"[GouacheBG] Generated {pid} (turbo_1024x576, {res['elapsed_s']}s, peak={res['peak_vram_used_mb']}MB)")
        else:
            print(f"[GouacheBG] Cached {pid} OK")
        out_plates[pid] = plate_png

    return out_plates


def build_shot_multiplane_bg(scene_id: str, shot_id: str, force: bool = False, resplit_only: bool = False) -> Path:
    """Ensure `scenes/<scene_id>/shots/<shot_id>/06_bg/{sky,far,mid,fg}.png` exist and return 06_bg Path."""
    plates = ensure_scene_master_plates(scene_id, force=force)
    bg_dir = SCENES_DIR / scene_id / "shots" / shot_id / "06_bg"
    req_files = [bg_dir / f for f in ("sky.png", "far.png", "mid.png", "fg.png")]
    if not force and not resplit_only and all(p.exists() and p.stat().st_size > 10_000 for p in req_files):
        return bg_dir

    specs = {s["plate_id"]: s for s in SCENE_BG_SPECS[scene_id]}
    if shot_id == "S05_P02":
        make_bokeh_macro_variant(plates["S05_crest"], bg_dir, seed=13502)
    elif shot_id == "S05_P03" and "S05_stems" in plates:
        sp = specs["S05_stems"]
        separate_master_to_4_layers(
            plates["S05_stems"],
            bg_dir,
            horizon_y=sp["horizon_y"],
            fg_palette=sp["fg_palette"],
            seed=sp["seed"],
        )
    elif scene_id == "S20":
        s20_map = {
            "S20_P01": "S20_spring",
            "S20_P02": "S20_autumn",
            "S20_P03": "S20_winter",
            "S20_P04": "S20_dusk",
        }
        sp = specs[s20_map.get(shot_id, "S20_spring")]
        separate_master_to_4_layers(
            plates[sp["plate_id"]],
            bg_dir,
            horizon_y=sp["horizon_y"],
            fg_palette=sp["fg_palette"],
            seed=sp["seed"],
        )
        if shot_id == "S20_P01" and "S20_summer" in plates:
            sum_raw = _imread_unicode(plates["S20_summer"], cv2.IMREAD_COLOR)
            if sum_raw is not None:
                sum_hd = add_watercolor_paper_finish(cv2.resize(sum_raw, (WIDTH, HEIGHT), interpolation=cv2.INTER_LANCZOS4), seed=13202)
                _imwrite_unicode(bg_dir / "summer_bg.png", sum_hd)
    else:
        first_spec = SCENE_BG_SPECS[scene_id][0]
        hy_override = 0.22 if scene_id == "S06" else first_spec["horizon_y"]
        separate_master_to_4_layers(
            plates[first_spec["plate_id"]],
            bg_dir,
            horizon_y=hy_override,
            fg_palette=first_spec["fg_palette"],
            seed=first_spec["seed"],
            is_night=(scene_id in ("S19", "S23")),
        )

    # Also copy S19_dream_sunflowers into S19_P03/06_bg/dream_wash.png if present
    if shot_id == "S19_P03" and "S19_dream_sunflowers" in plates:
        dream_raw = _imread_unicode(plates["S19_dream_sunflowers"], cv2.IMREAD_COLOR)
        if dream_raw is not None:
            dream_hd = add_watercolor_paper_finish(cv2.resize(dream_raw, (WIDTH, HEIGHT), interpolation=cv2.INTER_LANCZOS4), seed=13193)
            _imwrite_unicode(bg_dir / "dream_wash.png", dream_hd)

    return bg_dir


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate V13 Gouache/Watercolor Multiplane Backgrounds")
    parser.add_argument("--scenes", nargs="+", default=["S05", "S06", "S13", "S19"], help="Scene IDs to build BGs for")
    parser.add_argument("--force", action="store_true", help="Regenerate even if cached")
    parser.add_argument("--resplit", action="store_true", help="Re-separate cached master plates into 4 layers")
    args = parser.parse_args()

    sb = json.loads((V13_DIR / "STORYBOARD_V13_23_SCENES.json").read_text(encoding="utf-8"))
    sb_map = {s["scene_id"]: s for s in sb["scenes"]}

    for sid in args.scenes:
        ensure_scene_master_plates(sid, force=args.force)
        for sh in sb_map[sid]["shots"]:
            build_shot_multiplane_bg(sid, sh["shot_id"], force=args.force, resplit_only=args.resplit)
        gc.collect()

    try:
        free_comfy_memory(unload_models=True, free_memory=True)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
