#!/usr/bin/env python3
"""
build_full_plan_v141.py — Build Complete 23-Scene V14.1 Storyboard & MiniMax H3 Production Plan.

Derives 100% faithfully from the official 23-scene story (STORYBOARD_V13_23_SCENES.json)
without dropping any validated narrative event, while upgrading every single shot to the
V14/V14.1 unified painted keyframe + MiniMax H3 FL2VA pipeline (ZERO SVG puppets).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

V141_DIR = Path(__file__).resolve().parent
V13_SB_PATH = V141_DIR.parent / "v13" / "STORYBOARD_V13_23_SCENES.json"
OUT_JSON = V141_DIR / "PLANNING_PRODUCTION_V14_1.json"
OUT_MD = V141_DIR / "STORYBOARD_COMPLET_V14_1.md"

H3_SECONDS_PER_CLIP = 2.333
H3_MINUTES_PER_CLIP = 12.7
KF_MINUTES_PER_FRAME = 3.5

# Map scenes already piloted in V14 / V14.1
PILOT_COVERAGE = {
    "S02": {"status": "pilot_v14_1_corrected", "shots_done": ["P01_dawn_wake_v141", "P02_dawn_departure"]},
    "S05": {"status": "pilot_v14_done", "shots_done": ["P03_poppy_flight"]},
    "S06": {"status": "pilot_v14_1_corrected", "shots_done": ["P04_poppy_landing_v141"]},
    "S13": {"status": "pilot_emotional_v14_1", "shots_done": ["P05_tired_empathy", "TF03", "TF04", "TF06_mid", "P06_organic_healing", "TF09", "TF10"]},
}

# Estimated theatrical H3 segment count per scene (allowing longer scenes to breathe with multiple 2.33s cuts + reaction beats)
def recommend_h3_clips(scene: dict) -> list[dict]:
    sid = scene["scene_id"]
    orig_shots = scene.get("shots", [])
    plans = []
    for sh in orig_shots:
        dur = float(sh.get("duration_s", 6.0))
        # Target dynamic cinematic rhythm: ~1 H3 animated segment per 2.8–4.0s of active screen time
        # (mixing full H3 motion with gentle natural holds where dialogue breathes)
        n_segs = max(1, min(4, int(round(dur / 4.0))))
        blob = (
            sh.get("shot_id", "") + " " +
            json.dumps(sh.get("description", ""), ensure_ascii=False) + " " +
            json.dumps(sh.get("framing", ""), ensure_ascii=False)
        ).lower()
        mode = "fl2va" if any(k in blob for k in ("atterr", "réveil", "reveil", "éveil", "guéris", "gueris", "redress", "endorm", "posé", "décoll", "transform", "ouvre", "s'étir")) else "i2v"
        plans.append({
            "shot_id": sh["shot_id"],
            "framing": sh.get("framing", ""),
            "camera_move": sh.get("camera_move", ""),
            "description": sh.get("description", "") or sh.get("title", ""),
            "target_duration_s": round(dur, 2),
            "h3_mode": mode,
            "h3_segments_56f": n_segs,
            "keyframes_needed": n_segs * (2 if mode == "fl2va" else 1),
            "seed_base": 140000 + int(sid[1:]) * 100,
        })
    return plans


def main() -> None:
    sb = json.loads(V13_SB_PATH.read_text(encoding="utf-8"))
    scenes_out = []
    total_dur_s = 0.0
    total_h3_clips = 0
    total_kfs = 0

    for sc in sb["scenes"]:
        sid = sc["scene_id"]
        shots_plan = recommend_h3_clips(sc)
        sc_clips = sum(p["h3_segments_56f"] for p in shots_plan)
        sc_kfs = sum(p["keyframes_needed"] for p in shots_plan)
        sc_dur = sum(p["target_duration_s"] for p in shots_plan)
        total_dur_s += sc_dur
        total_h3_clips += sc_clips
        total_kfs += sc_kfs

        # Extract characters & dialogues cleanly
        dialogues = sc.get("dialogues", []) or sc.get("9_dialogues", [])
        chars = sorted({d.get("speaker", "") for d in dialogues if isinstance(d, dict) and d.get("speaker")})
        pilot_info = PILOT_COVERAGE.get(sid, {"status": "planned", "shots_done": []})

        scenes_out.append({
            "scene_id": sid,
            "title": sc.get("title", sid),
            "objectif_narratif": sc.get("1_objectif_narratif", ""),
            "intention_emotionnelle": sc.get("2_intention_emotionnelle", ""),
            "pilot_status": pilot_info["status"],
            "pilot_shots_done": pilot_info["shots_done"],
            "estimated_duration_s": round(sc_dur, 1),
            "speakers": chars,
            "dialogue_count": len(dialogues),
            "ambience": sc.get("10_ambiances_sonores", ""),
            "transition": sc.get("11_raccords", ""),
            "h3_clips_56f": sc_clips,
            "keyframes_needed": sc_kfs,
            "gpu_est_hours": round((sc_clips * H3_MINUTES_PER_CLIP + sc_kfs * KF_MINUTES_PER_FRAME) / 60.0, 2),
            "validation_criteria": [
                "Unified hand-painted gouache/watercolor + sepia-ink style (zero SVG puppets)",
                "Canonical Lili identity preserved (no human hair/ears, consistent hat flower & backpack)",
                "Physical contact shadows & environmental bounce light",
                "Zero mid-turn accessory doubling or crossfade ghosts",
                "Audited Metropolitan Parisian French voice & natural lip-sync reaction",
            ],
            "shots": shots_plan,
        })

    plan = {
        "schema_version": "14.1",
        "project": "L'Abeille Voyageuse — Film Complet V14.1",
        "hardware_baseline": {
            "gpu": "AMD Radeon RX 6700 XT (12 Go VRAM)",
            "keyframe_engine": "Qwen-Image 2.1 Turbo (8 steps, GPU CLIP, ~3.5 min/image)",
            "video_engine": "MiniMax H3 FL2VA (672x384, 56f @ 24fps = 2.33s, 20 steps, ~12.7 min/clip)",
            "tts_engine": "Qwen3-TTS 1.7B VoiceDesign (GPU ROCm, accent parisien natif, 48 kHz)",
            "final_format": "1920x1080 16:9 30fps CFR H.264 yuv420p bt709 + AAC 48kHz stereo -16 LUFS / -1 dBTP",
        },
        "summary": {
            "total_scenes": len(scenes_out),
            "total_shots": sum(len(s["shots"]) for s in scenes_out),
            "total_dialogues": sum(s["dialogue_count"] for s in scenes_out),
            "estimated_film_duration_s": round(total_dur_s, 1),
            "total_h3_clips_56f": total_h3_clips,
            "total_keyframes": total_kfs,
            "estimated_gpu_hours_full_h3": round(sum(s["gpu_est_hours"] for s in scenes_out), 1),
            "recommended_batches": [
                {"batch": "Lot A — Pilotes validés (Acte I)", "scenes": ["S01", "S02", "S03", "S04", "S05", "S06"]},
                {"batch": "Lot B — Jardin des rencontres (Acte II)", "scenes": ["S07", "S08", "S09", "S10", "S11", "S12"]},
                {"batch": "Lot C — Cœur émotionnel & guérison (Acte II-III)", "scenes": ["S13", "S14", "S15", "S16"]},
                {"batch": "Lot D — Crépuscule, saisons & retour (Acte III)", "scenes": ["S17", "S18", "S19", "S20", "S21", "S22", "S23"]},
            ],
        },
        "scenes": scenes_out,
    }
    OUT_JSON.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")

    # Generate human-readable Markdown storyboard & schedule
    lines = [
        "# STORYBOARD COMPLET & PLANNING DE PRODUCTION — *L'Abeille Voyageuse* V14.1",
        "",
        "> **Garde-fou production :** Le lancement des 23 scènes complètes attend la validation humaine du pilote V14.1 corrigé, du pilote émotionnel *La Fleur Fatiguée* et des voix françaises parisiennes.",
        "",
        "## Synthèse chiffrée (basée sur mesures réelles RX 6700 XT)",
        "",
        f"- **Scènes officielles préservées :** `{plan['summary']['total_scenes']}` (`S01`–`S23`, `0` événement supprimé)",
        f"- **Plans découpés :** `{plan['summary']['total_shots']}` | **Répliques :** `{plan['summary']['total_dialogues']}`",
        f"- **Durée estimée :** `{plan['summary']['estimated_film_duration_s']:.1f} s` (`~{plan['summary']['estimated_film_duration_s']/60:.1f} min`)",
        f"- **Segments `MiniMax H3` (`56f @ 24fps`, `~12,7 min/clip`) :** `{total_h3_clips}` | **Keyframes `Qwen 2.1` (`~3,5 min/img`) :** `{total_kfs}`",
        f"- **Budget GPU total estimé :** **`~{plan['summary']['estimated_gpu_hours_full_h3']:.1f} h`** en calcul local 100 % gratuit (réparti en 4 lots reprenables par checkpoints).",
        "",
        "## Découpage par scène (23 scènes)",
        "",
        "| Scène | Titre | Durée est. | Plans | Voix | H3 (`56f`) | Keyframes | GPU est. | Statut |",
        "|---|---|---:|---:|---|---:|---:|---:|---|",
    ]
    for s in scenes_out:
        sp = ", ".join(s["speakers"]) if s["speakers"] else "*(silencieux)*"
        lines.append(
            f"| `{s['scene_id']}` | **{s['title']}** | {s['estimated_duration_s']:.0f}s | {len(s['shots'])} | {sp} | {s['h3_clips_56f']} | {s['keyframes_needed']} | {s['gpu_est_hours']:.1f}h | `{s['pilot_status']}` |"
        )
    lines += [
        "",
        "## Critères de validation obligatoires par plan",
        "",
        "1. Style gouache/aquarelle + encre sépia 100 % unifié (zéro SVG procédural).",
        "2. Identité canonique Lili intacte (zéro cheveu/oreille humaine, fleur du chapeau & sac à dos stables).",
        "3. Ombres de contact physiques & lumière ambiante partagée.",
        "4. Zéro dédoublement d'accessoire en demi-tour, zéro fondu fantôme.",
        "5. Voix française métropolitaine parisienne écoutée & approuvée + synchronisation labiale / jeu corporel.",
    ]
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"WROTE {OUT_JSON} & {OUT_MD} | {total_h3_clips} clips / {total_kfs} kfs / ~{plan['summary']['estimated_gpu_hours_full_h3']:.1f}h GPU")


if __name__ == "__main__":
    main()
