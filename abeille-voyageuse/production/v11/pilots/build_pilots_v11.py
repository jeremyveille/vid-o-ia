"""
build_pilots_v11.py — Assemble V11 Cinema Pilots:
  - Pilote_Fleur_Fatiguee_V11_1080p30.mp4 (7 continuous shots A->G, 24.20 s)
  - Pilote_Coquelicots_V11_1080p30.mp4 (8 poetic shots, 26.80 s)

Combines:
  - Best theatrical MiniMax H3 non-turbo (20-step) shots restored via `upscale_v11.py`
    (edge-preserving denoise + 2-stage Lanczos + Sobel ink-aware cel sharpening + motion-aware anti-shimmer)
  - Native 1080p V9 multiplan, POV dive & Parisian French spectral lip-sync CU shots
  - Gentle motivated breathing/push-in polish on static holds (zero teleport, zero glow-pop)
  - 48 kHz Parisian French audio mastered to EBU R128 -16.0 LUFS / TP <= -1.5 dBTP
  - Synchronized V10 vs V11 side-by-side comparison videos & 12-frame contact strips
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
V11_DIR = HERE.parent
PROD_DIR = V11_DIR.parent
V9_DIR = PROD_DIR / "v9"
MASTERS_DIR = PROD_DIR / "masters"
COMP_DIR = V11_DIR / "comparisons"
TMP_DIR = HERE / "_tmp"

sys.path.insert(0, str(V11_DIR / "engine"))
from upscale_v11 import upscale_clip_cel_v11  # noqa: E402

MM_DIR = V9_DIR / "comfy" / "outputs_minimax"
POPPY_V9_AUDIO = V9_DIR / "pilots" / "poppy" / "_tmp" / "poppy_v9_master_48k.wav"
TIRED_V9_AUDIO = V9_DIR / "pilots" / "tired_flower" / "_tmp" / "tired_v9_master_48k.wav"

POPPY_S01 = V9_DIR / "pilots" / "poppy" / "_cache" / "S01.mkv"
POPPY_S02 = V9_DIR / "pilots" / "poppy" / "_cache" / "S02.mkv"
POPPY_S09 = V9_DIR / "pilots" / "poppy" / "_cache" / "S09.mkv"

TIRED_S03 = V9_DIR / "pilots" / "tired_flower" / "_cache" / "S03.mkv"
TIRED_S05 = V9_DIR / "pilots" / "tired_flower" / "_cache" / "S05.mkv"
TIRED_S07 = V9_DIR / "pilots" / "tired_flower" / "_cache" / "S07.mkv"
TIRED_S08 = V9_DIR / "pilots" / "tired_flower" / "_cache" / "S08.mkv"

V10_POPPY = MASTERS_DIR / "Pilote_Coquelicots_V10_Cinema_1080p30.mp4"
V10_FLOWER = MASTERS_DIR / "Pilote_Fleur_Fatiguee_V10_Cinema_1080p30.mp4"

W, H, FPS = 1920, 1080, 30


def encode_native_shot_v11(
    src: Path, dst: Path, dur_s: float, zoom_start: float = 1.0, zoom_end: float = 1.0,
    pan_x_start: float = 0.0, pan_x_end: float = 0.0, crf: int = 15,
) -> None:
    """Normalize a native 1080p MKV shot with subtle motivated camera breathing/push-in."""
    n_out = max(1, int(round(dur_s * FPS)))
    vf = (
        f"fps={FPS},scale={W}:{H}:flags=lanczos,"
        f"setsar=1,format=yuv420p"
    )
    if abs(zoom_end - zoom_start) > 0.002 or abs(zoom_start - 1.0) > 0.002 or abs(pan_x_end - pan_x_start) > 0.5:
        cap = cv2.VideoCapture(str(src))
        frames = []
        while len(frames) < n_out:
            ok, bgr = cap.read()
            if not ok:
                break
            frames.append(bgr)
        cap.release()
        while len(frames) < n_out:
            frames.append(frames[-1])

        proc = subprocess.Popen([
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
            "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
            "-crf", str(crf), "-preset", "medium", "-pix_fmt", "yuv420p",
            "-r", str(FPS), "-fps_mode", "cfr",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
            "-an", str(dst),
        ], stdin=subprocess.PIPE)
        for i, bgr in enumerate(frames[:n_out]):
            if bgr.shape[1] != W or bgr.shape[0] != H:
                bgr = cv2.resize(bgr, (W, H), interpolation=cv2.INTER_LANCZOS4)
            u = i / float(max(1, n_out - 1))
            ue = u * u * (3.0 - 2.0 * u)
            z = zoom_start + (zoom_end - zoom_start) * ue
            px = pan_x_start + (pan_x_end - pan_x_start) * ue
            cw = W / z
            ch = H / z
            cx = W * 0.5 + px
            cy = H * 0.5
            x0 = max(0.0, min(W - cw, cx - cw * 0.5))
            y0 = max(0.0, min(H - ch, cy - ch * 0.5))
            M = np.array([[z, 0.0, -x0 * z], [0.0, z, -y0 * z]], dtype=np.float32)
            out = cv2.warpAffine(bgr, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
            proc.stdin.write(out.tobytes())
        proc.stdin.close()
        proc.wait()
    else:
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", str(src), "-t", f"{dur_s:.3f}",
            "-vf", vf,
            "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
            "-crf", str(crf), "-preset", "medium", "-pix_fmt", "yuv420p",
            "-r", str(FPS), "-fps_mode", "cfr",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
            "-an", str(dst),
        ], check=True)


def concat_and_mux(parts: list[Path], audio_wav: Path, out_mp4: Path, tag: str) -> None:
    ct = TMP_DIR / f"concat_{tag}.txt"
    ct.write_text("\n".join(f"file '{p.as_posix()}'" for p in parts), encoding="utf-8")
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "concat", "-safe", "0", "-i", str(ct),
        "-i", str(audio_wav),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-metadata:s:a:0", "language=fra",
        "-shortest", "-movflags", "+faststart", str(out_mp4),
    ], check=True)


def save_strip(mp4: Path, out_jpg: Path, title: str, cols: int = 4, rows: int = 3) -> None:
    cap = cv2.VideoCapture(str(mp4))
    nf = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    tw, th = 480, 270
    sheet = Image.new("RGB", (cols * tw + 20, rows * (th + 28) + 48), (16, 15, 14))
    dr = ImageDraw.Draw(sheet)
    try:
        fh = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 20)
        fl = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 13)
    except OSError:
        fh = fl = ImageFont.load_default()
    dr.text((14, 10), title, font=fh, fill=(255, 232, 168))
    total = cols * rows
    for i in range(total):
        fi = min(nf - 1, int(round((i + 0.5) * nf / float(total))))
        cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
        ok, bgr = cap.read()
        if not ok:
            continue
        im = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)).resize((tw, th), Image.Resampling.LANCZOS)
        x = 8 + (i % cols) * (tw + 2)
        y = 44 + (i // cols) * (th + 28)
        sheet.paste(im, (x, y + 18))
        dr.text((x + 4, y + 1), f"t={fi / 30.0:.2f}s (f={fi})", font=fl, fill=(230, 230, 230))
    cap.release()
    sheet.save(out_jpg, quality=92)


def build_side_by_side(left_mp4: Path, right_mp4: Path, out_mp4: Path, dur: float, lbl_l: str, lbl_r: str) -> None:
    font = "C\\:/Windows/Fonts/segoeuib.ttf"
    fc = (
        f"[0:v]scale=960:1080:force_original_aspect_ratio=decrease,pad=960:1080:(ow-iw)/2:(oh-ih)/2:black,"
        f"drawtext=fontfile='{font}':text='{lbl_l}':x=20:y=24:fontsize=28:fontcolor=white:box=1:boxcolor=black@0.65[l];"
        f"[1:v]scale=960:1080:force_original_aspect_ratio=decrease,pad=960:1080:(ow-iw)/2:(oh-ih)/2:black,"
        f"drawtext=fontfile='{font}':text='{lbl_r}':x=20:y=24:fontsize=28:fontcolor=0xFFE082:box=1:boxcolor=black@0.65[r];"
        f"[l][r]hstack=inputs=2[v]"
    )
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-t", f"{dur:.2f}", "-i", str(left_mp4),
        "-t", f"{dur:.2f}", "-i", str(right_mp4),
        "-filter_complex", fc,
        "-map", "[v]", "-map", "1:a:0",
        "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", "30", "-fps_mode", "cfr",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart", str(out_mp4),
    ], check=True)


def main() -> None:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    COMP_DIR.mkdir(parents=True, exist_ok=True)
    MASTERS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. PILOT TIRED FLOWER V11 — 7 CONTINUOUS SHOTS A->G (24.20 s)
    print("[V11] Building Pilote_Fleur_Fatiguee_V11_1080p30.mp4 (A->G)...", flush=True)
    f_parts = []
    shots_f = [
        ("mm",     MM_DIR / "minimax_tired_approach.mp4", 5.90, "f_A_discover_approach"),
        ("native", TIRED_S03,                             2.70, "f_B_flower_tired_cu"),
        ("mm",     MM_DIR / "minimax_tired_listen.mp4",   2.60, "f_C_lili_listen"),
        ("native", TIRED_S05,                             4.50, "f_D_lili_speak_lipsync"),
        ("mm",     MM_DIR / "minimax_tired_awaken.mp4",   4.20, "f_E_organic_renaissance"),
        ("native", TIRED_S07,                             2.10, "f_F_joy_reaction"),
        ("native", TIRED_S08,                             2.20, "f_G_meadow_pullback"),
    ]
    for kind, src, dur, tag in shots_f:
        dst = TMP_DIR / f"{tag}.mp4"
        if kind == "mm":
            upscale_clip_cel_v11(src, dst, dur, crf=15)
        elif tag == "f_B_flower_tired_cu":
            encode_native_shot_v11(src, dst, dur, zoom_start=1.00, zoom_end=1.05, crf=15)
        elif tag == "f_D_lili_speak_lipsync":
            encode_native_shot_v11(src, dst, dur, zoom_start=1.00, zoom_end=1.04, crf=15)
        elif tag == "f_G_meadow_pullback":
            encode_native_shot_v11(src, dst, dur, zoom_start=1.06, zoom_end=1.00, crf=15)
        else:
            encode_native_shot_v11(src, dst, dur, zoom_start=1.00, zoom_end=1.02, crf=15)
        f_parts.append(dst)
        print(f"  [OK] {tag} ({dur:.2f}s)", flush=True)

    out_f = MASTERS_DIR / "Pilote_Fleur_Fatiguee_V11_1080p30.mp4"
    concat_and_mux(f_parts, TIRED_V9_AUDIO, out_f, "flower_v11")
    save_strip(
        out_f, COMP_DIR / "pilote_fleur_fatiguee_v11_strip.jpg",
        "PILOTE FLEUR FATIGUEE V11 — 7 Plans A->G (MiniMax H3 + Cel-Restore + Zero Teleport + Lip-Sync FR)",
    )
    if V10_FLOWER.exists():
        build_side_by_side(
            V10_FLOWER, out_f, COMP_DIR / "Comparatif_Fleur_Fatiguee_V10_vs_V11_1080p30.mp4",
            24.20, "V10 (LTX-2 + glow)", "V11 (MiniMax H3 + Cel-Restore)",
        )
    print(f"[DONE] {out_f.name} ({out_f.stat().st_size / 1048576:.2f} MB)", flush=True)

    # 2. PILOT POPPY V11 — 8 POETIC SHOTS (26.80 s)
    print("[V11] Building Pilote_Coquelicots_V11_1080p30.mp4 (8 shots)...", flush=True)
    p_parts = []
    shots_p = [
        ("native", POPPY_S01,                                          3.20, "p_01_hills_open"),
        ("native", POPPY_S02,                                          2.10, "p_02_pov_dive"),
        ("mm",     MM_DIR / "minimax_poppy_fly.mp4",                   2.20, "p_03_mm_fly"),
        ("mm",     MM_DIR / "minimax_poppy_react.mp4",                 2.90, "p_04_mm_react"),
        ("mm",     MM_DIR / "test_minimax_h3_i2v_noturbo_poppy_land.mp4", 4.60, "p_05_mm_land"),
        ("mm",     MM_DIR / "minimax_poppy_forage.mp4",                4.60, "p_06_mm_forage"),
        ("native", POPPY_S09,                                          3.80, "p_07_lipsync_cu"),
        ("mm",     MM_DIR / "minimax_poppy_takeoff.mp4",               3.40, "p_08_mm_takeoff"),
    ]
    for kind, src, dur, tag in shots_p:
        dst = TMP_DIR / f"{tag}.mp4"
        if kind == "mm":
            upscale_clip_cel_v11(src, dst, dur, crf=15)
        elif tag == "p_07_lipsync_cu":
            encode_native_shot_v11(src, dst, dur, zoom_start=1.00, zoom_end=1.04, crf=15)
        else:
            encode_native_shot_v11(src, dst, dur, crf=15)
        p_parts.append(dst)
        print(f"  [OK] {tag} ({dur:.2f}s)", flush=True)

    out_p = MASTERS_DIR / "Pilote_Coquelicots_V11_1080p30.mp4"
    concat_and_mux(p_parts, POPPY_V9_AUDIO, out_p, "poppy_v11")
    save_strip(
        out_p, COMP_DIR / "pilote_coquelicots_v11_strip.jpg",
        "PILOTE COQUELICOTS V11 — 8 Plans (MiniMax H3 + Cel-Restore + POV + Lip-Sync FR)",
    )
    if V10_POPPY.exists():
        build_side_by_side(
            V10_POPPY, out_p, COMP_DIR / "Comparatif_Coquelicots_V10_vs_V11_1080p30.mp4",
            24.60, "V10 (LTX-2 1.0x)", "V11 (MiniMax H3 + Cel-Restore)",
        )
    print(f"[DONE] {out_p.name} ({out_p.stat().st_size / 1048576:.2f} MB)", flush=True)


if __name__ == "__main__":
    main()
