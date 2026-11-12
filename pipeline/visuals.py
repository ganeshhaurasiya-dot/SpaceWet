"""
Skill 4: Visual Sourcing (v2: Rich Video Edition).
- Goal: Never show the same type of visual twice in a row.
- Minimum 1 visual change every 2-4 seconds (Shorts) or 4-6 seconds (long form).
  Splits scenes longer than max_seconds_per_visual into distinct visual sub-clips!
- Mixes visual types: stock video, still images with motion, stat cards, text cards.
- Searches 3 keyword variants per scene.
- Anti-duplication: never reuses a clip in the same video; records clip IDs in history.json.
- Fallback chain: Pexels/Pixabay -> Free Photos -> Stat/Text Cards -> Layered Procedural.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import requests
except ImportError:
    requests = None

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pipeline.config import AppConfig
from pipeline.topic_generator import TopicGenerator
from pipeline.character_engine import CharacterPresenter


@dataclass
class VisualSubClip:
    scene_id: int
    sub_index: int
    file_path: Path
    visual_type: str  # video | image | stat_card | text_card
    duration: float
    source: str
    keywords: List[str]


class VisualsEngine:
    def __init__(self, config: AppConfig):
        self.config = config
        self.cache_dir = Path(config.paths.cache_dir) / "visuals"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.topic_gen = TopicGenerator(config)
        self.used_clip_ids_in_run: set = set()

    def process_scenes_into_subclips(
        self,
        scenes: List[Any],
        scene_audios: List[Any],
        target_aspect: str = "9:16",
        output_dir: Optional[Path] = None,
    ) -> List[VisualSubClip]:
        """
        Skill 4: Minimum 1 visual change every 2-4 seconds.
        If a scene audio exceeds max_seconds_per_visual, splits it into multiple sub-clips
        with alternating visual types (video, image, stat_card, text_card).
        """
        output_dir = output_dir or (Path(self.config.paths.output_dir) / "visuals")
        output_dir.mkdir(parents=True, exist_ok=True)
        self.used_clip_ids_in_run.clear()

        max_sec = self.config.video.max_seconds_per_visual  # e.g. 3.5s
        subclips: List[VisualSubClip] = []
        last_visual_type = ""

        # Map scene_id to audio duration and audio path
        audio_durations = {a.scene_id: a.duration_sec for a in scene_audios}
        audio_paths = {a.scene_id: a.audio_path for a in scene_audios}

        for scene in scenes:
            scene_id = scene.id if hasattr(scene, "id") else getattr(scene, "scene_id", 1)
            total_duration = audio_durations.get(scene_id, getattr(scene, "est_duration_sec", 4.0))
            audio_path = audio_paths.get(scene_id)
            keywords = getattr(scene, "visual_keywords", ["cinematic", "documentary"])
            preferred_type = getattr(scene, "visual_type", "video")

            # Determine number of visual sub-segments
            num_segments = max(1, math.ceil(total_duration / max_sec))
            seg_duration = total_duration / num_segments

            for sub_i in range(num_segments):
                # Skill 4: Never show the same type of visual twice in a row!
                chosen_type = self._pick_alternating_type(preferred_type if sub_i == 0 else "image", last_visual_type)
                last_visual_type = chosen_type

                sub_keywords = keywords if sub_i == 0 else keywords[1:] + [keywords[0]]

                print(f"[Visuals] Scene {scene_id}.{sub_i + 1} ({seg_duration:.1f}s) -> Type: {chosen_type} (query: {sub_keywords[0] if sub_keywords else 'cinematic'})")

                clip = self._fetch_or_create_subclip(
                    scene_id=scene_id,
                    sub_index=sub_i + 1,
                    visual_type=chosen_type,
                    keywords=sub_keywords,
                    duration=seg_duration,
                    scene_text=getattr(scene, "narration", ""),
                    target_aspect=target_aspect,
                    output_dir=output_dir,
                    audio_path=audio_path,
                )
                subclips.append(clip)

        return subclips

    def _pick_alternating_type(self, preferred: str, last_type: str) -> str:
        """Ensures consecutive visuals never share the same type."""
        types_pool = ["character_presenter", "ai_image", "video", "stat_card", "image", "text_card"]
        if preferred != last_type:
            return preferred
        for t in types_pool:
            if t != last_type and t != preferred:
                return t
        return "ai_image"

    def _fetch_or_create_subclip(
        self,
        scene_id: int,
        sub_index: int,
        visual_type: str,
        keywords: List[str],
        duration: float,
        scene_text: str,
        target_aspect: str,
        output_dir: Path,
        audio_path: Optional[Path] = None,
    ) -> VisualSubClip:
        query = keywords[0] if keywords else "cinematic fitness health"
        width = 1080 if target_aspect == "9:16" else 1920
        height = 1920 if target_aspect == "9:16" else 1080

        # 0. Character Presenter (Audio-reactive talking presenter)
        coach_img = Path("assets/characters/coach_marcus.jpg")
        # If female voice or maya requested, use coach_maya
        voice = getattr(self.config.sound, "tts_voice", "")
        if "Swara" in voice or "Neerja" in voice or "female" in voice.lower():
            if Path("assets/characters/coach_maya.jpg").exists():
                coach_img = Path("assets/characters/coach_maya.jpg")

        if visual_type == "character_presenter" and coach_img.exists() and audio_path and audio_path.exists():
            dest_vid = output_dir / f"scene_{scene_id}_{sub_index}_presenter.mp4"
            layout = "full"
            bg_broll = None
            if scene_id in [2, 3]:
                layout = "pip"
                broll_cand = Path("assets/fitness/healthy_morning_water.jpg")
                if broll_cand.exists():
                    bg_broll = broll_cand
            elif scene_id == 4:
                layout = "split"
                broll_cand = Path("assets/fitness/gym_workout_action.jpg")
                if broll_cand.exists():
                    bg_broll = broll_cand

            try:
                presenter = CharacterPresenter(coach_img)
                badge_name = "COACH MAYA" if "maya" in coach_img.name.lower() else "COACH MARCUS"
                presenter.render_talking_clip(
                    audio_path=audio_path,
                    dest_video_path=dest_vid,
                    duration_sec=duration,
                    width=width,
                    height=height,
                    fps=self.config.video.fps,
                    layout=layout,
                    badge_name=badge_name,
                    badge_role="Functional Health Coach",
                    background_broll=bg_broll,
                )
                return VisualSubClip(
                    scene_id=scene_id,
                    sub_index=sub_index,
                    file_path=dest_vid,
                    visual_type="video",
                    duration=duration,
                    source="character_presenter",
                    keywords=keywords,
                )
            except Exception as e:
                print(f"[Visuals] Warning: Character presenter rendering failed: {e}. Falling back to image/card.")

        # 0b. AI Image Generation (Pollinations AI Flux / SDXL)
        if visual_type in ["ai_image", "image", "video"]:
            ai_clip = self._fetch_ai_image(scene_id, sub_index, keywords, scene_text, duration, target_aspect, output_dir)
            if ai_clip:
                return ai_clip

        # 0c. Local curated fitness/health assets
        for kw in keywords:
            kw_low = kw.lower()
            if any(k in kw_low for k in ["gym", "workout", "lifting", "training", "weights", "exercise"]):
                gym_asset = Path("assets/fitness/gym_workout_action.jpg")
                if gym_asset.exists():
                    return VisualSubClip(
                        scene_id=scene_id,
                        sub_index=sub_index,
                        file_path=gym_asset,
                        visual_type="image",
                        duration=duration,
                        source="curated_gym_asset",
                        keywords=keywords,
                    )
            if any(k in kw_low for k in ["water", "salt", "hydration", "lemon", "drink", "mineral"]):
                water_asset = Path("assets/fitness/healthy_morning_water.jpg")
                if water_asset.exists():
                    return VisualSubClip(
                        scene_id=scene_id,
                        sub_index=sub_index,
                        file_path=water_asset,
                        visual_type="image",
                        duration=duration,
                        source="curated_water_asset",
                        keywords=keywords,
                    )

        # 1. Stat Card or Text Card
        if visual_type in ["stat_card", "text_card"]:
            dest = output_dir / f"scene_{scene_id}_{sub_index}_{visual_type}.png"
            self._generate_kinetic_card(scene_text, visual_type, dest, target_aspect)
            return VisualSubClip(
                scene_id=scene_id,
                sub_index=sub_index,
                file_path=dest,
                visual_type=visual_type,
                duration=duration,
                source="generated_card",
                keywords=keywords,
            )

        # 2. Stock Video (Pexels / Pixabay)
        if visual_type == "video":
            if self.config.pexels_api_key and requests:
                vid = self._fetch_pexels_video(scene_id, sub_index, keywords, duration, target_aspect, output_dir)
                if vid:
                    return vid
            if self.config.pixabay_api_key and requests:
                vid = self._fetch_pixabay_video(scene_id, sub_index, keywords, duration, target_aspect, output_dir)
                if vid:
                    return vid

        # 3. Fallback: Procedural Card / Visual
        dest = output_dir / f"scene_{scene_id}_{sub_index}_card.png"
        self._generate_kinetic_card(scene_text, "text_card", dest, target_aspect)
        return VisualSubClip(
            scene_id=scene_id,
            sub_index=sub_index,
            file_path=dest,
            visual_type="text_card",
            duration=duration,
            source="fallback_card",
            keywords=keywords,
        )

    def _fetch_ai_image(
        self,
        scene_id: int,
        sub_i: int,
        keywords: List[str],
        scene_text: str,
        duration: float,
        target_aspect: str,
        output_dir: Path,
    ) -> Optional[VisualSubClip]:
        """Fetches a photorealistic AI image via Pollinations AI Flux with disk caching."""
        try:
            import urllib.request
            import urllib.parse

            width = 1080 if target_aspect == "9:16" else 1920
            height = 1920 if target_aspect == "9:16" else 1080

            kw = keywords[0] if keywords else "fitness health lifestyle"
            prompt = f"{kw}, high resolution, cinematic lighting, photorealistic 8k, vibrant colors, dramatic contrast"
            cache_hash = hashlib.md5(f"{prompt}_{target_aspect}".encode()).hexdigest()
            cache_file = self.cache_dir / f"ai_{cache_hash}.jpg"

            if cache_file.exists() and cache_file.stat().st_size > 15000:
                dest = output_dir / f"scene_{scene_id}_{sub_i}_ai.jpg"
                shutil.copyfile(cache_file, dest)
                return VisualSubClip(scene_id, sub_i, dest, "image", duration, "pollinations_ai_cached", keywords)

            encoded_prompt = urllib.parse.quote(prompt)
            url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width={width}&height={height}&nologo=true&model=flux"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
            with urllib.request.urlopen(req, timeout=12) as response:
                img_data = response.read()
                if len(img_data) > 15000:
                    with open(cache_file, "wb") as f:
                        f.write(img_data)
                    dest = output_dir / f"scene_{scene_id}_{sub_i}_ai.jpg"
                    shutil.copyfile(cache_file, dest)
                    return VisualSubClip(scene_id, sub_i, dest, "image", duration, "pollinations_ai", keywords)
        except Exception:
            pass  # Offline or timed out -> gracefully falls back to local assets
        return None

    def _fetch_pexels_video(
        self, scene_id: int, sub_i: int, keywords: List[str],
        duration: float, target_aspect: str, output_dir: Path,
    ) -> Optional[VisualSubClip]:
        orient = "portrait" if target_aspect == "9:16" else "landscape"
        for kw in keywords[:3]:
            try:
                url = f"https://api.pexels.com/videos/search?query={kw}&per_page=8&orientation={orient}"
                res = requests.get(url, headers={"Authorization": self.config.pexels_api_key}, timeout=10)
                if res.status_code == 200:
                    for v in res.json().get("videos", []):
                        vid_id = str(v.get("id"))
                        if vid_id in self.used_clip_ids_in_run or vid_id in self.topic_gen.get_used_clip_ids():
                            continue
                        vfiles = v.get("video_files", [])
                        best = next((f["link"] for f in vfiles if f.get("quality") == "hd"), None) or (vfiles[0]["link"] if vfiles else None)
                        if best:
                            dest = output_dir / f"scene_{scene_id}_{sub_i}_pexels_{vid_id}.mp4"
                            if self._download(best, dest):
                                self.used_clip_ids_in_run.add(vid_id)
                                self.topic_gen.record_used_clip(vid_id)
                                return VisualSubClip(scene_id, sub_i, dest, "video", duration, f"pexels:{vid_id}", keywords)
            except Exception:
                continue
        return None

    def _fetch_pixabay_video(
        self, scene_id: int, sub_i: int, keywords: List[str],
        duration: float, target_aspect: str, output_dir: Path,
    ) -> Optional[VisualSubClip]:
        for kw in keywords[:3]:
            try:
                url = f"https://pixabay.com/api/videos/?key={self.config.pixabay_api_key}&q={kw}&per_page=8"
                res = requests.get(url, timeout=10)
                if res.status_code == 200:
                    for hit in res.json().get("hits", []):
                        hid = str(hit.get("id"))
                        if hid in self.used_clip_ids_in_run or hid in self.topic_gen.get_used_clip_ids():
                            continue
                        vids = hit.get("videos", {})
                        dl = vids.get("large", {}).get("url") or vids.get("medium", {}).get("url")
                        if dl:
                            dest = output_dir / f"scene_{scene_id}_{sub_i}_pixabay_{hid}.mp4"
                            if self._download(dl, dest):
                                self.used_clip_ids_in_run.add(hid)
                                self.topic_gen.record_used_clip(hid)
                                return VisualSubClip(scene_id, sub_i, dest, "video", duration, f"pixabay:{hid}", keywords)
            except Exception:
                continue
        return None

    def _fetch_photo(
        self, scene_id: int, sub_i: int, keywords: List[str],
        duration: float, target_aspect: str, output_dir: Path,
    ) -> Optional[VisualSubClip]:
        width = 1080 if target_aspect == "9:16" else 1920
        height = 1920 if target_aspect == "9:16" else 1080

        # Try Picsum seeded photo (guaranteed high res)
        seed = hashlib.md5(f"{keywords[0]}_{scene_id}_{sub_i}".encode()).hexdigest()[:8]
        if seed not in self.used_clip_ids_in_run:
            url = f"https://picsum.photos/seed/{seed}/{width}/{height}"
            dest = output_dir / f"scene_{scene_id}_{sub_i}_photo.jpg"
            if self._download(url, dest):
                self.used_clip_ids_in_run.add(seed)
                return VisualSubClip(scene_id, sub_i, dest, "image", duration, f"picsum:{seed}", keywords)

        return None

    def _generate_kinetic_card(self, text: str, card_type: str, dest_path: Path, target_aspect: str) -> None:
        """
        Skill 4: Generates a high-contrast kinetic stat card or text card.
        - stat_card: extracts prominent numbers, displays massive highlighted digits with label.
        - text_card: bold kinetic headline typography in obsidian frame with accent borders.
        """
        width = 1080 if target_aspect == "9:16" else 1920
        height = 1920 if target_aspect == "9:16" else 1080

        img = Image.new("RGB", (width, height), (10, 12, 18))
        draw = ImageDraw.Draw(img)

        # Subtle dark obsidian gradient
        for y in range(height):
            interp = y / height
            r = int(8 * (1 - interp) + 20 * interp)
            g = int(12 * (1 - interp) + 25 * interp)
            b = int(22 * (1 - interp) + 38 * interp)
            draw.line([(0, y), (width, y)], fill=(r, g, b))

        # Neon border accent in safe zone
        margin_x = int(width * 0.08)
        margin_y = int(height * 0.18) if target_aspect == "9:16" else int(height * 0.12)
        box_w = width - 2 * margin_x
        box_h = int(height * 0.50) if target_aspect == "9:16" else int(height * 0.65)

        # Glow box outline
        glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        gdraw = ImageDraw.Draw(glow)
        accent_color = (0, 220, 255) if card_type == "stat_card" else (255, 180, 50)
        gdraw.rectangle([margin_x, margin_y, margin_x + box_w, margin_y + box_h], outline=(accent_color[0], accent_color[1], accent_color[2], 120), width=4)
        glow = glow.filter(ImageFilter.GaussianBlur(radius=8))
        img.paste(glow, (0, 0), glow)

        # Crisp inner border
        draw.rectangle([margin_x, margin_y, margin_x + box_w, margin_y + box_h], outline=accent_color, width=2)

        # Content rendering
        font_large = self._get_font(84 if target_aspect == "9:16" else 68)
        font_medium = self._get_font(42 if target_aspect == "9:16" else 36)

        if card_type == "stat_card":
            # Extract numbers like 1971, $500B, 90%, etc.
            numbers = re.findall(r"[\$€£]?\d+[\.,]?\d*[%MBKmbk]?", text)
            highlight_stat = numbers[0] if numbers else "FACT"

            # Draw massive stat number
            draw.text((width // 2, margin_y + int(box_h * 0.35)), highlight_stat, font=font_large, fill=(255, 235, 60), anchor="mm")
            # Label text below
            summary_words = " ".join([w for w in text.split() if w not in numbers][:8]).upper()
            draw.text((width // 2, margin_y + int(box_h * 0.72)), summary_words, font=font_medium, fill=(220, 230, 250), anchor="mm")
        else:
            # Text Card: 2-3 bold punchy lines
            words = text.upper().split()[:14]
            lines = []
            curr = []
            for w in words:
                curr.append(w)
                if len(" ".join(curr)) > 14:
                    lines.append(" ".join(curr))
                    curr = []
            if curr:
                lines.append(" ".join(curr))

            start_y = margin_y + int(box_h * 0.30)
            for line in lines[:3]:
                draw.text((width // 2, start_y), line, font=font_medium, fill=(255, 255, 255), anchor="mm")
                start_y += int(font_medium.size * 1.4)

        img.save(dest_path, "PNG")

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

    def _download(self, url: str, dest: Path) -> bool:
        try:
            with requests.get(url, stream=True, timeout=15) as r:
                r.raise_for_status()
                with open(dest, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            f.write(chunk)
            return True
        except Exception:
            return False
