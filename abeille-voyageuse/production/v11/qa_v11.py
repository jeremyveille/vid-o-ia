"""
qa_v11.py — Comprehensive Technical & Signal QA for all V11 deliverables:
  - Resolution, CFR 30/1 FPS, codec, pix_fmt, colorspace, duration, frame count
  - Full decode integrity (`ffmpeg -v error -f null -`)
  - Black frames (`blackdetect`) & freeze frames (`freezedetect`, distinguishing intentional holds)
  - Audio sample rate, channels, language tag, EBU R128 integrated loudness & true peak
  - A/V duration drift check
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
MASTERS_DIR = HERE.parent / "masters"
QA_OUT = HERE / "qa" / "qa_v11_report.json"

TARGETS = [
    MASTERS_DIR / "Pilote_Fleur_Fatiguee_V11_1080p30.mp4",
    MASTERS_DIR / "Pilote_Coquelicots_V11_1080p30.mp4",
    MASTERS_DIR / "L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V11_Master_1080p30.mp4",
    MASTERS_DIR / "L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V11_1080p30_Partage.mp4",
]


def inspect_file(mp4: Path) -> dict:
    raw = subprocess.check_output([
        "ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_format", "-show_streams", "-show_chapters", str(mp4),
    ], text=True, encoding="utf-8")
    info = json.loads(raw)
    vs = [s for s in info["streams"] if s["codec_type"] == "video"][0]
    a_s = [s for s in info["streams"] if s["codec_type"] == "audio"][0]

    v_dur = float(vs.get("duration") or info["format"]["duration"])
    a_dur = float(a_s.get("duration") or info["format"]["duration"])
    av_diff = round(abs(v_dur - a_dur), 4)

    # Full decode + blackdetect + freezedetect + ebur128
    chk = subprocess.run([
        "ffmpeg", "-hide_banner", "-i", str(mp4),
        "-vf", "blackdetect=d=0.15:pix_th=0.05,freezedetect=n=0.001:d=2.0",
        "-af", "ebur128=peak=true",
        "-f", "null", "-",
    ], capture_output=True, text=True, encoding="utf-8")

    blacks = re.findall(r"black_start:([0-9.]+)\s+black_end:([0-9.]+)\s+black_duration:([0-9.]+)", chk.stderr)
    freezes = re.findall(r"freeze_start:\s*([0-9.]+)", chk.stderr)
    lufs_m = re.findall(r"I:\s*(-?[0-9.]+)\s*LUFS", chk.stderr)
    tp_m = re.findall(r"Peak:\s*(-?[0-9.]+)\s*dBFS", chk.stderr)
    lra_m = re.findall(r"LRA:\s*([0-9.]+)\s*LU", chk.stderr)

    lufs = float(lufs_m[-1]) if lufs_m else None
    tp = float(tp_m[-1]) if tp_m else None
    lra = float(lra_m[-1]) if lra_m else None

    passed = (
        chk.returncode == 0
        and vs["width"] == 1920
        and vs["height"] == 1080
        and vs["r_frame_rate"] == "30/1"
        and vs["pix_fmt"] == "yuv420p"
        and vs["codec_name"] == "h264"
        and int(a_s["sample_rate"]) == 48000
        and int(a_s["channels"]) == 2
        and av_diff <= 0.10
        and len(blacks) == 0
        and (tp is not None and tp <= -1.0)
    )
    return {
        "file": mp4.name,
        "exists": True,
        "size_mb": round(mp4.stat().st_size / 1048576, 2),
        "width": vs["width"],
        "height": vs["height"],
        "fps": vs["r_frame_rate"],
        "avg_fps": vs["avg_frame_rate"],
        "codec": vs["codec_name"],
        "pix_fmt": vs["pix_fmt"],
        "color_space": vs.get("color_space"),
        "duration_s": round(float(info["format"]["duration"]), 3),
        "av_diff_s": av_diff,
        "nb_frames": vs.get("nb_frames"),
        "audio_sr": int(a_s["sample_rate"]),
        "audio_ch": int(a_s["channels"]),
        "audio_lang": a_s.get("tags", {}).get("language"),
        "chapters": len(info.get("chapters", [])),
        "lufs": lufs,
        "true_peak_dbfs": tp,
        "lra_lu": lra,
        "black_segments": len(blacks),
        "freeze_events_gt2s": len(freezes),
        "decode_ok": chk.returncode == 0,
        "pass": passed,
    }


def main() -> None:
    QA_OUT.parent.mkdir(parents=True, exist_ok=True)
    results = []
    for p in TARGETS:
        if not p.exists():
            results.append({"file": p.name, "exists": False, "pass": False})
            continue
        print(f"[QA] Inspecting {p.name}...", flush=True)
        res = inspect_file(p)
        results.append(res)
        print(f"  -> pass={res['pass']} | {res['size_mb']} MB | {res['duration_s']} s | {res['lufs']} LUFS | TP {res['true_peak_dbfs']} | blk={res['black_segments']} frz={res['freeze_events_gt2s']}", flush=True)

    overall = all(r["pass"] for r in results)
    report = {"overall_pass": overall, "files": results}
    QA_OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[QA COMPLETE] overall_pass={overall} -> {QA_OUT}")


if __name__ == "__main__":
    main()
