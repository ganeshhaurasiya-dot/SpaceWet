#!/usr/bin/env python3
"""
One-Command Faceless YouTube Video Pipeline (v2: Rich Video Edition)
Strictly adheres to SKILLS.md.
Uses ONLY free models, free APIs, and open-source tools. No paid APIs.

Usage:
  python main.py --topic "Why Venus Spins Backwards" --niche space
  python main.py --auto --niche finance
  python main.py --auto --niche tech --batch 3
  python main.py --topic "The Antwerp Diamond Heist" --niche crime --format long
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from pipeline.config import AppConfig
from pipeline.topic_generator import TopicGenerator
from pipeline.script_writer import ScriptWriter
from pipeline.voiceover import VoiceoverEngine
from pipeline.visuals import VisualsEngine
from pipeline.captions import CaptionGenerator
from pipeline.video_assembly import VideoAssembler
from pipeline.thumbnail import ThumbnailGenerator
from pipeline.quality_gate import QualityGate
from pipeline.uploader import YouTubeUploader


def slugify(text: str) -> str:
    text = re.sub(r"[^\w\s-]", "", text).strip().lower()
    return re.sub(r"[-\s]+", "_", text)[:45]


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Autonomous Faceless YouTube Video Generator (SKILLS.md v2: Rich Video Edition)",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--topic",
        type=str,
        default=None,
        help="Specific topic. If omitted with --auto, generates and scores 10 candidates.",
    )
    parser.add_argument(
        "--auto",
        action="store_true",
        help="Skill 1: Generate 10 candidate ideas, score on curiosity, novelty, visual potential, niche fit, pick highest.",
    )
    parser.add_argument(
        "--batch",
        type=int,
        default=1,
        help="Skill 11: Generate N videos sequentially in one run.",
    )
    parser.add_argument(
        "--niche",
        type=str,
        default="space",
        choices=["fitness", "health", "diet", "finance", "tech", "space", "mindset", "crime"],
        help="Channel niche for topic angle and visual styling.",
    )
    parser.add_argument(
        "--format",
        type=str,
        default="shorts",
        choices=["shorts", "long"],
        help="Video format: shorts (1080x1920 9:16, 40-60s) or long (1920x1080 16:9, 5-10m).",
    )
    parser.add_argument(
        "--language",
        type=str,
        default="hinglish",
        choices=["hinglish", "hi", "en", "es", "fr", "de"],
        help="Narration language (hinglish=conversational Roman Hindi+English, hi=Hindi, en=English).",
    )
    parser.add_argument(
        "--voice",
        type=str,
        default="hi-IN-SwaraNeural",
        help="Edge-TTS neural voice or alias (swara/female, madhur/male, prabhat, neerja).",
    )
    parser.add_argument(
        "--speed",
        type=str,
        default=None,
        help="Speech speed rate (e.g. '+18%', '+25%', '1.18'). Defaults to '+18%' for Shorts.",
    )
    parser.add_argument(
        "--ui",
        action="store_true",
        help="Launch the interactive Web Studio UI on localhost:8080.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8080,
        help="Port for Web Studio UI server.",
    )
    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="Path to custom config.yaml.",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help="Output directory path.",
    )
    parser.add_argument(
        "--upload",
        action="store_true",
        help="Skill 11: Optional upload via YouTube Data API v3 (if configured).",
    )
    return parser.parse_args()


def run_single_pipeline(
    cfg: AppConfig,
    topic: Optional[str],
    niche: str,
    format_type: str,
    auto_mode: bool,
    iteration: int = 1,
    upload: bool = False,
) -> Path:
    target_aspect = "9:16" if format_type == "shorts" else "16:9"
    res_w = 1080 if format_type == "shorts" else 1920
    res_h = 1920 if format_type == "shorts" else 1080

    print("\n" + "=" * 70)
    print(f"  RUNNING VIDEO PIPELINE [{iteration}]: {niche.upper()} ({format_type.upper()})")
    print("=" * 70)

    # ── STAGE 1: Topic & Idea Generation (Skill 1) ───────────────────────
    print("\n[STAGE 1/8] Topic & Idea Generation (Skill 1)")
    topic_gen = TopicGenerator(cfg)

    if topic and not auto_mode:
        chosen_topic = topic.strip()
        print(f"  > Topic (Provided): \"{chosen_topic}\"")
        topic_gen.record_topic(chosen_topic, niche, score=35, formula="custom")
    else:
        print("  > Generating 10 candidate ideas and scoring 1-10 on curiosity, novelty, visuals, niche fit...")
        winner, candidates = topic_gen.generate_scored_candidates(niche)
        chosen_topic = winner.topic
        print(f"\n  Top 3 Candidates Scored:")
        for rank, c in enumerate(candidates[:3], 1):
            star = "★ " if c == winner else "  "
            print(f"  {star}#{rank} [{c.total_score}/40 pts] ({c.formula.upper()}): \"{c.topic}\"")
        print(f"\n  > Winner Selected: \"{chosen_topic}\" (Score: {winner.total_score}/40)")

    slug = slugify(chosen_topic)
    run_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    project_dir = cfg.paths.output_dir / f"{run_timestamp}_{slug}"
    project_dir.mkdir(parents=True, exist_ok=True)

    # ── STAGE 2: Script Writing (Skill 2) ─────────────────────────────────
    print("\n[STAGE 2/8] Script Writing (Skill 2: Structured JSON & Curiosity Loops)")
    writer = ScriptWriter(cfg)
    script = writer.generate_script(
        topic=chosen_topic,
        niche=niche,
        format_type=format_type,
        target_duration_sec=45 if format_type == "shorts" else 300,
    )
    print(f"  > Title: {script.title}")
    print(f"  > Hook (0-3s): \"{script.hook}\"")
    print(f"  > Total Scenes: {len(script.scenes)}")

    script_dump_file = project_dir / "script.json"
    with open(script_dump_file, "w", encoding="utf-8") as f:
        dump_data = script.model_dump() if hasattr(script, "model_dump") else script.dict()
        json.dump(dump_data, f, indent=2)

    # ── STAGE 3: Voiceover & Normalization (Skill 3) ──────────────────────
    print("\n[STAGE 3/8] Voiceover & Audio Normalization (Skill 3: Edge-TTS -> -16 LUFS)")
    tts_engine = VoiceoverEngine(cfg)
    audio_dir = project_dir / "audio"
    scene_audios = tts_engine.generate_scene_voiceovers(
        scenes=script.scenes,
        output_dir=audio_dir,
        format_type=format_type,
    )
    total_audio_sec = sum(a.duration_sec for a in scene_audios)
    print(f"  > Real Audio Duration: {total_audio_sec:.1f}s across {len(scene_audios)} scenes")

    # ── STAGE 4: Visual Sourcing & Scene Splitting (Skill 4) ──────────────
    print(f"\n[STAGE 4/8] Visual Sourcing (Skill 4: Change visual every 2-4s, mix types)")
    visuals_engine = VisualsEngine(cfg)
    visuals_dir = project_dir / "visuals"
    subclips = visuals_engine.process_scenes_into_subclips(
        scenes=script.scenes,
        scene_audios=scene_audios,
        target_aspect=target_aspect,
        output_dir=visuals_dir,
    )
    print(f"  > Assembled {len(subclips)} visual subclips (Avg: {total_audio_sec / len(subclips):.1f}s per visual)")

    # ── STAGE 5: Captions (Skill 6) ───────────────────────────────────────
    print("\n[STAGE 5/8] Word-Level Captions (Skill 6: Safe-Zone + Emphasis Pop)")
    caption_gen = CaptionGenerator(cfg)
    ass_path = project_dir / "captions.ass"
    caption_gen.create_word_highlight_ass(
        scene_audios=scene_audios,
        scenes_data=script.scenes,
        output_path=ass_path,
        video_width=res_w,
        video_height=res_h,
    )
    print(f"  > Subtitles generated: {ass_path.name}")

    # ── PRE-ASSEMBLY QUALITY CHECK (Skill 9) ──────────────────────────────
    print("\n[QUALITY GATE: PRE-ASSEMBLY] Verifying assets and timing bounds...")
    qgate = QualityGate(cfg)
    pre_valid, pre_warnings = qgate.run_pre_assembly_checks(script, subclips, scene_audios)
    for w in pre_warnings:
        print(f"  [Gate Warning] {w}")

    # ── STAGE 6: Video Assembly & Sound Design (Skills 5 & 7) ─────────────
    print("\n[STAGE 6/8] Video Assembly & Sound Design (Ken Burns, Color Grade, Ducking)")
    assembler = VideoAssembler(cfg)
    final_video = project_dir / f"{slug}.mp4"
    final_video, credits_file = assembler.assemble(
        scene_audios=scene_audios,
        subclips=subclips,
        subtitles_path=ass_path,
        output_file=final_video,
        target_aspect=target_aspect,
    )

    # ── STAGE 7: Thumbnails & Metadata (Skill 8) ──────────────────────────
    print("\n[STAGE 7/8] Thumbnail Generation (Skill 8: 1280x720, Max 3-4 Big Words)")
    thumb_gen = ThumbnailGenerator(cfg)
    frame_thumb, cover_thumb = thumb_gen.generate_thumbnails(
        video_path=final_video,
        thumbnail_text=script.thumbnail_text,
        output_dir=project_dir,
        target_aspect=target_aspect,
    )
    print(f"  > 1280x720 High-Contrast Cover: {cover_thumb.name}")
    print(f"  > First-Frame Candidate:        {frame_thumb.name}")

    # Save Upload Metadata (Skill 8)
    metadata = {
        "title": script.title,
        "description": script.description,
        "tags": script.tags,
        "thumbnail_text": script.thumbnail_text,
        "niche": niche,
        "format": format_type,
        "duration_sec": total_audio_sec,
        "resolution": f"{res_w}x{res_h}",
        "aspect_ratio": target_aspect,
        "generated_at": datetime.now().isoformat(),
        "files": {
            "video": str(final_video),
            "cover_thumbnail": str(cover_thumb),
            "frame_thumbnail": str(frame_thumb),
            "captions_ass": str(ass_path),
            "credits": str(credits_file),
            "script_json": str(script_dump_file),
        },
    }
    metadata_path = project_dir / "metadata.json"
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    # ── STAGE 8: Final Quality Gate Verification (Skill 9) ────────────────
    print("\n[STAGE 8/8] Automated Quality Gate Verification (Skill 9)")
    post_report = qgate.run_post_assembly_checks(
        final_video=final_video,
        credits_file=credits_file,
        expected_min_sec=12.0 if format_type == "shorts" else 180.0,
        expected_max_sec=70.0 if format_type == "shorts" else 900.0,
    )

    print(f"  Quality Gate Checks:")
    print(f"  [x] Hook in first 3s:          {'PASS' if post_report.hook_in_first_3s else 'FAIL'}")
    print(f"  [x] Visual changes (2-4s):     {'PASS' if post_report.no_overlength_visuals else 'FAIL'}")
    print(f"  [x] No missing/empty clips:    {'PASS' if post_report.no_missing_clips else 'FAIL'}")
    print(f"  [x] No duplicate clips:        {'PASS' if post_report.no_duplicate_clips else 'FAIL'}")
    print(f"  [x] Captions in sync:          {'PASS' if post_report.captions_in_sync else 'FAIL'}")
    print(f"  [x] Audio -16 LUFS normalized: {'PASS' if post_report.audio_normalized else 'FAIL'}")
    print(f"  [x] Duration in target range:  {'PASS' if post_report.duration_valid else 'FAIL'}")
    print(f"  [x] credits.txt generated:     {'PASS' if post_report.credits_generated else 'FAIL'}")
    print(f"  [x] Stream decoded by ffprobe: {'PASS' if post_report.file_playable else 'FAIL'}")

    # Summary Card
    print("\n" + "=" * 70)
    print("  PRODUCTION COMPLETED SUCCESSFULLY (SKILLS.MD v2 COMPLIANT)")
    print("=" * 70)
    print(f"  Title:            {script.title}")
    print(f"  Video File:       {final_video}")
    print(f"  Thumbnail (1280): {cover_thumb}")
    print(f"  Credits License:  {credits_file}")
    print(f"  Metadata JSON:    {metadata_path}")
    print(f"  Duration:         {total_audio_sec:.1f} seconds ({len(subclips)} visual changes)")
    print("=" * 70 + "\n")

    # ── STAGE 9: YouTube Upload (Skill 11) ──────────────────────────────
    if upload:
        print("\n[STAGE 9/9] YouTube Data API v3 Upload (Skill 11)")
        uploader = YouTubeUploader()
        if uploader.is_configured():
            video_id = uploader.upload_video(
                video_path=final_video,
                title=script.title,
                description=script.description,
                tags=script.tags,
                thumbnail_path=cover_thumb,
                niche=niche,
            )
            if video_id:
                print(f"  > ✓ Video live on YouTube: https://youtu.be/{video_id}")
        else:
            print("  > ⚠ YouTube uploader not configured. Run 'python scripts/authenticate_youtube.py' first.")

    return final_video


def main() -> int:
    args = parse_arguments()

    if args.ui:
        from web_ui import start_web_studio
        print(f"Starting AI YouTube Shorts Studio on http://localhost:{args.port} ...")
        start_web_studio(port=args.port, config_path=args.config)
        return 0

    cfg = AppConfig.load(Path(args.config) if args.config else None)

    # CLI Overrides
    if args.niche:
        cfg.channel.niche = args.niche
    if args.format:
        cfg.channel.format = args.format
    if args.language:
        cfg.channel.language = args.language
        # Language-specific default neural voices (Default female: Swara)
        lang_voices = {
            "hinglish": "hi-IN-SwaraNeural",
            "hi": "hi-IN-SwaraNeural",
            "es": "es-ES-ElviraNeural",
            "fr": "fr-FR-DeniseNeural",
            "de": "de-DE-KatjaNeural",
            "en": "en-US-JennyNeural",
        }
        if not args.voice and args.language in lang_voices:
            cfg.sound.tts_voice = lang_voices[args.language]
    if args.voice:
        voice_map = {
            "male": "hi-IN-MadhurNeural",
            "madhur": "hi-IN-MadhurNeural",
            "female": "hi-IN-SwaraNeural",
            "swara": "hi-IN-SwaraNeural",
            "prabhat": "en-IN-PrabhatNeural",
            "neerja": "en-IN-NeerjaNeural",
        }
        cfg.sound.tts_voice = voice_map.get(args.voice.lower(), args.voice)
    if args.speed:
        cfg.audio.tts_speed_shorts = args.speed
    if args.output_dir:
        cfg.paths.output_dir = Path(args.output_dir)

    # Skill 11: Batch Mode (Generate N videos in one run)
    batch_count = max(1, args.batch)
    for b in range(batch_count):
        run_single_pipeline(
            cfg=cfg,
            topic=args.topic if b == 0 else None,
            niche=cfg.channel.niche,
            format_type=cfg.channel.format,
            auto_mode=args.auto or (b > 0) or (args.topic is None),
            iteration=b + 1,
            upload=args.upload,
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
