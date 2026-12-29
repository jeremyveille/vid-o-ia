"""
motion — Reusable Motion Library, 12 Principles, Scheduler & Physics/Lighting (V8).

Public exports:
  - Locomotion (12): hover_natural, fly_slow, fly_fast, takeoff, landing,
    accelerate, brake, turn_bank, walk, run, stumble_recover, rest_idle
  - Actions (10): forage, grasp, carry_basket, deposit_pollen, observe_flower,
    smell_scent, read_map, handle_lantern, greet_friends, help_character
  - Emotions (12): curiosity, wonder, joy, surprise, hesitation, worry,
    compassion, sadness, fatigue, relief, tenderness, determination
  - Microanimations (7): micro_breath, micro_blink, micro_gaze,
    micro_antennae, micro_head_tilt, micro_posture, micro_accessories
  - Scheduler & 12 Principles: KeyPose, BreakdownPose, HermiteArc, MotionClip,
    MotionSchedulerV8, compute_max_jerk, velocity_squash_stretch
  - Physics & Lighting: PetalPhysicsSpring, BasketPendulumState, VegetationLayer,
    LanternLightField, apply_petal_deflection, compute_contact_shadow,
    composite_with_vegetation_occlusion, draw_pollen_sprinkle_particles,
    sway_flower_blooms_v8, apply_secondary_mouth_blink_roi,
    compute_eyeline_gaze_toward_lili
"""
from __future__ import annotations

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from actions_v8 import (
    ACTION_GENERATORS,
    carry_basket,
    deposit_pollen,
    forage,
    generate_action,
    grasp,
    greet_friends,
    handle_lantern,
    help_character,
    observe_flower,
    read_map,
    smell_scent,
)
from emotions_v8 import (
    EMOTION_GENERATORS,
    EMOTION_SPECS,
    EmotionFrame,
    EmotionSpec,
    apply_emotion_overlay,
    compassion,
    curiosity,
    determination,
    fatigue,
    generate_emotion_overlay,
    hesitation,
    joy,
    relief,
    sadness,
    surprise,
    tenderness,
    wonder,
    worry,
)
from locomotion_v8 import (
    LOCOMOTION_GENERATORS,
    accelerate,
    brake,
    fly_fast,
    fly_slow,
    generate_locomotion,
    hover_natural,
    landing,
    rest_idle,
    run,
    stumble_recover,
    takeoff,
    turn_bank,
    walk,
)
from micro_v8 import (
    MICRO_GENERATORS,
    MicroLifeFrame,
    micro_accessories,
    micro_antennae,
    micro_blink,
    micro_breath,
    micro_gaze,
    micro_head_tilt,
    micro_posture,
)
from physics_world_v8 import (
    BasketPendulumState,
    LanternLightField,
    PetalPhysicsSpring,
    VegetationLayer,
    apply_petal_deflection,
    apply_secondary_mouth_blink_roi,
    composite_with_vegetation_occlusion,
    compute_contact_shadow,
    compute_eyeline_gaze_toward_lili,
    draw_pollen_sprinkle_particles,
    extract_poppy_occlusion_sprite,
    sway_flower_blooms_v8,
)
from scheduler_v8 import (
    BreakdownPose,
    DEFAULT_STAGGER_OFFSETS,
    HermiteArc,
    KeyPose,
    MotionClip,
    MotionSchedulerV8,
    StaggerEvent,
    compute_max_jerk,
    velocity_squash_stretch,
)

__all__ = [
    # Locomotion (12)
    "LOCOMOTION_GENERATORS",
    "generate_locomotion",
    "hover_natural",
    "fly_slow",
    "fly_fast",
    "takeoff",
    "landing",
    "accelerate",
    "brake",
    "turn_bank",
    "walk",
    "run",
    "stumble_recover",
    "rest_idle",
    # Actions (10)
    "ACTION_GENERATORS",
    "generate_action",
    "forage",
    "grasp",
    "carry_basket",
    "deposit_pollen",
    "observe_flower",
    "smell_scent",
    "read_map",
    "handle_lantern",
    "greet_friends",
    "help_character",
    # Emotions (12)
    "EMOTION_GENERATORS",
    "EMOTION_SPECS",
    "EmotionSpec",
    "EmotionFrame",
    "generate_emotion_overlay",
    "apply_emotion_overlay",
    "curiosity",
    "wonder",
    "joy",
    "surprise",
    "hesitation",
    "worry",
    "compassion",
    "sadness",
    "fatigue",
    "relief",
    "tenderness",
    "determination",
    # Microanimations (7)
    "MICRO_GENERATORS",
    "MicroLifeFrame",
    "micro_breath",
    "micro_blink",
    "micro_gaze",
    "micro_antennae",
    "micro_head_tilt",
    "micro_posture",
    "micro_accessories",
    # Scheduler & 12 Principles
    "KeyPose",
    "BreakdownPose",
    "HermiteArc",
    "MotionClip",
    "MotionSchedulerV8",
    "StaggerEvent",
    "DEFAULT_STAGGER_OFFSETS",
    "compute_max_jerk",
    "velocity_squash_stretch",
    # Physics & Lighting & Secondary Cast
    "PetalPhysicsSpring",
    "BasketPendulumState",
    "VegetationLayer",
    "LanternLightField",
    "apply_petal_deflection",
    "compute_contact_shadow",
    "draw_pollen_sprinkle_particles",
    "extract_poppy_occlusion_sprite",
    "composite_with_vegetation_occlusion",
    "sway_flower_blooms_v8",
    "apply_secondary_mouth_blink_roi",
    "compute_eyeline_gaze_toward_lili",
]
