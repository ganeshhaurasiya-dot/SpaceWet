"""
Web Studio UI for AI YouTube Shorts Generator.
Built with aiohttp for standalone local web interface.
Features:
- Niche and topic generation & scoring
- Hinglish/Hindi/English script generation and live scene editor
- Voice selector (Indian Male/Female voices: Madhur, Swara, Prabhat, Neerja)
- One-click 9:16 Shorts video generation with live progress log
- In-browser 9:16 HTML5 video preview player
- One-click MP4 download and YouTube upload
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

from aiohttp import web

from pipeline.config import AppConfig
from pipeline.topic_generator import TopicGenerator
from pipeline.script_writer import ScriptWriter, ScriptV2, SceneItem
from pipeline.voiceover import VoiceoverEngine
from pipeline.visuals import VisualsEngine
from pipeline.captions import CaptionGenerator
from pipeline.video_assembly import VideoAssembler
from pipeline.thumbnail import ThumbnailGenerator
from pipeline.quality_gate import QualityGate
from pipeline.uploader import YouTubeUploader


# Shared generation state
CURRENT_STATE: Dict[str, Any] = {
    "status": "idle",       # idle | generating_script | rendering | completed | error
    "percent": 0,
    "step": "",
    "log": [],
    "video_file": None,
    "thumbnail_file": None,
    "script_data": None,
    "error_message": None,
}


def log_message(msg: str) -> None:
    print(f"[WebStudio] {msg}")
    CURRENT_STATE["log"].append(msg)
    if len(CURRENT_STATE["log"]) > 100:
        CURRENT_STATE["log"].pop(0)


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>AI YouTube Shorts Studio | Hinglish & Indian Voice Edition</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;600;700;800&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
  <style>
    :root {
      --bg-dark: #0a0c10;
      --card-bg: #12161f;
      --card-border: #1f2735;
      --accent-cyan: #00f0ff;
      --accent-lime: #00ff88;
      --accent-yellow: #ffe600;
      --accent-orange: #ff9100;
      --text-main: #f0f4fc;
      --text-muted: #8b9bb4;
      --radius: 14px;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      background: var(--bg-dark);
      color: var(--text-main);
      font-family: 'Plus Jakarta Sans', sans-serif;
      min-height: 100vh;
      display: flex;
      flex-direction: column;
    }
    header {
      background: rgba(18, 22, 31, 0.85);
      backdrop-filter: blur(12px);
      border-bottom: 1px solid var(--card-border);
      padding: 16px 32px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      position: sticky;
      top: 0;
      z-index: 100;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 12px;
      font-weight: 800;
      font-size: 20px;
      letter-spacing: -0.5px;
    }
    .brand span.badge {
      background: linear-gradient(135deg, var(--accent-cyan), var(--accent-lime));
      color: #000;
      font-size: 11px;
      padding: 3px 8px;
      border-radius: 6px;
      font-weight: 800;
      text-transform: uppercase;
    }
    .layout {
      display: grid;
      grid-template-columns: 420px 1fr 380px;
      gap: 24px;
      padding: 28px 32px;
      flex: 1;
    }
    @media (max-width: 1400px) {
      .layout { grid-template-columns: 360px 1fr 340px; gap: 16px; padding: 16px; }
    }
    @media (max-width: 1050px) {
      .layout { grid-template-columns: 1fr; }
    }
    .panel {
      background: var(--card-bg);
      border: 1px solid var(--card-border);
      border-radius: var(--radius);
      padding: 24px;
      display: flex;
      flex-direction: column;
      gap: 20px;
    }
    h2 {
      font-size: 16px;
      text-transform: uppercase;
      letter-spacing: 1px;
      color: var(--accent-cyan);
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .form-group {
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    label {
      font-size: 13px;
      font-weight: 600;
      color: var(--text-muted);
    }
    input[type="text"], select, textarea {
      background: #0d1017;
      border: 1px solid var(--card-border);
      color: var(--text-main);
      padding: 12px 14px;
      border-radius: 8px;
      font-family: inherit;
      font-size: 14px;
      transition: all 0.2s;
    }
    input[type="text"]:focus, select:focus, textarea:focus {
      outline: none;
      border-color: var(--accent-cyan);
      box-shadow: 0 0 0 2px rgba(0, 240, 255, 0.15);
    }
    button {
      background: #1a2230;
      color: var(--text-main);
      border: 1px solid var(--card-border);
      padding: 12px 16px;
      border-radius: 8px;
      font-weight: 700;
      font-size: 14px;
      cursor: pointer;
      transition: all 0.2s;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
    }
    button:hover {
      background: #232d40;
      border-color: #2e3a52;
    }
    button.primary {
      background: linear-gradient(135deg, #00d2ff, #00f0ff);
      color: #000;
      border: none;
      font-weight: 800;
      box-shadow: 0 4px 14px rgba(0, 240, 255, 0.25);
    }
    button.primary:hover {
      background: linear-gradient(135deg, #2ae0ff, #43f3ff);
      box-shadow: 0 6px 20px rgba(0, 240, 255, 0.4);
      transform: translateY(-1px);
    }
    button.accent {
      background: linear-gradient(135deg, var(--accent-lime), #00d66f);
      color: #000;
      border: none;
      font-weight: 800;
      font-size: 15px;
      padding: 14px 20px;
      box-shadow: 0 4px 14px rgba(0, 255, 136, 0.25);
    }
    button.accent:hover {
      background: linear-gradient(135deg, #26ff98, #18e67f);
      box-shadow: 0 6px 20px rgba(0, 255, 136, 0.4);
      transform: translateY(-1px);
    }
    .scene-card {
      background: #0d1017;
      border: 1px solid var(--card-border);
      border-radius: 10px;
      padding: 14px;
      display: flex;
      flex-direction: column;
      gap: 10px;
      transition: border-color 0.2s;
    }
    .scene-card:hover { border-color: #2a3447; }
    .scene-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 12px;
      font-weight: 700;
      color: var(--accent-yellow);
    }
    .badge-pill {
      background: rgba(255, 230, 0, 0.12);
      color: var(--accent-yellow);
      padding: 3px 8px;
      border-radius: 12px;
      font-size: 11px;
    }
    .topics-list {
      display: flex;
      flex-direction: column;
      gap: 6px;
      max-height: 180px;
      overflow-y: auto;
    }
    .topic-chip {
      background: #0d1017;
      padding: 8px 12px;
      border-radius: 6px;
      font-size: 13px;
      cursor: pointer;
      border: 1px solid var(--card-border);
      transition: all 0.15s;
    }
    .topic-chip:hover {
      border-color: var(--accent-cyan);
      background: #141a24;
    }
    /* Video preview container (Strict 9:16 aspect ratio) */
    .preview-container {
      width: 100%;
      aspect-ratio: 9/16;
      background: #000;
      border-radius: 12px;
      overflow: hidden;
      border: 2px solid var(--card-border);
      position: relative;
      display: flex;
      align-items: center;
      justify-content: center;
    }
    video {
      width: 100%;
      height: 100%;
      object-fit: cover;
    }
    .progress-bar-wrap {
      width: 100%;
      height: 8px;
      background: #18202d;
      border-radius: 4px;
      overflow: hidden;
    }
    .progress-fill {
      height: 100%;
      width: 0%;
      background: linear-gradient(90deg, var(--accent-cyan), var(--accent-lime));
      transition: width 0.3s;
    }
    .log-box {
      background: #080a0e;
      border: 1px solid var(--card-border);
      border-radius: 8px;
      font-family: 'JetBrains Mono', monospace;
      font-size: 11px;
      color: #9ab;
      padding: 10px;
      height: 130px;
      overflow-y: auto;
      line-height: 1.5;
    }
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <span>⚡ AI YouTube Shorts Studio</span>
      <span class="badge">v2.0 Hinglish</span>
    </div>
    <div style="font-size: 13px; color: var(--text-muted);">
      Target: <b>9:16 Vertical (1080×1920)</b> | Duration: <b>40-60s</b>
    </div>
  </header>

  <div class="layout">
    <!-- PANEL 1: Configuration & Topic -->
    <div class="panel">
      <h2>1. Video Settings</h2>
      
      <div class="form-group">
        <label>Channel Niche</label>
        <select id="nicheSelect">
          <option value="space" selected>Space & Universe</option>
          <option value="fitness">Fitness & Bodybuilding</option>
          <option value="health">Health & Nutrition</option>
          <option value="diet">Diet & Weight Loss</option>
          <option value="tech">AI & Tech Trends</option>
          <option value="finance">Money & Wealth</option>
          <option value="mindset">Mindset & Psychology</option>
        </select>
      </div>

      <div class="form-group">
        <label>Language Style</label>
        <select id="languageSelect">
          <option value="hinglish" selected>Hinglish (Natural Roman Hindi + English)</option>
          <option value="hi">Hindi (Devanagari)</option>
          <option value="en">English (International)</option>
        </select>
      </div>

      <div class="form-group">
        <label>AI Voiceover (Indian Audience Neural Voices)</label>
        <select id="voiceSelect">
          <option value="hi-IN-MadhurNeural" selected>Madhur (Indian Male - Energetic, Viral Shorts)</option>
          <option value="hi-IN-SwaraNeural">Swara (Indian Female - Clear & Conversational)</option>
          <option value="en-IN-NeerjaExpressiveNeural">Neerja Expressive (Indian Female - Expressive & Natural)</option>
          <option value="en-IN-PrabhatNeural">Prabhat (Indian Male - Fluent English-Hindi)</option>
          <option value="en-IN-NeerjaNeural">Neerja (Indian Female - Storyteller)</option>
          <option value="en-US-ChristopherNeural">Christopher (US Male - Deep)</option>
        </select>
      </div>

      <div class="form-group">
        <label>Video Topic</label>
        <input type="text" id="topicInput" value="Subah Uthte Hi Paani Peene Ke 3 Fayde" placeholder="e.g. Subah Uthte Hi Paani Peene Ke 3 Fayde">
      </div>

      <button id="genTopicsBtn">🎲 Auto-Suggest 10 Viral Topics</button>

      <div id="topicsContainer" style="display:none;" class="form-group">
        <label>Top Scored Topics (Click to select):</label>
        <div class="topics-list" id="topicsList"></div>
      </div>

      <button class="primary" id="genScriptBtn">✍ Generate Shorts Script</button>
    </div>

    <!-- PANEL 2: Script & Scene Editor -->
    <div class="panel" style="overflow-y: auto; max-height: calc(100vh - 120px);">
      <h2>2. Script & Scenes (40-60s)</h2>

      <div class="form-group">
        <label>Shorts Title (Curiosity Hook)</label>
        <input type="text" id="scriptTitle" placeholder="Video Title...">
      </div>

      <div class="form-group">
        <label>Opening Hook (0-3s)</label>
        <input type="text" id="scriptHook" placeholder="First 3 seconds hook...">
      </div>

      <div style="display:flex; justify-content:space-between; align-items:center;">
        <label>Visual Scenes (5-8 Scenes):</label>
        <span id="durationBadge" class="badge-pill">Estimated: ~46s</span>
      </div>

      <div id="scenesList" style="display: flex; flex-direction: column; gap: 12px;">
        <div style="color: var(--text-muted); font-size: 13px; text-align: center; padding: 40px 0;">
          Click "Generate Shorts Script" or enter a topic to preview and edit scenes.
        </div>
      </div>
    </div>

    <!-- PANEL 3: Render & Preview -->
    <div class="panel">
      <h2>3. Render & Export</h2>

      <div class="preview-container" id="videoPreviewWrap">
        <div id="placeholderText" style="color: #566; font-size: 13px; text-align: center; padding: 20px;">
          9:16 Shorts Preview<br><span style="font-size: 11px; color:#455;">(Ready after render)</span>
        </div>
        <video id="player" controls style="display: none;"></video>
      </div>

      <button class="accent" id="renderBtn">🚀 Generate Shorts Video</button>

      <div class="form-group">
        <div style="display: flex; justify-content: space-between; font-size: 12px;">
          <span id="stepLabel">Ready</span>
          <span id="percentLabel">0%</span>
        </div>
        <div class="progress-bar-wrap">
          <div class="progress-fill" id="progressFill"></div>
        </div>
      </div>

      <div class="log-box" id="logBox">
        [Ready] Enter topic and click Generate Shorts Video.
      </div>

      <div style="display: flex; gap: 10px;">
        <button id="downloadBtn" style="flex:1;" disabled>📥 Download MP4</button>
        <button id="uploadBtn" style="flex:1;" disabled>🚀 Upload to YT</button>
      </div>
    </div>
  </div>

  <script>
    let currentScript = null;
    let pollInterval = null;

    // Suggest 10 Topics
    document.getElementById('genTopicsBtn').onclick = async () => {
      const niche = document.getElementById('nicheSelect').value;
      document.getElementById('genTopicsBtn').innerText = 'Generating Topics...';
      try {
        const res = await fetch('/api/generate-topics', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({ niche })
        });
        const data = await res.json();
        const list = document.getElementById('topicsList');
        list.innerHTML = '';
        data.candidates.forEach(c => {
          const div = document.createElement('div');
          div.className = 'topic-chip';
          div.innerHTML = `<b>${c.topic}</b> <span style="color:#00ff88; float:right;">Score: ${c.total_score}/40</span>`;
          div.onclick = () => {
            document.getElementById('topicInput').value = c.topic;
          };
          list.appendChild(div);
        });
        document.getElementById('topicsContainer').style.display = 'block';
      } catch (e) {
        alert('Error: ' + e);
      } finally {
        document.getElementById('genTopicsBtn').innerText = '🎲 Auto-Suggest 10 Viral Topics';
      }
    };

    // Generate Script
    document.getElementById('genScriptBtn').onclick = async () => {
      const topic = document.getElementById('topicInput').value;
      const niche = document.getElementById('nicheSelect').value;
      const language = document.getElementById('languageSelect').value;
      const voice = document.getElementById('voiceSelect').value;

      document.getElementById('genScriptBtn').innerText = 'Writing High-Retention Script...';
      try {
        const res = await fetch('/api/generate-script', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({ topic, niche, language, voice })
        });
        currentScript = await res.json();
        renderScenes(currentScript);
      } catch (e) {
        alert('Error writing script: ' + e);
      } finally {
        document.getElementById('genScriptBtn').innerText = '✍ Generate Shorts Script';
      }
    };

    function renderScenes(script) {
      document.getElementById('scriptTitle').value = script.title;
      document.getElementById('scriptHook').value = script.hook;

      const container = document.getElementById('scenesList');
      container.innerHTML = '';

      let totalEst = 0;
      script.scenes.forEach((s, idx) => {
        totalEst += (s.est_duration_sec || 7.5);
        const card = document.createElement('div');
        card.className = 'scene-card';
        card.innerHTML = `
          <div class="scene-header">
            <span>Scene ${s.id} (${s.mood})</span>
            <span class="badge-pill">~${(s.est_duration_sec || 7.5).toFixed(1)}s</span>
          </div>
          <textarea rows="3" class="scene-text" data-idx="${idx}">${s.narration}</textarea>
          <div style="display:flex; gap:8px;">
            <select class="scene-type" data-idx="${idx}" style="flex:1;">
              <option value="character_presenter" ${s.visual_type==='character_presenter'?'selected':''}>Character Presenter</option>
              <option value="ai_image" ${s.visual_type==='ai_image'?'selected':''}>AI Image (Pollinations)</option>
              <option value="stat_card" ${s.visual_type==='stat_card'?'selected':''}>Kinetic Stat Card</option>
              <option value="text_card" ${s.visual_type==='text_card'?'selected':''}>Kinetic Text Card</option>
              <option value="image" ${s.visual_type==='image'?'selected':''}>Image / B-Roll</option>
              <option value="video" ${s.visual_type==='video'?'selected':''}>Stock Video</option>
            </select>
            <input type="text" class="scene-kw" data-idx="${idx}" value="${(s.visual_keywords||[]).join(', ')}" placeholder="Visual keywords..." style="flex:1.5;">
          </div>
        `;
        container.appendChild(card);
      });

      document.getElementById('durationBadge').innerText = `Estimated: ~${totalEst.toFixed(0)}s (Shorts Target: 40-60s)`;
    }

    // Start Video Render
    document.getElementById('renderBtn').onclick = async () => {
      const topic = document.getElementById('topicInput').value;
      const niche = document.getElementById('nicheSelect').value;
      const language = document.getElementById('languageSelect').value;
      const voice = document.getElementById('voiceSelect').value;

      // Update currentScript from UI
      if (currentScript) {
        currentScript.title = document.getElementById('scriptTitle').value;
        currentScript.hook = document.getElementById('scriptHook').value;
        const textareas = document.querySelectorAll('.scene-text');
        const types = document.querySelectorAll('.scene-type');
        const kws = document.querySelectorAll('.scene-kw');
        textareas.forEach((ta, i) => {
          if (currentScript.scenes[i]) {
            currentScript.scenes[i].narration = ta.value;
            currentScript.scenes[i].visual_type = types[i].value;
            currentScript.scenes[i].visual_keywords = kws[i].value.split(',').map(x=>x.trim());
          }
        });
      }

      document.getElementById('renderBtn').disabled = true;
      document.getElementById('renderBtn').innerText = 'Rendering Video...';

      try {
        await fetch('/api/render-video', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({
            topic, niche, language, voice, script: currentScript
          })
        });

        // Start polling progress
        if (pollInterval) clearInterval(pollInterval);
        pollInterval = setInterval(pollProgress, 1000);
      } catch (e) {
        alert('Render failed: ' + e);
        document.getElementById('renderBtn').disabled = false;
        document.getElementById('renderBtn').innerText = '🚀 Generate Shorts Video';
      }
    };

    async function pollProgress() {
      try {
        const res = await fetch('/api/status');
        const state = await res.json();

        document.getElementById('stepLabel').innerText = state.step || state.status;
        document.getElementById('percentLabel').innerText = state.percent + '%';
        document.getElementById('progressFill').style.width = state.percent + '%';

        const logBox = document.getElementById('logBox');
        logBox.innerHTML = state.log.join('<br>');
        logBox.scrollTop = logBox.scrollHeight;

        if (state.status === 'completed') {
          clearInterval(pollInterval);
          document.getElementById('renderBtn').disabled = false;
          document.getElementById('renderBtn').innerText = '🚀 Generate Shorts Video';

          if (state.video_file) {
            const player = document.getElementById('player');
            player.src = `/api/preview/${encodeURIComponent(state.video_file)}`;
            player.style.display = 'block';
            document.getElementById('placeholderText').style.display = 'none';
            player.load();
            player.play().catch(()=>{});

            const dl = document.getElementById('downloadBtn');
            dl.disabled = false;
            dl.onclick = () => window.open(`/api/preview/${encodeURIComponent(state.video_file)}?download=1`);

            const up = document.getElementById('uploadBtn');
            up.disabled = false;
            up.onclick = uploadToYouTube;
          }
        } else if (state.status === 'error') {
          clearInterval(pollInterval);
          alert('Generation error: ' + state.error_message);
          document.getElementById('renderBtn').disabled = false;
          document.getElementById('renderBtn').innerText = '🚀 Generate Shorts Video';
        }
      } catch (e) {}
    }

    async function uploadToYouTube() {
      if (!confirm('Upload this video to YouTube as a public Short?')) return;
      const up = document.getElementById('uploadBtn');
      up.innerText = 'Uploading...';
      try {
        const res = await fetch('/api/upload-youtube', { method: 'POST' });
        const data = await res.json();
        if (data.success) {
          alert(`Successfully uploaded to YouTube!\nVideo ID: ${data.video_id}\nURL: https://youtu.be/${data.video_id}`);
        } else {
          alert('Upload failed: ' + data.error);
        }
      } catch (e) {
        alert('Upload error: ' + e);
      } finally {
        up.innerText = '🚀 Upload to YT';
      }
    }

    // Auto-generate script on load for default topic
    window.onload = () => {
      document.getElementById('genScriptBtn').click();
    };
  </script>
</body>
</html>
"""


async def handle_index(request: web.Request) -> web.Response:
    return web.Response(text=HTML_TEMPLATE, content_type="text/html")


async def handle_generate_topics(request: web.Request) -> web.Response:
    data = await request.json()
    niche = data.get("niche", "space")
    cfg = AppConfig.load()
    cfg.channel.niche = niche
    topic_gen = TopicGenerator(cfg)
    winner, candidates = topic_gen.generate_scored_candidates(niche)

    candidates_list = [
        {
            "topic": c.topic,
            "curiosity": c.curiosity,
            "novelty": c.novelty,
            "visual_potential": c.visual_potential,
            "niche_fit": c.niche_fit,
            "total_score": c.total_score,
            "formula": c.formula,
        }
        for c in candidates
    ]
    return web.json_response({"winner": winner.topic, "candidates": candidates_list})


async def handle_generate_script(request: web.Request) -> web.Response:
    data = await request.json()
    topic = data.get("topic", "Pillars of Creation Nebula Ke Andar Kya Chhupa Hai")
    niche = data.get("niche", "space")
    language = data.get("language", "hinglish")
    voice = data.get("voice", "hi-IN-SwaraNeural")

    cfg = AppConfig.load()
    cfg.channel.niche = niche
    cfg.channel.language = language
    cfg.sound.tts_voice = voice

    writer = ScriptWriter(cfg)
    script = writer.generate_script(topic=topic, niche=niche, format_type="shorts", target_duration_sec=48)
    CURRENT_STATE["script_data"] = script.dict()
    return web.json_response(script.dict())


async def handle_render_video(request: web.Request) -> web.Response:
    data = await request.json()
    topic = data.get("topic")
    niche = data.get("niche", "space")
    language = data.get("language", "hinglish")
    voice = data.get("voice", "hi-IN-SwaraNeural")
    custom_script = data.get("script")

    # Start background task
    asyncio.create_task(run_background_pipeline(topic, niche, language, voice, custom_script))
    return web.json_response({"status": "started"})


async def run_background_pipeline(
    topic: str,
    niche: str,
    language: str,
    voice: str,
    custom_script: Optional[Dict[str, Any]] = None,
) -> None:
    CURRENT_STATE["status"] = "rendering"
    CURRENT_STATE["percent"] = 5
    CURRENT_STATE["step"] = "Initializing pipeline..."
    CURRENT_STATE["log"] = []
    log_message(f"Starting Shorts Generation: '{topic}' (Niche: {niche}, Lang: {language})")

    cfg = AppConfig.load()
    cfg.channel.niche = niche
    cfg.channel.language = language
    cfg.sound.tts_voice = voice
    cfg.channel.format = "shorts"

    out_dir = Path("output/shorts_studio")
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        # Step 1: Script
        CURRENT_STATE["percent"] = 15
        CURRENT_STATE["step"] = "Generating Script..."
        if custom_script:
            script = ScriptV2(**custom_script)
            log_message(f"Using edited script: '{script.title}' ({len(script.scenes)} scenes)")
        else:
            writer = ScriptWriter(cfg)
            script = writer.generate_script(topic=topic, niche=niche, format_type="shorts", target_duration_sec=48)
            log_message(f"Script generated: '{script.title}'")

        CURRENT_STATE["script_data"] = script.dict()

        # Step 2: Voiceover
        CURRENT_STATE["percent"] = 35
        CURRENT_STATE["step"] = "Synthesizing AI Voiceover (Edge-TTS)..."
        log_message(f"Synthesizing voice with voice={voice} (Speed: 1.08x)...")
        vo_engine = VoiceoverEngine(cfg)
        audio_dir = out_dir / "audio"
        scene_audios = vo_engine.generate_scene_voiceovers(script.scenes, audio_dir, format_type="shorts")
        total_audio_sec = sum(a.duration_sec for a in scene_audios)
        log_message(f"Voiceover complete: {len(scene_audios)} scenes, {total_audio_sec:.1f}s total audio.")

        # Step 3: Visuals & Sourcing
        CURRENT_STATE["percent"] = 55
        CURRENT_STATE["step"] = "Sourcing Visuals & Kinetic Cards..."
        log_message("Generating visual cuts every 2.5-3.5s (Presenter, Pollinations AI, Kinetic Cards)...")
        vis_engine = VisualsEngine(cfg)
        subclips = vis_engine.process_scenes_into_subclips(
            scenes=script.scenes,
            scene_audios=scene_audios,
            target_aspect="9:16",
            output_dir=out_dir / "visuals",
        )
        log_message(f"Created {len(subclips)} dynamic subclips for 9:16 Shorts.")

        # Step 4: Synchronized Subtitles (ASS)
        CURRENT_STATE["percent"] = 70
        CURRENT_STATE["step"] = "Generating Word-Level Captions..."
        log_message("Compiling word-highlight ASS captions within YouTube Shorts safe zone...")
        captions_engine = CaptionGenerator(cfg)
        ass_path = out_dir / "subtitles.ass"
        captions_engine.create_word_highlight_ass(
            scene_audios=scene_audios,
            scenes_data=script.scenes,
            output_path=ass_path,
            video_width=1080,
            video_height=1920,
        )

        # Step 5: Assembly
        CURRENT_STATE["percent"] = 85
        CURRENT_STATE["step"] = "Assembling Final 1080x1920 Video..."
        log_message("Assembling video with Ken Burns motion, ducked ambient music, and sound effects...")
        assembler = VideoAssembler(cfg)
        final_video = out_dir / "shorts_final.mp4"
        assembler.assemble(
            scene_audios=scene_audios,
            subclips=subclips,
            subtitles_path=ass_path,
            output_file=final_video,
            target_aspect="9:16",
        )

        # Step 6: Thumbnail
        thumb_engine = ThumbnailGenerator(cfg)
        thumb_path = out_dir / "thumbnail.jpg"
        thumb_engine.generate_thumbnail(
            title=script.title,
            thumbnail_text=script.thumbnail_text,
            output_path=thumb_path,
            target_aspect="9:16",
            niche=niche,
        )

        # Quality check
        CURRENT_STATE["percent"] = 95
        CURRENT_STATE["step"] = "Verifying Quality..."
        gate = QualityGate(cfg)
        passed, checks = gate.validate(final_video, target_aspect="9:16", format_type="shorts")
        log_message(f"Quality Gate: {'PASSED ✓' if passed else 'WARNING'}")

        CURRENT_STATE["status"] = "completed"
        CURRENT_STATE["percent"] = 100
        CURRENT_STATE["step"] = "Ready!"
        CURRENT_STATE["video_file"] = str(final_video)
        CURRENT_STATE["thumbnail_file"] = str(thumb_path)
        log_message(f"✓ Video ready: {final_video.name} ({total_audio_sec:.1f}s)")

    except Exception as e:
        import traceback
        CURRENT_STATE["status"] = "error"
        CURRENT_STATE["error_message"] = str(e)
        log_message(f"ERROR: {e}\n{traceback.format_exc()}")


async def handle_status(request: web.Request) -> web.Response:
    return web.json_response(CURRENT_STATE)


async def handle_preview(request: web.Request) -> web.StreamResponse:
    file_path = request.match_info.get("filename", "")
    target = Path(file_path)
    if not target.exists():
        # Check in output dir
        target = Path("output/shorts_studio") / file_path
    if not target.exists():
        return web.Response(status=404, text="File not found")

    is_dl = request.query.get("download") == "1"
    headers = {}
    if is_dl:
        headers["Content-Disposition"] = f'attachment; filename="{target.name}"'
    return web.FileResponse(target, headers=headers)


async def handle_upload_youtube(request: web.Request) -> web.Response:
    video_path = CURRENT_STATE.get("video_file")
    script = CURRENT_STATE.get("script_data")
    if not video_path or not Path(video_path).exists():
        return web.json_response({"success": False, "error": "No generated video found."})

    cfg = AppConfig.load()
    uploader = YouTubeUploader(cfg)
    if not uploader.is_authenticated():
        return web.json_response({
            "success": False,
            "error": "YouTube credentials not authenticated. Run 'python scripts/authenticate_youtube.py' first."
        })

    title = script.get("title", "Space & Cosmos Shorts") if script else "Space & Cosmos Shorts"
    desc = script.get("description", "#Shorts #Space") if script else "#Shorts"
    tags = script.get("tags", ["Shorts", "Space"]) if script else ["Shorts"]

    try:
        vid_id = uploader.upload_video(
            video_path=Path(video_path),
            title=title,
            description=desc,
            tags=tags,
            thumbnail_path=Path(CURRENT_STATE["thumbnail_file"]) if CURRENT_STATE.get("thumbnail_file") else None,
            privacy_status="public",
            niche=cfg.channel.niche,
        )
        return web.json_response({"success": True, "video_id": vid_id})
    except Exception as e:
        return web.json_response({"success": False, "error": str(e)})


def start_web_studio(port: int = 8080, config_path: Optional[str] = None) -> None:
    app = web.Application()
    app.router.add_get("/", handle_index)
    app.router.add_post("/api/generate-topics", handle_generate_topics)
    app.router.add_post("/api/generate-script", handle_generate_script)
    app.router.add_post("/api/render-video", handle_render_video)
    app.router.add_get("/api/status", handle_status)
    app.router.add_get("/api/preview/{filename:.*}", handle_preview)
    app.router.add_post("/api/upload-youtube", handle_upload_youtube)

    print(f"\n=======================================================")
    print(f"  AI YouTube Shorts Studio is LIVE at:")
    print(f"  --> http://localhost:{port}")
    print(f"=======================================================\n")
    web.run_app(app, host="127.0.0.1", port=port)


if __name__ == "__main__":
    start_web_studio()

