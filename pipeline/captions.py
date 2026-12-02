"""
Skill 6: Captions (v2: Rich Video Edition).
- Word-level timestamps via Edge-TTS word boundaries or faster-whisper.
- Shows 2-4 words at a time (Shorts) in large bold font.
- Positioned strictly in the lower-middle safe zone (avoids bottom 15% YouTube UI).
- Active spoken word highlighted in accent color with scale/pop animation.
- Emphasis words (from script JSON) rendered in intense contrasting color / larger scale.
- Thick black outline + drop shadow for high contrast over any visual.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, List, Optional, Set

try:
    from faster_whisper import WhisperModel
except ImportError:
    WhisperModel = None

from pipeline.config import AppConfig
from pipeline.voiceover import SceneAudio, WordTimestamp


class CaptionGenerator:
    def __init__(self, config: AppConfig):
        self.config = config

    def create_word_highlight_ass(
        self,
        scene_audios: List[SceneAudio],
        scenes_data: List[Any],
        output_path: Path,
        video_width: int = 1080,
        video_height: int = 1920,
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Skill 6: Lower-middle safe zone (avoids bottom 15% covered by YouTube UI)
        # For 1920 height, places baseline comfortably at ~530px from bottom (safe_zone_margin_pct ~0.28)
        # For 1080 height (Long form), MarginV=80
        if video_height > video_width:
            margin_pct = getattr(self.config.captions, "safe_zone_margin_pct", 0.28)
            vert_margin = int(video_height * margin_pct)
        else:
            vert_margin = 80

        if self.config.channel.language == "hi":
            font_name = "Devanagari MT"
            font_size = int(self.config.captions.font_size * 0.95)
        else:
            font_name = self.config.captions.font_family
            font_size = self.config.captions.font_size
        primary_color = self.config.captions.font_color        # &H00FFFFFF (White)
        highlight_color = self.config.captions.highlight_color  # &H0000FFFF (Neon Yellow/Cyan)
        emphasis_color = self.config.captions.emphasis_color    # &H0000A5FF (Neon Orange)
        outline_color = self.config.captions.outline_color      # &H00000000 (Black)
        outline_width = getattr(self.config.captions, "outline_width", 5.2)
        shadow_depth = getattr(self.config.captions, "shadow_depth", 3.0)

        header = f"""[Script Info]
Title: Rich Video Edition Captions
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.601
PlayResX: {video_width}
PlayResY: {video_height}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{font_size},{primary_color},&H000000FF,{outline_color},&H80000000,-1,0,0,0,100,100,1.5,0,1,{outline_width},{shadow_depth},2,35,35,{vert_margin},1
Style: Highlight,{font_name},{font_size + 6},{highlight_color},&H000000FF,{outline_color},&H80000000,-1,0,0,0,108,125,2.0,0,1,{outline_width + 1.0},{shadow_depth + 0.8},2,35,35,{vert_margin},1
Style: Emphasis,{font_name},{font_size + 10},{emphasis_color},&H000000FF,{outline_color},&H80000000,-1,0,0,0,115,135,2.5,0,1,{outline_width + 1.6},{shadow_depth + 1.2},2,35,35,{vert_margin},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

        events = []
        global_time_offset = 0.0
        words_per_chunk = self.config.video.caption_words_per_chunk or 3

        # Map scene_id to emphasis words set (both full phrases and individual component words)
        scene_emphasis_map: dict[int, set[str]] = {}
        for s in scenes_data:
            sid = s.id if hasattr(s, "id") else getattr(s, "scene_id", 1)
            emp = getattr(s, "emphasis_words", [])
            tokens = set()
            for item in emp:
                cleaned = item.lower().strip(",.?!\"'")
                if cleaned:
                    tokens.add(cleaned)
                    for part in cleaned.split():
                        part_c = part.strip(",.?!\"'")
                        if len(part_c) > 2:
                            tokens.add(part_c)
            scene_emphasis_map[sid] = tokens

        for scene in scene_audios:
            timestamps = scene.word_timestamps
            emphasis_set = scene_emphasis_map.get(scene.scene_id, set())

            if not timestamps and WhisperModel:
                timestamps = self._transcribe_with_whisper(scene.audio_path)
                scene.word_timestamps = timestamps

            if not timestamps:
                start_str = self._format_ass_time(global_time_offset)
                end_str = self._format_ass_time(global_time_offset + scene.duration_sec)
                events.append(f"Dialogue: 0,{start_str},{end_str},Default,,0,0,0,,")
                global_time_offset += scene.duration_sec
                continue

            # Group words into 2-4 word chunks
            for i in range(0, len(timestamps), words_per_chunk):
                chunk = timestamps[i : i + words_per_chunk]
                chunk_words = [w.word for w in chunk]

                for current_idx, active_word in enumerate(chunk):
                    w_start = global_time_offset + active_word.start_sec
                    # Determine natural next word start so caption stays rock-solid across short pauses
                    global_word_idx = i + current_idx
                    if global_word_idx + 1 < len(timestamps):
                        next_word_start = global_time_offset + timestamps[global_word_idx + 1].start_sec
                        gap = next_word_start - (global_time_offset + active_word.end_sec)
                        w_end = next_word_start if 0.0 <= gap <= 0.35 else (global_time_offset + active_word.end_sec)
                    else:
                        w_end = max(global_time_offset + active_word.end_sec, global_time_offset + scene.duration_sec - 0.02)

                    w_end = max(w_start + 0.05, w_end)
                    clean_w = active_word.word.lower().strip(",.?!\"':;-")

                    # Skill 6: Pop/scale animation and emphasis coloring
                    formatted_words = []
                    for idx, w in enumerate(chunk_words):
                        w_upper = w.upper()
                        if idx == current_idx:
                            # Highlight active word
                            if clean_w in emphasis_set:
                                formatted_words.append(r"{\rEmphasis}" + w_upper + r"{\rDefault}")
                            else:
                                formatted_words.append(r"{\rHighlight}" + w_upper + r"{\rDefault}")
                        else:
                            formatted_words.append(w_upper)

                    line_text = " ".join(formatted_words)
                    start_str = self._format_ass_time(w_start)
                    end_str = self._format_ass_time(w_end)
                    events.append(f"Dialogue: 0,{start_str},{end_str},Default,,0,0,0,,{line_text}")

            global_time_offset += scene.duration_sec

        with open(output_path, "w", encoding="utf-8") as f:
            f.write(header + "\n".join(events) + "\n")

        return output_path

    def _transcribe_with_whisper(self, audio_path: Path) -> List[WordTimestamp]:
        if not WhisperModel:
            return []
        try:
            model = WhisperModel("tiny.en", device="cpu", compute_type="int8")
            segments, _ = model.transcribe(str(audio_path), word_timestamps=True)
            word_timestamps = []
            for segment in segments:
                for word in segment.words:
                    word_timestamps.append(
                        WordTimestamp(
                            word=word.word.strip(),
                            start_sec=word.start,
                            end_sec=word.end,
                        )
                    )
            return word_timestamps
        except Exception:
            return []

    def _format_ass_time(self, seconds: float) -> str:
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        centiseconds = int(round((seconds - int(seconds)) * 100))
        if centiseconds >= 100:
            centiseconds = 99
        return f"{hours}:{minutes:02d}:{secs:02d}.{centiseconds:02d}"
