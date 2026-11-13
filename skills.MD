# SKILLS.md — AI-Powered YouTube Shorts Generator (v3: Hinglish & Animated Visuals Edition)

This file is the single source of truth for the autonomous video generation system. Every module, prompt, configuration default, and automation workflow in the code must strictly adhere to the skills below. All tools and services must be 100% free or open-source with no paid API requirements.

---

## 0. Core Principles for YouTube Shorts

1. **40 to 60 Seconds Target:** Every Short must strictly finish between **40 and 60 seconds** (110–135 words, 6 structured scenes).
2. **First 3-Second Hook:** The first 2–3 seconds must grab the viewer instantly with a bold statement, provocative question, or shocking fact. No channel intros or filler words.
3. **Conversational Hinglish:** Natural, engaging Roman Hinglish (Hindi + English) as spoken by top Indian YouTube creators. Avoid overly formal Hindi or robotic translations.
4. **Relatable & Animated Visuals:** Never show static plain text slides or repeat the same image. Every scene must visually represent the spoken sentence using Pollinations AI photorealistic generation, animated presenter avatars, dynamic kinetic cards, and Ken Burns motion.
5. **Expressive Indian Voices:** Energetic, audience-friendly Indian male (`hi-IN-MadhurNeural`) and female (`hi-IN-SwaraNeural`) voices with natural inflection and clear pronunciation.
6. **Word-by-Word Synchronized Captions:** Bold, high-contrast subtitles centered in the YouTube Shorts safe zone (above the bottom 15% UI overlay).
7. **Layered Sound Design:** Mood-matched ambient music ducked to 8–12% under the voiceover, with subtle transition whooshes, stat pops, and hook impacts.

---

## 1. Skill: Topic & Idea Generation

**Goal:** Select high-curiosity, high-demand topics tailored for YouTube Shorts algorithms.

- Generate 10 candidate topic ideas per run, scored 1–10 on:
  - **Curiosity:** Does it force the viewer to stop scrolling?
  - **Novelty:** Is it fresh or an untold angle?
  - **Visual Potential:** Can it be illustrated with photorealistic AI imagery?
  - **Niche Fit:** Direct alignment with health, fitness, diet, tech, or wealth.
- Store every used topic in `data/history.json`. Never reuse a topic or close paraphrase.
- Rotate high-performing formulas: Question ("*Subah Khali Pet Coffee Peena Kyun Band Karein?*"), Time Challenge ("*14 Din Tak Sugar Band Karne Se Kya Hoga?*"), Secret Hack, Myth Buster.

---

## 2. Skill: Hinglish Script Writing

**Goal:** High-retention scripts written in natural, relatable Roman Hinglish.

### Structure for Shorts (40–60 Seconds):
- **Scene 1: Hook (0–4s):** Bold question or shocking revelation ("*Subah uthte hi sabse pehle phone chhodkar ek glass paani piyo boss, kyunki aapki body pichhle 8 ghante se dehydrated hai!*").
- **Scene 2: Setup (4–12s):** The hidden danger, biological mechanism, or context.
- **Scenes 3–4: Body Beats (12–32s):** 2 concise points explaining the science simply with everyday analogies.
- **Scene 5: Actionable Habit (32–42s):** Clear, practical rule to apply today.
- **Scene 6: Payoff & Loop-Friendly CTA (42–50s):** Provocative question to drive comments and channel subscription.

### Rules:
- **Language:** Roman Hinglish (Latin alphabet). Natural Indian creator tone (like BeerBiceps, Fit Tuber, Raj Shamani).
- **Word Count:** 115–135 words total across all scenes (calibrated for 42–52s speaking duration at 1.08x speed).
- **Sentence Length:** Max 15 words per sentence. Max 2 sentences per scene.
- **No Fillers:** Zero filler phrases ("so", "basically", "in this video", "welcome back").
- **JSON Format:** Validated with automatic retry on malformed outputs:
```json
{
  "title": "Subah Uthte Hi Paani Peene Ke 3 Fayde",
  "hook": "Opening hook sentence under 4 seconds",
  "scenes": [
    {
      "id": 1,
      "narration": "Narration text in Roman Hinglish",
      "visual_keywords": ["keyword 1", "keyword 2", "keyword 3"],
      "visual_type": "character_presenter | ai_image | stat_card | text_card | image | video",
      "mood": "tense | exciting | mysterious | calm",
      "emphasis_words": ["keyword to pop"],
      "est_duration_sec": 7.5
    }
  ],
  "description": "Shorts description with hashtags #Shorts #Hinglish #Fitness",
  "tags": ["hinglish", "fitness", "shorts", "health"],
  "thumbnail_text": "3-4 BIG BOLD WORDS"
}
```

---

## 3. Skill: AI Voiceover (Indian Audience Neural Voices)

**Goal:** Expressive, energetic Indian voiceover synchronized with the visual narrative.

- **Default Male Voice:** `hi-IN-MadhurNeural` (energetic, clear Hindi-English pronunciation, natural cadence).
- **Default Female Voice:** `hi-IN-SwaraNeural` (expressive, warm, conversational Indian female voice).
- **English-Indian Fallbacks:** `en-IN-PrabhatNeural` (male), `en-IN-NeerjaNeural` (female).
- **Pacing:** Speed rate **1.08x–1.10x** for fast, high-retention Shorts pacing.
- **Pauses:** 0.15s natural pauses between scenes to keep flow tight without abrupt cutoffs.
- **Loudness Normalization:** Processed via FFmpeg `loudnorm` filter to **-16 LUFS** (true peak -1.5 dB).

---

## 4. Skill: Relatable AI Visuals & Animated Backgrounds

**Goal:** Never display a static or repeated visual. Every scene represents the spoken narration.

- **Visual Changes:** Minimum 1 visual change every **2.5 to 3.5 seconds**. Long scenes are split into dynamic sub-clips.
- **Visual Sources:**
  1. **Pollinations AI Flux / SDXL:** Free high-resolution prompt-crafted photorealistic images (1080×1920) matching each sentence.
  2. **Character Presenter Avatars:** Audio-reactive talking presenters (*Coach Marcus*, *Coach Maya*, *Dr. Julian*, *Analyst David*) featured during the opening hook and closing CTA.
  3. **Kinetic Stat & Data Cards:** Dark obsidian cards with glowing neon borders displaying numerical metrics, percentages, and scientific formulas.
  4. **Kinetic Text Cards:** Bold kinetic typography with accent borders for key rules.
  5. **Stock B-Roll:** Dynamic clips sourced via Pexels / Pixabay.
- **Anti-Duplication:** Never reuse the same visual or photo within the same video. Track used clip IDs in `history.json`.

---

## 5. Skill: Motion & Animation

**Goal:** Cinematic movement on every visual element.

- **Ken Burns Motion:** Alternating slow zoom-in (1.00 $\rightarrow$ 1.15) and zoom-out (1.15 $\rightarrow$ 1.00) with shifting pan coordinates on every still image.
- **Punch-in Zoom:** Scale pops (108–115%) on emphasis words.
- **Color Grading:** Subtle contrast boost (1.08x), vibrance enhancement, and soft edge vignette for professional visual consistency.

---

## 6. Skill: Animated Captions (Shorts Safe Zone)

**Goal:** High-contrast word-by-word highlighted captions readable on mobile screens.

- **Timing:** Synchronized word-level timestamps extracted via Edge-TTS word boundaries or Whisper.
- **Safe Zone Positioning:** Placed at **25% from the bottom** (`MarginV = 480px` on $1080 \times 1920$) to prevent overlapping with YouTube Shorts icons, sound titles, or channel subscribe buttons.
- **Highlighting:** Spoken words pop in neon yellow (`#FFE600`) or cyan (`#00F0FF`) with scaled typography, backed by heavy black outlines for 100% legibility on any background.

---

## 7. Skill: Sound Design & Auto-Ducking

- **Background Music:** Royalty-free ambient beds matched to channel niche, auto-ducked to **8–12% volume** under the spoken voiceover.
- **Fades:** 1.0s fade-in at the start, 2.0s fade-out at the end.
- **Procedural SFX:** Subtle transition whooshes on cuts, pop sounds on kinetic data cards, and soft impacts on the opening hook.

---

## 8. Skill: Interactive Web Studio & Autonomous Cloud Automation

- **Interactive Web Studio (`web_ui.py`):**
  - Live on `http://localhost:8080` (run via `python main.py --ui`).
  - 1-click viral topic generator with scoring.
  - Interactive scene-by-scene script editor (narration, visual keywords, visual types).
  - Voice selector (Madhur, Swara, Prabhat, Neerja).
  - Built-in 9:16 HTML5 video player for instant preview.
  - Direct 1-click download and YouTube Shorts upload.
- **Autonomous Daily Automation (`.github/workflows/daily_youtube_upload.yml`):**
  - Daily cron schedule uploading a fresh daily Hinglish Short to YouTube.
  - Automated topic tracking and deduplication in `data/history.json`.

---

## 9. Default Configuration Reference

```yaml
channel:
  name: "Deep Horizon"
  niche: "fitness"              # fitness | health | diet | tech | finance | space
  language: "hinglish"          # hinglish (Roman Hindi + English) | hi | en
  format: "shorts"              # shorts (1080x1920)
  tone: "energetic"

video:
  resolution: [1080, 1920]      # 9:16 vertical
  fps: 30
  max_seconds_per_visual: 3.0   # Cut every 2.5-3.5 seconds
  caption_words_per_chunk: 3

audio:
  music_volume: 0.10            # 10% under voiceover
  target_lufs: -16              # -16 LUFS normalization
  pause_between_scenes_sec: 0.15
  tts:
    engine: "edge-tts"
    voice: "hi-IN-MadhurNeural" # hi-IN-MadhurNeural (Male) | hi-IN-SwaraNeural (Female)
    speed_shorts: "1.08"
```
