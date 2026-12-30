"""
qa_v9_pilots.py — Automated technical QA verifier for V9 Pilots & Baseline Integrity.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
PROD_DIR = HERE.parent
MASTERS_DIR = PROD_DIR / "masters"
QA_DIR = HERE / "qa"


def ffprobe_json(path: Path) -> dict:
    raw = subprocess.check_output([
        "ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ], text=True, encoding="utf-8")
    return json.loads(raw)


def measure_video_health(path: Path) -> dict:
    cap = cv2.VideoCapture(str(path))
    n = 0
    mid_blacks = 0
    flashes = 0
    max_freeze = 0
    cur_freeze = 0
    prev_luma = None
    prev_gray = None
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        sm = cv2.resize(gray, (160, 90), interpolation=cv2.INTER_AREA).astype(np.float32)
        luma = float(sm.mean())
        if 4 <= n and luma < 4.0:
            mid_blacks += 1
        if prev_luma is not None and (luma - prev_luma) > 55.0 and luma > 210.0:
            flashes += 1
        if prev_gray is not None:
            diff = float(np.mean(np.abs(sm - prev_gray)))
            if diff < 0.08:
                cur_freeze += 1
                max_freeze = max(max_freeze, cur_freeze)
            else:
                cur_freeze = 0
        prev_luma = luma
        prev_gray = sm
        n += 1
    cap.release()
    return {
        "frames_read": n,
        "mid_black_frames": mid_blacks,
        "unexpected_flashes": flashes,
        "max_consec_freeze_frames": max_freeze,
    }


def check_one(mp4: Path, expect_audio: bool, telemetry_path: Path | None = None) -> dict:
    info = ffprobe_json(mp4)
    v_s = [s for s in info["streams"] if s["codec_type"] == "video"]
    a_s = [s for s in info["streams"] if s["codec_type"] == "audio"]
    vs = v_s[0]
    res = {
        "file": mp4.name,
        "size_mb": round(mp4.stat().st_size / (1024 * 1024), 2),
        "width": vs["width"],
        "height": vs["height"],
        "fps": vs["r_frame_rate"],
        "pix_fmt": vs["pix_fmt"],
        "codec": vs["codec_name"],
        "duration_s": round(float(info["format"]["duration"]), 4),
        "audio_streams": len(a_s),
        "audio_sr": int(a_s[0]["sample_rate"]) if a_s else None,
        "audio_ch": int(a_s[0]["channels"]) if a_s else None,
        "health": measure_video_health(mp4),
    }
    if expect_audio and a_s:
        vd = float(vs.get("duration", info["format"]["duration"]))
        ad = float(a_s[0].get("duration", info["format"]["duration"]))
        res["av_diff_s"] = round(abs(vd - ad), 4)
    if telemetry_path and telemetry_path.exists():
        res["telemetry"] = json.loads(telemetry_path.read_text(encoding="utf-8"))
    ok = (
        vs["width"] == 1920 and vs["height"] == 1080 and vs["r_frame_rate"] == "30/1"
        and vs["pix_fmt"] == "yuv420p" and vs["codec_name"] == "h264"
        and res["audio_streams"] == (1 if expect_audio else 0)
        and res["health"]["mid_black_frames"] == 0
        and res["health"]["unexpected_flashes"] == 0
        and res["health"]["max_consec_freeze_frames"] < 6
    )
    if expect_audio and a_s:
        ok = ok and res["av_diff_s"] <= 0.05
    res["pass"] = ok
    return res


def main() -> None:
    QA_DIR.mkdir(parents=True, exist_ok=True)
    checks = [
        check_one(MASTERS_DIR / "Pilote_Coquelicots_V9_Audio_1080p30.mp4", True, HERE / "pilots" / "poppy" / "pilot_poppy_v9_telemetry.json"),
        check_one(MASTERS_DIR / "Pilote_Coquelicots_V9_Silent_1080p30.mp4", False),
        check_one(MASTERS_DIR / "Pilote_Fleur_Fatiguee_V9_Audio_1080p30.mp4", True, HERE / "pilots" / "tired_flower" / "pilot_tired_flower_v9_telemetry.json"),
        check_one(MASTERS_DIR / "Pilote_Fleur_Fatiguee_V9_Silent_1080p30.mp4", False),
    ]
    report = {
        "overall_pass": all(c["pass"] for c in checks),
        "checks": checks,
    }
    out = QA_DIR / "qa_v9_pilots_report.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    for c in checks:
        print(f"[{'PASS' if c['pass'] else 'FAIL'}] {c['file']} {c['width']}x{c['height']}@{c['fps']} {c['size_mb']}MB dur={c['duration_s']}s audio={c['audio_streams']} health={c['health']}")
    print("OVERALL:", "PASS" if report["overall_pass"] else "FAIL")


if __name__ == "__main__":
    main()
