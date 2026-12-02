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
        "mouth_ratio": 0.372,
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
    def __init__(self, character_media_path: Path, avatar_key: str = "marcus"):
        self.char_media_path = Path(character_media_path)
        self.avatar_key = avatar_key.lower()
        self.profile = AVATAR_PROFILES.get(self.avatar_key, AVATAR_PROFILES["marcus"])

        if not self.char_media_path.exists():
            raise FileNotFoundError(f"Character media not found: {character_media_path}")

        self.is_video_source = self.char_media_path.suffix.lower() in [".mp4", ".mov", ".webm", ".mkv"]
        self.base_portrait: Optional[Image.Image] = None
        if not self.is_video_source:
            self.base_portrait = Image.open(self.char_media_path).convert("RGB")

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
        start_offset_sec: float = 0.0,
    ) -> Path:
        """
        Renders a cinematic, audio-reactive MP4 video of the presenter.
        - If given a real narrator MP4 video: streams real video frames seamlessly, applies
          optional framing/PIP/split layout, and overlays the live studio HUD badge + audio-reactive equalizer.
        - If given a fallback static portrait image: applies clean Ken Burns push-in, breathing sway,
          audio-reactive emphasis pulse, and studio HUD equalizer without artificial facial distortion.
        """
        badge_name = badge_name or self.profile["name"]
        badge_role = badge_role or self.profile["role"]
        accent_color = self.profile.get("accent_color", (255, 120, 30))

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

        if self.is_video_source:
            # Real narrator video path
            src_frames: List[Image.Image] = []
            reader = imageio.get_reader(str(self.char_media_path))
            try:
                meta = reader.get_meta_data()
                src_fps = float(meta.get("fps", fps) or fps)
                start_frame_idx = int(max(0.0, start_offset_sec) * src_fps)
                needed_src_frames = max(total_frames, int(duration_sec * src_fps) + 2)
                for idx, raw_frame in enumerate(reader):
                    if idx < start_frame_idx:
                        continue
                    pil_f = Image.fromarray(raw_frame).convert("RGB")
                    if pil_f.size != (width, height):
                        pil_f = self._fit_image(pil_f, width, height)
                    src_frames.append(pil_f)
                    if len(src_frames) >= needed_src_frames:
                        break
            finally:
                reader.close()

            if not src_frames:
                raise RuntimeError(f"Could not decode frames from narrator video: {self.char_media_path}")

            n_src = len(src_frames)
            for f in range(total_frames):
                t_sec = f / fps
                env_val = float(envelope[f])
                # Ping-pong or seamless wrap if video clip is shorter than target scene duration
                cycle_pos = f % (2 * n_src) if n_src > 1 else 0
                src_idx = cycle_pos if cycle_pos < n_src else (2 * n_src - 1 - cycle_pos)
                frame = src_frames[src_idx].copy()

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
                        env_val=env_val,
                        t_sec=t_sec,
                    )

                writer.append_data(np.array(composite))

            writer.close()
            return dest_video_path

        # Fallback clean portrait animation path (zero facial distortion or fake oval blinks)
        oversample_w = int(width * 1.08)
        oversample_h = int(height * 1.08)
        base_portrait = self._prepare_portrait(oversample_w, oversample_h)

        for f in range(total_frames):
            t_sec = f / fps
            env_val = float(envelope[f])

            # 1. Camera Movement: Slow cinematic push-in (Ken Burns) + subtle speech-reactive pulse
            progress = f / max(1, total_frames - 1)
            base_zoom = 1.0 + (progress * 0.04)
            speech_punch = env_val * 0.012
            current_zoom = base_zoom + speech_punch

            # 2. Organic breathing & gentle sway
            speech_nod = int(env_val * 2.0)
            breath_y = math.sin(t_sec * 2.2) * 3.5 + speech_nod
            sway_x = math.sin(t_sec * 1.5) * 2.5

            cw = int(width / current_zoom)
            ch = int(height / current_zoom)
            cx = (oversample_w // 2) + int(sway_x)
            cy = (oversample_h // 2) + int(breath_y)
            cl = max(0, min(oversample_w - cw, cx - cw // 2))
            ct = max(0, min(oversample_h - ch, cy - ch // 2))

            cropped = base_portrait.crop((cl, ct, cl + cw, ct + ch))
            frame = cropped.resize((width, height), Image.Resampling.BILINEAR)

            # 3. Composite based on layout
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
                    env_val=env_val,
                    t_sec=t_sec,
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

    def _morph_lips(
        self,
        arr: np.ndarray,
        env_val: float,
        t_sec: float,
        w: int,
        h: int,
        mouth_ratio: float = 0.372,
    ) -> np.ndarray:
        """
        Applies smooth elastic displacement to animate realistic lip movement.
        Uses quadratic distance falloff so surrounding facial skin and jaw stay 100% attached.
        Zero seams, zero rectangular cuts, zero face tearing.
        """
        syllable_mod = 0.65 + 0.35 * math.sin(t_sec * 24.0)
        opening = float(env_val) * 7.5 * max(0.0, syllable_mod)
        if opening < 0.6:
            return arr

        mx = int(w * 0.505)
        my = int(h * mouth_ratio)
        rx = int(w * 0.075)
        ry = int(h * 0.035)

        h_arr, w_arr, _ = arr.shape
        ymin = max(0, my - ry)
        ymax = min(h_arr, my + ry * 2)
        xmin = max(0, mx - rx)
        xmax = min(w_arr, mx + rx)

        y_idx, x_idx = np.meshgrid(np.arange(ymin, ymax), np.arange(xmin, xmax), indexing="ij")
        dx = (x_idx - mx) / float(rx)
        dy = (y_idx - my) / float(ry)
        r2 = dx**2 + dy**2

        # Smooth falloff mask: 1 at inner center, 0 at outer boundary
        mask = np.clip(1.0 - r2, 0.0, 1.0)
        weight = mask * np.clip(dy * 1.5, 0.0, 1.0)
        disp_y = weight * opening

        sy = np.clip(y_idx - disp_y, 0, h_arr - 1)
        sx = x_idx.astype(int)
        y0 = np.floor(sy).astype(int)
        y1 = np.clip(y0 + 1, 0, h_arr - 1)
        wy = (sy - y0)[..., None]

        warped = arr[y0, sx] * (1.0 - wy) + arr[y1, sx] * wy

        # Soft inner mouth shadow / cavity color inside parting lips
        inner_mask = np.clip(1.0 - (dx**2 / 0.35 + (dy - 0.2)**2 / 0.08), 0.0, 1.0) ** 2
        aperture_alpha = (opening / 10.0) * inner_mask[..., None] * 0.70
        cavity_color = np.array([55, 15, 20], dtype=np.float32)

        patch = warped * (1.0 - aperture_alpha) + cavity_color * aperture_alpha
        out = arr.copy()
        out[ymin:ymax, xmin:xmax] = patch
        return out

    def _draw_soft_eye_blink(self, img: Image.Image, w: int, h: int, eye_ratio: float = 0.295) -> None:
        """Draws realistic soft eyelids during blink frames with feathered skin blend."""
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        eye_y = int(h * eye_ratio)
        left_eye = (int(w * 0.44), eye_y)
        right_eye = (int(w * 0.57), eye_y)
        ew = int(w * 0.045)
        eh = int(h * 0.012)
        lid_color = (130, 85, 75, 220)
        draw.ellipse([left_eye[0] - ew, left_eye[1] - eh, left_eye[0] + ew, left_eye[1] + eh], fill=lid_color)
        draw.ellipse([right_eye[0] - ew, right_eye[1] - eh, right_eye[0] + ew, right_eye[1] + eh], fill=lid_color)
        overlay = overlay.filter(ImageFilter.GaussianBlur(radius=2))
        img.paste(overlay, (0, 0), overlay)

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
        env_val: float = 0.0,
        t_sec: float = 0.0,
    ) -> None:
        """Draws a floating glassmorphic presenter badge with a live animated audio equalizer in the upper safe zone."""
        margin_x = int(w * 0.06)
        margin_y = int(h * 0.08)
        badge_w = int(w * 0.64)
        badge_h = int(h * 0.065)

        # Glassmorphic pill
        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        odraw = ImageDraw.Draw(overlay)
        odraw.rounded_rectangle(
            [margin_x, margin_y, margin_x + badge_w, margin_y + badge_h],
            radius=18,
            fill=(10, 15, 25, 215),
            outline=accent_color + (220,),
            width=2,
        )
        img.paste(overlay, (0, 0), overlay)

        # Badge text & LIVE indicator
        draw = ImageDraw.Draw(img)
        pulse = 0.5 + 0.5 * math.sin(t_sec * 6.0)
        dot_r = 6
        dot_x = margin_x + 22
        dot_y = margin_y + badge_h // 2
        dot_col = (0, int(200 + 55 * pulse), int(100 + 40 * pulse))
        draw.ellipse([dot_x - dot_r, dot_y - dot_r, dot_x + dot_r, dot_y + dot_r], fill=dot_col)

        text_x = dot_x + 18
        draw.text((text_x, margin_y + 10), name.upper(), font=font_name, fill=(255, 255, 255))
        draw.text((text_x, margin_y + 44), role.upper(), font=font_role, fill=(255, 185, 70))

        # Animated 5-bar neon equalizer waveform reacting to audio speech envelope
        eq_x = margin_x + badge_w - 75
        eq_y_center = margin_y + badge_h // 2
        bar_w = 4
        gap = 5
        multipliers = [0.75, 1.1, 1.35, 1.0, 0.65]
        for idx, m in enumerate(multipliers):
            bar_h = int(5 + max(0.05, env_val) * 26 * m * (0.8 + 0.4 * math.sin(t_sec * 12.0 + idx)))
            bar_h = min(bar_h, badge_h - 16)
            bx = eq_x + idx * (bar_w + gap)
            draw.rounded_rectangle(
                [bx, eq_y_center - bar_h // 2, bx + bar_w, eq_y_center + bar_h // 2],
                radius=2,
                fill=accent_color,
            )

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

    def _get_font(self, size: int, text: str = "") -> ImageFont.FreeTypeFont:
        has_devanagari = any("\u0900" <= c <= "\u097f" for c in text)
        if has_devanagari:
            fonts = [
                "/System/Library/Fonts/Supplemental/DevanagariMT.ttc",
                "/System/Library/Fonts/Kohinoor.ttc",
                "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
                "Devanagari MT",
                "Kohinoor Devanagari",
                "DejaVuSans-Bold",
            ]
        else:
            fonts = [
                "/System/Library/Fonts/Supplemental/Impact.ttf",
                "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                "/System/Library/Fonts/Helvetica.ttc",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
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

