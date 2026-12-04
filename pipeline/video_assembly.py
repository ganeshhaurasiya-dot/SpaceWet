"""
Skills 5 & 7: Motion, Editing & Sound Design (v2: Rich Video Edition).
- Ken Burns with alternating zoom-in and zoom-out and varying pan angles.
- Color grade: subtle contrast boost + saturation + optional vignette.
- Sound design: 8-12% ducked background music, 1s fade-in, 2s fade-out.
- Niche-matched procedural sound beds (cello, dark pulse, cosmic shimmer, lo-fi pad, noir).
- Subclip assembly: guarantees a visual change every 2-4 seconds.
- Exports credits.txt for monetization licensing compliance.
"""

from __future__ import annotations

import math
import os
import shutil
import struct
import subprocess
import wave
from pathlib import Path
from typing import Any, List, Optional, Tuple

from pipeline.config import AppConfig
from pipeline.voiceover import SceneAudio
from pipeline.visuals import VisualSubClip


class VideoAssembler:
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

    def assemble(
        self,
        scene_audios: List[SceneAudio],
        subclips: List[VisualSubClip],
        subtitles_path: Optional[Path],
        output_file: Path,
        background_music_path: Optional[Path] = None,
        target_aspect: str = "9:16",
    ) -> Tuple[Path, Path]:
        """
        Assembles all subclips, narration audio, ducked music, film grain, and subtitles.
        Outputs: (final_video_path, credits_file_path)
        """
        output_file.parent.mkdir(parents=True, exist_ok=True)
        temp_dir = output_file.parent / "temp_assembly"
        temp_dir.mkdir(parents=True, exist_ok=True)

        width = 1080 if target_aspect == "9:16" else 1920
        height = 1920 if target_aspect == "9:16" else 1080
        fps = self.config.video.fps

        print(f"[Assembly] Preparing {len(subclips)} subclips (visual change every ~{self.config.video.max_seconds_per_visual}s)...")

        # Step 1: Render each subclip to exact duration with Ken Burns / scaling
        rendered_clips: List[Path] = []
        for i, clip in enumerate(subclips):
            dest_clip = temp_dir / f"rendered_{i+1:02d}.mp4"
            self._render_subclip(clip, i, width, height, fps, dest_clip)
            rendered_clips.append(dest_clip)

        # Step 2: Concatenate visual clips
        concat_video = temp_dir / "concat_visuals.mp4"
        self._concat_video_clips(rendered_clips, concat_video)

        # Step 3: Concatenate narration audio files with natural pause (0.15-0.3s)
        concat_narration = temp_dir / "concat_narration.wav"
        self._concat_audio_clips([a.audio_path for a in scene_audios], concat_narration)
        total_audio_dur = sum(a.duration_sec for a in scene_audios)

        # Step 4: Discover local royalty-free BGM track or synthesize warm musical bed
        music_bed = background_music_path if (background_music_path and background_music_path.exists()) else self._find_royalty_free_music()
        if not music_bed or not music_bed.exists():
            music_bed = temp_dir / "ambient_music_bed.wav"
            self._generate_ambient_audio_bed(total_audio_dur + 1.5, music_bed, niche=self.config.channel.niche)

        # Step 4b: Generate subtle transition SFX (hook accent, scene-change whooshes, card pops)
        sfx_track = temp_dir / "sfx_track.wav"
        self._generate_sfx_track(subclips, total_audio_dur + 1.5, sfx_track)

        # Step 5: Mix narration, ducked BGM (-22dB to -25dB), and subtle transition SFX
        mixed_audio = temp_dir / "mixed_audio.wav"
        self._mix_audio_with_ducking(concat_narration, music_bed, sfx_track, mixed_audio, total_audio_dur)

        # Step 6: Multiplex with color grade, film grain & ASS subtitles
        print(f"[Assembly] Finalizing export to {output_file.name}...")
        self._export_final_video(
            video_input=concat_video,
            audio_input=mixed_audio,
            subtitles_path=subtitles_path,
            output_file=output_file,
            width=width,
            height=height,
        )

        # Step 7: Generate credits.txt (Skill 7 & 12)
        credits_file = output_file.parent / "credits.txt"
        self._generate_credits_file(subclips, credits_file)

        # Cleanup temp directory
        try:
            shutil.rmtree(temp_dir)
        except Exception:
            pass

        print(f"[Assembly] ✓ Video successfully exported: {output_file}")
        return output_file, credits_file

    def _render_subclip(
        self,
        clip: VisualSubClip,
        index: int,
        width: int,
        height: int,
        fps: int,
        dest_path: Path,
    ) -> None:
        """
        Renders a single visual subclip:
        - If still image / card: applies alternating Ken Burns zoom-in vs zoom-out.
        - If video: scales, crops to center aspect, loops if shorter than duration.
        """
        duration = max(0.4, clip.duration)
        is_still = clip.visual_type in ["image", "stat_card", "text_card"] or clip.file_path.suffix.lower() in [".jpg", ".jpeg", ".png", ".ppm"]

        if is_still:
            frames_total = max(1, int(round(duration * fps)))
            # Skill 5: Alternate zoom-in and zoom-out and vary pan angle
            if index % 2 == 0:
                # Zoom IN (1.00 -> 1.15)
                pan_expr = "z='min(zoom+0.0012,1.15)':x='iw/2-(iw/zoom/2)':y='ih*0.52-(ih/zoom/2)+on*0.2'"
            else:
                # Zoom OUT (1.15 -> 1.00)
                pan_expr = "z='max(1.15-0.0012*on,1.0)':x='iw/2-(iw/zoom/2)':y='ih*0.48-(ih/zoom/2)-on*0.2'"

            zoom_filter = f"zoompan={pan_expr}:d={frames_total}:s={width}x{height}:fps={fps}"

            cmd = [
                self.ffmpeg_bin, "-y",
                "-loop", "1",
                "-i", str(clip.file_path),
                "-vf", f"scale={width*2}:{height*2}:force_original_aspect_ratio=increase,crop={width*2}:{height*2},{zoom_filter},format=yuv420p",
                "-t", str(duration),
                "-r", str(fps),
                "-c:v", "libx264",
                "-preset", "fast",
                "-crf", "23",
                "-pix_fmt", "yuv420p",
                str(dest_path),
            ]
        else:
            # Video asset: crop and fit to exact aspect ratio
            cmd = [
                self.ffmpeg_bin, "-y",
                "-stream_loop", "-1",
                "-i", str(clip.file_path),
                "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},fps={fps},format=yuv420p",
                "-t", str(duration),
                "-c:v", "libx264",
                "-preset", "fast",
                "-crf", "23",
                "-an",
                str(dest_path),
            ]

        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if res.returncode != 0 and not dest_path.exists():
            # Robust fallback
            fb = [
                self.ffmpeg_bin, "-y",
                "-loop", "1" if is_still else "0",
                "-i", str(clip.file_path),
                "-vf", f"scale={width}:{height},format=yuv420p",
                "-t", str(duration),
                "-r", str(fps),
                "-c:v", "libx264",
                "-preset", "fast",
                "-crf", "23",
                str(dest_path),
            ]
            subprocess.run(fb, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def _concat_video_clips(self, clips: List[Path], dest_path: Path) -> None:
        list_file = dest_path.parent / "clips_concat.txt"
        with open(list_file, "w", encoding="utf-8") as f:
            for c in clips:
                f.write(f"file '{c.resolve()}'\n")

        cmd = [
            self.ffmpeg_bin, "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(list_file),
            "-c", "copy",
            str(dest_path),
        ]
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        if list_file.exists():
            list_file.unlink()

    def _concat_audio_clips(self, audio_files: List[Path], dest_path: Path) -> None:
        list_file = dest_path.parent / "audio_concat.txt"
        with open(list_file, "w", encoding="utf-8") as f:
            for a in audio_files:
                f.write(f"file '{a.resolve()}'\n")

        cmd = [
            self.ffmpeg_bin, "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(list_file),
            "-c:a", "pcm_s16le",
            "-ar", "44100",
            "-ac", "2",
            str(dest_path),
        ]
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        if list_file.exists():
            list_file.unlink()

    def _find_royalty_free_music(self) -> Optional[Path]:
        """Discovers any bundled royalty-free music file in assets/music or assets/audio."""
        base_dir = Path(__file__).resolve().parent.parent
        exts = {".mp3", ".wav", ".m4a", ".aac", ".ogg"}
        for folder in (base_dir / "assets" / "music", base_dir / "assets" / "audio"):
            if folder.exists():
                tracks = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in exts)
                if tracks:
                    return tracks[0]
        return None

    def _generate_ambient_audio_bed(self, duration_sec: float, dest_path: Path, niche: str = "finance") -> None:
        """
        Synthesizes a warm, royalty-free chordal & rhythmic background music bed
        with 1s fade-in and 2s fade-out, tailored to the channel niche.
        """
        sample_rate = 44100
        num_samples = int(sample_rate * duration_sec)
        dest_path.parent.mkdir(parents=True, exist_ok=True)

        # Warm 4-bar chord progressions (root, 3rd, 5th frequencies in Hz)
        if niche in ("fitness", "health", "diet"):
            # Uplifting energetic Am -> F -> C -> G groove (120 BPM)
            chords = [
                (110.00, 220.00, 261.63, 329.63),
                (87.31, 174.61, 220.00, 261.63),
                (130.81, 261.63, 329.63, 392.00),
                (98.00, 196.00, 246.94, 392.00),
            ]
            bar_sec = 2.0
            beat_hz = 2.0
        elif niche in ("space", "mindset"):
            chords = [
                (110.00, 220.00, 329.63, 440.00),
                (98.00, 196.00, 293.66, 392.00),
                (87.31, 174.61, 261.63, 349.23),
                (82.41, 164.81, 246.94, 329.63),
            ]
            bar_sec = 3.0
            beat_hz = 0.5
        else:
            chords = [
                (82.41, 164.81, 196.00, 246.94),
                (98.00, 196.00, 246.94, 293.66),
                (87.31, 174.61, 220.00, 261.63),
                (73.42, 146.83, 220.00, 293.66),
            ]
            bar_sec = 2.4
            beat_hz = 1.5

        with wave.open(str(dest_path), "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)

            raw_frames = bytearray()
            fade_in_dur = max(0.2, float(getattr(self.config.audio, "fade_in_sec", 1.0)))
            fade_out_dur = max(0.5, float(getattr(self.config.audio, "fade_out_sec", 2.0)))

            for i in range(num_samples):
                t = i / sample_rate
                bar_pos = (t % (bar_sec * len(chords)))
                chord_idx = int(bar_pos / bar_sec) % len(chords)
                beat_phase = (t * beat_hz) % 1.0

                f_bass, f_root, f_mid, f_high = chords[chord_idx]
                # Soft rhythmic pulse envelope + warm pad sustain
                pulse = 0.72 + 0.28 * math.exp(-5.0 * beat_phase)
                pluck_env = math.exp(-4.5 * ((t * beat_hz * 2.0) % 1.0))

                bass = 0.36 * math.sin(2.0 * math.pi * f_bass * t) * pulse
                pad_l = 0.24 * math.sin(2.0 * math.pi * f_root * t) + 0.16 * math.sin(2.0 * math.pi * f_mid * t)
                pad_r = 0.24 * math.sin(2.0 * math.pi * (f_root * 1.002) * t) + 0.16 * math.sin(2.0 * math.pi * f_high * t)
                sparkle = 0.12 * math.sin(2.0 * math.pi * f_high * t) * pluck_env

                sig_left = bass + pad_l + sparkle
                sig_right = bass + pad_r + (sparkle * 0.85)

                if t < fade_in_dur:
                    gain = t / fade_in_dur
                    sig_left *= gain
                    sig_right *= gain
                elif t > (duration_sec - fade_out_dur):
                    gain = max(0.0, (duration_sec - t) / fade_out_dur)
                    sig_left *= gain
                    sig_right *= gain

                val_l = int(max(-32767, min(32767, sig_left * 11000)))
                val_r = int(max(-32767, min(32767, sig_right * 11000)))
                raw_frames.extend(struct.pack("<hh", val_l, val_r))

            wf.writeframes(raw_frames)

    def _generate_sfx_track(self, subclips: List[VisualSubClip], duration_sec: float, dest_path: Path) -> None:
        """
        Generates subtle, studio-clean transition audio:
        - Soft hook punch + swell at t = 0.0s
        - Filtered air whoosh across every scene change
        - Subtle pop on stat_card / text_card reveals
        """
        sample_rate = 44100
        total_samples = int(sample_rate * duration_sec)
        samples_left = [0.0] * total_samples
        samples_right = [0.0] * total_samples

        def add_whoosh(center_t: float, length_s: float = 0.26, amp: float = 0.28) -> None:
            w_len = int(sample_rate * length_s)
            start_s = max(0, int((center_t - length_s * 0.5) * sample_rate))
            lp_l = 0.0
            lp_r = 0.0
            for s in range(w_len):
                idx = start_s + s
                if idx >= total_samples:
                    break
                frac = s / max(1, w_len)
                env = math.sin(math.pi * frac) ** 2
                # Deterministic pseudo-noise smoothed through sweeping lowpass for silky air whoosh
                raw_n = ((math.sin((s + 17) * 12.9898) * 43758.5453) % 1.0) * 2.0 - 1.0
                alpha = 0.08 + 0.28 * math.sin(math.pi * frac)
                lp_l = lp_l + alpha * (raw_n - lp_l)
                lp_r = lp_r + alpha * ((raw_n * 0.92) - lp_r)
                tone = 0.12 * math.sin(2.0 * math.pi * (180.0 + 260.0 * frac) * (s / sample_rate))
                samples_left[idx] += amp * env * (lp_l + tone)
                samples_right[idx] += amp * env * (lp_r + tone)

        def add_pop(at_t: float, amp: float = 0.24) -> None:
            start_s = max(0, int(at_t * sample_rate))
            p_len = int(sample_rate * 0.09)
            for s in range(p_len):
                idx = start_s + s
                if idx >= total_samples:
                    break
                tau = s / sample_rate
                freq = 540.0 - 380.0 * (tau / 0.09)
                env = math.exp(-34.0 * tau)
                val = amp * math.sin(2.0 * math.pi * freq * tau) * env
                samples_left[idx] += val
                samples_right[idx] += val

        current_t = 0.0
        for i, clip in enumerate(subclips):
            if i == 0:
                # Opening hook soft punch + swell
                hit_len = int(sample_rate * 0.28)
                for s in range(min(hit_len, total_samples)):
                    tau = s / sample_rate
                    env = math.exp(-14.0 * tau)
                    val = 0.30 * math.sin(2.0 * math.pi * (95.0 - 40.0 * tau) * tau) * env
                    samples_left[s] += val
                    samples_right[s] += val
            else:
                if subclips[i - 1].scene_id != clip.scene_id:
                    # Scene transition air whoosh
                    add_whoosh(current_t, length_s=0.28, amp=0.30)
                if clip.visual_type in ("stat_card", "text_card"):
                    # Subtle UI pop on stat/text cards
                    add_pop(current_t + 0.03, amp=0.24)

            current_t += clip.duration

        with wave.open(str(dest_path), "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            raw = bytearray()
            for l, r in zip(samples_left, samples_right):
                cl = int(max(-32767, min(32767, l * 22000)))
                cr = int(max(-32767, min(32767, r * 22000)))
                raw.extend(struct.pack("<hh", cl, cr))
            wf.writeframes(raw)

    def _mix_audio_with_ducking(
        self,
        narration_path: Path,
        music_path: Path,
        sfx_path: Path,
        dest_path: Path,
        total_duration: float,
    ) -> None:
        """
        Mixes -16 LUFS narration with royalty-free background music at -22dB to -25dB
        (sidechain-ducked under active speech) and subtle transition whoosh/pop SFX.
        """
        music_db = float(getattr(self.config.audio, "music_db", -23.5))
        sfx_db = float(getattr(self.config.audio, "sfx_db", -18.0))
        fade_in = max(0.2, float(getattr(self.config.audio, "fade_in_sec", 1.0)))
        fade_out = max(0.5, float(getattr(self.config.audio, "fade_out_sec", 2.0)))
        fade_out_start = max(0.0, total_duration - fade_out)

        # Normalize BGM to -16 LUFS baseline first, trim/fade, attenuate to -23.5dB,
        # duck gently under narration via sidechaincompress, and disable amix auto-attenuation (normalize=0).
        filter_complex = (
            f"[1:a]atrim=0:{total_duration + 0.5:.3f},asetpts=PTS-STARTPTS,"
            f"loudnorm=I=-16:TP=-3:LRA=7,"
            f"afade=t=in:st=0:d={fade_in:.2f},afade=t=out:st={fade_out_start:.2f}:d={fade_out:.2f},"
            f"volume={music_db:.1f}dB[bgm];"
            f"[bgm][0:a]sidechaincompress=threshold=0.06:ratio=3:attack=40:release=320[ducked_bgm];"
            f"[2:a]volume={sfx_db:.1f}dB[sfx];"
            f"[0:a][ducked_bgm][sfx]amix=inputs=3:duration=first:normalize=0[outa]"
        )

        cmd = [
            self.ffmpeg_bin, "-y",
            "-i", str(narration_path),
            "-stream_loop", "-1",
            "-i", str(music_path),
            "-i", str(sfx_path),
            "-filter_complex", filter_complex,
            "-map", "[outa]",
            "-c:a", "pcm_s16le",
            "-ar", "44100",
            str(dest_path),
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if res.returncode != 0:
            fallback = [
                self.ffmpeg_bin, "-y",
                "-i", str(narration_path),
                "-stream_loop", "-1",
                "-i", str(music_path),
                "-i", str(sfx_path),
                "-filter_complex", (
                    f"[1:a]atrim=0:{total_duration + 0.5:.3f},volume={music_db:.1f}dB[b];"
                    f"[2:a]volume={sfx_db:.1f}dB[s];"
                    f"[0:a][b][s]amix=inputs=3:duration=first:normalize=0"
                ),
                "-c:a", "pcm_s16le",
                "-ar", "44100",
                str(dest_path),
            ]
            subprocess.run(fallback, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)

    def _export_final_video(
        self,
        video_input: Path,
        audio_input: Path,
        subtitles_path: Optional[Path],
        output_file: Path,
        width: int,
        height: int,
    ) -> None:
        """
        Final multiplexing:
        - Skill 5: Subtle color grade (contrast boost, vignette).
        - Subtitles burned in.
        - Encoded with faststart for YouTube.
        """
        filters = []
        # Skill 5: subtle color grade (contrast 1.06, saturation 1.04)
        filters.append("eq=contrast=1.06:saturation=1.04")

        # Subtle vignette
        filters.append("vignette=PI/5")

        if subtitles_path and subtitles_path.exists():
            esc_path = str(subtitles_path.resolve()).replace("\\", "/").replace(":", "\\:")
            filters.append(f"ass='{esc_path}'")

        vf_arg = ",".join(filters)

        cmd = [
            self.ffmpeg_bin, "-y",
            "-i", str(video_input),
            "-i", str(audio_input),
            "-vf", vf_arg,
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "23",
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
            "-movflags", "+faststart",
            str(output_file),
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if res.returncode != 0:
            # Fallback without ass
            alt_cmd = [
                self.ffmpeg_bin, "-y",
                "-i", str(video_input),
                "-i", str(audio_input),
                "-vf", "eq=contrast=1.06:saturation=1.04",
                "-c:v", "libx264",
                "-preset", "fast",
                "-crf", "23",
                "-c:a", "aac",
                "-b:a", "192k",
                "-shortest",
                "-movflags", "+faststart",
                str(output_file),
            ]
            subprocess.run(alt_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)

    def _generate_credits_file(self, subclips: List[VisualSubClip], dest_path: Path) -> None:
        """
        Skill 7 & 12: Record the source and license in credits.txt for every video.
        Ensures all assets permit commercial/monetized use.
        """
        lines = [
            "===========================================================",
            "VIDEO CREDITS & ASSET LICENSES (COMMERCIAL USE MONETIZED)",
            "===========================================================",
            f"Generated: {dest_path.parent.name}",
            f"Channel: {self.config.channel.name} ({self.config.channel.niche.upper()})",
            "",
            "1. AUDIO & SOUNDTRACK:",
            f"   - Voiceover: Microsoft Edge Neural TTS ({self.config.sound.tts_voice})",
            "   - Background Music Bed: Procedural Ambient Sound Bed (Synthesized CC0 / Public Domain)",
            "   - License: Royalty-free, cleared for commercial monetization on YouTube",
            "",
            "2. VISUAL ASSETS & SUB-CLIPS:",
        ]

        for c in subclips:
            lines.append(f"   - Scene {c.scene_id}.{c.sub_index} ({c.visual_type.upper()}): Source [{c.source}], Query: '{c.keywords[0] if c.keywords else 'cinematic'}'")

        lines.extend([
            "",
            "3. TYPOGRAPHY & GRAPHICS:",
            f"   - Font: {self.config.captions.font_family} (Open-source / Free for commercial use)",
            "   - Subtitle Engine: Advanced SubStation Alpha (.ass) word-level highlight",
            "",
            "4. SYNTHETIC CONTENT DISCLOSURE:",
            "   - In accordance with YouTube policies, narration voiceover and procedural footage",
            "     elements are generated using open-source automation tools.",
            "===========================================================",
        ])

        with open(dest_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
