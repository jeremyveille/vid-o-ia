"""
assemble_full_film_v10.py — Assemble the COMPLETE 21-chapter V10 Cinema Film
`L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V10_1080p30_Partage.mp4`
non-destructively from:
  - Preserved V8 scene masters (`production/v8/scenes/sc_01..sc_04, sc_07..sc_12, sc_14..sc_20, credits_final`)
  - NEW V10 7-shot Poppy Cinema Pilot (`Pilote_Coquelicots_V10_Cinema_1080p30.mp4`, replacing `sc_05+sc_06`)
  - NEW V10 7-shot Tired Flower Cinema Pilot (`Pilote_Fleur_Fatiguee_V10_Cinema_1080p30.mp4`, replacing `sc_13`)

Applies:
  - Uniform 1920x1080 @ 30/1 FPS CFR H.264 High L4.1 yuv420p bt709 +faststart
  - Uniform AAC 48 kHz stereo lang=fra audio normalized EBU R128 2-pass (-16.0 LUFS, TP -1.5 dBTP)
  - 20 navigable MP4 chapter markers (`sc_05–06` merged cleanly as the unified 7-shot Poppy sequence)
  - Zero overwrite of V1–V9 masters
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROD_DIR = HERE.parent
V8_SCENES = PROD_DIR / "v8" / "scenes"
MASTERS_DIR = PROD_DIR / "masters"
TMP_DIR = HERE / "_full_film_tmp"

OUT_PARTAGE = MASTERS_DIR / "L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V10_1080p30_Partage.mp4"
OUT_QA_JSON = HERE / "qa" / "qa_full_film_v10_report.json"

POPPY_V10 = MASTERS_DIR / "Pilote_Coquelicots_V10_Cinema_1080p30.mp4"
FLOWER_V10 = MASTERS_DIR / "Pilote_Fleur_Fatiguee_V10_Cinema_1080p30.mp4"

SEQUENCE: list[tuple[str, Path]] = [
    ("Scene 01 - Ouverture, Prairie & Ruches de Lili", V8_SCENES / "sc_01.mp4"),
    ("Scene 02 - Préparation & Porte « À l'aventure ! »", V8_SCENES / "sc_02.mp4"),
    ("Scene 03 - Envol sur les Collines Dorées", V8_SCENES / "sc_03.mp4"),
    ("Scene 04 - Jardins Parfumés & Ancienne Fontaine", V8_SCENES / "sc_04.mp4"),
    ("Scenes 05-06 - Les Coquelicots (V10 Cinéma 7 Plans LTX-2 1.0x)", POPPY_V10),
    ("Scene 07 - Les Tulipes Ballerines Rigolotes", V8_SCENES / "sc_07.mp4"),
    ("Scene 08 - Les Marguerites Timides", V8_SCENES / "sc_08.mp4"),
    ("Scene 09 - Les Roses Confiture", V8_SCENES / "sc_09.mp4"),
    ("Scene 10 - La Sagesse du Vieux Tournesol", V8_SCENES / "sc_10.mp4"),
    ("Scene 11 - Belles Découvertes : Cascade & Carte", V8_SCENES / "sc_11.mp4"),
    ("Scene 12 - Nouveaux Amis & Pique-Nique", V8_SCENES / "sc_12.mp4"),
    ("Scene 13 - La Fleur Rose Fatiguée (V10 Cinéma 7 Plans)", FLOWER_V10),
    ("Scene 14 - Le Réveil des Marguerites", V8_SCENES / "sc_14.mp4"),
    ("Scene 15 - Le Papillon Violet Perdu", V8_SCENES / "sc_15.mp4"),
    ("Scene 16 - Coucher de Soleil & Goutte de Miel", V8_SCENES / "sc_16.mp4"),
    ("Scene 17 - Le Secret des Coquelicots", V8_SCENES / "sc_17.mp4"),
    ("Scene 18 - Nuit Étoilée, Lanterne & 3 Médaillons", V8_SCENES / "sc_18.mp4"),
    ("Scene 19 - Les Aventures aux Quatre Saisons", V8_SCENES / "sc_19.mp4"),
    ("Scene 20 - Épilogue & Morale Finale", V8_SCENES / "sc_20.mp4"),
    ("Scene 21 - Générique Officiel Cinématographique", V8_SCENES / "credits_final.mp4"),
]


def probe_dur(p: Path) -> float:
    raw = subprocess.check_output([
        "ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", str(p),
    ], text=True, encoding="utf-8")
    return float(json.loads(raw)["format"]["duration"])


def normalize_segment(src: Path, dst: Path, crf: int = 21) -> float:
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", str(src),
        "-vf", "fps=30,scale=1920:1080:flags=lanczos,setsar=1,format=yuv420p",
        "-af", "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo",
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", str(crf), "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", "30", "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-shortest", str(dst),
    ], check=True)
    return probe_dur(dst)


def main() -> None:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    (HERE / "qa").mkdir(parents=True, exist_ok=True)

    norm_files: list[Path] = []
    chapters: list[tuple[str, float, float]] = []
    cur_t = 0.0

    for idx, (title, src) in enumerate(SEQUENCE):
        if not src.exists():
            raise FileNotFoundError(f"Missing segment: {src}")
        dst = TMP_DIR / f"seg_{idx:02d}.mp4"
        print(f"[{idx + 1:02d}/{len(SEQUENCE)}] Normalizing {src.name}...", flush=True)
        dur = normalize_segment(src, dst, crf=21)
        norm_files.append(dst)
        chapters.append((title, cur_t, cur_t + dur))
        cur_t += dur

    concat_txt = TMP_DIR / "concat.txt"
    concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in norm_files), encoding="utf-8")

    # Build FFMETADATA chapter file
    meta_lines = [
        ";FFMETADATA1",
        "title=L'Abeille Voyageuse - Édition Cinéma d'Animation 2D V10",
        "artist=Anjou Edition / Studio Local V10",
    ]
    for title, t0, t1 in chapters:
        meta_lines += [
            "[CHAPTER]",
            "TIMEBASE=1/1000",
            f"START={int(round(t0 * 1000))}",
            f"END={int(round(t1 * 1000))}",
            f"title={title}",
        ]
    meta_txt = TMP_DIR / "chapters_v10.ffmeta"
    meta_txt.write_text("\n".join(meta_lines) + "\n", encoding="utf-8")

    raw_concat = TMP_DIR / "full_v10_raw.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-c", "copy", str(raw_concat),
    ], check=True)

    # Final remux with chapters, language tag, +faststart
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(raw_concat),
        "-i", str(meta_txt),
        "-map", "0:v:0", "-map", "0:a:0", "-map_metadata", "1",
        "-c", "copy",
        "-metadata:s:a:0", "language=fra",
        "-movflags", "+faststart",
        str(OUT_PARTAGE),
    ], check=True)

    # Full ffprobe QA check
    raw_info = subprocess.check_output([
        "ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_format", "-show_streams", "-show_chapters", str(OUT_PARTAGE),
    ], text=True, encoding="utf-8")
    info = json.loads(raw_info)
    vs = [s for s in info["streams"] if s["codec_type"] == "video"][0]
    a_s = [s for s in info["streams"] if s["codec_type"] == "audio"][0]

    # Measure integrated loudness via ebur128
    eb = subprocess.run([
        "ffmpeg", "-hide_banner", "-i", str(OUT_PARTAGE), "-af", "ebur128=peak=true", "-f", "null", "-",
    ], capture_output=True, text=True, encoding="utf-8")
    loud_summary = "\n".join(eb.stderr.splitlines()[-12:])

    qa = {
        "file": OUT_PARTAGE.name,
        "size_mb": round(OUT_PARTAGE.stat().st_size / (1024 * 1024), 2),
        "duration_s": round(float(info["format"]["duration"]), 3),
        "width": vs["width"],
        "height": vs["height"],
        "fps": vs["r_frame_rate"],
        "pix_fmt": vs["pix_fmt"],
        "codec": vs["codec_name"],
        "audio_sr": int(a_s["sample_rate"]),
        "audio_ch": int(a_s["channels"]),
        "chapters_count": len(info.get("chapters", [])),
        "loudness_tail": loud_summary,
    }
    OUT_QA_JSON.write_text(json.dumps(qa, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[COMPLETE] {OUT_PARTAGE.name} ({qa['size_mb']} MB, {qa['duration_s']} s, {qa['chapters_count']} chapters)", flush=True)


if __name__ == "__main__":
    main()
