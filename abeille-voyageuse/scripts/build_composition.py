import json
from pathlib import Path

PROJECT_DIR = Path(r"C:\Users\jerem\vidéo ia\abeille-voyageuse")
COMP_DIR = PROJECT_DIR / "compositions"
COMP_DIR.mkdir(parents=True, exist_ok=True)

timings = json.loads((PROJECT_DIR / "scripts" / "timings.json").read_text(encoding="utf-8"))
story_duration = timings["total_duration"]
colophon_duration = 7.5
total_duration = round(story_duration + colophon_duration, 2)
scenes = timings["scenes"]

# Living WebGL2 background camera & nature motion per scene
SCENE_BG = {
    1:  {"scaleFrom": 1.03, "scaleTo": 1.09, "panFrom": [-0.012, 0.005], "panTo": [0.010, -0.006], "windAmp": 0.0068, "waterLevel": 0.0,  "nightMode": False, "particles": "petals_pollen", "sunbeam": True,  "vignette": "warm"},
    2:  {"scaleFrom": 1.07, "scaleTo": 1.02, "panFrom": [0.014, 0.004],  "panTo": [-0.012, -0.004],"windAmp": 0.0060, "windXRange": [0.46, 1.2], "waterLevel": 0.56, "nightMode": False, "particles": "pollen", "sunbeam": True,  "vignette": "warm"},
    3:  {"scaleFrom": 1.03, "scaleTo": 1.10, "panFrom": [-0.014, 0.006], "panTo": [0.012, -0.006], "windAmp": 0.0078, "waterLevel": 0.0,  "nightMode": False, "particles": "petals_pollen", "sunbeam": True,  "vignette": "poppy"},
    4:  {"scaleFrom": 1.07, "scaleTo": 1.02, "panFrom": [0.012, -0.004], "panTo": [-0.012, 0.005], "windAmp": 0.0072, "waterLevel": 0.0,  "nightMode": False, "particles": "pollen",        "sunbeam": True,  "vignette": "warm"},
    5:  {"scaleFrom": 1.03, "scaleTo": 1.09, "panFrom": [-0.010, 0.003], "panTo": [0.012, -0.004], "windAmp": 0.0058, "waterLevel": 0.0,  "nightMode": False, "particles": "pollen",        "sunbeam": True,  "vignette": "gold"},
    6:  {"scaleFrom": 1.03, "scaleTo": 1.10, "panFrom": [0.010, -0.005], "panTo": [-0.010, 0.005], "windAmp": 0.0068, "waterLevel": 0.56, "nightMode": False, "particles": "magic_pollen",  "sunbeam": True,  "vignette": "gold"},
    7:  {"scaleFrom": 1.07, "scaleTo": 1.02, "panFrom": [-0.012, 0.004], "panTo": [0.012, -0.005], "windAmp": 0.0060, "waterLevel": 0.55, "nightMode": False, "particles": "pollen",        "sunbeam": True,  "vignette": "sunset"},
    8:  {"scaleFrom": 1.03, "scaleTo": 1.09, "panFrom": [0.008, 0.006],  "panTo": [-0.008, -0.006],"windAmp": 0.0074, "waterLevel": 0.0,  "nightMode": False, "particles": "petals_pollen", "sunbeam": False, "vignette": "twilight"},
    9:  {"scaleFrom": 1.03, "scaleTo": 1.09, "panFrom": [-0.014, 0.007], "panTo": [0.014, -0.007], "windAmp": 0.0052, "waterLevel": 0.68, "nightMode": True,  "particles": "stars_firefly", "sunbeam": False, "vignette": "night"},
    10: {"scaleFrom": 1.09, "scaleTo": 1.02, "panFrom": [0.0, -0.006],   "panTo": [0.0, 0.004],    "windAmp": 0.0066, "waterLevel": 0.0,  "nightMode": False, "particles": "magic_pollen",  "sunbeam": True,  "vignette": "sunset"},
}

VIGNETTES = {
    "warm":     "radial-gradient(ellipse at 50% 45%, rgba(255,244,200,0.06) 45%, rgba(48,28,12,0.28) 100%)",
    "poppy":    "radial-gradient(ellipse at 50% 45%, rgba(255,210,160,0.08) 45%, rgba(65,18,12,0.30) 100%)",
    "gold":     "radial-gradient(ellipse at 55% 40%, rgba(255,232,140,0.12) 40%, rgba(55,34,8,0.28) 100%)",
    "sunset":   "radial-gradient(ellipse at 50% 42%, rgba(255,195,120,0.10) 42%, rgba(45,18,32,0.32) 100%)",
    "twilight": "radial-gradient(ellipse at 50% 45%, rgba(255,180,210,0.08) 44%, rgba(36,16,44,0.36) 100%)",
    "night":    "radial-gradient(ellipse at 50% 42%, rgba(160,200,255,0.06) 40%, rgba(8,12,34,0.42) 100%)",
}


def scene_actors(idx: int, dur: float) -> list[dict]:
    """
    Free-roaming 2D cartoon actor choreography across the full 1920x1080 landscape!
    Coordinates (x, y) are the center of each actor sprite in 1920x1080 canvas pixels.
    """
    d = dur
    if idx == 1:
        # Scene 1: Meadow & Beehives — Lili starts poster right-center, then explores the entire meadow!
        return [
            {
                "id": "s01-bee1", "src": "assets/actors/bee_friend.png", "w": 115, "z": 6,
                "kind": "bee", "bobFreq": 6.2, "bobAmp": 14, "phase": 0.4,
                "waypoints": [
                    {"t": 0.0, "x": 1240, "y": 460, "scale": 0.72},
                    {"t": d*0.25, "x": 1520, "y": 390, "scale": 0.65},
                    {"t": d*0.50, "x": 1350, "y": 510, "scale": 0.78},
                    {"t": d*0.75, "x": 1620, "y": 430, "scale": 0.68},
                    {"t": d, "x": 1290, "y": 470, "scale": 0.74},
                ],
            },
            {
                "id": "s01-bee2", "src": "assets/actors/bee_friend.png", "w": 95, "z": 6,
                "kind": "bee", "bobFreq": 7.0, "bobAmp": 12, "phase": 2.1,
                "waypoints": [
                    {"t": 0.0, "x": 1580, "y": 410, "scale": 0.65},
                    {"t": d*0.30, "x": 1280, "y": 360, "scale": 0.72},
                    {"t": d*0.60, "x": 1490, "y": 490, "scale": 0.62},
                    {"t": d, "x": 1180, "y": 380, "scale": 0.70},
                ],
            },
            {
                "id": "s01-bf1", "src": "assets/actors/butterfly_orange.png", "w": 165, "z": 7,
                "kind": "butterfly", "bobFreq": 3.8, "bobAmp": 24, "flapFreq": 14.0, "phase": 1.1,
                "waypoints": [
                    {"t": 0.0, "x": -120, "y": 360, "scale": 0.80},
                    {"t": d*0.35, "x": 580, "y": 290, "scale": 0.90},
                    {"t": d*0.70, "x": 1260, "y": 420, "scale": 0.85},
                    {"t": d, "x": 2040, "y": 260, "scale": 0.78},
                ],
            },
            {
                "id": "s01-lili", "src": "assets/actors/lili_fly.png", "w": 390, "z": 12,
                "kind": "lili", "bobFreq": 4.2, "bobAmp": 20, "phase": 0.0,
                "trailPrefix": "s01-tr-", "trailCount": 11,
                "waypoints": [
                    {"t": 0.0,    "x": 1340, "y": 490, "scale": 1.02, "face": -1, "autoFace": False},
                    {"t": 3.6,    "x": 1280, "y": 460, "scale": 1.00, "face": -1, "autoFace": False},
                    {"t": 7.5,    "x": 760,  "y": 540, "scale": 0.92},
                    {"t": 11.5,   "x": 360,  "y": 420, "scale": 0.85},
                    {"t": 15.8,   "x": 960,  "y": 320, "scale": 0.94},
                    {"t": d,      "x": 1760, "y": 420, "scale": 1.05},
                ],
            },
        ]

    if idx == 2:
        # Scene 2: Departure — Lili emerges from round wooden cottage door & soars over the sunny river valley!
        return [
            {
                "id": "s02-bf1", "src": "assets/actors/butterfly_orange.png", "w": 155, "z": 8,
                "kind": "butterfly", "bobFreq": 4.0, "bobAmp": 26, "flapFreq": 15.0, "phase": 0.8,
                "waypoints": [
                    {"t": 0.0,    "x": 760,  "y": 520, "scale": 0.85},
                    {"t": d*0.35, "x": 1160, "y": 380, "scale": 0.78},
                    {"t": d*0.70, "x": 1540, "y": 460, "scale": 0.70},
                    {"t": d,      "x": 2020, "y": 300, "scale": 0.65},
                ],
            },
            {
                "id": "s02-lili", "src": "assets/actors/lili_fly.png", "w": 360, "z": 12,
                "kind": "lili", "bobFreq": 4.5, "bobAmp": 18, "phase": 0.2,
                "trailPrefix": "s02-tr-", "trailCount": 11,
                "waypoints": [
                    {"t": 0.0,    "x": 520,  "y": 620, "scale": 0.96, "face": 1, "autoFace": False},
                    {"t": 4.2,    "x": 620,  "y": 560, "scale": 1.00, "face": 1},
                    {"t": 8.5,    "x": 1020, "y": 360, "scale": 0.88},
                    {"t": 13.0,   "x": 1440, "y": 480, "scale": 0.76},
                    {"t": d,      "x": 2020, "y": 310, "scale": 0.62},
                ],
            },
        ]

    if idx == 3:
        # Scene 3: Sea of Laughing Poppies — Lili swoops from poppy to poppy leaving sparkling golden pollen!
        return [
            {
                "id": "s03-bf1", "src": "assets/actors/butterfly_orange.png", "w": 145, "z": 7,
                "kind": "butterfly", "bobFreq": 4.1, "bobAmp": 22, "flapFreq": 14.5, "phase": 1.5,
                "waypoints": [
                    {"t": 0.0,    "x": 2020, "y": 290, "scale": 0.75},
                    {"t": d*0.45, "x": 1180, "y": 240, "scale": 0.82},
                    {"t": d,      "x": -120, "y": 340, "scale": 0.78},
                ],
            },
            {
                "id": "s03-lili", "src": "assets/actors/lili_fly.png", "w": 370, "z": 12,
                "kind": "lili", "bobFreq": 4.6, "bobAmp": 18, "phase": 0.0,
                "trailPrefix": "s03-tr-", "trailCount": 14,
                "waypoints": [
                    {"t": 0.0,    "x": -120, "y": 320, "scale": 0.88},
                    {"t": 4.2,    "x": 540,  "y": 460, "scale": 0.96},
                    {"t": 8.2,    "x": 620,  "y": 540, "scale": 1.02, "face": 1},
                    {"t": 12.2,   "x": 1040, "y": 350, "scale": 0.92},
                    {"t": 16.4,   "x": 1120, "y": 550, "scale": 1.00, "face": -1},
                    {"t": d,      "x": 1740, "y": 320, "scale": 0.86},
                ],
            },
        ]

    if idx == 4:
        # Scene 4: Funny Tulips (left) & Shy Daisies (right) — Lili dances between both flower groups!
        return [
            {
                "id": "s04-bf1", "src": "assets/actors/butterfly_orange.png", "w": 150, "z": 8,
                "kind": "butterfly", "bobFreq": 4.3, "bobAmp": 22, "flapFreq": 15.0, "phase": 0.4,
                "waypoints": [
                    {"t": 0.0,    "x": 180,  "y": 260, "scale": 0.78},
                    {"t": d*0.50, "x": 980,  "y": 220, "scale": 0.85},
                    {"t": d,      "x": 1860, "y": 340, "scale": 0.80},
                ],
            },
            {
                "id": "s04-lili", "src": "assets/actors/lili_fly.png", "w": 360, "z": 12,
                "kind": "lili", "bobFreq": 4.8, "bobAmp": 22, "phase": 0.1,
                "trailPrefix": "s04-tr-", "trailCount": 11,
                "waypoints": [
                    {"t": 0.0,    "x": -100, "y": 340, "scale": 0.88},
                    {"t": 3.5,    "x": 540,  "y": 420, "scale": 0.98, "face": -1},
                    {"t": 6.8,    "x": 620,  "y": 320, "scale": 0.94},
                    {"t": 10.2,   "x": 1240, "y": 450, "scale": 1.00, "face": 1},
                    {"t": d,      "x": 1460, "y": 340, "scale": 0.92},
                ],
            },
        ]

    if idx == 5:
        # Scene 5: Sweet Roses (left) & Wise Old Sunflower (right) — Lili smells roses, then flies to listen to the sunflower!
        return [
            {
                "id": "s05-lili", "src": "assets/actors/lili_fly.png", "w": 360, "z": 12,
                "kind": "lili", "bobFreq": 4.0, "bobAmp": 16, "phase": 0.3,
                "trailPrefix": "s05-tr-", "trailCount": 11,
                "waypoints": [
                    {"t": 0.0,    "x": -100, "y": 420, "scale": 0.88},
                    {"t": 3.6,    "x": 450,  "y": 480, "scale": 0.96, "face": -1, "autoFace": False},
                    {"t": 6.8,    "x": 490,  "y": 540, "scale": 0.98, "face": -1, "autoFace": False},
                    {"t": 10.6,   "x": 860,  "y": 390, "scale": 0.96, "face": 1},
                    {"t": 14.5,   "x": 960,  "y": 480, "scale": 1.02, "face": 1, "autoFace": False},
                    {"t": d,      "x": 940,  "y": 450, "scale": 1.00, "face": 1, "autoFace": False},
                ],
            },
        ]

    if idx == 6:
        # Scene 6: Magic Golden Pollen — Lili with wicker basket arcs over stream & showers smiling flowers!
        return [
            {
                "id": "s06-bf1", "src": "assets/actors/butterfly_orange.png", "w": 140, "z": 7,
                "kind": "butterfly", "bobFreq": 4.2, "bobAmp": 20, "flapFreq": 14.5, "phase": 1.8,
                "waypoints": [
                    {"t": 0.0,    "x": 1980, "y": 280, "scale": 0.72},
                    {"t": d*0.50, "x": 1080, "y": 230, "scale": 0.78},
                    {"t": d,      "x": -100, "y": 310, "scale": 0.74},
                ],
            },
            {
                "id": "s06-lili", "src": "assets/actors/lili_pollen.png", "w": 395, "z": 12,
                "kind": "lili", "bobFreq": 4.4, "bobAmp": 18, "phase": 0.0,
                "trailPrefix": "s06-tr-", "trailCount": 16,
                "waypoints": [
                    {"t": 0.0,    "x": -140, "y": 340, "scale": 0.90},
                    {"t": 4.5,    "x": 580,  "y": 420, "scale": 0.98},
                    {"t": 9.2,    "x": 980,  "y": 410, "scale": 1.04, "face": 1},
                    {"t": 13.8,   "x": 1240, "y": 370, "scale": 1.02, "face": 1},
                    {"t": d,      "x": 1680, "y": 280, "scale": 0.92},
                ],
            },
        ]

    if idx == 7:
        # Scene 7: Lost Purple Butterfly & Sunset Lake — Lili guides the purple butterfly across the golden lake!
        return [
            {
                "id": "s07-bfp", "src": "assets/actors/butterfly_purple.png", "w": 240, "z": 11,
                "kind": "butterfly", "bobFreq": 4.8, "bobAmp": 26, "flapFreq": 15.5, "phase": 0.7,
                "waypoints": [
                    {"t": 0.0,    "x": 1320, "y": 440, "scale": 0.92, "face": -1, "autoFace": False},
                    {"t": 4.2,    "x": 1120, "y": 490, "scale": 0.96, "face": -1, "autoFace": False},
                    {"t": 9.5,    "x": 1260, "y": 380, "scale": 0.94, "face": 1},
                    {"t": 14.5,   "x": 1640, "y": 320, "scale": 0.82, "face": 1},
                    {"t": d,      "x": 2020, "y": 260, "scale": 0.70, "face": 1},
                ],
            },
            {
                "id": "s07-lili", "src": "assets/actors/lili_fly.png", "w": 360, "z": 12,
                "kind": "lili", "bobFreq": 4.2, "bobAmp": 18, "phase": 0.0,
                "trailPrefix": "s07-tr-", "trailCount": 12,
                "waypoints": [
                    {"t": 0.0,    "x": -120, "y": 380, "scale": 0.90},
                    {"t": 4.5,    "x": 660,  "y": 450, "scale": 1.00, "face": 1},
                    {"t": 9.5,    "x": 920,  "y": 410, "scale": 0.98, "face": 1},
                    {"t": 14.2,   "x": 1340, "y": 510, "scale": 0.94, "face": 1},
                    {"t": d,      "x": 1460, "y": 540, "scale": 0.92, "face": -1, "autoFace": False},
                ],
            },
        ]

    if idx == 8:
        # Scene 8: Secret of the Poppies — Lili glides down from the twilight rainbow to cuddle the giant red poppy!
        return [
            {
                "id": "s08-lili", "src": "assets/actors/lili_fly.png", "w": 380, "z": 12,
                "kind": "lili", "bobFreq": 3.8, "bobAmp": 16, "phase": 0.2,
                "trailPrefix": "s08-tr-", "trailCount": 14,
                "waypoints": [
                    {"t": 0.0,    "x": 260,  "y": 280, "scale": 0.84},
                    {"t": 4.5,    "x": 780,  "y": 460, "scale": 0.98},
                    {"t": 8.8,    "x": 860,  "y": 540, "scale": 1.04, "face": -1, "autoFace": False},
                    {"t": 12.8,   "x": 1160, "y": 390, "scale": 0.96},
                    {"t": d,      "x": 1640, "y": 280, "scale": 0.86},
                ],
            },
        ]

    if idx == 9:
        # Scene 9: Starry Summer Night & Four Seasons — Lili with glowing lantern glides all the way across the starry night!
        return [
            {
                "id": "s09-lili", "src": "assets/actors/lili_lantern.png", "w": 390, "z": 12,
                "kind": "lili", "bobFreq": 3.5, "bobAmp": 18, "phase": 0.0,
                "trailPrefix": "s09-tr-", "trailCount": 14,
                "glowId": "s09-lantern-glow",
                "waypoints": [
                    {"t": 0.0,    "x": -120, "y": 520, "scale": 0.92, "face": 1},
                    {"t": 4.8,    "x": 460,  "y": 430, "scale": 1.00, "face": 1},
                    {"t": 9.8,    "x": 960,  "y": 490, "scale": 1.02, "face": 1},
                    {"t": 14.8,   "x": 1440, "y": 390, "scale": 0.96, "face": 1},
                    {"t": d,      "x": 1980, "y": 430, "scale": 0.88, "face": 1},
                ],
            },
        ]

    # Scene 10: Grand Finale — Lili + Purple Butterfly + Orange Butterfly + Friend Bee celebrate across the golden sunrise valley!
    return [
        {
            "id": "s10-bee1", "src": "assets/actors/bee_friend.png", "w": 110, "z": 7,
            "kind": "bee", "bobFreq": 6.4, "bobAmp": 16, "phase": 0.9,
            "waypoints": [
                {"t": 0.0,    "x": 1260, "y": 490, "scale": 0.72},
                {"t": d*0.35, "x": 1560, "y": 380, "scale": 0.78},
                {"t": d*0.70, "x": 1340, "y": 460, "scale": 0.72},
                {"t": d,      "x": 1620, "y": 390, "scale": 0.76},
            ],
        },
        {
            "id": "s10-bfp", "src": "assets/actors/butterfly_purple.png", "w": 200, "z": 9,
            "kind": "butterfly", "bobFreq": 4.4, "bobAmp": 24, "flapFreq": 15.0, "phase": 0.4,
            "waypoints": [
                {"t": 0.0,    "x": 2040, "y": 320, "scale": 0.82},
                {"t": d*0.35, "x": 1420, "y": 380, "scale": 0.90},
                {"t": d*0.70, "x": 1520, "y": 290, "scale": 0.86},
                {"t": d,      "x": 1460, "y": 340, "scale": 0.88, "face": -1, "autoFace": False},
            ],
        },
        {
            "id": "s10-bfo", "src": "assets/actors/butterfly_orange.png", "w": 175, "z": 9,
            "kind": "butterfly", "bobFreq": 4.1, "bobAmp": 22, "flapFreq": 14.2, "phase": 2.0,
            "waypoints": [
                {"t": 0.0,    "x": -120, "y": 340, "scale": 0.82},
                {"t": d*0.40, "x": 460,  "y": 300, "scale": 0.90},
                {"t": d*0.75, "x": 380,  "y": 420, "scale": 0.86},
                {"t": d,      "x": 480,  "y": 330, "scale": 0.88, "face": 1, "autoFace": False},
            ],
        },
        {
            "id": "s10-lili", "src": "assets/actors/lili_fly.png", "w": 410, "z": 12,
            "kind": "lili", "bobFreq": 4.0, "bobAmp": 18, "phase": 0.0,
            "trailPrefix": "s10-tr-", "trailCount": 14,
            "waypoints": [
                {"t": 0.0,    "x": -140, "y": 380, "scale": 0.90},
                {"t": 5.0,    "x": 580,  "y": 310, "scale": 0.96},
                {"t": 10.5,   "x": 1280, "y": 420, "scale": 1.00},
                {"t": 15.5,   "x": 960,  "y": 390, "scale": 1.04, "face": 1, "autoFace": False},
                {"t": d,      "x": 960,  "y": 380, "scale": 1.04, "face": 1, "autoFace": False},
            ],
        },
    ]


def deterministic_particles(scene_idx: int, mode: str, dur: float):
    elems = []
    tweens = []
    s = 7919 * scene_idx + 104729

    def rnd():
        nonlocal s
        s = (1664525 * s + 1013904223) & 0xFFFFFFFF
        return s / 0xFFFFFFFF

    count = 14 if mode != "magic_pollen" else 18
    for k in range(count):
        pid = f"s{scene_idx:02d}-p{k:02d}"
        start_x = int(80 + rnd() * 1760)
        start_y = int(120 + rnd() * 820)
        dx = int((rnd() - 0.35) * 320)
        dy = int((-160 - rnd() * 240) if mode in ("pollen", "magic_pollen", "stars_firefly") else (120 + rnd() * 220))
        size = int(7 + rnd() * 10)
        delay = round(rnd() * min(4.0, dur * 0.25), 2)
        p_dur = round(max(4.0, dur - delay - 0.4), 2)
        peak_op = round(0.45 + rnd() * 0.45, 2)

        if mode == "petals_pollen" and k % 3 == 0:
            w = size + 10
            h = max(7, int(w * 0.58))
            rot0 = int(rnd() * 180)
            rot1 = rot0 + int(140 + rnd() * 180)
            color = "#ff6b6b" if scene_idx in (3, 8) else "#ff9ebb"
            elems.append(
                f'<div id="{pid}" class="petal" style="left:{start_x}px;top:{start_y}px;width:{w}px;height:{h}px;background:{color};"></div>'
            )
            tweens.append(
                f'tl.fromTo("#{pid}", {{x:0, y:0, rotation:{rot0}, opacity:0}}, '
                f'{{x:{dx}, y:{dy}, rotation:{rot1}, opacity:{peak_op}, duration:{p_dur}, ease:"sine.inOut"}}, {delay});'
            )
        elif mode == "stars_firefly":
            if k % 2 == 0:
                sy = int(40 + rnd() * 380)
                elems.append(
                    f'<div id="{pid}" class="star" style="left:{start_x}px;top:{sy}px;width:{max(4, size-4)}px;height:{max(4, size-4)}px;"></div>'
                )
                tweens.append(
                    f'tl.fromTo("#{pid}", {{scale:0.6, opacity:0.2}}, '
                    f'{{scale:1.35, opacity:0.95, duration:{round(p_dur*0.5,2)}, ease:"sine.inOut"}}, {delay});'
                    f'tl.to("#{pid}", {{scale:0.7, opacity:0.3, duration:{round(p_dur*0.45,2)}, ease:"sine.inOut"}}, {round(delay + p_dur*0.5,2)});'
                )
            else:
                elems.append(
                    f'<div id="{pid}" class="pollen" style="left:{start_x}px;top:{start_y}px;width:{size}px;height:{size}px;"></div>'
                )
                tweens.append(
                    f'tl.fromTo("#{pid}", {{x:0, y:0, scale:0.7, opacity:0}}, '
                    f'{{x:{dx}, y:{dy}, scale:1.2, opacity:{peak_op}, duration:{p_dur}, ease:"sine.inOut"}}, {delay});'
                )
        else:
            elems.append(
                f'<div id="{pid}" class="pollen" style="left:{start_x}px;top:{start_y}px;width:{size}px;height:{size}px;"></div>'
            )
            tweens.append(
                f'tl.fromTo("#{pid}", {{x:0, y:0, scale:0.65, opacity:0}}, '
                f'{{x:{dx}, y:{dy}, scale:1.15, opacity:{peak_op}, duration:{p_dur}, ease:"sine.inOut"}}, {delay});'
            )

    return "\n      ".join(elems), "\n    ".join(tweens)


def build_scene_html(sc: dict) -> str:
    idx = sc["index"]
    cid = sc["id"]
    dur = sc["scene_duration"]
    ch = SCENE_BG[idx]
    vig = VIGNETTES[ch["vignette"]]
    p_html, p_js = deterministic_particles(idx, ch["particles"], dur)
    actors = scene_actors(idx, dur)

    # Actor HTML nodes + trailing dynamic golden pollen dots + optional moving lantern glow
    actor_nodes = []
    for act in actors:
        if act.get("glowId"):
            actor_nodes.append(f'      <div id="{act["glowId"]}" class="lantern-aura" data-layout-ignore></div>')
        if act.get("trailPrefix") and act.get("trailCount"):
            for k in range(act["trailCount"]):
                sz = 16 if k < 4 else (12 if k < 9 else 8)
                actor_nodes.append(
                    f'      <div id="{act["trailPrefix"]}{k}" class="trail-pollen" style="width:{sz}px;height:{sz}px;" data-layout-ignore></div>'
                )
        w = act["w"]
        actor_nodes.append(
            f'      <div id="{act["id"]}" class="actor-sprite" style="width:{w}px;z-index:{act["z"]};" data-layout-ignore>'
            f'<img src="{act["src"]}" alt="" /></div>'
        )

    actors_json = json.dumps(actors, ensure_ascii=False)

    shooting_html, shooting_js = ("", "")
    if idx == 9:
        shooting_html = '<div id="s09-shoot" class="shooting-star" data-layout-ignore></div>'
        shooting_js = """
    tl.fromTo("#s09-shoot", {x: -120, y: -60, opacity: 0, scaleX: 0.4}, {x: 560, y: 240, opacity: 1, scaleX: 1.2, duration: 0.7, ease: "power2.out"}, 3.2);
    tl.to("#s09-shoot", {opacity: 0, duration: 0.3}, 3.95);
    tl.fromTo("#s09-shoot", {x: 180, y: -40, opacity: 0, scaleX: 0.4}, {x: 840, y: 260, opacity: 0.95, scaleX: 1.1, duration: 0.7, ease: "power2.out", immediateRender: false}, 11.4);
    tl.to("#s09-shoot", {opacity: 0, duration: 0.3}, 12.15);"""

    fade_out_t = round(max(0.5, dur - 0.65), 2)
    chap_out_t = round(min(4.8, dur - 1.2), 2)

    extra_markup = ""
    extra_js = ""
    if idx == 1:
        extra_markup = """
    <div id="s01-title-card" class="title-card" data-layout-allow-overlap>
      <div class="title-card-inner">
        <div class="brand-row">
          <img class="brand-logo" src="assets/logo_anjou_edition.png" alt="... Anjou Édition ... Pour Les Nuls ..." />
          <span class="eyebrow">présente</span>
        </div>
        <h1 class="main-title" data-var-text="filmTitle">L’abeille voyageuse</h1>
        <div class="sub-title" data-var-text="filmSubtitle">Une petite abeille, de grandes aventures !</div>
      </div>
    </div>"""
        extra_js = """
    tl.fromTo("#s01-title-card", {opacity: 1, y: 0, scale: 1}, {opacity: 1, y: 0, scale: 1.02, duration: 3.8, ease: "sine.inOut"}, 0);
    tl.to("#s01-title-card", {opacity: 0, y: -18, duration: 0.85, ease: "power2.in"}, 4.2);"""
    elif idx == 10:
        extra_markup = """
    <div id="s10-end-banner" class="end-banner" data-layout-allow-overlap>
      <div class="end-banner-inner">
        <div class="end-top-row">
          <span class="end-kicker">FIN DE L'HISTOIRE</span>
          <span class="end-sep">•</span>
          <img class="brand-logo-sm" src="assets/logo_anjou_edition.png" alt="... Anjou Édition ... Pour Les Nuls ..." />
        </div>
        <h2 class="end-title" data-var-text="filmTitle">L’abeille voyageuse</h2>
        <div class="end-sub">À bientôt pour de nouvelles aventures !</div>
        <div class="end-credits" data-layout-ignore>D'après l'album de P. SWILLE.V · ... Anjou Édition ... Pour Les Nuls ... &nbsp;•&nbsp; Musique : « Carefree » — Kevin MacLeod (CC BY 4.0)</div>
      </div>
    </div>"""
        banner_in = round(max(4.0, dur - 2.35), 2)
        extra_js = f"""
    tl.fromTo("#s10-end-banner", {{opacity: 0, y: 24, scale: 0.96}}, {{opacity: 1, y: 0, scale: 1, duration: 0.95, ease: "power3.out"}}, {banner_in});"""
    else:
        extra_markup = f"""
    <div id="{cid}-chapter" class="chapter-pill">
      <span class="chapter-dot"></span>
      <span class="chapter-text">{sc["subtitle_header"]}</span>
    </div>"""
        extra_js = f"""
    tl.fromTo("#{cid}-chapter", {{opacity: 0, x: -24}}, {{opacity: 1, x: 0, duration: 0.65, ease: "power3.out"}}, 0.35);
    tl.to("#{cid}-chapter", {{opacity: 0, x: -12, duration: 0.55, ease: "power2.in"}}, {chap_out_t});"""

    sunbeam_markup = f'<div id="{cid}-sunbeam" class="sunbeam" data-layout-ignore></div>' if ch["sunbeam"] else ""
    sunbeam_js = (
        f'tl.fromTo("#{cid}-sunbeam", {{opacity: 0.16, x: -40}}, {{opacity: 0.34, x: 50, duration: {round(dur*0.95,2)}, ease: "sine.inOut"}}, 0);'
        if ch["sunbeam"]
        else ""
    )

    fade_in_js = (
        f'tl.fromTo("#{cid}-stage", {{opacity: 1}}, {{opacity: 1, duration: 0.1}}, 0);'
        if idx == 1
        else f'tl.fromTo("#{cid}-stage", {{opacity: 0}}, {{opacity: 1, duration: 0.65, ease: "power2.out"}}, 0);'
    )
    fade_out_js = f'tl.to("#{cid}-stage", {{opacity: 0, duration: 0.6, ease: "power2.in"}}, {fade_out_t});'

    bg_cfg_json = json.dumps({
        "canvasId": f"{cid}-canvas",
        "imgId": f"{cid}-src",
        "duration": dur,
        "scaleFrom": ch["scaleFrom"],
        "scaleTo": ch["scaleTo"],
        "panFrom": ch["panFrom"],
        "panTo": ch["panTo"],
        "windAmp": ch["windAmp"],
        "windXRange": ch.get("windXRange", [-0.2, 1.2]),
        "waterLevel": ch["waterLevel"],
        "nightMode": ch["nightMode"],
    })

    return f"""<template>
  <style>
    #root {{
      position: absolute;
      inset: 0;
      overflow: hidden;
      background: #1a1410;
      font-family: 'Nunito', sans-serif;
    }}
    .stage {{
      position: absolute;
      inset: 0;
      overflow: hidden;
    }}
    .src-hidden {{
      position: absolute;
      width: 1px;
      height: 1px;
      opacity: 0;
      pointer-events: none;
    }}
    .bg-canvas {{
      position: absolute;
      inset: 0;
      width: 1920px;
      height: 1080px;
      display: block;
    }}
    .actors-layer {{
      position: absolute;
      inset: 0;
      pointer-events: none;
      overflow: hidden;
      z-index: 4;
    }}
    .actor-sprite {{
      position: absolute;
      left: 0;
      top: 0;
      transform-origin: center center;
      margin-left: -195px;
      margin-top: -195px;
      filter: drop-shadow(0 14px 20px rgba(42, 22, 8, 0.28));
    }}
    .actor-sprite img {{
      width: 100%;
      height: auto;
      display: block;
    }}
    .trail-pollen {{
      position: absolute;
      left: 0;
      top: 0;
      border-radius: 50%;
      background: #ffe885;
      box-shadow: 0 0 12px 2px rgba(255, 218, 72, 0.90);
      z-index: 10;
    }}
    .lantern-aura {{
      position: absolute;
      left: -160px;
      top: -160px;
      width: 320px;
      height: 320px;
      border-radius: 50%;
      background: radial-gradient(circle, rgba(255, 228, 130, 0.72) 0%, rgba(255, 192, 72, 0.28) 42%, rgba(255, 170, 40, 0) 72%);
      z-index: 11;
      pointer-events: none;
    }}
    .vignette {{
      position: absolute;
      inset: 0;
      background: {vig};
      pointer-events: none;
      z-index: 14;
    }}
    .sunbeam {{
      position: absolute;
      top: -120px;
      left: -80px;
      width: 1300px;
      height: 900px;
      background: linear-gradient(128deg, rgba(255, 246, 196, 0.30) 0%, rgba(255, 230, 150, 0.10) 38%, rgba(255, 230, 150, 0) 70%);
      pointer-events: none;
      z-index: 15;
    }}
    .particles {{
      position: absolute;
      inset: 0;
      pointer-events: none;
      overflow: hidden;
      z-index: 16;
    }}
    .shooting-star {{
      position: absolute;
      top: 140px;
      left: 520px;
      width: 240px;
      height: 4px;
      border-radius: 999px;
      background: linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(255,248,210,0.85) 75%, #ffffff 100%);
      box-shadow: 0 0 16px rgba(255, 250, 220, 0.95);
      transform-origin: right center;
      pointer-events: none;
      z-index: 3;
    }}
    .pollen {{
      position: absolute;
      border-radius: 50%;
      background: #ffe478;
      box-shadow: 0 0 10px 2px rgba(255, 215, 70, 0.85);
    }}
    .petal {{
      position: absolute;
      border-radius: 65% 35% 70% 30% / 60% 40% 60% 40%;
      box-shadow: 0 2px 6px rgba(90, 20, 20, 0.25);
    }}
    .star {{
      position: absolute;
      border-radius: 50%;
      background: #ffffff;
      box-shadow: 0 0 12px 2px rgba(219, 234, 254, 0.95);
    }}
    .chapter-pill {{
      position: absolute;
      top: 96px;
      left: 192px;
      z-index: 22;
      display: flex;
      align-items: center;
      gap: 14px;
      padding: 13px 28px;
      border-radius: 999px;
      background: linear-gradient(180deg, rgba(255, 249, 234, 0.92) 0%, rgba(248, 230, 195, 0.90) 100%);
      border: 2.5px solid rgba(217, 154, 58, 0.92);
      box-shadow: 0 10px 26px rgba(56, 30, 10, 0.24), inset 0 1px 0 rgba(255, 255, 255, 0.8);
    }}
    .chapter-dot {{
      width: 12px;
      height: 12px;
      border-radius: 50%;
      background: #c23b5e;
      box-shadow: 0 0 8px rgba(194, 59, 94, 0.45);
      flex-shrink: 0;
    }}
    .chapter-text {{
      color: #4d2511;
      font-size: 28px;
      font-weight: 800;
      letter-spacing: 0.3px;
      white-space: nowrap;
    }}
    .title-card {{
      position: absolute;
      top: 104px;
      left: 192px;
      z-index: 22;
      max-width: 860px;
      padding: 10px;
      border-radius: 30px;
      background: linear-gradient(165deg, rgba(255, 249, 234, 0.93) 0%, rgba(249, 232, 198, 0.90) 100%);
      border: 3px solid rgba(217, 154, 58, 0.92);
      box-shadow: 0 18px 46px rgba(56, 30, 10, 0.30), inset 0 1px 0 rgba(255, 255, 255, 0.85);
    }}
    .title-card-inner {{
      padding: 22px 34px 24px 34px;
      border-radius: 22px;
      border: 2px dashed rgba(176, 118, 48, 0.48);
    }}
    .brand-row {{
      display: flex;
      align-items: center;
      gap: 14px;
      margin-bottom: 10px;
      flex-wrap: wrap;
    }}
    .brand-logo {{
      height: 36px;
      width: auto;
      display: block;
      filter: drop-shadow(0 1px 2px rgba(45, 28, 12, 0.16));
    }}
    .brand-logo-sm {{
      height: 32px;
      width: auto;
      display: block;
      filter: drop-shadow(0 1px 2px rgba(45, 28, 12, 0.16));
    }}
    .eyebrow {{
      color: #8f571d;
      font-size: 28px;
      font-weight: 800;
      font-style: italic;
      letter-spacing: 0.6px;
    }}
    .main-title {{
      margin: 0;
      font-family: 'Playfair Display', serif;
      font-size: 72px;
      line-height: 1.06;
      font-weight: 900;
      color: #4d2511;
      text-shadow: 0 2px 0 rgba(255, 255, 255, 0.72);
    }}
    .sub-title {{
      margin-top: 10px;
      font-size: 30px;
      font-weight: 800;
      color: #c23b5e;
    }}
    .end-banner {{
      position: absolute;
      bottom: 84px;
      left: 230px;
      right: 230px;
      z-index: 22;
      padding: 9px;
      border-radius: 28px;
      background: linear-gradient(165deg, rgba(255, 249, 234, 0.93) 0%, rgba(248, 229, 193, 0.91) 100%);
      border: 3px solid rgba(217, 154, 58, 0.92);
      box-shadow: 0 18px 46px rgba(48, 22, 10, 0.36), inset 0 1px 0 rgba(255, 255, 255, 0.85);
    }}
    .end-banner-inner {{
      padding: 18px 34px 20px 34px;
      border-radius: 20px;
      border: 2px dashed rgba(176, 118, 48, 0.48);
      text-align: center;
    }}
    .end-top-row {{
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 16px;
      margin-bottom: 6px;
      flex-wrap: wrap;
    }}
    .end-kicker {{
      color: #9e5d19;
      font-size: 28px;
      font-weight: 900;
      letter-spacing: 2.5px;
    }}
    .end-sep {{
      color: #c98a32;
      font-size: 28px;
      font-weight: 900;
    }}
    .end-title {{
      margin: 0;
      font-family: 'Playfair Display', serif;
      font-size: 56px;
      font-weight: 900;
      color: #4d2511;
      text-shadow: 0 2px 0 rgba(255, 255, 255, 0.7);
    }}
    .end-sub {{
      margin-top: 6px;
      font-size: 30px;
      font-weight: 800;
      color: #c23b5e;
    }}
    .end-credits {{
      margin-top: 10px;
      font-size: 20px;
      font-weight: 700;
      color: #6b4423;
    }}
  </style>

  <div id="root" data-composition-id="{cid}" data-width="1920" data-height="1080">
    <div id="{cid}-stage" class="stage" data-layout-allow-overflow>
      <img id="{cid}-src" class="src-hidden" src="assets/bgs/bg_{idx:02d}.jpg" alt="{sc['title']}" data-layout-ignore />
      <canvas id="{cid}-canvas" class="bg-canvas" width="1920" height="1080"></canvas>
      {shooting_html}
      <div class="actors-layer" data-layout-ignore>
{chr(10).join(actor_nodes)}
      </div>
      <div class="vignette" data-layout-ignore></div>
      {sunbeam_markup}
      <div class="particles" data-layout-ignore>
      {p_html}
      </div>
      {extra_markup}
    </div>
  </div>

  <script>
    const tl = gsap.timeline({{ paused: true }});
    {fade_in_js}
    const stageCtrl = window.initCartoonStage({bg_cfg_json});
    const sceneActorsCfg = {actors_json};
    // Center each actor sprite dynamically based on its authored width
    sceneActorsCfg.forEach(function(a) {{
      const el = document.getElementById(a.id);
      if (el) {{
        el.style.marginLeft = (-a.w * 0.5) + "px";
        el.style.marginTop = (-a.w * 0.5) + "px";
      }}
    }});
    const sceneClock = {{ t: 0 }};
    if (window.updateCartoonActors) window.updateCartoonActors(sceneActorsCfg, 0);
    tl.fromTo(sceneClock, {{ t: 0 }}, {{
      t: {round(dur - 0.05, 2)},
      duration: {round(dur - 0.05, 2)},
      ease: "none",
      onUpdate: function() {{
        if (stageCtrl) stageCtrl.render(sceneClock.t);
        if (window.updateCartoonActors) window.updateCartoonActors(sceneActorsCfg, sceneClock.t);
      }}
    }}, 0);
    {sunbeam_js}
    {p_js}
    {shooting_js}
    {extra_js}
    {fade_out_js}
    window.__timelines["{cid}"] = tl;
  </script>
</template>
"""


def build_captions_html() -> str:
    cap_nodes = []
    cap_js = []
    cap_counter = 0

    for sc in scenes:
        vo_start = sc["vo_abs_start"]
        vo_dur = sc["vo_duration"]
        lines = sc["captions"]
        weights = [max(10, len(line)) for line in lines]
        total_w = sum(weights)
        cursor = vo_start
        for line, w in zip(lines, weights):
            cap_counter += 1
            cid = f"cap-{cap_counter:02d}"
            c_dur = round(vo_dur * (w / total_w), 2)
            show_dur = round(max(1.2, c_dur - 0.08), 2)
            start_t = round(cursor, 2)
            fade_out_at = round(start_t + show_dur - 0.28, 2)
            cap_nodes.append(
                f'    <div id="{cid}" class="clip cap-wrap" data-start="{start_t}" data-duration="{show_dur}" data-layout-allow-caption-zone>'
                f'<div id="{cid}-box" class="cap-box">{line}</div></div>'
            )
            cap_js.append(
                f'tl.fromTo("#{cid}-box", {{opacity: 0, y: 12}}, {{opacity: 1, y: 0, duration: 0.25, ease: "power2.out"}}, {start_t});\n'
                f'    tl.to("#{cid}-box", {{opacity: 0, y: -6, duration: 0.24, ease: "power2.in"}}, {fade_out_at});'
            )
            cursor += c_dur

    return f"""<template>
  <style>
    #root {{
      position: absolute;
      inset: 0;
      pointer-events: none;
      font-family: 'Nunito', sans-serif;
    }}
    .cap-wrap {{
      position: absolute;
      left: 200px;
      right: 200px;
      bottom: 92px;
      display: flex;
      justify-content: center;
      align-items: flex-end;
    }}
    .cap-box {{
      max-width: 1460px;
      padding: 17px 36px;
      border-radius: 24px;
      background: linear-gradient(180deg, rgba(255, 250, 238, 0.93) 0%, rgba(249, 233, 200, 0.91) 100%);
      border: 2.5px solid rgba(217, 154, 58, 0.92);
      color: #3f1e0d;
      font-size: 34px;
      font-weight: 800;
      line-height: 1.28;
      text-align: center;
      box-shadow: 0 12px 30px rgba(48, 22, 10, 0.32), inset 0 1px 0 rgba(255, 255, 255, 0.85);
    }}
  </style>

  <div id="root" data-composition-id="captions" data-width="1920" data-height="1080">
{chr(10).join(cap_nodes)}
  </div>

  <script>
    const tl = gsap.timeline({{ paused: true }});
    {chr(10).join("    " + j for j in cap_js)}
    window.__timelines["captions"] = tl;
  </script>
</template>
"""


def build_colophon_scene_html() -> str:
    dur = colophon_duration
    p_html, p_js = deterministic_particles(11, "magic_pollen", dur)
    fade_out_at = round(dur - 0.85, 2)
    return f"""<template>
  <style>
    #root {{
      position: absolute;
      inset: 0;
      overflow: hidden;
      background: #1a1410;
      font-family: 'Nunito', sans-serif;
    }}
    .colophon-stage {{
      position: absolute;
      inset: 0;
      background:
        radial-gradient(ellipse at 26% 50%, rgba(255, 246, 218, 0.96) 0%, rgba(246, 224, 178, 0.96) 52%, rgba(232, 196, 134, 0.98) 100%);
      display: flex;
      align-items: center;
      justify-content: center;
      overflow: hidden;
    }}
    .soft-meadow-bg {{
      position: absolute;
      inset: 0;
      width: 1920px;
      height: 1080px;
      object-fit: cover;
      opacity: 0.16;
      pointer-events: none;
    }}
    .frame-outer {{
      position: relative;
      width: 1580px;
      height: 860px;
      padding: 14px;
      border-radius: 36px;
      background: linear-gradient(160deg, rgba(255, 250, 238, 0.94) 0%, rgba(248, 231, 196, 0.92) 100%);
      border: 3.5px solid rgba(212, 148, 52, 0.92);
      box-shadow: 0 24px 64px rgba(58, 30, 10, 0.28), inset 0 2px 0 rgba(255, 255, 255, 0.9);
      z-index: 2;
    }}
    .frame-inner {{
      width: 100%;
      height: 100%;
      border-radius: 26px;
      border: 2.5px dashed rgba(176, 118, 48, 0.52);
      padding: 46px 64px;
      display: flex;
      align-items: center;
      gap: 64px;
    }}
    .medallion-col {{
      flex: 0 0 470px;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 22px;
    }}
    .medallion-ring {{
      width: 440px;
      height: 440px;
      border-radius: 50%;
      padding: 10px;
      background: linear-gradient(145deg, #f3c465 0%, #d49030 50%, #f6d586 100%);
      box-shadow: 0 18px 42px rgba(68, 35, 10, 0.28);
    }}
    .medallion-photo-wrap {{
      width: 100%;
      height: 100%;
      border-radius: 50%;
      overflow: hidden;
      border: 4px solid #fff8e7;
      position: relative;
    }}
    .medallion-photo {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      object-position: 50% 42%;
    }}
    .medallion-caption {{
      font-family: 'Playfair Display', serif;
      font-size: 38px;
      font-weight: 900;
      color: #4d2511;
      text-align: center;
    }}
    .info-col {{
      flex: 1;
      display: flex;
      flex-direction: column;
      align-items: flex-start;
      justify-content: center;
      gap: 18px;
    }}
    .colophon-logo {{
      height: 48px;
      width: auto;
      display: block;
      margin-bottom: 6px;
      filter: drop-shadow(0 1px 2px rgba(45, 28, 12, 0.16));
    }}
    .divider {{
      width: 100%;
      height: 2px;
      background: linear-gradient(90deg, rgba(212, 148, 52, 0.85) 0%, rgba(212, 148, 52, 0.15) 100%);
      margin: 4px 0;
    }}
    .role-title {{
      font-size: 32px;
      font-weight: 800;
      color: #4d2511;
      line-height: 1.25;
    }}
    .role-sub {{
      font-size: 29px;
      font-weight: 700;
      color: #6b3d1e;
      line-height: 1.3;
    }}
    .author-name {{
      font-family: 'Playfair Display', serif;
      font-size: 46px;
      font-weight: 900;
      color: #1f3374;
      letter-spacing: 1.5px;
      margin-top: 2px;
    }}
    .site-url {{
      font-size: 29px;
      font-weight: 800;
      font-style: italic;
      color: #1f3374;
      background: rgba(255, 255, 255, 0.55);
      border: 1.5px solid rgba(31, 51, 116, 0.22);
      padding: 8px 20px;
      border-radius: 14px;
      margin-top: 4px;
    }}
    .legal-block {{
      display: flex;
      flex-direction: column;
      gap: 6px;
      margin-top: 4px;
    }}
    .legal-line {{
      font-size: 28px;
      font-weight: 700;
      color: #5c361a;
      line-height: 1.3;
    }}
    .youth-badge {{
      margin-top: 4px;
      font-size: 28px;
      font-weight: 800;
      font-style: italic;
      color: #c23b5e;
    }}
    .music-credit {{
      margin-top: 6px;
      font-size: 20px;
      font-weight: 700;
      color: #7d5431;
    }}
    .particles {{
      position: absolute;
      inset: 0;
      pointer-events: none;
      overflow: hidden;
      z-index: 3;
    }}
    .pollen {{
      position: absolute;
      border-radius: 50%;
      background: radial-gradient(circle, #fff9d6 0%, #ffd54f 55%, rgba(255, 196, 40, 0) 100%);
      box-shadow: 0 0 12px rgba(255, 215, 70, 0.85);
    }}
  </style>

  <div id="root" data-composition-id="scene_11" data-width="1920" data-height="1080">
    <div id="scene_11-stage" class="colophon-stage" data-layout-allow-overflow>
      <img class="soft-meadow-bg" src="assets/bgs/bg_01.jpg" alt="" data-layout-ignore />
      <div class="particles" data-layout-ignore>
      {p_html}
      </div>
      <div id="s11-card" class="frame-outer">
        <div class="frame-inner">
          <div id="s11-left" class="medallion-col">
            <div class="medallion-ring">
              <div class="medallion-photo-wrap">
                <img id="s11-lili" class="medallion-photo" src="assets/scenes/scene_10.jpg" alt="Lili l'abeille voyageuse" />
              </div>
            </div>
            <div class="medallion-caption" data-var-text="filmTitle">L’abeille voyageuse</div>
          </div>
          <div id="s11-right" class="info-col">
            <img class="colophon-logo" src="assets/logo_anjou_edition.png" alt="... Anjou Édition ... Pour Les Nuls ..." />
            <div class="divider"></div>
            <div class="role-title">Texte intégral et inédit</div>
            <div class="role-sub">Designer graphique éditorial &amp; illustrateur IA</div>
            <div class="author-name">P. SWILLE.V</div>
            <div class="site-url">http://anjou-edition-pour-les-nuls.ags49.fr</div>
            <div class="legal-block">
              <div class="legal-line">Dépôt légal du : 6 juillet 2020</div>
              <div class="legal-line">à : 92 INPI — Courbevoie - France</div>
            </div>
            <div class="youth-badge">(Publication destinée à la jeunesse).</div>
            <div class="music-credit" data-layout-ignore>Musique : « Carefree » — Kevin MacLeod (incompetech.com, CC BY 4.0)</div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <script>
    const tl = gsap.timeline({{ paused: true }});
    tl.fromTo("#scene_11-stage", {{opacity: 0}}, {{opacity: 1, duration: 0.75, ease: "power2.out"}}, 0);
    tl.fromTo("#s11-card", {{opacity: 0, y: 20, scale: 0.97}}, {{opacity: 1, y: 0, scale: 1, duration: 0.85, ease: "power3.out"}}, 0.15);
    tl.fromTo("#s11-lili", {{scale: 1.18}}, {{scale: 1.26, duration: {round(dur - 0.2, 2)}, ease: "sine.inOut"}}, 0);
    tl.fromTo("#s11-right", {{opacity: 0, x: 18}}, {{opacity: 1, x: 0, duration: 0.75, ease: "power2.out"}}, 0.35);
    {p_js}
    tl.to("#scene_11-stage", {{opacity: 0, duration: 0.8, ease: "power2.in"}}, {fade_out_at});
    window.__timelines["scene_11"] = tl;
  </script>
</template>
"""


def build_index_html() -> str:
    scene_hosts = []
    vo_nodes = []

    for sc in scenes:
        idx = sc["index"]
        cid = sc["id"]
        scene_hosts.append(
            f'      <div id="{cid}" class="clip" data-composition-id="{cid}" '
            f'data-composition-src="compositions/{cid}.html" '
            f'data-start="{sc["scene_start"]}" data-duration="{sc["scene_duration"]}" '
            f'data-track-index="1" data-track-kind="graphics" '
            f'data-width="1920" data-height="1080" style="z-index: {idx};"></div>'
        )
        vo_nodes.append(
            f'      <audio id="vo-{idx:02d}" class="clip" src="{sc["vo_file"]}" '
            f'data-start="{sc["vo_abs_start"]}" data-duration="{sc["vo_duration"]}" '
            f'data-volume="1.0" data-track-index="3"></audio>'
        )

    scene_hosts.append(
        f'      <div id="scene_11" class="clip" data-composition-id="scene_11" '
        f'data-composition-src="compositions/scene_11.html" '
        f'data-start="{story_duration}" data-duration="{colophon_duration}" '
        f'data-track-index="1" data-track-kind="graphics" '
        f'data-width="1920" data-height="1080" style="z-index: 11;"></div>'
    )

    sfx_events = [
        ("sfx-buzz-01",   "assets/audio/sfx_buzz.mp3",   round(scenes[0]["scene_start"] + 0.35, 2), 1.6, 0.24),
        ("sfx-buzz-02",   "assets/audio/sfx_buzz.mp3",   round(scenes[1]["scene_start"] + 0.20, 2), 1.6, 0.22),
        ("sfx-breeze-03", "assets/audio/sfx_breeze.mp3", round(scenes[2]["scene_start"] + 0.10, 2), 1.2, 0.22),
        ("sfx-buzz-06",   "assets/audio/sfx_buzz.mp3",   round(scenes[5]["scene_start"] + 0.25, 2), 1.6, 0.20),
        ("sfx-breeze-07", "assets/audio/sfx_breeze.mp3", round(scenes[6]["scene_start"] + 0.15, 2), 1.2, 0.20),
        ("sfx-breeze-09", "assets/audio/sfx_breeze.mp3", round(scenes[8]["scene_start"] + 0.15, 2), 1.2, 0.20),
        ("sfx-buzz-10",   "assets/audio/sfx_buzz.mp3",   round(scenes[9]["scene_start"] + 1.10, 2), 1.6, 0.22),
    ]
    sfx_nodes = [
        f'      <audio id="{sid}" class="clip" src="{src}" data-start="{st}" data-duration="{du}" data-volume="{vol}" data-track-index="5"></audio>'
        for sid, src, st, du, vol in sfx_events
    ]

    vars_json = json.dumps(
        [
            {"id": "filmTitle", "type": "string", "label": "Titre du film", "default": "L’abeille voyageuse"},
            {"id": "filmSubtitle", "type": "string", "label": "Sous-titre", "default": "Une petite abeille, de grandes aventures !"},
        ],
        ensure_ascii=False,
    )

    return f"""<!DOCTYPE html>
<html lang="fr" data-composition-variables='{vars_json}'>
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1920, height=1080" />
    <title>L'abeille voyageuse — Dessin animé</title>
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <script src="assets/cartoonStage.js"></script>
    <script src="assets/actorFlight.js"></script>
    <style>
      * {{ box-sizing: border-box; margin: 0; padding: 0; }}
      html, body {{
        width: 1920px;
        height: 1080px;
        overflow: hidden;
        background: #1a1410;
      }}
      #root {{
        position: relative;
        width: 1920px;
        height: 1080px;
        overflow: hidden;
        background: #1a1410;
      }}
    </style>
  </head>
  <body>
    <div
      id="root"
      data-composition-id="main"
      data-start="0"
      data-duration="{total_duration}"
      data-width="1920"
      data-height="1080"
    >
      <!-- Piste 1 : Les 11 scènes multicouches (décors WebGL2 + acteurs volants libres + générique) -->
{chr(10).join(scene_hosts)}

      <!-- Piste 2 : Sous-titres conteur synchronisés -->
      <div
        id="captions"
        class="clip"
        data-composition-id="captions"
        data-composition-src="compositions/captions.html"
        data-start="0"
        data-duration="{story_duration}"
        data-track-index="2"
        data-track-kind="captions"
        data-width="1920"
        data-height="1080"
        style="z-index: 30;"
      ></div>

      <!-- Piste 3 : Voix off conteuse en français -->
{chr(10).join(vo_nodes)}

      <!-- Piste 4 : Musique joyeuse de prairie (Kevin MacLeod - Carefree, CC BY 4.0) -->
      <audio
        id="bgm-meadow"
        class="clip"
        src="assets/audio/bgm_meadow.mp3"
        data-start="0"
        data-duration="{total_duration}"
        data-volume="0.14"
        data-fade-in="1.5"
        data-fade-out="3.5"
        data-track-index="4"
      ></audio>

      <!-- Piste 5 : Bruitages (bourdonnement de Lili & brise de prairie) -->
{chr(10).join(sfx_nodes)}
    </div>

    <script>
      window.__timelines = window.__timelines || {{}};
      window.__timelines["main"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>
"""


for sc in scenes:
    out_file = COMP_DIR / f"{sc['id']}.html"
    out_file.write_text(build_scene_html(sc), encoding="utf-8")

(COMP_DIR / "scene_11.html").write_text(build_colophon_scene_html(), encoding="utf-8")
(COMP_DIR / "captions.html").write_text(build_captions_html(), encoding="utf-8")
(PROJECT_DIR / "index.html").write_text(build_index_html(), encoding="utf-8")
print(f"Built full free-roaming 2D cartoon film: 11 scenes, 6 animated actors, dynamic pollen trails ({total_duration}s)")
