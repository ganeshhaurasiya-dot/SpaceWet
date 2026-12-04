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
import shutil
import urllib.parse
import urllib.request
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
        self.presenter_clip_used: bool = False
        self.used_presenter_media: set = set()
        self.is_nutrition_or_lifestyle_run: bool = False

    @staticmethod
    def _is_nutrition_or_lifestyle(text: str) -> bool:
        """Detects food, nutrition, kitchen, hydration, sleep, or disease-prevention topics."""
        lower = text.lower()
        nutrition_cues = [
            "food", "foods", "nutrition", "diet", "kitchen", "meal", "eat", "khana", "khane",
            "water", "paani", "drink", "peene", "coffee", "tea", "chai", "sugar", "chini",
            "egg", "eggs", "ande", "protein", "paneer", "soya", "oats", "banana", "kela",
            "shake", "smoothie", "peanut", "dahi", "chaas", "haldi", "jeera", "adrak",
            "ghee", "apple cider", "vinegar", "weight gain", "vajan", "gut", "liver",
            "digestion", "bloating", "diabetes", "blood pressure", "heart", "artery",
            "cholesterol", "vitamin", "immune", "immunity", "disease", "bimari", "sleep",
            "neend", "sunlight", "dhoop", "salad", "fruit", "breakfast", "fasting",
        ]
        workout_cues = [
            "squat", "squats", "deadlift", "bench press", "dumbbell", "barbell",
            "biceps", "triceps", "chest", "lifting", "lunges", "gym", "workout",
            "pullup", "pushup", "calisthenics",
        ]
        n_hits = sum(1 for c in nutrition_cues if c in lower)
        w_hits = sum(1 for c in workout_cues if c in lower)
        return n_hits > 0 and n_hits >= w_hits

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
        self.presenter_clip_used = False
        self.used_presenter_media.clear()

        topic_blob = " ".join(
            f"{getattr(s, 'caption_text', '') or getattr(s, 'narration', '')} {' '.join(getattr(s, 'visual_keywords', []))}"
            for s in scenes
        )
        self.is_nutrition_or_lifestyle_run = self._is_nutrition_or_lifestyle(topic_blob)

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
                    scene_text=(getattr(scene, "caption_text", None) or getattr(scene, "narration", "")),
                    target_aspect=target_aspect,
                    output_dir=output_dir,
                    audio_path=audio_path,
                )
                subclips.append(clip)

        return subclips

    def _pick_alternating_type(self, preferred: str, last_type: str) -> str:
        """Ensures consecutive visuals never share the same type."""
        types_pool = ["ai_image", "stat_card", "image", "text_card"]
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
        query = keywords[0] if keywords else "fitness health lifestyle"
        width = 1080 if target_aspect == "9:16" else 1920
        height = 1920 if target_aspect == "9:16" else 1080

        # 0. Character Presenter / Hook Host Clip:
        # Limit the bundled Coach Maya dumbbell-lunge overlay to AT MOST ONCE per video
        # (2-3s opening hook only), and for nutrition/food/lifestyle topics prefer
        # kitchen/lifestyle video or AI visuals instead of heavy dumbbell lunges.
        is_hook_slot = (scene_id == 1 and sub_index == 1)
        wants_presenter = (visual_type == "character_presenter") or is_hook_slot
        is_nutrition_scene = self.is_nutrition_or_lifestyle_run or self._is_nutrition_or_lifestyle(
            f"{query} {scene_text}"
        )

        if wants_presenter and sub_index == 1 and audio_path and audio_path.exists():
            # For nutrition/food videos, prefer a kitchen/lifestyle video clip first instead of dumbbell lunges
            if is_nutrition_scene:
                lifestyle_kw = [f"{keywords[0]} kitchen healthy lifestyle" if keywords else "healthy kitchen nutrition lifestyle"] + keywords
                if self.config.pexels_api_key and requests:
                    vid = self._fetch_pexels_video(scene_id, sub_index, lifestyle_kw, duration, target_aspect, output_dir)
                    if vid:
                        return vid
                if self.config.pixabay_api_key and requests:
                    vid = self._fetch_pixabay_video(scene_id, sub_index, lifestyle_kw, duration, target_aspect, output_dir)
                    if vid:
                        return vid

            if not self.presenter_clip_used:
                voice = getattr(self.config.sound, "tts_voice", "")
                is_female_voice = any(k in voice.lower() for k in ["swara", "neerja", "female"])

                # For nutrition/food topics, avoid heavy dumbbell-lunge narrator_female.mp4;
                # prefer topic-matched lifestyle visual unless an explicit workout clip is appropriate.
                if is_female_voice and is_nutrition_scene:
                    coach_media = None
                elif is_female_voice:
                    candidates = [
                        Path("assets/characters/narrator_female.mp4"),
                        Path("assets/characters/coach_maya.mp4"),
                        Path("assets/characters/coach_maya.jpg"),
                    ]
                    avatar_key = "maya"
                    badge_name = "COACH MAYA"
                    badge_role = "Elite Fitness & Mobility"
                    coach_media = next((p for p in candidates if p.exists() and str(p) not in self.used_presenter_media), None)
                else:
                    candidates = [
                        Path("assets/characters/narrator_male.mp4"),
                        Path("assets/characters/coach_marcus.mp4"),
                        Path("assets/characters/coach_marcus.jpg"),
                    ]
                    avatar_key = "marcus"
                    badge_name = "COACH MARCUS"
                    badge_role = "Functional Health Coach"
                    coach_media = next((p for p in candidates if p.exists() and str(p) not in self.used_presenter_media), None)

                if coach_media is not None:
                    dest_vid = output_dir / f"scene_{scene_id}_{sub_index}_presenter.mp4"
                    start_offset = 0.0 if scene_id == 1 else float((scene_id * 1.5) % 5.0)
                    try:
                        presenter = CharacterPresenter(coach_media, avatar_key=avatar_key)
                        presenter.render_talking_clip(
                            audio_path=audio_path,
                            dest_video_path=dest_vid,
                            duration_sec=duration,
                            width=width,
                            height=height,
                            fps=self.config.video.fps,
                            layout="full",
                            badge_name=badge_name,
                            badge_role=badge_role,
                            start_offset_sec=start_offset,
                        )
                        self.presenter_clip_used = True
                        self.used_presenter_media.add(str(coach_media))
                        self.used_clip_ids_in_run.add(f"presenter_{scene_id}_{sub_index}")
                        source_tag = (
                            f"narrator_video:{coach_media.name}"
                            if coach_media.suffix.lower() in [".mp4", ".mov", ".webm"]
                            else f"character_presenter:{coach_media.name}"
                        )
                        return VisualSubClip(
                            scene_id=scene_id,
                            sub_index=sub_index,
                            file_path=dest_vid,
                            visual_type="video",
                            duration=duration,
                            source=source_tag,
                            keywords=keywords,
                        )
                    except Exception as e:
                        print(f"[Visuals] Warning: Presenter render failed: {e}. Falling back to AI image.")

        # 1. Stock Video (Pexels / Pixabay if API keys provided) for video scenes
        if visual_type == "video":
            if self.config.pexels_api_key and requests:
                vid = self._fetch_pexels_video(scene_id, sub_index, keywords, duration, target_aspect, output_dir)
                if vid:
                    return vid
            if self.config.pixabay_api_key and requests:
                vid = self._fetch_pixabay_video(scene_id, sub_index, keywords, duration, target_aspect, output_dir)
                if vid:
                    return vid

        # 2. AI-Generated Relevant Image (Pollinations AI Flux / SDXL)
        # High quality visual uniquely matching the sentence narration
        ai_clip = self._fetch_ai_image(scene_id, sub_index, keywords, scene_text, duration, target_aspect, output_dir)
        if ai_clip:
            return ai_clip

        # 2b. Relatable Curated Niche Assets with Strict Anti-Duplication
        asset_rules = [
            (["sugar", "sweet", "chini", "meetha", "glucose", "danger"], "sugar_cubes_danger.jpg"),
            (["pure water", "lemon water", "hydration", "fresh water"], "pure_water_glass_morning.jpg"),
            (["water", "paani", "mineral", "glass", "sip"], "healthy_morning_water.jpg"),
            (["brain", "dopamine", "synapse", "focus", "mind", "dimag", "mental"], "brain_focus_dopamine.jpg"),
            (["food", "diet", "protein", "egg", "nutrition", "plate", "meal", "eating", "clean"], "clean_nutrition_plate.jpg"),
            (["run", "runner", "running", "jog", "cardio", "stamina", "trail", "active", "sunrise"], "athletic_runner_sunrise.jpg"),
            (["sleep", "neend", "insomnia", "bed", "rest", "night", "dark room"], "peaceful_sleep_bedroom.jpg"),
            (["gym", "workout", "lifting", "training", "weights", "exercise", "abs", "crunches"], "gym_workout_action.jpg"),
        ]
        all_kw_str = " ".join(keywords).lower() + " " + scene_text.lower()
        for triggers, filename in asset_rules:
            if any(t in all_kw_str for t in triggers):
                candidate = Path(f"assets/fitness/{filename}")
                if candidate.exists() and str(candidate) not in self.used_clip_ids_in_run:
                    self.used_clip_ids_in_run.add(str(candidate))
                    return VisualSubClip(
                        scene_id=scene_id,
                        sub_index=sub_index,
                        file_path=candidate,
                        visual_type="image",
                        duration=duration,
                        source=f"curated_{candidate.stem}",
                        keywords=keywords,
                    )

        # 3. Kinetic Stat Card or Text Card (High-contrast obsidian neon graphics)
        card_type = "stat_card" if visual_type == "stat_card" else "text_card"
        dest = output_dir / f"scene_{scene_id}_{sub_index}_{card_type}.png"
        self._generate_kinetic_card(scene_text, card_type, dest, target_aspect)
        return VisualSubClip(
            scene_id=scene_id,
            sub_index=sub_index,
            file_path=dest,
            visual_type=card_type,
            duration=duration,
            source="kinetic_card",
            keywords=keywords,
        )

    def _sanitize_visual_query(self, query: str) -> str:
        """Strips explicit/revealing keywords to ensure family-safe YouTube compliance."""
        replacements = [
            (r"\b(abs|abdominal|six-pack|six pack)\b", "core athletic fitness"),
            (r"\b(belly|tummy)\b", "waistline"),
            (r"\b(bikini|swimsuit|underwear|lingerie|bra|sports bra)\b", "athletic sports t-shirt"),
            (r"\b(shirtless|bare chest|bare torso|nude|naked|cleavage)\b", "athletic gym workout t-shirt"),
            (r"\b(sexy|hot|erotic|sensual)\b", "athletic energetic"),
        ]
        cleaned = query
        for pattern, rep in replacements:
            cleaned = re.sub(pattern, rep, cleaned, flags=re.IGNORECASE)
        return cleaned.strip()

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
        """Fetches a high-resolution, family-safe, sentence-matched AI visual via Pollinations AI Flux with caching."""
        try:
            width = 1080 if target_aspect == "9:16" else 1920
            height = 1920 if target_aspect == "9:16" else 1080

            # Select and sanitize keyword variant for this sub-clip
            kw_idx = (sub_i - 1) % len(keywords) if keywords else 0
            raw_kw = keywords[kw_idx] if keywords else "fitness health"
            kw = self._sanitize_visual_query(raw_kw)

            # Check if visual depicts a person / workout / athlete
            human_indicators = [
                "coach", "athlete", "model", "trainer", "person", "man", "woman", "human",
                "running", "runner", "lifting", "workout", "gym", "squat", "stretching",
                "pushup", "exercise", "body", "active", "fitness", "eyes", "face", "smiling"
            ]
            is_human_scene = any(ind in kw.lower() or ind in scene_text.lower() for ind in human_indicators)

            # Check if keywords specifically focus on male training / upper body
            male_cues = ["male", "man", "guy", "boy", "men", "biceps", "triceps", "testosterone", "chest", "squat", "deadlift", "heavy"]
            is_explicit_male = any(c in kw.lower() for c in male_cues)

            # Alternate between male and female athletic models in clean, modest sportswear
            is_female = ((scene_id + sub_i) % 2 == 0) and not is_explicit_male
            if is_female:
                gender_desc = (
                    "professional Indian female fitness athlete, athletic toned build, wearing high-neck athletic workout t-shirt "
                    "and full-length sports joggers"
                )
            else:
                gender_desc = (
                    "muscular athletic Indian male fitness model, aesthetic muscular physique, broad muscular shoulders, "
                    "well-developed athletic chest and muscular arms, wearing a modern fitted athletic gym workout t-shirt "
                    "and training track pants"
                )

            modesty_guardrails = (
                "fully clothed in modern fitted athletic sportswear, clean gym aesthetic, family friendly, "
                "strictly compliant with YouTube community guidelines, professional sports studio lighting"
            )

            if is_human_scene:
                prompt = (
                    f"{kw}, {gender_desc}, {modesty_guardrails}, vertical 9:16 composition, "
                    f"photorealistic 8k, sharp focus, vibrant colors, cinematic studio lighting"
                )
            else:
                prompt = (
                    f"{kw}, {self.config.channel.niche} concept, clean studio setup, family friendly, "
                    f"vertical 9:16 composition, photorealistic 8k, sharp focus, cinematic lighting"
                )

            negative_prompt = (
                "nsfw, nude, naked, revealing, cleavage, bikini, underwear, shirtless, bare chest, bare torso, "
                "erotic, suggestive, sexy, belly exposure, low cut, transparent clothes, distorted body, bad anatomy, vulgar, offensive"
            )

            cache_hash = hashlib.md5(f"{prompt}_{target_aspect}_{sub_i}".encode()).hexdigest()
            cache_file = self.cache_dir / f"ai_{cache_hash}.jpg"
            dest = output_dir / f"scene_{scene_id}_{sub_i}_ai.jpg"

            # Check cache
            if cache_file.exists() and cache_file.stat().st_size > 15000:
                if str(cache_file) not in self.used_clip_ids_in_run:
                    shutil.copyfile(cache_file, dest)
                    self.used_clip_ids_in_run.add(str(cache_file))
                    return VisualSubClip(scene_id, sub_i, dest, "image", duration, "pollinations_ai_cached", keywords)

            # Online fetch
            encoded_prompt = urllib.parse.quote(prompt)
            encoded_neg = urllib.parse.quote(negative_prompt)
            seed = (scene_id * 1337 + sub_i * 883) % 999999
            url = (
                f"https://image.pollinations.ai/prompt/{encoded_prompt}"
                f"?width={width}&height={height}&nologo=true&model=flux&seed={seed}&negative={encoded_neg}"
            )
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"})
            with urllib.request.urlopen(req, timeout=14) as response:
                img_data = response.read()
                if len(img_data) > 15000:
                    with open(cache_file, "wb") as f:
                        f.write(img_data)
                    shutil.copyfile(cache_file, dest)
                    self.used_clip_ids_in_run.add(str(cache_file))
                    print(f"  [AI Visual] Successfully generated safe visual: {kw} (Size: {len(img_data)} bytes)")
                    return VisualSubClip(scene_id, sub_i, dest, "image", duration, "pollinations_ai", keywords)
        except Exception as e:
            # When offline or timeout, gracefully falls back to kinetic card / asset
            print(f"  [AI Visual Notice] Could not fetch '{kw}': {e}. Falling back to animated kinetic card.")
        return None

    def _fetch_pexels_video(
        self, scene_id: int, sub_i: int, keywords: List[str],
        duration: float, target_aspect: str, output_dir: Path,
    ) -> Optional[VisualSubClip]:
        orient = "portrait" if target_aspect == "9:16" else "landscape"
        for raw_kw in keywords[:3]:
            kw = self._sanitize_visual_query(raw_kw)
            is_nutrition = self.is_nutrition_or_lifestyle_run or self._is_nutrition_or_lifestyle(kw)
            is_male = any(c in kw.lower() for c in ["male", "man", "guy", "biceps", "triceps", "chest", "squat", "deadlift"])
            if is_nutrition and not is_male:
                search_term = f"{kw} kitchen healthy lifestyle" if "kitchen" not in kw.lower() else kw
            elif is_male:
                search_term = f"{kw} muscular athlete gym"
            else:
                search_term = f"{kw} fitness workout"
            try:
                url = f"https://api.pexels.com/videos/search?query={urllib.parse.quote(search_term)}&per_page=8&orientation={orient}"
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
        for raw_kw in keywords[:3]:
            kw = self._sanitize_visual_query(raw_kw)
            is_nutrition = self.is_nutrition_or_lifestyle_run or self._is_nutrition_or_lifestyle(kw)
            is_male = any(c in kw.lower() for c in ["male", "man", "guy", "biceps", "triceps", "chest", "squat", "deadlift"])
            if is_nutrition and not is_male:
                search_term = f"{kw} kitchen healthy lifestyle" if "kitchen" not in kw.lower() else kw
            elif is_male:
                search_term = f"{kw} muscular gym"
            else:
                search_term = f"{kw} fitness"
            try:
                url = f"https://pixabay.com/api/videos/?key={self.config.pixabay_api_key}&q={urllib.parse.quote(search_term)}&per_page=8"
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
        is_devanagari = any("\u0900" <= c <= "\u097f" for c in text)
        font_large = self._get_font(84 if target_aspect == "9:16" else 68, devanagari=is_devanagari)
        font_medium = self._get_font(42 if target_aspect == "9:16" else 36, devanagari=is_devanagari)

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

    def _get_font(self, size: int, devanagari: bool = False) -> ImageFont.FreeTypeFont:
        if devanagari:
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
