"""
replace_film_chapter.py — Reusable, Non-Destructive, Frame-Accurate Film Chapter Replacer
for L'Abeille Voyageuse (and future animated film chapter upgrades).

Features:
  - Strictly protects original film and replacement chapter (refuses in-place overwrite)
  - Validates all inputs, timecodes, durations, and streams via FFprobe before encoding
  - Produces an intermediate validation clip (end of Ch N-1 + full new Ch N + start of Ch N+1)
  - Produces the complete new film with unified 30fps Rec.709 H.264 + 48kHz 320kbps AAC stereo
    and click-free micro-crossfaded audio seams (zero voice speed-up, zero truncation)
  - Automatically recalculates and embeds navigable MP4 FFMETADATA chapter markers
  - Writes a structured JSON execution log for full reproducibility
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def probe_media(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Media file not found: {path}")
    raw = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_format", "-show_streams", "-show_chapters",
            "-of", "json", str(path),
        ],
        text=True,
    )
    data = json.loads(raw)
    v = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    if not v or not a:
        raise RuntimeError(f"Expected both video and audio streams in {path}")
    return {
        "path": str(path),
        "size_bytes": path.stat().st_size,
        "duration_s": float(data["format"]["duration"]),
        "v_dur_s": float(v.get("duration", data["format"]["duration"])),
        "a_dur_s": float(a.get("duration", data["format"]["duration"])),
        "width": int(v["width"]),
        "height": int(v["height"]),
        "fps": v.get("r_frame_rate"),
        "vcodec": v.get("codec_name"),
        "pix_fmt": v.get("pix_fmt"),
        "acodec": a.get("codec_name"),
        "sample_rate": int(a["sample_rate"]),
        "channels": int(a["channels"]),
        "chapters": data.get("chapters", []),
    }


def build_ffmetadata_chapters(chapters_cfg: list[dict], chapter_num: int, old_start: float, old_end: float, new_dur: float, total_dur: float) -> str:
    """Recalculate all chapter timestamps cleanly when chapter_num duration changes by delta."""
    old_dur = old_end - old_start
    delta = new_dur - old_dur
    lines = [";FFMETADATA1", "title=L'Abeille Voyageuse — Edition Film d'Animation Studio Ghibli V2", "artist=P. SWILLE.V / Anjou Edition", ""]
    for item in chapters_cfg:
        idx = int(item["chapter_index"])
        title = item["title"]
        st = float(item["start_s"])
        en = float(item["end_s"])
        if idx == chapter_num:
            st = old_start
            en = old_start + new_dur
        elif idx > chapter_num:
            st = st + delta
            en = min(total_dur, en + delta)
        st_ms = max(0, int(round(st * 1000.0)))
        en_ms = max(st_ms + 100, int(round(en * 1000.0)))
        lines.extend([
            "[CHAPTER]",
            "TIMEBASE=1/1000",
            f"START={st_ms}",
            f"END={en_ms}",
            f"title={title}",
            "",
        ])
    return "\n".join(lines)


def run_splice_encode(
    original: Path,
    replacement: Path,
    out_path: Path,
    pre_start: float,
    cut_start: float,
    cut_end: float,
    post_end: float | None,
    rep_dur: float,
    fps: int,
    crf: int,
    preset: str,
    audio_bitrate: str,
    audio_rate: int,
    lang: str,
    ffmetadata_text: str | None = None,
) -> list[str]:
    pre_dur = max(0.05, cut_start - pre_start)
    af_pre_out = max(0.0, pre_dur - 0.025)
    af_new_out = max(0.0, rep_dur - 0.025)

    post_v_trim = f"trim=start={cut_end:.6f}" + (f":end={post_end:.6f}" if post_end is not None else "")
    post_a_trim = f"atrim=start={cut_end:.6f}" + (f":end={post_end:.6f}" if post_end is not None else "")

    filter_complex = (
        f"[0:v]trim=start={pre_start:.6f}:end={cut_start:.6f},setpts=PTS-STARTPTS,"
        f"fps={fps},scale=1920:1080:flags=lanczos,setsar=1,format=yuv420p[v_pre];"
        f"[1:v]setpts=PTS-STARTPTS,"
        f"fps={fps},scale=1920:1080:flags=lanczos,setsar=1,format=yuv420p[v_new];"
        f"[0:v]{post_v_trim},setpts=PTS-STARTPTS,"
        f"fps={fps},scale=1920:1080:flags=lanczos,setsar=1,format=yuv420p[v_post];"
        f"[v_pre][v_new][v_post]concat=n=3:v=1:a=0[vout];"
        f"[0:a]atrim=start={pre_start:.6f}:end={cut_start:.6f},asetpts=PTS-STARTPTS,"
        f"aresample={audio_rate}:async=1,aformat=sample_fmts=fltp:channel_layouts=stereo,"
        f"afade=t=out:st={af_pre_out:.4f}:d=0.025[a_pre];"
        f"[1:a]atrim=start=0:end={rep_dur:.6f},asetpts=PTS-STARTPTS,"
        f"aresample={audio_rate}:async=1,aformat=sample_fmts=fltp:channel_layouts=stereo,"
        f"afade=t=in:st=0:d=0.025,afade=t=out:st={af_new_out:.4f}:d=0.025[a_new];"
        f"[0:a]{post_a_trim},asetpts=PTS-STARTPTS,"
        f"aresample={audio_rate}:async=1,aformat=sample_fmts=fltp:channel_layouts=stereo,"
        f"afade=t=in:st=0:d=0.025[a_post];"
        f"[a_pre][a_new][a_post]concat=n=3:v=0:a=1,alimiter=limit=0.88:level=false[aout]"
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = out_path.with_name(out_path.stem + ".tmp" + out_path.suffix)
    meta_file: Path | None = None

    try:
        cmd = ["ffmpeg", "-y", "-v", "warning", "-i", str(original), "-i", str(replacement)]
        if ffmetadata_text:
            tf = tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8", delete=False)
            tf.write(ffmetadata_text)
            tf.close()
            meta_file = Path(tf.name)
            cmd.extend(["-i", str(meta_file), "-map_metadata", "2", "-map_chapters", "2"])

        cmd.extend([
            "-filter_complex", filter_complex,
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
            "-pix_fmt", "yuv420p", "-r", str(fps), "-fps_mode", "cfr",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-c:a", "aac", "-b:a", audio_bitrate, "-ar", str(audio_rate), "-ac", "2",
            "-metadata:s:v:0", f"language={lang}",
            "-metadata:s:a:0", f"language={lang}",
            "-movflags", "+faststart",
            str(tmp_out),
        ])
        print(f"[ENCODE] Running FFmpeg -> {out_path.name} ...", flush=True)
        subprocess.run(cmd, check=True)
        os.replace(tmp_out, out_path)
        return cmd
    finally:
        if meta_file and meta_file.exists():
            meta_file.unlink(missing_ok=True)
        if tmp_out.exists():
            tmp_out.unlink(missing_ok=True)


def main() -> int:
    p = argparse.ArgumentParser(description="Non-destructive frame-accurate chapter replacement in an animated film.")
    p.add_argument("--original", type=Path, required=True, help="Original full film MP4 (never modified)")
    p.add_argument("--replacement", type=Path, required=True, help="Replacement chapter MP4 (never modified)")
    p.add_argument("--chapter", type=int, required=True, help="Chapter index being replaced (e.g. 6)")
    p.add_argument("--start-time", type=float, required=True, help="Exact start timecode (seconds) of old chapter")
    p.add_argument("--end-time", type=float, required=True, help="Exact end timecode (seconds) of old chapter")
    p.add_argument("--output", type=Path, default=None, help="Output path for the full updated film")
    p.add_argument("--validation-out", type=Path, default=None, help="Output path for intermediate splice validation clip")
    p.add_argument("--validation-pad", type=float, default=4.5, help="Seconds of Ch N-1 and Ch N+1 around splice in validation clip")
    p.add_argument("--chapters-json", type=Path, default=None, help="Optional JSON defining chapter titles & start/end times")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--crf", type=int, default=17)
    p.add_argument("--preset", type=str, default="medium")
    p.add_argument("--audio-bitrate", type=str, default="320k")
    p.add_argument("--audio-rate", type=int, default=48000)
    p.add_argument("--lang", type=str, default="fra")
    p.add_argument("--log-json", type=Path, default=None, help="Optional JSON report path")
    args = p.parse_args()

    # Safety guards: NEVER allow overwriting source files!
    orig_res = args.original.resolve()
    rep_res = args.replacement.resolve()
    for target in (args.output, args.validation_out):
        if target is not None:
            tres = target.resolve()
            if tres == orig_res or tres == rep_res:
                raise ValueError(f"Refusing to overwrite protected source file: {tres}")

    if args.start_time < 0 or args.end_time <= args.start_time:
        raise ValueError(f"Invalid cut window: start={args.start_time}, end={args.end_time}")

    orig_info = probe_media(args.original)
    rep_info = probe_media(args.replacement)
    if args.end_time > orig_info["duration_s"] + 0.05:
        raise ValueError(f"end_time ({args.end_time}) exceeds original duration ({orig_info['duration_s']})")

    rep_dur = min(rep_info["v_dur_s"], rep_info["duration_s"])
    old_dur = args.end_time - args.start_time
    delta_s = rep_dur - old_dur
    expected_total = orig_info["duration_s"] + delta_s

    print(
        f"[PLAN] Replacing Chapter {args.chapter:02d} [{args.start_time:.4f}s .. {args.end_time:.4f}s] "
        f"(old={old_dur:.4f}s -> new={rep_dur:.4f}s, delta={delta_s:+.4f}s, expected_total={expected_total:.3f}s)",
        flush=True,
    )

    log_data = {
        "timestamp": dt.datetime.now().isoformat(timespec="seconds"),
        "chapter": args.chapter,
        "original": orig_info,
        "replacement": rep_info,
        "cut_start_s": args.start_time,
        "cut_end_s": args.end_time,
        "old_dur_s": round(old_dur, 4),
        "new_dur_s": round(rep_dur, 4),
        "delta_s": round(delta_s, 4),
        "outputs": {},
    }

    if args.validation_out:
        v_pre = max(0.0, args.start_time - args.validation_pad)
        v_post = min(orig_info["duration_s"], args.end_time + args.validation_pad)
        cmd_val = run_splice_encode(
            original=args.original,
            replacement=args.replacement,
            out_path=args.validation_out,
            pre_start=v_pre,
            cut_start=args.start_time,
            cut_end=args.end_time,
            post_end=v_post,
            rep_dur=rep_dur,
            fps=args.fps,
            crf=args.crf,
            preset=args.preset,
            audio_bitrate=args.audio_bitrate,
            audio_rate=args.audio_rate,
            lang=args.lang,
            ffmetadata_text=None,
        )
        val_probe = probe_media(args.validation_out)
        log_data["outputs"]["validation"] = {"probe": val_probe, "cmd": " ".join(cmd_val)}
        print(f"[OK] Validation clip ready: {args.validation_out} ({val_probe['duration_s']:.2f}s, {val_probe['size_bytes']/1e6:.2f} MB)", flush=True)

    if args.output:
        ffmeta = None
        if args.chapters_json and args.chapters_json.exists():
            ch_cfg = json.loads(args.chapters_json.read_text(encoding="utf-8"))
            ffmeta = build_ffmetadata_chapters(ch_cfg, args.chapter, args.start_time, args.end_time, rep_dur, expected_total)

        cmd_full = run_splice_encode(
            original=args.original,
            replacement=args.replacement,
            out_path=args.output,
            pre_start=0.0,
            cut_start=args.start_time,
            cut_end=args.end_time,
            post_end=None,
            rep_dur=rep_dur,
            fps=args.fps,
            crf=args.crf,
            preset=args.preset,
            audio_bitrate=args.audio_bitrate,
            audio_rate=args.audio_rate,
            lang=args.lang,
            ffmetadata_text=ffmeta,
        )
        out_probe = probe_media(args.output)
        log_data["outputs"]["full_film"] = {"probe": out_probe, "cmd": " ".join(cmd_full)}
        print(
            f"[OK] Full film ready: {args.output} "
            f"({out_probe['duration_s']:.2f}s, {out_probe['size_bytes']/1e6:.2f} MB, "
            f"{out_probe['width']}x{out_probe['height']} @ {out_probe['fps']}, chapters={len(out_probe['chapters'])})",
            flush=True,
        )

    if args.log_json:
        args.log_json.parent.mkdir(parents=True, exist_ok=True)
        args.log_json.write_text(json.dumps(log_data, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[LOG] Execution report saved -> {args.log_json}", flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
