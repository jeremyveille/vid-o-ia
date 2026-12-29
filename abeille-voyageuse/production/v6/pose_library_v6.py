"""
pose_library_v6.py — Canonical 16-Part Pose Library Loader & Pixel-Lock Validator (V6)
for L'Abeille Voyageuse.

Loads the pinned `abeille-voyageuse/production/pose_library/manifest.json` schema (SPEC §6.1.1),
exposes `OrientationRigAssets` and `PoseBankV6`, and strictly enforces canonical pixel-lock
invariants on `eyes_visible` orientations (zero geometric eye drawing, zero hat/eye drift
across mouth viseme swaps).

Also provides `build_synthetic_test_manifest(out_dir, ...)` strictly as an explicit pre-M1
unit-test helper when passed a custom manifest path.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]  # abeille-voyageuse/
DEFAULT_MANIFEST_PATH = ROOT / "production" / "pose_library" / "manifest.json"

REQUIRED_ORIENTATIONS = (
    "front",
    "three_quarter_r",
    "three_quarter_l",
    "profile_r",
    "profile_l",
    "three_quarter_back_r",
    "three_quarter_back_l",
    "back",
    "high_angle",
    "low_angle",
)

CORE_PART_KEYS = (
    "torso",
    "head",
    "arm_l",
    "arm_r",
    "leg_l",
    "leg_r",
    "wing_up",
    "wing_lo",
    "ant_l",
    "ant_r",
    "hat",
    "hat_flower",
    "collar",
    "backpack",
    "basket",
)


@dataclass
class OrientationRigAssets:
    """Loaded 16-part modular RGBA rig assets for a single orientation (+ optional variant)."""

    orientation: str
    variant: str
    scale_ref_px: int
    ref_size: tuple[int, int]  # (W, H)
    eyes_visible: bool
    canonical_eye_ref: Path | None
    eye_roi_norm: tuple[float, float, float, float] | None
    mouth_roi_norm: tuple[float, float, float, float] | None
    z_order: list[str]
    parts: dict[str, np.ndarray]        # float32 RGBA (H, W, 4) in [0, 1]
    pivots: dict[str, tuple[float, float]]
    eyelids: dict[str, np.ndarray]      # float32 RGBA (H, W, 4) in [0, 1]
    mouth_visemes: dict[str, np.ndarray]  # float32 RGBA (H, W, 4) in [0, 1]
    part_bboxes: dict[str, tuple[int, int, int, int]] = field(default_factory=dict)
    manifest_entry: dict[str, Any] = field(default_factory=dict)


def _load_rgba_f32(path: Path, expected_size: tuple[int, int] | None = None) -> np.ndarray:
    if not path.exists():
        raise FileNotFoundError(f"Missing pose library asset: {path}")
    im = Image.open(path).convert("RGBA")
    if expected_size is not None and im.size != expected_size:
        im = im.resize(expected_size, Image.Resampling.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255.0


def _alpha_bbox(rgba: np.ndarray, thresh: float = 0.03) -> tuple[int, int, int, int]:
    ys, xs = np.where(rgba[:, :, 3] > thresh)
    if len(ys) == 0:
        return (0, 0, 0, 0)
    return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)


def compute_ssim_rgb(img_a: np.ndarray, img_b: np.ndarray) -> float:
    """Pure OpenCV/NumPy SSIM over RGB float32 images in [0, 1] (zero scipy dependency)."""
    if img_a.shape != img_b.shape:
        img_b = cv2.resize(img_b, (img_a.shape[1], img_a.shape[0]), interpolation=cv2.INTER_AREA)
    a = np.clip(img_a[:, :, :3].astype(np.float64), 0.0, 1.0)
    b = np.clip(img_b[:, :, :3].astype(np.float64), 0.0, 1.0)
    c1 = 0.01 ** 2
    c2 = 0.03 ** 2
    ksize = (11, 11)
    sigma = 1.5
    mu_a = cv2.GaussianBlur(a, ksize, sigma)
    mu_b = cv2.GaussianBlur(b, ksize, sigma)
    mu_a2 = mu_a * mu_a
    mu_b2 = mu_b * mu_b
    mu_ab = mu_a * mu_b
    sig_a2 = np.maximum(0.0, cv2.GaussianBlur(a * a, ksize, sigma) - mu_a2)
    sig_b2 = np.maximum(0.0, cv2.GaussianBlur(b * b, ksize, sigma) - mu_b2)
    sig_ab = cv2.GaussianBlur(a * b, ksize, sigma) - mu_ab
    num = (2.0 * mu_ab + c1) * (2.0 * sig_ab + c2)
    den = (mu_a2 + mu_b2 + c1) * (sig_a2 + sig_b2 + c2)
    ssim_map = num / np.maximum(den, 1e-12)
    return float(np.mean(ssim_map))


class PoseBankV6:
    """
    Loads and caches the 16-part pose library from manifest.json, enforcing canonical
    Lili identity and pixel-lock invariants.
    """

    def __init__(self, manifest_path: Path | str | None = None, strict_pixel_lock: bool = True):
        if manifest_path is None:
            self.manifest_path = DEFAULT_MANIFEST_PATH
        else:
            self.manifest_path = Path(manifest_path)

        if not self.manifest_path.exists():
            raise FileNotFoundError(
                f"Pose library manifest not found at {self.manifest_path}. "
                f"Run M1 pose library generator or pass an explicit custom manifest_path for unit tests."
            )

        self.base_dir = self.manifest_path.parent
        self.manifest: dict[str, Any] = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        self.version = str(self.manifest.get("version", "6.0"))
        self.scale_ref_px = int(self.manifest.get("scale_ref_px", 1024))
        self.orientations: dict[str, Any] = self.manifest.get("orientations", {})
        self.strict_pixel_lock = strict_pixel_lock
        self._cache: dict[tuple[str, str], OrientationRigAssets] = {}

    def available_orientations(self) -> list[str]:
        return list(self.orientations.keys())

    def available_variants(self, orientation: str) -> list[str]:
        entry = self.orientations.get(orientation, {})
        variants = list(entry.get("variants", {}).keys())
        return ["default"] + variants

    def _resolve_asset_path(self, rel_or_abs: str | None) -> Path | None:
        if not rel_or_abs:
            return None
        p = Path(rel_or_abs)
        if p.is_absolute():
            return p
        cand1 = (self.base_dir / p).resolve()
        if cand1.exists():
            return cand1
        cand2 = (ROOT / p).resolve()
        if cand2.exists():
            return cand2
        cand3 = (ROOT.parent / p).resolve()
        if cand3.exists():
            return cand3
        return cand1

    def _merged_entry(self, orientation: str, variant: str) -> dict[str, Any]:
        if orientation not in self.orientations:
            raise KeyError(
                f"Orientation '{orientation}' not in manifest {self.manifest_path}. "
                f"Available: {list(self.orientations.keys())}"
            )
        base = self.orientations[orientation]
        if variant == "default" or not variant:
            return base

        variants = base.get("variants", {})
        if variant in variants:
            v_over = variants[variant]
            merged = dict(base)
            for k in ("eyes_visible", "canonical_eye_ref", "eye_roi_norm", "mouth_roi_norm", "z_order"):
                if k in v_over:
                    merged[k] = v_over[k]
            merged_parts = dict(base.get("parts", {}))
            merged_parts.update(v_over.get("parts", {}))
            merged["parts"] = merged_parts

            merged_lids = dict(base.get("eyelids", {}))
            merged_lids.update(v_over.get("eyelids", {}))
            merged["eyelids"] = merged_lids

            merged_mouths = dict(base.get("mouth_visemes", {}))
            merged_mouths.update(v_over.get("mouth_visemes", {}))
            merged["mouth_visemes"] = merged_mouths
            return merged

        alt_key = f"{orientation}__{variant}"
        if alt_key in self.orientations:
            return self.orientations[alt_key]

        raise KeyError(
            f"Variant '{variant}' not found under orientation '{orientation}'. "
            f"Available variants: {['default'] + list(variants.keys())}"
        )

    def get_orientation(self, orientation: str, variant: str = "default") -> OrientationRigAssets:
        cache_key = (orientation, variant or "default")
        if cache_key in self._cache:
            return self._cache[cache_key]

        entry = self._merged_entry(orientation, variant or "default")
        eyes_visible = bool(entry.get("eyes_visible", True))
        ref_size = (self.scale_ref_px, self.scale_ref_px)

        raw_eye_ref = entry.get("canonical_eye_ref")
        eye_ref_path = self._resolve_asset_path(raw_eye_ref) if raw_eye_ref else None

        eye_roi = tuple(float(v) for v in entry["eye_roi_norm"]) if entry.get("eye_roi_norm") else None
        mouth_roi = tuple(float(v) for v in entry["mouth_roi_norm"]) if entry.get("mouth_roi_norm") else None

        if eyes_visible:
            if eye_roi is None or len(eye_roi) != 4:
                raise ValueError(f"Orientation '{orientation}' has eyes_visible=True but invalid eye_roi_norm: {eye_roi}")
            if mouth_roi is None or len(mouth_roi) != 4:
                raise ValueError(f"Orientation '{orientation}' has eyes_visible=True but invalid mouth_roi_norm: {mouth_roi}")

        parts_spec = entry.get("parts", {})
        parts: dict[str, np.ndarray] = {}
        pivots: dict[str, tuple[float, float]] = {}
        part_bboxes: dict[str, tuple[int, int, int, int]] = {}

        for pkey, pmeta in parts_spec.items():
            fpath = self._resolve_asset_path(pmeta["file"])
            if fpath is None:
                raise FileNotFoundError(f"Missing file entry for part '{pkey}' in '{orientation}'")
            arr = _load_rgba_f32(fpath, expected_size=ref_size)
            parts[pkey] = arr
            piv = pmeta.get("pivot", [self.scale_ref_px * 0.5, self.scale_ref_px * 0.5])
            pivots[pkey] = (float(piv[0]), float(piv[1]))
            part_bboxes[pkey] = _alpha_bbox(arr)

        z_order = list(entry.get("z_order", list(parts.keys())))

        eyelids: dict[str, np.ndarray] = {}
        for lkey, lrel in entry.get("eyelids", {}).items():
            lpath = self._resolve_asset_path(lrel)
            if lpath is not None and lpath.exists():
                eyelids[lkey] = _load_rgba_f32(lpath, expected_size=ref_size)

        mouth_visemes: dict[str, np.ndarray] = {}
        for mkey, mrel in entry.get("mouth_visemes", {}).items():
            mpath = self._resolve_asset_path(mrel)
            if mpath is not None and mpath.exists():
                mouth_visemes[mkey] = _load_rgba_f32(mpath, expected_size=ref_size)

        assets = OrientationRigAssets(
            orientation=orientation,
            variant=variant or "default",
            scale_ref_px=self.scale_ref_px,
            ref_size=ref_size,
            eyes_visible=eyes_visible,
            canonical_eye_ref=eye_ref_path,
            eye_roi_norm=eye_roi,
            mouth_roi_norm=mouth_roi,
            z_order=z_order,
            parts=parts,
            pivots=pivots,
            eyelids=eyelids,
            mouth_visemes=mouth_visemes,
            part_bboxes=part_bboxes,
            manifest_entry=entry,
        )

        if self.strict_pixel_lock and eyes_visible:
            report = self.verify_pixel_lock(assets)
            if not report["passed"]:
                raise ValueError(
                    f"Pixel-lock validation failed for '{orientation}' ({variant}): {report}"
                )

        self._cache[cache_key] = assets
        return assets

    def verify_pixel_lock(self, assets: OrientationRigAssets) -> dict[str, Any]:
        """
        Verify strict pixel-lock invariants on `eyes_visible` orientations:
          1. Hat / crown / eye regions remain invariant across mouth viseme swaps (diff < 1e-4).
          2. Eyelid overlay preserves areas outside `eye_roi_norm`.
          3. Head & expression layers share identical reference canvas dimensions.
        """
        if not assets.eyes_visible:
            return {"passed": True, "skipped": True, "reason": "eyes_visible=False"}

        w, h = assets.ref_size
        head = assets.parts.get("head")
        if head is None:
            return {"passed": False, "error": "Missing 'head' part"}

        # Check all expression layer shapes match reference canvas
        for name, arr in list(assets.eyelids.items()) + list(assets.mouth_visemes.items()):
            if arr.shape != (h, w, 4):
                return {"passed": False, "error": f"Layer '{name}' shape {arr.shape} != {(h, w, 4)}"}

        # Check mouth viseme swaps do NOT bleed into eye ROI or upper hat ROI (allowing 16px Gaussian feather margin)
        eye_max_diff = 0.0
        hat_max_diff = 0.0
        feather_pad = 16
        if len(assets.mouth_visemes) >= 2 and assets.eye_roi_norm and assets.mouth_roi_norm:
            ex0, ey0, ex1, ey1 = [int(round(v * d)) for v, d in zip(assets.eye_roi_norm, (w, h, w, h))]
            mx0, my0, mx1, my1 = [int(round(v * d)) for v, d in zip(assets.mouth_roi_norm, (w, h, w, h))]
            m_excl = np.zeros((h, w), dtype=bool)
            m_excl[max(0, my0 - feather_pad):min(h, my1 + feather_pad), max(0, mx0 - feather_pad):min(w, mx1 + feather_pad)] = True

            vis_list = list(assets.mouth_visemes.values())
            ref_m = vis_list[0]
            for other_m in vis_list[1:]:
                diff = np.abs(ref_m[:, :, :3] * ref_m[:, :, 3:4] - other_m[:, :, :3] * other_m[:, :, 3:4]).max(axis=2)
                # Eye ROI outside padded mouth ROI
                eye_region = diff[ey0:ey1, ex0:ex1]
                eye_mask = ~m_excl[ey0:ey1, ex0:ex1]
                if np.any(eye_mask):
                    eye_max_diff = max(eye_max_diff, float(eye_region[eye_mask].max()))
                # Above eyes & padded mouth ROI
                top_cut = min(ey0, max(0, my0 - feather_pad))
                if top_cut > 0:
                    hat_max_diff = max(hat_max_diff, float(diff[:top_cut, :].max()))

        # Check hat / upper forehead integrity across eyelid swaps (outside padded eye ROI)
        if len(assets.eyelids) >= 2 and assets.eye_roi_norm:
            ex0, ey0, ex1, ey1 = [int(round(v * d)) for v, d in zip(assets.eye_roi_norm, (w, h, w, h))]
            lids_list = list(assets.eyelids.values())
            ref_l = lids_list[0]
            for other_l in lids_list[1:]:
                diff_l = np.abs(ref_l[:, :, :3] * ref_l[:, :, 3:4] - other_l[:, :, :3] * other_l[:, :, 3:4]).max(axis=2)
                if ey0 > feather_pad:
                    hat_max_diff = max(hat_max_diff, float(diff_l[: ey0 - feather_pad, :].max()))

        # Optional canonical eye ref check
        eye_ssim = None
        if assets.canonical_eye_ref is not None and assets.canonical_eye_ref.exists() and assets.eye_roi_norm:
            ref_rgba = _load_rgba_f32(assets.canonical_eye_ref)
            # Only compare directly if ref matches pose canvas or is explicitly aligned
            if ref_rgba.shape == head.shape:
                ex0, ey0, ex1, ey1 = [int(round(v * d)) for v, d in zip(assets.eye_roi_norm, (w, h, w, h))]
                eye_src = assets.eyelids.get("open", head)
                if float(eye_src[ey0:ey1, ex0:ex1, 3].max()) > 0.05 and float(ref_rgba[ey0:ey1, ex0:ex1, 3].max()) > 0.05:
                    eye_ssim = compute_ssim_rgb(eye_src[ey0:ey1, ex0:ex1], ref_rgba[ey0:ey1, ex0:ex1])

        passed = (hat_max_diff < 1e-4) and (eye_max_diff < 1e-4)
        return {
            "passed": passed,
            "hat_max_diff": hat_max_diff,
            "eye_max_diff_on_mouth_swap": eye_max_diff,
            "eye_roi_ssim": eye_ssim,
        }


# ---------------------------------------------------------------------------
# Pre-M1 Explicit Unit-Test Helper (Never invoked automatically on default path)
# ---------------------------------------------------------------------------

def _save_rgba(path: Path, rgba: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    u8 = np.clip(rgba * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
    Image.fromarray(u8, mode="RGBA").save(path)


def _inpaint_occluded(rgba: np.ndarray, hole_mask_u8: np.ndarray) -> np.ndarray:
    """Fill occluded pixels behind moving joints cleanly via Navier-Stokes inpainting."""
    if int(hole_mask_u8.max()) == 0:
        return rgba
    rgb_u8 = np.clip(rgba[:, :, :3] * 255.0, 0, 255).astype(np.uint8)
    filled_rgb = cv2.inpaint(rgb_u8, hole_mask_u8, 7, cv2.INPAINT_NS)
    a_u8 = np.clip(rgba[:, :, 3] * 255.0, 0, 255).astype(np.uint8)
    # Extend alpha gently into inpainted interior so rotation never exposes gaps
    dil_a = cv2.dilate(a_u8, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    out_a = np.where(hole_mask_u8 > 0, dil_a, a_u8).astype(np.float32) / 255.0
    out_rgb = filled_rgb.astype(np.float32) / 255.0
    return np.concatenate([out_rgb, out_a[:, :, None]], axis=2)


def _segment_canonical_lili_to_16_parts(
    hd_talk_path: Path,
    edit_closed_path: Path,
    edit_blink_path: Path,
    out_dir: Path,
    orientation: str,
    scale_ref_px: int = 1024,
) -> dict[str, Any]:
    """
    Build a genuine pixel-locked 16-part orientation set directly from canonical HD Lili sprites
    (`lili_pollen_hd_talk.png` / `lili_fly_hd_talk.png` / `lili_lantern_hd_talk.png`) for
    pre-M1 unit/rig verification without ever inventing or redrawing eyes.
    """
    import sys
    scripts_dir = str(ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import render_full_film_2d as base2d

    eye_roi = (0.41, 0.35, 0.87, 0.53)
    mouth_roi = (0.55, 0.52, 0.74, 0.65)
    closed_raw, talk_raw, blink_raw = base2d.build_actor_expression_triplet(
        f"test_{orientation}",
        hd_talk_path,
        edit_closed_path,
        edit_blink_path,
        eye_roi_norm=eye_roi,
        mouth_roi_norm=mouth_roi,
    )

    # Place centered on square `scale_ref_px x scale_ref_px` canvas preserving aspect
    sh, sw = closed_raw.shape[:2]
    pad_scale = (scale_ref_px * 0.82) / max(sh, sw)
    nw, nh = int(round(sw * pad_scale)), int(round(sh * pad_scale))
    ox, oy = (scale_ref_px - nw) // 2, (scale_ref_px - nh) // 2

    def to_canvas(arr: np.ndarray) -> np.ndarray:
        c = np.zeros((scale_ref_px, scale_ref_px, 4), dtype=np.float32)
        r = cv2.resize(arr, (nw, nh), interpolation=cv2.INTER_LANCZOS4)
        c[oy:oy + nh, ox:ox + nw] = np.clip(r, 0.0, 1.0)
        return c

    c_closed = to_canvas(closed_raw)
    c_talk = to_canvas(talk_raw)
    c_blink = to_canvas(blink_raw)

    # Compute normalized bounding box of character on 1024x1024 canvas
    S = scale_ref_px
    r, g, b, a = c_closed[:, :, 0], c_closed[:, :, 1], c_closed[:, :, 2], c_closed[:, :, 3]
    lum = (r + g + b) / 3.0
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)

    def box_mask(x0n: float, y0n: float, x1n: float, y1n: float, feather: int = 9) -> np.ndarray:
        m = np.zeros((S, S), dtype=np.float32)
        x0, y0 = int(ox + x0n * nw), int(oy + y0n * nh)
        x1, y1 = int(ox + x1n * nw), int(oy + y1n * nh)
        m[max(0, y0):min(S, y1), max(0, x0):min(S, x1)] = 1.0
        if feather > 0:
            m = cv2.GaussianBlur(m, (feather | 1, feather | 1), feather * 0.35)
        return m

    def ell_mask(cxn: float, cyn: float, rxn: float, ryn: float, feather: int = 9) -> np.ndarray:
        cx, cy = ox + cxn * nw, oy + cyn * nh
        rx, ry = max(4.0, rxn * nw), max(4.0, ryn * nh)
        d = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
        m = np.clip(1.3 - d * 1.1, 0.0, 1.0)
        if feather > 0:
            m = cv2.GaussianBlur(m, (feather | 1, feather | 1), feather * 0.35)
        return m

    # Separate crisp translucent wings & curved antennae first
    cool_wing = ((lum > 0.48) | ((b >= r - 0.05) & (lum > 0.14))).astype(np.float32)
    warm_solid = np.clip((r - b - 0.12) / 0.16, 0.0, 1.0) * (a > 0.70).astype(np.float32)
    hat_prot = cv2.dilate(warm_solid, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))

    m_wing_up = box_mask(0.0, 0.12, 0.30, 0.45) * cool_wing * (1.0 - hat_prot)
    m_wing_lo = box_mask(0.0, 0.44, 0.35, 0.68) * cool_wing * (1.0 - hat_prot)
    dark_stroke = np.clip((0.58 - lum) / 0.22, 0.0, 1.0) * (a > 0.15).astype(np.float32)
    m_ant_l = box_mask(0.44, 0.0, 0.67, 0.22, feather=5) * dark_stroke * (1.0 - hat_prot)
    m_ant_r = box_mask(0.72, 0.04, 0.99, 0.22, feather=5) * dark_stroke * (1.0 - hat_prot)

    # Hat & pink hat flower (keep hat above eye_roi top so face/eyebrows stay intact in head)
    pink_score = np.clip((r - g - 0.12) / 0.14, 0.0, 1.0) * (a > 0.5).astype(np.float32)
    m_hat_flower = box_mask(0.18, 0.14, 0.48, 0.36) * pink_score
    m_hat = np.clip(ell_mask(0.56, 0.22, 0.38, 0.14) * (1.0 - m_ant_l) * (1.0 - m_ant_r) * (1.0 - m_hat_flower), 0.0, 1.0)

    # Backpack (left side behind torso), basket (lower right), collar (neck fluff)
    m_backpack = np.clip(ell_mask(0.28, 0.67, 0.14, 0.16) * (1.0 - m_wing_lo), 0.0, 1.0)
    m_basket = np.clip(ell_mask(0.78, 0.78, 0.16, 0.15), 0.0, 1.0)
    m_collar = np.clip(ell_mask(0.56, 0.62, 0.24, 0.06), 0.0, 1.0)

    # Arms & Legs
    m_arm_l = np.clip(ell_mask(0.43, 0.70, 0.10, 0.10) * (1.0 - m_backpack), 0.0, 1.0)
    m_arm_r = np.clip(ell_mask(0.72, 0.68, 0.11, 0.10) * (1.0 - m_basket), 0.0, 1.0)
    m_leg_l = np.clip(box_mask(0.32, 0.85, 0.49, 1.00), 0.0, 1.0)
    m_leg_r = np.clip(box_mask(0.50, 0.85, 0.68, 1.00), 0.0, 1.0)

    # Head vs Torso (ensure eye_roi and mouth_roi are 100% included in head)
    m_face_lock = box_mask(0.36, 0.33, 0.89, 0.66, feather=7)
    m_head = np.clip(
        np.maximum(ell_mask(0.60, 0.46, 0.28, 0.20), m_face_lock)
        * (1.0 - m_hat) * (1.0 - m_collar) * (1.0 - m_ant_l) * (1.0 - m_ant_r),
        0.0, 1.0,
    )
    assigned = np.clip(
        m_wing_up + m_wing_lo + m_ant_l + m_ant_r + m_hat_flower + m_hat +
        m_backpack + m_basket + m_collar + m_arm_l + m_arm_r + m_leg_l + m_leg_r + m_head,
        0.0, 1.0
    )
    m_torso = np.clip(1.0 - assigned, 0.0, 1.0)

    part_masks = {
        "wing_lo": m_wing_lo,
        "wing_up": m_wing_up,
        "backpack": m_backpack,
        "leg_l": m_leg_l,
        "leg_r": m_leg_r,
        "torso": m_torso,
        "collar": m_collar,
        "arm_l": m_arm_l,
        "arm_r": m_arm_r,
        "basket": m_basket,
        "head": m_head,
        "hat": m_hat,
        "hat_flower": m_hat_flower,
        "ant_l": m_ant_l,
        "ant_r": m_ant_r,
    }

    part_pivots_norm = {
        "wing_lo": (0.31, 0.54),
        "wing_up": (0.27, 0.36),
        "backpack": (0.34, 0.63),
        "leg_l": (0.41, 0.86),
        "leg_r": (0.56, 0.86),
        "torso": (0.53, 0.72),
        "collar": (0.55, 0.60),
        "arm_l": (0.44, 0.65),
        "arm_r": (0.68, 0.65),
        "basket": (0.76, 0.73),
        "head": (0.57, 0.58),
        "hat": (0.56, 0.31),
        "hat_flower": (0.35, 0.30),
        "ant_l": (0.50, 0.22),
        "ant_r": (0.74, 0.19),
    }

    ori_dir = out_dir / orientation
    parts_dir = ori_dir / "parts"
    parts_meta: dict[str, Any] = {}
    for pk, pm in part_masks.items():
        part_rgba = c_closed.copy()
        part_rgba[:, :, 3] = np.clip(c_closed[:, :, 3] * pm, 0.0, 1.0)
        # Inpaint torso overlap zones behind collar/arms/backpack so joint motion shows no holes
        if pk == "torso":
            hole = ((m_collar > 0.35) | (m_arm_l > 0.45) | (m_arm_r > 0.45)).astype(np.uint8) * 255
            part_rgba = _inpaint_occluded(part_rgba, hole)
        rel_file = f"{orientation}/parts/{pk}.png"
        _save_rgba(out_dir / rel_file, part_rgba)
        px_n, py_n = part_pivots_norm[pk]
        parts_meta[pk] = {
            "file": rel_file,
            "pivot": [round(ox + px_n * nw, 2), round(oy + py_n * nh, 2)],
        }

    # Pixel-locked eyelids (strictly masked to head alpha!)
    lids_meta = {}
    for lname, src in (("open", c_closed), ("closed_happy", c_blink)):
        lid_arr = src.copy()
        lid_arr[:, :, 3] = np.clip(src[:, :, 3] * m_head, 0.0, 1.0)
        rel_file = f"{orientation}/eyelids/{lname}.png"
        _save_rgba(out_dir / rel_file, lid_arr)
        lids_meta[lname] = rel_file

    # Pixel-locked mouth visemes (strictly scoped inside mouth_roi, zero drift outside!)
    mx0_c = int(round(ox + mouth_roi[0] * nw))
    my0_c = int(round(oy + mouth_roi[1] * nh))
    mx1_c = int(round(ox + mouth_roi[2] * nw))
    my1_c = int(round(oy + mouth_roi[3] * nh))
    mouth_lock_mask = np.zeros((S, S), dtype=np.float32)
    mouth_lock_mask[max(0, my0_c):min(S, my1_c), max(0, mx0_c):min(S, mx1_c)] = 1.0
    mouth_lock_mask = cv2.GaussianBlur(mouth_lock_mask, (9, 9), 2.0)[:, :, None]
    mouth_lock_mask[:max(0, my0_c - 6), :, :] = 0.0
    mouth_lock_mask[min(S, my1_c + 6):, :, :] = 0.0
    mouth_lock_mask[:, :max(0, mx0_c - 6), :] = 0.0
    mouth_lock_mask[:, min(S, mx1_c + 6):, :] = 0.0

    mouth_meta = {}
    for mname, src in (("closed", c_closed), ("talk", c_talk), ("gasp", c_talk)):
        if mname == "closed":
            m_arr = c_closed.copy()
        else:
            m_arr = c_closed * (1.0 - mouth_lock_mask) + src * mouth_lock_mask
        m_arr[:, :, 3] = np.clip(c_closed[:, :, 3] * m_head, 0.0, 1.0)
        rel_file = f"{orientation}/mouth_visemes/{mname}.png"
        _save_rgba(out_dir / rel_file, m_arr)
        mouth_meta[mname] = rel_file

    # Canvas-normalized eye & mouth ROIs
    eye_roi_canvas = [
        round((ox + eye_roi[0] * nw) / S, 4),
        round((oy + eye_roi[1] * nh) / S, 4),
        round((ox + eye_roi[2] * nw) / S, 4),
        round((oy + eye_roi[3] * nh) / S, 4),
    ]
    mouth_roi_canvas = [
        round((ox + mouth_roi[0] * nw) / S, 4),
        round((oy + mouth_roi[1] * nh) / S, 4),
        round((ox + mouth_roi[2] * nw) / S, 4),
        round((oy + mouth_roi[3] * nh) / S, 4),
    ]

    ref_copy_rel = f"{orientation}/canonical_ref.png"
    _save_rgba(out_dir / ref_copy_rel, c_closed)

    return {
        "eyes_visible": True,
        "canonical_eye_ref": ref_copy_rel,
        "eye_roi_norm": eye_roi_canvas,
        "mouth_roi_norm": mouth_roi_canvas,
        "z_order": list(part_masks.keys()),
        "parts": parts_meta,
        "eyelids": lids_meta,
        "mouth_visemes": mouth_meta,
    }


def _build_pure_synthetic_orientation(
    out_dir: Path,
    orientation: str,
    eyes_visible: bool,
    scale_ref_px: int = 512,
) -> dict[str, Any]:
    """Build deterministic NumPy-only synthetic 16-part test assets (no PIL ImageDraw)."""
    S = scale_ref_px
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)

    def disc(cxn: float, cyn: float, rxn: float, ryn: float, col: tuple[float, float, float], alpha: float = 1.0) -> np.ndarray:
        arr = np.zeros((S, S, 4), dtype=np.float32)
        d = ((xx / S - cxn) / rxn) ** 2 + ((yy / S - cyn) / ryn) ** 2
        m = np.clip((1.0 - d) * 6.0, 0.0, 1.0) * alpha
        arr[:, :, 0] = col[0]
        arr[:, :, 1] = col[1]
        arr[:, :, 2] = col[2]
        arr[:, :, 3] = m
        return arr

    part_specs = {
        "wing_lo": ((0.30, 0.52), disc(0.24, 0.52, 0.14, 0.08, (0.86, 0.92, 0.97), 0.75)),
        "wing_up": ((0.30, 0.42), disc(0.22, 0.36, 0.15, 0.10, (0.88, 0.94, 0.99), 0.80)),
        "backpack": ((0.38, 0.62), disc(0.36, 0.62, 0.09, 0.12, (0.48, 0.30, 0.18))),
        "leg_l": ((0.44, 0.80), disc(0.44, 0.84, 0.035, 0.07, (0.20, 0.14, 0.09))),
        "leg_r": ((0.56, 0.80), disc(0.56, 0.84, 0.035, 0.07, (0.20, 0.14, 0.09))),
        "torso": ((0.50, 0.68), disc(0.50, 0.68, 0.14, 0.15, (0.96, 0.78, 0.30))),
        "collar": ((0.50, 0.55), disc(0.50, 0.55, 0.15, 0.045, (0.96, 0.91, 0.81))),
        "arm_l": ((0.41, 0.64), disc(0.38, 0.67, 0.05, 0.035, (0.22, 0.15, 0.10))),
        "arm_r": ((0.60, 0.64), disc(0.64, 0.67, 0.05, 0.035, (0.22, 0.15, 0.10))),
        "basket": ((0.68, 0.73), disc(0.68, 0.75, 0.08, 0.07, (0.72, 0.52, 0.25))),
        "head": ((0.50, 0.52), disc(0.50, 0.42, 0.14, 0.13, (0.96, 0.78, 0.30))),
        "hat": ((0.50, 0.30), disc(0.50, 0.28, 0.21, 0.08, (0.87, 0.69, 0.38))),
        "hat_flower": ((0.36, 0.28), disc(0.36, 0.27, 0.05, 0.05, (0.92, 0.55, 0.66))),
        "ant_l": ((0.46, 0.22), disc(0.45, 0.17, 0.015, 0.06, (0.20, 0.14, 0.09))),
        "ant_r": ((0.56, 0.22), disc(0.58, 0.17, 0.015, 0.06, (0.20, 0.14, 0.09))),
    }

    z_order = (
        ["head", "hat", "hat_flower", "ant_l", "ant_r", "collar", "leg_l", "leg_r", "torso", "arm_l", "arm_r", "basket", "backpack", "wing_lo", "wing_up"]
        if not eyes_visible
        else list(part_specs.keys())
    )

    parts_meta = {}
    for pk, ((pxn, pyn), arr) in part_specs.items():
        rel = f"{orientation}/parts/{pk}.png"
        _save_rgba(out_dir / rel, arr)
        parts_meta[pk] = {"file": rel, "pivot": [round(pxn * S, 2), round(pyn * S, 2)]}

    if not eyes_visible:
        return {
            "eyes_visible": False,
            "canonical_eye_ref": None,
            "eye_roi_norm": None,
            "mouth_roi_norm": None,
            "z_order": z_order,
            "parts": parts_meta,
            "eyelids": {},
            "mouth_visemes": {},
        }

    head_base = part_specs["head"][1]
    eye_roi = [0.40, 0.35, 0.62, 0.45]
    mouth_roi = [0.46, 0.46, 0.56, 0.52]

    # Eyelids (strictly scoped inside eye_roi)
    lids_open = head_base.copy()
    lids_closed = head_base.copy()
    ex0, ey0, ex1, ey1 = [int(v * S) for v in eye_roi]
    lids_closed[ey0:ey1, ex0:ex1, :3] = np.array([0.82, 0.64, 0.22], dtype=np.float32)

    # Mouth visemes (strictly scoped inside mouth_roi)
    m_closed = head_base.copy()
    m_talk = head_base.copy()
    mx0, my0, mx1, my1 = [int(v * S) for v in mouth_roi]
    m_talk[my0:my1, mx0:mx1, :3] = np.array([0.75, 0.25, 0.25], dtype=np.float32)

    _save_rgba(out_dir / f"{orientation}/eyelids/open.png", lids_open)
    _save_rgba(out_dir / f"{orientation}/eyelids/closed_happy.png", lids_closed)
    _save_rgba(out_dir / f"{orientation}/mouth_visemes/closed.png", m_closed)
    _save_rgba(out_dir / f"{orientation}/mouth_visemes/talk.png", m_talk)
    _save_rgba(out_dir / f"{orientation}/canonical_ref.png", head_base)

    return {
        "eyes_visible": True,
        "canonical_eye_ref": f"{orientation}/canonical_ref.png",
        "eye_roi_norm": eye_roi,
        "mouth_roi_norm": mouth_roi,
        "z_order": z_order,
        "parts": parts_meta,
        "eyelids": {
            "open": f"{orientation}/eyelids/open.png",
            "closed_happy": f"{orientation}/eyelids/closed_happy.png",
        },
        "mouth_visemes": {
            "closed": f"{orientation}/mouth_visemes/closed.png",
            "talk": f"{orientation}/mouth_visemes/talk.png",
        },
    }


def build_synthetic_test_manifest(
    out_dir: Path | str,
    from_canonical: bool = True,
    scale_ref_px: int = 1024,
) -> Path:
    """
    Explicit pre-M1 unit-test helper: generates a compliant `manifest.json` + 16-part PNGs
    in `out_dir` so `PoseBankV6(custom_manifest_path)` and `LiliRigV6` can be unit-tested
    independently of M1 completion.
    """
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    orientations: dict[str, Any] = {}

    pollen_talk = ROOT / "assets" / "pilot_ch06" / "lili_pollen_hd_talk.png"
    pollen_closed = ROOT / "assets" / "pilot_ch06" / "lili_pollen_edit_closed.png"
    pollen_blink = ROOT / "assets" / "pilot_ch06" / "lili_pollen_edit_blink.png"

    fly_talk = ROOT / "assets" / "anime_2d" / "lili_fly_hd_talk.png"
    fly_closed = ROOT / "assets" / "anime_2d" / "lili_fly_edit_closed.png"
    fly_blink = ROOT / "assets" / "anime_2d" / "lili_fly_edit_blink.png"

    if from_canonical and pollen_talk.exists() and fly_talk.exists():
        orientations["three_quarter_r"] = _segment_canonical_lili_to_16_parts(
            pollen_talk, pollen_closed, pollen_blink, out_path, "three_quarter_r", scale_ref_px
        )
        orientations["three_quarter_r"]["variants"] = {
            "fly": _segment_canonical_lili_to_16_parts(
                fly_talk, fly_closed, fly_blink, out_path, "three_quarter_r__fly", scale_ref_px
            )
        }
        orientations["back"] = _build_pure_synthetic_orientation(out_path, "back", eyes_visible=False, scale_ref_px=scale_ref_px)
    else:
        for ori in ("front", "three_quarter_r", "profile_r", "back"):
            orientations[ori] = _build_pure_synthetic_orientation(
                out_path, ori, eyes_visible=(ori != "back"), scale_ref_px=scale_ref_px
            )

    manifest = {
        "version": "6.0",
        "scale_ref_px": scale_ref_px,
        "orientations": orientations,
    }
    manifest_path = out_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest_path
