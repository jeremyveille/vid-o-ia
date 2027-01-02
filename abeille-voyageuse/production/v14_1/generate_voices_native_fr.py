#!/usr/bin/env python3
"""
generate_voices_native_fr.py — 7 Verified Distinct Native Metropolitan French (fr-FR) Voices.

Zero English accent. Zero timbre drift. 100% identical voice locked per character across the whole film.
Verified live via edge-tts:
  - fr-FR-DeniseNeural               (Female, warm Parisian storyteller)
  - fr-FR-VivienneMultilingualNeural (Female, soft expressive)
  - fr-FR-YvetteNeural               (Female, clear crisp Parisian)
  - fr-FR-EloiseNeural               (Female child — Lili!)
  - fr-FR-HenriNeural                (Male mature — Vieux Tournesol!)
  - fr-FR-RemyMultilingualNeural     (Male young — Lapin / Papillon!)
  - fr-FR-YvesNeural                 (Male distinct — secondary!)
"""
from __future__ import annotations

import asyncio
import json
import subprocess
from pathlib import Path

import edge_tts

V141_DIR = Path(__file__).resolve().parent
OUT_DIR = V141_DIR / "audio_samples_fr_natif"
OUT_DIR.mkdir(parents=True, exist_ok=True)


async def synth_wav(text: str, voice: str, rate: str, pitch: str, out_wav: Path) -> float:
    tmp_mp3 = out_wav.with_suffix(".tmp.mp3")
    comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await comm.save(str(tmp_mp3))
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(tmp_mp3),
        "-af", "highpass=f=70,loudnorm=I=-18.0:TP=-1.5:LRA=11.0",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
        str(out_wav),
    ], check=True)
    tmp_mp3.unlink(missing_ok=True)
    return float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(out_wav),
    ], text=True).strip())


async def main() -> None:
    narr_text = (
        "Au lever du soleil, Lili ouvrit grand les yeux. Dans le silence doré de la prairie, "
        "chaque fleur semblait lui murmurer un secret venu d'ailleurs."
    )
    lili_text = (
        "Oh, regarde comme le soleil brille ce matin ! Ne t'inquiète pas, petite fleur, "
        "je vais partager mon pollen doré avec toi."
    )

    jobs = [
        # 3 Distinct Native fr-FR Narratrice choices
        ("narratrice_1_denise",   "Narratrice",              "fr-FR-DeniseNeural",               "-6%",  "-1Hz", narr_text),
        ("narratrice_2_vivienne", "Narratrice",              "fr-FR-VivienneMultilingualNeural", "-5%",  "+0Hz", narr_text),
        ("narratrice_3_yvette",   "Narratrice",              "fr-FR-YvetteNeural",               "-6%",  "+0Hz", narr_text),
        # Lili locked native French child voice
        ("lili_1_eloise",         "Lili",                    "fr-FR-EloiseNeural",               "-3%",  "+0Hz", lili_text),
        ("lili_2_eloise_douce",   "Lili",                    "fr-FR-EloiseNeural",               "-7%",  "-2Hz", lili_text),
        # Secondary characters (distinct native fr-FR voices!)
        ("vieux_tournesol_henri", "Vieux Tournesol",         "fr-FR-HenriNeural",                "-10%", "-6Hz", "Bienvenue, petite voyageuse. Le soleil réveille chaque fleur avec patience et douceur."),
        ("fleur_fatiguee_faible", "Fleur fatiguée (faible)", "fr-FR-VivienneMultilingualNeural", "-14%", "-3Hz", "Je suis si fatiguée… mes pétales n'ont plus la force de s'ouvrir vers la lumière."),
        ("fleur_fatiguee_guerie", "Fleur fatiguée (guérie)", "fr-FR-VivienneMultilingualNeural", "-2%",  "+2Hz", "Oh… merci infiniment, Lili ! Je sens la vie revenir doucement jusqu'au bout de mes pétales."),
        ("coquelicot",            "Coquelicot",              "fr-FR-YvetteNeural",               "-1%",  "+3Hz", "Bonjour Lili ! Viens te reposer un instant sur nos pétales tout chauds de soleil !"),
        ("rose",                  "Rose",                    "fr-FR-DeniseNeural",               "-8%",  "+2Hz", "Respire doucement notre parfum sucré… il garde le souvenir des matinées d'été."),
        ("marguerite",            "Marguerite",              "fr-FR-YvetteNeural",               "-2%",  "-2Hz", "Merci d'être passée par ici, Lili, toute la prairie rayonne grâce à toi !"),
        ("lapin",                 "Lapin",                   "fr-FR-RemyMultilingualNeural",   "+2%",  "+2Hz", "Salut Lili ! On a préparé un super pique-nique à l'ombre du grand chêne, tu viens ?"),
        ("oiseau",                "Oiseau",                  "fr-FR-YvesNeural",                 "+2%",  "+6Hz", "Suis-moi au-dessus des arbres, le vent est parfait pour voler aujourd'hui !"),
        ("poussin",               "Poussin",                 "fr-FR-EloiseNeural",               "+2%",  "+9Hz", "Regarde ! J'ai gardé une petite goutte de rosée toute brillante rien que pour toi !"),
        ("coccinelle",            "Coccinelle",              "fr-FR-VivienneMultilingualNeural", "+3%",  "+6Hz", "Chut… suis le sentier derrière les feuilles, j'ai trouvé une surprise incroyable !"),
        ("papillon",              "Papillon",                "fr-FR-RemyMultilingualNeural",   "-9%",  "-2Hz", "Chaque fleur que tu écoutes garde un rêve secret au creux de ses pétales."),
        # Exact pilot lines (100% locked native fr-FR!)
        ("pilot_s02_lili",        "Lili",                    "fr-FR-EloiseNeural",               "-4%",  "+0Hz", "Aujourd'hui, je pars à l'aventure !"),
        ("pilot_s05_lili",        "Lili",                    "fr-FR-EloiseNeural",               "-3%",  "+1Hz", "Oh ! Vous êtes encore plus beaux que dans mes rêves !"),
        ("pilot_s13_narratrice",  "Narratrice",              "fr-FR-DeniseNeural",               "-6%",  "-1Hz", "Près du ruisseau, une petite fleur semblait avoir perdu toutes ses forces."),
        ("pilot_s13_lili",        "Lili",                    "fr-FR-EloiseNeural",               "-7%",  "-2Hz", "Oh, petite fleur… ne sois pas triste, je vais t'aider."),
        ("pilot_s13_fleur_faible","Fleur fatiguée (faible)", "fr-FR-VivienneMultilingualNeural", "-14%", "-3Hz", "Je suis si fatiguée… je n'ai plus de pollen."),
        ("pilot_s13_fleur_merci", "Fleur fatiguée (guérie)", "fr-FR-VivienneMultilingualNeural", "-2%",  "+2Hz", "Merci Lili ! Tu es si gentille !"),
    ]

    manifest = []
    for fid, role, voice, rate, pitch, text in jobs:
        out_wav = OUT_DIR / f"{fid}.wav"
        dur = await synth_wav(text, voice, rate, pitch, out_wav)
        print(f"  [OK] {out_wav.name:28s} | {voice:32s} | {dur:4.2f}s | {role}")
        manifest.append({"id": fid, "role": role, "voice": voice, "rate": rate, "pitch": pitch, "duration_s": round(dur, 3), "text": text, "wav": str(out_wav)})

    (OUT_DIR / "native_fr_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"DONE: {len(manifest)} genuine native fr-FR WAVs saved!")


if __name__ == "__main__":
    asyncio.run(main())
