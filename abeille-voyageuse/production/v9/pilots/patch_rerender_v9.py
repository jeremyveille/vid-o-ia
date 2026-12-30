"""
patch_rerender_v9.py — Fast targeted re-render of only the patched V9 pilot shots:
  - Poppy V9: S02, S03 (clean crimson poppy occlusion, no green stem halo), S05 (match-cut centered)
  - Tired Flower V9: S06 (gentler, painterly golden shimmer wave without highlight blow)
"""
from __future__ import annotations

import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import render_pilot_poppy_v9 as poppy
import render_pilot_tired_flower_v9 as tired


def reassemble(mod, audio: dict) -> None:
    ct = mod.TMP_DIR / "concat.txt"
    lines = [f"file '{(mod.CACHE_DIR / (s['id'] + '.mkv')).as_posix()}'" for s in mod.SHOTS]
    ct.write_text("\n".join(lines), encoding="utf-8")
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(ct),
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", "30", "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-an", "-movflags", "+faststart", str(mod.OUT_SILENT_MP4),
    ], check=True)
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", str(mod.OUT_SILENT_MP4), "-i", str(audio["master_wav"]),
        "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-metadata:s:a:0", "language=fra", "-shortest", "-movflags", "+faststart", str(mod.OUT_AUDIO_MP4),
    ], check=True)


def main() -> None:
    print("[PATCH] Re-rendering Poppy V9 S02, S03, S05...")
    p_audio = poppy._build_audio_and_visemes()
    p_choreo = poppy._build_choreography(p_audio["visemes"], p_audio["openness"])
    p_tasks = [
        {"si": si, "frames": p_choreo["frames"][poppy.SHOTS[si]["f0"]:poppy.SHOTS[si]["f1"]],
         "cache_mkv": str(poppy.CACHE_DIR / f"{poppy.SHOTS[si]['id']}.mkv")}
        for si in (1, 2, 4)
    ]
    with ProcessPoolExecutor(max_workers=3, initializer=poppy._init_worker) as ex:
        for r in ex.map(poppy._render_shot_worker, p_tasks):
            print("  POPPY", r)
    reassemble(poppy, p_audio)
    poppy._save_strip(poppy.OUT_AUDIO_MP4, poppy.OUT_DIR / "pilot_poppy_v9_beats_strip.jpg")
    poppy._save_landing_slowmo_strip(poppy.OUT_AUDIO_MP4, poppy.OUT_DIR / "slowmo_landing_v9_strip.jpg")

    print("[PATCH] Re-rendering Tired Flower V9 S06...")
    t_audio = tired._build_audio_and_visemes()
    t_choreo = tired._build_choreography(t_audio["visemes"], t_audio["openness"])
    t_task = {
        "si": 5, "frames": t_choreo["frames"][tired.SHOTS[5]["f0"]:tired.SHOTS[5]["f1"]],
        "cache_mkv": str(tired.CACHE_DIR / f"{tired.SHOTS[5]['id']}.mkv"),
    }
    tired._init_worker()
    print("  TIRED", tired._render_shot_worker(t_task))
    reassemble(tired, t_audio)
    tired._save_strip(tired.OUT_AUDIO_MP4, tired.OUT_DIR / "pilot_tired_flower_v9_beats_strip.jpg")
    tired._save_revival_strip(tired.OUT_AUDIO_MP4, tired.OUT_DIR / "slowmo_revival_v9_strip.jpg")
    print("[PATCH COMPLETE]")


if __name__ == "__main__":
    main()
