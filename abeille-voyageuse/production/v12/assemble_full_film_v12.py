"""
assemble_full_film_v12.py — Assemble the COMPLETE 20-chapter V12 Cinema Film:
  - L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V12_Master_1080p30.mp4  (CRF 15)
  - L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V12_1080p30_Partage.mp4 (CRF 21)

Upgrades over V11:
  - 13 theatrical MiniMax H3 non-turbo (20-step) shots restored with `v11_cel_restore`:
      * sc_05-06 Coquelicots (5 shots: fly, react, land, forage, takeoff)
      * sc_09    Roses Confiture (minimax_v12_roses_scent)
      * sc_10    Vieux Tournesol (minimax_v12_sunflower_listen + minimax_v12_sunflower_talk)
      * sc_12    Pique-Nique vivant (minimax_v12_picnic_alive)
      * sc_13    Fleur Fatiguée (3 shots: approach, listen, awaken — true organic stem revival)
      * sc_16    Coucher de soleil & repos (minimax_v12_sunset_sleep)
  - ZERO internal ghost crossfades across ALL chapters (fixes sc_15 @ 05:50 double-Lili ghost
    plus sc_01, sc_02, sc_09, sc_10, sc_17, sc_18, sc_19!)
  - Living environment pass (`redirect_scenes_v11`) with smooth Hermite cameras, particles & vignette
  - Preserves 100% validated Parisian French voices (`04_narratrice_conte_prairie_qwen3_vd.wav` lineage)
  - Global EBU R128 2-pass mastering (-16.0 LUFS, TP -1.5 dBTP) + 20 MP4 chapters
  - Zero overwrite of V1–V11 masters!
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
V11_DIR = PROD_DIR / "v11"
MASTERS_DIR = PROD_DIR / "masters"
MM12_DIR = HERE / "comfy" / "outputs_minimax_v12"
SCENES_OUT = HERE / "scenes"
DEGHOST_TMP = HERE / "_deghost_tmp"
TMP_DIR = HERE / "_full_film_tmp"
COMP_DIR = HERE / "comparisons"

sys.path.insert(0, str(V11_DIR / "engine"))
sys.path.insert(0, str(HERE / "engine"))
from deghost_v12 import GHOST_RANGES, splice_minimax_into_scene  # noqa: E402
from redirect_scenes_v11 import SceneDirection, get_directions, process_scene_v11  # noqa: E402
from upscale_v11 import upscale_clip_cel_v11  # noqa: E402

POPPY_V12 = MASTERS_DIR / "Pilote_Coquelicots_V12_1080p30.mp4"
FLOWER_V12 = MASTERS_DIR / "Pilote_Fleur_Fatiguee_V12_1080p30.mp4"
SUNFLOWER_V12 = MASTERS_DIR / "Pilote_Vieux_Tournesol_V12_1080p30.mp4"
V11_FULL = MASTERS_DIR / "L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V11_1080p30_Partage.mp4"

OUT_MASTER = MASTERS_DIR / "L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V12_Master_1080p30.mp4"
OUT_PARTAGE = MASTERS_DIR / "L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V12_1080p30_Partage.mp4"

SCENE_MINIMAX_INSERTS: dict[str, list[tuple[float, float, Path]]] = {
    "sc_09": [(13.50, 17.50, MM12_DIR / "minimax_v12_roses_scent.mp4")],
    "sc_10": [
        (1.20, 4.80, MM12_DIR / "minimax_v12_sunflower_listen.mp4"),
        (10.80, 14.80, MM12_DIR / "minimax_v12_sunflower_talk.mp4"),
    ],
    "sc_12": [(4.50, 8.80, MM12_DIR / "minimax_v12_picnic_alive.mp4")],
    "sc_16": [(12.00, 16.50, MM12_DIR / "minimax_v12_sunset_sleep.mp4")],
}


def probe_dur(p: Path) -> float:
    raw = subprocess.check_output([
        "ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", str(p),
    ], text=True, encoding="utf-8")
    return float(json.loads(raw)["format"]["duration"])


def _process_one(cfg: SceneDirection) -> tuple[str, Path, dict]:
    src = V8_SCENES / f"{cfg.scene_id}.mp4"
    dst = SCENES_OUT / f"{cfg.scene_id}_v12.mp4"
    if dst.exists() and dst.stat().st_size > 200_000:
        return cfg.scene_id, dst, {"scene": cfg.scene_id, "cached": True}

    inserts = SCENE_MINIMAX_INSERTS.get(cfg.scene_id, [])
    needs_deghost = cfg.scene_id in GHOST_RANGES or bool(inserts)
    if needs_deghost:
        clean_src = DEGHOST_TMP / f"{cfg.scene_id}_clean.mp4"
        splice_minimax_into_scene(src, clean_src, cfg.scene_id, inserts, upscale_clip_cel_v11, crf=15)
        src_for_redirect = clean_src
    else:
        src_for_redirect = src

    stats = process_scene_v11(src_for_redirect, dst, cfg, crf=15)
    stats["deghosted"] = cfg.scene_id in GHOST_RANGES
    stats["minimax_inserts"] = len([p for _, _, p in inserts if p.exists()])
    return cfg.scene_id, dst, stats


def main() -> None:
    SCENES_OUT.mkdir(parents=True, exist_ok=True)
    DEGHOST_TMP.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    COMP_DIR.mkdir(parents=True, exist_ok=True)

    for p in (POPPY_V12, FLOWER_V12, SUNFLOWER_V12):
        if not p.exists():
            raise FileNotFoundError(f"Run build_pilots_v12.py first! Missing: {p}")

    dirs = get_directions()
    # Process deghost + MiniMax splice sequentially? 4 workers is fine on i7-13700K & 32 GB free RAM!
    print(f"[V12] Upgrading {len(dirs)} scenes (de-ghosting + 5 new MiniMax H3 shots + living world)...", flush=True)
    done_map: dict[str, Path] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(_process_one, d) for d in dirs]
        for fut in concurrent.futures.as_completed(futs):
            sid, dst, stats = fut.result()
            done_map[sid] = dst
            print(f"  [OK] {sid} -> {dst.name} ({stats})", flush=True)

    seq_ids = [
        ("Scene 01 - Ouverture, Prairie & Ruches de Lili", done_map["sc_01"]),
        ("Scene 02 - Préparation & Porte « À l'aventure ! »", done_map["sc_02"]),
        ("Scene 03 - Envol sur les Collines Dorées", done_map["sc_03"]),
        ("Scene 04 - Jardins Parfumés & Ancienne Fontaine", done_map["sc_04"]),
        ("Scenes 05-06 - Les Coquelicots (V12 MiniMax H3 + Cel-Restore)", POPPY_V12),
        ("Scene 07 - Les Tulipes Ballerines Rigolotes", done_map["sc_07"]),
        ("Scene 08 - Les Marguerites Timides", done_map["sc_08"]),
        ("Scene 09 - Les Roses Confiture (V12 MiniMax H3)", done_map["sc_09"]),
        ("Scene 10 - La Sagesse du Vieux Tournesol (V12 MiniMax H3)", done_map["sc_10"]),
        ("Scene 11 - Belles Découvertes : Cascade & Carte", done_map["sc_11"]),
        ("Scene 12 - Nouveaux Amis & Pique-Nique (V12 MiniMax H3)", done_map["sc_12"]),
        ("Scene 13 - La Fleur Rose Fatiguée (V12 7 Plans A-G)", FLOWER_V12),
        ("Scene 14 - Le Réveil des Marguerites", done_map["sc_14"]),
        ("Scene 15 - Le Papillon Violet Perdu (V12 Zero Ghost 05:50)", done_map["sc_15"]),
        ("Scene 16 - Coucher de Soleil & Repos (V12 MiniMax H3)", done_map["sc_16"]),
        ("Scene 17 - Le Secret des Coquelicots", done_map["sc_17"]),
        ("Scene 18 - Nuit Étoilée, Lanterne & 3 Médaillons", done_map["sc_18"]),
        ("Scene 19 - Les Aventures aux Quatre Saisons", done_map["sc_19"]),
        ("Scene 20 - Épilogue & Morale Finale", done_map["sc_20"]),
        ("Scene 21 - Générique Officiel Cinématographique", done_map["credits_final"]),
    ]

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

    concat_txt = TMP_DIR / "concat_v12.txt"
    concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in norm_files), encoding="utf-8")

    meta_lines = [
        ";FFMETADATA1",
        "title=L'Abeille Voyageuse - Édition Cinéma d'Animation 2D V12",
        "artist=Anjou Edition / Studio Local V12",
    ]
    for title, t0, t1 in chapters:
        meta_lines += [
            "[CHAPTER]",
            "TIMEBASE=1/1000",
            f"START={int(round(t0 * 1000))}",
            f"END={int(round(t1 * 1000))}",
            f"title={title}",
        ]
    meta_txt = TMP_DIR / "chapters_v12.ffmeta"
    meta_txt.write_text("\n".join(meta_lines) + "\n", encoding="utf-8")

    raw_concat = TMP_DIR / "full_v12_raw.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-c", "copy", str(raw_concat),
    ], check=True)

    print("[V12] Measuring global loudness (EBU R128 pass 1)...", flush=True)
    p1 = subprocess.run([
        "ffmpeg", "-hide_banner", "-i", str(raw_concat),
        "-af", "loudnorm=I=-16.0:TP=-1.5:LRA=9.0:print_format=json",
        "-f", "null", "-",
    ], capture_output=True, text=True, encoding="utf-8")
    m = json.loads(p1.stderr[p1.stderr.rfind("{"):p1.stderr.rfind("}") + 1])
    ln_filter = (
        f"loudnorm=I=-16.0:TP=-1.5:LRA=9.0:measured_I={m['input_i']}:"
        f"measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
        f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true"
    )

    print("[V12] Writing Master V12 (CRF 15)...", flush=True)
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(raw_concat), "-i", str(meta_txt),
        "-map", "0:v:0", "-map", "0:a:0", "-map_metadata", "1",
        "-c:v", "copy", "-af", ln_filter,
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-metadata:s:a:0", "language=fra", "-movflags", "+faststart", str(OUT_MASTER),
    ], check=True)

    print("[V12] Writing Partage V12 (CRF 21)...", flush=True)
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(OUT_MASTER), "-i", str(meta_txt),
        "-map", "0:v:0", "-map", "0:a:0", "-map_metadata", "1",
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "21", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", "30", "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "copy", "-metadata:s:a:0", "language=fra", "-movflags", "+faststart", str(OUT_PARTAGE),
    ], check=True)

    # Full-film visual sheets & targeted 05:50 de-ghost proof strip!
    for idx_p, ss in enumerate((0, 280), 1):
        out_jpg = HERE / "qa" / f"v12_full_part{idx_p}.jpg"
        out_jpg.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-ss", str(ss), "-t", "280", "-i", str(OUT_PARTAGE),
            "-vf", "fps=1/7,scale=480:270,drawtext=fontfile='C\\:/Windows/Fonts/segoeuib.ttf':text='%{pts\\:hms}':x=8:y=8:fontsize=18:fontcolor=white:box=1:boxcolor=black@0.65,tile=5x8",
            "-frames:v", "1", str(out_jpg),
        ], check=True)

    # Proof strip around 05:50 (349.0 -> 351.2 s) showing ZERO double-Lili ghost!
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-ss", "349.0", "-t", "2.2", "-i", str(OUT_PARTAGE),
        "-vf", "fps=6,scale=480:270,drawtext=fontfile='C\\:/Windows/Fonts/segoeuib.ttf':text='%{pts\\:flt}':x=8:y=8:fontsize=18:fontcolor=lime:box=1:boxcolor=black@0.7,tile=4x4",
        "-frames:v", "1", str(HERE / "qa" / "v12_proof_5m50_no_ghost.jpg"),
    ], check=True)

    if V11_FULL.exists():
        font = "C\\:/Windows/Fonts/segoeuib.ttf"
        fc = (
            f"[0:v]scale=960:1080:force_original_aspect_ratio=decrease,pad=960:1080:(ow-iw)/2:(oh-ih)/2:black,"
            f"drawtext=fontfile='{font}':text='V11 (ghost 05\\:50)':x=20:y=24:fontsize=28:fontcolor=white:box=1:boxcolor=black@0.65[l];"
            f"[1:v]scale=960:1080:force_original_aspect_ratio=decrease,pad=960:1080:(ow-iw)/2:(oh-ih)/2:black,"
            f"drawtext=fontfile='{font}':text='V12 (De-ghost + 13 MiniMax H3)':x=20:y=24:fontsize=26:fontcolor=0xFFE082:box=1:boxcolor=black@0.65[r];"
            f"[l][r]hstack=inputs=2[v]"
        )
        subprocess.run([
            "ffmpeg", "-y", "-v", "error",
            "-ss", "344", "-t", "12", "-i", str(V11_FULL),
            "-ss", "344", "-t", "12", "-i", str(OUT_PARTAGE),
            "-filter_complex", fc, "-map", "[v]", "-map", "1:a:0",
            "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p",
            "-r", "30", "-fps_mode", "cfr", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-shortest", "-movflags", "+faststart",
            str(COMP_DIR / "Comparatif_5m50_V11_vs_V12_NoGhost.mp4"),
        ], check=True)

    print(f"[COMPLETE] V12 Master: {OUT_MASTER.stat().st_size / 1048576:.2f} MB | Partage: {OUT_PARTAGE.stat().st_size / 1048576:.2f} MB", flush=True)


if __name__ == "__main__":
    main()
