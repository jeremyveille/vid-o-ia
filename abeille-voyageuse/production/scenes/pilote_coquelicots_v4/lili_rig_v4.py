"""
lili_rig_v4.py — True Multi-Part Articulated 2D Animation Rig for Canonical Lili l'Abeille.

Keeps 100% canonical identity (zero human-child drift, zero hat/proportion alteration) while
turning static HD RGBA sprites (lili_pollen, lili_fly) into a LIVING, expressive 2D character:
  - Surgically separated upper & lower translucent wings (independent phase + motion blur trail!)
  - Surgically separated curved left & right antennae (spring-damped follow-through + emotion perk!)
  - Articulated eyes: gaze pupil tracking (dx, dy), eye widen (awe!), eyelids (blink + blissful closed ^ ^),
    and expressive eyebrow shift/tilt (12 canonical expressions!)
  - 6 hand-inked French lip-sync viseme mouth shapes matched to Lili's exact warm-brown #342318 ink & face palette
  - Secondary body breathing, squash & stretch, slight acceleration banking, dynamic sun rim-light & flower bounce light!
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[3]  # abeille-voyageuse/
REFS_DIR = Path(__file__).resolve().parent / "refs"
REFS_DIR.mkdir(parents=True, exist_ok=True)


# Exact anatomical specs verified from grid_lili_pollen.png & grid_lili_fly.png
RIG_SPECS = {
    "pollen": {
        "src": ROOT / "assets" / "pilot_ch06" / "lili_pollen_hd_talk.png",
        "upper_wing_poly": [(0, 180), (315, 195), (345, 390), (260, 560), (0, 555)],
        "upper_hinge": (305, 425),
        "lower_wing_poly": [(0, 555), (275, 555), (410, 690), (390, 845), (0, 845)],
        "lower_hinge": (355, 680),
        "ant_l_poly": [(565, 295), (555, 160), (630, 0), (800, 0), (770, 105), (625, 200), (618, 295)],
        "ant_l_pivot": (592, 285),
        "ant_r_poly": [(878, 240), (925, 120), (1055, 65), (1180, 95), (1185, 210), (1030, 215), (928, 255)],
        "ant_r_pivot": (895, 242),
        "eye_l": {"cx": 635, "cy": 592, "rx": 76, "ry": 90, "brow": (612, 466), "brow_w": 56},
        "eye_r": {"cx": 910, "cy": 576, "rx": 57, "ry": 78, "brow": (878, 458), "brow_w": 46},
        "mouth": {"cx": 776, "cy": 712, "rx": 66, "ry": 64},
        "feet_y": 1228,
        "feet_x": 380,
        "face_color": (250, 212, 92),
        "face_shadow": (240, 186, 62),
        "cheek_l": (568, 696),
        "cheek_r": (956, 670),
    },
    "fly": {
        "src": ROOT / "assets" / "anime_2d" / "lili_fly_hd_talk.png",
        "upper_wing_poly": [(0, 125), (295, 145), (320, 355), (245, 515), (0, 520)],
        "upper_hinge": (298, 355),
        "lower_wing_poly": [(0, 540), (275, 550), (345, 665), (315, 810), (0, 810)],
        "lower_hinge": (305, 650),
        "ant_l_poly": [(685, 260), (690, 120), (775, 0), (960, 0), (935, 115), (765, 185), (735, 260)],
        "ant_l_pivot": (708, 250),
        "ant_r_poly": [(945, 240), (1000, 120), (1120, 75), (1200, 110), (1200, 225), (1065, 225), (975, 255)],
        "ant_r_pivot": (960, 242),
        "eye_l": {"cx": 660, "cy": 562, "rx": 78, "ry": 92, "brow": (642, 434), "brow_w": 56},
        "eye_r": {"cx": 922, "cy": 548, "rx": 58, "ry": 82, "brow": (908, 424), "brow_w": 46},
        "mouth": {"cx": 802, "cy": 692, "rx": 64, "ry": 64},
        "feet_y": 1228,
        "feet_x": 355,
        "face_color": (251, 211, 88),
        "face_shadow": (239, 184, 58),
        "cheek_l": (568, 675),
        "cheek_r": (972, 650),
    },
}

# Canonical warm ink & palette (RGB uint8)
INK_BROWN = (52, 35, 24, 255)
MOUTH_DARK = (112, 42, 34, 255)
TONGUE_PINK = (236, 134, 140, 255)
IRIS_DARK = (46, 26, 16, 255)
IRIS_WARM = (128, 72, 38, 255)
IRIS_GLOW = (176, 108, 56, 255)


@dataclass
class LiliState:
    pose: str = "pollen"              # "pollen" | "fly"
    viseme: str = "closed_smile"      # closed_smile | soft_a | open_e | round_o | wide_laugh | closed_m
    gaze_x: float = 0.0               # -1..+1
    gaze_y: float = 0.0               # -1..+1
    eye_scale: float = 1.0            # >1.0 awe widen, <1.0 squint
    blink: float = 0.0                # 0=open, 1=closed, 2=happy curved ^ ^
    brow_lift: float = 0.0            # px normalized (-1..+1)
    brow_tilt: float = 0.0            # -1 sad/worried, +1 curious/happy
    wing_up_deg: float = 0.0          # independent upper wing angle
    wing_lo_deg: float = 0.0          # independent lower wing angle
    wing_blur: float = 0.0            # 0..1 motion blur ghost on fast wingbeats
    ant_l_deg: float = 0.0            # independent left antenna spring lag
    ant_r_deg: float = 0.0            # independent right antenna spring lag
    breath: float = 0.0               # -1..+1 subtle thorax expansion
    blush: float = 0.0                # 0..1 extra rosy joy/tenderness
    facing: float = 1.0               # +1 right, -1 left
    body_tilt_deg: float = 0.0        # velocity banking / head tilt
    squash_y: float = 1.0             # subtle squash & stretch
    rim_strength: float = 0.0         # warm sunlit rim light
    rim_color: tuple[float, float, float] = (1.0, 0.92, 0.68)
    bounce_strength: float = 0.0      # colored bounce light from flower field below
    bounce_color: tuple[float, float, float] = (0.94, 0.34, 0.24)
    scale_px: float = 380.0


EXPRESSIONS = {
    "neutre":       dict(viseme="closed_m",     gaze_x=0.0,  gaze_y=0.0,  eye_scale=1.00, blink=0.0, brow_lift=0.0,  brow_tilt=0.0,  ant_l_deg=0,   ant_r_deg=0,   blush=0.0),
    "souriante":    dict(viseme="closed_smile", gaze_x=0.1,  gaze_y=0.0,  eye_scale=1.02, blink=0.0, brow_lift=0.25, brow_tilt=0.2,  ant_l_deg=3,   ant_r_deg=3,   blush=0.15),
    "joyeuse":      dict(viseme="wide_laugh",   gaze_x=0.1,  gaze_y=-0.1, eye_scale=1.06, blink=0.0, brow_lift=0.65, brow_tilt=0.3,  ant_l_deg=9,   ant_r_deg=11,  blush=0.45),
    "surprise":     dict(viseme="round_o",      gaze_x=0.0,  gaze_y=-0.1, eye_scale=1.18, blink=0.0, brow_lift=1.0,  brow_tilt=0.0,  ant_l_deg=-12, ant_r_deg=14,  blush=0.1),
    "emerveillee":  dict(viseme="round_o",      gaze_x=0.15, gaze_y=-0.15,eye_scale=1.20, blink=0.0, brow_lift=0.95, brow_tilt=0.15, ant_l_deg=-10, ant_r_deg=12,  blush=0.50),
    "curieuse":     dict(viseme="closed_smile", gaze_x=0.55, gaze_y=0.10, eye_scale=1.06, blink=0.0, brow_lift=0.45, brow_tilt=0.55, ant_l_deg=8,   ant_r_deg=-6,  blush=0.15),
    "rieuse":       dict(viseme="wide_laugh",   gaze_x=0.0,  gaze_y=0.0,  eye_scale=1.00, blink=2.0, brow_lift=0.70, brow_tilt=0.25, ant_l_deg=12,  ant_r_deg=14,  blush=0.65),
    "concentree":   dict(viseme="closed_m",     gaze_x=0.25, gaze_y=0.55, eye_scale=0.94, blink=0.0, brow_lift=-0.35,brow_tilt=-0.3, ant_l_deg=6,   ant_r_deg=8,   blush=0.0),
    "attendrie":    dict(viseme="closed_smile", gaze_x=0.2,  gaze_y=0.1,  eye_scale=1.04, blink=0.0, brow_lift=0.35, brow_tilt=-0.45,ant_l_deg=-6,  ant_r_deg=-6,  blush=0.65),
    "inquiete":     dict(viseme="round_o",      gaze_x=-0.35,gaze_y=0.2,  eye_scale=1.05, blink=0.0, brow_lift=0.15, brow_tilt=-0.85,ant_l_deg=-16, ant_r_deg=-18, blush=0.0),
    "rassuree":     dict(viseme="soft_a",       gaze_x=0.1,  gaze_y=0.05, eye_scale=1.02, blink=1.0, brow_lift=0.30, brow_tilt=-0.25,ant_l_deg=-4,  ant_r_deg=-4,  blush=0.35),
    "contemplative":dict(viseme="closed_smile", gaze_x=0.45, gaze_y=-0.25,eye_scale=1.00, blink=0.0, brow_lift=0.20, brow_tilt=0.05, ant_l_deg=-5,  ant_r_deg=-7,  blush=0.25),
}


def _poly_mask(shape: tuple[int, int], pts: list[tuple[int, int]], feather: int = 9) -> np.ndarray:
    m = np.zeros(shape, dtype=np.float32)
    cv2.fillPoly(m, [np.array(pts, dtype=np.int32)], 1.0)
    if feather > 0:
        m = cv2.GaussianBlur(m, (feather | 1, feather | 1), feather * 0.35)
    return m


def _rotate_layer_around_pivot(rgba: np.ndarray, pivot: tuple[float, float], angle_deg: float) -> np.ndarray:
    if abs(angle_deg) < 0.05:
        return rgba
    h, w = rgba.shape[:2]
    M = cv2.getRotationMatrix2D(pivot, angle_deg, 1.0)
    return cv2.warpAffine(rgba, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))


def _alpha_over(dst: np.ndarray, src: np.ndarray) -> np.ndarray:
    sa = src[:, :, 3:4]
    da = dst[:, :, 3:4]
    out_a = np.clip(sa + da * (1.0 - sa), 0.0, 1.0)
    denom = np.maximum(out_a, 1e-5)
    out_rgb = (src[:, :, :3] * sa + dst[:, :, :3] * da * (1.0 - sa)) / denom
    return np.concatenate([out_rgb, out_a], axis=2)


class LiliRigV4:
    """Decomposed canonical Lili sprite with independent wings, antennae, eyes, brows & French visemes."""

    def __init__(self, key: str):
        self.key = key
        self.spec = RIG_SPECS[key]
        raw = Image.open(self.spec["src"]).convert("RGBA")
        arr = np.array(raw)
        ys, xs = np.where(arr[:, :, 3] > 20)
        self.crop_box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
        x0, y0, x1, y1 = self.crop_box
        cropped = arr[y0:y1, x0:x1].astype(np.float32) / 255.0
        self.h, self.w = cropped.shape[:2]

        # Extract independent upper & lower translucent wings + cleanly erase from body!
        uw_m = _poly_mask((self.h, self.w), self.spec["upper_wing_poly"], feather=7)
        lw_m = _poly_mask((self.h, self.w), self.spec["lower_wing_poly"], feather=7)
        # Wing pixels are bright, cool/low-sat translucent opalescent + their thin outer dark edge line!
        r, g, b, a = cropped[:, :, 0], cropped[:, :, 1], cropped[:, :, 2], cropped[:, :, 3]
        bright_cool = np.clip(((b + g) * 0.5 - r * 0.52) / 0.24, 0.0, 1.0)
        lum = (r + g + b) / 3.0
        # Inside wing polygon, protect the golden straw hat, pink flower & brown leather backpack!
        pink_flower = np.clip((r - g - 0.14) / 0.14, 0.0, 1.0)
        warm_solid = np.clip((r - b - 0.12) / 0.16, 0.0, 1.0)
        hat_protect = np.clip(np.maximum(warm_solid, pink_flower) * (a > 0.72).astype(np.float32), 0.0, 1.0)
        hat_protect = cv2.dilate(hat_protect, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))

        wing_interior = ((lum > 0.48) | ((b >= r - 0.06) & (lum > 0.14))).astype(np.float32)
        uw_mask = np.clip(uw_m * np.maximum(wing_interior, bright_cool) * (a > 0.06).astype(np.float32), 0.0, 1.0)
        lw_mask = np.clip(lw_m * np.maximum(wing_interior, bright_cool) * (a > 0.06).astype(np.float32), 0.0, 1.0)
        # Slightly expand erase mask for crisp outer wing stroke (zero ghost ring on body!)
        uw_erase = np.clip(cv2.dilate(uw_mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))) * uw_m * (1.0 - hat_protect), 0.0, 1.0)
        lw_erase = np.clip(cv2.dilate(lw_mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))) * lw_m * (1.0 - hat_protect), 0.0, 1.0)
        uw_mask = np.clip(uw_mask * (1.0 - hat_protect), 0.0, 1.0)
        lw_mask = np.clip(lw_mask * (1.0 - hat_protect), 0.0, 1.0)

        self.wing_upper = cropped.copy()
        self.wing_upper[:, :, 3] *= uw_mask
        self.wing_lower = cropped.copy()
        self.wing_lower[:, :, 3] *= lw_mask

        # Extract independent left & right curved antennae (dark brown strokes above the hat!)
        al_m = _poly_mask((self.h, self.w), self.spec["ant_l_poly"], feather=5)
        ar_m = _poly_mask((self.h, self.w), self.spec["ant_r_poly"], feather=5)
        dark_stroke = np.clip((0.58 - lum) / 0.22, 0.0, 1.0)
        yy = np.arange(self.h, dtype=np.float32)[:, None]
        al_above = np.clip((self.spec["ant_l_pivot"][1] + 5 - yy) / 10.0, 0.0, 1.0)
        ar_above = np.clip((self.spec["ant_r_pivot"][1] + 5 - yy) / 10.0, 0.0, 1.0)
        al_mask = al_m * dark_stroke * (a > 0.15).astype(np.float32) * al_above
        ar_mask = ar_m * dark_stroke * (a > 0.15).astype(np.float32) * ar_above
        # Clean extra halo around extracted antennae (zero faint residue against bright sky!)
        al_erase = np.clip(cv2.dilate(al_mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13))) * al_m * al_above, 0.0, 1.0)
        ar_erase = np.clip(cv2.dilate(ar_mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13))) * ar_m * ar_above, 0.0, 1.0)

        self.ant_left = cropped.copy()
        self.ant_left[:, :, 3] *= al_mask
        self.ant_right = cropped.copy()
        self.ant_right[:, :, 3] *= ar_mask

        # Clean base body = erase extracted wing & antenna pixels + their thin edge halos (ZERO ghost duplicates!)
        self.body_base = cropped.copy()
        erase = np.clip(uw_erase + lw_erase + al_erase + ar_erase, 0.0, 1.0)
        self.body_base[:, :, 3] *= (1.0 - erase)

        # Precompute a clean warm-yellow face skin canvas over eyes, brows & mouth so we can animate them freely!
        self.body_blank_face = self._make_blank_face(self.body_base)

        # Precompute mouth viseme & eye/brow coordinates for fast drawing
        self.body_rim_mask = self._compute_rim_mask(self.body_base[:, :, 3])

    def _make_blank_face(self, body: np.ndarray) -> np.ndarray:
        """Gently replace ONLY the original eyes, eyebrows, and mouth with smooth shaded warm-yellow fur."""
        out = body.copy()
        fc = np.array(self.spec["face_color"], dtype=np.float32) / 255.0
        fs = np.array(self.spec["face_shadow"], dtype=np.float32) / 255.0
        # Paint feathered warm patch over each eye, eyebrow, and mouth box
        for eye_k in ("eye_l", "eye_r"):
            e = self.spec[eye_k]
            m = np.zeros((self.h, self.w), dtype=np.float32)
            # Generous downward clearance so zero original eye-outline rim remains on fly OR pollen!
            cv2.ellipse(m, (e["cx"], e["cy"] + 10), (e["rx"] + 26, e["ry"] + 34), 0, 0, 360, 1.0, -1)
            cv2.ellipse(m, e["brow"], (e["brow_w"] + 22, 36), 0, 0, 360, 1.0, -1)
            m = cv2.GaussianBlur(m, (23, 23), 6.5)[:, :, None]
            yy = np.linspace(0.0, 1.0, self.h, dtype=np.float32)[:, None, None]
            grad = fc * (1.0 - 0.14 * yy) + fs * (0.14 * yy)
            out[:, :, :3] = out[:, :, :3] * (1.0 - m) + grad * m
        # Clean mouth region
        mt = self.spec["mouth"]
        mm = np.zeros((self.h, self.w), dtype=np.float32)
        cv2.ellipse(mm, (mt["cx"], mt["cy"] + 6), (mt["rx"] + 28, mt["ry"] + 26), 0, 0, 360, 1.0, -1)
        mm = cv2.GaussianBlur(mm, (21, 21), 6.0)[:, :, None]
        out[:, :, :3] = out[:, :, :3] * (1.0 - mm) + fc * mm
        return out

    def _compute_rim_mask(self, alpha: np.ndarray) -> np.ndarray:
        """Compute clean sunlit edge rim mask on the upper-left/front silhouette (no sticker look!)."""
        a_u8 = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17))
        eroded = cv2.erode(a_u8, kernel, iterations=1).astype(np.float32) / 255.0
        edge = np.clip((alpha - eroded) * 1.4, 0.0, 1.0)
        # Directional bias: warm upper rim light (sun from top-right/top-left)
        yy = np.linspace(1.0, 0.12, self.h, dtype=np.float32)[:, None]
        return cv2.GaussianBlur(edge * yy, (11, 11), 3.0)

    def _draw_face(self, state: LiliState) -> np.ndarray:
        """Paint crisp hand-inked articulated eyes, pupils, highlights, eyelids, brows & French viseme on PIL RGBA."""
        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        dr = ImageDraw.Draw(layer)
        fc = (*self.spec["face_color"], 255)

        # Extra rosy blush on joy/tenderness/laugh
        if state.blush > 0.05:
            ba = int(min(130, 125 * state.blush))
            for ck in ("cheek_l", "cheek_r"):
                cx, cy = self.spec[ck]
                dr.ellipse([cx - 56, cy - 34, cx + 56, cy + 34], fill=(242, 118, 126, ba))

        # --- EYES & EYEBROWS ---
        for eye_k, side in [("eye_l", -1), ("eye_r", 1)]:
            e = self.spec[eye_k]
            cx, cy = e["cx"], e["cy"]
            rx = int(round(e["rx"] * state.eye_scale))
            ry = int(round(e["ry"] * state.eye_scale))
            px = cx + int(round(state.gaze_x * rx * 0.24))
            py = cy + int(round(state.gaze_y * ry * 0.22))

            if state.blink >= 1.5:
                # Blissful / laughing curved smiling eyes ^ ^
                dr.arc([cx - rx, cy - int(ry * 0.45), cx + rx, cy + int(ry * 0.72)], start=195, end=345, fill=INK_BROWN, width=14)
                dr.arc([cx - rx - 6, cy - int(ry * 0.30), cx - rx + 18, cy + int(ry * 0.05)], start=130, end=230, fill=INK_BROWN, width=7)
            elif state.blink >= 0.85:
                # Soft peaceful closed eyelids (blinking / deep satisfaction!)
                dr.arc([cx - rx, cy - int(ry * 0.12), cx + rx, cy + int(ry * 0.65)], start=12, end=168, fill=INK_BROWN, width=13)
                # Delicate cute tiny eyelashes at outer edge
                ex_end = cx + (rx if side > 0 else -rx)
                dr.line([ex_end, cy + 18, ex_end + side * 16, cy + 8], fill=INK_BROWN, width=7)
            else:
                # Big glossy expressive Ghibli/chibi eyes with shifting pupil & dual catchlights!
                dr.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=INK_BROWN)
                # Warm lower iris crescent tracking gaze slightly
                irx, iry = int(rx * 0.80), int(ry * 0.82)
                dr.ellipse([px - irx, py - int(iry * 0.65), px + irx, py + iry], fill=IRIS_WARM)
                # Rich dark pupil core tracking gaze
                prx, pry = int(rx * 0.56), int(ry * 0.58)
                dr.ellipse([px - prx, py - pry, px + prx, py + pry], fill=IRIS_DARK)
                # Luminous golden-amber lower bounce inside eye
                dr.arc([px - int(rx * 0.68), py - int(ry * 0.10), px + int(rx * 0.68), py + int(ry * 0.82)], start=20, end=160, fill=IRIS_GLOW, width=11)
                # Upper main glossy specular catchlight + tiny lower sparkle (moves subtly with gaze!)
                hl_r = int(rx * 0.30)
                hx, hy = px - int(rx * 0.20), py - int(ry * 0.34)
                dr.ellipse([hx - hl_r, hy - hl_r, hx + hl_r, hy + hl_r], fill=(255, 255, 255, 255))
                hl2 = max(6, int(rx * 0.12))
                dr.ellipse([px + int(rx * 0.26) - hl2, py + int(ry * 0.24) - hl2, px + int(rx * 0.26) + hl2, py + int(ry * 0.24) + hl2], fill=(255, 255, 255, 235))
                # Soft upper eyelash thickening + cute wing flick
                dr.arc([cx - rx - 4, cy - ry - 4, cx + rx + 4, cy + ry], start=192, end=348, fill=INK_BROWN, width=10)
                if side > 0:
                    dr.line([cx + rx - 6, cy - int(ry * 0.38), cx + rx + 18, cy - int(ry * 0.58)], fill=INK_BROWN, width=8)
                # Partial blink upper lid drop (0 < blink < 0.85)
                if state.blink > 0.08:
                    lid_h = int(ry * 2.0 * state.blink)
                    dr.rectangle([cx - rx - 6, cy - ry - 6, cx + rx + 6, cy - ry + lid_h], fill=fc)
                    dr.line([cx - rx, cy - ry + lid_h, cx + rx, cy - ry + lid_h], fill=INK_BROWN, width=10)

            # Articulated smooth curved eyebrow (quadratic Bezier, zero pointy peak!)
            bx, by = e["brow"]
            bw = e["brow_w"]
            by_off = -state.brow_lift * 24.0
            t_px = state.brow_tilt * 15.0 * (-side)
            x0, y0 = bx - bw * 0.52, by + by_off - t_px
            x2, y2 = bx + bw * 0.52, by + by_off + t_px
            x1, y1 = bx, (y0 + y2) * 0.5 - 18.0
            pts = []
            for k in range(13):
                u = k / 12.0
                pu_x = (1 - u) ** 2 * x0 + 2 * (1 - u) * u * x1 + u ** 2 * x2
                pu_y = (1 - u) ** 2 * y0 + 2 * (1 - u) * u * y1 + u ** 2 * y2
                pts.append((pu_x, pu_y))
            dr.line(pts, fill=INK_BROWN, width=11, joint="curve")
            for end_pt in (pts[0], pts[-1]):
                dr.ellipse([end_pt[0] - 5, end_pt[1] - 5, end_pt[0] + 5, end_pt[1] + 5], fill=INK_BROWN)

        # --- 6 ARTICULATED FRENCH LIP-SYNC VISEMES ---
        mt = self.spec["mouth"]
        mx, my = mt["cx"], mt["cy"]
        v = state.viseme
        if v == "closed_m":
            dr.arc([mx - 36, my - 18, mx + 36, my + 16], start=15, end=165, fill=INK_BROWN, width=9)
        elif v == "closed_smile":
            dr.arc([mx - 48, my - 30, mx + 48, my + 24], start=12, end=168, fill=INK_BROWN, width=10)
        elif v == "soft_a":
            dr.chord([mx - 36, my - 22, mx + 36, my + 28], start=0, end=180, fill=MOUTH_DARK, outline=INK_BROWN, width=8)
            dr.chord([mx - 24, my + 2, mx + 24, my + 26], start=0, end=180, fill=TONGUE_PINK)
        elif v == "open_e":
            # Soft clean curved French E / AI / É vowel
            dr.chord([mx - 48, my - 26, mx + 48, my + 38], start=0, end=180, fill=MOUTH_DARK, outline=INK_BROWN, width=9)
            dr.chord([mx - 30, my + 10, mx + 30, my + 34], start=0, end=180, fill=TONGUE_PINK)
            dr.arc([mx - 48, my - 22, mx + 48, my + 4], start=10, end=170, fill=INK_BROWN, width=9)
        elif v == "round_o":
            dr.ellipse([mx - 28, my - 18, mx + 28, my + 34], fill=MOUTH_DARK, outline=INK_BROWN, width=9)
            dr.ellipse([mx - 18, my + 8, mx + 18, my + 30], fill=TONGUE_PINK)
        elif v == "wide_laugh":
            dr.chord([mx - 58, my - 34, mx + 58, my + 56], start=0, end=180, fill=MOUTH_DARK, outline=INK_BROWN, width=9)
            dr.ellipse([mx - 34, my + 12, mx + 34, my + 52], fill=TONGUE_PINK)
            dr.arc([mx - 58, my - 24, mx + 58, my + 4], start=10, end=170, fill=INK_BROWN, width=9)

        return np.array(layer, dtype=np.float32) / 255.0

    def render_rgba(self, state: LiliState) -> np.ndarray:
        """Render complete articulated Lili RGBA at native HD resolution."""
        canvas = np.zeros((self.h, self.w, 4), dtype=np.float32)

        # 1. Independently flapping lower & upper wings (with motion-blur trail on rapid beats!)
        lo_w = _rotate_layer_around_pivot(self.wing_lower, self.spec["lower_hinge"], state.wing_lo_deg)
        up_w = _rotate_layer_around_pivot(self.wing_upper, self.spec["upper_hinge"], state.wing_up_deg)
        if state.wing_blur > 0.08:
            ghost = _rotate_layer_around_pivot(self.wing_upper, self.spec["upper_hinge"], state.wing_up_deg - 16.0)
            ghost[:, :, 3] *= (0.38 * state.wing_blur)
            canvas = _alpha_over(canvas, ghost)
        canvas = _alpha_over(canvas, lo_w)
        canvas = _alpha_over(canvas, up_w)

        # 2. Body + Blanked clean face + Articulated face overlay
        face_layer = self._draw_face(state)
        body_comp = _alpha_over(self.body_blank_face, face_layer)
        # Keep original clean body alpha silhouette!
        body_comp[:, :, 3] = self.body_base[:, :, 3]
        canvas = _alpha_over(canvas, body_comp)

        # 3. Independently spring-damped curved antennae (above body/hat!)
        al = _rotate_layer_around_pivot(self.ant_left, self.spec["ant_l_pivot"], state.ant_l_deg)
        ar = _rotate_layer_around_pivot(self.ant_right, self.spec["ant_r_pivot"], state.ant_r_deg)
        canvas = _alpha_over(canvas, al)
        canvas = _alpha_over(canvas, ar)

        # 4. Atmospheric lighting integration (eliminates pasted sticker look!)
        if state.rim_strength > 0.01:
            rc = np.array(state.rim_color, dtype=np.float32)
            rm = (self.body_rim_mask * state.rim_strength * canvas[:, :, 3])[:, :, None]
            canvas[:, :, :3] = np.clip(canvas[:, :, :3] + rm * rc, 0.0, 1.0)
        if state.bounce_strength > 0.01:
            bc = np.array(state.bounce_color, dtype=np.float32)
            yy = np.linspace(0.0, 1.0, self.h, dtype=np.float32)
            bm = (np.clip((yy - 0.52) / 0.48, 0.0, 1.0) * state.bounce_strength)[:, None, None] * canvas[:, :, 3:4]
            canvas[:, :, :3] = np.clip(canvas[:, :, :3] * (1.0 - bm * 0.45) + bc * (bm * 0.45), 0.0, 1.0)

        return canvas

    def composite_onto(self, bg_rgb: np.ndarray, state: LiliState, cx: float, cy: float, foot_anchor: bool = False) -> None:
        """Composite articulated Lili cleanly onto 1080p float32 RGB canvas using tight ROI warp (5x faster!)."""
        rgba = self.render_rgba(state)
        h, w = rgba.shape[:2]
        scale = state.scale_px / max(1.0, float(w))
        sy = scale * state.squash_y * (1.0 + 0.018 * state.breath)
        sx = (scale / max(0.75, math.sqrt(state.squash_y))) * (1.0 - 0.010 * state.breath) * state.facing

        eff_angle = state.body_tilt_deg if state.facing >= 0 else -state.body_tilt_deg
        rad = math.radians(eff_angle)
        cos_a, sin_a = math.cos(rad), math.sin(rad)

        if foot_anchor:
            px, py = float(self.spec["feet_x"]), float(self.spec["feet_y"])
        else:
            px, py = w * 0.5, h * 0.5

        a = cos_a * sx
        b = -sin_a * sy
        c = sin_a * sx
        d = cos_a * sy
        tx = cx - (a * px + b * py)
        ty = cy - (c * px + d * py)

        # Compute tight destination bounding box so we never warp empty full-HD pixels!
        corners = np.array([[0, 0], [w, 0], [w, h], [0, h]], dtype=np.float32)
        dx = a * corners[:, 0] + b * corners[:, 1] + tx
        dy = c * corners[:, 0] + d * corners[:, 1] + ty
        bh, bw = bg_rgb.shape[:2]
        x0 = max(0, int(math.floor(dx.min())) - 2)
        y0 = max(0, int(math.floor(dy.min())) - 2)
        x1 = min(bw, int(math.ceil(dx.max())) + 3)
        y1 = min(bh, int(math.ceil(dy.max())) + 3)
        if x1 <= x0 or y1 <= y0:
            return
        M_roi = np.array([[a, b, tx - x0], [c, d, ty - y0]], dtype=np.float32)
        warped = cv2.warpAffine(rgba, M_roi, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
        alpha = warped[:, :, 3:4]
        roi = bg_rgb[y0:y1, x0:x1]
        bg_rgb[y0:y1, x0:x1] = roi * (1.0 - alpha) + warped[:, :, :3] * alpha


def build_reference_sheets(rig_pollen: LiliRigV4, rig_fly: LiliRigV4) -> tuple[Path, Path]:
    """Generate publication-grade 12-Expression Sheet + Pose & Viseme Reference Board."""
    from PIL import ImageFont

    def fnt(sz: int, bold: bool = False):
        for p in ["C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf"]:
            if Path(p).exists():
                return ImageFont.truetype(p, sz)
        return ImageFont.load_default()

    # 1. 12-Expression Sheet (4x3 grid) + 6 French Visemes Strip
    cw, ch = 460, 480
    W_s, H_s = 4 * cw + 60, 3 * ch + 380
    sheet = Image.new("RGB", (W_s, H_s), (249, 243, 229))
    dr = ImageDraw.Draw(sheet)
    dr.rectangle([0, 0, W_s, 108], fill=(58, 40, 26))
    dr.text((40, 20), "PLANCHE D'EXPRESSIONS ARTICULÉES — LILI V4 (12 ÉMOTIONS + 6 VISÈMES FR)", font=fnt(36, True), fill=(255, 244, 212))
    dr.text((40, 68), "Rig modulaire canonique : yeux/pupilles mobiles, paupières, sourcils, antennes sur ressort, ailes indépendantes, bouche française", font=fnt(20), fill=(232, 208, 168))

    expr_items = list(EXPRESSIONS.items())
    for i, (ename, cfg) in enumerate(expr_items):
        c, r = i % 4, i // 4
        x0 = 30 + c * cw
        y0 = 132 + r * ch
        dr.rounded_rectangle([x0 + 8, y0 + 8, x0 + cw - 8, y0 + ch - 8], radius=16, fill=(255, 252, 245), outline=(188, 158, 122), width=2)
        st = LiliState(pose="pollen", wing_up_deg=8, wing_lo_deg=-6, **cfg)
        rgba = rig_pollen.render_rgba(st)
        # Zoom onto Lili's expressive upper body & face
        face_crop = rgba[40:980, 140:1140]
        im = Image.fromarray((np.clip(face_crop, 0, 1) * 255).astype(np.uint8), mode="RGBA")
        im = im.resize((cw - 48, cw - 68), Image.Resampling.LANCZOS)
        tile = Image.new("RGB", im.size, (244, 238, 224))
        tile.paste(im, (0, 0), im)
        sheet.paste(tile, (x0 + 24, y0 + 22))
        dr.text((x0 + 24, y0 + ch - 50), ename.upper(), font=fnt(24, True), fill=(62, 42, 26))

    # Bottom row: 6 French Lip-Sync Visemes
    vy0 = 132 + 3 * ch + 18
    dr.text((40, vy0), "FORMES DE BOUCHE — SYNCHRONISATION LABIALE FRANÇAISE (6 VISÈMES)", font=fnt(26, True), fill=(62, 42, 26))
    visemes = [
        ("closed_m", "M / B / P"),
        ("closed_smile", "Sourire / pause"),
        ("soft_a", "A doux / É"),
        ("open_e", "E / AI / I"),
        ("round_o", "O / OU / Waouh"),
        ("wide_laugh", "Rire / Oh !"),
    ]
    vw = (W_s - 80) // 6
    for j, (vk, lbl) in enumerate(visemes):
        st = LiliState(pose="pollen", viseme=vk, eye_scale=1.02)
        rgba = rig_pollen.render_rgba(st)
        mc = rgba[540:830, 560:990]
        im = Image.fromarray((np.clip(mc, 0, 1) * 255).astype(np.uint8), mode="RGBA")
        im = im.resize((vw - 24, int((vw - 24) * 290 / 430)), Image.Resampling.LANCZOS)
        tile = Image.new("RGB", im.size, (250, 220, 118))
        tile.paste(im, (0, 0), im)
        vx0 = 40 + j * vw
        sheet.paste(tile, (vx0 + 6, vy0 + 48))
        dr.rectangle([vx0 + 6, vy0 + 48, vx0 + 6 + im.width, vy0 + 48 + im.height], outline=(160, 128, 92), width=2)
        dr.text((vx0 + 12, vy0 + 54 + im.height), lbl, font=fnt(19, True), fill=(64, 44, 28))

    expr_path = REFS_DIR / "planche_expressions_lili_v4.png"
    sheet.save(expr_path, optimize=True)

    # 2. Pose & Articulated Layers Sheet
    pw, ph = 460, 520
    Wp, Hp = 4 * pw + 60, 2 * ph + 160
    psheet = Image.new("RGB", (Wp, Hp), (249, 243, 229))
    pdr = ImageDraw.Draw(psheet)
    pdr.rectangle([0, 0, Wp, 108], fill=(58, 40, 26))
    pdr.text((40, 20), "PLANCHE DE POSES & COUCHES ARTICULÉES — LILI V4", font=fnt(36, True), fill=(255, 244, 212))
    pdr.text((40, 68), "Décomposition réelle : ailes indépendantes, antennes séparées, corps respirant, poses de vol/anticipation/dialogue/butinage", font=fnt(20), fill=(232, 208, 168))

    poses = [
        ("1. Anticipation départ", rig_fly, LiliState(pose="fly", viseme="closed_smile", wing_up_deg=-26, wing_lo_deg=-20, ant_l_deg=-14, ant_r_deg=-10, body_tilt_deg=-10, squash_y=0.92, gaze_x=0.6)),
        ("2. Envol dynamique", rig_fly, LiliState(pose="fly", viseme="wide_laugh", wing_up_deg=24, wing_lo_deg=18, wing_blur=0.9, ant_l_deg=-18, ant_r_deg=-20, body_tilt_deg=12, squash_y=1.06, gaze_x=0.5, gaze_y=-0.2)),
        ("3. Émerveillement (Waouh)", rig_pollen, LiliState(pose="pollen", viseme="round_o", eye_scale=1.20, brow_lift=1.0, wing_up_deg=6, wing_lo_deg=-4, ant_l_deg=-11, ant_r_deg=13, blush=0.55, rim_strength=0.65)),
        ("4. Dialogue tendre", rig_pollen, LiliState(pose="pollen", viseme="open_e", brow_lift=0.4, brow_tilt=-0.3, wing_up_deg=18, wing_lo_deg=-10, ant_l_deg=6, ant_r_deg=10, gaze_x=0.35, gaze_y=0.25, blush=0.45)),
        ("5. Atterrissage doux", rig_pollen, LiliState(pose="pollen", viseme="closed_smile", wing_up_deg=28, wing_lo_deg=20, ant_l_deg=-8, ant_r_deg=-10, body_tilt_deg=-8, squash_y=0.95, gaze_y=0.55)),
        ("6. Butinage satisfait", rig_pollen, LiliState(pose="pollen", viseme="closed_smile", blink=2.0, wing_up_deg=-18, wing_lo_deg=-12, ant_l_deg=4, ant_r_deg=4, squash_y=0.96, blush=0.60, bounce_strength=0.55)),
        ("Couche: Ailes seules", None, "wings"),
        ("Couche: Antennes + Corps", None, "parts"),
    ]
    for i, (lbl, rig, st) in enumerate(poses):
        c, r = i % 4, i // 4
        x0 = 30 + c * pw
        y0 = 132 + r * ph
        pdr.rounded_rectangle([x0 + 8, y0 + 8, x0 + pw - 8, y0 + ph - 8], radius=16, fill=(255, 252, 245), outline=(188, 158, 122), width=2)
        if rig is not None:
            rgba = rig.render_rgba(st)
        elif st == "wings":
            rgba = _alpha_over(rig_pollen.wing_lower, rig_pollen.wing_upper)
        else:
            rgba = _alpha_over(rig_pollen.body_base, _alpha_over(rig_pollen.ant_left, rig_pollen.ant_right))
        im = Image.fromarray((np.clip(rgba, 0, 1) * 255).astype(np.uint8), mode="RGBA")
        s = min((pw - 56) / im.width, (ph - 96) / im.height)
        im = im.resize((int(im.width * s), int(im.height * s)), Image.Resampling.LANCZOS)
        tile = Image.new("RGB", (pw - 36, ph - 84), (242, 236, 224))
        tile.paste(im, ((tile.width - im.width) // 2, (tile.height - im.height) // 2), im)
        psheet.paste(tile, (x0 + 18, y0 + 18))
        pdr.text((x0 + 22, y0 + ph - 52), lbl, font=fnt(22, True), fill=(62, 42, 26))

    pose_path = REFS_DIR / "planche_poses_lili_v4.png"
    psheet.save(pose_path, optimize=True)
    return expr_path, pose_path


if __name__ == "__main__":
    rp = LiliRigV4("pollen")
    rf = LiliRigV4("fly")
    ep, pp = build_reference_sheets(rp, rf)
    print("Generated reference sheets:\n ", ep, "\n ", pp)
