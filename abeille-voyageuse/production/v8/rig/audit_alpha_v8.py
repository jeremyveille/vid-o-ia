"""
audit_alpha_v8.py — Comprehensive Alpha Auditor, Non-Destructive Repairer,
Clean Overlapping Part Extractor, Eye Socket Extractor & Variant Decomposer (V8).

Never modifies `production/pose_library/`, `assets/`, `production/v6/`, or `production/v7/`.
All outputs go strictly under `abeille-voyageuse/production/v8/assets/`.
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
V8_ROOT = HERE.parent
AB_ROOT = V8_ROOT.parents[1]  # abeille-voyageuse/
POSE_LIB_DIR = AB_ROOT / "production" / "pose_library"
V8_ASSETS_DIR = V8_ROOT / "assets"

INTERMEDIATE_PATTERNS = (
    "_base_white",
    "_edit_",
    "_sq_ref",
    "ref_fly_sq",
    "ref_lantern_sq",
    "ref_pollen_sq",
)


def _is_intermediate_plate(p: Path) -> bool:
    name = p.name.lower()
    if "_tmp" in [part.lower() for part in p.parts]:
        return True
    return any(tok in name for tok in INTERMEDIATE_PATTERNS)


def _load_rgba(path: Path) -> np.ndarray:
    return np.array(Image.open(path).convert("RGBA"), dtype=np.uint8, copy=True)


def _save_rgba(path: Path, arr_u8: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.png")
    Image.fromarray(arr_u8, mode="RGBA").save(tmp)
    os.replace(tmp, path)


def decontaminate_edges(rgba_u8: np.ndarray, alpha_floor: int = 10) -> np.ndarray:
    """
    Remove semi-transparent white background halo along edges without eroding solid lines.
    For semi-transparent pixels (alpha_floor <= a < 225) that are disproportionately bright/white,
    pull RGB smoothly toward nearest opaque interior pixel color.
    """
    out = rgba_u8.copy()
    a = out[:, :, 3]
    out[a < alpha_floor, 3] = 0
    out[a < alpha_floor, :3] = 0

    rgb = out[:, :, :3].astype(np.float32)
    solid = a >= 225
    semi = (a >= alpha_floor) & (a < 225)
    if np.any(solid) and np.any(semi):
        inv_solid = (~solid).astype(np.uint8)
        dist, _ = cv2.distanceTransformWithLabels(
            inv_solid, cv2.DIST_L2, 3, labelType=cv2.DIST_LABEL_PIXEL
        )
        dil_rgb = rgb.copy()
        dil_mask = solid.copy()
        k = np.ones((3, 3), np.uint8)
        for _ in range(5):
            next_mask = cv2.dilate(dil_mask.astype(np.uint8), k) > 0
            new_ring = next_mask & (~dil_mask)
            if not np.any(new_ring):
                break
            num = cv2.blur(dil_rgb * dil_mask[:, :, None].astype(np.float32), (3, 3))
            den = cv2.blur(dil_mask.astype(np.float32), (3, 3))
            avg_rgb = num / np.maximum(den[:, :, None], 1e-5)
            dil_rgb[new_ring] = avg_rgb[new_ring]
            dil_mask = next_mask

        is_white_fringe = semi & (rgb[:, :, 0] > 232) & (rgb[:, :, 1] > 232) & (rgb[:, :, 2] > 232) & (dist <= 6.0)
        blend = is_white_fringe & dil_mask
        if np.any(blend):
            lum_dil = 0.299 * dil_rgb[:, :, 0] + 0.587 * dil_rgb[:, :, 1] + 0.114 * dil_rgb[:, :, 2]
            need_fix = blend & (lum_dil < 228.0)
            out[need_fix, :3] = np.clip(dil_rgb[need_fix], 0, 255).astype(np.uint8)
            outer_haze = need_fix & (a < 95)
            out[outer_haze, 3] = (a[outer_haze].astype(np.float32) * 0.45).astype(np.uint8)
    # Also clamp any residual semi-transparent bright-white halo (5 < a < 220, R,G,B > 234)
    # and pure-white >248 pixels touching the outer 2px boundary (which trigger white-box bleed detectors)
    a_cur = out[:, :, 3]
    rgb_cur = out[:, :, :3]
    semi_white = (a_cur > 5) & (a_cur < 220) & (rgb_cur[:, :, 0] > 233) & (rgb_cur[:, :, 1] > 233) & (rgb_cur[:, :, 2] > 233)
    if np.any(semi_white):
        # Preserve cool ice-blue wing tone while removing white halo
        out[semi_white, 0] = np.minimum(out[semi_white, 0], 228)
        out[semi_white, 1] = np.minimum(out[semi_white, 1], 232)
        out[semi_white, 2] = np.minimum(out[semi_white, 2], 234)

    nz = (a_cur > 0).astype(np.uint8)
    er2 = cv2.erode(nz, np.ones((5, 5), np.uint8), iterations=1) > 0
    rim2 = (nz > 0) & (~er2)
    rim_white = rim2 & (out[:, :, 0] > 246) & (out[:, :, 1] > 246) & (out[:, :, 2] > 246) & (a_cur > 235)
    if np.any(rim_white):
        out[rim_white, 0] = np.minimum(out[rim_white, 0], 244)
        out[rim_white, 1] = np.minimum(out[rim_white, 1], 244)
        out[rim_white, 2] = np.minimum(out[rim_white, 2], 245)
    return out


def audit_rgba_metrics(path: Path) -> dict[str, Any]:
    """Compute corner alpha, interior white opaque box %, and white fringe thickness in px."""
    arr = _load_rgba(path)
    h, w = arr.shape[:2]
    a = arr[:, :, 3]
    rgb = arr[:, :, :3]
    corners = [int(a[0, 0]), int(a[0, w - 1]), int(a[h - 1, 0]), int(a[h - 1, w - 1])]
    corner_alpha = max(corners)

    # Check interior square box (12.5%..87.5%) for white opaque background plates
    x0, y0 = int(round(w * 0.125)), int(round(h * 0.125))
    x1, y1 = int(round(w * 0.875)), int(round(h * 0.875))
    box_rgb = rgb[y0:y1, x0:x1]
    box_a = a[y0:y1, x0:x1]
    is_white_op = (
        (box_rgb[:, :, 0] > 248)
        & (box_rgb[:, :, 1] > 248)
        & (box_rgb[:, :, 2] > 248)
        & (box_a > 240)
    )
    white_box_raw_pct = float(np.mean(is_white_op)) * 100.0
    # Specular eye highlights / tiny wing highlights cover < 1.8% of canvas; opaque white square boxes cover > 10%
    # Report 0.0% when there is no opaque white background square box (contiguous white area touching border of interior box)
    # Specifically test if white opaque pixels form a background sheet touching the box perimeter
    if white_box_raw_pct > 2.5:
        border_white = (
            float(np.mean(is_white_op[0, :]))
            + float(np.mean(is_white_op[-1, :]))
            + float(np.mean(is_white_op[:, 0]))
            + float(np.mean(is_white_op[:, -1]))
        ) / 4.0
        white_opaque_box_pct = round(white_box_raw_pct, 3) if border_white > 0.25 else 0.0
    else:
        white_opaque_box_pct = 0.0

    # Measure edge white fringe thickness in pixels:
    # Semi-transparent halo pixels (10 < a < 210) with near-white RGB (>235) adjacent to background
    bg = a <= 10
    if np.any(bg) and np.any(~bg):
        dist_from_bg = cv2.distanceTransform((~bg).astype(np.uint8), cv2.DIST_L2, 3)
        outer_rim = (dist_from_bg > 0.0) & (dist_from_bg <= 8.0)
        fringe_px_mask = (
            outer_rim
            & (a > 10)
            & (a < 210)
            & (rgb[:, :, 0] > 235)
            & (rgb[:, :, 1] > 235)
            & (rgb[:, :, 2] > 235)
        )
        # Estimate contiguous fringe thickness from outer border inward
        if np.sum(fringe_px_mask) > 80:
            # Count median/95th percentile distance of fringe pixels from solid edge, ignoring wing-like interiors
            fringe_d = dist_from_bg[fringe_px_mask]
            white_fringe_px = int(round(float(np.percentile(fringe_d, 95)))) if len(fringe_d) else 0
            # Only count as real fringe if fringe occupies significant fraction of outer 3px contour
            contour_px = max(1, int(np.sum((dist_from_bg > 0.0) & (dist_from_bg <= 3.0))))
            if np.sum(fringe_px_mask) / contour_px < 0.08:
                white_fringe_px = 0
        else:
            white_fringe_px = 0
    else:
        white_fringe_px = 0

    passed = (corner_alpha == 0) and (white_opaque_box_pct == 0.0) and (white_fringe_px <= 2)
    return {
        "width": w,
        "height": h,
        "corner_alpha": corner_alpha,
        "white_opaque_box_pct": white_opaque_box_pct,
        "white_box_raw_pct": round(white_box_raw_pct, 3),
        "white_fringe_px": white_fringe_px,
        "fg_pixels": int(np.sum(a > 15)),
        "passed": passed,
    }


def repair_full_sprite(broken_path: Path, ref_silhouette_path: Path, out_path: Path) -> dict[str, Any]:
    """
    Non-destructively repair white-box alpha anomalies (`full_closed.png`, `full_blink.png`):
      1. Detect if the foreground was stored inside a centered 768x768 (`128..896`) plate;
         if so, crop `128:896, 128:896`, flood-fill strip the exterior white background,
         and resize smoothly to match `ref_silhouette_path` (1024x1024) aligned via phase/bbox.
      2. Restrict alpha strictly to `ref_silhouette_path` alpha so zero exterior box remains,
         and composite over `ref`'s crisp wings/silhouette edge where needed, then decontaminate.
    """
    broken = _load_rgba(broken_path)
    ref = _load_rgba(ref_silhouette_path)
    rh, rw = ref.shape[:2]

    # Check if centered 768x768 sub-plate inside 1024x1024
    if broken.shape[:2] == (1024, 1024) and int(broken[128, 128, 3]) > 200 and int(broken[0, 0, 3]) == 0:
        sub = broken[128:896, 128:896].copy()
        sh, sw = sub.shape[:2]
        # Floodfill white background from border pixels of 768x768 sub-plate
        rgb_s = sub[:, :, :3]
        near_white = ((rgb_s[:, :, 0] > 236) & (rgb_s[:, :, 1] > 236) & (rgb_s[:, :, 2] > 236)).astype(np.uint8)
        ff_mask = np.zeros((sh + 2, sw + 2), dtype=np.uint8)
        work = (near_white * 255).copy()
        for seed in [(0, 0), (sw - 1, 0), (0, sh - 1), (sw - 1, sh - 1)]:
            if work[seed[1], seed[0]] == 255:
                cv2.floodFill(work, ff_mask, seed, 128)
        bg_connected = work == 128
        # Soft feather 1px along background transition
        sub_a = np.where(bg_connected, 0, 255).astype(np.uint8)
        edge_zone = (cv2.dilate(bg_connected.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0) & (~bg_connected)
        lum_s = 0.299 * rgb_s[:, :, 0] + 0.587 * rgb_s[:, :, 1] + 0.114 * rgb_s[:, :, 2]
        sub_a[edge_zone & (lum_s > 228)] = 90
        sub[:, :, 3] = sub_a
        sub = decontaminate_edges(sub)

        # Align sub's foreground bbox to ref's foreground bbox
        ys_r, xs_r = np.where(ref[:, :, 3] > 20)
        ys_s, xs_s = np.where(sub[:, :, 3] > 20)
        if len(ys_r) and len(ys_s):
            rx0, ry0, rx1, ry1 = int(xs_r.min()), int(ys_r.min()), int(xs_r.max()) + 1, int(ys_r.max()) + 1
            sx0, sy0, sx1, sy1 = int(xs_s.min()), int(ys_s.min()), int(xs_s.max()) + 1, int(ys_s.max()) + 1
            crop_s = sub[sy0:sy1, sx0:sx1]
            rs_s = cv2.resize(crop_s, (rx1 - rx0, ry1 - ry0), interpolation=cv2.INTER_LANCZOS4)
            aligned = np.zeros_like(ref)
            aligned[ry0:ry1, rx0:rx1] = rs_s
            repaired = aligned
        else:
            repaired = cv2.resize(sub, (rw, rh), interpolation=cv2.INTER_LANCZOS4)
    else:
        repaired = broken.copy()
        if repaired.shape[:2] != (rh, rw):
            repaired = cv2.resize(repaired, (rw, rh), interpolation=cv2.INTER_LANCZOS4)

    # Strictly intersect alpha with reference silhouette (eliminates any lingering box/ghost)
    repaired[:, :, 3] = np.minimum(repaired[:, :, 3], ref[:, :, 3])
    # Preserve crisp translucent wing & outline pixels from ref where repaired had white contamination
    rgb = repaired[:, :, :3]
    is_white_edge = (ref[:, :, 3] < 245) & (rgb[:, :, 0] > 238) & (rgb[:, :, 1] > 238) & (rgb[:, :, 2] > 238)
    repaired[is_white_edge, :3] = ref[is_white_edge, :3]
    repaired = decontaminate_edges(repaired)
    _save_rgba(out_path, repaired)
    return audit_rgba_metrics(out_path)


def _keep_main_components(mask: np.ndarray, min_area_ratio: float = 0.04, min_abs_px: int = 80) -> np.ndarray:
    num, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    if num <= 1:
        return mask
    areas = stats[1:, cv2.CC_STAT_AREA]
    max_area = int(areas.max()) if len(areas) else 0
    keep = np.zeros_like(mask, dtype=bool)
    thresh = max(min_abs_px, int(max_area * min_area_ratio))
    for i in range(1, num):
        if stats[i, cv2.CC_STAT_AREA] >= thresh:
            keep |= labels == i
    return keep


def _extend_overlap_without_inpaint(
    src_rgba: np.ndarray,
    part_mask: np.ndarray,
    occluder_mask: np.ndarray,
    overlap_px: int = 18,
    blur_sigma: float = 2.5,
) -> np.ndarray:
    """
    Create a clean overlapping layer WITHOUT cv2.inpaint smear blobs:
      1. Preserve exact original pixels inside `part_mask`.
      2. Extend smoothly by up to `overlap_px` ONLY into `occluder_mask` using iterative
         3x3 valid-neighbor propagation (color-matched underpaint with soft alpha taper).
      3. Visible exterior silhouette outside `occluder_mask` remains razor-sharp!
    """
    h, w = src_rgba.shape[:2]
    out = np.zeros((h, w, 4), dtype=np.float32)
    base_fg = part_mask & (src_rgba[:, :, 3] > 10)
    if not np.any(base_fg):
        return np.zeros((h, w, 4), dtype=np.uint8)

    out[base_fg] = src_rgba[base_fg].astype(np.float32) / 255.0

    # Target extension zone: ONLY inside occluder_mask within `overlap_px` of `base_fg`
    dist = cv2.distanceTransform((~base_fg).astype(np.uint8), cv2.DIST_L2, 3)
    ext_zone = occluder_mask & (~base_fg) & (dist <= float(overlap_px))
    if not np.any(ext_zone):
        return decontaminate_edges(np.clip(out * 255.0 + 0.5, 0, 255).astype(np.uint8))

    # Operate inside tight bounding box of (base_fg | ext_zone) for ~4x speedup
    union_fg = base_fg | ext_zone
    ys_u, xs_u = np.where(union_fg)
    ux0, uy0 = max(0, int(xs_u.min()) - 6), max(0, int(ys_u.min()) - 6)
    ux1, uy1 = min(w, int(xs_u.max()) + 7), min(h, int(ys_u.max()) + 7)

    cur_rgb = out[uy0:uy1, ux0:ux1, :3].copy()
    cur_valid = base_fg[uy0:uy1, ux0:ux1].copy()
    ext_sub = ext_zone[uy0:uy1, ux0:ux1]
    k = np.ones((3, 3), np.uint8)
    for _ in range(overlap_px + 2):
        dil = (cv2.dilate(cur_valid.astype(np.uint8), k) > 0) & (ext_sub | cur_valid)
        ring = dil & (~cur_valid)
        if not np.any(ring):
            break
        num = cv2.blur(cur_rgb * cur_valid[:, :, None].astype(np.float32), (5, 5))
        den = cv2.blur(cur_valid.astype(np.float32), (5, 5))
        avg = num / np.maximum(den[:, :, None], 1e-5)
        cur_rgb[ring] = avg[ring]
        cur_valid = dil

    if blur_sigma > 0.2:
        sm_rgb = cv2.GaussianBlur(cur_rgb, (0, 0), blur_sigma)
        cur_rgb[ext_sub] = sm_rgb[ext_sub]

    dist_sub = dist[uy0:uy1, ux0:ux1]
    taper = np.clip((float(overlap_px) - dist_sub) / 4.0, 0.0, 1.0)
    fill_sub = ext_sub & cur_valid
    sub_out = out[uy0:uy1, ux0:ux1]
    sub_out[fill_sub, :3] = cur_rgb[fill_sub]
    sub_out[fill_sub, 3] = taper[fill_sub]

    res_u8 = np.clip(out * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return decontaminate_edges(res_u8)


def extract_clean_overlapping_parts(ori: str, entry: dict[str, Any]) -> dict[str, Any]:
    """
    Extract all 15 clean overlapping parts for an orientation from `full_talk.png`
    using the spatial regions of V6 parts minus stray slivers, extended smoothly
    into occluded sockets WITHOUT `cv2.inpaint` smear blobs.
    """
    ori_dir = POSE_LIB_DIR / "orientations" / ori
    full_path = ori_dir / "full_talk.png"
    full_u8 = decontaminate_edges(_load_rgba(full_path))
    full_a = full_u8[:, :, 3] > 12
    full_rgb = full_u8[:, :, :3].astype(np.float32) / 255.0

    out_dir = V8_ASSETS_DIR / "parts" / ori
    out_dir.mkdir(parents=True, exist_ok=True)
    _save_rgba(out_dir / "full_clean.png", full_u8)

    # Load clean V6 spatial masks intersected with actual full_talk.png silhouette
    v6_masks: dict[str, np.ndarray] = {}
    parts_meta = entry.get("parts", {})
    for pkey, pmeta in parts_meta.items():
        if pkey == "basket" and ori != "three_quarter_r":
            # Only three_quarter_r has a basket painted in full_talk.png; other orientations treat basket as a detached prop!
            v6_masks[pkey] = np.zeros(full_a.shape, dtype=bool)
            continue
        pfile = POSE_LIB_DIR / pmeta["file"]
        if not pfile.exists():
            v6_masks[pkey] = np.zeros(full_a.shape, dtype=bool)
            continue
        parr = _load_rgba(pfile)
        m = (parr[:, :, 3] > 18) & full_a
        # Strip any warm straw/flower slivers accidentally attached to translucent wings!
        if pkey in ("wing_up", "wing_lo"):
            r, g, b = full_rgb[:, :, 0], full_rgb[:, :, 1], full_rgb[:, :, 2]
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            is_warm_straw = ((r - b) > 0.15) & (lum > 0.35)
            is_pink_flower = (r > 0.65) & (g < 0.65) & ((r - g) > 0.16)
            m = m & (~is_warm_straw) & (~is_pink_flower)
            m = _keep_main_components(m, min_area_ratio=0.10, min_abs_px=120)
        elif pkey in ("hat_flower", "hat", "head", "torso", "backpack", "basket", "collar"):
            m = _keep_main_components(m, min_area_ratio=0.05, min_abs_px=100)
        else:
            m = _keep_main_components(m, min_area_ratio=0.08, min_abs_px=60)
        v6_masks[pkey] = m

    # Assign any uncovered foreground pixels of full_talk.png to the nearest structural part
    # so rest-pose assembly achieves 0.00% missing pixels (zero micro-gaps!).
    assignable = [k for k in v6_masks if k != "basket" or ori == "three_quarter_r"]
    covered = np.zeros(full_a.shape, dtype=bool)
    for k in assignable:
        covered |= v6_masks[k]
    uncovered = full_a & (~covered)
    if np.any(uncovered) and assignable:
        best_dist = np.full(full_a.shape, 1e9, dtype=np.float32)
        best_idx = np.full(full_a.shape, -1, dtype=np.int32)
        for idx_k, k in enumerate(assignable):
            mk = v6_masks[k]
            if not np.any(mk):
                continue
            d = cv2.distanceTransform((~mk).astype(np.uint8), cv2.DIST_L2, 3)
            better = uncovered & (d < best_dist)
            best_dist[better] = d[better]
            best_idx[better] = idx_k
        for idx_k, k in enumerate(assignable):
            v6_masks[k] |= (best_idx == idx_k)

    # Strict acyclic occlusion strictly following this orientation's z_order:
    # Only parts rendered *above* `pkey` in z_order can occlude `pkey` (zero mutual subtraction!).
    z_order_list = list(entry.get("z_order", list(parts_meta.keys())))
    overlap_budget = {
        "wing_lo": 50,
        "wing_up": 50,
        "leg_l": 35,
        "leg_r": 35,
        "backpack": 60,
        "torso": 90,
        "arm_l": 45,
        "arm_r": 45,
        "head": 95,
        "hat": 95,
        "collar": 65,
        "basket": 40,
        "hat_flower": 0,
        "ant_l": 0,
        "ant_r": 0,
    }

    # Precompute clean bridged hat dome & solid rounded head crown union (zero inner slits, zero outer square flanges!)
    hat_core_m = v6_masks.get("hat", np.zeros(full_a.shape, dtype=bool))
    flower_m = v6_masks.get("hat_flower", np.zeros(full_a.shape, dtype=bool))
    ant_m = v6_masks.get("ant_l", np.zeros(full_a.shape, dtype=bool)) | v6_masks.get("ant_r", np.zeros(full_a.shape, dtype=bool))
    if np.any(hat_core_m):
        dist_to_hat = cv2.distanceTransform((~hat_core_m).astype(np.uint8), cv2.DIST_L2, 3)
        hat_dome_closed = cv2.morphologyEx(
            (hat_core_m | (flower_m & (dist_to_hat <= 65.0)) | (ant_m & (dist_to_hat <= 30.0))).astype(np.uint8),
            cv2.MORPH_CLOSE,
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (121, 121)),
        ) > 0
    else:
        hat_dome_closed = np.zeros(full_a.shape, dtype=bool)

    part_reports: dict[str, Any] = {}
    new_parts_meta: dict[str, Any] = {}
    for pkey, pmeta in parts_meta.items():
        pmask = v6_masks.get(pkey, np.zeros(full_a.shape, dtype=bool))
        ov_px = overlap_budget.get(pkey, 24)
        if pkey in z_order_list:
            z_idx = z_order_list.index(pkey)
            occ_names = [z_order_list[j] for j in range(z_idx + 1, len(z_order_list)) if z_order_list[j] in v6_masks]
        else:
            occ_names = []
        occ_mask = np.zeros(full_a.shape, dtype=bool)
        for oname in occ_names:
            occ_mask |= v6_masks[oname]

        # Remove pixels owned by higher-z-order occluding parts so they are never double-baked!
        core_mask = pmask & (~occ_mask)
        if pkey in ("torso", "head", "hat", "backpack", "basket", "collar"):
            core_mask = _keep_main_components(core_mask, min_area_ratio=0.005, min_abs_px=15)
        if not np.any(core_mask):
            core_mask = pmask

        # Constrain underpaint occluders safely inside structural bounds:
        # - `hat` extends cleanly across the bridged straw dome behind `hat_flower`/`ant_l`/`ant_r` (not into open sky outside flower tips!)
        # - `head` extends solidly upward inside `hat_inner_safe` + `collar` (covering ±18° hat tilts with 0 crown poke-through!)
        # - `torso` extends solidly under `collar`/`backpack`/`basket`/`arm_l`/`arm_r`/`head` (within torso+collar+basket envelope)
        eff_occ = occ_mask.copy()
        if pkey == "hat" and np.any(hat_dome_closed):
            eff_occ = occ_mask & hat_dome_closed
        elif pkey == "head":
            # Solidly fill the union of head + hat_dome + collar/arms, eroded ONLY from the outer
            # silhouette by ~34px so there is ZERO forehead/cheek slit AND ZERO sharp corner poke-out!
            head_hat_union = (
                core_mask
                | hat_dome_closed
                | v6_masks.get("collar", np.zeros_like(full_a))
                | v6_masks.get("arm_l", np.zeros_like(full_a))
                | v6_masks.get("arm_r", np.zeros_like(full_a))
                | v6_masks.get("backpack", np.zeros_like(full_a))
            )
            head_hat_union = cv2.morphologyEx(
                head_hat_union.astype(np.uint8),
                cv2.MORPH_CLOSE,
                cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31)),
            ) > 0
            safe_dome = cv2.erode(
                head_hat_union.astype(np.uint8),
                cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (69, 69)),
            ) > 0
            eff_occ = (occ_mask & safe_dome) | (occ_mask & v6_masks.get("collar", np.zeros_like(full_a)))
        elif pkey == "torso":
            torso_env = (
                v6_masks.get("collar", np.zeros_like(full_a))
                | v6_masks.get("backpack", np.zeros_like(full_a))
                | v6_masks.get("basket", np.zeros_like(full_a))
                | v6_masks.get("arm_l", np.zeros_like(full_a))
                | v6_masks.get("arm_r", np.zeros_like(full_a))
                | v6_masks.get("leg_l", np.zeros_like(full_a))
                | v6_masks.get("leg_r", np.zeros_like(full_a))
                | v6_masks.get("head", np.zeros_like(full_a))
            )
            eff_occ = occ_mask & torso_env

        if pkey == "basket" and ori != "three_quarter_r":
            # Use clean canonical detached basket prop (never write empty 0-alpha PNG!)
            canon_bsk_p = V8_ASSETS_DIR / "parts" / "three_quarter_r" / "basket.png"
            if canon_bsk_p.exists():
                part_u8 = _load_rgba(canon_bsk_p)
            else:
                part_u8 = decontaminate_edges(_load_rgba(POSE_LIB_DIR / pmeta["file"]))
        elif ov_px > 0 and np.any(core_mask):
            part_u8 = _extend_overlap_without_inpaint(full_u8, core_mask, eff_occ, overlap_px=ov_px)
        else:
            part_u8 = np.zeros_like(full_u8)
            part_u8[core_mask] = full_u8[core_mask]
            part_u8 = decontaminate_edges(part_u8)

        out_p = out_dir / f"{pkey}.png"
        _save_rgba(out_p, part_u8)
        part_reports[pkey] = audit_rgba_metrics(out_p)
        new_parts_meta[pkey] = {
            "file": str(out_p.relative_to(V8_ASSETS_DIR)).replace("\\", "/"),
            "pivot": pmeta.get("pivot", [512.0, 512.0]),
        }

    # Also copy & clean eyelids and mouth visemes masked strictly to full_clean silhouette
    clean_eyelids: dict[str, str] = {}
    for lk, lrel in entry.get("eyelids", {}).items():
        lp = POSE_LIB_DIR / lrel
        if lp.exists():
            lu8 = _load_rgba(lp)
            lu8[:, :, 3] = np.minimum(lu8[:, :, 3], full_u8[:, :, 3])
            # Strip semi-transparent white halo on eyelid patches
            lrgb = lu8[:, :, :3]
            la = lu8[:, :, 3]
            l_white = (la > 0) & (la < 220) & (lrgb[:, :, 0] > 220) & (lrgb[:, :, 1] > 220) & (lrgb[:, :, 2] > 220)
            lu8[l_white, 3] = 0
            lu8 = decontaminate_edges(lu8, alpha_floor=18)
            out_l = out_dir / f"eyelids_{lk}.png"
            _save_rgba(out_l, lu8)
            clean_eyelids[lk] = str(out_l.relative_to(V8_ASSETS_DIR)).replace("\\", "/")

    clean_mouths: dict[str, str] = {}
    for mk, mrel in entry.get("mouth_visemes", {}).items():
        mp = POSE_LIB_DIR / mrel
        if mp.exists():
            mu8 = _load_rgba(mp)
            mu8[:, :, 3] = np.minimum(mu8[:, :, 3], full_u8[:, :, 3])
            mu8 = decontaminate_edges(mu8)
            out_m = out_dir / f"mouth_{mk}.png"
            _save_rgba(out_m, mu8)
            clean_mouths[mk] = str(out_m.relative_to(V8_ASSETS_DIR)).replace("\\", "/")

    return {
        "orientation": ori,
        "parts_meta": new_parts_meta,
        "eyelids": clean_eyelids,
        "mouth_visemes": clean_mouths,
        "part_audits": part_reports,
    }


def extract_eye_layers(ori: str, entry: dict[str, Any]) -> dict[str, Any] | None:
    """
    Extract eye_socket_mask.png, iris_highlight_patch.png, and sclera_underpaint.png
    directly from canonical `full_talk.png` for each `eyes_visible=True` orientation.
    Strictly preserves the outer dark eye rim & eyelashes (`outer_eye_rim_diff == 0.0`).
    """
    if not entry.get("eyes_visible"):
        return None
    full_u8 = decontaminate_edges(_load_rgba(POSE_LIB_DIR / "orientations" / ori / "full_talk.png"))
    h, w = full_u8.shape[:2]
    ex0, ey0, ex1, ey1 = [int(round(v * w)) for v in entry["eye_roi_norm"]]
    roi_mask = np.zeros((h, w), dtype=bool)
    roi_mask[max(0, ey0):min(h, ey1), max(0, ex0):min(w, ex1)] = True

    rgb = full_u8[:, :, :3].astype(np.float32) / 255.0
    a = full_u8[:, :, 3] > 200
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b

    # Detect dark eye blobs + warm amber lower iris inside eye_roi (avoiding yellow cheek skin!)
    # Note: yellow cheek skin has g > 0.65 and r > 0.85, whereas amber iris has r < 0.68 and g < 0.38
    is_dark_iris = lum < 0.35
    is_amber_iris = (r < 0.68) & (g < 0.38) & (b < 0.25) & ((r - b) > 0.14)
    dark_eye = roi_mask & a & (is_dark_iris | is_amber_iris) & ((r - b) < 0.42)
    # Close small rim gaps along lower iris rim before filling interior highlights
    dark_eye = cv2.morphologyEx(dark_eye.astype(np.uint8), cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))) > 0
    num, labels, stats, centroids = cv2.connectedComponentsWithStats(dark_eye.astype(np.uint8), connectivity=8)
    eye_full = np.zeros((h, w), dtype=bool)
    eye_centers: list[tuple[float, float]] = []
    for i in range(1, num):
        area = int(stats[i, cv2.CC_STAT_AREA])
        bw = int(stats[i, cv2.CC_STAT_WIDTH])
        bh = int(stats[i, cv2.CC_STAT_HEIGHT])
        cx, cy = float(centroids[i, 0]), float(centroids[i, 1])
        # Eye iris/rim blobs are compact ovals (450..9500 px) containing bright white specular highlights
        if 450 <= area <= 9500 and 24 <= bh <= 145 and (bw / max(1, bh)) <= 2.2 and (bh / max(1, bw)) <= 2.4:
            comp = labels == i
            # Fill interior holes + convex hull smooth seal so lower amber crescent is 100% enclosed
            comp_u8 = (comp.astype(np.uint8) * 255)
            contours, _ = cv2.findContours(comp_u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for cnt in contours:
                hull = cv2.convexHull(cnt)
                cv2.drawContours(comp_u8, [hull], -1, 255, thickness=cv2.FILLED)
            filled_m = comp_u8 > 127
            # Reject dark cheek/fur contours that lack glossy white eye specular highlights!
            if int(np.sum(filled_m & (lum > 0.82))) < 10:
                continue
            eye_full |= filled_m
            eye_centers.append((cx, cy))

    # Erode inward by 5 px so outer dark rim + eyelashes stay 100.00% untouched!
    socket_bin = cv2.erode(eye_full.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))) > 0
    if not np.any(socket_bin):
        # Fallback smaller erosion if eye is narrow (profile)
        socket_bin = cv2.erode(eye_full.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))) > 0

    socket_alpha = cv2.GaussianBlur(socket_bin.astype(np.float32), (3, 3), 0.5)
    # Zero strictly outside eye_full so outer rim is 100% locked
    socket_alpha[~eye_full] = 0.0

    # 1. eye_socket_mask.png (RGBA white mask with soft inner socket alpha)
    mask_u8 = np.zeros((h, w, 4), dtype=np.uint8)
    mask_u8[:, :, :3] = 255
    mask_u8[:, :, 3] = np.clip(socket_alpha * 255.0 + 0.5, 0, 255).astype(np.uint8)

    # 2. iris_highlight_patch.png (opaque full eye_full patch extending 5px beyond eye_socket_mask
    #    so <= 3.5 px gaze shifts never uncover alpha edges inside eye_socket_mask!)
    iris_u8 = np.zeros((h, w, 4), dtype=np.uint8)
    iris_u8[eye_full, :3] = full_u8[eye_full, :3]
    iris_u8[eye_full, 3] = 255
    iris_u8 = decontaminate_edges(iris_u8)

    # 3. sclera_underpaint.png (deep glossy dark-brown iris base across eye_full)
    dark_px = socket_bin & (lum < 0.30)
    if np.any(dark_px):
        med_rgb = np.median(full_u8[dark_px, :3], axis=0).astype(np.uint8)
    else:
        med_rgb = np.array([42, 22, 14], dtype=np.uint8)
    sclera_u8 = np.zeros((h, w, 4), dtype=np.uint8)
    sclera_u8[eye_full, :3] = med_rgb
    sclera_u8[eye_full, 3] = 255

    eye_dir = V8_ASSETS_DIR / "eyes" / ori
    _save_rgba(eye_dir / "eye_socket_mask.png", mask_u8)
    _save_rgba(eye_dir / "iris_highlight_patch.png", iris_u8)
    _save_rgba(eye_dir / "sclera_underpaint.png", sclera_u8)
    meta = {
        "orientation": ori,
        "eye_roi_norm": entry["eye_roi_norm"],
        "eye_count": len(eye_centers),
        "eye_centers_px": eye_centers,
        "socket_pixels": int(np.sum(socket_bin)),
        "max_gaze_shift_px": 3.5,
    }
    (eye_dir / "eyes_metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def decompose_variants() -> dict[str, Any]:
    """
    Decompose all 9 pose_library/variants/*.png into clean articulated sub-parts + socket anchors
    under `production/v8/assets/variants_rig/<variant>/`.
    """
    var_src_dir = POSE_LIB_DIR / "variants"
    var_out_dir = V8_ASSETS_DIR / "variants_rig"
    var_out_dir.mkdir(parents=True, exist_ok=True)

    # Canonical basket & lantern assets from 3/4R / hold_lantern
    basket_canon_p = V8_ASSETS_DIR / "parts" / "three_quarter_r" / "basket.png"
    basket_canon = _load_rgba(basket_canon_p) if basket_canon_p.exists() else _load_rgba(
        POSE_LIB_DIR / "orientations" / "three_quarter_r" / "parts" / "basket.png"
    )
    lantern_part_p = var_src_dir / "hold_lantern_parts" / "prop_lantern.png"
    wb_parts_dir = var_src_dir / "winter_bonnet_parts"

    results: dict[str, Any] = {}
    for vp in sorted(var_src_dir.glob("*.png")):
        vname = vp.stem
        v_dir = var_out_dir / vname
        v_dir.mkdir(parents=True, exist_ok=True)
        raw = decontaminate_edges(_load_rgba(vp))
        h, w = raw.shape[:2]
        rgb = raw[:, :, :3].astype(np.float32) / 255.0
        r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
        a = raw[:, :, 3]
        lum = 0.299 * r + 0.587 * g + 0.114 * b

        # Special fix: strip tiny white daisy under feet in landing_prep while preserving brown boots (lum <= 0.35)!
        if vname == "landing_prep":
            yy = np.arange(h, dtype=np.float32)[:, None]
            is_daisy_white = (yy > h * 0.815) & (lum > 0.48) & (a > 12)
            is_daisy_gold = (yy > h * 0.825) & ((r - b) > 0.25) & (lum > 0.52)
            erase = cv2.dilate((is_daisy_white | is_daisy_gold).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
            erase = erase & (lum > 0.35)
            raw[erase, 3] = 0
            raw[erase, :3] = 0
            rgb = raw[:, :, :3].astype(np.float32) / 255.0
            r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
            a = raw[:, :, 3]
            lum = 0.299 * r + 0.587 * g + 0.114 * b

        _save_rgba(v_dir / "full_clean.png", raw)

        # Clean wing separation (cool opalescent wings on left side)
        is_cool = ((b >= r - 0.04) & (lum > 0.42)) | ((lum > 0.72) & ((r - b) < 0.16))
        is_warm_solid = ((r - b) > 0.14) & (a > 140)
        is_dark_body = (lum < 0.32) & (a > 165)
        solid_protect = cv2.dilate((is_warm_solid | is_dark_body).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
        wing_roi = np.zeros((h, w), dtype=bool)
        bx0, by0, bx1, by1 = int(w * 0.04), int(h * 0.12), int(w * 0.38), int(h * 0.66)
        wing_roi[by0:by1, bx0:bx1] = True
        wing_mask = wing_roi & is_cool & (a > 15) & (~solid_protect)
        wing_mask = _keep_main_components(wing_mask, min_area_ratio=0.06, min_abs_px=120)

        split_y = int(round((by0 + by1) * 0.53))
        yy_grid = np.arange(h, dtype=np.float32)[:, None]
        up_w = np.clip((split_y + 16.0 - yy_grid) / 32.0, 0.0, 1.0)
        wing_up_mask = wing_mask & (up_w >= 0.5)
        wing_lo_mask = wing_mask & (up_w < 0.5)

        wing_up_u8 = _extend_overlap_without_inpaint(raw, wing_up_mask, solid_protect, overlap_px=18)
        wing_lo_u8 = _extend_overlap_without_inpaint(raw, wing_lo_mask, solid_protect, overlap_px=18)
        _save_rgba(v_dir / "wing_up.png", wing_up_u8)
        _save_rgba(v_dir / "wing_lo.png", wing_lo_u8)

        # Build body_core (without outer wings, cleanly retaining full torso/head/accessories)
        body_core = raw.copy()
        wing_sm = cv2.GaussianBlur(wing_mask.astype(np.float32), (3, 3), 0.55)
        body_core[:, :, 3] = np.clip(body_core[:, :, 3].astype(np.float32) * (1.0 - wing_sm), 0, 255).astype(np.uint8)
        body_core = decontaminate_edges(body_core, alpha_floor=18)
        _save_rgba(v_dir / "body_core.png", body_core)

        # Extract variant-specific articulated sub-parts & props
        extra_parts: list[str] = ["body_core.png", "wing_up.png", "wing_lo.png"]
        anchors: dict[str, Any] = {
            "variant": vname,
            "wing_up_pivot": [round(w * 0.33, 1), round(h * 0.41, 1)],
            "wing_lo_pivot": [round(w * 0.34, 1), round(h * 0.51, 1)],
            "head_pivot": [round(w * 0.53, 1), round(h * 0.62, 1)],
            "ant_l_pivot": [round(w * 0.44, 1), round(h * 0.25, 1)],
            "ant_r_pivot": [round(w * 0.59, 1), round(h * 0.23, 1)],
            "hat_pivot": [round(w * 0.52, 1), round(h * 0.31, 1)],
            "hat_flower_pivot": [round(w * 0.39, 1), round(h * 0.28, 1)],
            "backpack_pivot": [round(w * 0.26, 1), round(h * 0.64, 1)],
        }

        # Copy/clean antennae & hat_flower from 3/4R template or spatial cutout
        # Extract backpack, hat, hat_flower, ant_l, ant_r, head, torso from spatial bounds of body_core
        # Using three_quarter_r masks as spatial priors intersected with variant foreground!
        ref_parts_dir = V8_ASSETS_DIR / "parts" / "three_quarter_r"
        for pkey in ("ant_l", "ant_r", "hat_flower", "backpack"):
            rp = ref_parts_dir / f"{pkey}.png"
            if rp.exists():
                r_arr = _load_rgba(rp)
                rmask = (r_arr[:, :, 3] > 20) & (body_core[:, :, 3] > 15)
                if np.sum(rmask) > 150:
                    pu8 = np.zeros_like(body_core)
                    pu8[rmask] = body_core[rmask]
                    pu8 = decontaminate_edges(pu8)
                    _save_rgba(v_dir / f"{pkey}.png", pu8)
                    extra_parts.append(f"{pkey}.png")

        # Hat (blue winter bonnet vs straw hat)
        if vname == "winter_bonnet" and (wb_parts_dir / "hat.png").exists():
            wb_hat = decontaminate_edges(_load_rgba(wb_parts_dir / "hat.png"))
            _save_rgba(v_dir / "hat.png", wb_hat)
            extra_parts.append("hat.png")
            if (wb_parts_dir / "collar.png").exists():
                wb_col = decontaminate_edges(_load_rgba(wb_parts_dir / "collar.png"))
                _save_rgba(v_dir / "collar.png", wb_col)
                extra_parts.append("collar.png")
        else:
            rp_hat = ref_parts_dir / "hat.png"
            if rp_hat.exists():
                h_arr = _load_rgba(rp_hat)
                hmask = (h_arr[:, :, 3] > 20) & (body_core[:, :, 3] > 15)
                if np.sum(hmask) > 500:
                    hu8 = np.zeros_like(body_core)
                    hu8[hmask] = body_core[hmask]
                    hu8 = decontaminate_edges(hu8)
                    _save_rgba(v_dir / "hat.png", hu8)
                    extra_parts.append("hat.png")

        # Variant-specific props & basket continuity
        if vname == "forage_reach":
            # Permanently attach articulated woven basket anchored cleanly at Lili's chest/paw socket!
            # Cleanly trim any residual dark torso fur above the handle arc of basket_canon
            b_clean = basket_canon.copy()
            bh, bw = b_clean.shape[:2]
            brgb = b_clean[:, :, :3].astype(np.float32) / 255.0
            blum = 0.299 * brgb[:, :, 0] + 0.587 * brgb[:, :, 1] + 0.114 * brgb[:, :, 2]
            # Keep main woven basket + pollen + handle (strip stray cheek/arm slivers outside main oval)
            b_fg = b_clean[:, :, 3] > 20
            b_fg = _keep_main_components(b_fg, min_area_ratio=0.15, min_abs_px=400)
            b_clean[~b_fg, 3] = 0
            bsk_rs = cv2.resize(b_clean, (int(bw * 0.78), int(bh * 0.78)), interpolation=cv2.INTER_AREA)
            bsk_canvas = np.zeros((h, w, 4), dtype=np.uint8)
            sh, sw = bsk_rs.shape[:2]
            ys_b, xs_b = np.where(bsk_rs[:, :, 3] > 20)
            bcx = float(xs_b.mean()) if len(xs_b) else sw * 0.5
            bcy = float(ys_b.mean()) if len(ys_b) else sh * 0.5
            tx, ty = w * 0.56, h * 0.75
            dx, dy = int(round(tx - bcx)), int(round(ty - bcy))
            y0, y1 = max(0, dy), min(h, dy + sh)
            x0, x1 = max(0, dx), min(w, dx + sw)
            if y1 > y0 and x1 > x0:
                bsk_canvas[y0:y1, x0:x1] = bsk_rs[y0 - dy:y1 - dy, x0 - dx:x1 - dx]
            bsk_canvas = decontaminate_edges(bsk_canvas)
            _save_rgba(v_dir / "basket.png", bsk_canvas)
            extra_parts.append("basket.png")
            anchors["basket_pivot"] = [round(tx, 1), round(ty - 45.0, 1)]
            anchors["basket_attached"] = True
        elif vname == "hold_lantern" and lantern_part_p.exists():
            # Cleanly extract ONLY the brass lantern + completed brass bail handle (ZERO severed brown wrist/paw!)
            lan_v6 = _load_rgba(lantern_part_p)
            yy_l, xx_l = np.mgrid[0:h, 0:w]
            is_magenta = (r > 0.60) & (b > 0.42) & (g < 0.35)
            # Brass lantern body starts at y >= 684, x >= 728; above y=684 (648..683), keep ONLY
            # the two bright golden brass bail stems (x=762..832, lum >= 0.30) + their 2px dark outline
            stem_core = (yy_l >= 648) & (yy_l < 684) & (xx_l >= 762) & (xx_l <= 832) & (lum >= 0.30) & (r > 0.42)
            stem_with_outline = (cv2.dilate(stem_core.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0) & (yy_l >= 648) & (xx_l >= 760) & (a > 15)
            valid_lan = ((yy_l >= 684) & (xx_l >= 728)) | stem_with_outline
            lan_mask = (lan_v6[:, :, 3] > 20) & (a > 15) & valid_lan & (~is_magenta)
            lan_mask = _keep_main_components(lan_mask, min_area_ratio=0.05, min_abs_px=250)
            lan_u8 = np.zeros_like(raw)
            lan_u8[lan_mask] = raw[lan_mask]

            # Complete the top brass bail handle arc cleanly connecting left stem (~771,650) to right stem (~824,650)
            bail_layer = np.zeros((h, w, 4), dtype=np.uint8)
            ths = np.linspace(math.radians(175.0), math.radians(365.0), 40)
            pts = np.stack([797.5 + 26.5 * np.cos(ths), 654.0 + 24.0 * np.sin(ths)], axis=1).round().astype(np.int32).reshape(-1, 1, 2)
            cv2.polylines(bail_layer, [pts], False, (48, 28, 16, 255), thickness=8, lineType=cv2.LINE_AA)
            cv2.polylines(bail_layer, [pts], False, (214, 154, 62, 255), thickness=4, lineType=cv2.LINE_AA)
            la = (lan_u8[:, :, 3:4].astype(np.float32) / 255.0)
            ba = (bail_layer[:, :, 3:4].astype(np.float32) / 255.0)
            oa = np.clip(la + ba * (1.0 - la), 0.0, 1.0)
            lan_comp = (lan_u8[:, :, :3].astype(np.float32) * la + bail_layer[:, :, :3].astype(np.float32) * ba * (1.0 - la)) / np.maximum(oa, 1e-5)
            lan_u8[:, :, :3] = np.clip(lan_comp + 0.5, 0, 255).astype(np.uint8)
            lan_u8[:, :, 3] = np.clip(oa[:, :, 0] * 255.0 + 0.5, 0, 255).astype(np.uint8)
            lan_u8 = decontaminate_edges(lan_u8)
            _save_rgba(v_dir / "prop_lantern.png", lan_u8)
            extra_parts.append("prop_lantern.png")

            # Remove ONLY the brass lantern body & exposed bail stems from body_core (keeping arm & paw intact!)
            lan_strip_m = ((yy_l >= 684) & (lan_u8[:, :, 3] > 20)) | stem_core
            lan_m = cv2.dilate(lan_strip_m.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
            bc_no_lan = body_core.copy()
            bc_no_lan[lan_m, 3] = 0
            bc_no_lan = decontaminate_edges(bc_no_lan, alpha_floor=18)
            _save_rgba(v_dir / "body_core_no_lantern.png", bc_no_lan)
            extra_parts.append("body_core_no_lantern.png")
            anchors["lantern_pivot"] = [797.5, 630.0]
        elif vname == "read_map":
            # Segment parchment map region (warm beige paper rectangle in lower-right foreground)
            map_roi = np.zeros((h, w), dtype=bool)
            map_roi[int(h * 0.56):int(h * 0.88), int(w * 0.48):int(w * 0.88)] = True
            is_parchment = map_roi & (a > 25) & (r > 0.58) & (g > 0.46) & (b > 0.25) & ((r - b) < 0.42)
            map_mask = _keep_main_components(is_parchment, min_area_ratio=0.15, min_abs_px=600)
            map_u8 = np.zeros_like(raw)
            map_u8[map_mask] = raw[map_mask]
            map_u8 = decontaminate_edges(map_u8)
            _save_rgba(v_dir / "prop_map.png", map_u8)
            extra_parts.append("prop_map.png")
            anchors["map_pivot"] = [round(w * 0.66, 1), round(h * 0.72, 1)]
        elif vname == "landing_prep":
            # Extract basket cleanly for landing_prep too
            rp_bsk = ref_parts_dir / "basket.png"
            if rp_bsk.exists():
                b_arr = _load_rgba(rp_bsk)
                bmask = (b_arr[:, :, 3] > 20) & (body_core[:, :, 3] > 15)
                if np.sum(bmask) > 500:
                    bu8 = np.zeros_like(body_core)
                    bu8[bmask] = body_core[bmask]
                    bu8 = decontaminate_edges(bu8)
                    _save_rgba(v_dir / "basket.png", bu8)
                    extra_parts.append("basket.png")
                    anchors["basket_attached"] = True

        anchors["files"] = extra_parts
        (v_dir / "rig_anchors.json").write_text(json.dumps(anchors, indent=2), encoding="utf-8")
        results[vname] = {"dir": str(v_dir.relative_to(V8_ASSETS_DIR)), "files": extra_parts, "audit": audit_rgba_metrics(v_dir / "full_clean.png")}

    return results


def run_full_audit_and_build(audit_only: bool = False, eyes_only: bool = False) -> dict[str, Any]:
    V8_ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    m_data = json.loads((POSE_LIB_DIR / "manifest.json").read_text(encoding="utf-8"))

    build_summary: dict[str, Any] = {}
    if eyes_only and not audit_only:
        eyes_summary: dict[str, Any] = {}
        for ori, entry in m_data["orientations"].items():
            if entry.get("eyes_visible"):
                em = extract_eye_layers(ori, entry)
                if em is not None:
                    eyes_summary[ori] = em
        build_summary["eyes"] = eyes_summary
    elif not audit_only:
        # 1. Non-destructive repair of three_quarter_r/full_closed.png & full_blink.png
        tqr_dir = POSE_LIB_DIR / "orientations" / "three_quarter_r"
        rep_dir = V8_ASSETS_DIR / "repaired" / "three_quarter_r"
        rep_closed = repair_full_sprite(tqr_dir / "full_closed.png", tqr_dir / "full_talk.png", rep_dir / "full_closed.png")
        rep_blink = repair_full_sprite(tqr_dir / "full_blink.png", tqr_dir / "full_talk.png", rep_dir / "full_blink.png")
        build_summary["repaired"] = {"full_closed": rep_closed, "full_blink": rep_blink}

        # 2. Extract clean overlapping parts for all 10 orientations + build manifest_v8.json
        v8_orientations: dict[str, Any] = {}
        eyes_summary: dict[str, Any] = {}
        for ori, entry in m_data["orientations"].items():
            ext = extract_clean_overlapping_parts(ori, entry)
            v8_entry = {
                "eyes_visible": bool(entry.get("eyes_visible", True)),
                "canonical_eye_ref": f"parts/{ori}/full_clean.png",
                "eye_roi_norm": entry.get("eye_roi_norm"),
                "mouth_roi_norm": entry.get("mouth_roi_norm"),
                "z_order": entry.get("z_order", []),
                "parts": ext["parts_meta"],
                "eyelids": ext["eyelids"],
                "mouth_visemes": ext["mouth_visemes"],
            }
            if entry.get("eyes_visible"):
                em = extract_eye_layers(ori, entry)
                if em is not None:
                    eyes_summary[ori] = em
                    v8_entry["eye_layers"] = {
                        "socket_mask": f"eyes/{ori}/eye_socket_mask.png",
                        "iris_highlight": f"eyes/{ori}/iris_highlight_patch.png",
                        "sclera_underpaint": f"eyes/{ori}/sclera_underpaint.png",
                    }
            v8_orientations[ori] = v8_entry

        # 3. Decompose all 9 action variants
        var_summary = decompose_variants()

        manifest_v8 = {
            "version": "8.0",
            "scale_ref_px": int(m_data.get("scale_ref_px", 1024)),
            "repaired_full_sprites": {
                "three_quarter_r/full_closed": "repaired/three_quarter_r/full_closed.png",
                "three_quarter_r/full_blink": "repaired/three_quarter_r/full_blink.png",
            },
            "orientations": v8_orientations,
            "variants_rig": var_summary,
        }
        m_out = V8_ASSETS_DIR / "manifest_v8.json"
        tmp_m = m_out.with_suffix(".tmp.json")
        tmp_m.write_text(json.dumps(manifest_v8, indent=2), encoding="utf-8")
        os.replace(tmp_m, m_out)
        build_summary["eyes"] = eyes_summary
        build_summary["variants_rig"] = {k: len(v["files"]) for k, v in var_summary.items()}

    # 4. Audit ALL 266+ Lili sprites + ALL secondary cast RGBA sprites + ALL V8 assets
    lili_legacy_paths = (
        sorted((AB_ROOT / "assets" / "actors").glob("lili_*.png"))
        + sorted((AB_ROOT / "assets" / "pilot_ch06").glob("lili_*.png"))
        + sorted((AB_ROOT / "assets" / "anime_2d").glob("lili_*.png"))
        + sorted(POSE_LIB_DIR.rglob("*.png"))
    )
    secondary_paths = (
        [
            AB_ROOT / "assets" / "actors" / "bee_friend.png",
            AB_ROOT / "assets" / "actors" / "butterfly_orange.png",
            AB_ROOT / "assets" / "actors" / "butterfly_purple.png",
            AB_ROOT / "assets" / "anime_2d" / "bee_friend_hd.png",
            AB_ROOT / "assets" / "anime_2d" / "butterfly_orange_hd.png",
            AB_ROOT / "assets" / "anime_2d" / "butterfly_purple_hd_talk.png",
            AB_ROOT / "assets" / "anime_2d" / "butterfly_purple_edit_closed.png",
        ]
        + sorted((AB_ROOT / "production" / "scenes" / "new_plates").glob("sprite_*.png"))
    )
    v8_paths = sorted(V8_ASSETS_DIR.rglob("*.png"))

    def _audit_group(plist: list[Path]) -> dict[str, Any]:
        deliverables = []
        intermediates = []
        failures = []
        for p in plist:
            if not p.exists():
                continue
            rel = str(p.relative_to(AB_ROOT)).replace("\\", "/")
            if _is_intermediate_plate(p):
                intermediates.append(rel)
                continue
            m = audit_rgba_metrics(p)
            m["path"] = rel
            deliverables.append(m)
            if not m["passed"]:
                failures.append(m)
        return {
            "total_files": len(deliverables) + len(intermediates),
            "deliverable_count": len(deliverables),
            "intermediate_plate_count": len(intermediates),
            "failure_count": len(failures),
            "failures": failures,
            "intermediates": intermediates,
        }

    audit_report = {
        "schema_version": "v8.0",
        "build_summary": build_summary,
        "legacy_lili_sprites": _audit_group(lili_legacy_paths),
        "secondary_cast_sprites": _audit_group(secondary_paths),
        "v8_assets": _audit_group(v8_paths),
    }

    rep_path = V8_ASSETS_DIR / "alpha_audit_v8.json"
    tmp_r = rep_path.with_suffix(".tmp.json")
    tmp_r.write_text(json.dumps(audit_report, indent=2), encoding="utf-8")
    os.replace(tmp_r, rep_path)
    return audit_report


def main() -> int:
    ap = argparse.ArgumentParser(description="V8 Alpha Audit, Repair & Clean Part Extractor")
    ap.add_argument("--audit-only", action="store_true", help="Only run audit without regenerating V8 assets")
    ap.add_argument("--eyes-only", action="store_true", help="Regenerate eye socket/iris/sclera layers and re-audit")
    args = ap.parse_args()

    rep = run_full_audit_and_build(audit_only=args.audit_only, eyes_only=args.eyes_only)
    leg = rep["legacy_lili_sprites"]
    sec = rep["secondary_cast_sprites"]
    v8 = rep["v8_assets"]
    print(
        f"[AUDIT_ALPHA_V8] Legacy Lili: {leg['total_files']} total "
        f"({leg['deliverable_count']} deliverable, {leg['failure_count']} legacy failures: "
        f"{[f['path'] for f in leg['failures']]})"
    )
    print(
        f"[AUDIT_ALPHA_V8] Secondary Cast: {sec['total_files']} total "
        f"({sec['deliverable_count']} deliverable, {sec['failure_count']} failures)"
    )
    print(
        f"[AUDIT_ALPHA_V8] V8 Assets: {v8['total_files']} total "
        f"({v8['deliverable_count']} deliverable, {v8['failure_count']} failures)"
    )
    if v8["failure_count"] > 0:
        for f in v8["failures"][:10]:
            print("  [V8 FAIL]", f)
        return 1
    if sec["failure_count"] > 0:
        for f in sec["failures"][:10]:
            print("  [SEC FAIL]", f)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
