"""
export_wav_48k.py — Convert ComfyUI TTS Audio Suite lossless FLAC outputs into
broadcast-standard 48 kHz 16-bit PCM WAV files ready for DaVinci Resolve, Filmora,
and lip-sync pipelines.
"""
import argparse
import subprocess
from pathlib import Path


def convert_all(src_dir: Path, dst_dir: Path, channels: int = 1) -> None:
    dst_dir.mkdir(parents=True, exist_ok=True)
    files = sorted(src_dir.glob("*.flac"))
    if not files:
        print(f"No .flac files found in {src_dir}")
        return
    for f in files:
        out = dst_dir / (f.stem + ".wav")
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(f), "-ar", "48000", "-ac", str(channels), "-c:a", "pcm_s16le", str(out)],
            check=True,
        )
        print(f"[OK] {f.name} -> {out} ({out.stat().st_size/1024:.1f} KB)")


def main() -> None:
    p = argparse.ArgumentParser(description="Convert ComfyUI TTS FLAC outputs to 48kHz 16-bit PCM WAV")
    p.add_argument(
        "--src",
        type=Path,
        default=Path(r"C:\Users\jerem\AppData\Local\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI\output\tts_abeille"),
    )
    p.add_argument(
        "--dst",
        type=Path,
        default=Path(r"C:\Users\jerem\vidéo ia\tts-audio-suite-studio\outputs_abeille_voyageuse"),
    )
    p.add_argument("--stereo", action="store_true", help="Export 2-channel stereo instead of mono (mono is ideal for Resolve/lip-sync)")
    args = p.parse_args()
    convert_all(args.src, args.dst, channels=2 if args.stereo else 1)


if __name__ == "__main__":
    main()
