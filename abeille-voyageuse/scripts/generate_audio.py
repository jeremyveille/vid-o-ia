import asyncio
import json
import math
import os
import struct
import subprocess
import urllib.request
import wave
from pathlib import Path

import edge_tts

PROJECT_DIR = Path(r"C:\Users\jerem\vidéo ia\abeille-voyageuse")
AUDIO_DIR = PROJECT_DIR / "assets" / "audio"
SCRIPTS_DIR = PROJECT_DIR / "scripts"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)
SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)

SCENES = [
    {
        "id": "scene_01",
        "title": "L'abeille voyageuse",
        "subtitle_header": "Chapitre 1 — La prairie de Lili",
        "narration": (
            "Au milieu d'une immense prairie couverte de fleurs sauvages vivait une petite abeille nommée Lili. "
            "Lili n'était pas une abeille comme les autres. Pendant que les ruches bourdonnaient autour des champs de lavande, "
            "elle rêvait d'aventure, de grands paysages, et surtout, de magnifiques fleurs rares à découvrir."
        ),
        "captions": [
            "Au milieu d'une immense prairie couverte de fleurs sauvages vivait une petite abeille nommée Lili.",
            "Lili n'était pas une abeille comme les autres.",
            "Pendant que les ruches bourdonnaient autour des champs de lavande,",
            "elle rêvait d'aventure, de grands paysages, et de magnifiques fleurs rares à découvrir."
        ],
        "lead_in": 1.6,
        "tail": 1.2,
    },
    {
        "id": "scene_02",
        "title": "Le grand départ",
        "subtitle_header": "Chapitre 2 — À l'aventure !",
        "narration": (
            "Un matin de printemps, elle enfila son petit chapeau de voyage, prit une minuscule carte froissée, "
            "et annonça joyeusement : Aujourd'hui, je pars explorer le monde des fleurs ! "
            "Elle s'envola au-dessus des collines dorées, des rivières brillantes et des jardins parfumés."
        ),
        "captions": [
            "Un matin de printemps, elle enfila son petit chapeau de voyage et prit sa carte froissée.",
            "« Aujourd'hui, je pars explorer le monde des fleurs ! »",
            "Elle s'envola au-dessus des collines dorées, des rivières brillantes et des jardins parfumés."
        ],
        "lead_in": 0.6,
        "tail": 1.1,
    },
    {
        "id": "scene_03",
        "title": "La mer de coquelicots",
        "subtitle_header": "Chapitre 3 — Les coquelicots rieurs",
        "narration": (
            "Très vite, elle découvrit un champ immense rempli de coquelicots rouges éclatants, qui ondulaient sous le vent comme une mer magique. "
            "Bouche bée, Lili s'émerveilla : Oh, vous êtes encore plus beaux que dans mes rêves ! "
            "Les coquelicots riaient doucement pendant qu'elle butinait, laissant derrière elle une pluie dorée de pollen scintillant."
        ),
        "captions": [
            "Elle découvrit un champ immense de coquelicots rouges ondulant comme une mer magique.",
            "« Oh… vous êtes encore plus beaux que dans mes rêves ! »",
            "Lili butina délicatement chaque fleur, laissant une pluie dorée de pollen scintillant."
        ],
        "lead_in": 0.6,
        "tail": 1.1,
    },
    {
        "id": "scene_04",
        "title": "De nouvelles amies",
        "subtitle_header": "Chapitre 4 — Tulipes et marguerites",
        "narration": (
            "Plus loin, Lili se fit des amies partout où elle passait : "
            "des tulipes multicolores qui racontaient des histoires rigolotes sur une tulipe ballerine qui dansait même sous la pluie, "
            "et des marguerites timides qui adoraient ses doux compliments."
        ),
        "captions": [
            "Plus loin, Lili se fit des amies partout où elle passait :",
            "des tulipes multicolores qui racontaient des histoires drôlissimes,",
            "et des marguerites timides qui aimaient les compliments."
        ],
        "lead_in": 0.6,
        "tail": 1.0,
    },
    {
        "id": "scene_05",
        "title": "Les secrets du soleil",
        "subtitle_header": "Chapitre 5 — Roses et vieux tournesol",
        "narration": (
            "Elle rencontra des roses élégantes qui sentaient la confiture sucrée, "
            "et même un vieux tournesol géant qui connaissait tous les secrets du soleil. "
            "Le soleil donne la vie, la chaleur et la lumière, lui confia-t-il : regarde bien chaque matin, et tu comprendras ses petits miracles."
        ),
        "captions": [
            "Elle rencontra des roses élégantes qui sentaient la confiture sucrée,",
            "et un vieux tournesol géant qui connaissait tous les secrets du soleil.",
            "« Regarde bien chaque matin, et tu comprendras ses petits miracles. »"
        ],
        "lead_in": 0.6,
        "tail": 1.1,
    },
    {
        "id": "scene_06",
        "title": "Un cœur en or",
        "subtitle_header": "Chapitre 6 — Le pollen magique",
        "narration": (
            "Parfois, Lili aidait les fleurs fatiguées à retrouver leur pollen. "
            "Ne t'inquiète pas, je vais t'aider ! Un peu de pollen magique, et hop ! "
            "Les fleurs redressaient leurs pétales, pleines d'énergie : Merci Lili, petite abeille au grand cœur !"
        ),
        "captions": [
            "Parfois, Lili aidait les fleurs fatiguées à retrouver leur pollen.",
            "« Ne t'inquiète pas ! Un peu de pollen magique, et hop ! »",
            "« Merci Lili, petite abeille au grand cœur ! »"
        ],
        "lead_in": 0.6,
        "tail": 1.0,
    },
    {
        "id": "scene_07",
        "title": "Le papillon perdu",
        "subtitle_header": "Chapitre 7 — Douceur du soir",
        "narration": (
            "Parfois aussi, elle guidait des papillons perdus jusque dans leur prairie. Suis-moi, on y est presque ! "
            "Et certains soirs, face au coucher du soleil, elle savourait une douce goutte de miel en sentant la brise du soir. "
            "Demain, une autre aventure l'attend."
        ),
        "captions": [
            "Parfois, elle guidait des papillons perdus : « Suis-moi, on y est presque ! »",
            "Certains soirs, face au coucher du soleil, elle savourait une douce goutte de miel.",
            "Demain, une autre aventure l'attend."
        ],
        "lead_in": 0.6,
        "tail": 1.1,
    },
    {
        "id": "scene_08",
        "title": "Le secret des coquelicots",
        "subtitle_header": "Chapitre 8 — La beauté du monde",
        "narration": (
            "Mais les coquelicots restaient ses fleurs préférées. Ils lui rappelaient que le monde était fragile, coloré et merveilleux. "
            "Chaque fois qu'elle revenait parmi eux, elle se souvenait de leur secret : "
            "le bonheur est partout quand on prend le temps de l'admirer."
        ),
        "captions": [
            "Mais les coquelicots restaient ses fleurs préférées.",
            "Ils lui rappelaient que le monde était fragile, coloré et merveilleux.",
            "Leur secret : le bonheur est partout quand on prend le temps de l'admirer."
        ],
        "lead_in": 0.6,
        "tail": 1.2,
    },
    {
        "id": "scene_09",
        "title": "Le voyage continue",
        "subtitle_header": "Chapitre 9 — Au fil des saisons",
        "narration": (
            "Un soir d'été, sous les étoiles, Lili murmura : Le monde est immense, et chaque fleur possède une histoire. "
            "Au printemps, en été, en automne et en hiver, elle continua de parcourir le monde avec sa petite carte, "
            "son chapeau fleuri, un brin de courage et un cœur curieux."
        ),
        "captions": [
            "Un soir d'été, sous les étoiles, Lili murmura : « Chaque fleur possède une histoire. »",
            "Au printemps, en été, en automne et en hiver, elle parcourut le monde,",
            "avec sa petite carte, son chapeau fleuri, un brin de courage et un cœur curieux."
        ],
        "lead_in": 0.6,
        "tail": 1.1,
    },
    {
        "id": "scene_10",
        "title": "À bientôt Lili !",
        "subtitle_header": "Fin de L'abeille voyageuse",
        "narration": (
            "Et quand le vent souffle doucement dans les champs de coquelicots, on peut parfois entendre le léger bourdonnement de Lili, l'abeille voyageuse. "
            "Continue de rêver, continue d'explorer, et garde ton cœur ouvert aux merveilles de la vie. "
            "À bientôt pour de nouvelles aventures !"
        ),
        "captions": [
            "Quand le vent souffle dans les coquelicots, on entend le doux bourdonnement de Lili…",
            "Continue de rêver, continue d'explorer, et garde ton cœur ouvert aux merveilles de la vie.",
            "À bientôt pour de nouvelles aventures !"
        ],
        "lead_in": 0.7,
        "tail": 2.4,
    },
]


def ffprobe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    ).strip()
    return float(out)


async def pick_voice() -> str:
    voices = await edge_tts.list_voices()
    names = {v["ShortName"] for v in voices if v.get("Locale") == "fr-FR"}
    print("Available fr-FR voices:", sorted(names))
    for preferred in [
        "fr-FR-EloiseNeural",
        "fr-FR-DeniseNeural",
        "fr-FR-VivienneMultilingualNeural",
        "fr-FR-YvetteNeural",
        "fr-FR-BrigitteNeural",
    ]:
        if preferred in names:
            return preferred
    return sorted(names)[0]


async def generate_voices():
    voice = await pick_voice()
    print(f"Selected French storyteller voice: {voice}")
    timeline = []
    cursor = 0.0
    for idx, scene in enumerate(SCENES, 1):
        mp3_path = AUDIO_DIR / f"vo_{idx:02d}.mp3"
        comm = edge_tts.Communicate(scene["narration"], voice=voice, rate="-4%", pitch="+2Hz")
        await comm.save(str(mp3_path))
        vo_dur = ffprobe_duration(mp3_path)
        slot_dur = round(scene["lead_in"] + vo_dur + scene["tail"], 2)
        entry = {
            **scene,
            "index": idx,
            "voice": voice,
            "vo_file": f"assets/audio/vo_{idx:02d}.mp3",
            "vo_duration": round(vo_dur, 2),
            "scene_start": round(cursor, 2),
            "scene_duration": slot_dur,
            "vo_abs_start": round(cursor + scene["lead_in"], 2),
        }
        timeline.append(entry)
        cursor += slot_dur
        print(f"  {scene['id']}: start={entry['scene_start']:.2f}s dur={slot_dur:.2f}s (vo={vo_dur:.2f}s)")
    out_json = SCRIPTS_DIR / "timings.json"
    out_json.write_text(
        json.dumps({"total_duration": round(cursor, 2), "voice": voice, "scenes": timeline}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Total film duration: {cursor:.2f}s ({cursor/60:.2f} min)")


def download_bgm():
    bgm_path = AUDIO_DIR / "bgm_meadow.mp3"
    if bgm_path.exists() and bgm_path.stat().st_size > 100_000:
        print("BGM already downloaded:", bgm_path)
        return
    urls = [
        ("Kevin MacLeod - Carefree", "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Carefree.mp3"),
        ("Kevin MacLeod - Life of Riley", "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Life%20of%20Riley.mp3"),
        ("Kevin MacLeod - Sunny", "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Sunny.mp3"),
    ]
    for label, url in urls:
        try:
            print(f"Downloading BGM: {label} ({url})")
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = resp.read()
            if len(data) > 100_000:
                bgm_path.write_bytes(data)
                dur = ffprobe_duration(bgm_path)
                print(f"  Saved {bgm_path.name} ({len(data)//1024} KB, {dur:.1f}s)")
                return
        except Exception as e:
            print(f"  Failed {label}: {e}")
    raise RuntimeError("Could not download royalty-free BGM track")


def write_wav(path: Path, samples: list[float], sr: int = 44100):
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        packed = bytearray()
        for s in samples:
            v = max(-0.95, min(0.95, s))
            packed.extend(struct.pack("<h", int(v * 32767)))
        wf.writeframes(bytes(packed))


def wav_to_mp3(wav_path: Path, mp3_path: Path):
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(wav_path), "-codec:a", "libmp3lame", "-b:a", "192k", str(mp3_path)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    wav_path.unlink(missing_ok=True)


def generate_sfx():
    sr = 44100
    # 1. Soft natural bee buzz fly-by (1.6s) — warm filtered harmonic wing flutter with Doppler swell
    dur = 1.6
    n = int(sr * dur)
    buzz = []
    for i in range(n):
        t = i / sr
        env = math.sin(math.pi * (t / dur)) ** 1.6
        # Gentle pitch sweep like a cute cartoon bee zipping past
        f0 = 185.0 + 38.0 * math.sin(math.pi * t / dur) + 6.0 * math.sin(2 * math.pi * 11 * t)
        sig = (
            0.45 * math.sin(2 * math.pi * f0 * t)
            + 0.25 * math.sin(2 * math.pi * 2 * f0 * t)
            + 0.14 * math.sin(2 * math.pi * 3 * f0 * t)
            + 0.06 * math.sin(2 * math.pi * 4 * f0 * t)
        )
        # Subtle wing flutter amplitude modulation
        mod = 0.85 + 0.15 * math.sin(2 * math.pi * 24 * t)
        buzz.append(0.32 * env * mod * sig)
    wav_b = AUDIO_DIR / "sfx_buzz.wav"
    write_wav(wav_b, buzz, sr)
    wav_to_mp3(wav_b, AUDIO_DIR / "sfx_buzz.mp3")

    # 2. Gentle warm breeze transition whoosh (1.2s) — deterministic seeded noise shaped through moving low-pass
    dur_w = 1.2
    nw = int(sr * dur_w)
    whoosh = []
    seed = 1234567
    lp = 0.0
    for i in range(nw):
        t = i / sr
        seed = (1103515245 * seed + 12345) & 0x7FFFFFFF
        white = (seed / 0x3FFFFFFF) - 1.0
        env = math.sin(math.pi * (t / dur_w)) ** 2.0
        alpha = 0.025 + 0.055 * env
        lp = lp + alpha * (white - lp)
        whoosh.append(0.45 * env * lp)
    wav_w = AUDIO_DIR / "sfx_breeze.wav"
    write_wav(wav_w, whoosh, sr)
    wav_to_mp3(wav_w, AUDIO_DIR / "sfx_breeze.mp3")

    print("Generated organic Foley SFX: sfx_buzz.mp3, sfx_breeze.mp3")


if __name__ == "__main__":
    asyncio.run(generate_voices())
    download_bgm()
    generate_sfx()
