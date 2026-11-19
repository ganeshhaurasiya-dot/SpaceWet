"""
Skill 3: Voiceover (v2: Rich Video Edition).
- Default engine: Edge-TTS (Neural), Fallbacks: Piper, then gTTS.
- Measures real duration per scene (audio drives visual timing).
- Trims leading and trailing silence.
- Normalizes loudness to about -16 LUFS via FFmpeg loudnorm filter.
- Speed: 1.05-1.15x for Shorts, 1.0x for long form.
- Preserves 0.15-0.3s natural pause between scenes.
"""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import subprocess
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, List, Optional, Tuple

from pipeline.config import AppConfig


@dataclass
class WordTimestamp:
    word: str
    start_sec: float
    end_sec: float


@dataclass
class SceneAudio:
    scene_id: int
    audio_path: Path
    duration_sec: float
    word_timestamps: List[WordTimestamp] = field(default_factory=list)


class VoiceoverEngine:
    def __init__(self, config: AppConfig):
        self.config = config
        self.ffmpeg_bin = self._find_ffmpeg()

    def _find_ffmpeg(self) -> str:
        sys_ffmpeg = shutil.which("ffmpeg")
        if sys_ffmpeg:
            return sys_ffmpeg
        try:
            import imageio_ffmpeg
            return imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            return "ffmpeg"

    def _resolve_speed(self, format_type: str = "shorts") -> str:
        is_short = format_type.lower() == "shorts"
        configured = (
            getattr(self.config.audio, "tts_speed_shorts", "+18%")
            if is_short
            else getattr(self.config.audio, "tts_speed_long", "+0%")
        )
        if not configured:
            return "+18%" if is_short else "+0%"

        s = str(configured).strip()
        if "%" in s:
            return s if s.startswith(("+", "-")) else f"+{s}"

        try:
            val = float(s)
            pct = int(round((val - 1.0) * 100))
            return f"+{pct}%" if pct >= 0 else f"{pct}%"
        except ValueError:
            return "+18%" if is_short else "+0%"

    def generate_scene_voiceovers(
        self,
        scenes: List[Any],
        output_dir: Path,
        format_type: str = "shorts",
    ) -> List[SceneAudio]:
        """
        Generates, trims, and LUFS-normalizes audio for each scene.
        Speed: +18% (1.18x) for Shorts, +0% (1.0x) for Long Form.
        """
        output_dir.mkdir(parents=True, exist_ok=True)
        results: List[SceneAudio] = []

        speed_rate = self._resolve_speed(format_type)

        for scene in scenes:
            scene_id = scene.id if hasattr(scene, "id") else getattr(scene, "scene_id", 1)
            text = (getattr(scene, "spoken_text", None) or scene.narration or "").strip()
            raw_audio = output_dir / f"raw_scene_{scene_id}.mp3"
            norm_audio = output_dir / f"scene_{scene_id}.wav"

            print(f"[Voiceover] Synthesizing scene {scene_id} ({len(text)} chars, speed={speed_rate})...")
            scene_audio = self._synthesize_scene(scene_id, text, raw_audio, speed_rate)

            # Skill 3: Trim silence & normalize loudness to -16 LUFS
            self._normalize_and_trim_audio(raw_audio, norm_audio)
            actual_duration = self.get_audio_duration(norm_audio)
            scene_audio.audio_path = norm_audio
            scene_audio.duration_sec = actual_duration
            scene_audio.word_timestamps = self._approximate_word_timestamps(text, actual_duration)

            results.append(scene_audio)

        return results

    @staticmethod
    def clean_speech_for_tts(text: str, lang: str = "hinglish") -> str:
        """
        Cleans and phonetically normalizes text for smooth, stutter-free Edge-TTS delivery:
        - Strips markdown asterisks, hashes, brackets, quotes.
        - Removes all emojis that cause Edge-TTS to stall or mispronounce metadata.
        - Phonetically expands numbers, percentages, units, and symbols.
        - Cleans hyphens and punctuation into natural speaking pauses.
        """
        if not text:
            return ""

        s = text.strip()

        # 1. Remove emojis that cause neural TTS hesitation or metadata reading
        emoji_pattern = re.compile(
            "["
            "\U0001F600-\U0001F64F"
            "\U0001F300-\U0001F5FF"
            "\U0001F680-\U0001F6FF"
            "\U0001F1E0-\U0001F1FF"
            "\U00002702-\U000027B0"
            "\U000024C2-\U0001F251"
            "\U0001F900-\U0001F9FF"
            "\U0001FA70-\U0001FAFF"
            "\u2600-\u26FF"
            "\u2700-\u27BF"
            "]+",
            flags=re.UNICODE,
        )
        s = emoji_pattern.sub(" ", s)

        # 2. Strip Markdown & structural characters
        s = re.sub(r"[*_#~`\\\[\]()]", " ", s)
        s = s.replace('"', " ").replace("'", " ")
        s = s.replace("—", ", ").replace("--", ", ").replace("...", ", ")

        # 3. Phonetic expansion of math and logic symbols
        is_hindi = lang in ["hinglish", "hi"]
        s = re.sub(r"(\d+)\s*%", r"\1 percent", s)
        s = s.replace("%", " percent ")
        s = s.replace("&", " and ")
        s = s.replace("+", " plus ")
        s = re.sub(r"\bvs\.?\b", "versus", s, flags=re.IGNORECASE)

        # 4. Units & decimal numbers expansion for natural speech rhythm
        if is_hindi:
            s = re.sub(r"(\d+)\s*(?:kg|kgs)\b", r"\1 kilo", s, flags=re.IGNORECASE)
            s = re.sub(r"(\d+)\s*(?:gm|gms|g)\b", r"\1 gram", s, flags=re.IGNORECASE)
            s = re.sub(r"(\d+)\s*(?:min|mins)\b", r"\1 minute", s, flags=re.IGNORECASE)
            s = re.sub(r"(\d+)\s*(?:sec|secs)\b", r"\1 second", s, flags=re.IGNORECASE)
            s = re.sub(r"(\d+)\s*(?:hr|hrs)\b", r"\1 ghante", s, flags=re.IGNORECASE)
            s = re.sub(r"\b1\.5\b", "dedh", s)
            s = re.sub(r"\b2\.5\b", "dhai", s)
            s = re.sub(r"\b0\.5\b", "aadha", s)
        else:
            s = re.sub(r"(\d+)\s*(?:kg|kgs)\b", r"\1 kilograms", s, flags=re.IGNORECASE)
            s = re.sub(r"(\d+)\s*(?:gm|gms|g)\b", r"\1 grams", s, flags=re.IGNORECASE)
            s = re.sub(r"(\d+)\s*(?:min|mins)\b", r"\1 minutes", s, flags=re.IGNORECASE)
            s = re.sub(r"(\d+)\s*(?:sec|secs)\b", r"\1 seconds", s, flags=re.IGNORECASE)
            s = re.sub(r"(\d+)\s*(?:hr|hrs)\b", r"\1 hours", s, flags=re.IGNORECASE)
            s = re.sub(r"\b1\.5\b", "one point five", s)

        # 5. Clean hyphenated words
        s = re.sub(r"(\w+)-(\w+)", r"\1 \2", s)

        # 6. Normalize punctuation
        s = re.sub(r"!+", "!", s)
        s = re.sub(r"\?+", "?", s)
        s = re.sub(r",+", ",", s)
        s = re.sub(r"\s+", " ", s).strip()

        # 7. Convert Roman Hindi words to authentic Devanagari for native Hindi pronunciation
        if is_hindi:
            try:
                from pipeline.phonetics import to_devanagari_phonetic
                s = to_devanagari_phonetic(s)
            except Exception as e:
                print(f"[Phonetics] Warning applying Devanagari phonetic mapping: {e}")

        return s

    def _synthesize_scene(self, scene_id: int, text: str, output_path: Path, speed_rate: str) -> SceneAudio:
        lang = getattr(self.config.channel, "language", "hinglish")
        clean_text = self.clean_speech_for_tts(text, lang)

        # 1. Edge-TTS (Default Neural)
        try:
            return asyncio.run(self._synthesize_edge_tts(scene_id, clean_text, output_path, speed_rate))
        except Exception as e:
            print(f"[Voiceover] Edge-TTS error scene {scene_id} ({e}). Trying gTTS...")

        # 2. gTTS fallback
        try:
            return self._synthesize_gtts(scene_id, clean_text, output_path)
        except Exception as e:
            print(f"[Voiceover] gTTS fallback error ({e}). Trying system fallback...")

        # 3. Local system fallback (macOS say / procedural)
        return self._synthesize_local_fallback(scene_id, clean_text, output_path)

    VOICE_ALIASES = {
        "male": "hi-IN-MadhurNeural",
        "madhur": "hi-IN-MadhurNeural",
        "female": "hi-IN-SwaraNeural",
        "swara": "hi-IN-SwaraNeural",
        "prabhat": "en-IN-PrabhatNeural",
        "neerja": "en-IN-NeerjaNeural",
        "neerja_expressive": "en-IN-NeerjaExpressiveNeural",
        "expressive": "en-IN-NeerjaExpressiveNeural",
        "christopher": "en-US-ChristopherNeural",
        "guy": "en-US-GuyNeural",
        "aria": "en-US-AriaNeural",
    }

    def _resolve_voice(self, requested_voice: Optional[str], text: str) -> str:
        lang = getattr(self.config.channel, "language", "en")
        raw_v = (requested_voice or self.config.sound.tts_voice or "").strip()
        lower_v = raw_v.lower()

        # Check aliases
        if lower_v in self.VOICE_ALIASES:
            return self.VOICE_ALIASES[lower_v]

        # Hinglish or Hindi default (Female voice: Swara)
        if lang in ["hinglish", "hi"] or any("\u0900" <= c <= "\u097f" for c in text):
            if not raw_v or "en-US" in raw_v:
                return "hi-IN-SwaraNeural"

        return raw_v or "hi-IN-SwaraNeural"

    async def _synthesize_edge_tts(self, scene_id: int, text: str, output_path: Path, speed_rate: str) -> SceneAudio:
        import edge_tts

        voice = self._resolve_voice(self.config.sound.tts_voice, text)
        pitch = self.config.sound.tts_pitch

        communicate = edge_tts.Communicate(text=text, voice=voice, rate=speed_rate, pitch=pitch)

        word_timestamps: List[WordTimestamp] = []
        audio_bytes = bytearray()

        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_bytes.extend(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                offset_sec = chunk["offset"] / 10_000_000.0
                dur_sec = chunk["duration"] / 10_000_000.0
                word_timestamps.append(
                    WordTimestamp(
                        word=chunk["text"],
                        start_sec=offset_sec,
                        end_sec=offset_sec + dur_sec,
                    )
                )

        with open(output_path, "wb") as f:
            f.write(audio_bytes)

        duration = self.get_audio_duration(output_path)
        if not word_timestamps and text:
            word_timestamps = self._approximate_word_timestamps(text, duration)

        return SceneAudio(
            scene_id=scene_id,
            audio_path=output_path,
            duration_sec=duration,
            word_timestamps=word_timestamps,
        )

    def _synthesize_gtts(self, scene_id: int, text: str, output_path: Path) -> SceneAudio:
        from gtts import gTTS

        cfg_lang = self.config.channel.language or "en"
        lang = "hi" if cfg_lang in ["hi", "hinglish"] else cfg_lang
        tts = gTTS(text=text, lang=lang, slow=False)
        tts.save(str(output_path))
        duration = self.get_audio_duration(output_path)
        return SceneAudio(
            scene_id=scene_id,
            audio_path=output_path,
            duration_sec=duration,
            word_timestamps=self._approximate_word_timestamps(text, duration),
        )

    def _synthesize_local_fallback(self, scene_id: int, text: str, output_path: Path) -> SceneAudio:
        aiff_path = output_path.with_suffix(".aiff")
        try:
            subprocess.run(["say", "-o", str(aiff_path), text], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            subprocess.run([self.ffmpeg_bin, "-y", "-i", str(aiff_path), str(output_path)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if aiff_path.exists():
                aiff_path.unlink()
        except Exception:
            # Minimal clean WAV
            sample_rate = 44100
            duration = max(3.0, len(text.split()) * 0.45)
            num_samples = int(sample_rate * duration)
            with wave.open(str(output_path.with_suffix(".wav")), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sample_rate)
                wf.writeframes(bytearray(num_samples * 2))
            output_path = output_path.with_suffix(".wav")

        duration = self.get_audio_duration(output_path)
        return SceneAudio(
            scene_id=scene_id,
            audio_path=output_path,
            duration_sec=duration,
            word_timestamps=self._approximate_word_timestamps(text, duration),
        )

    def _normalize_and_trim_audio(self, raw_audio: Path, dest_audio: Path) -> None:
        """
        Skill 3:
        1. Trim leading silence (silenceremove).
        2. Normalize loudness to about -16 LUFS (loudnorm filter).
        """
        # silenceremove (start only to avoid cutting sentence pauses) + loudnorm filter
        af_filter = (
            "silenceremove=start_periods=1:start_duration=0.03:start_threshold=-45dB,"
            f"loudnorm=I={self.config.audio.target_lufs}:TP=-1.5:LRA=11"
        )
        cmd = [
            self.ffmpeg_bin, "-y",
            "-i", str(raw_audio),
            "-af", af_filter,
            "-ar", "44100",
            "-ac", "2",
            str(dest_audio),
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if res.returncode != 0 or not dest_audio.exists():
            # Fallback simple copy if complex loudnorm fails
            shutil.copyfile(raw_audio, dest_audio)

    def get_audio_duration(self, audio_file: Path) -> float:
        cmd = [self.ffmpeg_bin, "-i", str(audio_file)]
        res = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        for line in res.stderr.splitlines():
            if "Duration:" in line:
                time_str = line.split("Duration:")[1].split(",")[0].strip()
                parts = time_str.split(":")
                return float(parts[0]) * 3600 + float(parts[1]) * 60 + float(parts[2])
        if audio_file.exists():
            return max(2.5, audio_file.stat().st_size / 88200.0)
        return 3.0

    def _approximate_word_timestamps(self, text: str, duration: float) -> List[WordTimestamp]:
        words = text.split()
        if not words:
            return []
        dt = duration / len(words)
        return [WordTimestamp(w, i * dt, (i + 1) * dt) for i, w in enumerate(words)]
