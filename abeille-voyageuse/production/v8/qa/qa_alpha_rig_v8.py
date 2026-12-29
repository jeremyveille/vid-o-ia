"""
qa_alpha_rig_v8.py — Black-box M1 Acceptance Gate for L'Abeille Voyageuse V8.

Verifies per SPEC §7.2:
  1. Alpha & cleanliness across all V8 repaired sprites, overlapping parts, iris/sclera layers,
     decomposed variant sub-parts (forage_reach, hold_lantern, read_map, landing_prep, etc.),
     and all secondary cast sprites: white_opaque_box == 0.0%, corner_alpha == 0, white_fringe_px <= 2.
  2. Black-box LiliCinemaRigV8 tests:
     - All 13 independent parts produce measurable, isolated pixel changes when moved individually.
     - Neutral-gaze visemes: hat_max_diff == 0.0, eye_max_diff_on_visemes == 0.0.
     - Active gaze shifts (gaze != (0,0)): outer_eye_rim_diff == 0.0, eye_socket_ssim >= 0.92,
       iris_shift_px <= 3.5.
     - forage_reach maintains basket_alpha_area > 0.
     - Static AST guard on production/v8/rig/*.py (zero geometric PIL ellipse/arc eyes, no forbidden imports).
  3. M1 Benchmark clips (bench/tech_*.mp4) decode cleanly at 1080p30 CFR + architecture/benchmark docs.
  4. Canonical Reference Sheets (sheets/PLANCHE_POSES_CANONIQUES_V8.* & PLANCHE_EXPRESSIONS_CANONIQUES_V8.*)
     exist at high resolution (>= 1920x1080).

Writes report to production/v8/qa/qa_alpha_rig_v8_report.json.
"""
from __future__ import annotations

import ast
import importlib.util
import inspect
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
V8_DIR = HERE.parent
PRODUCTION_DIR = V8_DIR.parent
PROJECT_DIR = PRODUCTION_DIR.parent

ASSETS_V8_DIR = V8_DIR / "assets"
RIG_V8_DIR = V8_DIR / "rig"
BENCH_V8_DIR = V8_DIR / "bench"
SHEETS_V8_DIR = V8_DIR / "sheets"
POSE_MANIFEST = PRODUCTION_DIR / "pose_library" / "manifest.json"
REPORT_PATH = HERE / "qa_alpha_rig_v8_report.json"

FORBIDDEN_IMPORTS = {"scipy", "torch", "librosa", "soundfile", "pydub"}
EYES_VISIBLE_ORIENTATIONS = [
    "three_quarter_r",
    "front",
    "three_quarter_l",
    "profile_r",
    "profile_l",
    "high_angle",
    "low_angle",
]
REQUIRED_VARIANTS = ["forage_reach", "hold_lantern", "read_map", "landing_prep"]
REQUIRED_BENCH_CLIPS = [
    "tech_a_articulated.mp4",
    "tech_b_mesh_cage.mp4",
    "tech_c_frame_by_frame.mp4",
    "tech_d_hybrid.mp4",
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _imread_unicode(path: Path, flags: int = cv2.IMREAD_UNCHANGED) -> np.ndarray | None:
    try:
        buf = np.fromfile(str(path), dtype=np.uint8)
        if buf.size == 0:
            return None
        return cv2.imdecode(buf, flags)
    except Exception:
        return None


def compute_ssim_np(img_a: np.ndarray, img_b: np.ndarray) -> float:
    if img_a.ndim == 3:
        a = cv2.cvtColor(img_a.astype(np.float32), cv2.COLOR_RGB2GRAY) if img_a.shape[2] >= 3 else img_a[:, :, 0].astype(np.float32)
    else:
        a = img_a.astype(np.float32)
    if img_b.ndim == 3:
        b = cv2.cvtColor(img_b.astype(np.float32), cv2.COLOR_RGB2GRAY) if img_b.shape[2] >= 3 else img_b[:, :, 0].astype(np.float32)
    else:
        b = img_b.astype(np.float32)
    if a.shape != b.shape:
        b = cv2.resize(b, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_AREA)
    if a.max() > 1.5:
        a = a / 255.0
    if b.max() > 1.5:
        b = b / 255.0
    c1 = 0.01 ** 2
    c2 = 0.03 ** 2
    ksize = (11, 11)
    sigma = 1.5
    mu_a = cv2.GaussianBlur(a, ksize, sigma)
    mu_b = cv2.GaussianBlur(b, ksize, sigma)
    mu_a2 = mu_a * mu_a
    mu_b2 = mu_b * mu_b
    mu_ab = mu_a * mu_b
    sigma_a2 = cv2.GaussianBlur(a * a, ksize, sigma) - mu_a2
    sigma_b2 = cv2.GaussianBlur(b * b, ksize, sigma) - mu_b2
    sigma_ab = cv2.GaussianBlur(a * b, ksize, sigma) - mu_ab
    num = (2.0 * mu_ab + c1) * (2.0 * sigma_ab + c2)
    den = (mu_a2 + mu_b2 + c1) * (sigma_a2 + sigma_b2 + c2)
    return float(np.mean(num / np.maximum(den, 1e-8)))


def inspect_sprite_alpha(path: Path) -> dict[str, Any]:
    img = _imread_unicode(path, cv2.IMREAD_UNCHANGED)
    if img is None:
        return {"path": str(path), "pass": False, "error": "unreadable_image"}
    if img.ndim < 3 or img.shape[2] < 4:
        return {"path": str(path), "pass": False, "error": f"not_rgba_channels={img.shape}"}

    h, w = img.shape[:2]
    b, g, r, a = cv2.split(img)
    corner_alpha = max(int(a[0, 0]), int(a[0, -1]), int(a[-1, 0]), int(a[-1, -1]))

    # Opaque white box detection: opaque white components >= 2% canvas area,
    # or large (>=1500 px) rectangular white regions touching the outer alpha edge
    wh = ((r > 248) & (g > 248) & (b > 248) & (a > 240)).astype(np.uint8)
    nz = (a > 0).astype(np.uint8)
    eroded = cv2.erode(nz, np.ones((3, 3), np.uint8), iterations=1)
    outer_edge = (nz > 0) & (eroded == 0)
    n_cc, labels, stats, _ = cv2.connectedComponentsWithStats(wh)
    box_area = 0
    for cid in range(1, n_cc):
        area = int(stats[cid, cv2.CC_STAT_AREA])
        bw = max(1, int(stats[cid, cv2.CC_STAT_WIDTH]))
        bh = max(1, int(stats[cid, cv2.CC_STAT_HEIGHT]))
        rect_fill = area / float(bw * bh)
        touches_edge = bool((outer_edge & (labels == cid)).any())
        if (area / float(h * w) >= 0.02) or (touches_edge and area >= 1500 and rect_fill >= 0.55):
            box_area += area
    white_opaque_box_pct = round(box_area / float(h * w) * 100.0, 3)

    # Outer-edge semi-transparent white fringe thickness (px) within 3px of alpha==0
    er_edge = cv2.erode(nz, np.ones((7, 7), np.uint8), iterations=1)
    outer_band = (nz > 0) & (er_edge == 0)
    fringe = ((a > 5) & (a < 220) & (r > 235) & (g > 235) & (b > 235) & outer_band).astype(np.uint8)
    if fringe.any():
        dist = cv2.distanceTransform(fringe, cv2.DIST_L2, 3)
        white_fringe_px = round(float(dist.max() * 2.0), 2)
    else:
        white_fringe_px = 0.0

    alpha_area = int((a > 10).sum())
    allow_empty = (path.name == "basket.png" and "parts" in path.parts and path.parent.name != "three_quarter_r")
    passed = (white_opaque_box_pct == 0.0) and (corner_alpha == 0) and (white_fringe_px <= 2.0) and (alpha_area > 0 or allow_empty)
    return {
        "path": str(path.relative_to(PROJECT_DIR)) if path.is_relative_to(PROJECT_DIR) else str(path),
        "pass": passed,
        "size": [w, h],
        "corner_alpha": corner_alpha,
        "white_opaque_box_pct": white_opaque_box_pct,
        "white_fringe_px": white_fringe_px,
        "alpha_area": alpha_area,
    }


def _norm_rgba(arr: np.ndarray) -> np.ndarray:
    f = arr.astype(np.float32)
    if f.max() > 1.5:
        f = f / 255.0
    return np.clip(f, 0.0, 1.0)


# ---------------------------------------------------------------------------
# 1. Asset & Secondary Cast Alpha Audit
# ---------------------------------------------------------------------------

def audit_v8_and_secondary_assets() -> dict[str, Any]:
    results: dict[str, Any] = {
        "v8_assets_exists": ASSETS_V8_DIR.exists(),
        "repaired_check": {"pass": False, "files": []},
        "eyes_layers_check": {"pass": False, "orientations": {}},
        "variants_check": {"pass": False, "variants": {}},
        "v8_all_sprites": {"pass": False, "checked": 0, "failures": []},
        "secondary_cast": {"pass": False, "checked": 0, "failures": []},
    }

    # Secondary cast (always testable)
    secondary_paths = [
        PROJECT_DIR / "assets" / "anime_2d" / "bee_friend_hd.png",
        PROJECT_DIR / "assets" / "anime_2d" / "butterfly_orange_hd.png",
        PROJECT_DIR / "assets" / "anime_2d" / "butterfly_purple_hd_talk.png",
    ] + sorted((PRODUCTION_DIR / "scenes" / "new_plates").glob("sprite_*.png"))

    sec_failures = []
    sec_checked = 0
    for p in secondary_paths:
        if not p.exists():
            sec_failures.append({"path": str(p), "error": "missing"})
            continue
        sec_checked += 1
        st = inspect_sprite_alpha(p)
        if not st["pass"]:
            sec_failures.append(st)
    results["secondary_cast"] = {
        "pass": sec_checked >= 25 and len(sec_failures) == 0,
        "checked": sec_checked,
        "failures": sec_failures,
    }

    if not ASSETS_V8_DIR.exists():
        results["pass"] = False
        results["error"] = f"Missing {ASSETS_V8_DIR}"
        return results

    # All PNGs under production/v8/assets (excluding *_mask.png if grayscale masks in eyes/)
    v8_pngs = sorted(ASSETS_V8_DIR.rglob("*.png"))
    v8_failures = []
    v8_checked = 0
    for p in v8_pngs:
        if p.name == "eye_socket_mask.png":
            # Mask may be grayscale/1-channel; validate readable & non-empty
            m = _imread_unicode(p, cv2.IMREAD_UNCHANGED)
            if m is None or int((m > 0).sum()) == 0:
                v8_failures.append({"path": str(p), "error": "empty_or_unreadable_mask"})
            continue
        v8_checked += 1
        st = inspect_sprite_alpha(p)
        if not st["pass"]:
            v8_failures.append(st)
    results["v8_all_sprites"] = {
        "pass": v8_checked > 0 and len(v8_failures) == 0,
        "checked": v8_checked,
        "failures": v8_failures[:30],
    }

    # Repaired full_closed / full_blink
    repaired_files = sorted((ASSETS_V8_DIR / "repaired").rglob("*.png")) if (ASSETS_V8_DIR / "repaired").exists() else []
    rep_names = {p.name for p in repaired_files}
    rep_stats = [inspect_sprite_alpha(p) for p in repaired_files]
    results["repaired_check"] = {
        "pass": len(repaired_files) >= 2 and {"full_closed.png", "full_blink.png"}.issubset(rep_names) and all(s["pass"] for s in rep_stats),
        "count": len(repaired_files),
        "files": [s["path"] for s in rep_stats],
    }

    # Iris / Sclera layers for all 7 eyes_visible=True orientations
    eyes_dir = ASSETS_V8_DIR / "eyes"
    eye_orient_res: dict[str, Any] = {}
    eyes_ok = eyes_dir.exists()
    for orient in EYES_VISIBLE_ORIENTATIONS:
        od = eyes_dir / orient
        req = ["eye_socket_mask.png", "iris_highlight_patch.png", "sclera_underpaint.png"]
        present = {r: (od / r).exists() for r in req}
        ok = all(present.values())
        if ok:
            # Verify iris_highlight_patch has non-zero alpha inside mask
            patch = _imread_unicode(od / "iris_highlight_patch.png", cv2.IMREAD_UNCHANGED)
            ok = patch is not None and patch.ndim == 3 and patch.shape[2] == 4 and int((patch[:, :, 3] > 20).sum()) > 10
        if not ok:
            eyes_ok = False
        eye_orient_res[orient] = {"pass": ok, "files": present}
    results["eyes_layers_check"] = {"pass": eyes_ok, "orientations": eye_orient_res}

    # Decomposed variants
    var_dir = ASSETS_V8_DIR / "variants_rig"
    var_res: dict[str, Any] = {}
    var_ok = var_dir.exists()
    for vname in REQUIRED_VARIANTS:
        vd = var_dir / vname
        pngs = sorted(vd.rglob("*.png")) if vd.exists() else []
        ok = len(pngs) >= 2
        has_basket = any("basket" in p.stem.lower() for p in pngs) if vname == "forage_reach" else True
        if vname == "forage_reach" and has_basket:
            bpath = next(p for p in pngs if "basket" in p.stem.lower())
            bst = inspect_sprite_alpha(bpath)
            has_basket = bst["pass"] and bst["alpha_area"] > 0
        ok = ok and has_basket
        if not ok:
            var_ok = False
        var_res[vname] = {"pass": ok, "part_count": len(pngs), "has_basket": has_basket if vname == "forage_reach" else None}
    results["variants_check"] = {"pass": var_ok, "variants": var_res}

    # Prop lantern severed forearm stump regression check
    prop_lantern_path = var_dir / "hold_lantern" / "prop_lantern.png"
    lantern_stump_res: dict[str, Any] = {"pass": False}
    if prop_lantern_path.exists():
        lim = _imread_unicode(prop_lantern_path, cv2.IMREAD_UNCHANGED)
        if lim is not None and lim.ndim == 3 and lim.shape[2] == 4:
            # Left of handle shaft (y 550..710, x 650..742): must have no severed brown forearm stump
            shaft_alpha = lim[550:710, 650:742, 3] > 20
            shaft_px = int(shaft_alpha.sum())
            # Upper handle region (y >= 554..650, 746 <= x <= 828): must have no dark-brown fur stump/paw
            uh = lim[554:650, 746:829]
            uh_a = uh[:, :, 3] > 20
            uh_dark_brown = int((uh_a & (uh[:, :, 2] < 95) & (uh[:, :, 1] < 65) & (uh[:, :, 0] < 50)).sum())
            lantern_body_px = int((lim[700:, :, 3] > 20).sum())
            stump_ok = shaft_px <= 60 and uh_dark_brown <= 350 and lantern_body_px > 5000
            lantern_stump_res = {
                "pass": stump_ok,
                "left_forearm_alpha_px": shaft_px,
                "upper_handle_dark_brown_px": uh_dark_brown,
                "lantern_body_alpha_px": lantern_body_px,
            }
    results["prop_lantern_clean_check"] = lantern_stump_res

    results["pass"] = (
        results["secondary_cast"]["pass"]
        and results["v8_all_sprites"]["pass"]
        and results["repaired_check"]["pass"]
        and results["eyes_layers_check"]["pass"]
        and results["variants_check"]["pass"]
        and lantern_stump_res["pass"]
    )
    return results


# ---------------------------------------------------------------------------
# 2. Black-box Rig Verification (LiliCinemaRigV8)
# ---------------------------------------------------------------------------

def _discover_rig_class():
    if not RIG_V8_DIR.exists():
        return None, None, f"Missing {RIG_V8_DIR}"
    sys.path.insert(0, str(RIG_V8_DIR))
    sys.path.insert(0, str(PRODUCTION_DIR / "v7"))
    candidates = sorted(RIG_V8_DIR.glob("*.py"))
    # Prefer lili_cinema_rig_v8.py if present
    candidates.sort(key=lambda p: (0 if "rig_v8" in p.name else 1, p.name))
    for pyf in candidates:
        try:
            spec = importlib.util.spec_from_file_location(f"v8_rig_{pyf.stem}", str(pyf))
            if spec is None or spec.loader is None:
                continue
            mod = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = mod
            spec.loader.exec_module(mod)
            if hasattr(mod, "LiliCinemaRigV8"):
                return getattr(mod, "LiliCinemaRigV8"), pyf, None
        except Exception as exc:
            last_err = f"{pyf.name}: {exc}"
    return None, None, locals().get("last_err", "LiliCinemaRigV8 class not found in production/v8/rig/")


def _ast_guard_rig() -> dict[str, Any]:
    if not RIG_V8_DIR.exists():
        return {"pass": False, "error": f"Missing {RIG_V8_DIR}"}
    violations = []
    checked = []
    for pyf in sorted(RIG_V8_DIR.glob("*.py")):
        checked.append(pyf.name)
        tree = ast.parse(pyf.read_text(encoding="utf-8"), filename=str(pyf))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".")[0] in FORBIDDEN_IMPORTS:
                        violations.append({"file": pyf.name, "line": node.lineno, "rule": f"forbidden import {alias.name}"})
            elif isinstance(node, ast.ImportFrom):
                if (node.module or "").split(".")[0] in FORBIDDEN_IMPORTS:
                    violations.append({"file": pyf.name, "line": node.lineno, "rule": f"forbidden import {node.module}"})
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr in ("ellipse", "arc"):
                    violations.append({"file": pyf.name, "line": node.lineno, "rule": f"forbidden geometric eye .{node.func.attr}()"})
    return {"pass": len(violations) == 0 and len(checked) > 0, "checked_files": checked, "violations": violations}


def _render_call(rig: Any, pose_key: str, **kwargs: Any) -> np.ndarray:
    sig = inspect.signature(rig.render_pose_rgba)
    valid_params = set(sig.parameters.keys())
    has_varkw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
    filtered = kwargs if has_varkw else {k: v for k, v in kwargs.items() if k in valid_params}
    res = rig.render_pose_rgba(pose_key, **filtered)
    rgba = res[0] if isinstance(res, tuple) else res
    return _norm_rgba(rgba)


def test_rig_blackbox() -> dict[str, Any]:
    ast_res = _ast_guard_rig()
    cls, rig_file, err = _discover_rig_class()
    if cls is None:
        return {"pass": False, "ast_guard": ast_res, "error": err}

    rig = cls()
    manifest = json.loads(POSE_MANIFEST.read_text(encoding="utf-8"))
    orient = manifest["orientations"]["three_quarter_r"]
    eye_roi = orient["eye_roi_norm"]
    mouth_roi = orient["mouth_roi_norm"]

    base_rgba = _render_call(rig, "three_quarter_r", viseme="closed", blink_amt=0.0, gaze_x=0.0, gaze_y=0.0)
    h, w = base_rgba.shape[:2]

    # 1. Test all 13 independent parts produce measurable changes
    part_probes: list[tuple[str, str, dict[str, Any]]] = [
        ("torso", "three_quarter_r", {"squash_y": 0.90, "torso_lean_deg": 8.0}),
        ("head", "three_quarter_r", {"head_tilt_deg": 12.0}),
        ("eyes", "three_quarter_r", {"gaze_x": 0.85, "gaze_y": 0.0}),
        ("eyelids", "three_quarter_r", {"blink_amt": 1.0, "eyelid_state": "closed_happy"}),
        ("mouth", "three_quarter_r", {"viseme": "A"}),
        ("antennae", "three_quarter_r", {"ant_l_deg": 18.0, "ant_r_deg": -18.0, "ant_deg": 18.0}),
        ("wings", "three_quarter_r", {"wing_up_deg": 24.0, "wing_lo_deg": -18.0}),
        ("legs", "three_quarter_r", {"leg_l_deg": 18.0, "leg_r_deg": -18.0, "leg_deg": 18.0}),
        ("arms", "three_quarter_r", {"arm_l_deg": 20.0, "arm_r_deg": -20.0, "arm_deg": 20.0}),
        ("hat", "three_quarter_r", {"hat_tilt_deg": 10.0, "hat_bounce_dy": -14.0}),
        ("hat_flower", "three_quarter_r", {"hat_flower_sway_deg": 22.0}),
        ("backpack", "three_quarter_r", {"backpack_tilt_deg": 14.0, "backpack_bounce_dy": -12.0}),
        ("basket", "forage_reach", {"basket_tilt_deg": 18.0, "pollen_fill": 0.95}),
        ("lantern", "hold_lantern", {"lantern_swing_deg": 22.0}),
    ]

    # Cache baselines per pose_key
    pose_bases: dict[str, np.ndarray] = {"three_quarter_r": base_rgba}
    part_results: dict[str, Any] = {}
    all_parts_ok = True
    for pname, pkey, kw in part_probes:
        try:
            if pkey not in pose_bases:
                pose_bases[pkey] = _render_call(rig, pkey)
            b_img = pose_bases[pkey]
            m_img = _render_call(rig, pkey, **kw)
            diff = np.abs(m_img - b_img)
            max_diff = float(diff.max())
            changed_px = int((diff.max(axis=2) > 0.02).sum())
            # Isolation check: whole canvas must not uniformly shift (changed fraction < 75%)
            frac_changed = changed_px / float(h * w)
            ok = max_diff > 0.05 and changed_px >= 12 and frac_changed < 0.75
            if not ok:
                all_parts_ok = False
            part_results[pname] = {
                "pass": ok,
                "pose": pkey,
                "max_diff": round(max_diff, 4),
                "changed_px": changed_px,
                "changed_pct": round(frac_changed * 100.0, 2),
            }
        except Exception as exc:
            all_parts_ok = False
            part_results[pname] = {"pass": False, "error": str(exc)}

    # 2. Neutral-gaze visemes pixel lock: hat_max_diff == 0.0 & eye_max_diff_on_visemes == 0.0
    ex0, ey0, ex1, ey1 = [int(round(v * d)) for v, d in zip(eye_roi, (w, h, w, h))]
    hat_y_end = max(80, int(round(ey0 * 0.85)))
    visemes_to_test = ["smile", "M_B_P", "E_I", "A", "O_U", "gasp", "laugh"]
    hat_max_diff = 0.0
    eye_max_diff_on_visemes = 0.0
    mouth_deltas: dict[str, float] = {}
    mx0, my0, mx1, my1 = [int(round(v * d)) for v, d in zip(mouth_roi, (w, h, w, h))]
    for v in visemes_to_test:
        v_img = _render_call(rig, "three_quarter_r", viseme=v, blink_amt=0.0, gaze_x=0.0, gaze_y=0.0)
        hd = float(np.abs(v_img[:hat_y_end, :, :3] - base_rgba[:hat_y_end, :, :3]).max())
        ed = float(np.abs(v_img[ey0:ey1, ex0:ex1, :3] - base_rgba[ey0:ey1, ex0:ex1, :3]).max())
        md = float(np.abs(v_img[my0:my1, mx0:mx1, :3] - base_rgba[my0:my1, mx0:mx1, :3]).max())
        hat_max_diff = max(hat_max_diff, hd)
        eye_max_diff_on_visemes = max(eye_max_diff_on_visemes, ed)
        mouth_deltas[v] = round(md, 4)
    viseme_lock_ok = hat_max_diff == 0.0 and eye_max_diff_on_visemes == 0.0 and all(d > 0.05 for d in mouth_deltas.values())

    # 3. Active gaze shift verification
    gaze_img = _render_call(rig, "three_quarter_r", viseme="closed", blink_amt=0.0, gaze_x=0.9, gaze_y=-0.4)
    socket_mask_path = ASSETS_V8_DIR / "eyes" / "three_quarter_r" / "eye_socket_mask.png"
    gaze_res: dict[str, Any] = {"pass": False}
    if socket_mask_path.exists():
        sm_raw = _imread_unicode(socket_mask_path, cv2.IMREAD_UNCHANGED)
        if sm_raw is not None:
            sm = sm_raw[:, :, 3] if (sm_raw.ndim == 3 and sm_raw.shape[2] == 4) else (sm_raw[:, :, 0] if sm_raw.ndim == 3 else sm_raw)
        else:
            sm = np.zeros((h, w), dtype=np.uint8)
        if sm.shape[:2] != (h, w):
            sm = cv2.resize(sm, (w, h), interpolation=cv2.INTER_NEAREST)
        inside_socket = sm > 10
        outside_rim = ~inside_socket
        outer_eye_rim_diff = float(np.abs(gaze_img[:, :, :3] - base_rgba[:, :, :3])[outside_rim].max()) if outside_rim.any() else 0.0
        eye_socket_ssim = compute_ssim_np(
            base_rgba[ey0:ey1, ex0:ex1, :3],
            gaze_img[ey0:ey1, ex0:ex1, :3],
        )
        # Measure iris shift via dark pupil/iris & specular highlight centroid per eye CC inside socket
        base_gray = cv2.cvtColor((base_rgba[ey0:ey1, ex0:ex1, :3] * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)
        gaze_gray = cv2.cvtColor((gaze_img[ey0:ey1, ex0:ex1, :3] * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)
        sm_roi = (sm[ey0:ey1, ex0:ex1] > 127).astype(np.uint8)
        n_eye_cc, eye_lbl, _, _ = cv2.connectedComponentsWithStats(sm_roi)
        cc_shifts: list[float] = []
        for cid in range(1, n_eye_cc):
            m_cc = eye_lbl == cid
            dark_b = m_cc & (base_gray < 110)
            dark_g = m_cc & (gaze_gray < 110)
            if dark_b.any() and dark_g.any():
                yb, xb = np.where(dark_b)
                yg, xg = np.where(dark_g)
                cc_shifts.append(float(np.hypot(xg.mean() - xb.mean(), yg.mean() - yb.mean())))
            hi_b = m_cc & (base_gray > 230)
            hi_g = m_cc & (gaze_gray > 230)
            if hi_b.any() and hi_g.any():
                yb, xb = np.where(hi_b)
                yg, xg = np.where(hi_g)
                cc_shifts.append(float(np.hypot(xg.mean() - xb.mean(), yg.mean() - yb.mean())))
        iris_shift_px = float(np.median(cc_shifts)) if cc_shifts else 0.0
        scale_to_1024 = 1024.0 / float(max(h, w))
        iris_shift_1024 = iris_shift_px * scale_to_1024
        gaze_ok = (
            outer_eye_rim_diff == 0.0
            and eye_socket_ssim >= 0.92
            and 0.15 <= iris_shift_1024 <= 3.5
        )
        gaze_res = {
            "pass": gaze_ok,
            "outer_eye_rim_diff": round(outer_eye_rim_diff, 6),
            "eye_socket_ssim": round(eye_socket_ssim, 4),
            "iris_shift_px": round(iris_shift_1024, 3),
        }

    # 4. forage_reach basket continuity
    forage_img = pose_bases["forage_reach"] if "forage_reach" in pose_bases else _render_call(rig, "forage_reach")
    basket_part = ASSETS_V8_DIR / "variants_rig" / "forage_reach" / "basket.png"
    basket_alpha_area = 0
    if basket_part.exists():
        b_im = _imread_unicode(basket_part, cv2.IMREAD_UNCHANGED)
        if b_im is not None and b_im.shape[2] == 4:
            basket_alpha_area = int((b_im[:, :, 3] > 10).sum())
    # Also ensure forage_reach rendered lower half has non-zero alpha
    forage_lower_alpha = int((forage_img[int(h * 0.5):, :, 3] > 0.1).sum())
    forage_ok = basket_alpha_area > 0 and forage_lower_alpha > 100

    # 5. Extreme rotation interior alpha-hole regression check (core alpha < 0.70, enclosed area >= 150)
    extreme_cases = [
        ("extreme_combined_tilt", {"body_tilt_deg": 14.0, "head_tilt_deg": 10.0, "hat_tilt_deg": -18.0, "hat_flower_sway_deg": -26.0}),
        ("extreme_hat_flower_tilt", {"hat_tilt_deg": 15.0, "hat_flower_sway_deg": 20.0}),
    ]
    hole_res: dict[str, Any] = {}
    holes_ok = True
    for cname, ckw in extreme_cases:
        c_img = _render_call(rig, "three_quarter_r", **ckw)
        core_bg = (c_img[:, :, 3] < 0.70).astype(np.uint8)
        n_cc, _, stats, _ = cv2.connectedComponentsWithStats(core_bg)
        enclosed = []
        for cid in range(1, n_cc):
            hx, hy, hw, hh, area = [int(v) for v in stats[cid]]
            if hx > 0 and hy > 0 and (hx + hw) < w and (hy + hh) < h and area >= 150:
                enclosed.append({"bbox": [hx, hy, hw, hh], "area": area})
        if enclosed:
            holes_ok = False
        hole_res[cname] = {"pass": len(enclosed) == 0, "interior_holes": enclosed}

    # 6. Active blink closure (blink_amt=1.0) must close eyes even when eyelid_state is 'open' or 'wide'
    base_open_eye = _render_call(rig, "three_quarter_r", blink_amt=0.0, eyelid_state="open")
    ref_closed_eye = _render_call(rig, "three_quarter_r", blink_amt=1.0, eyelid_state="closed_happy")
    blink_override_res: dict[str, Any] = {}
    blink_override_ok = True
    for estate in ("open", "wide"):
        b_cand = _render_call(rig, "three_quarter_r", blink_amt=1.0, eyelid_state=estate)
        diff_vs_open = float(np.abs(b_cand[ey0:ey1, ex0:ex1, :3] - base_open_eye[ey0:ey1, ex0:ex1, :3]).max())
        ssim_vs_open = compute_ssim_np(b_cand[ey0:ey1, ex0:ex1, :3], base_open_eye[ey0:ey1, ex0:ex1, :3])
        ssim_vs_closed = compute_ssim_np(b_cand[ey0:ey1, ex0:ex1, :3], ref_closed_eye[ey0:ey1, ex0:ex1, :3])
        ok_b = diff_vs_open >= 0.30 and ssim_vs_open < 0.85 and ssim_vs_closed >= 0.90
        if not ok_b:
            blink_override_ok = False
        blink_override_res[estate] = {
            "pass": ok_b,
            "eye_diff_vs_open": round(diff_vs_open, 4),
            "eye_ssim_vs_open": round(ssim_vs_open, 4),
            "eye_ssim_vs_closed_happy": round(ssim_vs_closed, 4),
        }

    passed = (
        ast_res["pass"]
        and all_parts_ok
        and viseme_lock_ok
        and gaze_res["pass"]
        and forage_ok
        and holes_ok
        and blink_override_ok
    )
    return {
        "pass": passed,
        "rig_file": str(rig_file.relative_to(PROJECT_DIR)) if rig_file else None,
        "ast_guard": ast_res,
        "independent_parts_13plus": {"pass": all_parts_ok, "parts": part_results},
        "viseme_pixel_lock": {
            "pass": viseme_lock_ok,
            "hat_max_diff": hat_max_diff,
            "eye_max_diff_on_visemes": eye_max_diff_on_visemes,
            "mouth_deltas": mouth_deltas,
        },
        "gaze_shift_test": gaze_res,
        "forage_reach_basket": {
            "pass": forage_ok,
            "basket_alpha_area": basket_alpha_area,
            "forage_lower_alpha": forage_lower_alpha,
        },
        "extreme_rotation_alpha_holes": {"pass": holes_ok, "cases": hole_res},
        "active_blink_eyelid_override": {"pass": blink_override_ok, "states": blink_override_res},
    }


# ---------------------------------------------------------------------------
# 3. Benchmarks & Reference Sheets Audit
# ---------------------------------------------------------------------------

def audit_bench_and_sheets() -> dict[str, Any]:
    bench_clips: dict[str, Any] = {}
    bench_ok = True
    for name in REQUIRED_BENCH_CLIPS:
        p = BENCH_V8_DIR / name
        if not p.exists():
            bench_clips[name] = {"pass": False, "exists": False}
            bench_ok = False
            continue
        raw = subprocess.check_output(
            ["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", str(p)],
            text=True,
            encoding="utf-8",
        )
        vs = next((s for s in json.loads(raw).get("streams", []) if s.get("codec_type") == "video"), {})
        dec = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-f", "null", "-"], capture_output=True, text=True)
        ok = (
            int(vs.get("width", 0)) == 1920
            and int(vs.get("height", 0)) == 1080
            and vs.get("r_frame_rate") == "30/1"
            and vs.get("pix_fmt") == "yuv420p"
            and dec.returncode == 0
            and dec.stderr.strip() == ""
        )
        if not ok:
            bench_ok = False
        bench_clips[name] = {
            "pass": ok,
            "width": vs.get("width"),
            "height": vs.get("height"),
            "r_frame_rate": vs.get("r_frame_rate"),
            "decode_ok": dec.returncode == 0 and dec.stderr.strip() == "",
        }

    docs_ok = (
        (V8_DIR / "RAPPORT_BENCHMARK_TECHNIQUES_V8.md").exists()
        and (RIG_V8_DIR / "RIG_ARCHITECTURE_V8.md").exists()
    )

    sheets_res: dict[str, Any] = {}
    sheets_ok = True
    for base in ("PLANCHE_POSES_CANONIQUES_V8", "PLANCHE_EXPRESSIONS_CANONIQUES_V8"):
        png_p = SHEETS_V8_DIR / f"{base}.png"
        jpg_p = SHEETS_V8_DIR / f"{base}.jpg"
        if not png_p.exists() or not jpg_p.exists():
            sheets_res[base] = {"pass": False, "png_exists": png_p.exists(), "jpg_exists": jpg_p.exists()}
            sheets_ok = False
            continue
        with Image.open(png_p) as im:
            w, h = im.size
        ok = w >= 1920 and h >= 1080 and jpg_p.stat().st_size > 10_000
        if not ok:
            sheets_ok = False
        sheets_res[base] = {"pass": ok, "png_size": [w, h], "jpg_kb": round(jpg_p.stat().st_size / 1024.0, 1)}

    return {
        "pass": bench_ok and docs_ok and sheets_ok,
        "bench_clips": bench_clips,
        "docs_ok": docs_ok,
        "sheets": sheets_res,
    }


def main() -> int:
    print("=== M1 BLACK-BOX QA: ALPHA, RIG V8, BENCHMARKS & SHEETS ===")
    assets_res = audit_v8_and_secondary_assets()
    rig_res = test_rig_blackbox()
    bench_sheets_res = audit_bench_and_sheets()

    overall_pass = bool(assets_res["pass"] and rig_res["pass"] and bench_sheets_res["pass"])
    report = {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "overall_pass": overall_pass,
        "assets_and_secondary_alpha": assets_res,
        "rig_blackbox": rig_res,
        "benchmarks_and_sheets": bench_sheets_res,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  assets_alpha={assets_res['pass']} | rig_blackbox={rig_res['pass']} | bench_sheets={bench_sheets_res['pass']}")
    print(f"[REPORT SAVED] {REPORT_PATH} | overall_pass={overall_pass}")
    return 0 if overall_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
