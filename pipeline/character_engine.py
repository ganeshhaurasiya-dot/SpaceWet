"""
Character Presenter Engine (Skill: Talking Character & Viral Presenter).
Generates an expressive, audio-reactive talking presenter video from a character portrait.

Features:
- Audio-reactive jaw drop and lip-sync driven by audio amplitude/energy envelope.
- Natural micro-movements: breathing oscillation, subtle head tilt, and periodic eye-blink.
- Presenter HUD badge ("🔥 COACH MARCUS | Functional Longevity").
- Multiple presentation layouts:
    * 'full': Full-screen character presenter with cinematic vignette.
    * 'pip': Character in an illuminated glassmorphic circular/rounded PIP badge while B-roll/graphic plays.
    * 'split': Side-by-side layout (data/graphic on one side, active presenter on the other).
"""

from __future__ import annotations

import math
import wave
from pathlib import Path
from typing import List, Optional, Tuple

import imageio
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont


AVATAR_PROFILES = {
    "marcus": {
        "file": "coach_marcus.jpg",
        "name": "COACH MARCUS",
        "role": "Functional Health Coach",
        "mouth_ratio": 0.422,
        "eye_ratio": 0.355,
        "accent_color": (255, 120, 30),
    },
    "maya": {
        "file": "coach_maya.jpg",
        "name": "COACH MAYA",
        "role": "Elite Fitness & Mobility",
        "mouth_ratio": 0.358,
        "eye_ratio": 0.295,
        "accent_color": (255, 60, 120),
    },
    "julian": {
        "file": "dr_julian.jpg",
        "name": "DR. JULIAN",
        "role": "Astrophysics & Frontier Science",
        "mouth_ratio": 0.364,
        "eye_ratio": 0.300,
        "accent_color": (0, 210, 255),
    },
    "david": {
        "file": "analyst_david.jpg",
        "name": "DAVID VANCE",
        "role": "Senior Market Strategist",
        "mouth_ratio": 0.422,
        "eye_ratio": 0.355,
        "accent_color": (255, 215, 0),
    },
}


class CharacterPresenter:
    def __init__(self, character_image_path: Path, avatar_key: str = "marcus"):
        self.char_img_path = Path(character_image_path)
        self.avatar_key = avatar_key.lower()
        self.profile = AVATAR_PROFILES.get(self.avatar_key, AVATAR_PROFILES["marcus"])

        if not self.char_img_path.exists():
            raise FileNotFoundError(f"Character image not found: {character_image_path}")
        self.base_portrait = Image.open(self.char_img_path).convert("RGB")

    def _extract_audio_envelope(self, wav_path: Path, fps: int = 30) -> np.ndarray:
        """Extracts RMS amplitude per video frame from a WAV audio file."""
        try:
            with wave.open(str(wav_path), "rb") as wf:
                sample_rate = wf.getframerate()
                n_channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                n_frames = wf.getnframes()
                raw_bytes = wf.readframes(n_frames)

            # Convert to numpy array
            dtype = np.int16 if sampwidth == 2 else np.int32
            audio_data = np.frombuffer(raw_bytes, dtype=dtype)
            if n_channels > 1:
                audio_data = audio_data.reshape(-1, n_channels).mean(axis=1)

            audio_data = audio_data.astype(np.float32) / (32768.0 if sampwidth == 2 else 2147483648.0)

            samples_per_frame = int(sample_rate / fps)
            num_video_frames = max(1, int(len(audio_data) / samples_per_frame))

            rms_envelope = np.zeros(num_video_frames, dtype=np.float32)
            for i in range(num_video_frames):
                chunk = audio_data[i * samples_per_frame : (i + 1) * samples_per_frame]
                if len(chunk) > 0:
                    rms_envelope[i] = np.sqrt(np.mean(chunk**2))

            # Normalize envelope to 0.0 - 1.0 with noise floor
            noise_floor = np.percentile(rms_envelope, 10)
            rms_envelope = np.maximum(0.0, rms_envelope - noise_floor)
            max_val = np.max(rms_envelope)
            if max_val > 1e-4:
                rms_envelope = rms_envelope / max_val

            # Smooth envelope slightly across adjacent frames to avoid jitter
            kernel = np.array([0.2, 0.6, 0.2], dtype=np.float32)
            smoothed = np.convolve(rms_envelope, kernel, mode="same")
            return smoothed
        except Exception as e:
            print(f"[CharacterEngine] Warning: Audio envelope extraction failed: {e}. Using simulated envelope.")
            # Fallback simulated envelope
            dur_estimate = 4.0
            num_frames = int(dur_estimate * fps)
            t = np.linspace(0, dur_estimate, num_frames)
            return (0.5 + 0.5 * np.sin(t * 8.0) * np.cos(t * 3.0)).astype(np.float32)

    def render_talking_clip(
        self,
        audio_path: Path,
        dest_video_path: Path,
        duration_sec: float,
        width: int = 1080,
        height: int = 1920,
        fps: int = 30,
        layout: str = "full",
        badge_name: Optional[str] = None,
        badge_role: Optional[str] = None,
        background_broll: Optional[Path] = None,
    ) -> Path:
        """
        Renders an audio-reactive MP4 video of the character presenting.
        """
        badge_name = badge_name or self.profile["name"]
        badge_role = badge_role or self.profile["role"]
        accent_color = self.profile.get("accent_color", (255, 120, 30))
        mouth_ratio = self.profile.get("mouth_ratio", 0.422)
        eye_ratio = self.profile.get("eye_ratio", 0.355)

        dest_video_path.parent.mkdir(parents=True, exist_ok=True)
        envelope = self._extract_audio_envelope(audio_path, fps=fps)
        total_frames = max(1, int(duration_sec * fps))

        # Pad or trim envelope to match total_frames
        if len(envelope) < total_frames:
            padded = np.zeros(total_frames, dtype=np.float32)
            padded[: len(envelope)] = envelope
            envelope = padded
        else:
            envelope = envelope[:total_frames]

        # Prepare base portrait resized to target dimensions
        portrait_resized = self._prepare_portrait(width, height)
        bw, bh = portrait_resized.size

        # Calibration landmarks relative to target aspect ratio
        mouth_x_center = int(width * 0.505)
        mouth_y = int(height * mouth_ratio)
        mouth_half_w = int(width * 0.08)
        chin_y = int(height * (mouth_ratio + 0.068))

        # Optional background broll image if in PIP or split layout
        bg_img = None
        if background_broll and background_broll.exists():
            try:
                bg_raw = Image.open(background_broll).convert("RGB")
                bg_img = self._fit_image(bg_raw, width, height)
            except Exception:
                bg_img = None

        writer = imageio.get_writer(
            str(dest_video_path),
            fps=fps,
            codec="libx264",
            macro_block_size=1,
            ffmpeg_params=["-crf", "22", "-preset", "fast", "-pix_fmt", "yuv420p"],
        )

        font_badge_title = self._get_font(34)
        font_badge_sub = self._get_font(22)

        for f in range(total_frames):
            env_val = float(envelope[f])
            delta_y = int(env_val * 16)  # Jaw opening up to 16px

            # Micro movements: breathing (sine wave) + speech tilt
            t_sec = f / fps
            breath_offset = int(math.sin(t_sec * 2.2) * 3.0)

            # Eye blink every ~100 frames for 3 frames
            is_blinking = (f % 110) in [0, 1, 2]

            # Construct presenter frame
            frame = portrait_resized.copy()

            # 1. Mouth opening / talking animation
            if delta_y > 2:
                jaw_crop = portrait_resized.crop(
                    (
                        mouth_x_center - mouth_half_w - 25,
                        mouth_y,
                        mouth_x_center + mouth_half_w + 25,
                        chin_y + 40,
                    )
                )

                cavity = Image.new("RGBA", (mouth_half_w * 2, delta_y + 6), (22, 6, 8, 255))
                cdraw = ImageDraw.Draw(cavity)
                if delta_y > 5:
                    cdraw.rectangle([mouth_half_w - 30, 0, mouth_half_w + 30, 4], fill=(235, 235, 240, 230))
                if delta_y > 9:
                    cdraw.ellipse(
                        [mouth_half_w - 22, delta_y - 4, mouth_half_w + 22, delta_y + 8],
                        fill=(170, 50, 60, 240),
                    )

                frame.paste(cavity, (mouth_x_center - mouth_half_w, mouth_y + 2), cavity)

                mask = Image.new("L", jaw_crop.size, 255)
                mdraw = ImageDraw.Draw(mask)
                for my in range(8):
                    alpha = int((my / 8.0) * 255)
                    mdraw.line([(0, my), (jaw_crop.width, my)], fill=alpha)

                frame.paste(
                    jaw_crop,
                    (mouth_x_center - mouth_half_w - 25, mouth_y + delta_y),
                    mask,
                )

            # 2. Eye blink overlay
            if is_blinking:
                self._draw_eye_blink(frame, width, height, eye_ratio)

            # 3. Apply subtle breathing translation
            if breath_offset != 0:
                frame_shifted = Image.new("RGB", (width, height), (10, 10, 15))
                frame_shifted.paste(frame, (0, breath_offset))
                frame = frame_shifted

            # 4. Composite based on layout
            if layout == "pip" and bg_img:
                composite = self._composite_pip(frame, bg_img, width, height, accent_color)
            elif layout == "split" and bg_img:
                composite = self._composite_split(frame, bg_img, width, height, accent_color)
            else:
                composite = frame
                self._draw_presenter_badge(
                    composite,
                    badge_name,
                    badge_role,
                    font_badge_title,
                    font_badge_sub,
                    width,
                    height,
                    accent_color,
                )

            writer.append_data(np.array(composite))

        writer.close()
        return dest_video_path

    def _prepare_portrait(self, width: int, height: int) -> Image.Image:
        """Resizes and center-crops the portrait to fit target dimensions exactly."""
        return self._fit_image(self.base_portrait, width, height)

    def _fit_image(self, img: Image.Image, target_w: int, target_h: int) -> Image.Image:
        orig_w, orig_h = img.size
        scale = max(target_w / orig_w, target_h / orig_h)
        new_w, new_h = int(orig_w * scale), int(orig_h * scale)
        scaled = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
        # Center crop
        left = (new_w - target_w) // 2
        top = (new_h - target_h) // 2
        return scaled.crop((left, top, left + target_w, top + target_h))

    def _draw_eye_blink(self, img: Image.Image, w: int, h: int, eye_ratio: float = 0.355) -> None:
        """Draws realistic closed eyelids over the eyes during blink frames."""
        draw = ImageDraw.Draw(img)
        eye_y = int(h * eye_ratio)
        left_eye = (int(w * 0.44), eye_y)
        right_eye = (int(w * 0.57), eye_y)
        eye_w = int(w * 0.045)
        lid_color = (85, 60, 52)
        draw.arc([left_eye[0] - eye_w, left_eye[1] - 4, left_eye[0] + eye_w, left_eye[1] + 6], start=10, end=170, fill=lid_color, width=4)
        draw.arc([right_eye[0] - eye_w, right_eye[1] - 4, right_eye[0] + eye_w, right_eye[1] + 6], start=10, end=170, fill=lid_color, width=4)

    def _draw_presenter_badge(
        self,
        img: Image.Image,
        name: str,
        role: str,
        font_name: ImageFont.FreeTypeFont,
        font_role: ImageFont.FreeTypeFont,
        w: int,
        h: int,
        accent_color: Tuple[int, int, int] = (255, 120, 30),
    ) -> None:
        """Draws a floating glassmorphic presenter badge in the upper-left safe zone."""
        margin_x = int(w * 0.06)
        margin_y = int(h * 0.08)
        badge_w = int(w * 0.58)
        badge_h = int(h * 0.065)

        # Glassmorphic pill
        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        odraw = ImageDraw.Draw(overlay)
        odraw.rounded_rectangle(
            [margin_x, margin_y, margin_x + badge_w, margin_y + badge_h],
            radius=20,
            fill=(10, 15, 25, 205),
            outline=accent_color + (220,),
            width=2,
        )
        img.paste(overlay, (0, 0), overlay)

        # Badge text
        draw = ImageDraw.Draw(img)
        # Neon dot
        dot_r = 7
        dot_x = margin_x + 24
        dot_y = margin_y + badge_h // 2
        draw.ellipse([dot_x - dot_r, dot_y - dot_r, dot_x + dot_r, dot_y + dot_r], fill=(0, 255, 140))

        text_x = dot_x + 20
        draw.text((text_x, margin_y + 12), name.upper(), font=font_name, fill=(255, 255, 255))
        draw.text((text_x, margin_y + 50), role.upper(), font=font_role, fill=(255, 180, 50))

    def _composite_pip(self, char_frame: Image.Image, bg_img: Image.Image, w: int, h: int, accent_color: Tuple[int, int, int] = (255, 140, 20)) -> Image.Image:
        """Composites character in an illuminated circular PIP frame over background B-roll."""
        canvas = bg_img.copy()

        # Dim background slightly for focus
        canvas = Image.blend(canvas, Image.new("RGB", (w, h), (10, 10, 20)), 0.35)

        # PIP presenter circle in bottom-right corner (above YouTube safe zone)
        pip_radius = int(w * 0.22)
        pip_cx = int(w * 0.72)
        pip_cy = int(h * 0.72)

        # Crop circle from character
        char_pip = char_frame.crop((pip_cx - pip_radius, pip_cy - pip_radius, pip_cx + pip_radius, pip_cy + pip_radius))

        mask = Image.new("L", (pip_radius * 2, pip_radius * 2), 0)
        mdraw = ImageDraw.Draw(mask)
        mdraw.ellipse([0, 0, pip_radius * 2, pip_radius * 2], fill=255)

        canvas.paste(char_pip, (pip_cx - pip_radius, pip_cy - pip_radius), mask)

        # Draw glowing neon ring around PIP
        draw = ImageDraw.Draw(canvas)
        draw.ellipse(
            [pip_cx - pip_radius, pip_cy - pip_radius, pip_cx + pip_radius, pip_cy + pip_radius],
            outline=accent_color,
            width=5,
        )
        return canvas

    def _composite_split(self, char_frame: Image.Image, bg_img: Image.Image, w: int, h: int, accent_color: Tuple[int, int, int] = (255, 140, 30)) -> Image.Image:
        """Top: B-roll footage/graphic, Bottom: Coach Marcus presenting."""
        canvas = Image.new("RGB", (w, h), (10, 12, 18))

        split_y = int(h * 0.50)
        # Top half: B-roll
        top_crop = bg_img.crop((0, 0, w, split_y))
        canvas.paste(top_crop, (0, 0))

        # Bottom half: Coach presenting
        bottom_crop = char_frame.crop((0, split_y, w, h))
        canvas.paste(bottom_crop, (0, split_y))

        # Separator line with neon accent
        draw = ImageDraw.Draw(canvas)
        draw.line([(0, split_y), (w, split_y)], fill=accent_color, width=4)
        return canvas

    def _get_font(self, size: int) -> ImageFont.FreeTypeFont:
        fonts = [
            "/System/Library/Fonts/Supplemental/DevanagariMT.ttc",
            "/System/Library/Fonts/Kohinoor.ttc",
            "Devanagari MT",
            "Kohinoor Devanagari",
            "Impact",
            "Arial Bold",
            "Helvetica Bold",
            "DejaVuSans-Bold",
        ]
        for f in fonts:
            try:
                return ImageFont.truetype(f, size)
            except Exception:
                continue
        return ImageFont.load_default()

