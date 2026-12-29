"""
emotions_v8.py — 12 Silent-Readable Emotion Overlays for Lili V8 (0 dB Audio Ready).

All 12 emotions:
  curiosity, wonder, joy, surprise, hesitation, worry,
  compassion, sadness, fatigue, relief, tenderness, determination

Each emotion encodes explicit:
  pose_key + eyelids + gaze + head/brow angle + antennae posture +
  wing cadence + breathing rate + torso lean + squash + mouth viseme
so every state reads unmistakably without narration, dialogue, or music.
"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
V8_ROOT = HERE.parent
RIG_DIR = V8_ROOT / "rig"
if str(RIG_DIR) not in sys.path:
    sys.path.insert(0, str(RIG_DIR))

from lili_rig_v8 import LiliPoseV8  # noqa: E402

PHI = (1.0 + math.sqrt(5.0)) * 0.5
SQRT2 = math.sqrt(2.0)


@dataclass(frozen=True)
class EmotionSpec:
    name: str
    pose_key: str
    eyelid_state: str
    blink_amt_base: float
    gaze_xy: tuple[float, float]
    head_tilt_deg: float
    head_nod_deg: float
    ant_l_deg: float
    ant_r_deg: float
    wing_cadence_hz: float
    wing_amp_deg: float
    breath_rate_hz: float
    breath_amp: float
    torso_lean_deg: float
    squash_y_bias: float
    mouth_viseme: str
    acting_step_frames: int = 2
    description_fr: str = ""


EMOTION_SPECS: dict[str, EmotionSpec] = {
    "curiosity": EmotionSpec(
        name="curiosity",
        pose_key="three_quarter_r",
        eyelid_state="wide",
        blink_amt_base=0.0,
        gaze_xy=(0.68, -0.22),
        head_tilt_deg=11.5,
        head_nod_deg=-4.5,
        ant_l_deg=-10.0,
        ant_r_deg=14.0,
        wing_cadence_hz=6.8,
        wing_amp_deg=16.0,
        breath_rate_hz=0.42,
        breath_amp=0.95,
        torso_lean_deg=6.5,
        squash_y_bias=1.02,
        mouth_viseme="smile",
        description_fr="Tete penchee, regard fixe sur l'objet, une antenne dressee.",
    ),
    "wonder": EmotionSpec(
        name="wonder",
        pose_key="three_quarter_r",
        eyelid_state="wide",
        blink_amt_base=0.0,
        gaze_xy=(0.25, -0.62),
        head_tilt_deg=-6.0,
        head_nod_deg=-9.5,
        ant_l_deg=12.0,
        ant_r_deg=16.0,
        wing_cadence_hz=5.4,
        wing_amp_deg=18.0,
        breath_rate_hz=0.28,
        breath_amp=1.35,
        torso_lean_deg=-3.5,
        squash_y_bias=1.04,
        mouth_viseme="gasp",
        description_fr="Yeux grands ouverts vers le haut, bouche entrouverte, souffle suspendu.",
    ),
    "joy": EmotionSpec(
        name="joy",
        pose_key="three_quarter_r",
        eyelid_state="closed_happy",
        blink_amt_base=0.25,
        gaze_xy=(0.30, -0.15),
        head_tilt_deg=-7.5,
        head_nod_deg=-5.0,
        ant_l_deg=15.0,
        ant_r_deg=18.0,
        wing_cadence_hz=9.2,
        wing_amp_deg=21.0,
        breath_rate_hz=0.52,
        breath_amp=1.20,
        torso_lean_deg=-2.0,
        squash_y_bias=1.06,
        mouth_viseme="laugh",
        description_fr="Rebond leger, yeux rieurs, antennes hautes, battement vif.",
    ),
    "surprise": EmotionSpec(
        name="surprise",
        pose_key="front",
        eyelid_state="wide",
        blink_amt_base=0.0,
        gaze_xy=(0.0, -0.35),
        head_tilt_deg=-3.0,
        head_nod_deg=-11.0,
        ant_l_deg=20.0,
        ant_r_deg=22.0,
        wing_cadence_hz=11.8,
        wing_amp_deg=24.0,
        breath_rate_hz=0.68,
        breath_amp=1.40,
        torso_lean_deg=-7.0,
        squash_y_bias=1.08,
        mouth_viseme="gasp",
        acting_step_frames=1,
        description_fr="Recul vif, yeux ecarquilles, antennes dressees, ailes en sursaut.",
    ),
    "hesitation": EmotionSpec(
        name="hesitation",
        pose_key="three_quarter_r",
        eyelid_state="half",
        blink_amt_base=0.35,
        gaze_xy=(-0.55, 0.25),
        head_tilt_deg=5.5,
        head_nod_deg=4.5,
        ant_l_deg=-8.0,
        ant_r_deg=-2.0,
        wing_cadence_hz=4.5,
        wing_amp_deg=11.5,
        breath_rate_hz=0.46,
        breath_amp=0.80,
        torso_lean_deg=-5.0,
        squash_y_bias=0.97,
        mouth_viseme="M_B_P",
        description_fr="Micro-arret en retrait, regard fuyant, antennes incertaines.",
    ),
    "worry": EmotionSpec(
        name="worry",
        pose_key="three_quarter_r",
        eyelid_state="soft_concern",
        blink_amt_base=0.42,
        gaze_xy=(0.45, 0.42),
        head_tilt_deg=-8.5,
        head_nod_deg=8.0,
        ant_l_deg=-16.0,
        ant_r_deg=-13.0,
        wing_cadence_hz=7.6,
        wing_amp_deg=13.5,
        breath_rate_hz=0.62,
        breath_amp=0.90,
        torso_lean_deg=-4.0,
        squash_y_bias=0.95,
        mouth_viseme="sad_o",
        description_fr="Paupieres soucieuses, antennes rabattues, souffle court et rapide.",
    ),
    "compassion": EmotionSpec(
        name="compassion",
        pose_key="three_quarter_r",
        eyelid_state="soft_concern",
        blink_amt_base=0.32,
        gaze_xy=(0.55, 0.35),
        head_tilt_deg=9.0,
        head_nod_deg=6.5,
        ant_l_deg=-5.0,
        ant_r_deg=-2.0,
        wing_cadence_hz=4.2,
        wing_amp_deg=12.0,
        breath_rate_hz=0.34,
        breath_amp=1.05,
        torso_lean_deg=8.5,
        squash_y_bias=0.98,
        mouth_viseme="smile",
        description_fr="Buste penche vers l'autre, regard doux et attentif, rythme apaise.",
    ),
    "sadness": EmotionSpec(
        name="sadness",
        pose_key="three_quarter_r",
        eyelid_state="half",
        blink_amt_base=0.62,
        gaze_xy=(0.15, 0.72),
        head_tilt_deg=-4.5,
        head_nod_deg=14.0,
        ant_l_deg=-22.0,
        ant_r_deg=-24.0,
        wing_cadence_hz=2.8,
        wing_amp_deg=7.5,
        breath_rate_hz=0.22,
        breath_amp=1.15,
        torso_lean_deg=5.0,
        squash_y_bias=0.92,
        mouth_viseme="sad_o",
        acting_step_frames=3,
        description_fr="Tete baissee, paupieres lourdes, antennes tombantes, volume tasse.",
    ),
    "fatigue": EmotionSpec(
        name="fatigue",
        pose_key="three_quarter_r",
        eyelid_state="sleep",
        blink_amt_base=0.78,
        gaze_xy=(0.0, 0.55),
        head_tilt_deg=6.5,
        head_nod_deg=16.5,
        ant_l_deg=-25.0,
        ant_r_deg=-21.0,
        wing_cadence_hz=2.6,
        wing_amp_deg=6.0,
        breath_rate_hz=0.20,
        breath_amp=1.45,
        torso_lean_deg=3.5,
        squash_y_bias=0.90,
        mouth_viseme="O_U",
        acting_step_frames=3,
        description_fr="Paupieres quasi closes, affaissement lent, respiration ample et lente.",
    ),
    "relief": EmotionSpec(
        name="relief",
        pose_key="three_quarter_r",
        eyelid_state="closed_happy",
        blink_amt_base=0.88,
        gaze_xy=(0.10, 0.05),
        head_tilt_deg=-5.0,
        head_nod_deg=-3.5,
        ant_l_deg=-4.0,
        ant_r_deg=-3.0,
        wing_cadence_hz=3.8,
        wing_amp_deg=10.5,
        breath_rate_hz=0.24,
        breath_amp=1.60,
        torso_lean_deg=-2.5,
        squash_y_bias=0.99,
        mouth_viseme="smile",
        description_fr="Long soupir d'apaisement, yeux fermes sereins, epaules relachees.",
    ),
    "tenderness": EmotionSpec(
        name="tenderness",
        pose_key="three_quarter_r",
        eyelid_state="closed_happy",
        blink_amt_base=0.55,
        gaze_xy=(0.48, 0.25),
        head_tilt_deg=12.5,
        head_nod_deg=5.0,
        ant_l_deg=-1.0,
        ant_r_deg=3.0,
        wing_cadence_hz=3.4,
        wing_amp_deg=9.5,
        breath_rate_hz=0.30,
        breath_amp=1.10,
        torso_lean_deg=7.5,
        squash_y_bias=0.99,
        mouth_viseme="smile",
        description_fr="Douce inclinaison affectueuse, regard tendre, sourire chaleureux.",
    ),
    "determination": EmotionSpec(
        name="determination",
        pose_key="three_quarter_r",
        eyelid_state="open",
        blink_amt_base=0.0,
        gaze_xy=(0.82, -0.10),
        head_tilt_deg=-2.0,
        head_nod_deg=-6.0,
        ant_l_deg=10.0,
        ant_r_deg=13.0,
        wing_cadence_hz=10.4,
        wing_amp_deg=20.0,
        breath_rate_hz=0.48,
        breath_amp=1.05,
        torso_lean_deg=11.0,
        squash_y_bias=1.03,
        mouth_viseme="M_B_P",
        acting_step_frames=2,
        description_fr="Menton resolu, regard droit vers l'avant, elan penche et ailes fermes.",
    ),
}


@dataclass
class EmotionFrame:
    name: str
    frame_idx: int
    intensity: float
    pose_key: str
    eyelid_state: str
    blink_amt: float
    gaze_x: float
    gaze_y: float
    head_tilt_deg: float
    head_nod_deg: float
    ant_l_deg: float
    ant_r_deg: float
    wing_cadence_hz: float
    wing_amp_deg: float
    breath: float
    breath_rate_hz: float
    torso_lean_deg: float
    squash_y: float
    mouth_viseme: str
    acting_step_frames: int


def _envelope(u: float, attack: float = 0.18, release: float = 0.22) -> float:
    if u < attack and attack > 1e-4:
        x = max(0.0, min(1.0, u / attack))
        return x * x * (3.0 - 2.0 * x)
    if u > 1.0 - release and release > 1e-4:
        x = max(0.0, min(1.0, (1.0 - u) / release))
        return x * x * (3.0 - 2.0 * x)
    return 1.0


def generate_emotion_overlay(
    name: str,
    n_frames: int,
    fps: float = 30.0,
    intensity: float = 1.0,
    use_envelope: bool = False,
    pose_key_override: str | None = None,
) -> list[EmotionFrame]:
    """
    Generate per-frame silent-readable emotion overlay parameters for any of the 12 emotions.
    Uses non-periodic modulation (irrational frequency ratios) so emotional holds feel alive.
    """
    if name not in EMOTION_SPECS:
        raise ValueError(f"Unknown emotion '{name}'. Available: {sorted(EMOTION_SPECS.keys())}")
    spec = EMOTION_SPECS[name]
    n = max(1, int(n_frames))
    frames: list[EmotionFrame] = []

    for i in range(n):
        t = i / float(fps)
        u = i / float(max(1, n - 1))
        env = _envelope(u) if use_envelope else 1.0
        w = max(0.0, min(1.35, float(intensity) * env))

        # Non-periodic organic pulse per emotion
        breath = spec.breath_amp * (
            0.72 * math.sin(math.tau * spec.breath_rate_hz * t + 0.2)
            + 0.28 * math.sin(math.tau * spec.breath_rate_hz * SQRT2 * 0.57 * t + 1.1)
        )
        # Emotion-specific kinetic accent
        accent = 0.0
        if name == "joy":
            accent = 2.4 * math.sin(t * 7.2) * math.cos(t * 2.1 * PHI)
        elif name == "surprise" and t < 0.35:
            accent = 4.0 * math.sin(u * math.pi * 2.0)
        elif name == "hesitation":
            accent = 2.2 * math.sin(t * 3.1 + 0.5 * math.sin(t * 1.3 * PHI))
        elif name == "relief":
            # Deep inhale crest followed by long calming exhale
            breath = spec.breath_amp * (1.25 * math.exp(-t * 0.9) * math.sin(t * 2.3) - 0.35)
        elif name == "fatigue":
            # Slow drooping nod drift
            accent = 2.8 * (0.5 + 0.5 * math.sin(t * 1.1 * PHI - 0.8))

        gaze_x = spec.gaze_xy[0] * w
        gaze_y = spec.gaze_xy[1] * w
        mag = math.hypot(gaze_x, gaze_y)
        if mag > 1.0:
            gaze_x /= mag
            gaze_y /= mag

        frames.append(
            EmotionFrame(
                name=spec.name,
                frame_idx=i,
                intensity=round(w, 4),
                pose_key=pose_key_override or spec.pose_key,
                eyelid_state=spec.eyelid_state,
                blink_amt=max(0.0, min(1.0, spec.blink_amt_base * w)),
                gaze_x=float(gaze_x),
                gaze_y=float(gaze_y),
                head_tilt_deg=float(spec.head_tilt_deg * w + 0.9 * math.sin(t * 1.4 * SQRT2) * w),
                head_nod_deg=float(spec.head_nod_deg * w + accent * w),
                ant_l_deg=float(spec.ant_l_deg * w + 1.8 * math.sin(t * 2.4 + 0.3) * w),
                ant_r_deg=float(spec.ant_r_deg * w + 1.8 * math.cos(t * 2.9 * PHI + 0.9) * w),
                wing_cadence_hz=float(spec.wing_cadence_hz),
                wing_amp_deg=float(spec.wing_amp_deg),
                breath=float(breath),
                breath_rate_hz=float(spec.breath_rate_hz),
                torso_lean_deg=float(spec.torso_lean_deg * w),
                squash_y=float(1.0 + (spec.squash_y_bias - 1.0) * w),
                mouth_viseme=spec.mouth_viseme,
                acting_step_frames=spec.acting_step_frames,
            )
        )
    return frames


def apply_emotion_overlay(
    pose: LiliPoseV8,
    emo: EmotionFrame,
    weight: float = 1.0,
    override_pose_key: bool = False,
) -> LiliPoseV8:
    """Blend an EmotionFrame cleanly onto an existing LiliPoseV8."""
    w = max(0.0, min(1.0, float(weight)))
    p = replace(pose)
    if override_pose_key:
        p.pose_key = emo.pose_key
    p.eyelid_state = emo.eyelid_state
    p.blink_amt = max(p.blink_amt, emo.blink_amt * w)
    gx = p.gaze_x * (1.0 - 0.65 * w) + emo.gaze_x * w
    gy = p.gaze_y * (1.0 - 0.65 * w) + emo.gaze_y * w
    mag = math.hypot(gx, gy)
    if mag > 1.0:
        gx, gy = gx / mag, gy / mag
    p.gaze_x = gx
    p.gaze_y = gy
    p.head_tilt_deg += emo.head_tilt_deg * w
    p.head_nod_deg += emo.head_nod_deg * w
    p.ant_l_deg += emo.ant_l_deg * w
    p.ant_r_deg += emo.ant_r_deg * w
    p.torso_lean_deg += emo.torso_lean_deg * w
    p.squash_y = max(0.84, min(1.18, p.squash_y + (emo.squash_y - 1.0) * w))
    p.breath = p.breath * (1.0 - 0.5 * w) + emo.breath * w
    if p.mouth_viseme == "closed":
        p.mouth_viseme = emo.mouth_viseme
    return p


def _make_emotion_fn(emo_name: str):
    def _fn(n_frames: int = 60, fps: float = 30.0, intensity: float = 1.0, use_envelope: bool = False, pose_key_override: str | None = None) -> list[EmotionFrame]:
        return generate_emotion_overlay(emo_name, n_frames=n_frames, fps=fps, intensity=intensity, use_envelope=use_envelope, pose_key_override=pose_key_override)
    _fn.__name__ = emo_name
    _fn.__doc__ = f"Silent-readable emotion overlay generator for '{emo_name}'."
    return _fn


curiosity = _make_emotion_fn("curiosity")
wonder = _make_emotion_fn("wonder")
joy = _make_emotion_fn("joy")
surprise = _make_emotion_fn("surprise")
hesitation = _make_emotion_fn("hesitation")
worry = _make_emotion_fn("worry")
compassion = _make_emotion_fn("compassion")
sadness = _make_emotion_fn("sadness")
fatigue = _make_emotion_fn("fatigue")
relief = _make_emotion_fn("relief")
tenderness = _make_emotion_fn("tenderness")
determination = _make_emotion_fn("determination")

EMOTION_GENERATORS = {
    "curiosity": curiosity,
    "wonder": wonder,
    "joy": joy,
    "surprise": surprise,
    "hesitation": hesitation,
    "worry": worry,
    "compassion": compassion,
    "sadness": sadness,
    "fatigue": fatigue,
    "relief": relief,
    "tenderness": tenderness,
    "determination": determination,
}
