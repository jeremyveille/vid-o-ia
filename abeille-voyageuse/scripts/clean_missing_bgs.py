"""
Build 100% seamless, zero-seam, zero-scrap character-free backgrounds bg_04, bg_05, and bg_10:
- bg_04: Pure clean sunlit meadow sky (bg_01 flipped + cropped sky/hills) with crisp organic foreground
         cutouts of the laughing tulips (bottom-left) and shy daisies (bottom-right) from scene_04.
- bg_05: Pure warm golden sunlit meadow sky with crisp organic foreground cutouts of the pink roses
         + jam jar (left) and the giant wise old sunflower (right) from scene_05.
- bg_10: Breathtaking golden-hour sunlit poppy/daisy/lavender valley derived seamlessly from bg_01
         with a warm golden sunrise color grade + glowing sun flare (zero seams, zero artifacts!).
"""
from pathlib import Path
import cv2
import numpy as np

PROJ = Path(r"C:\Users\jerem\vidéo ia\abeille-voyageuse")
SCENES = PROJ / "assets" / "scenes"
BGS = PROJ / "assets" / "bgs"


def load_bgr(p: Path):
    return cv2.imdecode(np.fromfile(str(p), dtype=np.uint8), cv2.IMREAD_COLOR)


def save_jpg(p: Path, img):
    ok, enc = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
    if ok:
        enc.tofile(str(p))


def grabcut_fg_onto_bg(src_img, dst_bg, fg_polys, sure_bg_polys=None, feather=19):
    """Use OpenCV GrabCut initialized with organic foreground polygons for crisp petal-hugging cutouts!"""
    h, w = src_img.shape[:2]
    # Run GrabCut at half-res for speed & clean edges
    sh, sw = h // 2, w // 2
    small = cv2.resize(src_img, (sw, sh), interpolation=cv2.INTER_AREA)
    gc_mask = np.full((sh, sw), cv2.GC_PR_BGD, dtype=np.uint8)
    # Mark definite background in center sky / Lili region
    if sure_bg_polys:
        for poly in sure_bg_polys:
            pts = np.array([[int(x * sw), int(y * sh)] for x, y in poly], dtype=np.int32)
            cv2.fillPoly(gc_mask, [pts], cv2.GC_BGD)
    # Mark probable foreground + core sure foreground
    for poly in fg_polys:
        pts = np.array([[int(x * sw), int(y * sh)] for x, y in poly], dtype=np.int32)
        cv2.fillPoly(gc_mask, [pts], cv2.GC_PR_FGD)
        # Eroded core as sure foreground
        core = np.zeros((sh, sw), dtype=np.uint8)
        cv2.fillPoly(core, [pts], 255)
        core = cv2.erode(core, np.ones((25, 25), np.uint8), iterations=1)
        gc_mask[core > 0] = cv2.GC_FGD

    bgdModel = np.zeros((1, 65), np.float64)
    fgdModel = np.zeros((1, 65), np.float64)
    cv2.grabCut(small, gc_mask, None, bgdModel, fgdModel, 4, cv2.GC_INIT_WITH_MASK)

    bin_mask = np.where((gc_mask == cv2.GC_FGD) | (gc_mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    # Keep only regions inside dilated fg_polys so nothing stray leaks from center
    allowed = np.zeros((sh, sw), dtype=np.uint8)
    for poly in fg_polys:
        pts = np.array([[int(x * sw), int(y * sh)] for x, y in poly], dtype=np.int32)
        cv2.fillPoly(allowed, [pts], 255)
    allowed = cv2.dilate(allowed, np.ones((15, 15), np.uint8), iterations=1)
    bin_mask = cv2.bitwise_and(bin_mask, allowed)

    full_mask = cv2.resize(bin_mask, (w, h), interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255.0
    k = feather if feather % 2 == 1 else feather + 1
    alpha = cv2.GaussianBlur(full_mask, (k, k), 0)[..., None]

    bg = cv2.resize(dst_bg, (w, h), interpolation=cv2.INTER_CUBIC)
    out = (src_img.astype(np.float32) * alpha + bg.astype(np.float32) * (1.0 - alpha)).astype(np.uint8)
    return out


bg01 = load_bgr(BGS / "bg_01.jpg")
bg01_flip = cv2.flip(bg01, 1)

# 1. bg_04: Clean flipped meadow sky + smooth curved foreground tulips (left) & shy daisies (right)
s04 = load_bgr(SCENES / "scene_04.jpg")
h, w = bg01_flip.shape[:2]
meadow_clean = cv2.resize(bg01_flip[0:int(h*0.92), int(w*0.18):w], (w, h), interpolation=cv2.INTER_CUBIC)
bg04 = grabcut_fg_onto_bg(
    s04,
    meadow_clean,
    fg_polys=[
        # Tightly hug ONLY the tulips themselves (exclude bright sky above tulips!)
        [(0.0, 0.48), (0.08, 0.42), (0.26, 0.39), (0.37, 0.52), (0.43, 0.64), (0.44, 1.0), (0.0, 1.0)],
        # Tightly hug ONLY the daisies (exclude Lili's leg at x=0.64,y=0.72!)
        [(0.59, 0.84), (0.69, 0.72), (0.76, 0.51), (0.94, 0.51), (1.0, 0.60), (1.0, 1.0), (0.58, 1.0)],
    ],
    sure_bg_polys=[
        [(0.34, 0.0), (0.76, 0.0), (0.76, 0.52), (0.68, 0.78), (0.43, 0.78), (0.34, 0.42)],
    ],
    feather=35,
)
save_jpg(BGS / "bg_04.jpg", bg04)

# 2. bg_05: Warm sunlit meadow + curved organic mask hugging roses/jam jar & giant sunflower petals (zero straight vertical edge!)
s05 = load_bgr(SCENES / "scene_05.jpg")
hills_warm = cv2.resize(bg01[0:int(h*0.88), 0:int(w*0.62)], (w, h), interpolation=cv2.INTER_CUBIC).astype(np.float32)
hills_warm[:, :, 0] *= 0.88
hills_warm[:, :, 1] *= 1.01
hills_warm[:, :, 2] *= 1.08
hills_warm = np.clip(hills_warm, 0, 255).astype(np.uint8)

bg05 = grabcut_fg_onto_bg(
    s05,
    hills_warm,
    fg_polys=[
        # Curved organic silhouette around left roses + jam jar
        [(0.0, 0.28), (0.14, 0.25), (0.21, 0.36), (0.24, 0.62), (0.28, 0.85), (0.28, 1.0), (0.0, 1.0)],
        # Curved organic silhouette hugging the circular sunflower petals & stem
        [(0.68, 0.05), (0.85, 0.04), (1.0, 0.0), (1.0, 1.0), (0.58, 1.0), (0.60, 0.72), (0.56, 0.45), (0.60, 0.20)],
    ],
    sure_bg_polys=[
        [(0.24, 0.0), (0.57, 0.0), (0.57, 0.88), (0.24, 0.88)],
    ],
    feather=45,
)
save_jpg(BGS / "bg_05.jpg", bg05)

# 3. bg_10: Radiant golden sunrise/sunset valley of poppies, daisies & lavender (zero seams!)
# Take bg_01 (poppies, daisies, lavender, rolling sunlit hills) + golden sunrise grade & luminous horizon sun!
g10 = bg01.astype(np.float32)
yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
# Golden sunrise radial glow centered at (0.55w, 0.44h)
dist = np.sqrt(((xx / w - 0.56) * 1.15) ** 2 + ((yy / h - 0.43) * 1.45) ** 2)
sun_glow = np.exp(-dist * dist * 4.5)[..., None]
sky_grad = np.clip(1.0 - yy / (h * 0.65), 0.0, 1.0)[..., None]

# Warm coral/amber sunrise grading
g10[:, :, 0] = g10[:, :, 0] * (0.76 - 0.14 * sky_grad[:, :, 0]) + 45.0 * sun_glow[:, :, 0]
g10[:, :, 1] = g10[:, :, 1] * (0.94 + 0.06 * sky_grad[:, :, 0]) + 88.0 * sun_glow[:, :, 0]
g10[:, :, 2] = g10[:, :, 2] * (1.12 + 0.12 * sky_grad[:, :, 0]) + 115.0 * sun_glow[:, :, 0]
g10 = np.clip(g10, 0, 255).astype(np.uint8)
save_jpg(BGS / "bg_10.jpg", g10)

print("Built 100% seamless bg_04.jpg, bg_05.jpg, bg_10.jpg")
