"""
generate_audio_multivoice.py — Multi-character French voice acting & per-character lip-sync envelope generator
for L'Abeille Voyageuse (2D Animé Moderne).

Each speaking character gets its own distinct French neural voice, pacing, pitch, and clean dialogue timing:
  - narratrice : warm storyteller (fr-FR-DeniseNeural / fallback Vivienne)
  - lili       : bright, lively child bee voice (fr-FR-EloiseNeural)
  - tournesol  : deep, wise grandfatherly voice (fr-FR-HenriNeural)
  - fleurs     : gentle, joyful chorus of flowers (fr-FR-VivienneMultilingualNeural + subtle harmony layer)
  - papillon   : light, youthful grateful voice (fr-FR-RemyMultilingualNeural)

Outputs:
  - assets/audio/multivoice/ch_XX_seg_YY_<speaker>.mp3  (individual lines)
  - assets/audio/multivoice/vo_ch_XX.wav                (assembled chapter dialogue track, 48kHz stereo)
  - scripts/timings_multivoice.json                     (exact per-line timestamps + 30fps RMS lip-sync envelopes!)
"""
import asyncio
import json
import math
import subprocess
import wave
from pathlib import Path

import edge_tts
import numpy as np

PROJECT_DIR = Path(r"C:\Users\jerem\vidéo ia\abeille-voyageuse")
AUDIO_DIR = PROJECT_DIR / "assets" / "audio" / "multivoice"
SCRIPTS_DIR = PROJECT_DIR / "scripts"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)
SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)

# Structured dialogue script preserving 100% of the story with each character speaking their own lines
CHAPTERS = [
    {
        "id": "scene_01",
        "title": "L'abeille voyageuse",
        "subtitle_header": "Chapitre 1 — La prairie de Lili",
        "lead_in": 1.4,
        "tail": 1.1,
        "lines": [
            {"speaker": "narratrice", "pause_after": 0.30, "text": "Au milieu d'une immense prairie couverte de fleurs sauvages vivait une petite abeille nommée Lili."},
            {"speaker": "narratrice", "pause_after": 0.28, "text": "Lili n'était pas une abeille comme les autres. Pendant que les ruches bourdonnaient autour des champs de lavande, elle rêvait d'aventure, de grands paysages, et surtout, de magnifiques fleurs rares à découvrir."},
        ],
    },
    {
        "id": "scene_02",
        "title": "Le grand départ",
        "subtitle_header": "Chapitre 2 — À l'aventure !",
        "lead_in": 0.6,
        "tail": 1.0,
        "lines": [
            {"speaker": "narratrice", "pause_after": 0.25, "text": "Un matin de printemps, elle enfila son petit chapeau de voyage, prit une minuscule carte froissée, et annonça joyeusement :"},
            {"speaker": "lili",       "pause_after": 0.35, "text": "Aujourd'hui, je pars explorer le monde des fleurs !"},
            {"speaker": "narratrice", "pause_after": 0.20, "text": "Elle s'envola au-dessus des collines dorées, des rivières brillantes et des jardins parfumés."},
        ],
    },
    {
        "id": "scene_03",
        "title": "La mer de coquelicots",
        "subtitle_header": "Chapitre 3 — Les coquelicots rieurs",
        "lead_in": 0.6,
        "tail": 1.0,
        "lines": [
            {"speaker": "narratrice", "pause_after": 0.25, "text": "Très vite, elle découvrit un champ immense rempli de coquelicots rouges éclatants, qui ondulaient sous le vent comme une mer magique. Bouche bée, Lili s'émerveilla :"},
            {"speaker": "lili",       "pause_after": 0.32, "text": "Oh ! Vous êtes encore plus beaux que dans mes rêves !"},
            {"speaker": "fleurs",     "pause_after": 0.25, "text": "Hihi ! Bienvenue parmi nous, petite abeille !"},
            {"speaker": "narratrice", "pause_after": 0.20, "text": "Les coquelicots riaient doucement pendant qu'elle butinait, laissant derrière elle une pluie dorée de pollen scintillant."},
        ],
    },
    {
        "id": "scene_04",
        "title": "De nouvelles amies",
        "subtitle_header": "Chapitre 4 — Tulipes et marguerites",
        "lead_in": 0.6,
        "tail": 1.0,
        "lines": [
            {"speaker": "narratrice", "pause_after": 0.25, "text": "Plus loin, Lili se fit des amies partout où elle passait : des tulipes multicolores qui racontaient des histoires rigolotes sur une tulipe ballerine qui dansait même sous la pluie,"},
            {"speaker": "narratrice", "pause_after": 0.20, "text": "et des marguerites timides qui adoraient ses doux compliments."},
        ],
    },
    {
        "id": "scene_05",
        "title": "Les secrets du soleil",
        "subtitle_header": "Chapitre 5 — Roses et vieux tournesol",
        "lead_in": 0.6,
        "tail": 1.1,
        "lines": [
            {"speaker": "narratrice", "pause_after": 0.30, "text": "Elle rencontra des roses élégantes qui sentaient la confiture sucrée, et même un vieux tournesol géant qui connaissait tous les secrets du soleil."},
            {"speaker": "tournesol",  "pause_after": 0.22, "text": "Le soleil donne la vie, la chaleur et la lumière..."},
            {"speaker": "narratrice", "pause_after": 0.20, "text": "lui confia-t-il doucement."},
            {"speaker": "tournesol",  "pause_after": 0.25, "text": "Regarde bien chaque matin, petite Lili, et tu comprendras ses petits miracles."},
        ],
    },
    {
        "id": "scene_06",
        "title": "Un cœur en or",
        "subtitle_header": "Chapitre 6 — Le pollen magique",
        "lead_in": 0.6,
        "tail": 1.0,
        "lines": [
            {"speaker": "narratrice", "pause_after": 0.26, "text": "Parfois, Lili aidait les fleurs fatiguées à retrouver leur pollen."},
            {"speaker": "lili",       "pause_after": 0.35, "text": "Ne t'inquiète pas, je vais t'aider ! Un peu de pollen magique, et hop !"},
            {"speaker": "narratrice", "pause_after": 0.24, "text": "Les fleurs redressaient leurs pétales, pleines d'énergie :"},
            {"speaker": "fleurs",     "pause_after": 0.25, "text": "Merci Lili, petite abeille au grand cœur !"},
        ],
    },
    {
        "id": "scene_07",
        "title": "Le papillon perdu",
        "subtitle_header": "Chapitre 7 — Douceur du soir",
        "lead_in": 0.6,
        "tail": 1.0,
        "lines": [
            {"speaker": "narratrice", "pause_after": 0.24, "text": "Parfois aussi, elle guidait des papillons perdus jusque dans leur prairie."},
            {"speaker": "lili",       "pause_after": 0.26, "text": "Suis-moi, on y est presque !"},
            {"speaker": "papillon",   "pause_after": 0.30, "text": "Merci infiniment, Lili !"},
            {"speaker": "narratrice", "pause_after": 0.20, "text": "Et certains soirs, face au coucher du soleil, elle savourait une douce goutte de miel en sentant la brise du soir. Demain, une autre aventure l'attend."},
        ],
    },
    {
        "id": "scene_08",
        "title": "Le secret des coquelicots",
        "subtitle_header": "Chapitre 8 — La beauté du monde",
        "lead_in": 0.6,
        "tail": 1.1,
        "lines": [
            {"speaker": "narratrice", "pause_after": 0.26, "text": "Mais les coquelicots restaient ses fleurs préférées. Ils lui rappelaient que le monde était fragile, coloré et merveilleux."},
            {"speaker": "narratrice", "pause_after": 0.20, "text": "Chaque fois qu'elle revenait parmi eux, elle se souvenait de leur secret : le bonheur est partout quand on prend le temps de l'admirer."},
        ],
    },
    {
        "id": "scene_09",
        "title": "Le voyage continue",
        "subtitle_header": "Chapitre 9 — Au fil des saisons",
        "lead_in": 0.6,
        "tail": 1.0,
        "lines": [
            {"speaker": "narratrice", "pause_after": 0.24, "text": "Un soir d'été, sous les étoiles, Lili murmura :"},
            {"speaker": "lili",       "pause_after": 0.35, "text": "Le monde est immense, et chaque fleur possède une histoire..."},
            {"speaker": "narratrice", "pause_after": 0.20, "text": "Au printemps, en été, en automne et en hiver, elle continua de parcourir le monde avec sa petite carte, son chapeau fleuri, un brin de courage et un cœur curieux."},
        ],
    },
    {
        "id": "scene_10",
        "title": "À bientôt Lili !",
        "subtitle_header": "Fin de L'abeille voyageuse",
        "lead_in": 0.7,
        "tail": 2.2,
        "lines": [
            {"speaker": "narratrice", "pause_after": 0.28, "text": "Et quand le vent souffle doucement dans les champs de coquelicots, on peut parfois entendre le léger bourdonnement de Lili, l'abeille voyageuse."},
            {"speaker": "narratrice", "pause_after": 0.30, "text": "Continue de rêver, continue d'explorer, et garde ton cœur ouvert aux merveilles de la vie."},
            {"speaker": "lili",       "pause_after": 0.20, "text": "À bientôt pour de nouvelles aventures !"},
        ],
    },
]

VOICE_PREFS = {
    "narratrice": {
        "candidates": ["fr-FR-YvetteNeural", "fr-FR-DeniseNeural"],
        "rate": "-4%",
        "pitch": "-2Hz",
        "label": "Narratrice",
    },
    "lili": {
        "candidates": ["fr-CH-ArianeNeural", "fr-FR-EloiseNeural"],
        "rate": "+6%",
        "pitch": "+18Hz",
        "label": "Lili l'Abeille",
    },
    "tournesol": {
        "candidates": ["fr-FR-YvesNeural", "fr-BE-GerardNeural", "fr-FR-HenriNeural"],
        "rate": "-12%",
        "pitch": "-16Hz",
        "label": "Le Vieux Tournesol",
    },
    "fleurs": {
        "candidates": ["fr-BE-CharlineNeural", "fr-CA-SylvieNeural"],
        "rate": "+3%",
        "pitch": "+10Hz",
        "label": "Les Fleurs",
    },
    "papillon": {
        "candidates": ["fr-CH-FabriceNeural", "fr-BE-GerardNeural"],
        "rate": "+5%",
        "pitch": "+14Hz",
        "label": "Le Papillon",
    },
}


def decode_wav_mono(path: Path, sr: int = 48000) -> np.ndarray:
    raw = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
    )
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    return arr


def trim_silence(samples: np.ndarray, sr: int = 48000, thresh: float = 0.008, pad_ms: int = 40) -> np.ndarray:
    idx = np.where(np.abs(samples) > thresh)[0]
    if len(idx) == 0:
        return samples
    pad = int(sr * pad_ms / 1000)
    a = max(0, int(idx[0]) - pad)
    b = min(len(samples), int(idx[-1]) + pad)
    return samples[a:b]


def normalize_rms(samples: np.ndarray, target_rms: float = 0.14) -> np.ndarray:
    rms = float(np.sqrt(np.mean(samples ** 2))) if len(samples) else 0.0
    if rms < 1e-5:
        return samples
    gain = min(3.0, target_rms / rms)
    out = samples * gain
    peak = float(np.max(np.abs(out)))
    if peak > 0.92:
        out = out * (0.92 / peak)
    return out


def make_chorus(samples: np.ndarray, sr: int = 48000) -> np.ndarray:
    """Gentle 2-voice airy flower chorus (subtle 22ms delay + slight brightness) for Les Fleurs."""
    delay = int(sr * 0.022)
    shifted = np.zeros_like(samples)
    if delay < len(samples):
        shifted[delay:] = samples[:-delay] * 0.42
    out = samples * 0.85 + shifted
    return normalize_rms(out, target_rms=0.14)


def compute_lipsync_envelope(samples: np.ndarray, sr: int = 48000, fps: int = 30) -> list[float]:
    """Compute smoothed 30fps mouth-openness values [0..1] from speech audio."""
    hop = sr // fps
    n_frames = max(1, int(math.ceil(len(samples) / hop)))
    vals = []
    for i in range(n_frames):
        seg = samples[i * hop : (i + 1) * hop]
        rms = float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0
        # Map speech RMS (~0.01..0.22) cleanly to [0..1]
        v = max(0.0, min(1.0, (rms - 0.012) / 0.16))
        vals.append(round(v, 3))
    # Light 3-frame smoothing so mouth transitions look hand-drawn natural
    smooth = []
    for i in range(len(vals)):
        lo = max(0, i - 1)
        hi = min(len(vals), i + 2)
        smooth.append(round(sum(vals[lo:hi]) / (hi - lo), 3))
    return smooth


def write_stereo_wav(path: Path, mono: np.ndarray, sr: int = 48000) -> None:
    clipped = np.clip(mono, -0.96, 0.96)
    pcm = (clipped * 32767.0).astype(np.int16)
    stereo = np.column_stack([pcm, pcm]).ravel()
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())


async def resolve_cast() -> dict:
    voices = await edge_tts.list_voices()
    fr_voices = {v["ShortName"] for v in voices if v.get("Locale", "").startswith("fr-")}
    print(f"Found {len(fr_voices)} French Edge-TTS voices.", flush=True)
    cast = {}
    used = set()
    for role, cfg in VOICE_PREFS.items():
        chosen = None
        for cand in cfg["candidates"]:
            if cand in fr_voices and cand not in used:
                chosen = cand
                break
        if not chosen:
            for cand in cfg["candidates"]:
                if cand in fr_voices:
                    chosen = cand
                    break
        if not chosen:
            chosen = sorted(fr_voices)[0]
        used.add(chosen)
        cast[role] = {**cfg, "voice": chosen}
        print(f"  Cast [{role:10s}] -> {chosen} (rate={cfg['rate']}, pitch={cfg['pitch']})", flush=True)
    return cast


async def main() -> None:
    sr = 48000
    cast = await resolve_cast()
    timeline = []
    film_cursor = 0.0

    for ch_idx, ch in enumerate(CHAPTERS, 1):
        ch_samples = [np.zeros(int(ch["lead_in"] * sr), dtype=np.float32)]
        local_cursor = float(ch["lead_in"])
        segments_meta = []

        for seg_idx, line in enumerate(ch["lines"], 1):
            sp = line["speaker"]
            vcfg = cast[sp]
            raw_mp3 = AUDIO_DIR / f"ch_{ch_idx:02d}_seg_{seg_idx:02d}_{sp}.mp3"

            # Slightly softer whisper delivery for Lili under the stars in chapter 9
            rate = "-4%" if (ch_idx == 9 and sp == "lili") else vcfg["rate"]
            pitch = "+4Hz" if (ch_idx == 9 and sp == "lili") else vcfg["pitch"]

            comm = edge_tts.Communicate(line["text"], voice=vcfg["voice"], rate=rate, pitch=pitch)
            await comm.save(str(raw_mp3))

            mono = trim_silence(decode_wav_mono(raw_mp3, sr=sr), sr=sr)
            mono = normalize_rms(mono, target_rms=0.145)
            if sp == "fleurs":
                mono = make_chorus(mono, sr=sr)

            dur = len(mono) / sr
            env = compute_lipsync_envelope(mono, sr=sr, fps=30)

            segments_meta.append({
                "index": seg_idx,
                "speaker": sp,
                "speaker_label": vcfg["label"],
                "voice": vcfg["voice"],
                "text": line["text"],
                "file": f"assets/audio/multivoice/{raw_mp3.name}",
                "start": round(local_cursor, 3),
                "end": round(local_cursor + dur, 3),
                "duration": round(dur, 3),
                "lipsync_30fps": env,
            })

            ch_samples.append(mono)
            local_cursor += dur
            pause = float(line.get("pause_after", 0.25))
            ch_samples.append(np.zeros(int(pause * sr), dtype=np.float32))
            local_cursor += pause

        ch_samples.append(np.zeros(int(ch["tail"] * sr), dtype=np.float32))
        local_cursor += float(ch["tail"])

        full_ch = np.concatenate(ch_samples)
        ch_wav = AUDIO_DIR / f"vo_ch_{ch_idx:02d}.wav"
        write_stereo_wav(ch_wav, full_ch, sr=sr)

        ch_dur = round(len(full_ch) / sr, 3)
        timeline.append({
            "index": ch_idx,
            "id": ch["id"],
            "title": ch["title"],
            "subtitle_header": ch["subtitle_header"],
            "scene_start": round(film_cursor, 3),
            "scene_duration": ch_dur,
            "vo_wav": f"assets/audio/multivoice/{ch_wav.name}",
            "segments": segments_meta,
        })
        film_cursor += ch_dur
        speakers_in_ch = sorted({s["speaker"] for s in segments_meta})
        print(f"Chapter {ch_idx:02d} ({ch['title']}): {ch_dur:.2f}s | voices={speakers_in_ch}", flush=True)

    out_path = SCRIPTS_DIR / "timings_multivoice.json"
    out_path.write_text(
        json.dumps(
            {
                "total_duration": round(film_cursor, 3),
                "cast": {k: {"voice": v["voice"], "label": v["label"], "rate": v["rate"], "pitch": v["pitch"]} for k, v in cast.items()},
                "chapters": timeline,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"\nDONE! Total multi-voice film duration: {film_cursor:.2f}s ({film_cursor/60:.2f} min)", flush=True)
    print(f"Saved: {out_path}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
