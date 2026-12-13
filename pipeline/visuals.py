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

import base64
import hashlib
import io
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

SPACE_FALLBACK_QUERIES = [
    "carina nebula james webb",
    "pillars of creation eagle nebula",
    "andromeda galaxy",
    "orion nebula hubble",
    "crab nebula supernova",
    "whirlpool galaxy",
    "ring nebula",
    "sombrero galaxy",
    "horsehead nebula",
    "milky way galactic center",
]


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
                if sub_i == 0:
                    sub_pref = preferred_type
                elif self.config.channel.niche == "space":
                    cycle = ["image", "ai_image", "video"]
                    sub_pref = cycle[(scene_id + sub_i) % len(cycle)]
                else:
                    sub_pref = "image"

                chosen_type = self._pick_alternating_type(sub_pref, last_visual_type)
                last_visual_type = chosen_type

                sub_keywords = keywords if sub_i == 0 else keywords[1:] + [keywords[0]]

                print(f"[Visuals] Scene {scene_id}.{sub_i + 1} ({seg_duration:.1f}s) -> Type: {chosen_type} (query: {sub_keywords[0] if sub_keywords else 'cosmos'})")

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
        if self.config.channel.niche == "space":
            types_pool = ["video", "image", "ai_image", "stat_card", "text_card"]
        else:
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
        niche = (self.config.channel.niche or "space").lower()
        is_fitness_niche = niche in ("fitness", "health", "diet")
        width = 1080 if target_aspect == "9:16" else 1920
        height = 1920 if target_aspect == "9:16" else 1080

        # 0. Character Presenter: Only for fitness/health/diet niches (or explicit character_presenter outside space)
        is_narrator_scene = (
            (visual_type == "character_presenter" and niche != "space")
            or (is_fitness_niche and scene_id in [1, 6] and sub_index == 1)
        )
        if is_narrator_scene and sub_index == 1 and audio_path and audio_path.exists():
            voice = getattr(self.config.sound, "tts_voice", "")
            is_female_voice = any(k in voice.lower() for k in ["swara", "neerja", "female"])

            # Prefer real 1080x1920 MP4 narrator video over static portrait image
            if is_female_voice:
                candidates = [
                    Path("assets/characters/narrator_female.mp4"),
                    Path("assets/characters/coach_maya.mp4"),
                    Path("assets/characters/coach_maya.jpg"),
                ]
                avatar_key = "maya"
                badge_name = "COACH MAYA"
                badge_role = "Elite Fitness & Mobility"
            else:
                candidates = [
                    Path("assets/characters/narrator_male.mp4"),
                    Path("assets/characters/coach_marcus.mp4"),
                    Path("assets/characters/coach_marcus.jpg"),
                ]
                avatar_key = "marcus"
                badge_name = "COACH MARCUS"
                badge_role = "Functional Health Coach"

            coach_media = next((p for p in candidates if p.exists()), None)

            if coach_media is not None:
                dest_vid = output_dir / f"scene_{scene_id}_{sub_index}_presenter.mp4"
                offset_map = {1: 0.0, 5: 2.5, 6: 4.8}
                start_offset = offset_map.get(scene_id, float((scene_id * 1.5) % 5.0))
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
                    print(f"[Visuals] Warning: Presenter render failed: {e}. Falling back to visual search.")

        # 1. Explicit Kinetic Stat / Text Cards
        if visual_type in ("stat_card", "text_card"):
            dest = output_dir / f"scene_{scene_id}_{sub_index}_{visual_type}.png"
            self._generate_kinetic_card(scene_text, visual_type, dest, target_aspect)
            return VisualSubClip(
                scene_id=scene_id,
                sub_index=sub_index,
                file_path=dest,
                visual_type=visual_type,
                duration=duration,
                source="kinetic_card",
                keywords=keywords,
            )

        # 2. Video Clips (NASA Space Video for space niche, Pexels / Pixabay if keys set)
        if visual_type == "video":
            if niche == "space":
                nasa_vid = self._fetch_nasa_video(scene_id, sub_index, keywords, scene_text, duration, output_dir)
                if nasa_vid:
                    return nasa_vid
            if self.config.pexels_api_key and requests:
                vid = self._fetch_pexels_video(scene_id, sub_index, keywords, duration, target_aspect, output_dir)
                if vid:
                    return vid
            if self.config.pixabay_api_key and requests:
                vid = self._fetch_pixabay_video(scene_id, sub_index, keywords, duration, target_aspect, output_dir)
                if vid:
                    return vid

        # 3. Real Space Telescope Photos (NASA JWST / Hubble / Spitzer) for 'image' in space niche
        if niche == "space" and visual_type == "image":
            nasa_img = self._fetch_nasa_image(scene_id, sub_index, keywords, scene_text, duration, output_dir)
            if nasa_img:
                return nasa_img

        # 4. AI-Generated Image (Gemini Image -> Pollinations Pro FLUX -> HF FLUX -> Pollinations fallback)
        ai_clip = self._fetch_ai_image(scene_id, sub_index, keywords, scene_text, duration, target_aspect, output_dir)
        if ai_clip:
            return ai_clip

        # 5. Secondary fallback to NASA Image for space niche if AI generation was unavailable
        if niche == "space":
            nasa_img = self._fetch_nasa_image(scene_id, sub_index, keywords, scene_text, duration, output_dir)
            if nasa_img:
                return nasa_img

        # 6. Curated Fitness Assets (only for fitness/health/diet niches)
        if is_fitness_niche:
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

        # 7. Final Fallback: Kinetic Stat Card or Text Card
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

    def _build_ai_prompt(
        self, kw: str, scene_text: str, scene_id: int, sub_i: int, target_aspect: str
    ) -> Tuple[str, str]:
        """Builds a niche-appropriate prompt and negative prompt."""
        niche = (self.config.channel.niche or "space").lower()
        aspect_phrase = "vertical 9:16 composition" if target_aspect == "9:16" else "widescreen 16:9 composition"

        if niche == "space":
            prompt = (
                f"{kw}, crisp borderless deep-space astrophotography, luminous cosmic gas and pinpoint stars, "
                f"Hubble and James Webb Space Telescope clarity, high contrast, {aspect_phrase}, ultra sharp 8k"
            )
            negative_prompt = (
                "text, watermark, signature, logo, frame, border, diagram, chart, human, gym, fitness, "
                "cartoon, blurry, out of focus, pixelated, lowres, nsfw"
            )
            return prompt, negative_prompt

        if niche in ("fitness", "health", "diet"):
            human_indicators = [
                "coach", "athlete", "model", "trainer", "person", "man", "woman", "human",
                "running", "runner", "lifting", "workout", "gym", "squat", "stretching",
                "pushup", "exercise", "body", "active", "fitness", "eyes", "face", "smiling",
            ]
            is_human_scene = any(ind in kw.lower() or ind in scene_text.lower() for ind in human_indicators)
            male_cues = ["male", "man", "guy", "boy", "men", "biceps", "triceps", "testosterone", "chest", "squat", "deadlift", "heavy"]
            is_explicit_male = any(c in kw.lower() for c in male_cues)
            is_female = ((scene_id + sub_i) % 2 == 0) and not is_explicit_male
            gender_desc = (
                "professional Indian female fitness athlete, athletic toned build, wearing high-neck athletic workout t-shirt "
                "and full-length sports joggers"
                if is_female
                else "muscular athletic Indian male fitness model, aesthetic muscular physique, broad muscular shoulders, "
                "well-developed athletic chest and muscular arms, wearing a modern fitted athletic gym workout t-shirt "
                "and training track pants"
            )
            modesty_guardrails = (
                "fully clothed in modern fitted athletic sportswear, clean gym aesthetic, family friendly, "
                "strictly compliant with YouTube community guidelines, professional sports studio lighting"
            )
            if is_human_scene:
                prompt = (
                    f"{kw}, {gender_desc}, {modesty_guardrails}, {aspect_phrase}, "
                    f"photorealistic 8k, sharp focus, vibrant colors, cinematic studio lighting"
                )
            else:
                prompt = (
                    f"{kw}, {niche} concept, clean studio setup, family friendly, "
                    f"{aspect_phrase}, photorealistic 8k, sharp focus, cinematic lighting"
                )
        else:
            prompt = (
                f"{kw}, {niche} documentary aesthetic, atmospheric cinematic lighting, "
                f"{aspect_phrase}, photorealistic 8k, sharp focus, family friendly"
            )

        negative_prompt = (
            "nsfw, nude, naked, revealing, cleavage, bikini, underwear, shirtless, bare chest, bare torso, "
            "erotic, suggestive, sexy, belly exposure, low cut, transparent clothes, distorted body, bad anatomy, vulgar, offensive"
        )
        return prompt, negative_prompt

    def _validate_and_save_image(
        self,
        img_data: bytes,
        cache_file: Path,
        dest: Path,
        min_short_side: int = 0,
        reject_white_slides: bool = False,
        upscale_min: Optional[Tuple[int, int]] = None,
    ) -> bool:
        """Validates image bytes, resolution, and visual quality before saving JPEG."""
        if not img_data or len(img_data) <= 15000:
            return False
        try:
            with Image.open(io.BytesIO(img_data)) as im:
                rgb = im.convert("RGB")
                if min_short_side and min(rgb.width, rgb.height) < min_short_side:
                    return False
                if reject_white_slides:
                    thumb = rgb.resize((64, 64), Image.Resampling.BILINEAR)
                    pixels = list(thumb.getdata())
                    white_px = sum(1 for r, g, b in pixels if r > 235 and g > 235 and b > 235)
                    if white_px / len(pixels) > 0.45:
                        return False
                if upscale_min and (rgb.width < upscale_min[0] or rgb.height < upscale_min[1]):
                    scale = max(upscale_min[0] / rgb.width, upscale_min[1] / rgb.height)
                    if scale > 1.05:
                        new_w = int(round(rgb.width * scale))
                        new_h = int(round(rgb.height * scale))
                        rgb = rgb.resize((new_w, new_h), Image.Resampling.LANCZOS)
                        rgb = rgb.filter(ImageFilter.UnsharpMask(radius=1.1, percent=85, threshold=3))
                rgb.save(cache_file, "JPEG", quality=93)
            shutil.copyfile(cache_file, dest)
            return True
        except Exception:
            return False

    def _generate_gemini_image(self, prompt: str, target_aspect: str) -> Optional[Tuple[bytes, str]]:
        """Generates an image using Google Gemini / Imagen API when GEMINI_API_KEY is available."""
        api_key = self.config.gemini_api_key
        if not api_key or not requests:
            return None
        model = self.config.image_gen.gemini_model
        try:
            if model.startswith("imagen-"):
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:predict?key={api_key}"
                payload = {
                    "instances": [{"prompt": prompt}],
                    "parameters": {"sampleCount": 1, "aspectRatio": target_aspect},
                }
                res = requests.post(url, json=payload, timeout=35)
                if res.status_code == 200:
                    preds = res.json().get("predictions", [])
                    b64 = preds[0].get("bytesBase64Encoded") if preds else None
                    if b64:
                        return base64.b64decode(b64), f"gemini_imagen:{model}"
            else:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
                payload = {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "responseModalities": ["IMAGE"],
                        "imageConfig": {"aspectRatio": target_aspect},
                    },
                }
                res = requests.post(url, json=payload, timeout=35)
                if res.status_code == 200:
                    candidates = res.json().get("candidates", [])
                    parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
                    for part in parts:
                        inline = part.get("inlineData") or part.get("inline_data")
                        if inline and inline.get("data"):
                            return base64.b64decode(inline["data"]), f"gemini_image:{model}"
        except Exception as e:
            print(f"  [AI Visual Notice] Gemini image provider skipped: {e}")
        return None

    def _generate_pollinations_pro_image(
        self, prompt: str, negative_prompt: str, width: int, height: int, seed: int
    ) -> Optional[Tuple[bytes, str]]:
        """Generates a high-quality image via gen.pollinations.ai (FLUX 1.1 Pro / FLUX.2 Flex) using POLLINATIONS_API_KEY."""
        api_key = self.config.pollinations_api_key
        if not api_key or not requests:
            return None
        model = self.config.image_gen.pollinations_model
        encoded_prompt = urllib.parse.quote(prompt)
        encoded_neg = urllib.parse.quote(negative_prompt)
        url = (
            f"https://gen.pollinations.ai/image/{encoded_prompt}"
            f"?model={urllib.parse.quote(model)}&width={width}&height={height}&nologo=true&seed={seed}&negative={encoded_neg}"
        )
        try:
            res = requests.get(url, headers={"Authorization": f"Bearer {api_key}"}, timeout=30)
            if res.status_code == 200 and len(res.content) > 15000:
                return res.content, f"pollinations_pro:{model}"
        except Exception as e:
            print(f"  [AI Visual Notice] Pollinations Pro skipped: {e}")
        return None

    def _generate_hf_image(self, prompt: str, width: int, height: int) -> Optional[Tuple[bytes, str]]:
        """Generates an image via Hugging Face Inference Router (FLUX.1-dev / FLUX.1-schnell) using HF_TOKEN."""
        token = self.config.hf_token
        if not token or not requests:
            return None
        w_hf, h_hf = (768, 1344) if height > width else (1344, 768)
        models = [self.config.image_gen.huggingface_model, "black-forest-labs/FLUX.1-schnell"]
        for model in dict.fromkeys(models):
            try:
                url = f"https://router.huggingface.co/hf-inference/models/{model}"
                res = requests.post(
                    url,
                    headers={"Authorization": f"Bearer {token}"},
                    json={"inputs": prompt, "parameters": {"width": w_hf, "height": h_hf}},
                    timeout=35,
                )
                if res.status_code == 200 and len(res.content) > 15000:
                    return res.content, f"hf_flux:{model.split('/')[-1]}"
            except Exception as e:
                print(f"  [AI Visual Notice] Hugging Face ({model}) skipped: {e}")
        return None

    def _generate_pollinations_fallback_image(
        self, prompt: str, negative_prompt: str, width: int, height: int, seed: int
    ) -> Optional[Tuple[bytes, str]]:
        """Keyless fallback image generation via image.pollinations.ai."""
        model = self.config.image_gen.fallback_pollinations_model
        encoded_prompt = urllib.parse.quote(prompt)
        encoded_neg = urllib.parse.quote(negative_prompt)
        url = (
            f"https://image.pollinations.ai/prompt/{encoded_prompt}"
            f"?width={width}&height={height}&nologo=true&enhance=true&model={urllib.parse.quote(model)}&seed={seed}&negative={encoded_neg}"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"})
        with urllib.request.urlopen(req, timeout=22) as response:
            img_data = response.read()
            if len(img_data) > 15000:
                return img_data, f"pollinations:{model}"
        return None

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
        """Generates a high-resolution, niche-matched AI visual using the configured model priority chain."""
        kw = "space nebula"
        try:
            width = 1080 if target_aspect == "9:16" else 1920
            height = 1920 if target_aspect == "9:16" else 1080

            raw_kw = keywords[0] if keywords else (
                "cosmic nebula galaxy" if self.config.channel.niche == "space" else "cinematic concept"
            )
            kw = self._sanitize_visual_query(raw_kw)
            prompt, negative_prompt = self._build_ai_prompt(kw, scene_text, scene_id, sub_i, target_aspect)

            cache_hash = hashlib.md5(f"{prompt}_{target_aspect}_{sub_i}".encode()).hexdigest()
            cache_file = self.cache_dir / f"ai_{cache_hash}.jpg"
            dest = output_dir / f"scene_{scene_id}_{sub_i}_ai.jpg"

            if cache_file.exists() and cache_file.stat().st_size > 15000:
                if str(cache_file) not in self.used_clip_ids_in_run:
                    shutil.copyfile(cache_file, dest)
                    self.used_clip_ids_in_run.add(str(cache_file))
                    return VisualSubClip(scene_id, sub_i, dest, "image", duration, "ai_image_cached", keywords)

            seed = (scene_id * 1337 + sub_i * 883) % 999999
            provider_handlers = {
                "gemini": lambda: self._generate_gemini_image(prompt, target_aspect),
                "pollinations_pro": lambda: self._generate_pollinations_pro_image(prompt, negative_prompt, width, height, seed),
                "huggingface": lambda: self._generate_hf_image(prompt, width, height),
                "pollinations": lambda: self._generate_pollinations_fallback_image(prompt, negative_prompt, width, height, seed),
            }

            for provider_name in self.config.image_gen.provider_order:
                handler = provider_handlers.get(provider_name)
                if not handler:
                    continue
                result = handler()
                if result:
                    img_data, source_label = result
                    if self._validate_and_save_image(img_data, cache_file, dest, upscale_min=(width, height)):
                        self.used_clip_ids_in_run.add(str(cache_file))
                        print(f"  [AI Visual] Generated via {source_label}: {kw} ({len(img_data)} bytes)")
                        return VisualSubClip(scene_id, sub_i, dest, "image", duration, source_label, keywords)
        except Exception as e:
            print(f"  [AI Visual Notice] Could not fetch '{kw}': {e}. Falling back.")
        return None

    def _build_space_search_queries(self, keywords: List[str], scene_text: str, scene_id: int, sub_i: int) -> List[str]:
        """Builds prioritized NASA search queries emphasizing nebulae, galaxies, and cosmic objects."""
        queries: List[str] = []
        combined = (" ".join(keywords) + " " + scene_text).lower()
        astro_terms = [
            "pillars of creation", "carina nebula", "orion nebula", "crab nebula", "ring nebula",
            "horsehead nebula", "andromeda galaxy", "whirlpool galaxy", "sombrero galaxy",
            "milky way", "nebula", "galaxy", "black hole", "supernova", "neutron star",
            "pulsar", "jupiter", "saturn", "venus", "james webb", "hubble", "exoplanet",
        ]
        for term in astro_terms:
            if term in combined and term not in queries:
                queries.append(term)
        for kw in keywords[:3]:
            cleaned = kw.strip()
            if cleaned and cleaned.lower() not in [q.lower() for q in queries]:
                queries.append(cleaned)
        offset = (scene_id + sub_i) % len(SPACE_FALLBACK_QUERIES)
        rotated = SPACE_FALLBACK_QUERIES[offset:] + SPACE_FALLBACK_QUERIES[:offset]
        for q in rotated:
            if q not in queries:
                queries.append(q)
        return queries[:6]

    def _is_valid_space_item(self, data: Dict[str, Any], query: str, is_video: bool = False) -> bool:
        """Filters out talk-shows, press briefings, cleanrooms, people, and white chart slides from NASA search."""
        nasa_id = str(data.get("nasa_id", "")).strip()
        center = str(data.get("center", "")).strip().upper()
        title = str(data.get("title", "")).lower()
        desc = str(data.get("description", "")).lower()
        kws = " ".join(str(k) for k in data.get("keywords", [])).lower()
        meta_blob = f"{nasa_id.lower()} {title} {desc} {kws}"

        # Exclude non-science press/human/launch centers unless clearly telescope data
        if any(center.startswith(c) for c in ("HQ", "JSC", "KSC", "ARC", "MSFC", "LARC", "GRC", "DFRC", "AFRC")):
            return False

        blocked_terms = [
            "interview", "asknasa", "this week", "what's up", "whats up", "media day",
            "briefing", "keynote", "symposium", "address", "conference", "town hall",
            "podcast", "panel", "speaker", "award", "ceremony", "portrait", "headshot",
            "by touch", "braille", "tactile", "cleanroom", "technician", "engineer",
            "astronauts return", "crew-", "poster", "infographic", "diagram", "chart",
            "graph", "spectrum", "contour", "plot", "logo", "badge", "patch", "calendar",
            "skywatching", "classroom", "lesson", "student", "launch pad", "ksc_", "jsc20",
        ]
        if any(term in meta_blob for term in blocked_terms):
            return False

        # Subject relevance check: ensure image/video actually depicts the astronomical subject queried
        generic_words = {
            "space", "deep", "cosmos", "cosmic", "hubble", "james", "webb", "telescope",
            "simulation", "visualization", "flythrough", "stars", "starfield", "glowing",
            "dust", "nasa", "esa", "spitzer", "view", "image", "evolution", "bright",
        }
        q_tokens = [t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) > 2 and t not in generic_words]
        title_and_kws = f"{title} {kws}"
        if q_tokens:
            if not any(t in title_and_kws for t in q_tokens):
                return False
        elif is_video:
            if not any(w in title_and_kws for w in ("nebula", "galaxy", "galaxies", "black hole", "supernova", "pulsar", "cosmos", "stars")):
                return False
        return True

    def _fetch_nasa_image(
        self,
        scene_id: int,
        sub_i: int,
        keywords: List[str],
        scene_text: str,
        duration: float,
        output_dir: Path,
    ) -> Optional[VisualSubClip]:
        """Fetches real high-res Hubble/JWST/Spitzer space images from NASA Image Library (no API key needed)."""
        if not requests:
            return None
        queries = self._build_space_search_queries(keywords, scene_text, scene_id, sub_i)
        for q in queries:
            try:
                url = f"https://images-api.nasa.gov/search?q={urllib.parse.quote(q)}&media_type=image&page_size=15"
                res = requests.get(url, timeout=10)
                if res.status_code != 200:
                    continue
                items = res.json().get("collection", {}).get("items", [])
                for item in items:
                    data_list = item.get("data", [])
                    if not data_list or not self._is_valid_space_item(data_list[0], q, is_video=False):
                        continue
                    nasa_id = str(data_list[0].get("nasa_id", "")).strip()
                    if not nasa_id or nasa_id in self.used_clip_ids_in_run or nasa_id in self.topic_gen.get_used_clip_ids():
                        continue
                    safe_id = re.sub(r"[^\w.-]", "_", nasa_id)[:60]
                    cache_file = self.cache_dir / f"nasa_{safe_id}.jpg"
                    dest = output_dir / f"scene_{scene_id}_{sub_i}_nasa_{safe_id}.jpg"

                    if cache_file.exists() and cache_file.stat().st_size > 20000:
                        shutil.copyfile(cache_file, dest)
                        self.used_clip_ids_in_run.add(nasa_id)
                        self.topic_gen.record_used_clip(nasa_id)
                        return VisualSubClip(scene_id, sub_i, dest, "image", duration, f"nasa_image:{nasa_id}", keywords)

                    col_href = item.get("href", "").replace("http://", "https://").replace(" ", "%20")
                    if not col_href:
                        continue
                    col_res = requests.get(col_href, timeout=10)
                    if col_res.status_code != 200:
                        continue
                    assets = col_res.json()
                    chosen_url = (
                        next((u for u in assets if "~large.jpg" in u), None)
                        or next((u for u in assets if "~orig.jpg" in u), None)
                        or next((u for u in assets if u.lower().endswith(".jpg") and "~thumb" not in u and "~small" not in u), None)
                        or next((u for u in assets if "~medium.jpg" in u), None)
                    )
                    if not chosen_url:
                        continue
                    chosen_url = chosen_url.replace("http://", "https://").replace(" ", "%20")
                    img_res = requests.get(chosen_url, timeout=15)
                    if img_res.status_code == 200 and len(img_res.content) <= 15 * 1024 * 1024:
                        if self._validate_and_save_image(
                            img_res.content,
                            cache_file,
                            dest,
                            min_short_side=850,
                            reject_white_slides=True,
                        ):
                            self.used_clip_ids_in_run.add(nasa_id)
                            self.topic_gen.record_used_clip(nasa_id)
                            print(f"  [NASA Image] Fetched '{data_list[0].get('title', nasa_id)[:55]}' (query: {q})")
                            return VisualSubClip(scene_id, sub_i, dest, "image", duration, f"nasa_image:{nasa_id}", keywords)
            except Exception:
                continue
        return None

    def _fetch_nasa_video(
        self,
        scene_id: int,
        sub_i: int,
        keywords: List[str],
        scene_text: str,
        duration: float,
        output_dir: Path,
    ) -> Optional[VisualSubClip]:
        """Fetches real space videos/visualizations from NASA Video Library (no API key needed)."""
        if not requests:
            return None
        queries = self._build_space_search_queries(keywords, scene_text, scene_id, sub_i)
        for q in queries:
            try:
                url = f"https://images-api.nasa.gov/search?q={urllib.parse.quote(q)}&media_type=video&page_size=10"
                res = requests.get(url, timeout=10)
                if res.status_code != 200:
                    continue
                items = res.json().get("collection", {}).get("items", [])
                for item in items:
                    data_list = item.get("data", [])
                    if not data_list or not self._is_valid_space_item(data_list[0], q, is_video=True):
                        continue
                    nasa_id = str(data_list[0].get("nasa_id", "")).strip()
                    if not nasa_id or nasa_id in self.used_clip_ids_in_run or nasa_id in self.topic_gen.get_used_clip_ids():
                        continue
                    safe_id = re.sub(r"[^\w.-]", "_", nasa_id)[:60]
                    cache_file = self.cache_dir / f"nasa_{safe_id}.mp4"
                    dest = output_dir / f"scene_{scene_id}_{sub_i}_nasa_{safe_id}.mp4"

                    if cache_file.exists() and cache_file.stat().st_size > 50000:
                        shutil.copyfile(cache_file, dest)
                        self.used_clip_ids_in_run.add(nasa_id)
                        self.topic_gen.record_used_clip(nasa_id)
                        return VisualSubClip(scene_id, sub_i, dest, "video", duration, f"nasa_video:{nasa_id}", keywords)

                    col_href = item.get("href", "").replace("http://", "https://").replace(" ", "%20")
                    if not col_href:
                        continue
                    col_res = requests.get(col_href, timeout=10)
                    if col_res.status_code != 200:
                        continue
                    assets = col_res.json()
                    chosen_url = (
                        next((u for u in assets if "~medium.mp4" in u), None)
                        or next((u for u in assets if "~large.mp4" in u), None)
                        or next((u for u in assets if "~mobile.mp4" in u), None)
                        or next((u for u in assets if u.lower().endswith(".mp4") and "~preview" not in u), None)
                    )
                    if not chosen_url:
                        continue
                    chosen_url = chosen_url.replace("http://", "https://").replace(" ", "%20")
                    if self._download(chosen_url, cache_file, max_bytes=45 * 1024 * 1024) and cache_file.stat().st_size > 50000:
                        shutil.copyfile(cache_file, dest)
                        self.used_clip_ids_in_run.add(nasa_id)
                        self.topic_gen.record_used_clip(nasa_id)
                        print(f"  [NASA Video] Fetched '{data_list[0].get('title', nasa_id)[:55]}' (query: {q})")
                        return VisualSubClip(scene_id, sub_i, dest, "video", duration, f"nasa_video:{nasa_id}", keywords)
            except Exception:
                continue
        return None

    def _niche_video_search_term(self, kw: str) -> str:
        """Builds a niche-appropriate stock video search term."""
        niche = (self.config.channel.niche or "space").lower()
        if niche in ("fitness", "health", "diet"):
            is_male = any(c in kw.lower() for c in ["male", "man", "guy", "biceps", "triceps", "chest", "squat", "deadlift"])
            return f"{kw} muscular athlete gym" if is_male else f"{kw} fitness workout"
        if niche == "space":
            if any(w in kw.lower() for w in ["nebula", "galaxy", "space", "cosmos", "star", "planet", "black hole"]):
                return kw
            return f"{kw} space cosmos nebula"
        return f"{kw} {niche}"

    def _fetch_pexels_video(
        self, scene_id: int, sub_i: int, keywords: List[str],
        duration: float, target_aspect: str, output_dir: Path,
    ) -> Optional[VisualSubClip]:
        orient = "portrait" if target_aspect == "9:16" else "landscape"
        for raw_kw in keywords[:3]:
            kw = self._sanitize_visual_query(raw_kw)
            search_term = self._niche_video_search_term(kw)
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
            search_term = self._niche_video_search_term(kw)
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

    def _download(self, url: str, dest: Path, max_bytes: Optional[int] = None) -> bool:
        try:
            with requests.get(url, stream=True, timeout=15) as r:
                r.raise_for_status()
                if max_bytes:
                    cl = r.headers.get("Content-Length")
                    if cl and cl.isdigit() and int(cl) > max_bytes:
                        return False
                written = 0
                with open(dest, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            written += len(chunk)
                            if max_bytes and written > max_bytes:
                                f.close()
                                dest.unlink(missing_ok=True)
                                return False
                            f.write(chunk)
            return True
        except Exception:
            dest.unlink(missing_ok=True)
            return False
