# SKILLS.md — Faceless YouTube Video Generator (v2: Rich Video Edition)

This file is the source of truth for the video generation system. Every module, prompt, and default in the code must follow the rules below. All tools must be free or open-source. No paid APIs.

## 0. Core Principle

A video must never feel like "text over one stock clip." Every video needs: a strong hook, constant visual change, animated captions, layered sound, and a clear payoff. If a rule below conflicts with simplicity, choose the richer result.

---

## 1. Skill: Topic & Idea Generation

**Goal:** Produce topics with curiosity, specificity, and search demand.

- Generate 10 candidate ideas, score each 1-10 on: curiosity, novelty, visual potential, and niche fit. Pick the highest.
- Prefer specific angles over broad topics ("Why Venus spins backwards" beats "Facts about Venus").
- Store every used topic in `history.json`. Never repeat a topic or a close paraphrase.
- Title formulas to rotate: question, number list, contradiction, secret, "what happens if".

---

## 2. Skill: Script Writing

**Goal:** A script that holds attention from the first second to the last.

### Structure (Shorts, 30-60 sec):
- **Hook (0-3s):** a bold claim, question, or surprising fact. No greetings, no "welcome to my channel".
- **Setup (3-10s):** why it matters or the context.
- **Body (10-45s):** 3-5 beats. Each beat is one idea, one sentence or two.
- **Payoff / twist (last 5-8s):** the answer, surprise, or lesson.
- **Loop-friendly ending:** finish so that it flows back into the hook, or end with a short call to action (follow / comment a question).

### Structure (long form, 5-10 min):
Hook, promise, 5-8 chapters each with a mini-hook, recap, call to action.

### Rules:
- Write for the ear: short sentences, active voice, simple words.
- Max 15 words per sentence. Max 2 sentences per scene.
- Open a new curiosity loop every 8-10 seconds.
- No filler ("so", "basically", "in this video").
- Facts must be verifiable. If unsure, soften the claim or drop it.

### Output format (strict JSON):
```json
{
  "title": "",
  "hook": "",
  "scenes": [
    {
      "id": 1,
      "narration": "",
      "visual_keywords": ["", "", ""],
      "visual_type": "video | image | ai_image | text_card | stat_card",
      "mood": "tense | calm | exciting | mysterious",
      "emphasis_words": [""],
      "est_duration_sec": 0
    }
  ],
  "description": "",
  "tags": [],
  "thumbnail_text": ""
}
```

Validate the JSON. If malformed, retry up to 3 times with the error message fed back to the model.

---

## 3. Skill: Voiceover

- Default engine: **Edge-TTS**. Fallbacks: Piper, then gTTS.
- Use one consistent voice per channel (set in config).
- Generate audio per scene, then measure the real duration. Scene length is driven by the actual audio, never by the estimate.
- Trim leading/trailing silence. Keep a 0.15-0.3s natural pause between scenes.
- Speed 1.05-1.15x for Shorts, 1.0x for long form.
- Normalize loudness to about -16 LUFS (using ffmpeg loudnorm).

---

## 4. Skill: Visual Sourcing (the biggest quality lever)

**Goal:** Never show the same type of visual twice in a row.

**Sources (free):** Pexels API, Pixabay API, free image services (Picsum, Unsplash), and generated graphics (text cards, stat cards, charts).

### Rules:
- Minimum 1 visual change every 2-4 seconds (Shorts) or 4-6 seconds (long form). Split a long scene into multiple visual clips if needed.
- Search each scene with 3 keyword variants, then pick the best result by resolution, orientation match, and relevance.
- Mix visual types across the video: stock video, still images with motion, text cards, stat/number cards, and simple animated graphics.
- Never reuse a clip within the same video. Cache downloads and track used clip IDs in the history file.
- Reject clips with: visible watermarks, logos, faces that look like real identifiable people used misleadingly, or wrong orientation.
- Prefer vertical (9:16) clips for Shorts. If cropping, use smart center crop.
- Fallback chain if no result: broader keyword, then image + Ken Burns, then generated text card. Never leave a black screen.

---

## 5. Skill: Motion & Editing

**Goal:** Make even still content feel alive.

- **Ken Burns (slow zoom/pan)** on every still image. Alternate zoom-in and zoom-out and vary the direction.
- **Transitions:** use quick cuts mostly. Add a short (0.2-0.3s) crossfade, whip, or zoom transition on major beat changes only. Do not use the same transition more than twice in a row.
- **Punch-in zoom (105-110%)** on emphasis words or key facts.
- **Subtle color grade** for consistency: slight contrast boost, matching tone across clips, optional vignette.
- **First 3 seconds** must be the most visually dynamic part of the video.

---

## 6. Skill: Captions

**Goal:** Captions that retain viewers and are readable on a phone.

- Word-level timestamps via faster-whisper or edge-tts aligned timestamps.
- Show 2-4 words at a time (Shorts) in large bold font, centered in the lower-middle safe zone (avoid the bottom 15% covered by the YouTube UI).
- Highlight the currently spoken word in an accent color. Use pop/scale animation on word change.
- Emphasis words (from the script JSON) get a different color or larger size.
- White text, thick black outline or shadow for contrast on any background.
- Font: bold sans-serif (e.g. Montserrat ExtraBold, Poppins Bold, Anton, or Impact).

---

## 7. Skill: Sound Design

- **Background music:** royalty-free, mood matched to the scene mood. Volume 8-12% under the voice, with auto-ducking while narration plays.
- Fade music in over 1s and out over 2s.
- Add light sound effects at key moments: a whoosh on transitions, a pop on stat cards, a soft hit on the hook. Keep them subtle and sparse.
- Never let music or SFX mask the voice.
- Only use music and SFX with licenses permitting monetized use. Record the source and license in `credits.txt` for every video.

---

## 8. Skill: Thumbnail & Metadata

### Thumbnail:
- 1280x720, readable at tiny size.
- Max 3-4 big words, high contrast, one clear focal subject.
- Strong color pop. Avoid clutter. Do not mislead with the imagery.

### Metadata:
- **Title:** under 60 characters, curiosity-driven, key term near the front.
- **Description:** first 2 lines carry the hook and keywords, then summary, chapters (long form), and credits.
- **Tags:** 8-15, mix of broad and specific.
- Add `#Shorts` for vertical short-form.

---

## 9. Skill: Quality Gate (run before export)

The pipeline must self-check and fix or flag any failure:
- [x] Hook appears in the first 3 seconds
- [x] No scene shows the same visual for longer than the max interval (2-4s)
- [x] No black frames or missing clips
- [x] No duplicate clips in the video
- [x] Captions are in sync (drift under 0.1s)
- [x] Audio levels consistent, no clipping, voice clearly audible (-16 LUFS)
- [x] Length within target range
- [x] Credits file generated (`credits.txt`)
- [x] Final file plays correctly (verify with ffprobe)

If a check fails, auto-repair once (re-fetch the clip, re-sync captions), then log a warning.

---

## 10. Skill: Model Layer (Free LLMs)

- One abstract `LLMProvider` interface: `generate(prompt, json_mode) -> str`.
- Supported providers: Gemini free tier, Groq, OpenRouter free models, Ollama (local), Hugging Face Inference free tier.
- Provider order and model names set in `config.yaml`.
- Auto-fallback to the next provider on rate limits or errors, with exponential backoff.
- Keys live in `.env`, never in code.

---

## 11. Skill: Reliability & Operations

- Every stage saves its output to disk. On failure, resume from the failed stage.
- Structured logging plus a progress bar per stage.
- Batch mode: generate N videos in one run (`--batch N`).
- Optional upload via YouTube Data API v3 with scheduled publishing, behind a flag (`--upload`).
- Keep a `history.json` of topics, clips, voices, and music used, so variety improves over time.

---

## 12. Skill: Policy & Originality Safeguards

- Unique script, unique angle, and varied visuals.
- Rotate voices, music, caption colors, and transitions within the channel's brand style so videos do not look cloned.
- Use only licensed or royalty-free assets. Credit sources in `credits.txt`.
- Disclose AI-generated or synthetic content where YouTube requires it.

---

## 13. Default Config Reference

```yaml
channel:
  niche: ""
  language: "en"
  format: "shorts"        # shorts | long
  tone: "energetic"
video:
  resolution: [1080, 1920]
  fps: 30
  max_seconds_per_visual: 3.5
  caption_words_per_chunk: 3
audio:
  music_volume: 0.10
  target_lufs: -16
llm:
  provider_order: ["gemini", "groq", "openrouter", "ollama"]
upload:
  enabled: false
```
