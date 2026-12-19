"""
qa_ch06_pilot.py — Automated non-visual QA suite for Chapter 6 Pilot (Canonical Lili l'abeille).
Checks all canonical Lili assets, pixel-locked RGBA expression triplet, clean Shot 4 pair,
audio tracks, FFprobe stream specs, and temporal flicker / black-frame detection.
"""
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

PROJECT_DIR = Path(r"C:\Users\jerem\vidéo ia\abeille-voyageuse")
ASSETS_DIR = PROJECT_DIR / "assets" / "pilot_ch06"
TIMINGS_PATH = PROJECT_DIR / "scripts" / "timings_multivoice.json"
OUT_VIDEO = PROJECT_DIR / "L_Abeille_Voyageuse_Pilote_Ch06_2D_Moderne_1080p.mp4"

sys.path.insert(0, str(PROJECT_DIR / "scripts"))
import render_ch06_pilot as r  # noqa: E402

EXPECTED_ASSETS = [
    ("lili_pollen_hd_talk.png", (1536, 1536)),
    ("lili_fly_hd.png", (1536, 1536)),
    ("lili_pollen_edit_closed.png", (768, 768)),
    ("lili_pollen_edit_blink.png", (768, 768)),
    ("shot1_meadow_tired.png", (1280, 720)),
    ("shot3_flowers_tired.png", (1280, 720)),
    ("shot3_flowers_awake.png", (1280, 720)),
    ("shot4_thanks_closed.png", (1280, 720)),
    ("shot4_bg_clean.png", (1280, 720)),
    ("shot4_thanks_talk.png", (1280, 720)),
]


def check_assets() -> tuple[list[str], list[str]]:
    present, missing = [], []
    print("=== 1. PILOT CH06 CANONICAL ASSETS CHECK ===")
    for name, exp_size in EXPECTED_ASSETS:
        p = ASSETS_DIR / name
        if not p.exists() or p.stat().st_size < 50_000:
            missing.append(name)
            print(f"  [MISSING] {name}")
            continue
        im = Image.open(p)
        ok_size = im.size == exp_size
        present.append(name)
        print(f"  [OK]      {name:28s} size={im.size} (expected {exp_size}, match={ok_size}) {p.stat().st_size/1e6:.2f} MB")
    return present, missing


def check_canonical_lili_triplet() -> None:
    print("\n=== 2. CANONICAL LILI PIXEL-LOCK QA ===")
    cl, tl, bl = r.build_canonical_lili_sprites()
    # Verify outer top-left wing/hat area (top 200px) has ZERO diff across all 3 expressions
    hat_ct = float(np.abs(cl[:200, :, :3] - tl[:200, :, :3]).max())
    hat_cb = float(np.abs(cl[:200, :, :3] - bl[:200, :, :3]).max())
    mouth_diff = float(np.abs(cl[:, :, :3] - tl[:, :, :3]).max())
    eye_diff = float(np.abs(cl[:, :, :3] - bl[:, :, :3]).max())
    assert hat_ct < 1e-4 and hat_cb < 1e-4, f"Hat/wings drifted! hat_ct={hat_ct}, hat_cb={hat_cb}"
    assert mouth_diff > 0.30, f"Mouth delta too small: {mouth_diff}"
    assert eye_diff > 0.30, f"Eye delta too small: {eye_diff}"
    print(f"  [PASS] Canonical Lili locked: hat_max_diff={max(hat_ct, hat_cb):.6f}, mouth_delta={mouth_diff:.3f}, eye_delta={eye_diff:.3f}")


def check_shot4_clean_lock() -> None:
    print("\n=== 3. SHOT 4 CLEAN & LIP-SYNC QA ===")
    c_orig = r.load_rgb_1080p(ASSETS_DIR / "shot4_thanks_closed.png")
    c_bg = r.load_rgb_1080p(ASSETS_DIR / "shot4_bg_clean.png")
    t_orig = r.load_rgb_1080p(ASSETS_DIR / "shot4_thanks_talk.png")
    cl, tl = r.build_clean_shot4_pair(c_orig, c_bg, t_orig)
    bg_diff = float(np.abs(cl[:150, :, :] - tl[:150, :, :]).mean()) * 255.0
    mouth_max = float(np.abs(cl - tl).max())
    assert bg_diff < 1e-3, f"Shot 4 top background drifted: {bg_diff}"
    assert mouth_max > 0.30, f"Shot 4 mouth delta too small: {mouth_max}"
    print(f"  [PASS] Shot 4 clean pair: top_bg_diff={bg_diff:.4f}/255, mouth_delta={mouth_max:.3f}")


def check_audio_and_timings() -> None:
    print("\n=== 4. AUDIO & TIMINGS QA ===")
    timings = json.loads(TIMINGS_PATH.read_text(encoding="utf-8"))
    ch6 = [c for c in timings["chapters"] if c["index"] == 6][0]
    assert len(ch6["segments"]) == 4
    for rel in [ch6["vo_wav"], "assets/audio/bgm_meadow.mp3", "assets/audio/sfx_buzz.mp3"]:
        fp = PROJECT_DIR / rel
        assert fp.exists() and fp.stat().st_size > 10_000, f"Missing audio: {fp}"
    print(f"  [PASS] Ch06 timings ({ch6['scene_duration']}s, 4 segments) & all 3 audio assets verified.")


def check_rendered_video() -> None:
    print("\n=== 5. RENDERED VIDEO QA ===")
    if not OUT_VIDEO.exists():
        print(f"  [PENDING] {OUT_VIDEO.name} not rendered yet.")
        return
    probe = json.loads(
        subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-print_format", "json",
                "-show_format", "-show_streams", str(OUT_VIDEO),
            ]
        ).decode("utf-8")
    )
    v = [s for s in probe["streams"] if s["codec_type"] == "video"][0]
    a = [s for s in probe["streams"] if s["codec_type"] == "audio"][0]
    dur = float(probe["format"]["duration"])
    print(f"  Video: {v['width']}x{v['height']} {v['r_frame_rate']}fps codec={v['codec_name']} pix_fmt={v['pix_fmt']} dur={dur:.2f}s")
    print(f"  Audio: {a['codec_name']} {a['sample_rate']}Hz ch={a['channels']} bitrate={a.get('bit_rate', '?')}")
    assert v["width"] == 1920 and v["height"] == 1080
    assert abs(dur - 15.81) < 0.35, f"Unexpected duration: {dur}"

    cap = cv2.VideoCapture(str(OUT_VIDEO))
    prev = None
    diffs = []
    lums = []
    idx = 0
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        small = cv2.resize(bgr, (320, 180)).astype(np.float32)
        lums.append(float(small.mean()))
        if prev is not None:
            diffs.append((idx / 30.0, float(np.abs(small - prev).mean())))
        prev = small
        idx += 1
    cap.release()

    shot2_diffs = [d for t, d in diffs if 4.6 <= t <= 8.5]
    shot4_diffs = [d for t, d in diffs if 12.2 <= t <= 15.2]
    mid_black = sum(1 for i, lv in enumerate(lums) if 15 <= i <= len(lums) - 20 and lv < 5.0)
    print(f"  Frames={idx}, mid_black_frames={mid_black}")
    print(f"  Shot 2 frame-to-frame delta: mean={np.mean(shot2_diffs):.2f}, max={np.max(shot2_diffs):.2f}")
    print(f"  Shot 4 frame-to-frame delta: mean={np.mean(shot4_diffs):.2f}, max={np.max(shot4_diffs):.2f}")
    assert mid_black == 0, f"Detected {mid_black} unexpected black frames!"
    assert np.max(shot2_diffs) < 12.0, f"Shot 2 flicker detected (max delta={np.max(shot2_diffs):.2f})!"
    assert np.max(shot4_diffs) < 12.0, f"Shot 4 flicker detected (max delta={np.max(shot4_diffs):.2f})!"
    print("  [PASS] Zero unexpected black frames, zero background flicker!")


def main() -> None:
    present, missing = check_assets()
    if not missing:
        check_canonical_lili_triplet()
        check_shot4_clean_lock()
    check_audio_and_timings()
    check_rendered_video()
    print(f"\nSUMMARY: {len(present)}/{len(EXPECTED_ASSETS)} canonical assets ready, {len(missing)} missing.")


if __name__ == "__main__":
    main()
