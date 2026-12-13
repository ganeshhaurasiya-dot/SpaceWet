"""
Configuration manager for the faceless video pipeline (v2: Rich Video Edition).
Loads settings from config.yaml, environment variables (.env), and CLI overrides.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import yaml
except ImportError:
    yaml = None

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

BASE_DIR = Path(__file__).resolve().parent.parent


@dataclass
class ChannelConfig:
    name: str = "Deep Horizon"
    niche: str = "space"
    language: str = "hinglish"  # hinglish | hi | en
    format: str = "shorts"
    tone: str = "mysterious"


@dataclass
class VideoConfig:
    resolution: List[int] = field(default_factory=lambda: [1080, 1920])
    fps: int = 30
    max_seconds_per_visual: float = 3.0  # Visual change every 2-3.5 seconds
    caption_words_per_chunk: int = 3     # Show 2-4 words at a time


@dataclass
class AudioConfig:
    music_volume: float = 0.10           # 8-12% under voice with auto-ducking
    target_lufs: int = -16               # Normalize loudness to -16 LUFS
    fade_in_sec: float = 1.0
    fade_out_sec: float = 2.0
    pause_between_scenes_sec: float = 0.15
    tts_engine: str = "edge-tts"
    tts_voice: str = "hi-IN-SwaraNeural" # Default Indian female conversational voice
    tts_speed_shorts: str = "+12%"
    tts_tempo_shorts: float = 1.08       # Subtle tempo boost preserving Hindi pronunciation clarity
    tts_speed_long: str = "+8%"
    tts_pitch: str = "+0Hz"


@dataclass
class CaptionsConfig:
    enabled: bool = True
    font_family: str = "Impact"
    font_size: int = 86
    font_color: str = "&H00FFFFFF"
    highlight_color: str = "&H0000FFFF"
    emphasis_color: str = "&H0000A5FF"
    outline_color: str = "&H00000000"
    outline_width: float = 5.2
    shadow_depth: float = 3.0
    safe_zone_margin_pct: float = 0.28


@dataclass
class LLMConfig:
    provider_order: List[str] = field(default_factory=lambda: ["gemini", "groq", "openrouter", "ollama"])
    gemini_model: str = "gemini-1.5-flash"
    groq_model: str = "llama-3.1-70b-versatile"
    openrouter_model: str = "meta-llama/llama-3-8b-instruct:free"
    ollama_model: str = "llama3"


@dataclass
class ImageGenConfig:
    provider_order: List[str] = field(default_factory=lambda: ["gemini", "pollinations_pro", "huggingface", "pollinations"])
    gemini_model: str = "gemini-2.5-flash-image"
    pollinations_model: str = "flux.1.1-pro"
    huggingface_model: str = "black-forest-labs/FLUX.1-dev"
    fallback_pollinations_model: str = "sana"


@dataclass
class UploadConfig:
    enabled: bool = False
    privacy: str = "private"


@dataclass
class PathsConfig:
    output_dir: Path = BASE_DIR / "output"
    history_file: Path = BASE_DIR / "data" / "history.json"
    cache_dir: Path = BASE_DIR / "data" / "cache"


@dataclass
class AppConfig:
    channel: ChannelConfig = field(default_factory=ChannelConfig)
    video: VideoConfig = field(default_factory=VideoConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)
    captions: CaptionsConfig = field(default_factory=CaptionsConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    image_gen: ImageGenConfig = field(default_factory=ImageGenConfig)
    upload: UploadConfig = field(default_factory=UploadConfig)
    paths: PathsConfig = field(default_factory=PathsConfig)

    # API Keys from .env
    pexels_api_key: Optional[str] = None
    pixabay_api_key: Optional[str] = None
    gemini_api_key: Optional[str] = None
    groq_api_key: Optional[str] = None
    openrouter_api_key: Optional[str] = None
    hf_token: Optional[str] = None
    pollinations_api_key: Optional[str] = None
    ollama_host: str = "http://localhost:11434"

    @property
    def sound(self) -> AudioConfig:
        return self.audio

    @classmethod
    def load(cls, config_path: Optional[Path] = None) -> AppConfig:
        cfg = cls()
        yaml_path = config_path or (BASE_DIR / "config.yaml")

        if yaml and yaml_path.exists():
            try:
                with open(yaml_path, "r", encoding="utf-8") as f:
                    raw = yaml.safe_load(f) or {}

                if "channel" in raw:
                    c = raw["channel"]
                    cfg.channel = ChannelConfig(
                        name=c.get("name", cfg.channel.name),
                        niche=c.get("niche", cfg.channel.niche),
                        language=c.get("language", cfg.channel.language),
                        format=c.get("format", cfg.channel.format),
                        tone=c.get("tone", cfg.channel.tone),
                    )

                if "video" in raw:
                    v = raw["video"]
                    cfg.video = VideoConfig(
                        resolution=v.get("resolution", cfg.video.resolution),
                        fps=v.get("fps", cfg.video.fps),
                        max_seconds_per_visual=float(v.get("max_seconds_per_visual", cfg.video.max_seconds_per_visual)),
                        caption_words_per_chunk=int(v.get("caption_words_per_chunk", cfg.video.caption_words_per_chunk)),
                    )

                if "audio" in raw:
                    a = raw["audio"]
                    tts = a.get("tts", {})
                    cfg.audio = AudioConfig(
                        music_volume=float(a.get("music_volume", cfg.audio.music_volume)),
                        target_lufs=int(a.get("target_lufs", cfg.audio.target_lufs)),
                        fade_in_sec=float(a.get("fade_in_sec", cfg.audio.fade_in_sec)),
                        fade_out_sec=float(a.get("fade_out_sec", cfg.audio.fade_out_sec)),
                        pause_between_scenes_sec=float(a.get("pause_between_scenes_sec", cfg.audio.pause_between_scenes_sec)),
                        tts_engine=tts.get("engine", cfg.audio.tts_engine),
                        tts_voice=tts.get("voice", cfg.audio.tts_voice),
                        tts_speed_shorts=tts.get("speed_shorts", cfg.audio.tts_speed_shorts),
                        tts_tempo_shorts=float(tts.get("tempo_shorts", cfg.audio.tts_tempo_shorts)),
                        tts_speed_long=tts.get("speed_long", cfg.audio.tts_speed_long),
                    )

                if "captions" in raw:
                    cp = raw["captions"]
                    cfg.captions = CaptionsConfig(
                        font_family=cp.get("font_family", cfg.captions.font_family),
                        font_size=int(cp.get("font_size", cfg.captions.font_size)),
                        font_color=cp.get("primary_color", cfg.captions.font_color),
                        highlight_color=cp.get("highlight_color", cfg.captions.highlight_color),
                        emphasis_color=cp.get("emphasis_color", cfg.captions.emphasis_color),
                        outline_color=cp.get("outline_color", cfg.captions.outline_color),
                        outline_width=float(cp.get("outline_width", cfg.captions.outline_width)),
                        shadow_depth=float(cp.get("shadow_depth", cfg.captions.shadow_depth)),
                        safe_zone_margin_pct=float(cp.get("safe_zone_margin_pct", cfg.captions.safe_zone_margin_pct)),
                    )

                if "llm" in raw:
                    l = raw["llm"]
                    cfg.llm = LLMConfig(
                        provider_order=l.get("provider_order", cfg.llm.provider_order),
                        gemini_model=l.get("gemini_model", cfg.llm.gemini_model),
                        groq_model=l.get("groq_model", cfg.llm.groq_model),
                        openrouter_model=l.get("openrouter_model", cfg.llm.openrouter_model),
                        ollama_model=l.get("ollama_model", cfg.llm.ollama_model),
                    )

                if "image_gen" in raw:
                    ig = raw["image_gen"]
                    cfg.image_gen = ImageGenConfig(
                        provider_order=ig.get("provider_order", cfg.image_gen.provider_order),
                        gemini_model=ig.get("gemini_model", cfg.image_gen.gemini_model),
                        pollinations_model=ig.get("pollinations_model", cfg.image_gen.pollinations_model),
                        huggingface_model=ig.get("huggingface_model", cfg.image_gen.huggingface_model),
                        fallback_pollinations_model=ig.get("fallback_pollinations_model", cfg.image_gen.fallback_pollinations_model),
                    )

                if "upload" in raw:
                    u = raw["upload"]
                    cfg.upload = UploadConfig(
                        enabled=u.get("enabled", cfg.upload.enabled),
                        privacy=u.get("privacy", cfg.upload.privacy),
                    )

                if "paths" in raw:
                    p = raw["paths"]
                    cfg.paths = PathsConfig(
                        output_dir=BASE_DIR / p.get("output_dir", "output"),
                        history_file=BASE_DIR / p.get("history_file", "data/history.json"),
                        cache_dir=BASE_DIR / p.get("cache_dir", "data/cache"),
                    )
            except Exception as e:
                print(f"[Config] Warning parsing {yaml_path}: {e}")

        # Environment keys
        cfg.pexels_api_key = os.getenv("PEXELS_API_KEY") or None
        cfg.pixabay_api_key = os.getenv("PIXABAY_API_KEY") or None
        cfg.gemini_api_key = os.getenv("GEMINI_API_KEY") or None
        cfg.groq_api_key = os.getenv("GROQ_API_KEY") or None
        cfg.openrouter_api_key = os.getenv("OPENROUTER_API_KEY") or None
        cfg.hf_token = os.getenv("HF_TOKEN") or os.getenv("HUGGINGFACE_API_KEY") or None
        cfg.pollinations_api_key = os.getenv("POLLINATIONS_API_KEY") or None
        cfg.ollama_host = os.getenv("OLLAMA_HOST", "http://localhost:11434")

        # Ensure directory structures
        cfg.paths.output_dir.mkdir(parents=True, exist_ok=True)
        cfg.paths.history_file.parent.mkdir(parents=True, exist_ok=True)
        cfg.paths.cache_dir.mkdir(parents=True, exist_ok=True)

        return cfg
