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
from typing import Any, Dict, List, Optional, Tuple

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
            else getattr(self.config.audio, "tts_speed_long", "+8%")
        )
        if not configured:
            return "+18%" if is_short else "+8%"

        s = str(configured).strip()
        if "%" in s:
            return s if s.startswith(("+", "-")) else f"+{s}"

        try:
            val = float(s)
            pct = int(round((val - 1.0) * 100))
            return f"+{pct}%" if pct >= 0 else f"{pct}%"
        except ValueError:
            return "+18%" if is_short else "+8%"

    def generate_scene_voiceovers(
        self,
        scenes: List[Any],
        output_dir: Path,
        format_type: str = "shorts",
    ) -> List[SceneAudio]:
        """
        Generates, trims, and LUFS-normalizes audio for each scene.
        Preserves exact Edge-TTS WordBoundary timestamps synchronized to trimmed WAV duration.
        """
        output_dir.mkdir(parents=True, exist_ok=True)
        results: List[SceneAudio] = []

        speed_rate = self._resolve_speed(format_type)
        is_short = format_type.lower() == "shorts"
        tempo = float(getattr(self.config.audio, "tts_tempo_shorts", 1.25)) if is_short else 1.0

        for scene in scenes:
            scene_id = scene.id if hasattr(scene, "id") else getattr(scene, "scene_id", 1)
            caption_raw = (getattr(scene, "caption_text", None) or getattr(scene, "narration", None) or "").strip()
            tts_raw = (getattr(scene, "tts_text", None) or getattr(scene, "spoken_text", None) or "").strip()
            raw_audio = output_dir / f"raw_scene_{scene_id}.mp3"
            norm_audio = output_dir / f"scene_{scene_id}.wav"

            print(f"[Voiceover] Synthesizing scene {scene_id} ({len(caption_raw)} chars, speed={speed_rate}, tempo={tempo:.2f}x)...")
            scene_audio = self._synthesize_scene(
                scene_id,
                caption_raw,
                raw_audio,
                speed_rate,
                tts_text=tts_raw or None,
            )

            # Determine exact deterministic trim window from real WordBoundary events
            raw_dur = self.get_audio_duration(raw_audio)
            trim_start = 0.0
            trim_end = raw_dur
            has_exact_wb = bool(scene_audio.word_timestamps)

            if has_exact_wb:
                first_start = scene_audio.word_timestamps[0].start_sec
                last_end = scene_audio.word_timestamps[-1].end_sec
                trim_start = max(0.0, first_start - 0.02)
                trim_end = min(raw_dur, last_end + 0.06)

            # Skill 3: Trim silence, apply pitch-preserving fast tempo, and normalize to -16 LUFS
            self._normalize_and_trim_audio(
                raw_audio,
                norm_audio,
                trim_start=trim_start if has_exact_wb else None,
                trim_end=trim_end if has_exact_wb else None,
                atempo=tempo,
            )
            actual_duration = self.get_audio_duration(norm_audio)
            scene_audio.audio_path = norm_audio
            scene_audio.duration_sec = actual_duration

            if has_exact_wb:
                expected_dur = max(0.05, trim_end - trim_start)
                scale = actual_duration / expected_dur if abs(actual_duration - expected_dur) > 0.02 else 1.0
                shifted: List[WordTimestamp] = []
                for wt in scene_audio.word_timestamps:
                    s_t = max(0.0, (wt.start_sec - trim_start) * scale)
                    e_t = min(actual_duration, max(s_t + 0.05, (wt.end_sec - trim_start) * scale))
                    shifted.append(WordTimestamp(word=wt.word, start_sec=s_t, end_sec=e_t))
                scene_audio.word_timestamps = shifted
            else:
                scene_audio.word_timestamps = self._approximate_word_timestamps(caption_raw, actual_duration)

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

        # 7. Convert Roman Hinglish words to authentic Devanagari for native Hindi pronunciation
        if is_hindi:
            try:
                from pipeline.phonetics import to_devanagari_phonetic
                s = to_devanagari_phonetic(s, transliterate_english=(lang == "hinglish"))
            except Exception as e:
                print(f"[Phonetics] Warning applying Devanagari phonetic mapping: {e}")

        return s

    def prepare_speech_with_word_map(
        self,
        text: str,
        lang: str = "hinglish",
        tts_text: Optional[str] = None,
    ) -> Tuple[str, List[str], List[int]]:
        """
        Prepares native Devanagari spoken text (`tts_text` or phonetically mapped caption)
        while preserving exact alignment back to clean Romanized display words (`caption_text`)
        for live karaoke subtitles.
        Returns: (spoken_text, display_words, spoken_token_to_display_idx)
        """
        raw_words = text.split()
        display_words: List[str] = []
        spoken_parts: List[str] = []
        token_to_display: List[int] = []

        for w in raw_words:
            # Strip structural markdown characters from display caption word
            w_disp = re.sub(r"[*_#~`\[\]()]", "", w).strip()
            if not w_disp or not re.search(r"[\w\u0900-\u097f]", w_disp):
                # Standalone separator like '-' or '—' -> keep pause in speech, don't create empty caption word
                if spoken_parts:
                    spoken_parts[-1] = spoken_parts[-1].rstrip(",.!?") + ","
                continue

            disp_idx = len(display_words)
            display_words.append(w_disp)

            if not tts_text:
                spoken_piece = self.clean_speech_for_tts(w_disp, lang)
                if not spoken_piece:
                    continue
                spoken_parts.append(spoken_piece)
                sub_tokens = re.findall(r"[\w\u0900-\u097f]+", spoken_piece)
                n_toks = max(1, len(sub_tokens))
                token_to_display.extend([disp_idx] * n_toks)

        if tts_text:
            spoken_text = self.clean_speech_for_tts(tts_text, lang)
            spoken_tokens = re.findall(r"[\w\u0900-\u097f]+", spoken_text)
            n_toks = len(spoken_tokens)
            n_disp = len(display_words)
            if n_disp > 0 and n_toks > 0:
                if n_toks == n_disp:
                    token_to_display = list(range(n_disp))
                else:
                    token_to_display = [min(n_disp - 1, int(i * n_disp / n_toks)) for i in range(n_toks)]
            return spoken_text, display_words, token_to_display

        spoken_text = re.sub(r"\s+", " ", " ".join(spoken_parts)).strip()
        return spoken_text, display_words, token_to_display

    @staticmethod
    def _align_wb_to_display(
        display_words: List[str],
        token_to_display: List[int],
        wb_events: List[WordTimestamp],
    ) -> List[WordTimestamp]:
        """Maps raw Edge-TTS WordBoundary events back onto Roman display words."""
        if not display_words or not wb_events:
            return []

        n_disp = len(display_words)
        n_tok = len(token_to_display)
        n_wb = len(wb_events)

        starts: Dict[int, float] = {}
        ends: Dict[int, float] = {}

        for wb_idx, wb in enumerate(wb_events):
            if n_wb == n_tok:
                d_idx = token_to_display[wb_idx]
            else:
                # Monotonic token-to-display projection preserving exact WordBoundary timeline
                mapped_tok = min(n_tok - 1, int(wb_idx * n_tok / max(1, n_wb)))
                d_idx = token_to_display[mapped_tok]

            if d_idx not in starts:
                starts[d_idx] = wb.start_sec
            ends[d_idx] = max(ends.get(d_idx, wb.end_sec), wb.end_sec)

        # Ensure every display word has valid monotonic timestamps
        aligned: List[WordTimestamp] = []
        last_t = wb_events[0].start_sec
        for i, w in enumerate(display_words):
            if i in starts:
                s_t = max(last_t, starts[i]) if aligned and starts[i] < last_t else starts[i]
                e_t = max(s_t + 0.04, ends[i])
            else:
                # Rare unmapped word: interpolate before next mapped word
                next_start = None
                for j in range(i + 1, n_disp):
                    if j in starts:
                        next_start = starts[j]
                        break
                s_t = last_t
                e_t = max(s_t + 0.06, next_start if next_start is not None else s_t + 0.15)
            aligned.append(WordTimestamp(word=w, start_sec=s_t, end_sec=e_t))
            last_t = e_t

        return aligned

    def _synthesize_scene(
        self,
        scene_id: int,
        text: str,
        output_path: Path,
        speed_rate: str,
        tts_text: Optional[str] = None,
    ) -> SceneAudio:
        lang = getattr(self.config.channel, "language", "hinglish")
        spoken_text, display_words, token_to_display = self.prepare_speech_with_word_map(
            text, lang, tts_text=tts_text
        )
        if not spoken_text:
            spoken_text = self.clean_speech_for_tts(tts_text or text, lang)
            display_words = text.split()
            token_to_display = list(range(len(display_words)))

        # 1. Edge-TTS (Default Neural, retry once on transient failure)
        for attempt in range(2):
            try:
                return asyncio.run(
                    self._synthesize_edge_tts(
                        scene_id=scene_id,
                        spoken_text=spoken_text,
                        display_words=display_words,
                        token_to_display=token_to_display,
                        output_path=output_path,
                        speed_rate=speed_rate,
                    )
                )
            except Exception as e:
                print(f"[Voiceover] Edge-TTS attempt {attempt + 1} error scene {scene_id} ({e}).")

        # 2. gTTS fallback
        try:
            return self._synthesize_gtts(scene_id, text, spoken_text, output_path)
        except Exception as e:
            print(f"[Voiceover] gTTS fallback error ({e}). Trying system fallback...")

        # 3. Local system fallback (macOS say / procedural)
        return self._synthesize_local_fallback(scene_id, text, output_path)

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

    async def _synthesize_edge_tts(
        self,
        scene_id: int,
        spoken_text: str,
        display_words: List[str],
        token_to_display: List[int],
        output_path: Path,
        speed_rate: str,
    ) -> SceneAudio:
        import edge_tts

        voice = self._resolve_voice(self.config.sound.tts_voice, spoken_text)
        pitch = self.config.sound.tts_pitch

        communicate = edge_tts.Communicate(
            text=spoken_text,
            voice=voice,
            rate=speed_rate,
            pitch=pitch,
            boundary="WordBoundary",
        )

        raw_wb: List[WordTimestamp] = []
        audio_bytes = bytearray()

        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_bytes.extend(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                offset_sec = chunk["offset"] / 10_000_000.0
                dur_sec = chunk["duration"] / 10_000_000.0
                raw_wb.append(
                    WordTimestamp(
                        word=chunk["text"],
                        start_sec=offset_sec,
                        end_sec=offset_sec + dur_sec,
                    )
                )

        with open(output_path, "wb") as f:
            f.write(audio_bytes)

        duration = self.get_audio_duration(output_path)
        aligned_wb = self._align_wb_to_display(display_words, token_to_display, raw_wb)

        return SceneAudio(
            scene_id=scene_id,
            audio_path=output_path,
            duration_sec=duration,
            word_timestamps=aligned_wb,
        )

    def _synthesize_gtts(self, scene_id: int, raw_text: str, spoken_text: str, output_path: Path) -> SceneAudio:
        from gtts import gTTS

        cfg_lang = self.config.channel.language or "en"
        lang = "hi" if cfg_lang in ["hi", "hinglish"] else cfg_lang
        tts = gTTS(text=spoken_text, lang=lang, slow=False)
        tts.save(str(output_path))
        duration = self.get_audio_duration(output_path)
        return SceneAudio(
            scene_id=scene_id,
            audio_path=output_path,
            duration_sec=duration,
            word_timestamps=self._approximate_word_timestamps(raw_text, duration),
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

    def _normalize_and_trim_audio(
        self,
        raw_audio: Path,
        dest_audio: Path,
        trim_start: Optional[float] = None,
        trim_end: Optional[float] = None,
        atempo: float = 1.0,
    ) -> None:
        """
        Skill 3:
        1. Trim exact leading and trailing silence synchronized to WordBoundary timing.
        2. Apply pitch-preserving FFmpeg atempo speedup for snappy Shorts delivery.
        3. Normalize loudness to about -16 LUFS (loudnorm filter).
        """
        tempo_chain = f"atempo={min(2.0, max(0.5, atempo)):.3f}," if abs(atempo - 1.0) > 0.02 else ""
        loudnorm_filter = f"loudnorm=I={self.config.audio.target_lufs}:TP=-1.5:LRA=11"

        if trim_start is not None and trim_end is not None and trim_end > trim_start + 0.1:
            cmd = [
                self.ffmpeg_bin, "-y",
                "-ss", f"{trim_start:.4f}",
                "-to", f"{trim_end:.4f}",
                "-i", str(raw_audio),
                "-af", f"{tempo_chain}{loudnorm_filter}",
                "-ar", "44100",
                "-ac", "2",
                str(dest_audio),
            ]
        else:
            af_filter = (
                "silenceremove=start_periods=1:start_duration=0.03:start_threshold=-45dB,"
                f"{tempo_chain}{loudnorm_filter}"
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
        """Fallback proportional weighting by syllable length & punctuation pauses."""
        words = [w for w in text.split() if re.search(r"[\w\u0900-\u097f]", w)]
        if not words:
            return []
        weights: List[float] = []
        for w in words:
            base = max(2.0, float(len(re.sub(r"[^\w\u0900-\u097f]", "", w))))
            pause = 2.5 if w.endswith((",", ";", ":")) else (4.0 if w.endswith((".", "!", "?")) else 0.0)
            weights.append(base + pause)
        total_w = sum(weights)
        t = 0.0
        out: List[WordTimestamp] = []
        for w, wt in zip(words, weights):
            dt = duration * (wt / total_w)
            out.append(WordTimestamp(w, t, t + dt))
            t += dt
        return out
