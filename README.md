# Autonomous Faceless YouTube Video Generator (v2: Rich Video & Character Presenter Edition)

A production-ready Python automation pipeline strictly implementing **SKILLS.md (v2: Rich Video Edition)** with an **Audio-Reactive Talking Character Presenter Engine** and **Automated Daily YouTube Shorts Uploading via GitHub Actions**.

Built using **ONLY free models, free APIs, and open-source tools**. No paid subscriptions required.

---

## 🚀 Key Features

1. **Audio-Reactive Character Presenter Engine**:
   - Realistic talking avatars with audio-reactive mouth/jaw animation driven by voice volume envelope.
   - Micro-expressions: natural breathing motion, speech head nods, and realistic eye blinks.
   - Glassmorphic presenter HUD badge (`🔥 COACH MARCUS | Functional Health Coach`).
   - Dynamic presentation layouts: Full-screen presenter, circular Picture-in-Picture (PIP), and split-screen data overlays.
   - Avatar roster included:
     - `Coach Marcus`: High-energy male athletic health & fitness coach.
     - `Coach Maya`: Motivational female fitness trainer.
     - `Dr. Julian`: Astrophysicist / science & space researcher.
     - `Analyst David`: Wall Street financial analyst.

2. **Automated YouTube Uploads via GitHub Actions (3x Daily)**:
   - Runs automatically 3 times every day at peak viewing hours (`0 3 * * *`, `0 8 * * *`, `0 14 * * *` — 8:30 AM, 1:30 PM, and 7:30 PM IST).
   - Autonomous topic selection: scores 10 fresh ideas, checks `data/history.json` to prevent duplicates, and picks the highest-scoring topic.
   - Synthesizes neural voiceover, animates the presenter, mixes ducked audio, renders word-level captions, and uploads directly to YouTube via Data API v3.
   - Automatically commits updated `data/history.json` back to your repo so it **never repeats a topic**.

3. **High-Retention Shorts Architecture (30–50s)**:
   - **0–3s Viral Hook**: Bold, curiosity-driven claim with zero fluff.
   - **Visual Dynamism**: Cuts every 2–4 seconds alternating between talking presenter, kinetic stat cards, high-res B-roll, and text cards.
   - **Word-Level Animated Captions**: Large, centered in the lower-middle safe zone (above YouTube UI elements) with active word scale-pop and neon accent highlights.
   - **Sound Design & Normalization**: 120 BPM driving pulse ducked to 10% under speech; normalized to **-16 LUFS** via FFmpeg.

---

## ⚙️ Initial Setup & GitHub Automation

### Step 1: Run One-Time YouTube OAuth Authorization (On your local machine)
To allow GitHub Actions to upload to your YouTube channel without popping up a browser, run the helper script once locally:

```bash
# 1. Download OAuth client ID JSON from Google Cloud Console (Desktop App)
#    and save it as 'client_secrets.json' in this folder.
python scripts/authenticate_youtube.py
```
This opens your browser, connects your YouTube channel, saves `data/youtube_token.json`, and prints the **`YOUTUBE_TOKEN_JSON`** secret.

---

### Step 2: Push to Your GitHub Repository

```bash
# Initialize and commit
git add .
git commit -m "feat: initial release with character presenter and automated daily youtube pipeline"

# Connect your GitHub repo (replace with your repo URL)
git remote add origin https://github.com/<YOUR_USERNAME>/<YOUR_REPO_NAME>.git
git branch -M main
git push -u origin main
```

---

### Step 3: Add Secrets to GitHub

In your GitHub repository, navigate to:  
**Settings** ➔ **Secrets and variables** ➔ **Actions** ➔ **New repository secret**

Add the following secrets:

| Secret Name | Description | Mandatory? |
|---|---|---|
| `YOUTUBE_TOKEN_JSON` | The exact JSON string printed by `python scripts/authenticate_youtube.py` | **Yes** (for uploads) |
| `YOUTUBE_PRIVACY_STATUS` | `public` (default), `unlisted`, or `private` | Optional (default: `public`) |
| `GEMINI_API_KEY` | Free Google AI Studio API key | Optional (uses offline curated fallback if omitted) |
| `PEXELS_API_KEY` | Free Pexels API key for live video clips | Optional |
| `PIXABAY_API_KEY` | Free Pixabay API key for live video clips | Optional |

---

### Step 4: Automated Daily Schedule
Once pushed and secrets are set:
- **Every day at 14:00 UTC (9:00 AM EST)**, GitHub Actions will spin up an Ubuntu runner, pick a new topic in **fitness / health / diet**, generate the 40-second Short with Coach Marcus, upload it to your YouTube channel with thumbnail and SEO tags, and commit the updated history.
- You can also trigger an upload anytime manually:  
  Go to **Actions** tab ➔ **Daily YouTube Shorts Automation** ➔ **Run workflow**.

---

## 💻 Local CLI Usage

Generate videos locally on your laptop:

```bash
# 1. Activate environment
source venv/bin/activate

# 2. Generate a 40s Health & Fitness Short with Coach Marcus
python main.py --topic "Why Drinking Coffee When You Wake Up Is Ruining Your Energy" --niche fitness --format shorts

# 3. Autonomous Mode (AI scores 10 candidates and picks the winner)
python main.py --auto --niche fitness --format shorts

# 4. Generate and Upload directly
python main.py --auto --niche fitness --format shorts --upload

# 5. Batch generation (e.g. generate 3 videos in one run)
python main.py --batch 3 --niche fitness --format shorts
```

---

## 📁 Project Structure

```
├── .github/workflows/
│   └── daily_youtube_upload.yml # GitHub Actions daily automated cron pipeline
├── assets/
│   ├── characters/              # Presenter portraits (Coach Marcus, Coach Maya, etc.)
│   └── fitness/                 # High-res curated B-roll (gym workouts, hydration)
├── data/
│   └── history.json             # Prevents repeated topics across runs
├── pipeline/
│   ├── character_engine.py      # Audio-reactive talking lip-sync and presenter layouts
│   ├── topic_generator.py       # 10 candidate generator & formula scorer
│   ├── script_writer.py         # Structured JSON script writer with viral hook
│   ├── voiceover.py             # Edge-TTS voice synthesis & -16 LUFS normalization
│   ├── visuals.py               # Visual pacing (every 2-4s) & asset waterfall
│   ├── captions.py              # Word-level ASS safe-zone subtitles with pop animation
│   ├── video_assembly.py        # Ken Burns, color grade, ducked audio & SFX
│   ├── thumbnail.py             # 1280x720 high-contrast thumbnail generator
│   ├── uploader.py              # YouTube Data API v3 headless uploader
│   └── quality_gate.py          # Pre & post-assembly verification gate
├── scripts/
│   └── authenticate_youtube.py  # One-click YouTube OAuth2 authorization script
├── config.yaml                  # Pipeline configuration
├── requirements.txt             # Python dependencies
└── main.py                      # Main entrypoint CLI
```

---

## 📜 Commercial Licensing
All voiceovers (Edge-TTS), procedural sound design, fonts, and assets adhere to royalty-free / open-source standards. Every video run generates a standalone `credits.txt` documenting all sources.
