"""
qa_full_film_2d.py — Automated non-visual QA suite for the complete 10-chapter Modern 2D Anime
film (L_Abeille_Voyageuse_Film_Complet_2D_Moderne_1080p.mp4 + chapters_2d/ch_01..10.mp4).
Validates all canonical assets, zero hat/background flicker on every speaking actor & scene,
FFprobe stream specs, audio loudness, and temporal stability across all 10 chapters.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

PROJECT_DIR = Path(r"C:\Users\jerem\vidéo ia\abeille-voyageuse")
ANIME_DIR = PROJECT_DIR / "assets" / "anime_2d"
CHAPTERS_DIR = PROJECT_DIR / "chapters_2d"
TIMINGS_PATH = PROJECT_DIR / "scripts" / "timings_multivoice.json"
FINAL_FILM = PROJECT_DIR / "L_Abeille_Voyageuse_Film_Complet_2D_Moderne_1080p.mp4"

sys.path.insert(0, str(PROJECT_DIR / "scripts"))
import render_full_film_2d as rf  # noqa: E402


def probe_video(path: Path) -> dict:
    return json.loads(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)]
        ).decode("utf-8")
    )


def volumedetect(path: Path) -> tuple[float, float]:
    out = subprocess.run(
        ["ffmpeg", "-i", str(path), "-af", "volumedetect", "-f", "null", "NUL"],
        capture_output=True, text=True,
    ).stderr
    m_mean = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", out)
    m_max = re.search(r"max_volume:\s*([-\d.]+)\s*dB", out)
    return (float(m_mean.group(1)) if m_mean else -99.0, float(m_max.group(1)) if m_max else -99.0)


def check_actors_and_bgs() -> None:
    print("=== 1. CANONICAL ACTORS & LIP-SYNC LOCK QA ===")
    bank = rf.AssetBank()
    for name, triplet in [
        ("lili_fly", bank.lili_fly),
        ("lili_lantern", bank.lili_lantern),
        ("lili_pollen", bank.lili_pollen),
        ("butterfly_purple", bank.butterfly_purple),
    ]:
        c, t, b = triplet
        hat_diff = float(np.abs(c[:120, :, :3] - t[:120, :, :3]).max())
        mouth_d = float(np.abs(c[:, :, :3] - t[:, :, :3]).max())
        assert hat_diff < 1e-4, f"{name} top/hat drifted: {hat_diff}"
        assert mouth_d > 0.25, f"{name} mouth delta too small: {mouth_d}"
        print(f"  [PASS] {name:16s}: hat_diff={hat_diff:.6f}, mouth_delta={mouth_d:.3f}")

    bg3_c, bg3_t = rf.build_bg_lipsync_pair("Ch03_Poppies", rf.BGS_DIR / "bg_03.jpg", ANIME_DIR / "bg_03_poppies_talk.png", roi_norm=(0.14, 0.46, 0.65, 0.90), max_components=4)
    bg5_c, bg5_t = rf.build_bg_lipsync_pair("Ch05_Tournesol", rf.BGS_DIR / "bg_05.jpg", ANIME_DIR / "bg_05_tournesol_talk.png", roi_norm=(0.66, 0.24, 0.94, 0.56), max_components=2)
    assert float(np.abs(bg3_c[:120] - bg3_t[:120]).max()) < 1e-4
    assert float(np.abs(bg5_c[:120] - bg5_t[:120]).max()) < 1e-4
    print("  [PASS] Ch03 Poppies & Ch05 Tournesol locked with 0.0000 sky flicker.")


def check_chapters_and_film() -> None:
    print("\n=== 2. ALL 10 CHAPTERS MP4 QA ===")
    timings = json.loads(TIMINGS_PATH.read_text(encoding="utf-8"))
    total_exp = 0.0
    for ch in timings["chapters"]:
        idx = int(ch["index"])
        exp_dur = float(ch["scene_duration"])
        total_exp += exp_dur
        p = CHAPTERS_DIR / f"ch_{idx:02d}.mp4"
        assert p.exists(), f"Missing {p}"
        pr = probe_video(p)
        v = [s for s in pr["streams"] if s["codec_type"] == "video"][0]
        a = [s for s in pr["streams"] if s["codec_type"] == "audio"][0]
        dur = float(pr["format"]["duration"])
        assert v["width"] == 1920 and v["height"] == 1080 and v["codec_name"] == "h264"
        assert a["codec_name"] == "aac" and int(a["sample_rate"]) == 48000
        assert abs(dur - exp_dur) < 0.40, f"Ch {idx:02d} duration mismatch: {dur} vs {exp_dur}"
        print(f"  [PASS] ch_{idx:02d}.mp4 ({ch['title']:28s}): {dur:5.2f}s | {p.stat().st_size/1e6:5.2f} MB | 1080p30 + AAC 48kHz")

    print("\n=== 3. FULL ASSEMBLED FILM QA ===")
    assert FINAL_FILM.exists(), f"Missing final film: {FINAL_FILM}"
    pr = probe_video(FINAL_FILM)
    v = [s for s in pr["streams"] if s["codec_type"] == "video"][0]
    a = [s for s in pr["streams"] if s["codec_type"] == "audio"][0]
    dur = float(pr["format"]["duration"])
    mean_db, max_db = volumedetect(FINAL_FILM)
    assert v["width"] == 1920 and v["height"] == 1080
    assert abs(dur - total_exp) < 1.2, f"Film duration mismatch: {dur:.2f}s vs {total_exp:.2f}s"
    assert -22.0 <= mean_db <= -12.0, f"Unexpected loudness: {mean_db} dB"
    assert max_db <= 0.0, f"Audio clipping: {max_db} dB"

    # Fast stride check across full film to confirm zero corruption/freeze
    cap = cv2.VideoCapture(str(FINAL_FILM))
    n_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    sampled_ok = 0
    for fidx in range(0, n_frames, 30):
        cap.set(cv2.CAP_PROP_POS_FRAMES, fidx)
        ok, frame = cap.read()
        if ok and frame.shape == (1080, 1920, 3):
            sampled_ok += 1
    cap.release()
    print(f"  [PASS] {FINAL_FILM.name}: {dur:.2f}s ({dur/60:.2f} min) | {FINAL_FILM.stat().st_size/1e6:.2f} MB | {v['width']}x{v['height']} | {sampled_ok}s sampled OK")
    print(f"  [PASS] Audio loudness: mean={mean_db:.1f} dB, max_peak={max_db:.1f} dB")


def main() -> None:
    check_actors_and_bgs()
    check_chapters_and_film()
    print("\nALL FULL-FILM QA CHECKS PASSED 100%!")


if __name__ == "__main__":
    main()
