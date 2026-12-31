"""
assemble_full_film_v11.py — Build the COMPLETE 20-chapter V11 Cinema Film:
  - L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V11_Master_1080p30.mp4 (CRF 15)
  - L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V11_1080p30_Partage.mp4 (CRF 21)

Integrates:
  - Pilote_Coquelicots_V11_1080p30.mp4 (MiniMax H3 non-turbo + Cel-Restore + POV + Lip-Sync FR)
  - Pilote_Fleur_Fatiguee_V11_1080p30.mp4 (7 continuous shots A->G, MiniMax H3 + Cel-Restore + Organic revival)
  - All 18 remaining chapters upgraded via `redirect_scenes_v11.py` (smooth Hermite camera direction,
    breathing holds, living atmosphere particles, seasonal life, glow & soft vignette)
  - Uniform 1920x1080 @ 30/1 FPS CFR H.264 High L4.1 yuv420p bt709 +faststart
  - Uniform AAC 48 kHz stereo lang=fra audio, EBU R128 2-pass normalized (-16.0 LUFS, TP -1.5 dBTP)
  - 20 navigable MP4 chapter markers
  - Non-destructive: preserves ALL V1–V10 masters completely untouched!
"""
from __future__ import annotations

import concurrent.futures
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROD_DIR = HERE.parent
V8_SCENES = PROD_DIR / "v8" / "scenes"
MASTERS_DIR = PROD_DIR / "masters"
SCENES_OUT = HERE / "scenes"
TMP_DIR = HERE / "_full_film_tmp"
COMP_DIR = HERE / "comparisons"

sys.path.insert(0, str(HERE / "engine"))
from redirect_scenes_v11 import SceneDirection, get_directions, process_scene_v11  # noqa: E402

POPPY_V11 = MASTERS_DIR / "Pilote_Coquelicots_V11_1080p30.mp4"
FLOWER_V11 = MASTERS_DIR / "Pilote_Fleur_Fatiguee_V11_1080p30.mp4"
V10_FULL = MASTERS_DIR / "L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V10_1080p30_Partage.mp4"

OUT_MASTER = MASTERS_DIR / "L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V11_Master_1080p30.mp4"
OUT_PARTAGE = MASTERS_DIR / "L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V11_1080p30_Partage.mp4"


def probe_dur(p: Path) -> float:
    raw = subprocess.check_output([
        "ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", str(p),
    ], text=True, encoding="utf-8")
    return float(json.loads(raw)["format"]["duration"])


def _run_one(cfg: SceneDirection) -> tuple[str, Path, dict]:
    src = V8_SCENES / f"{cfg.scene_id}.mp4"
    dst = SCENES_OUT / f"{cfg.scene_id}_v11.mp4"
    if dst.exists() and dst.stat().st_size > 200_000:
        return cfg.scene_id, dst, {"scene": cfg.scene_id, "cached": True, "size_mb": round(dst.stat().st_size / 1048576, 2)}
    stats = process_scene_v11(src, dst, cfg, crf=15)
    return cfg.scene_id, dst, stats


def main() -> None:
    SCENES_OUT.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    COMP_DIR.mkdir(parents=True, exist_ok=True)

    if not POPPY_V11.exists() or not FLOWER_V11.exists():
        raise FileNotFoundError("V11 pilots must be built before assembling full film V11.")

    dirs = get_directions()
    dir_map = {d.scene_id: d for d in dirs}

    print(f"[V11] Redirecting {len(dirs)} scenes in parallel (4 workers)...", flush=True)
    done_map: dict[str, Path] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(_run_one, d) for d in dirs]
        for fut in concurrent.futures.as_completed(futs):
            sid, dst, stats = fut.result()
            done_map[sid] = dst
            print(f"  [OK] {sid} -> {dst.name} ({stats})", flush=True)

    # Exact narrative sequence (20 chapters)
    seq_ids = [
        ("Scene 01 - Ouverture, Prairie & Ruches de Lili", done_map["sc_01"]),
        ("Scene 02 - Préparation & Porte « À l'aventure ! »", done_map["sc_02"]),
        ("Scene 03 - Envol sur les Collines Dorées", done_map["sc_03"]),
        ("Scene 04 - Jardins Parfumés & Ancienne Fontaine", done_map["sc_04"]),
        ("Scenes 05-06 - Les Coquelicots (V11 MiniMax H3 + Cel-Restore)", POPPY_V11),
        ("Scene 07 - Les Tulipes Ballerines Rigolotes", done_map["sc_07"]),
        ("Scene 08 - Les Marguerites Timides", done_map["sc_08"]),
        ("Scene 09 - Les Roses Confiture", done_map["sc_09"]),
        ("Scene 10 - La Sagesse du Vieux Tournesol", done_map["sc_10"]),
        ("Scene 11 - Belles Découvertes : Cascade & Carte", done_map["sc_11"]),
        ("Scene 12 - Nouveaux Amis & Pique-Nique", done_map["sc_12"]),
        ("Scene 13 - La Fleur Rose Fatiguée (V11 7 Plans Continus A-G)", FLOWER_V11),
        ("Scene 14 - Le Réveil des Marguerites", done_map["sc_14"]),
        ("Scene 15 - Le Papillon Violet Perdu", done_map["sc_15"]),
        ("Scene 16 - Coucher de Soleil & Goutte de Miel", done_map["sc_16"]),
        ("Scene 17 - Le Secret des Coquelicots", done_map["sc_17"]),
        ("Scene 18 - Nuit Étoilée, Lanterne & 3 Médaillons", done_map["sc_18"]),
        ("Scene 19 - Les Aventures aux Quatre Saisons", done_map["sc_19"]),
        ("Scene 20 - Épilogue & Morale Finale", done_map["sc_20"]),
        ("Scene 21 - Générique Officiel Cinématographique", done_map["credits_final"]),
    ]

    # Uniformly ensure stream params before concat copy
    norm_files: list[Path] = []
    chapters: list[tuple[str, float, float]] = []
    cur_t = 0.0
    for idx, (title, src) in enumerate(seq_ids):
        dst = TMP_DIR / f"seg_{idx:02d}.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", str(src),
            "-c:v", "copy",
            "-af", "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo",
            "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
            "-shortest", str(dst),
        ], check=True)
        dur = probe_dur(dst)
        norm_files.append(dst)
        chapters.append((title, cur_t, cur_t + dur))
        cur_t += dur

    concat_txt = TMP_DIR / "concat_v11.txt"
    concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in norm_files), encoding="utf-8")

    meta_lines = [
        ";FFMETADATA1",
        "title=L'Abeille Voyageuse - Édition Cinéma d'Animation 2D V11",
        "artist=Anjou Edition / Studio Local V11",
    ]
    for title, t0, t1 in chapters:
        meta_lines += [
            "[CHAPTER]",
            "TIMEBASE=1/1000",
            f"START={int(round(t0 * 1000))}",
            f"END={int(round(t1 * 1000))}",
            f"title={title}",
        ]
    meta_txt = TMP_DIR / "chapters_v11.ffmeta"
    meta_txt.write_text("\n".join(meta_lines) + "\n", encoding="utf-8")

    raw_concat = TMP_DIR / "full_v11_raw.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-c", "copy", str(raw_concat),
    ], check=True)

    # Global EBU R128 2-pass audio normalization (-16.0 LUFS, TP -1.5 dBTP, LRA 9.0)
    print("[V11] Measuring global loudness (pass 1)...", flush=True)
    p1 = subprocess.run([
        "ffmpeg", "-hide_banner", "-i", str(raw_concat),
        "-af", "loudnorm=I=-16.0:TP=-1.5:LRA=9.0:print_format=json",
        "-f", "null", "-",
    ], capture_output=True, text=True, encoding="utf-8")
    js_start = p1.stderr.rfind("{")
    js_end = p1.stderr.rfind("}") + 1
    m = json.loads(p1.stderr[js_start:js_end])
    ln_filter = (
        f"loudnorm=I=-16.0:TP=-1.5:LRA=9.0:measured_I={m['input_i']}:"
        f"measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
        f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true"
    )

    print("[V11] Writing Master V11 (CRF 15)...", flush=True)
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(raw_concat), "-i", str(meta_txt),
        "-map", "0:v:0", "-map", "0:a:0", "-map_metadata", "1",
        "-c:v", "copy",
        "-af", ln_filter,
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-metadata:s:a:0", "language=fra",
        "-movflags", "+faststart", str(OUT_MASTER),
    ], check=True)

    print("[V11] Writing Partage V11 (CRF 21)...", flush=True)
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(OUT_MASTER), "-i", str(meta_txt),
        "-map", "0:v:0", "-map", "0:a:0", "-map_metadata", "1",
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "21", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", "30", "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "copy",
        "-metadata:s:a:0", "language=fra",
        "-movflags", "+faststart", str(OUT_PARTAGE),
    ], check=True)

    # Generate full-film visual overview sheets for V11 (2 pages, 40 frames each)
    for idx_p, ss in enumerate((0, 280), 1):
        out_jpg = HERE / "qa" / f"v11_full_part{idx_p}.jpg"
        out_jpg.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-ss", str(ss), "-t", "280", "-i", str(OUT_PARTAGE),
            "-vf", "fps=1/7,scale=480:270,drawtext=fontfile='C\\:/Windows/Fonts/segoeuib.ttf':text='%{pts\\:hms}':x=8:y=8:fontsize=18:fontcolor=white:box=1:boxcolor=black@0.65,tile=5x8",
            "-frames:v", "1", str(out_jpg),
        ], check=True)

    # Highlight reel side-by-side V10 vs V11 (Poppy + Tired Flower + Picnic/Epilogue)
    if V10_FULL.exists():
        font = "C\\:/Windows/Fonts/segoeuib.ttf"
        fc = (
            f"[0:v]scale=960:1080:force_original_aspect_ratio=decrease,pad=960:1080:(ow-iw)/2:(oh-ih)/2:black,"
            f"drawtext=fontfile='{font}':text='V10 (Reference)':x=20:y=24:fontsize=28:fontcolor=white:box=1:boxcolor=black@0.65[l];"
            f"[1:v]scale=960:1080:force_original_aspect_ratio=decrease,pad=960:1080:(ow-iw)/2:(oh-ih)/2:black,"
            f"drawtext=fontfile='{font}':text='V11 Cinema (MiniMax H3 + Cel-Restore)':x=20:y=24:fontsize=26:fontcolor=0xFFE082:box=1:boxcolor=black@0.65[r];"
            f"[l][r]hstack=inputs=2[v]"
        )
        subprocess.run([
            "ffmpeg", "-y", "-v", "error",
            "-ss", "102", "-t", "25", "-i", str(V10_FULL),
            "-ss", "102", "-t", "25", "-i", str(OUT_PARTAGE),
            "-filter_complex", fc,
            "-map", "[v]", "-map", "1:a:0",
            "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p",
            "-r", "30", "-fps_mode", "cfr",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-shortest", "-movflags", "+faststart",
            str(COMP_DIR / "Comparatif_Extrait_V10_vs_V11_Coquelicots_1080p30.mp4"),
        ], check=True)

    print(f"[COMPLETE] Master: {OUT_MASTER.stat().st_size / 1048576:.2f} MB | Partage: {OUT_PARTAGE.stat().st_size / 1048576:.2f} MB", flush=True)


if __name__ == "__main__":
    main()
