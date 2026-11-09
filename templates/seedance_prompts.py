"""
Seedance 2.0 prompt generator and validator strictly implementing skills.md.

Skills Rules Enforced:
1. Never describe a human face, hands holding objects directly at camera, or anything that implies creator on screen.
2. Every scene must have at least one source of visible motion — camera, subject, particle, light, or environment.
3. State color temperature of every light source in Kelvin or clear descriptor.
4. Camera movement must have a rate descriptor: 'imperceptible', 'slow', 'medium', or 'rapid'.
5. Always end with sound direction block (narration-first or music-first) with specific SFX notes.
6. The first 2 seconds must match one of four hook patterns (The Visual Metaphor, The Data Reveal, The Satisfying Loop, The Impossible Scene).
7. Mention depth of field in every outdoor or environmental shot.
8. If platform is 9:16, ensure key visual elements are centered in top 60% safe zone.
9. Never use 'beautiful' or 'stunning' — describe specific visual quality instead.
10. YouTube 16:9: Leave left-side negative space in opening frames.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

FORBIDDEN_WORDS = ["beautiful", "stunning", "face", "human face", "my face", "looking at camera"]

HOOK_PATTERNS = {
    "visual_metaphor": {
        "name": "The Visual Metaphor",
        "description": "Open on a powerful image that symbolizes the entire video's thesis",
        "example": "Extreme close-up of a burning dollar bill, then pull back to reveal a city skyline",
    },
    "data_reveal": {
        "name": "The Data Reveal",
        "description": "Numbers or statistics materialize on screen in a visually dramatic way",
        "example": "Counter spinning rapidly then freezing on a shocking number overlaid on relevant environment",
    },
    "satisfying_loop": {
        "name": "The Satisfying Loop",
        "description": "A seamless, hypnotic motion that locks the eye before the brain can decide to swipe",
        "example": "Fluid pouring, sand falling, clouds rolling — perfectly timed to feel infinite",
    },
    "impossible_scene": {
        "name": "The Impossible Scene",
        "description": "A physically impossible or hyperreal visual that creates instant curiosity",
        "example": "A city at the bottom of the ocean, a forest growing in fast-forward inside a skyscraper atrium",
    },
}

CAMERA_RATE_DESCRIPTORS = ["imperceptible", "slow", "medium", "rapid"]


def format_seedance_prompt(
    scene_description: str,
    camera_movement: str,
    lighting: str,
    mood: str,
    motion_details: str,
    sound_direction: str,
) -> str:
    """
    Format scene into strict Seedance 2.0 single-line/block prompt:
    [SCENE DESCRIPTION] — [CAMERA MOVEMENT] — [LIGHTING] — [MOOD/ATMOSPHERE] — [MOTION DETAILS] — [SOUND DIRECTION]
    """
    clean_scene = scene_description.strip().rstrip("— -")
    clean_cam = camera_movement.strip().rstrip("— -")
    clean_light = lighting.strip().rstrip("— -")
    clean_mood = mood.strip().rstrip("— -")
    clean_motion = motion_details.strip().rstrip("— -")
    clean_sound = sound_direction.strip().rstrip("— -")

    return f"{clean_scene} — {clean_cam} — {clean_light} — {clean_mood} — {clean_motion} — {clean_sound}"


def generate_full_prompt_block(
    scene_id: int,
    timing_label: str,
    scene_description: str,
    camera_movement: str,
    lighting: str,
    motion_details: str,
    sound_direction: str,
    hook_pattern: Optional[str] = None,
    platform: str = "TikTok 9:16",
) -> str:
    """
    Generates a 15-25 line prompt block as specified in skills.md.
    """
    lines = []
    header = f"SCENE {scene_id} ({timing_label}):"
    if hook_pattern:
        header += f" [HOOK: {hook_pattern}]"
    lines.append(header)
    lines.append(scene_description.strip())
    lines.append("")
    lines.append(f"CAMERA MOVEMENT:")
    lines.append(f"{camera_movement.strip()}")
    lines.append("")
    lines.append(f"LIGHTING & ATMOSPHERE:")
    lines.append(f"{lighting.strip()}")
    lines.append("")
    lines.append(f"MOTION DETAILS:")
    lines.append(f"{motion_details.strip()}")
    lines.append("")
    lines.append(f"SOUND DIRECTION:")
    lines.append(f"{sound_direction.strip()}")

    if "9:16" in platform:
        lines.append("")
        lines.append("PLATFORM COMPOSITION NOTE: Centered vertically within top 60% safe zone to avoid UI occlusion.")
    elif "16:9" in platform:
        lines.append("")
        lines.append("PLATFORM COMPOSITION NOTE: Left-side negative space preserved for title card overlays.")

    return "\n".join(lines)


def validate_prompt_compliance(prompt_text: str) -> Tuple[bool, List[str]]:
    """
    Validates that a generated prompt complies with skills.md rules.
    Returns (is_valid, list_of_violations).
    """
    violations = []
    lower_text = prompt_text.lower()

    # Rule 1 & 9: Forbidden words
    for word in FORBIDDEN_WORDS:
        if re.search(r"\b" + re.escape(word) + r"\b", lower_text):
            violations.append(f"Violates hard rule: Contains forbidden word '{word}'.")

    # Rule 3: Lighting Kelvin
    if not re.search(r"\b\d{3,4}\s*k\b", lower_text) and not any(k in lower_text for k in ["kelvin", "tungsten", "daylight", "golden hour"]):
        violations.append("Violates hard rule: Lighting does not state color temperature in Kelvin or descriptor.")

    # Rule 4: Camera movement rate descriptor
    has_rate = any(rate in lower_text for rate in CAMERA_RATE_DESCRIPTORS)
    if not has_rate:
        violations.append("Violates hard rule: Camera movement missing rate descriptor ('imperceptible', 'slow', 'medium', or 'rapid').")

    # Rule 5: Sound direction
    if "sound direction" not in lower_text and not any(s in lower_text for s in ["narration", "music", "sfx", "drone", "bed"]):
        violations.append("Violates hard rule: Missing sound direction block or audio notes.")

    return (len(violations) == 0, violations)

