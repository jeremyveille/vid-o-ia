"""
qa_lab_v8.py — Black-box M3 Acceptance Gate for L'Abeille Voyageuse V8 Animation Lab.

Validates per SPEC §6.1 & §7.2:
  - All 8 required lab tests under production/v8/lab/test_01..test_08:
    * normal.mp4, slowmo_025x.mp4, loop.mp4, frame_by_frame_strip.jpg, telemetry.json
    * 1920x1080, 30/1 CFR, h264 yuv420p, decode_ok == True
    * mid_black_frames == 0, unexpected_flashes == 0, consec_freeze_frames < 4 (normal.mp4)
    * max_jerk <= 2.5 px/frame^3, blink_interval_std >= 0.35 s
    * test_04_yeux_originaux pixel-lock metrics (hat_max_diff == 0.0, eye_max_diff_on_visemes == 0.0)
  - lab/lab_inspector.html offline Playwright headless DOM/load verification
    (plus hyperframes check if HyperFrames composition is detected).

Writes report to production/v8/qa/qa_lab_v8_report.json.
"""
from __future__ import annotations

import json
import shutil
import subprocess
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

LAB_DIR = V8_DIR / "lab"
INSPECTOR_HTML = LAB_DIR / "lab_inspector.html"
REPORT_PATH = HERE / "qa_lab_v8_report.json"

REQUIRED_LAB_TESTS = [
    "test_01_vol_naturel",
    "test_02_decollage_atterrissage",
    "test_03_expressions_visage",
    "test_04_yeux_originaux",
    "test_05_manipulation_panier",
    "test_06_interaction_fleur",
    "test_07_dialogue_lipsync",
    "test_08_mouvements_secondaires",
]


# ---------------------------------------------------------------------------
# Video & Telemetry Helpers
# ---------------------------------------------------------------------------

def ffprobe_video(path: Path) -> dict[str, Any]:
    raw = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        text=True,
        encoding="utf-8",
    )
    data = json.loads(raw)
    streams = data.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), {})
    a_streams = [s for s in streams if s.get("codec_type") == "audio"]
    fmt = data.get("format", {})
    return {
        "width": int(v.get("width", 0) or 0),
        "height": int(v.get("height", 0) or 0),
        "r_frame_rate": v.get("r_frame_rate"),
        "avg_frame_rate": v.get("avg_frame_rate"),
        "codec_name": v.get("codec_name"),
        "pix_fmt": v.get("pix_fmt"),
        "nb_frames": int(v["nb_frames"]) if str(v.get("nb_frames", "")).isdigit() else 0,
        "duration_s": round(float(fmt.get("duration", 0.0) or 0.0), 4),
        "audio_streams_count": len(a_streams),
    }


def ffmpeg_decode_ok(path: Path) -> tuple[bool, str]:
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", "-"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    err = proc.stderr.strip()
    return (proc.returncode == 0 and err == ""), err[:400]


def _in_ranges(idx: int, ranges: list[dict[str, Any]], pad: int = 0) -> bool:
    for r in ranges:
        s = int(r.get("start_frame", 0)) - pad
        e = int(r.get("end_frame", -1)) + pad
        if s <= idx <= e:
            return True
    return False


def scan_video_frames(
    path: Path,
    telemetry: dict[str, Any] | None = None,
    check_freeze: bool = True,
) -> dict[str, Any]:
    tel = telemetry or {}
    hard_cuts = set(int(c) for c in tel.get("hard_cuts", []))
    fade_windows = tel.get("fade_windows", [])
    holds = tel.get("intentional_holds", tel.get("still_holds", []))

    cap = cv2.VideoCapture(str(path))
    total_est = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    prev_small = None
    mid_black: list[int] = []
    flashes: list[dict[str, Any]] = []
    consec_freeze = 1
    max_freeze = 1
    freeze_violations: list[int] = []
    diffs: list[float] = []

    idx = 0
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        small = cv2.resize(bgr, (320, 180), interpolation=cv2.INTER_AREA).astype(np.float32)
        luma = float(small.mean())
        in_fade = _in_ranges(idx, fade_windows, pad=2)
        in_hold = _in_ranges(idx, holds, pad=0)
        at_cut = any(abs(idx - hc) <= 1 for hc in hard_cuts)

        if 10 <= idx <= max(10, total_est - 11) and not in_fade and luma < 4.0:
            mid_black.append(idx)

        if prev_small is not None:
            fd = float(np.abs(small - prev_small).mean())
            diffs.append(fd)
            if fd > 28.0 and not at_cut and not in_fade:
                flashes.append({"frame": idx, "delta": round(fd, 2)})

            if check_freeze:
                if fd < 0.04 and not in_hold and not in_fade:
                    consec_freeze += 1
                    max_freeze = max(max_freeze, consec_freeze)
                    if consec_freeze == 4:
                        freeze_violations.append(idx)
                else:
                    consec_freeze = 1
        prev_small = small
        idx += 1

    cap.release()
    arr = np.array(diffs, dtype=np.float32) if diffs else np.zeros(1, dtype=np.float32)
    return {
        "frames_decoded": idx,
        "mid_black_frames": len(mid_black),
        "unexpected_flashes": len(flashes),
        "flash_details": flashes[:10],
        "max_consec_freeze_frames": max_freeze if check_freeze else None,
        "freeze_violations": freeze_violations[:10] if check_freeze else [],
        "diff_mean": round(float(arr.mean()), 3),
        "diff_p95": round(float(np.percentile(arr, 95)), 3),
    }


def _compute_jerk_from_trajectory(tel: dict[str, Any]) -> float | None:
    traj = tel.get("trajectory_xy") or tel.get("subject_xy")
    if not isinstance(traj, list) or len(traj) < 5:
        return None
    pts = np.array([[float(p[0]), float(p[1])] for p in traj], dtype=np.float64)
    vel = np.diff(pts, axis=0)
    acc = np.diff(vel, axis=0)
    jerk = np.diff(acc, axis=0)
    return float(np.linalg.norm(jerk, axis=1).max())


def _extract_blink_intervals(tel: dict[str, Any]) -> list[float]:
    if isinstance(tel.get("blink_intervals_s"), list):
        return [float(x) for x in tel["blink_intervals_s"]]
    times = tel.get("blink_times_s") or tel.get("blink_centers_s")
    if isinstance(times, list) and len(times) >= 2:
        t_sorted = sorted(float(t) for t in times)
        return [t_sorted[i + 1] - t_sorted[i] for i in range(len(t_sorted) - 1)]
    return []


BLINK_VERIFIED_TESTS = {
    "test_01_vol_naturel",
    "test_02_decollage_atterrissage",
    "test_03_expressions_visage",
    "test_05_manipulation_panier",
    "test_06_interaction_fleur",
    "test_08_mouvements_secondaires",
}


def verify_rendered_blink_transitions(normal_mp4: Path, tel: dict[str, Any]) -> dict[str, Any]:
    """
    Sample rendered frames at recorded blink peak timestamps vs neighboring open-eye frames,
    aligning Lili's face crop via trajectory_xy + template matching and measuring eye-band change.
    """
    times = tel.get("blink_times_s") or tel.get("blink_centers_s") or []
    if not times and isinstance(tel.get("blink_events"), list):
        times = [float(e.get("time_s", e.get("center_s", 0.0))) for e in tel["blink_events"]]
    if not times and isinstance(tel.get("blink_peaks_frames"), list):
        fps_t = float(tel.get("fps", 30.0) or 30.0)
        times = [float(f) / fps_t for f in tel["blink_peaks_frames"]]
    if not times:
        return {"pass": False, "reason": "no_blink_timestamps_in_telemetry"}

    cap = cv2.VideoCapture(str(normal_mp4))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    traj = tel.get("trajectory_xy") or tel.get("subject_xy")
    sampled: list[dict[str, Any]] = []

    for bt in [float(t) for t in times[:4]]:
        f0 = min(n - 1, max(0, int(round(bt * fps))))
        fb_cands = [min(n - 1, max(0, f0 + d)) for d in (0, 1)]
        fo = max(0, f0 - 6) if f0 >= 6 else min(n - 1, f0 + 7)

        cap.set(cv2.CAP_PROP_POS_FRAMES, fo)
        ok_o, b_open = cap.read()
        if not ok_o:
            continue
        ox, oy = (int(round(traj[fo][0])), int(round(traj[fo][1]))) if (isinstance(traj, list) and len(traj) > fo) else (960, 540)
        r = 180
        co = b_open[max(0, oy - r):min(1080, oy + r), max(0, ox - r):min(1920, ox + r)]
        ch, cw = co.shape[:2]
        tmpl = co[max(0, ch // 2 - 90):min(ch, ch // 2 + 40), max(0, cw // 2 - 70):min(cw, cw // 2 + 70)]
        if tmpl.shape[0] < 40 or tmpl.shape[1] < 40:
            continue

        best_max = 0.0
        best_px = 0
        for fb in fb_cands:
            cap.set(cv2.CAP_PROP_POS_FRAMES, fb)
            ok_b, b_bl = cap.read()
            if not ok_b:
                continue
            bx, by = (int(round(traj[fb][0])), int(round(traj[fb][1]))) if (isinstance(traj, list) and len(traj) > fb) else (960, 540)
            cb = b_bl[max(0, by - r):min(1080, by + r), max(0, bx - r):min(1920, bx + r)]
            if cb.shape[0] >= tmpl.shape[0] and cb.shape[1] >= tmpl.shape[1]:
                m = cv2.matchTemplate(cb, tmpl, cv2.TM_CCOEFF_NORMED)
                _, _, _, loc = cv2.minMaxLoc(m)
                patch = cb[loc[1]:loc[1] + tmpl.shape[0], loc[0]:loc[0] + tmpl.shape[1]]
                # Focus on inner eye band (central 60% width, top 20%..70% height)
                th, tw = tmpl.shape[:2]
                ey0, ey1 = int(th * 0.15), int(th * 0.72)
                ex0, ex1 = int(tw * 0.18), int(tw * 0.82)
                diff = np.abs(patch[ey0:ey1, ex0:ex1].astype(np.float32) - tmpl[ey0:ey1, ex0:ex1].astype(np.float32)).mean(axis=2)
                best_max = max(best_max, float(diff.max()))
                best_px = max(best_px, int((diff > 20.0).sum()))
        sampled.append({"blink_s": round(bt, 3), "eye_max_diff": round(best_max, 2), "eye_px_changed": best_px})

    cap.release()
    if not sampled:
        return {"pass": False, "reason": "no_frames_sampled"}
    med_diff = float(np.median([s["eye_max_diff"] for s in sampled]))
    med_px = float(np.median([s["eye_px_changed"] for s in sampled]))
    passed = med_diff >= 40.0 and med_px >= 120 and all(s["eye_max_diff"] >= 25.0 for s in sampled)
    return {
        "pass": passed,
        "median_eye_max_diff": round(med_diff, 2),
        "median_eye_px_changed": round(med_px, 1),
        "samples": sampled,
    }


# ---------------------------------------------------------------------------
# Per-Test Validation
# ---------------------------------------------------------------------------

def validate_single_lab_test(test_name: str) -> tuple[dict[str, Any], list[float]]:
    tdir = LAB_DIR / test_name
    if not tdir.exists():
        return {"pass": False, "error": f"Missing directory {tdir}"}, []

    normal_mp4 = tdir / "normal.mp4"
    slowmo_mp4 = tdir / "slowmo_025x.mp4"
    loop_mp4 = tdir / "loop.mp4"
    strip_jpg = tdir / "frame_by_frame_strip.jpg"
    tel_json = tdir / "telemetry.json"

    files_exist = {
        "normal.mp4": normal_mp4.exists(),
        "slowmo_025x.mp4": slowmo_mp4.exists(),
        "loop.mp4": loop_mp4.exists(),
        "frame_by_frame_strip.jpg": strip_jpg.exists(),
        "telemetry.json": tel_json.exists(),
    }
    if not all(files_exist.values()):
        return {"pass": False, "files_exist": files_exist}, []

    tel = json.loads(tel_json.read_text(encoding="utf-8"))

    # Strip check via PIL (Unicode-safe)
    with Image.open(strip_jpg) as im:
        strip_w, strip_h = im.size
    strip_ok = strip_w >= 800 and strip_h >= 200 and strip_jpg.stat().st_size > 10_000

    # Video probes & decode checks
    clips_res: dict[str, Any] = {}
    clips_ok = True
    normal_dur = 0.0
    for cname, cpath, check_freeze in [
        ("normal", normal_mp4, True),
        ("slowmo_025x", slowmo_mp4, False),
        ("loop", loop_mp4, True),
    ]:
        pr = ffprobe_video(cpath)
        dec_ok, dec_err = ffmpeg_decode_ok(cpath)
        scan = scan_video_frames(cpath, telemetry=tel if cname == "normal" else {}, check_freeze=check_freeze)
        if cname == "normal":
            normal_dur = pr["duration_s"]
        spec_ok = (
            pr["width"] == 1920
            and pr["height"] == 1080
            and pr["r_frame_rate"] == "30/1"
            and pr["avg_frame_rate"] == "30/1"
            and pr["codec_name"] == "h264"
            and pr["pix_fmt"] == "yuv420p"
            and dec_ok
            and scan["mid_black_frames"] == 0
            and scan["unexpected_flashes"] == 0
        )
        if check_freeze:
            spec_ok = spec_ok and (scan["max_consec_freeze_frames"] or 0) < 4
        if cname == "slowmo_025x" and normal_dur > 0:
            spec_ok = spec_ok and (pr["duration_s"] >= normal_dur * 3.5)
        if cname == "loop" and normal_dur > 0:
            spec_ok = spec_ok and (pr["duration_s"] >= normal_dur * 2.7)
        if not spec_ok:
            clips_ok = False
        clips_res[cname] = {
            "pass": spec_ok,
            "probe": pr,
            "decode_ok": dec_ok,
            "decode_err": dec_err,
            "scan": scan,
        }

    # Telemetry quantitative checks
    max_jerk = tel.get("max_jerk", tel.get("max_jerk_px_f3"))
    if max_jerk is None:
        max_jerk = _compute_jerk_from_trajectory(tel)
    jerk_ok = (max_jerk is not None) and (float(max_jerk) <= 2.5)

    intervals = _extract_blink_intervals(tel)
    blink_std = float(np.std(intervals)) if len(intervals) >= 2 else tel.get("blink_interval_std")
    # If >=2 intervals in this test, require >= 0.35s; short tests with 0-1 intervals are also checked globally
    blink_ok = True if (blink_std is None and len(intervals) < 2) else (float(blink_std) >= 0.35)

    # Test-specific black-box assertions
    special_checks: dict[str, Any] = {}
    special_ok = True
    if test_name == "test_04_yeux_originaux":
        hat_diff = tel.get("hat_max_diff")
        eye_diff = tel.get("eye_max_diff_on_visemes", tel.get("eye_max_diff"))
        rim_diff = tel.get("outer_eye_rim_diff", 0.0)
        ssim_val = tel.get("eye_socket_ssim", 1.0)
        special_ok = (
            hat_diff is not None
            and float(hat_diff) == 0.0
            and eye_diff is not None
            and float(eye_diff) == 0.0
            and float(rim_diff) == 0.0
            and float(ssim_val) >= 0.92
        )
        special_checks = {
            "pass": special_ok,
            "hat_max_diff": hat_diff,
            "eye_max_diff_on_visemes": eye_diff,
            "outer_eye_rim_diff": rim_diff,
            "eye_socket_ssim": ssim_val,
        }
    elif test_name == "test_07_dialogue_lipsync":
        lag = tel.get("lip_sync_lag_frames", tel.get("best_lag_frames"))
        sil = tel.get("silent_mouth_closed_ratio")
        if lag is not None and sil is not None:
            special_ok = abs(int(lag)) <= 2 and float(sil) >= 0.95
            special_checks = {"pass": special_ok, "lag_frames": lag, "silent_mouth_closed_ratio": sil}

    visual_blink_res: dict[str, Any] = {"checked": False, "pass": True}
    if test_name in BLINK_VERIFIED_TESTS:
        visual_blink_res = verify_rendered_blink_transitions(normal_mp4, tel)
        visual_blink_res["checked"] = True
        if not visual_blink_res["pass"]:
            special_ok = False

    passed = clips_ok and strip_ok and jerk_ok and blink_ok and special_ok
    return {
        "pass": passed,
        "strip": {"pass": strip_ok, "size": [strip_w, strip_h], "kb": round(strip_jpg.stat().st_size / 1024.0, 1)},
        "clips": clips_res,
        "max_jerk_px_f3": round(float(max_jerk), 4) if max_jerk is not None else None,
        "jerk_ok": jerk_ok,
        "blink_intervals_s": [round(x, 3) for x in intervals],
        "blink_interval_std_s": round(float(blink_std), 4) if blink_std is not None else None,
        "blink_ok": blink_ok,
        "visual_blink_check": visual_blink_res,
        "special_checks": special_checks,
    }, intervals


# ---------------------------------------------------------------------------
# Inspector HTML + HyperFrames Check
# ---------------------------------------------------------------------------

def verify_lab_inspector_html() -> dict[str, Any]:
    if not INSPECTOR_HTML.exists():
        return {"pass": False, "exists": False, "path": str(INSPECTOR_HTML)}

    html_txt = INSPECTOR_HTML.read_text(encoding="utf-8", errors="ignore")
    is_hf = (LAB_DIR / "hyperframes.json").exists() or ("data-hf-" in html_txt) or ("hyperframes" in html_txt.lower())
    hf_res: dict[str, Any] = {"detected": is_hf}
    if is_hf:
        hf_bin = shutil.which("hyperframes")
        if hf_bin:
            proc = subprocess.run(
                [hf_bin, "check"],
                cwd=str(LAB_DIR),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            hf_res["ran"] = True
            hf_res["returncode"] = proc.returncode
            hf_res["pass"] = proc.returncode == 0
            hf_res["output_tail"] = (proc.stdout + "\n" + proc.stderr).strip().splitlines()[-10:]
        else:
            hf_res["ran"] = False
            hf_res["pass"] = True  # Fallback to Playwright verification below

    # Playwright offline DOM/load check
    pw_res: dict[str, Any] = {"pass": False}
    try:
        from playwright.sync_api import sync_playwright

        url = INSPECTOR_HTML.resolve().as_uri()
        page_errors: list[str] = []
        console_errors: list[str] = []
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.on("pageerror", lambda exc: page_errors.append(str(exc)))
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.goto(url, wait_until="domcontentloaded", timeout=15000)
            page.wait_for_timeout(600)
            body_text = page.inner_text("body")
            controls_cnt = page.locator("button, select, input, video").count()
            tests_referenced = sum(1 for t in REQUIRED_LAB_TESTS if (t in html_txt or t in body_text or t[:7] in body_text))
            browser.close()
        pw_ok = len(page_errors) == 0 and len(body_text.strip()) > 30 and controls_cnt >= 3 and tests_referenced >= 8
        pw_res = {
            "pass": pw_ok,
            "page_errors": page_errors,
            "console_errors": console_errors[:10],
            "controls_count": controls_cnt,
            "tests_referenced": tests_referenced,
        }
    except Exception as exc:
        pw_res = {"pass": False, "error": str(exc)}

    passed = pw_res["pass"] and hf_res.get("pass", True)
    return {"pass": passed, "exists": True, "playwright": pw_res, "hyperframes": hf_res}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    print("=== M3 BLACK-BOX QA: ANIMATION LAB (8 TESTS + INSPECTOR) ===")
    test_results: dict[str, Any] = {}
    all_intervals: list[float] = []
    for tname in REQUIRED_LAB_TESTS:
        res, intervals = validate_single_lab_test(tname)
        test_results[tname] = res
        all_intervals.extend(intervals)
        print(f"  {tname:32s}: pass={res['pass']}")

    global_blink_std = float(np.std(all_intervals)) if len(all_intervals) >= 2 else None
    global_blink_ok = (global_blink_std is not None) and (global_blink_std >= 0.35)

    inspector_res = verify_lab_inspector_html()
    print(f"  lab_inspector.html              : pass={inspector_res['pass']}")
    print(f"  global_blink_interval_std_s     : {round(global_blink_std, 4) if global_blink_std is not None else None} (ok={global_blink_ok})")

    tests_ok = all(r["pass"] for r in test_results.values())
    overall_pass = tests_ok and global_blink_ok and inspector_res["pass"]

    report = {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "overall_pass": overall_pass,
        "tests_all_pass": tests_ok,
        "global_blink": {
            "pass": global_blink_ok,
            "interval_count": len(all_intervals),
            "blink_interval_std_s": round(global_blink_std, 4) if global_blink_std is not None else None,
        },
        "lab_inspector": inspector_res,
        "tests": test_results,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[REPORT SAVED] {REPORT_PATH} | overall_pass={overall_pass}")
    return 0 if overall_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
