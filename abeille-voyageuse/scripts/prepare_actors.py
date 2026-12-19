"""
Prepare transparent cartoon actor sprites (floodfill chroma-key + edge despill, zero interior holes!)
and 1920x1080 clean character-free cartoon backgrounds.
"""
from collections import deque
from pathlib import Path
import numpy as np
from PIL import Image

BRAIN_DIR = Path(r"C:\Users\jerem\.gemini\antigravity-cli\brain\d0cebcc1-18f2-4964-a3e5-a81579c830bf")
PROJ_DIR = Path(r"C:\Users\jerem\vidéo ia\abeille-voyageuse")
ACTORS_DIR = PROJ_DIR / "assets" / "actors"
BGS_DIR = PROJ_DIR / "assets" / "bgs"
ACTORS_DIR.mkdir(parents=True, exist_ok=True)
BGS_DIR.mkdir(parents=True, exist_ok=True)


def cutout_exterior_chroma(src_path: Path, dst_path: Path, target_max_size: int = 640):
    """
    Flood-fill from image borders using the corner background color so interior details
    (pink flower, green leaves, eyes) are NEVER touched, then apply smooth alpha anti-aliasing
    and despill on the 2-pixel edge halo.
    """
    im = Image.open(src_path).convert("RGBA")
    arr = np.array(im, dtype=np.float32)
    h, w, _ = arr.shape

    # Sample background RGB median from the 4 corners (5x5 patches)
    corners = np.concatenate([
        arr[0:5, 0:5, :3].reshape(-1, 3),
        arr[0:5, w-5:w, :3].reshape(-1, 3),
        arr[h-5:h, 0:5, :3].reshape(-1, 3),
        arr[h-5:h, w-5:w, :3].reshape(-1, 3),
    ], axis=0)
    bg_rgb = np.median(corners, axis=0)
    print(f"  {src_path.name}: detected bg RGB = {bg_rgb.astype(int).tolist()}")

    # Color distance from bg_rgb
    diff = arr[:, :, :3] - bg_rgb[None, None, :]
    dist = np.sqrt(np.sum(diff * diff, axis=2))

    # Determine whether background is magenta-ish or green-ish for smarter tolerance
    is_magenta = (bg_rgb[0] > 180 and bg_rgb[2] > 180 and bg_rgb[1] < 100)
    is_green = (bg_rgb[1] > 180 and bg_rgb[0] < 100 and bg_rgb[2] < 100)

    # Exterior flood-fill with generous threshold to capture anti-aliased edge
    flood_thresh = 105.0 if (is_magenta or is_green) else 75.0
    bg_mask = np.zeros((h, w), dtype=bool)
    visited = np.zeros((h, w), dtype=bool)
    q = deque()

    for x in range(w):
        for y in (0, h - 1):
            if dist[y, x] < flood_thresh and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if dist[y, x] < flood_thresh and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))

    while q:
        cy, cx = q.popleft()
        bg_mask[cy, cx] = True
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx]:
                if dist[ny, nx] < flood_thresh:
                    visited[ny, nx] = True
                    q.append((ny, nx))

    # Also catch any enclosed pure neon chroma pockets (e.g. inside lantern handle / between wings)
    if is_magenta:
        enclosed_chroma = (arr[:, :, 0] > 210) & (arr[:, :, 2] > 210) & (arr[:, :, 1] < 70)
        bg_mask = bg_mask | enclosed_chroma
    elif is_green:
        enclosed_chroma = (arr[:, :, 1] > 210) & (arr[:, :, 0] < 70) & (arr[:, :, 2] < 70)
        bg_mask = bg_mask | enclosed_chroma

    # Build alpha channel: 0 on pure exterior bg, smooth ramp on fringe pixels adjacent to bg_mask
    alpha = np.where(bg_mask, 0.0, 255.0).astype(np.float32)

    # Dilate bg_mask by 3 pixels to locate only the outer fringe band
    fringe = bg_mask.copy()
    for _ in range(3):
        padded = np.pad(fringe, 1, mode="edge")
        fringe = (
            padded[:-2, 1:-1] | padded[2:, 1:-1] | padded[1:-1, :-2] | padded[1:-1, 2:] | fringe
        )
    edge_band = fringe & (~bg_mask)

    # Smooth alpha & despill ONLY on edge_band so interior colors stay 100% vivid
    ey, ex = np.where(edge_band)
    for y, x in zip(ey, ex):
        d = dist[y, x]
        # Ramp alpha smoothly between flood_thresh and flood_thresh + 55
        if d < flood_thresh + 55.0:
            t = max(0.0, min(1.0, (d - flood_thresh) / 55.0))
            alpha[y, x] = t * 255.0
        # Despill magenta or green fringe
        r, g, b = arr[y, x, 0], arr[y, x, 1], arr[y, x, 2]
        if is_magenta:
            avg_rb = 0.5 * (r + b)
            if avg_rb > g + 25.0:
                # Gently neutralize magenta tint toward warm dark outline
                arr[y, x, 0] = min(r, g + 35.0)
                arr[y, x, 2] = min(b, g + 25.0)
        elif is_green:
            avg_rb = 0.5 * (r + b)
            if g > avg_rb + 25.0:
                arr[y, x, 1] = min(g, avg_rb + 20.0)

    out_arr = np.zeros((h, w, 4), dtype=np.uint8)
    out_arr[:, :, :3] = np.clip(arr[:, :, :3], 0, 255).astype(np.uint8)
    out_arr[:, :, 3] = np.clip(alpha, 0, 255).astype(np.uint8)

    out_im = Image.fromarray(out_arr, mode="RGBA")
    bbox = out_im.getbbox()
    if bbox:
        pad = 8
        x0, y0, x1, y1 = bbox
        out_im = out_im.crop((max(0, x0 - pad), max(0, y0 - pad), min(w, x1 + pad), min(h, y1 + pad)))

    # Resize nicely to crisp working sprite resolution
    cw, ch = out_im.size
    scale = min(1.0, target_max_size / max(cw, ch))
    if scale < 1.0:
        out_im = out_im.resize((int(cw * scale), int(ch * scale)), Image.Resampling.LANCZOS)

    out_im.save(dst_path)
    print(f"  -> Saved transparent actor {dst_path.name}: {out_im.size}")


def main():
    actor_map = [
        ("actor_lili_fly", "lili_fly.png", 680),
        ("actor_lili_map", "lili_map.png", 680),
        ("actor_lili_pollen", "lili_pollen.png", 680),
        ("actor_lili_lantern", "lili_lantern.png", 680),
        ("actor_butterfly_purple", "butterfly_purple.png", 440),
        ("actor_butterfly_orange", "butterfly_orange.png", 360),
        ("actor_bee_friend", "bee_friend.png", 320),
    ]
    print("=== Processing Actors ===")
    for prefix, out_name, max_sz in actor_map:
        matches = sorted(BRAIN_DIR.glob(f"{prefix}*.jpg")) + sorted(BRAIN_DIR.glob(f"{prefix}*.png"))
        if matches:
            cutout_exterior_chroma(matches[-1], ACTORS_DIR / out_name, max_sz)
        else:
            print(f"  [MISSING] {prefix}")

    print("=== Processing Clean 1920x1080 Backgrounds ===")
    for i in range(1, 11):
        prefix = f"bg_{i:02d}_"
        matches = sorted(BRAIN_DIR.glob(f"{prefix}*.jpg")) + sorted(BRAIN_DIR.glob(f"{prefix}*.png"))
        if matches:
            im = Image.open(matches[-1]).convert("RGB")
            if im.size != (1920, 1080):
                im = im.resize((1920, 1080), Image.Resampling.LANCZOS)
            out = BGS_DIR / f"bg_{i:02d}.jpg"
            im.save(out, quality=95)
            print(f"  -> Saved {out.name} (1920x1080)")
        else:
            print(f"  [MISSING] {prefix}")


if __name__ == "__main__":
    main()
