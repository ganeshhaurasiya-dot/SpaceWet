"""
Faceless Video Automation Pipeline (v2: Rich Video Edition)
Conforming strictly to SKILLS.md.
"""

from pipeline.config import AppConfig
from pipeline.llm_provider import LLMManager, LLMProvider
from pipeline.topic_generator import TopicGenerator, TopicCandidate
from pipeline.script_writer import ScriptWriter, ScriptV2, SceneItem
from pipeline.voiceover import VoiceoverEngine, SceneAudio
from pipeline.visuals import VisualsEngine, VisualSubClip
from pipeline.captions import CaptionGenerator
from pipeline.video_assembly import VideoAssembler
from pipeline.thumbnail import ThumbnailGenerator
from pipeline.quality_gate import QualityGate, QualityReport

__all__ = [
    "AppConfig",
    "LLMManager",
    "LLMProvider",
    "TopicGenerator",
    "TopicCandidate",
    "ScriptWriter",
    "ScriptV2",
    "SceneItem",
    "VoiceoverEngine",
    "SceneAudio",
    "VisualsEngine",
    "VisualSubClip",
    "CaptionGenerator",
    "VideoAssembler",
    "ThumbnailGenerator",
    "QualityGate",
    "QualityReport",
]
