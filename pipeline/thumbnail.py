"""
Skill 8: Thumbnail & Metadata (v2: Rich Video Edition).
- 1280x720 standard thumbnail resolution.
- Max 3-4 big words, readable at tiny mobile card size.
- High contrast, strong color pop, clear focal subject, uncluttered.
- Extracts Law 2 first frame + generates high-contrast cover graphic.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pipeline.config import AppConfig


class ThumbnailGenerator:
    def __init__(self, config: AppConfig):
        self.config = config
        self.ffmpeg_bin = self._find_ffmpeg()

    def _find_ffmpeg(self) -> str:
        try:
            import imageio_ffmpeg
            return imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            return "ffmpeg"

    def generate_thumbnails(
        self,
        video_path: Path,
        thumbnail_text: str,
        output_dir: Path,
        target_aspect: str = "9:16",
    ) -> Tuple[Path, Path]:
        output_dir.mkdir(parents=True, exist_ok=True)
        frame_thumb = output_dir / "thumbnail_first_frame.png"
        cover_thumb = output_dir / "thumbnail_cover.png"

        # 1. Extract first frame from video
        self._extract_frame(video_path, frame_thumb)

        # 2. Skill 8: 1280x720 high contrast cover thumbnail with max 3-4 big words
        self._generate_high_contrast_cover(frame_thumb, thumbnail_text, cover_thumb)

        return frame_thumb, cover_thumb

    def _extract_frame(self, video_path: Path, dest_path: Path) -> None:
        cmd = [
            self.ffmpeg_bin, "-y",
            "-ss", "00:00:00.120",
            "-i", str(video_path),
            "-vframes", "1",
            "-q:v", "2",
            str(dest_path),
        ]
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def _generate_high_contrast_cover(
        self,
        base_frame: Path,
        raw_text: str,
        dest_path: Path,
    ) -> None:
        """
        Skill 8:
        - 1280x720 resolution
        - Max 3-4 big words, high contrast
        - Strong color pop (neon yellow #FFEA00 on obsidian)
        """
        width = 1280
        height = 720

        if base_frame.exists() and base_frame.stat().st_size > 1000:
            try:
                img = Image.open(base_frame).convert("RGB")
                img = img.resize((width, height), Image.Resampling.LANCZOS)
            except Exception:
                img = Image.new("RGB", (width, height), (12, 15, 24))
        else:
            img = Image.new("RGB", (width, height), (12, 15, 24))

        # Dark gradient overlay for text readability
        overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        odraw = ImageDraw.Draw(overlay)
        # Left-to-right dark gradient
        for x in range(int(width * 0.75)):
            alpha = int(220 * (1.0 - (x / (width * 0.75))))
            odraw.line([(x, 0), (x, height)], fill=(0, 0, 0, alpha))
        img.paste(overlay, (0, 0), overlay)

        draw = ImageDraw.Draw(img)

        # Skill 8: Max 3-4 big words
        clean_words = [w for w in raw_text.upper().replace('"', '').split() if w][:4]
        if not clean_words:
            clean_words = ["THE", "UNTOLD", "SECRET"]

        # Load bold font
        font_size = 96 if len(clean_words) <= 3 else 82
        font = None
        candidate_fonts = [
            "/System/Library/Fonts/Supplemental/DevanagariMT.ttc",
            "/System/Library/Fonts/Kohinoor.ttc",
            "Devanagari MT",
            "Kohinoor Devanagari",
            "Impact",
            "Arial Bold",
            "Helvetica Bold",
            "DejaVuSans-Bold",
        ]
        for f in candidate_fonts:
            try:
                font = ImageFont.truetype(f, font_size)
                break
            except Exception:
                continue
        if not font:
            font = ImageFont.load_default()

        # Stack words vertically on left third
        start_y = height // 2 - int((len(clean_words) * font_size * 1.1) / 2)
        start_x = int(width * 0.12)

        for i, word in enumerate(clean_words):
            y_pos = start_y + int(i * font_size * 1.15)
            # Outline for ultra contrast
            for dx in [-5, 0, 5]:
                for dy in [-5, 0, 5]:
                    draw.text((start_x + dx, y_pos + dy), word, font=font, fill=(0, 0, 0))

            # Alternate color pop: word 0/2 white, word 1 yellow
            text_color = (255, 235, 50) if i % 2 == 1 else (255, 255, 255)
            draw.text((start_x, y_pos), word, font=font, fill=text_color)

        img.save(dest_path, "PNG")
