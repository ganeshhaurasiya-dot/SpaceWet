"""
Skill 2: Script Writing (v2: Rich Video Edition).
Generates high-retention faceless video scripts with:
  - Hook (0-3s): bold claim, question, or surprising fact (NO greetings)
  - Setup (3-10s): why it matters or context
  - Body (10-45s): 3-5 beats (each beat 1 idea, max 15 words/sentence, max 2 sentences)
  - Payoff / twist (last 5-8s)
  - Loop-friendly ending
Strictly conforms to v2 JSON schema with auto-retry on validation error.
Dynamic topic-aware offline synthesis for 100% offline accuracy.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, ValidationError

from pipeline.config import AppConfig
from pipeline.llm_provider import LLMManager


class SceneItem(BaseModel):
    id: int = Field(..., description="Sequential scene index starting at 1")
    narration: str = Field(..., description="Spoken narration text (max 15 words per sentence, max 2 sentences)")
    spoken_text: Optional[str] = Field(default=None, description="Optional phonetic Devanagari text for native TTS pronunciation")
    visual_keywords: List[str] = Field(..., description="3 search keyword variants for stock/visual retrieval")
    visual_type: str = Field(..., description="video | image | ai_image | text_card | stat_card")
    mood: str = Field(..., description="tense | calm | exciting | mysterious")
    emphasis_words: List[str] = Field(default_factory=list, description="Keywords to emphasize with pop/scale effect")
    est_duration_sec: float = Field(..., description="Estimated duration in seconds")


class ScriptV2(BaseModel):
    title: str = Field(..., description="Curiosity-driven title under 60 chars")
    hook: str = Field(..., description="First 3 seconds hook statement")
    scenes: List[SceneItem] = Field(..., description="3-7 sequential scenes")
    description: str = Field(..., description="First 2 lines carry hook + keywords, then summary & credits")
    tags: List[str] = Field(..., description="8-15 broad and specific tags")
    thumbnail_text: str = Field(..., description="Max 3-4 big bold words for thumbnail")


class ScriptWriter:
    def __init__(self, config: AppConfig):
        self.config = config
        self.llm = LLMManager(config.llm.provider_order)

    def generate_script(
        self,
        topic: str,
        niche: str,
        format_type: str = "shorts",
        target_duration_sec: int = 45,
    ) -> ScriptV2:
        """
        Generates a validated ScriptV2 matching Skill 2.
        Retries up to 3 times with error feedback if malformed.
        """
        system_prompt = self._build_prompt(topic, niche, format_type, target_duration_sec)
        last_error = ""

        # Check if any LLM is available before attempting network calls
        has_available_llm = any(p.is_available() for p in self.llm.providers.values())

        if has_available_llm:
            for attempt in range(3):
                prompt = system_prompt
                if last_error:
                    prompt += f"\n\nPREVIOUS ATTEMPT FAILED WITH VALIDATION ERROR: {last_error}\nFIX THE ERROR AND RETURN 100% VALID JSON ONLY."

                raw = self.llm.generate(prompt, json_mode=True)
                if raw:
                    try:
                        parsed = self._extract_json(raw)
                        validated = ScriptV2(**parsed)
                        self._post_process_script(validated, format_type)
                        return validated
                    except (json.JSONDecodeError, ValidationError, Exception) as e:
                        last_error = str(e)
                        print(f"[Script] Attempt {attempt + 1} validation failed: {last_error}. Retrying...")

        # If LLM not configured or failed, use dynamic topic-aware offline synthesis
        print(f"[Script] Synthesizing topic-specific script for: \"{topic}\"...")
        return self._generate_offline_script(topic, niche, format_type, target_duration_sec)

    def _build_prompt(self, topic: str, niche: str, format_type: str, duration_sec: int) -> str:
        is_short = format_type.lower() == "shorts"
        lang = getattr(self.config.channel, "language", "en")
        is_hinglish = lang == "hinglish"

        structure_guide = """
STRUCTURE FOR SHORTS (40-60 sec):
- Scene 1: Hook (0-4s): a bold claim, question, or surprising shocker about this topic. NO greetings, NO "welcome back".
- Scene 2: Setup (4-12s): why it matters or the hidden shocker/problem.
- Scenes 3-4: Body beats (12-32s): 2 clear points explaining the science or facts simply.
- Scene 5: Actionable takeaway / practical rule (32-42s).
- Scene 6: Payoff / Loop-friendly ending (42-50s): short provocative question or call to action.
Total word count across all scenes MUST be between 110 and 135 words so the spoken audio lands strictly between 40 and 60 seconds!
""" if is_short else """
STRUCTURE FOR LONG FORM (5-10 min):
- Scene 1: Hook and promise.
- Scenes 2-7: 5-6 structured chapters, each opening a new curiosity loop.
- Final Scene: Recap and payoff call to action.
"""

        language_instruction = """
LANGUAGE: Conversational HINGLISH (Natural Hindi + English mix in Roman script).
- Write in ROMAN script (Latin English alphabet, e.g., 'Subah uthte hi paani piyo boss!').
- Style: Energetic, relatable, conversational Indian creator tone (like BeerBiceps, Fit Tuber, Raj Shamani).
- Use natural everyday phrases: 'Boss', 'Suno', 'Sach to ye hai', 'Ek minute ruko', 'Kya aapko pata hai?'.
- NO overly formal Sanskritized Hindi, NO robotic literal translations.
- Total word count MUST be ~115-135 words (strictly 40-60 seconds speaking time).
""" if is_hinglish else """
LANGUAGE: English (Clear, punchy, international creator tone).
Total word count MUST be ~115-135 words for 40-60 seconds duration.
"""

        visual_types_rule = (
            "5. visual_type MUST vary across scenes (mix 'video', 'image', 'ai_image', 'stat_card', 'text_card'). NEVER show 'character_presenter' and NEVER show the same type twice in a row!"
            if niche == "space"
            else "5. visual_type MUST vary across scenes (mix 'character_presenter', 'video', 'image', 'stat_card', 'text_card'). NEVER show the same type twice in a row!"
        )
        default_scene_type = "video" if niche == "space" else "character_presenter"
        thumb_example = '"PILLARS OF CREATION", "BLACK HOLE SECRET"' if niche == "space" else '"PAANI KA SECRET", "COFFEE BAND KARO"'
        kw_note = (
            "6. visual_keywords: 3 specific astronomical search keywords (nebula, galaxy, black hole, James Webb, supernova, cosmos) matching the ACTUAL scene."
            if niche == "space"
            else "6. visual_keywords: 3 search keyword variants matching the ACTUAL scene narration and topic."
        )

        return f"""You are a master YouTube Shorts scriptwriter. Write a high-retention script for:
TOPIC: "{topic}"
NICHE: {niche}
FORMAT: {format_type} ({duration_sec}s target)

{language_instruction}

{structure_guide}

CRITICAL RULES:
1. Write for the ear: short sentences, active voice, punchy words.
2. Max 15 words per sentence. Max 2 sentences per scene.
3. Open a new curiosity loop every 8-10 seconds.
4. NO filler words ("so", "basically", "in this video", "hey guys").
{visual_types_rule}
{kw_note}
7. emphasis_words: list 1-3 specific words per scene to get visual pop styling.
8. thumbnail_text: Max 3-4 BIG words (e.g. {thumb_example}).
9. title: Under 60 characters, curiosity-driven.

Return ONLY a valid JSON object matching this exact schema:
{{
  "title": "Title under 60 chars",
  "hook": "Opening hook sentence",
  "scenes": [
    {{
      "id": 1,
      "narration": "First 3 seconds hook statement about {topic}.",
      "visual_keywords": ["keyword variant 1", "keyword variant 2", "keyword variant 3"],
      "visual_type": "{default_scene_type}",
      "mood": "tense",
      "emphasis_words": ["statement"],
      "est_duration_sec": 7.0
    }}
  ],
  "description": "First 2 lines carry hook & keywords.\\n\\nSummary paragraph.\\n\\n#Shorts #{niche}",
  "tags": ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6", "tag7", "tag8"],
  "thumbnail_text": "3 BIG WORDS"
}}
"""

    def _extract_json(self, raw: str) -> Dict[str, Any]:
        cleaned = raw.strip()
        if "```json" in cleaned:
            match = re.search(r"```json\s*(.*?)\s*```", cleaned, re.DOTALL)
            if match:
                cleaned = match.group(1).strip()
        elif "```" in cleaned:
            match = re.search(r"```\s*(.*?)\s*```", cleaned, re.DOTALL)
            if match:
                cleaned = match.group(1).strip()

        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1:
            cleaned = cleaned[start:end+1]

        return json.loads(cleaned)

    def _post_process_script(self, script: ScriptV2, format_type: str, niche: Optional[str] = None) -> None:
        """Enforces Skill 4: High retention visual pacing."""
        active_niche = (niche or getattr(self.config.channel, "niche", "space")).lower()
        is_fitness_niche = active_niche in ("fitness", "health", "diet")
        types_cycle = ["video", "image", "ai_image", "stat_card", "video", "ai_image"]
        total_scenes = len(script.scenes)
        for i, s in enumerate(script.scenes):
            if active_niche == "space":
                if s.visual_type == "character_presenter":
                    s.visual_type = types_cycle[i % len(types_cycle)]
                continue
            if i == 0 and is_fitness_niche:
                # Scene 1 Hook: Start with the talking narrator video for fitness/health
                s.visual_type = "character_presenter"
            elif i == total_scenes - 1 and is_fitness_niche:
                # Final Scene CTA: Close with the talking narrator video for fitness/health
                s.visual_type = "character_presenter"
            else:
                # Body beats: Cycle between video, image, stat_card, text_card
                if s.visual_type == "character_presenter" and not (is_fitness_niche and i in [0, total_scenes - 1, 4]):
                    s.visual_type = types_cycle[i % len(types_cycle)]
                elif i > 0 and s.visual_type == script.scenes[i - 1].visual_type:
                    alt = types_cycle[i % len(types_cycle)]
                    if alt == script.scenes[i - 1].visual_type:
                        alt = "video" if alt != "video" else "image"
                    s.visual_type = alt

    def _generate_offline_script(
        self,
        topic: str,
        niche: str,
        format_type: str,
        duration_sec: int,
    ) -> ScriptV2:
        """
        Dynamic, topic-aware, Skill-2-compliant script generator.
        Extracts subject entities from the input topic and constructs a cohesive,
        high-retention narrative with domain-specific science and actionable coaching.
        """
        clean_topic = topic.strip().title()
        lang = getattr(self.config.channel, "language", "en")

        # ── Check for specialized curated scripts for known topic seeds ──
        curated = self._get_curated_script(clean_topic, niche)
        if curated:
            self._post_process_script(curated, format_type)
            return curated

        # ── Domain-Aware Dynamic Synthesizer ─────────────────────────────
        stopwords = {
            "the", "a", "an", "why", "how", "what", "is", "of", "and", "in", "to", "for", "that",
            "this", "inside", "recorded", "completely", "actually", "ke", "ka", "ki", "me", "se",
            "ko", "jo", "hain", "kya", "kyun", "kaise", "hoga", "karo", "karein", "boss", "3", "4", "5", "10", "14", "hai"
        }
        words = [w.strip("?,.:;\"'!") for w in clean_topic.split() if w.lower() not in stopwords]
        subject_term = " ".join(words[:2]) if words else "fitness habit"
        core_kw = words[0] if words else niche
        t_low = clean_topic.lower()

        if lang == "hinglish":
            if any(w in t_low for w in ["weight gain", "vajan badh", "bulk", "mass gainer", "hardgainer", "patle"]):
                scenes = [
                    SceneItem(
                        id=1,
                        narration="Bahut khana khane ke baad bhi weight gain nahi ho raha boss? To aap calorie surplus aur absorption ka main rule miss kar rahe ho!",
                        visual_keywords=["muscular male athletic fitness coach presenter", "high calorie healthy food bowl", "fitness transformation weight gain"],
                        visual_type="character_presenter",
                        mood="tense",
                        emphasis_words=["weight gain", "calorie surplus", "boss"],
                        est_duration_sec=7.2,
                    ),
                    SceneItem(
                        id=2,
                        narration="Patle logon ka fast metabolism aur NEAT extra calories turant burn kar deta hai, aur junk food se sirf belly fat badhta hai.",
                        visual_keywords=["metabolism energy chart glowing", "healthy oats banana smoothie", "lean muscle anatomy 3d"],
                        visual_type="stat_card",
                        mood="mysterious",
                        emphasis_words=["metabolism", "lean bulk"],
                        est_duration_sec=7.8,
                    ),
                    SceneItem(
                        id=3,
                        narration="Clean weight gain ke liye roz 300 se 500 extra calories liquid smoothies se lo: oats, kela, peanut butter aur doodh mix karke.",
                        visual_keywords=["banana peanut butter oats smoothie", "glass nutritious protein shake", "healthy nutrition meal prep"],
                        visual_type="image",
                        mood="exciting",
                        emphasis_words=["300 se 500 calories", "liquid smoothies"],
                        est_duration_sec=8.0,
                    ),
                    SceneItem(
                        id=4,
                        narration="Saath me hafte me 4 din compound strength training karo aur har kg bodyweight par 1.6 gram protein zaroor lo.",
                        visual_keywords=["muscular athlete compound barbell squats", "clean protein paneer eggs plate", "gym workout intensity"],
                        visual_type="text_card",
                        mood="exciting",
                        emphasis_words=["strength training", "1.6 gram protein"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=5,
                        narration="Sirf 30 din ye clean surplus follow karo, aapka healthy weight aur solid muscle mass dono tezi se badhega.",
                        visual_keywords=["muscular athletic physique gym mirror", "fitness coach confident smiling", "healthy strong athlete"],
                        visual_type="character_presenter",
                        mood="exciting",
                        emphasis_words=["healthy weight", "solid muscle"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=6,
                        narration="Aapka current weight kitna hai aur target kya hai? Niche comment me likho aur daily fitness hacks ke liye follow karo!",
                        visual_keywords=["muscular male coach thumbs up camera", "gym motivation high energy", "follow subscribe alert"],
                        visual_type="character_presenter",
                        mood="exciting",
                        emphasis_words=["comment", "follow karo"],
                        est_duration_sec=7.0,
                    ),
                ]
            elif any(w in t_low for w in ["disease", "bimari", "diabetes", "heart", "artery", "blood pressure", "immune", "immunity", "arthritis", "joint", "vitamin b12"]):
                scenes = [
                    SceneItem(
                        id=1,
                        narration=f"Kya aapko pata hai ki 80 percent chronic bimariyan galat daily lifestyle se shuru hoti hain boss, aur inhe naturally roka ja sakta hai!",
                        visual_keywords=["fitness coach athletic presenter", "healthy human heart circulation 3d", "preventive health science"],
                        visual_type="character_presenter",
                        mood="tense",
                        emphasis_words=["80 percent", "prevent", "boss"],
                        est_duration_sec=7.4,
                    ),
                    SceneItem(
                        id=2,
                        narration=f"Blood sugar spikes, silent inflammation aur kamzor immunity slowly heart, liver aur nerves ko damage karte rehte hain.",
                        visual_keywords=["blood glucose monitor levels", "cellular inflammation 3d biology", "healthy arteries blood flow"],
                        visual_type="stat_card",
                        mood="mysterious",
                        emphasis_words=["blood sugar", "inflammation"],
                        est_duration_sec=7.8,
                    ),
                    SceneItem(
                        id=3,
                        narration=f"Clinical studies dikhati hain ki khane me pehle fiber salad, phir protein aur end me carbs lene se glucose spike 40 percent kam hota hai.",
                        visual_keywords=["fresh colorful vegetable salad bowl", "clean balanced nutrition plate", "blood sugar curve stable graph"],
                        visual_type="image",
                        mood="exciting",
                        emphasis_words=["fiber salad", "40 percent kam"],
                        est_duration_sec=8.2,
                    ),
                    SceneItem(
                        id=4,
                        narration=f"Roz 15 minute morning sunlight lo, haldi-omega foods add karo aur har meal ke baad 10 minute walk zaroor karo.",
                        visual_keywords=["morning sunlight outdoor walk", "turmeric ginger healthy spices", "brisk walking park wellness"],
                        visual_type="text_card",
                        mood="exciting",
                        emphasis_words=["morning sunlight", "10 minute walk"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=5,
                        narration=f"Ye chhoti daily habits aapke heart, metabolism aur immunity ko saalon tak strong aur disease-free rakhti hain.",
                        visual_keywords=["fitness coach smiling vibrant health", "active healthy lifestyle sunrise", "strong immune energy"],
                        visual_type="character_presenter",
                        mood="exciting",
                        emphasis_words=["heart", "disease-free"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=6,
                        narration=f"Aap kis health goal par kaam kar rahe ho? Comment me batao aur daily science-backed prevention tips ke liye follow karo!",
                        visual_keywords=["coach thumbs up camera gym", "healthy longevity motivation", "follow subscribe alert"],
                        visual_type="character_presenter",
                        mood="exciting",
                        emphasis_words=["comment", "follow karo"],
                        est_duration_sec=7.0,
                    ),
                ]
            elif any(w in t_low for w in ["gym", "workout", "squat", "deadlift", "biceps", "chest", "muscle", "lifting", "heavy"]):
                scenes = [
                    SceneItem(
                        id=1,
                        narration=f"Agar aap gym me ghanto bahaate ho aur muscle growth stuck hai boss, to ye secret rule jaan lo!",
                        visual_keywords=["muscular male athletic fitness coach presenter", f"{core_kw} heavy workout gym", "intense muscular athlete training"],
                        visual_type="character_presenter",
                        mood="tense",
                        emphasis_words=["muscle growth", "boss", "secret rule"],
                        est_duration_sec=7.2,
                    ),
                    SceneItem(
                        id=2,
                        narration=f"90 percent log progressive overload aur mechanical tension miss karte hain, jisse muscle fibers me growth trigger nahi hoti.",
                        visual_keywords=["muscular male athlete lifting heavy weights", "muscle hypertrophy fibers cellular 3d", "gym workout bench press"],
                        visual_type="stat_card",
                        mood="mysterious",
                        emphasis_words=["progressive overload", "mechanical tension"],
                        est_duration_sec=7.8,
                    ),
                    SceneItem(
                        id=3,
                        narration=f"Clinical research prove karti hai ki har set ko 1 se 2 reps in reserve tak push karne se muscle protein synthesis 40 percent badhta hai.",
                        visual_keywords=["muscular bodybuilder form dumbbells", "muscle growth bar chart graph", "gym training intensity"],
                        visual_type="image",
                        mood="exciting",
                        emphasis_words=["research", "40 percent boost"],
                        est_duration_sec=8.0,
                    ),
                    SceneItem(
                        id=4,
                        narration=f"Sahi form maintain karo, eccentric phase ko 3 seconds slow control karo aur daily 1.6 gram protein per kg lo.",
                        visual_keywords=["muscular athlete slow eccentric pullups", "clean high protein nutrition plate", "athletic trainer form"],
                        visual_type="text_card",
                        mood="exciting",
                        emphasis_words=["slow control", "protein per kg"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=5,
                        narration=f"Sirf 4 week ye discipline follow karo, aapki lifts explode hongi aur muscle thickness visibly double dikhegi.",
                        visual_keywords=["muscular male athlete flexing biceps", "athletic physique mirror transformation", "confident fitness coach"],
                        visual_type="character_presenter",
                        mood="exciting",
                        emphasis_words=["lifts explode", "muscle thickness"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=6,
                        narration=f"Aapki favorite exercise kaunsi hai? Niche comment me batao aur daily verified gym hacks ke liye follow karo!",
                        visual_keywords=["muscular male coach thumbs up camera", "gym motivation high energy", "follow subscribe alert"],
                        visual_type="character_presenter",
                        mood="exciting",
                        emphasis_words=["comment", "follow karo"],
                        est_duration_sec=7.0,
                    ),
                ]
            elif any(w in t_low for w in ["liver", "gut", "bloating", "digestion", "gas", "detox", "stomach"]):
                scenes = [
                    SceneItem(
                        id=1,
                        narration=f"Aapka digestive system body ka core engine hai boss, lekin 90 percent log isko roz damage kar rahe hain!",
                        visual_keywords=["fitness coach athletic presenter", "human digestive tract 3d anatomy", "healthy stomach organs"],
                        visual_type="character_presenter",
                        mood="tense",
                        emphasis_words=["digestive system", "boss", "damage"],
                        est_duration_sec=7.2,
                    ),
                    SceneItem(
                        id=2,
                        narration=f"Processed seed oils aur late-night eating se gut microbiome me bad bacteria badhte hain, jisse chronic bloating aur fatigue hoti hai.",
                        visual_keywords=["gut microbiome bacteria cellular microscope", "stomach bloating inflammation", "unhealthy processed snacks"],
                        visual_type="stat_card",
                        mood="mysterious",
                        emphasis_words=["gut microbiome", "bloating", "fatigue"],
                        est_duration_sec=7.8,
                    ),
                    SceneItem(
                        id=3,
                        narration=f"Medical research ke mutabiq, natural probiotics aur fiber digestive enzymes ko activate karke nutrient absorption 30 percent boost karte hain.",
                        visual_keywords=["fresh curd probiotic bowl active", "digestion enzyme activation glow", "healthy gut biology"],
                        visual_type="image",
                        mood="exciting",
                        emphasis_words=["probiotics", "absorption boost"],
                        est_duration_sec=8.0,
                    ),
                    SceneItem(
                        id=4,
                        narration=f"Daily subah ek glass warm water piyo, meals ke saath salad include karo aur khana khane ke baad 100 kadam walk karo.",
                        visual_keywords=["pure warm water lemon morning", "green fiber salad plate", "walking outdoor brisk park"],
                        visual_type="text_card",
                        mood="exciting",
                        emphasis_words=["warm water", "100 kadam walk"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=5,
                        narration=f"Sirf do week me stomach completely light feel karega, facial skin clear hogi aur natural energy all-day bani rahegi.",
                        visual_keywords=["fitness coach smiling vibrant energy", "healthy glowing skin face", "athletic active person morning"],
                        visual_type="character_presenter",
                        mood="exciting",
                        emphasis_words=["stomach light", "skin clear", "energy"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=6,
                        narration=f"Aapka digestion kaisa rehta hai? Niche comment me batao aur daily internal health secrets ke liye follow karo!",
                        visual_keywords=["coach camera thumbs up gym", "fitness motivation healthy lifestyle", "follow subscribe bell"],
                        visual_type="character_presenter",
                        mood="exciting",
                        emphasis_words=["comment", "follow karo"],
                        est_duration_sec=7.0,
                    ),
                ]
            elif niche == "space":
                topic_subject = clean_topic.split(":")[0].strip() if ":" in clean_topic else clean_topic
                scenes = [
                    SceneItem(
                        id=1,
                        narration=f"Kya aap jaante ho ki {topic_subject} ne poori astrophysics ki samajh ko hila kar rakh diya hai!",
                        visual_keywords=[f"{subject_term} nebula deep space", "carina nebula james webb", "spiral galaxy cosmos"],
                        visual_type="video",
                        mood="tense",
                        emphasis_words=[core_kw, "astrophysics"],
                        est_duration_sec=7.2,
                    ),
                    SceneItem(
                        id=2,
                        narration=f"Jab James Webb aur Hubble telescope ne {subject_term} ko deep infrared me capture kiya, to hazaron light-years door ajeeb cosmic signals mile.",
                        visual_keywords=["james webb space telescope", "pillars of creation eagle nebula", "andromeda galaxy stars"],
                        visual_type="image",
                        mood="mysterious",
                        emphasis_words=["James Webb", "light-years"],
                        est_duration_sec=7.8,
                    ),
                    SceneItem(
                        id=3,
                        narration=f"Is region me glowing gas clouds, cosmic dust aur extreme gravity milkar naye stars aur galaxies ko janm dete hain.",
                        visual_keywords=["orion nebula glowing gas", "crab nebula supernova", "deep space cosmic dust"],
                        visual_type="ai_image",
                        mood="exciting",
                        emphasis_words=["glowing gas", "gravity"],
                        est_duration_sec=7.8,
                    ),
                    SceneItem(
                        id=4,
                        narration="Scientists ke mutabik yahan energy ka scale hamare pure solar system se karodon guna zyada powerful hai.",
                        visual_keywords=["black hole accretion disk", "whirlpool galaxy spiral", "supernova explosion space"],
                        visual_type="stat_card",
                        mood="mysterious",
                        emphasis_words=["karodon guna", "solar system"],
                        est_duration_sec=7.4,
                    ),
                    SceneItem(
                        id=5,
                        narration="Har ek nebula aur galaxy hamare universe ke origin ki ek chhupi hui kahani sunati hai jo hum abhi padhna shuru kar rahe hain.",
                        visual_keywords=["sombrero galaxy deep space", "milky way core stars", "ring nebula hubble"],
                        visual_type="video",
                        mood="exciting",
                        emphasis_words=["universe", "origin"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=6,
                        narration="Aapko space ka sabse mysterious object kaun sa lagta hai—Nebula, Galaxy ya Black Hole? Comment me likho aur follow karo!",
                        visual_keywords=["horsehead nebula space", "deep space starfield nebula", "cosmic horizon stars"],
                        visual_type="ai_image",
                        mood="exciting",
                        emphasis_words=["Nebula", "follow karo"],
                        est_duration_sec=7.0,
                    ),
                ]
                thumb_words = f"{core_kw.upper()} SPACE"[:20]
                script = ScriptV2(
                    title=f"{clean_topic}"[:58],
                    hook=scenes[0].narration,
                    scenes=scenes,
                    description=(
                        f"{scenes[0].narration}\n\n"
                        f"{clean_topic} — deep space nebulae, galaxies aur cosmic science ka Hinglish breakdown.\n\n"
                        f"#Shorts #Space #Nebula #Galaxy #Astronomy #Universe"
                    ),
                    tags=["hinglish", "space", "nebula", "galaxy", "universe", "nasa", "james webb", "shorts", "astronomy"],
                    thumbnail_text=thumb_words,
                )
                self._post_process_script(script, format_type)
                return script
            else:
                scenes = [
                    SceneItem(
                        id=1,
                        narration=f"Agar aap bhi fitness aur health me real results chahte ho boss, to ye scientifically verified fact aaj hi jaan lo!",
                        visual_keywords=["fitness coach athletic presenter", f"{subject_term} dramatic athletic", "indian fitness science"],
                        visual_type="character_presenter",
                        mood="tense",
                        emphasis_words=["real results", "boss", "verified fact"],
                        est_duration_sec=7.2,
                    ),
                    SceneItem(
                        id=2,
                        narration=f"Medical science prove kar chuki hai ki {subject_term} par daily focus karne se cellular recovery aur metabolic rate turant optimize hote hain.",
                        visual_keywords=[f"{subject_term} medical research 3d", "cellular energy mitochondria", "human biological health"],
                        visual_type="stat_card",
                        mood="mysterious",
                        emphasis_words=["medical science", "cellular recovery"],
                        est_duration_sec=7.8,
                    ),
                    SceneItem(
                        id=3,
                        narration=f"Jab aap sahi routine follow karte ho, to body me stress hormones 25 percent drop hote hain aur natural growth hormone spike hota hai.",
                        visual_keywords=["cortisol hormone dropping graph", "growth hormone athletic surge", "healthy heart pumping"],
                        visual_type="image",
                        mood="exciting",
                        emphasis_words=["stress drop", "growth hormone"],
                        est_duration_sec=8.0,
                    ),
                    SceneItem(
                        id=4,
                        narration=f"Iska simple daily rule hai: subah ke pehle 2 ghante discipline maintain karo aur pure din hydration intact rakho.",
                        visual_keywords=["morning discipline alarm clock", "glass pure fresh water", "daily fitness habits"],
                        visual_type="text_card",
                        mood="exciting",
                        emphasis_words=["morning discipline", "hydration intact"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=5,
                        narration=f"Sirf 14 din me aapki daily stamina double hogi, focus razor-sharp hoga aur stubborn body fat melt hone lagega.",
                        visual_keywords=["fitness coach smiling high stamina", "athletic runner morning sunrise", "vibrant healthy lifestyle"],
                        visual_type="character_presenter",
                        mood="exciting",
                        emphasis_words=["stamina double", "focus sharp"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=6,
                        narration=f"Kya aap ye 14 din ka challenge start karoge? Niche comment me batao aur daily verified fitness secrets ke liye follow karo!",
                        visual_keywords=["coach thumbs up camera gym", "fitness motivation high energy", "follow subscribe alert"],
                        visual_type="character_presenter",
                        mood="exciting",
                        emphasis_words=["comment", "follow karo"],
                        est_duration_sec=7.0,
                    ),
                ]

            thumb_words = f"{core_kw.upper()} KA SACH"[:20]
            script = ScriptV2(
                title=f"{clean_topic}: Sahi Tarika Aur Fayde",
                hook=scenes[0].narration,
                scenes=scenes,
                description=(
                    f"{scenes[0].narration}\n\n"
                    f"{clean_topic} ke baare me complete breakdown aur scientifically verified facts.\n\n"
                    f"#Shorts #hinglish #fitness #health #{niche.replace(' ', '')}"
                ),
                tags=["hinglish", niche, "fitness", "health", "shorts", "bodybuilding", "diet", subject_term.lower()[:20]],
                thumbnail_text=thumb_words,
            )
            self._post_process_script(script, format_type)
            return script

        # Build dynamic, high-engagement scenes tailored to this exact topic (English default)
        if niche == "space":
            scenes = [
                SceneItem(
                    id=1,
                    narration=f"What NASA and James Webb just revealed about {clean_topic} is rewriting modern astrophysics.",
                    visual_keywords=[f"{subject_term} nebula space", "carina nebula james webb", "spiral galaxy cosmos"],
                    visual_type="video",
                    mood="tense",
                    emphasis_words=["James Webb", "astrophysics"],
                    est_duration_sec=7.0,
                ),
                SceneItem(
                    id=2,
                    narration=f"Deep inside {subject_term}, cosmic dust and ionized gas stretch across trillions of kilometers of interstellar space.",
                    visual_keywords=["pillars of creation eagle nebula", "orion nebula hubble", "andromeda galaxy stars"],
                    visual_type="image",
                    mood="mysterious",
                    emphasis_words=["trillions", "interstellar"],
                    est_duration_sec=7.5,
                ),
                SceneItem(
                    id=3,
                    narration="Extreme shockwaves compress hydrogen clouds until newborn stars ignite inside glowing cosmic pillars.",
                    visual_keywords=["crab nebula supernova", "nebula star formation", "whirlpool galaxy spiral"],
                    visual_type="ai_image",
                    mood="tense",
                    emphasis_words=["shockwaves", "ignite"],
                    est_duration_sec=7.5,
                ),
                SceneItem(
                    id=4,
                    narration="Infrared wavelengths pierce right through dense dust, exposing galaxies billions of light years away.",
                    visual_keywords=["james webb deep field galaxies", "sombrero galaxy space", "ring nebula"],
                    visual_type="stat_card",
                    mood="mysterious",
                    emphasis_words=["Infrared", "billions"],
                    est_duration_sec=7.5,
                ),
                SceneItem(
                    id=5,
                    narration="Every nebula and galaxy is a time capsule of the early universe. Which cosmic object fascinates you most?",
                    visual_keywords=["milky way galaxy core", "horsehead nebula", "deep space black hole"],
                    visual_type="video",
                    mood="exciting",
                    emphasis_words=["time capsule", "universe"],
                    est_duration_sec=6.5,
                ),
            ]
        else:
            scenes = [
                SceneItem(
                    id=1,
                    narration=f"What if the truth behind {clean_topic} is completely backwards? For decades, experts kept the real data classified.",
                    visual_keywords=[f"{subject_term} dramatic", f"{core_kw} macro", f"{niche} concept dark"],
                    visual_type="video",
                    mood="tense",
                    emphasis_words=["backwards", "classified"],
                    est_duration_sec=7.0,
                ),
                SceneItem(
                    id=2,
                    narration=f"When deep forensic sensors first analyzed {subject_term}, the readings broke every established model.",
                    visual_keywords=[f"{core_kw} data screen", f"{subject_term} technical", "digital telemetry network"],
                    visual_type="stat_card",
                    mood="mysterious",
                    emphasis_words=["analyzed", "readings"],
                    est_duration_sec=7.5,
                ),
                SceneItem(
                    id=3,
                    narration=f"Instead of random behavior, the mechanism showed an exact mathematically repeating frequency.",
                    visual_keywords=[f"{subject_term} closeup", f"{core_kw} mechanism gears", "wave oscillation monitor"],
                    visual_type="image",
                    mood="tense",
                    emphasis_words=["repeating", "frequency"],
                    est_duration_sec=7.5,
                ),
                SceneItem(
                    id=4,
                    narration=f"This single anomaly proves that {clean_topic} was never an accident. Someone engineered the leverage first.",
                    visual_keywords=[f"{subject_term} architecture", f"{core_kw} night lighting", "dark boardroom mystery"],
                    visual_type="text_card",
                    mood="mysterious",
                    emphasis_words=["engineered", "accident"],
                    est_duration_sec=7.5,
                ),
                SceneItem(
                    id=5,
                    narration=f"Recognize the pattern today, or pay the price tomorrow. What do you think really happened?",
                    visual_keywords=[f"{subject_term} horizon sunrise", f"{core_kw} dramatic reveal", "cinematic landscape gold"],
                    visual_type="video",
                    mood="exciting",
                    emphasis_words=["pattern", "happened"],
                    est_duration_sec=6.5,
                ),
            ]

        # Generate 3-4 big bold words for thumbnail
        thumb_words = " ".join(words[:3]).upper() if words else "THE UNTOLD TRUTH"

        script = ScriptV2(
            title=f"{clean_topic}: The Hidden Truth",
            hook=scenes[0].narration,
            scenes=scenes,
            description=(
                f"{scenes[0].narration}\n\n"
                f"The complete breakdown of {clean_topic} and what it means today.\n\n"
                f"#Shorts #{niche.replace(' ', '')} #facts #curiosity"
            ),
            tags=[niche, "shorts", "viral", "curiosity", "documentary", subject_term.lower()[:25], "facts", "knowledge"],
            thumbnail_text=thumb_words[:24],
        )
        self._post_process_script(script, format_type)
        return script

    def _get_curated_script(self, topic: str, niche: str) -> Optional[ScriptV2]:
        """Provides exact factual scripts for high-frequency topics across all niches."""
        lower_t = topic.lower()
        lang = getattr(self.config.channel, "language", "en")

        # ── 0a. Conversational Hinglish Curated Scripts (Roman Script) ───
        if lang == "hinglish":
            if niche == "space":
                if "pillars" in lower_t or "eagle" in lower_t:
                    return ScriptV2(
                        title="Pillars Of Creation Nebula Ke Andar Kya Chhupa Hai",
                        hook="Earth se 6500 light-years door space me 5 light-years lambe cosmic pillars khade hain—par inke andar kya hai?",
                        scenes=[
                            SceneItem(
                                id=1,
                                narration="Earth se 6500 light-years door space me 5 light-years lambe cosmic pillars khade hain—par inke andar kya hai?",
                                visual_keywords=["pillars of creation eagle nebula", "eagle nebula james webb", "deep space nebula stars"],
                                visual_type="video",
                                mood="tense",
                                emphasis_words=["6500 light-years", "cosmic pillars"],
                                est_duration_sec=7.5,
                            ),
                            SceneItem(
                                id=2,
                                narration="Ye koi solid chattan nahi, balki thandi hydrogen gas aur cosmic dust ke gigantic clouds hain jahan naye stars paida hote hain.",
                                visual_keywords=["pillars of creation hubble", "carina nebula dust clouds", "star formation nebula"],
                                visual_type="image",
                                mood="mysterious",
                                emphasis_words=["hydrogen gas", "naye stars"],
                                est_duration_sec=8.0,
                            ),
                            SceneItem(
                                id=3,
                                narration="James Webb Telescope ke infrared cameras ne jab dust ke paar dekha, to pillars ke tips me hazaron chamakte baby stars mile.",
                                visual_keywords=["james webb pillars of creation infrared", "newborn protostars nebula", "orion nebula stars"],
                                visual_type="ai_image",
                                mood="exciting",
                                emphasis_words=["James Webb", "baby stars"],
                                est_duration_sec=8.0,
                            ),
                            SceneItem(
                                id=4,
                                narration="Shocking twist ye hai ki paas ke ek supernova blast ne shayad in pillars ko pehle hi destroy kar diya hai—par uski light abhi Earth tak aa rahi hai!",
                                visual_keywords=["crab nebula supernova explosion", "supernova shockwave space", "galaxy starlight cosmos"],
                                visual_type="stat_card",
                                mood="tense",
                                emphasis_words=["destroy", "light"],
                                est_duration_sec=8.5,
                            ),
                            SceneItem(
                                id=5,
                                narration="Matlab hum jo dekh rahe hain wo 6500 saal purana past hai. Space ke aise mind-blowing secrets ke liye follow karo!",
                                visual_keywords=["deep space spiral galaxy", "milky way nebula horizon", "james webb deep field"],
                                visual_type="video",
                                mood="exciting",
                                emphasis_words=["6500 saal", "follow karo"],
                                est_duration_sec=7.5,
                            ),
                        ],
                        description="Pillars of Creation (Eagle Nebula) ke andar kya chhupa hai? James Webb Telescope ne dikhaya space ka sabse bada secret.\n\n#Shorts #Space #Nebula #PillarsOfCreation #JamesWebb #Galaxy",
                        tags=["space", "nebula", "pillars of creation", "james webb", "galaxy", "nasa", "shorts", "astronomy"],
                        thumbnail_text="PILLARS OF CREATION",
                    )

                if "andromeda" in lower_t or "milky way" in lower_t or "takra" in lower_t:
                    return ScriptV2(
                        title="Andromeda Galaxy Jab Milky Way Se Takrayegi To Kya Hoga",
                        hook="Andromeda Galaxy 4 lakh kilometer per hour ki speed se hamari Milky Way ki taraf aa rahi hai!",
                        scenes=[
                            SceneItem(
                                id=1,
                                narration="Andromeda Galaxy 4 lakh kilometer per hour ki speed se hamari Milky Way ki taraf aa rahi hai!",
                                visual_keywords=["andromeda galaxy nasa", "milky way andromeda collision", "spiral galaxy deep space"],
                                visual_type="video",
                                mood="tense",
                                emphasis_words=["Andromeda", "4 lakh"],
                                est_duration_sec=7.2,
                            ),
                            SceneItem(
                                id=2,
                                narration="4.5 billion saal baad ye dono giant galaxies takrayengi, aur raat ka aasmaan glowing nebulae aur 1 trillion stars se bhar jayega.",
                                visual_keywords=["galaxy merger simulation space", "whirlpool galaxy", "carina nebula stars"],
                                visual_type="image",
                                mood="mysterious",
                                emphasis_words=["4.5 billion", "1 trillion stars"],
                                est_duration_sec=8.2,
                            ),
                            SceneItem(
                                id=3,
                                narration="Par ajeeb baat ye hai ki stars ke beech itna zyada space hai ki shayad ek bhi star aapas me seedhe nahi takrayega!",
                                visual_keywords=["deep space starfield galaxy", "sombrero galaxy hubble", "cosmic nebula clouds"],
                                visual_type="ai_image",
                                mood="exciting",
                                emphasis_words=["ek bhi star", "space"],
                                est_duration_sec=7.8,
                            ),
                            SceneItem(
                                id=4,
                                narration="Dono galaxies ke center ke supermassive black holes aapas me merge hokar ek mega galaxy banayenge—jise scientists Milkomeda kehte hain.",
                                visual_keywords=["supermassive black hole merger", "bright galactic core", "quasar relativistic jet"],
                                visual_type="stat_card",
                                mood="mysterious",
                                emphasis_words=["black holes", "Milkomeda"],
                                est_duration_sec=8.2,
                            ),
                            SceneItem(
                                id=5,
                                narration="Hamara Solar System shayad nayi galaxy ke outer edge par shift ho jayega. Kaisa dikhega wo aasmaan? Comment me batao!",
                                visual_keywords=["milky way night sky cosmos", "orion nebula glowing", "deep space stars"],
                                visual_type="video",
                                mood="exciting",
                                emphasis_words=["Milkomeda", "comment"],
                                est_duration_sec=7.5,
                            ),
                        ],
                        description="Jab Andromeda Galaxy aur Milky Way aapas me takrayengi to kya hoga? Janiye Milkomeda galaxy ka sach.\n\n#Shorts #Space #Galaxy #Andromeda #MilkyWay #Nebula #Universe",
                        tags=["andromeda", "milky way", "galaxy", "space", "nebula", "black hole", "shorts", "astronomy"],
                        thumbnail_text="2 GALAXIES COLLISION",
                    )

                if "carina" in lower_t or "webb" in lower_t:
                    return ScriptV2(
                        title="Carina Nebula Ki James Webb Photo Ne Scientists Ko Kyun Hila Diya",
                        hook="James Webb Telescope ki is ek photo ne poore astronomy world ko shock kar diya—ye hain Carina Nebula ke Cosmic Cliffs!",
                        scenes=[
                            SceneItem(
                                id=1,
                                narration="James Webb Telescope ki is ek photo ne poore astronomy world ko shock kar diya—ye hain Carina Nebula ke Cosmic Cliffs!",
                                visual_keywords=["carina nebula james webb", "cosmic cliffs carina nebula", "deep space nebula"],
                                visual_type="image",
                                mood="tense",
                                emphasis_words=["James Webb", "Cosmic Cliffs"],
                                est_duration_sec=7.5,
                            ),
                            SceneItem(
                                id=2,
                                narration="Ye glowing orange pahad 7 light-years oonche hain—yani ek kone se doosre kone tak light ko jaane me 7 saal lagte hain.",
                                visual_keywords=["carina nebula hubble", "giant nebula gas wall", "cosmic dust stars"],
                                visual_type="stat_card",
                                mood="mysterious",
                                emphasis_words=["7 light-years", "glowing"],
                                est_duration_sec=8.0,
                            ),
                            SceneItem(
                                id=3,
                                narration="Hubble telescope sirf bahar ki dhool dekh paata tha, par James Webb ki infrared vision ne is dust ke andar chhupe naye stars dikha diye.",
                                visual_keywords=["james webb telescope space", "infrared nebula protostars", "orion nebula glowing"],
                                visual_type="video",
                                mood="exciting",
                                emphasis_words=["infrared vision", "naye stars"],
                                est_duration_sec=8.2,
                            ),
                            SceneItem(
                                id=4,
                                narration="Is ek photo ke background me saikdon door ki galaxies bhi dikh rahi hain jo karodon light-years door chamak rahi hain.",
                                visual_keywords=["james webb deep field galaxies", "spiral galaxy cosmos", "whirlpool galaxy"],
                                visual_type="ai_image",
                                mood="mysterious",
                                emphasis_words=["galaxies", "karodon"],
                                est_duration_sec=7.8,
                            ),
                            SceneItem(
                                id=5,
                                narration="Ye wahi cosmic nursery hai jahan hamare Sun jaise hazaron stars janm le rahe hain. Daily space wonders ke liye follow karo!",
                                visual_keywords=["pillars of creation nebula", "crab nebula supernova", "deep space cosmos"],
                                visual_type="video",
                                mood="exciting",
                                emphasis_words=["Sun", "follow karo"],
                                est_duration_sec=7.5,
                            ),
                        ],
                        description="Carina Nebula ki James Webb Space Telescope photo ke peeche ka science aur hidden galaxies.\n\n#Shorts #Space #CarinaNebula #JamesWebb #Nebula #Galaxy",
                        tags=["carina nebula", "james webb", "nebula", "galaxy", "space", "nasa", "shorts", "cosmos"],
                        thumbnail_text="COSMIC CLIFFS JWST",
                    )

                if "crab" in lower_t or "supernova" in lower_t:
                    return ScriptV2(
                        title="Crab Nebula: 1000 Saal Purane Supernova Ka Zinda Saboot",
                        hook="Saal 1054 me duniya bhar ke logon ne din ke ujaale me ek naya chamakta tara dekha tha—aur aaj wo Crab Nebula ban chuka hai!",
                        scenes=[
                            SceneItem(
                                id=1,
                                narration="Saal 1054 me duniya bhar ke logon ne din ke ujaale me ek naya chamakta tara dekha tha—aur aaj wo Crab Nebula ban chuka hai!",
                                visual_keywords=["crab nebula hubble", "crab nebula chandra", "supernova remnant space"],
                                visual_type="image",
                                mood="tense",
                                emphasis_words=["1054", "Crab Nebula"],
                                est_duration_sec=7.8,
                            ),
                            SceneItem(
                                id=2,
                                narration="Wo tara nahi tha, balki ek massive star ka supernova explosion tha jo 23 din tak din me bhi dikhai deta raha.",
                                visual_keywords=["supernova explosion space", "glowing cosmic shockwave", "deep space star burst"],
                                visual_type="video",
                                mood="mysterious",
                                emphasis_words=["supernova", "23 din"],
                                est_duration_sec=7.6,
                            ),
                            SceneItem(
                                id=3,
                                narration="Is nebula ke bilkul beech me ek Neutron Star hai jo sirf 20 kilometer chauda hai, par har second 30 baar ghoomta hai!",
                                visual_keywords=["crab pulsar neutron star", "pulsar magnetic field space", "chandra x-ray nebula"],
                                visual_type="stat_card",
                                mood="tense",
                                emphasis_words=["Neutron Star", "30 baar"],
                                est_duration_sec=8.0,
                            ),
                            SceneItem(
                                id=4,
                                narration="Is blast ne gold, iron aur oxygen jaise elements space me bikhare—jinse baad me planets aur hamari body ke atoms bane.",
                                visual_keywords=["cosmic nebula dust elements", "ring nebula hubble", "spiral galaxy starlight"],
                                visual_type="ai_image",
                                mood="exciting",
                                emphasis_words=["gold", "atoms"],
                                est_duration_sec=8.0,
                            ),
                            SceneItem(
                                id=5,
                                narration="Aaj bhi Crab Nebula har second 1500 kilometer ki speed se fail raha hai. Space facts ke liye subscribe karo!",
                                visual_keywords=["carina nebula deep space", "milky way nebula stars", "andromeda galaxy"],
                                visual_type="video",
                                mood="exciting",
                                emphasis_words=["1500 kilometer", "subscribe"],
                                est_duration_sec=7.2,
                            ),
                        ],
                        description="1054 AD ke supernova explosion se bana Crab Nebula aur uske andar ghoomta Pulsar.\n\n#Shorts #Space #CrabNebula #Supernova #Nebula #Galaxy #Astronomy",
                        tags=["crab nebula", "supernova", "pulsar", "nebula", "galaxy", "space", "shorts", "nasa"],
                        thumbnail_text="1000 SAAL PURANA BLAST",
                    )

                if "black hole" in lower_t or "event horizon" in lower_t or "rogue" in lower_t:
                    return ScriptV2(
                        title="Black Hole Ke Event Horizon Ke Andar Kya Hota Hai",
                        hook="Agar aap ek Black Hole ke Event Horizon ke andar gir jao, to bahar khade logon ke liye aap hamesha ke liye freeze ho jaoge!",
                        scenes=[
                            SceneItem(
                                id=1,
                                narration="Agar aap ek Black Hole ke Event Horizon ke andar gir jao, to bahar khade logon ke liye aap hamesha ke liye freeze ho jaoge!",
                                visual_keywords=["black hole event horizon space", "black hole accretion disk", "gravitational lensing galaxy"],
                                visual_type="ai_image",
                                mood="tense",
                                emphasis_words=["Event Horizon", "freeze"],
                                est_duration_sec=7.6,
                            ),
                            SceneItem(
                                id=2,
                                narration="Black Hole ki gravity itni extreme hoti hai ki light bhi bahar nahi nikal sakti, aur time bilkul slow ho jata hai.",
                                visual_keywords=["einstein gravitational lensing", "deep space black hole", "spacetime curvature 3d"],
                                visual_type="video",
                                mood="mysterious",
                                emphasis_words=["light", "time slow"],
                                est_duration_sec=7.8,
                            ),
                            SceneItem(
                                id=3,
                                narration="Hamari Milky Way galaxy ke center me bhi Sagittarius A* naam ka supermassive black hole hai jo 40 lakh Suns ke barabar bhari hai.",
                                visual_keywords=["milky way galactic center", "sagittarius a star black hole", "andromeda galaxy core"],
                                visual_type="stat_card",
                                mood="mysterious",
                                emphasis_words=["Sagittarius A*", "40 lakh"],
                                est_duration_sec=8.2,
                            ),
                            SceneItem(
                                id=4,
                                narration="Andar jaate waqt tidal gravity aapki body ko ek lambe atomic thread me kheench degi—jise scientists Spaghettification kehte hain.",
                                visual_keywords=["cosmic plasma jet black hole", "nebula cosmic vortex", "deep space stars"],
                                visual_type="image",
                                mood="tense",
                                emphasis_words=["Spaghettification", "gravity"],
                                est_duration_sec=8.0,
                            ),
                            SceneItem(
                                id=5,
                                narration="Par singularity par physics ke saare rules toot jaate hain. Aap kya maante ho—wahan time rukta hai ya naya universe shuru hota hai?",
                                visual_keywords=["carina nebula deep space", "whirlpool galaxy cosmos", "black hole glowing ring"],
                                visual_type="video",
                                mood="exciting",
                                emphasis_words=["singularity", "universe"],
                                est_duration_sec=7.6,
                            ),
                        ],
                        description="Black Hole ke Event Horizon ke andar time aur gravity kaise kaam karti hai? Janiye Sagittarius A* aur Spaghettification.\n\n#Shorts #Space #BlackHole #Galaxy #Nebula #Universe #Physics",
                        tags=["black hole", "event horizon", "galaxy", "nebula", "space", "nasa", "shorts", "universe"],
                        thumbnail_text="BLACK HOLE KA SACH",
                    )

            if any(w in lower_t for w in ["water", "paani", "hydration"]) and not any(w in lower_t for w in ["coffee", "caffeine", "jeera"]):
                return ScriptV2(
                    title="Subah Uthte Hi Paani Peene Ke 3 Fayde",
                    hook="Subah uthte hi sabse pehle phone chhodkar ek glass paani piyo boss, kyunki aapki body pichhle 8 ghante se dehydrated hai!",
                    scenes=[
                        SceneItem(
                            id=1,
                            narration="Subah uthte hi sabse pehle phone chhodkar ek glass paani piyo boss, kyunki aapki body pichhle 8 ghante se completely dehydrated hai!",
                            visual_keywords=["fitness coach athletic presenter", "glass pure fresh water morning", "tired eyes morning phone"],
                            visual_type="character_presenter",
                            mood="tense",
                            emphasis_words=["ek glass paani", "boss", "dehydrated"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=2,
                            narration="Raat bhar me hamari body lagbhag aadha litre paani lose kar deti hai, jisse blood thick hota hai aur brain sluggish feel karta hai.",
                            visual_keywords=["human cellular dehydration 3d", "blood circulation diagram", "brain fog tiredness"],
                            visual_type="stat_card",
                            mood="mysterious",
                            emphasis_words=["aadha litre", "blood thick", "sluggish"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=3,
                            narration="Jaise hi aap paani peete ho, aapka resting metabolism turant 24 percent boost ho jata hai aur digestion fire active ho jati hai.",
                            visual_keywords=["stomach digestive fire metabolism", "cellular energy mitochondria glow", "speedometer gauge needle 24 percent"],
                            visual_type="image",
                            mood="exciting",
                            emphasis_words=["metabolism", "24 percent boost", "active"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=4,
                            narration="Aur agar aap isme ek chutki sendha namak mila lo, to electrolytes cellular hydration ko 10 guna fast absorb karvate hain.",
                            visual_keywords=["himalayan pink rock salt crystals", "glass pure mineral water lemon", "healthy hydration minerals"],
                            visual_type="text_card",
                            mood="exciting",
                            emphasis_words=["sendha namak", "10 guna fast"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=5,
                            narration="Sirf 7 din ye routine follow karke dekho: aapki energy double hogi, skin glow karegi aur afternoon fatigue hamesha ke liye khatam!",
                            visual_keywords=["fitness coach smiling high energy", "healthy glowing skin face", "vibrant active runner morning"],
                            visual_type="character_presenter",
                            mood="exciting",
                            emphasis_words=["energy double", "skin glow", "fatigue khatam"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=6,
                            narration="To kal subah sabse pehle kya karoge? Comment me batao aur verified daily health secrets ke liye subscribe karo!",
                            visual_keywords=["fitness trainer camera thumbs up", "athletic motivation gym", "subscribe button bell animation"],
                            visual_type="video",
                            mood="exciting",
                            emphasis_words=["comment", "subscribe karo"],
                            est_duration_sec=7.0,
                        ),
                    ],
                    description="Subah uthte hi khali pet paani peene ke 3 scientific fayde. Kyun subah ka paani aapki energy double karta hai?\n\n#Shorts #hinglish #fitness #health #water #hydration #diet",
                    tags=["hinglish", "fitness", "health", "water", "paani", "hydration", "shorts", "subah ka paani", "metabolism"],
                    thumbnail_text="SUBAH PAANI KA SECRET",
                )

            if any(w in lower_t for w in ["coffee", "caffeine"]):
                return ScriptV2(
                    title="Subah Khali Pet Coffee Peena Band Karo",
                    hook="Subah uthte hi khali pet coffee peena band karo boss! Aap anjaane me apna metabolism crash kar rahe ho.",
                    scenes=[
                        SceneItem(
                            id=1,
                            narration="Subah uthte hi khali pet coffee peena band karo boss! Aap anjaane me apna metabolism aur energy crash kar rahe ho.",
                            visual_keywords=["fitness coach athletic presenter", "espresso pouring dark cup", "tired person clock alarm"],
                            visual_type="character_presenter",
                            mood="tense",
                            emphasis_words=["coffee band", "boss", "energy crash"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=2,
                            narration="Subah jagte hi body natural cortisol hormone banati hai jo hume energetic feel karwata hai, par coffee is natural switch ko hijack kar leti hai.",
                            visual_keywords=["cortisol hormone graph surge", "human body hormone endocrine system", "caffeine molecule bond"],
                            visual_type="stat_card",
                            mood="mysterious",
                            emphasis_words=["cortisol hormone", "natural switch", "hijack"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=3,
                            narration="Natija? Dopahar do baje tak bhayanak brain fog aur fatigue hota hai, aur body adrenal stress me chali jati hai.",
                            visual_keywords=["exhausted office worker desk asleep", "adrenal gland stress hormone", "battery drain low red icon"],
                            visual_type="image",
                            mood="tense",
                            emphasis_words=["brain fog", "fatigue", "adrenal stress"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=4,
                            narration="Iska golden rule simple hai: jagane ke kam se kam 90 minute baad apni coffee enjoy karo, jab cortisol naturally drop ho.",
                            visual_keywords=["clock timer 90 minutes", "healthy lifestyle morning coffee terrace", "sunlight morning fresh air"],
                            visual_type="text_card",
                            mood="exciting",
                            emphasis_words=["90 minute baad", "golden rule"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=5,
                            narration="Pehle ek glass paani piyo aur light sunlight lo, fir dekho pure din uninterrupted clean focus ka kamaal.",
                            visual_keywords=["fitness coach smiling energetic", "healthy morning hydration sunlight", "athletic trainer gym advice"],
                            visual_type="character_presenter",
                            mood="exciting",
                            emphasis_words=["clean focus", "kamaal"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=6,
                            narration="Kya aap bhi subah pehle coffee peete ho? Honest answer comment me do aur real health hacks ke liye follow karo!",
                            visual_keywords=["trainer thumbs up gym background", "fitness motivation indian creator", "follow bell icon click"],
                            visual_type="video",
                            mood="exciting",
                            emphasis_words=["comment", "follow karo"],
                            est_duration_sec=7.0,
                        ),
                    ],
                    description="Subah khali pet coffee peena kyun band karna chahiye? 90 minute ka scientific rule jaanein.\n\n#Shorts #hinglish #fitness #coffee #caffeine #health",
                    tags=["hinglish", "coffee", "caffeine", "fitness", "health", "shorts", "cortisol", "energy crash"],
                    thumbnail_text="COFFEE PEENA BAND",
                )

            if any(w in lower_t for w in ["sugar", "chini", "sweet", "meetha"]):
                return ScriptV2(
                    title="14 Din Tak Sugar Band Karne Se Kya Hoga",
                    hook="Agar aap sirf 14 din ke liye refined sugar completely band kar do, to aapki body me kya chamatkar hoga?",
                    scenes=[
                        SceneItem(
                            id=1,
                            narration="Agar aap sirf 14 din ke liye refined sugar completely band kar do, to aapki body me kya zabardast transformation hoga?",
                            visual_keywords=["fitness coach athletic presenter", "sugar cubes falling dark table", "unhealthy sweets vs fresh fruit"],
                            visual_type="character_presenter",
                            mood="tense",
                            emphasis_words=["14 din", "refined sugar", "transformation"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=2,
                            narration="Pehle 72 ghante me liver stored glycogen release karega aur aapka 2 se 3 kilo water bloat turant drain ho jayega.",
                            visual_keywords=["liver glycogen flush medical 3d", "bathroom scale pounds dropping", "water weight loss graph"],
                            visual_type="stat_card",
                            mood="mysterious",
                            emphasis_words=["glycogen", "water bloat", "drain"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=3,
                            narration="7th day tak brain ke dopamine receptors reset ho jayenge, baar-baar sweet cravings aur fake hunger hamesha ke liye band ho jayegi.",
                            visual_keywords=["dopamine receptor neural synapses glowing", "clear minded focused person", "healthy clean eating bowl"],
                            visual_type="image",
                            mood="exciting",
                            emphasis_words=["dopamine reset", "cravings band"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=4,
                            narration="14th day tak insulin sensitivity normal level par aayegi, facial skin glow karegi aur body deep fat-burning mode me switch ho jayegi.",
                            visual_keywords=["cellular insulin receptors working", "clear glowing facial skin woman", "fat burning metabolic furnace"],
                            visual_type="text_card",
                            mood="exciting",
                            emphasis_words=["insulin normal", "skin glow", "fat-burning"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=5,
                            narration="Aapki all-day energy rocket ki tarah steady rahegi aur afternoon sugar crashes bilkul zero ho jayenge.",
                            visual_keywords=["fitness coach energetic smiling", "stamina running trail morning", "athletic trainer gym"],
                            visual_type="character_presenter",
                            mood="exciting",
                            emphasis_words=["steady energy", "zero crash"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=6,
                            narration="Kya aap ye 14 din ka no-sugar challenge le sakte ho? Comment me 'YES' likho aur daily fitness secrets ke liye follow karo!",
                            visual_keywords=["trainer thumbs up gym camera", "healthy lifestyle motivation", "follow subscribe notification"],
                            visual_type="video",
                            mood="exciting",
                            emphasis_words=["comment YES", "follow karo"],
                            est_duration_sec=7.0,
                        ),
                    ],
                    description="14 din tak sugar chhodne se sharir me kya badlav aate hain? Janiye no-sugar challenge ka science.\n\n#Shorts #hinglish #sugar #fitness #health #diet #fatloss",
                    tags=["hinglish", "sugar", "no sugar", "fitness", "health", "fat loss", "shorts", "skin glow", "cravings"],
                    thumbnail_text="14 DIN SUGAR BAND",
                )

            if any(w in lower_t for w in ["sleep", "neend", "insomnia", "so nahi"]):
                return ScriptV2(
                    title="Raat Ko 2 Minute Me Gehri Neend Ka Hack",
                    hook="Raat ko ghanto tak phone scroll karte rehte ho aur neend nahi aati? Suno ye 2-minute formula!",
                    scenes=[
                        SceneItem(
                            id=1,
                            narration="Raat ko ghanto tak bed par phone scroll karte rehte ho aur neend nahi aati? Suno ye clinically proven formula!",
                            visual_keywords=["person in bed blue light smartphone", "insomnia sleepless dark bedroom", "fitness coach presenter"],
                            visual_type="character_presenter",
                            mood="tense",
                            emphasis_words=["phone scroll", "neend nahi aati", "formula"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=2,
                            narration="Screen ki blue light melatonin sleep hormone ko suppress kar deti hai, jisse dimag continuously hyper-alert rehta hai.",
                            visual_keywords=["smartphone blue light melatonin wave", "brain neural hyperactivity scan", "clock 2 am dark room"],
                            visual_type="stat_card",
                            mood="mysterious",
                            emphasis_words=["blue light", "melatonin", "hyper-alert"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=3,
                            narration="Bed par aakar military 4-7-8 breathing method karo: 4 second inhale karo, 7 second hold karo, aur 8 second me slowly exhale karo.",
                            visual_keywords=["lungs breathing technique animation", "deep peaceful meditation exhale", "heart rate slowing monitor"],
                            visual_type="image",
                            mood="calm",
                            emphasis_words=["4-7-8 method", "slowly exhale"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=4,
                            narration="Ye rhythm heart rate drop karta hai aur nervous system ko turant deep rest mode me bhejta hai.",
                            visual_keywords=["calm nervous system pulse wave", "relaxing cozy bedroom warm light", "sleeping soundly peaceful face"],
                            visual_type="text_card",
                            mood="calm",
                            emphasis_words=["heart rate drop", "deep rest mode"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=5,
                            narration="Saath me room ka temperature cool rakho aur phone ko dusre kamre me rakh do, 2 minute me deep restorative neend aayegi.",
                            visual_keywords=["peaceful dark bedroom cozy blanket", "fitness coach smiling warm", "restful deep sleep night"],
                            visual_type="character_presenter",
                            mood="exciting",
                            emphasis_words=["cool temperature", "deep neend"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=6,
                            narration="Aaj raat hi ye method try karo aur kal subah wake-up freshness feel karo. Daily health hacks ke liye subscribe karo!",
                            visual_keywords=["coach thumbs up athletic", "morning fresh energetic wake up", "subscribe bell icon notification"],
                            visual_type="video",
                            mood="exciting",
                            emphasis_words=["try karo", "subscribe karo"],
                            est_duration_sec=7.0,
                        ),
                    ],
                    description="Raat ko 2 minute me gehri neend paane ka proven formula. Insomnia aur sleep problems ka permanent solution.\n\n#Shorts #hinglish #sleep #neend #health #insomnia #recovery",
                    tags=["hinglish", "sleep", "neend", "insomnia", "health", "fitness", "shorts", "military method", "recovery"],
                    thumbnail_text="2 MINUTE ME NEEND",
                )

            if any(w in lower_t for w in ["egg", "ande", "protein", "cholesterol"]):
                return ScriptV2(
                    title="Daily Eggs Khane Se Kya Cholesterol Badhta Hai",
                    hook="Kisine bola hai ki daily 3-4 eggs khane se heart attack ka risk badhta hai? Boss, ye sabse bada myth hai!",
                    scenes=[
                        SceneItem(
                            id=1,
                            narration="Kisine bola hai ki daily 3-4 eggs khane se heart attack ka risk badhta hai? Boss, ye sabse bada fitness myth hai!",
                            visual_keywords=["fitness coach athletic presenter", "fresh organic eggs cracked skillet", "healthy muscular physique gym"],
                            visual_type="character_presenter",
                            mood="tense",
                            emphasis_words=["heart attack risk", "boss", "fitness myth"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=2,
                            narration="Top cardiologists prove kar chuke hain ki dietary cholesterol aapke blood cholesterol ko direct harm nahi karta.",
                            visual_keywords=["cardiologist doctor heart stethoscope", "artery clean blood flow medical 3d", "clinical research laboratory"],
                            visual_type="stat_card",
                            mood="mysterious",
                            emphasis_words=["cardiologists", "dietary cholesterol", "harm nahi karta"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=3,
                            narration="Egg yolk me choline, vitamin D aur bioavailable protein hota hai jo testosterone aur brain focus ko skyrocket karta hai.",
                            visual_keywords=["golden egg yolk nutrient vitamins", "brain cognitive focus neurons", "muscle protein synthesis cellular"],
                            visual_type="image",
                            mood="exciting",
                            emphasis_words=["choline", "vitamin D", "testosterone"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=4,
                            narration="Eggs khane se actually good HDL cholesterol badhta hai jo dil ko protect karta hai aur muscle repair double karta hai.",
                            visual_keywords=["good HDL cholesterol vascular graph", "strong heart cardio pumping", "athletic biceps workout gym"],
                            visual_type="text_card",
                            mood="exciting",
                            emphasis_words=["good HDL", "dil protect", "muscle repair"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=5,
                            narration="Real culprit refined seed oils aur refined carbs hain, whole eggs to nature ka ultimate superfood hain.",
                            visual_keywords=["fitness coach holding healthy plate", "fresh nutritious breakfast eggs avocado", "healthy lifestyle athlete"],
                            visual_type="character_presenter",
                            mood="exciting",
                            emphasis_words=["seed oils culprit", "ultimate superfood"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=6,
                            narration="Aap daily kitne ande khate ho? Comment karke batao aur verified nutritional truths ke liye follow karo!",
                            visual_keywords=["athletic coach camera smile gym", "fitness motivation high five", "subscribe bell alert"],
                            visual_type="video",
                            mood="exciting",
                            emphasis_words=["comment", "follow karo"],
                            est_duration_sec=7.0,
                        ),
                    ],
                    description="Daily eggs khane se kya cholesterol badhta hai? जानिए eggs aur heart health ka complete medical truth.\n\n#Shorts #hinglish #eggs #protein #cholesterol #fitness #diet #health",
                    tags=["hinglish", "eggs", "protein", "cholesterol", "fitness", "diet", "shorts", "bodybuilding", "heart health"],
                    thumbnail_text="DAILY EGGS KA SACH",
                )

            if any(w in lower_t for w in ["desi food", "desi foods", "desi drink", "mom ki tarah"]):
                return ScriptV2(
                    title="3 Desi Foods Jo Pet Ki Charbi Pighlate Hain",
                    hook="Agar aapko lagta hai ki belly fat sirf costly supplements se kam hota hai boss, to ye 3 desi superfoods dekh lo!",
                    scenes=[
                        SceneItem(
                            id=1,
                            narration="Agar aapko lagta hai ki belly fat sirf costly supplements se kam hota hai boss, to ye 3 desi superfoods dekh lo!",
                            visual_keywords=["fitness coach athletic presenter", "indian kitchen herbs spices", "pure glass herbal water"],
                            visual_type="character_presenter",
                            mood="tense",
                            emphasis_words=["belly fat", "3 desi superfoods", "boss"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=2,
                            narration="Number one hai Jeera Paani: Raat ko ek chammach jeera bhigo kar subah ubaal kar piyo. Ye digestive enzymes ko trigger karke metabolism 20 percent fast karta hai.",
                            visual_keywords=["cumin seeds jeera water glass", "boiling herbal water saucepan", "metabolism fire digestion"],
                            visual_type="stat_card",
                            mood="mysterious",
                            emphasis_words=["jeera paani", "metabolism 20 percent"],
                            est_duration_sec=8.5,
                        ),
                        SceneItem(
                            id=3,
                            narration="Number two hai Dalchini yaani Cinnamon: Isme cinnamaldehyde hota hai jo insulin spike ko control karke body me fat storage ko block karta hai.",
                            visual_keywords=["cinnamon sticks dalchini spice", "healthy insulin curve graph", "clean nutrition plate"],
                            visual_type="image",
                            mood="exciting",
                            emphasis_words=["dalchini", "fat storage block"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=4,
                            narration="Number three hai Adrak aur Nimbu ka Ras: Ginger thermogenic effect create karta hai jo internal body heat badhakar resting calories burn karta hai.",
                            visual_keywords=["fresh ginger lemon water splash", "lemon slice glass morning", "thermogenic fat burning"],
                            visual_type="text_card",
                            mood="exciting",
                            emphasis_words=["adrak nimbu", "thermogenic effect"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=5,
                            narration="In 3 desi drinks ko daily alternate karke piyo, sirf do week me aapka waist size visibly shrink hoga aur bloat gayab!",
                            visual_keywords=["fitness coach smiling lean physique", "athletic waist tape measure", "vibrant healthy active runner"],
                            visual_type="character_presenter",
                            mood="exciting",
                            emphasis_words=["waist shrink", "bloat gayab"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=6,
                            narration="Aap inme se konsa try karne wale ho? Niche comment me batao aur daily desi fitness secrets ke liye follow karo!",
                            visual_keywords=["coach thumbs up camera gym", "fitness motivation high energy", "follow subscribe notification"],
                            visual_type="video",
                            mood="exciting",
                            emphasis_words=["comment", "follow karo"],
                            est_duration_sec=7.0,
                        ),
                    ],
                    description="Pet ki ziddi charbi pighlane ke 3 desi superfoods: Jeera paani, Dalchini aur Adrak Nimbu ka scientific formula.\n\n👇 COMMENT: Aap subah sabse pehle kya peete ho?\n\n#Shorts #hinglish #bellyfat #fatloss #desifood #fitness #diet #weightloss",
                    tags=["hinglish", "belly fat", "fat loss", "weight loss", "desi foods", "jeera water", "fitness", "shorts", "diet"],
                    thumbnail_text="3 DESI FOODS CHARBI GAYAB",
                )

            if any(w in lower_t for w in ["fat loss", "weight loss", "belly fat", "charbi", "vajan"]) and not any(
                g in lower_t for g in ["weight gain", "vajan badh", "badhta", "bulk", "mass gainer", "patle", "hardgainer"]
            ):
                return ScriptV2(
                    title="Pet Ki Ziddi Charbi Pighlane Ka Secret Rule",
                    hook="Hazaaro crunches lagane ke baad bhi belly fat kam nahi ho raha? Kyunki spot reduction ek massive lie hai boss!",
                    scenes=[
                        SceneItem(
                            id=1,
                            narration="Hazaaro crunches lagane ke baad bhi belly fat kam nahi ho raha? Kyunki spot reduction ek massive lie hai boss!",
                            visual_keywords=["fitness coach athletic presenter", "person measuring waist tape", "gym workout abdominal crunches"],
                            visual_type="character_presenter",
                            mood="tense",
                            emphasis_words=["belly fat", "spot reduction", "massive lie"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=2,
                            narration="Aap kisi ek specific body part se fat direct melt nahi kar sakte, fat hamesha overall caloric deficit se burn hota hai.",
                            visual_keywords=["fat cell lipolysis breakdown 3d", "caloric deficit scale balance", "human anatomy fat distribution"],
                            visual_type="stat_card",
                            mood="mysterious",
                            emphasis_words=["caloric deficit", "overall burn"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=3,
                            narration="Subah empty stomach 30 minute brisk walking karo aur daily diet me protein intake 1.5 gram per kg bodyweight rakho.",
                            visual_keywords=["morning brisk walking outdoor sunrise", "high protein clean chicken fish paneer", "step tracker pedometer 10000"],
                            visual_type="image",
                            mood="exciting",
                            emphasis_words=["brisk walking", "protein 1.5g"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=4,
                            narration="Evening 7 baje ke baad heavy carbs avoid karo taaki night me insulin low rahe aur growth hormone continuous fat burn kare.",
                            visual_keywords=["clock 7 pm light dinner salad", "insulin curve dropping graph", "sleep fat burning metabolism"],
                            visual_type="text_card",
                            mood="exciting",
                            emphasis_words=["heavy carbs avoid", "growth hormone"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=5,
                            narration="Sirf 3 se 4 week ye discipline maintain karo, aapka waist size noticeably shrink hoga aur abs visible hona start ho jayenge.",
                            visual_keywords=["fitness coach smiling lean physique", "athletic abs transformation mirror", "healthy gym trainer"],
                            visual_type="character_presenter",
                            mood="exciting",
                            emphasis_words=["waist shrink", "abs visible"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=6,
                            narration="Aapka target kitna weight loss karna hai? Niche comment me batao aur daily fitness hacks ke liye follow karo!",
                            visual_keywords=["coach thumbs up camera gym", "fitness motivation high energy", "follow subscribe notification"],
                            visual_type="video",
                            mood="exciting",
                            emphasis_words=["comment", "follow karo"],
                            est_duration_sec=7.0,
                        ),
                    ],
                    description="Pet ki ziddi charbi kaise pighlayein? Caloric deficit aur 7 PM rule ka scientific explanation.\n\n#Shorts #hinglish #bellyfat #fatloss #weightloss #fitness #diet #abs",
                    tags=["hinglish", "belly fat", "fat loss", "weight loss", "charbi", "fitness", "shorts", "abs workout", "diet"],
                    thumbnail_text="BELLY FAT GAYAB",
                )

            if any(w in lower_t for w in ["liver", "detox", "cleanse"]):
                return ScriptV2(
                    title="Liver Ko Naturally Detox Karne Wale 3 Foods",
                    hook="Aapka liver body ka master filter hai boss, lekin 90 percent log anjaane me fatty liver develop kar rahe hain!",
                    scenes=[
                        SceneItem(
                            id=1,
                            narration="Aapka liver body ka master filter hai boss, lekin 90 percent log anjaane me fatty liver develop kar rahe hain!",
                            visual_keywords=["fitness coach athletic presenter", "human liver internal anatomy 3d", "healthy liver cell glow"],
                            visual_type="character_presenter",
                            mood="tense",
                            emphasis_words=["master filter", "boss", "fatty liver"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=2,
                            narration="Processed refined seed oils aur refined fructose liver me visceral fat deposit karte hain, jisse whole-body metabolism crash hota hai.",
                            visual_keywords=["liver visceral fat accumulation medical", "fatty liver scan clinical", "toxic processed seed oils"],
                            visual_type="stat_card",
                            mood="mysterious",
                            emphasis_words=["visceral fat", "metabolism crash"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=3,
                            narration="Medical research ke mutabiq, Haldi ka Curcumin aur Beetroot ka Betaine liver enzymes ko naturally flush karke glutathione 40 percent boost karte hain.",
                            visual_keywords=["fresh turmeric root beetroot slices", "glutathione antioxidant cellular glow", "clean blood circulation 3d"],
                            visual_type="image",
                            mood="exciting",
                            emphasis_words=["curcumin", "glutathione 40 percent"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=4,
                            narration="Daily subah ek glass warm water me aadha nimbu aur raw garlic add karo, aur evening 7 baje ke baad heavy carbs avoid karo.",
                            visual_keywords=["glass warm water lemon garlic", "pure herbal morning clean", "healthy raw ingredients"],
                            visual_type="text_card",
                            mood="exciting",
                            emphasis_words=["warm water lemon", "garlic"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=5,
                            narration="Sirf 3 week me abdominal bloating permanently khatam hogi, skin clear glow karegi aur daily energy double hogi.",
                            visual_keywords=["fitness coach smiling high energy", "healthy glowing skin clear face", "active vibrant runner morning"],
                            visual_type="character_presenter",
                            mood="exciting",
                            emphasis_words=["bloating khatam", "skin glow", "energy double"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=6,
                            narration="Kya aapka stomach subah bloated feel hota hai? Niche comment me batao aur verified daily health secrets ke liye follow karo!",
                            visual_keywords=["coach thumbs up camera gym", "fitness motivation healthy lifestyle", "follow subscribe alert"],
                            visual_type="character_presenter",
                            mood="exciting",
                            emphasis_words=["comment", "follow karo"],
                            est_duration_sec=7.0,
                        ),
                    ],
                    description="Liver ko naturally detox aur clean karne wale 3 powerful foods. Fatty liver aur sluggish metabolism ka permanent solution.\n\n#Shorts #hinglish #liverdetox #fatloss #health #fitness #cleanse",
                    tags=["hinglish", "liver detox", "fatty liver", "health", "fitness", "shorts", "cleanse", "metabolism", "diet"],
                    thumbnail_text="LIVER DETOX SECRET",
                )

            if any(w in lower_t for w in ["10,000", "steps", "kadam", "chalne", "brisk walk"]):
                return ScriptV2(
                    title="Daily 10,000 Steps Chalne Se Body Me Kya Hoga",
                    hook="Agar aap gym nahi jaate, to sirf daily 10,000 steps chal kar dekh lo - aapki body me ye chamatkar hoga!",
                    scenes=[
                        SceneItem(
                            id=1,
                            narration="Agar aap gym nahi jaate, to sirf daily 10,000 steps chal kar dekh lo - aapki body me ye chamatkar hoga!",
                            visual_keywords=["fitness coach athletic presenter", "athletic runner sneakers walking morning", "smartwatch pedometer 10000 steps"],
                            visual_type="character_presenter",
                            mood="tense",
                            emphasis_words=["10000 steps", "chamatkar", "gym nahi jaate"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=2,
                            narration="Continuous walking Non-Exercise Activity Thermogenesis (NEAT) ko activate karti hai, jo bina intense fatigue ke 450 extra calories burn karta hai.",
                            visual_keywords=["calorie burning metabolic furnace 3d", "brisk walking path sunrise", "muscular male athlete brisk walk"],
                            visual_type="stat_card",
                            mood="mysterious",
                            emphasis_words=["NEAT activate", "450 extra calories"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=3,
                            narration="Cardiologists ke mutabiq, har 2000 steps par heart disease risk 15 percent drop hota hai aur blood sugar naturally stabilize hota hai.",
                            visual_keywords=["strong healthy heart pumping 3d", "clean vascular arterial blood flow", "blood sugar glucose level normal"],
                            visual_type="image",
                            mood="exciting",
                            emphasis_words=["heart disease drop", "blood sugar stable"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=4,
                            narration="Iska simple hack hai: har meal ke baad sirf 10 minute brisk walk karo - insulin spike turant 30 percent kam ho jayega.",
                            visual_keywords=["walking outdoor park sunny morning", "healthy insulin curve graph drop", "fit lifestyle habits"],
                            visual_type="text_card",
                            mood="exciting",
                            emphasis_words=["10 minute walk", "insulin spike 30 percent"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=5,
                            narration="Sirf 14 din me visceral belly fat melt hone lagega, leg mobility restore hogi aur raat ko gehri neend aayegi.",
                            visual_keywords=["fitness coach smiling athletic", "lean waist tape measurement", "peaceful sleep night bed"],
                            visual_type="character_presenter",
                            mood="exciting",
                            emphasis_words=["belly fat melt", "gehri neend"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=6,
                            narration="Aap daily average kitne steps chalte ho? Niche comment me batao aur daily verified fitness hacks ke liye follow karo!",
                            visual_keywords=["coach camera thumbs up gym", "fitness motivation high energy", "follow subscribe notification"],
                            visual_type="character_presenter",
                            mood="exciting",
                            emphasis_words=["comment", "follow karo"],
                            est_duration_sec=7.0,
                        ),
                    ],
                    description="Daily 10,000 steps chalne se sharir me kya badlav aate hain? Janiye NEAT walking aur fat loss ka scientific formula.\n\n#Shorts #hinglish #steps #walking #fatloss #fitness #health #longevity",
                    tags=["hinglish", "10000 steps", "walking", "fat loss", "fitness", "health", "shorts", "longevity", "cardio"],
                    thumbnail_text="10000 STEPS KA SACH",
                )

            if any(w in lower_t for w in ["creatine"]):
                return ScriptV2(
                    title="Creatine Lene Ka Sahi Samay Aur Myth",
                    hook="Kya creatine lene se kidney kharab hoti hai ya baal jhadte hain? Boss, ye fitness world ka sabse bada jhooth hai!",
                    scenes=[
                        SceneItem(
                            id=1,
                            narration="Kya creatine lene se kidney kharab hoti hai ya baal jhadte hain? Boss, ye fitness world ka sabse bada jhooth hai!",
                            visual_keywords=["muscular male athletic fitness coach presenter", "creatine scoop powder gym bottle", "athletic gym workout weights"],
                            visual_type="character_presenter",
                            mood="tense",
                            emphasis_words=["creatine", "kidney kharab", "sabse bada jhooth"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=2,
                            narration="Creatine monohydrate duniya ka most researched sports supplement hai - 500 se zyada clinical trials prove kar chuke hain ki ye 100 percent safe hai.",
                            visual_keywords=["clinical research laboratory reports", "creatine molecule phosphocreatine 3d", "healthy kidney filtration scan"],
                            visual_type="stat_card",
                            mood="mysterious",
                            emphasis_words=["most researched", "100 percent safe"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=3,
                            narration="Ye muscle cells me Phosphocreatine store karta hai, jisse heavy sets me ATP energy turant regenerate hoti hai aur strength 15 percent badhti hai.",
                            visual_keywords=["muscular male athlete lifting heavy weights", "muscle cellular ATP energy burst glow", "intense gym workout bench press"],
                            visual_type="image",
                            mood="exciting",
                            emphasis_words=["ATP energy", "strength 15 percent"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=4,
                            narration="Sahi rule: daily 3 se 5 gram creatine monohydrate lo kisi bhi time, aur daily 3 se 4 litre paani strictly piyo.",
                            visual_keywords=["creatine scoop pure water shaker", "muscular athlete drinking water bottle", "daily gym nutrition"],
                            visual_type="text_card",
                            mood="exciting",
                            emphasis_words=["3 se 5 gram", "4 litre paani"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=5,
                            narration="Sirf 30 din me muscle fullness, recovery speed aur heavy gym lifts noticeably skyrocket ho jayenge.",
                            visual_keywords=["muscular male athlete flexing muscular biceps", "aesthetic muscular physique gym mirror", "fitness coach smiling confident"],
                            visual_type="character_presenter",
                            mood="exciting",
                            emphasis_words=["muscle fullness", "lifts skyrocket"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=6,
                            narration="Kya aap creatine lete ho ya lene wale ho? Niche comment me batao aur verified gym science ke liye follow karo!",
                            visual_keywords=["muscular male coach thumbs up camera", "gym motivation bodybuilding", "follow subscribe alert"],
                            visual_type="character_presenter",
                            mood="exciting",
                            emphasis_words=["comment", "follow karo"],
                            est_duration_sec=7.0,
                        ),
                    ],
                    description="Creatine monohydrate ka sach aur lene ka sahi tarika. Kidney damage aur hair fall myths ka complete scientific breakdown.\n\n#Shorts #hinglish #creatine #bodybuilding #muscle #fitness #gym #supplements",
                    tags=["hinglish", "creatine", "creatine monohydrate", "gym", "muscle", "bodybuilding", "fitness", "shorts", "strength"],
                    thumbnail_text="CREATINE KA SACH",
                )

            if any(w in lower_t for w in ["squat", "squats"]):
                return ScriptV2(
                    title="Gym Me Heavy Squats Se Testosterone Boost",
                    hook="Agar testosterone aur explosive power boost karni hai boss, to biceps curls chhodkar squats lagana shuru karo!",
                    scenes=[
                        SceneItem(
                            id=1,
                            narration="Agar testosterone aur explosive power boost karni hai boss, to biceps curls chhodkar squats lagana shuru karo!",
                            visual_keywords=["muscular male athletic fitness coach presenter", "muscular male athlete squat barbell", "gym power rack squat"],
                            visual_type="character_presenter",
                            mood="tense",
                            emphasis_words=["testosterone", "squats", "boss"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=2,
                            narration="Quadriceps aur glutes body ka sabse massive muscle group hain - jab aap heavy squat lagate ho, central nervous system par peak stimulus padta hai.",
                            visual_keywords=["muscular male athlete heavy barbell squat", "quadriceps glutes muscle anatomy 3d", "powerlifting gym workout"],
                            visual_type="stat_card",
                            mood="mysterious",
                            emphasis_words=["massive muscle group", "central nervous system"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=3,
                            narration="Clinical studies ke mutabiq, heavy compound squats natural growth hormone aur free testosterone production ko immediately surge karte hain.",
                            visual_keywords=["testosterone hormone endocrine surge graph", "muscular male athlete lifting heavy", "athletic gym intensity"],
                            visual_type="image",
                            mood="exciting",
                            emphasis_words=["growth hormone", "testosterone surge"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=4,
                            narration="Form ka golden rule: Chest proud rakho, core tight brace karo, knees toes ke aligned rakho aur parallel depth hit karo.",
                            visual_keywords=["squat form technique biomechanics diagram", "muscular athlete perfect squat posture", "gym trainer coaching form"],
                            visual_type="text_card",
                            mood="exciting",
                            emphasis_words=["core tight brace", "parallel depth"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=5,
                            narration="Week me sirf 2 sessions heavy squats lagao - pura posture transform hoga aur whole-body muscle building double fast hogi.",
                            visual_keywords=["muscular male athlete athletic build", "confident fitness coach presenter", "aesthetic muscular physique gym"],
                            visual_type="character_presenter",
                            mood="exciting",
                            emphasis_words=["posture transform", "muscle building double"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=6,
                            narration="Aapka personal squat record kitna hai? Niche comment me batao aur daily verified strength secrets ke liye follow karo!",
                            visual_keywords=["muscular male coach thumbs up camera", "gym motivation high energy", "follow subscribe alert"],
                            visual_type="character_presenter",
                            mood="exciting",
                            emphasis_words=["comment", "follow karo"],
                            est_duration_sec=7.0,
                        ),
                    ],
                    description="Heavy squats lagane se testosterone aur whole-body muscle growth kaise boost hoti hai? Sahi technique aur science jaanein.\n\n#Shorts #hinglish #squats #testosterone #gym #fitness #bodybuilding #strength",
                    tags=["hinglish", "squats", "heavy squats", "testosterone", "gym", "bodybuilding", "fitness", "shorts", "strength"],
                    thumbnail_text="SQUATS TESTOSTERONE",
                )

            if any(w in lower_t for w in ["dopamine", "phone chhodne", "phone scroll"]):
                return ScriptV2(
                    title="Dopamine Reset: 7 Din Phone Chhodne Ka Asar",
                    hook="Agar aap subah uthte hi sabse pehle phone scroll karte ho, to aap anjaane me apna poora din barbaad kar rahe ho boss!",
                    scenes=[
                        SceneItem(
                            id=1,
                            narration="Agar aap subah uthte hi sabse pehle phone scroll karte ho, to aap anjaane me apna poora din barbaad kar rahe ho boss!",
                            visual_keywords=["person in bed scrolling smartphone blue light", "tired eyes morning phone screen", "fitness coach athletic presenter"],
                            visual_type="character_presenter",
                            mood="tense",
                            emphasis_words=["phone scroll", "boss", "din barbaad"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=2,
                            narration="Bed par phone scroll karne se artificial dopamine spike milta hai, jiske turant baad baseline dopamine crash ho jata hai aur pure din brain fog rehta hai.",
                            visual_keywords=["dopamine receptor crash neural graph", "brain fog tired exhausted person", "smartphone screen addiction dark"],
                            visual_type="stat_card",
                            mood="mysterious",
                            emphasis_words=["dopamine crash", "brain fog"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=3,
                            narration="Neuroscientists ke mutabiq, subah ke pehle 60 minute no-screen rule follow karne se brain ke D2 receptors completely reset ho jaate hain.",
                            visual_keywords=["neuroscience brain synapses glowing sharp", "clear focused mind meditation person", "morning sunlight window fresh"],
                            visual_type="image",
                            mood="exciting",
                            emphasis_words=["60 minute no screen", "D2 receptors reset"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=4,
                            narration="Subah phone ki jagah 10 minute balcony me natural dhoop lo, deep breathing karo aur 1 glass fresh water piyo.",
                            visual_keywords=["person drinking water balcony sunrise", "deep breathing morning fresh air", "healthy morning routine"],
                            visual_type="text_card",
                            mood="exciting",
                            emphasis_words=["natural dhoop", "deep breathing"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=5,
                            narration="Sirf 7 din ye habit try karo: aapka mental focus 3 guna badhega, anxiety drop hogi aur productive energy skyrocket hogi.",
                            visual_keywords=["fitness coach smiling vibrant focus", "confident sharp minded person", "athletic active lifestyle"],
                            visual_type="character_presenter",
                            mood="exciting",
                            emphasis_words=["focus 3 guna", "anxiety drop"],
                            est_duration_sec=7.5,
                        ),
                        SceneItem(
                            id=6,
                            narration="Kya aap kal subah pehla 1 ghanta phone chhod sakte ho? Comment me batao aur mental wellness hacks ke liye follow karo!",
                            visual_keywords=["coach thumbs up camera gym", "motivation mental toughness", "follow subscribe notification"],
                            visual_type="character_presenter",
                            mood="exciting",
                            emphasis_words=["comment", "follow karo"],
                            est_duration_sec=7.0,
                        ),
                    ],
                    description="Dopamine reset: Subah phone scrolling chhodne se dimaag aur energy par kya asar hota hai? 7-day science protocol.\n\n#Shorts #hinglish #dopaminedetox #focus #mentalhealth #productivity #mindset",
                    tags=["hinglish", "dopamine reset", "dopamine detox", "phone addiction", "focus", "mindset", "shorts", "mental health"],
                    thumbnail_text="DOPAMINE RESET PROTOCOL",
                )

            # If no curated Hinglish seed matched, return None so dynamic Hinglish synthesizer builds a custom script
            return None

        # ── 0b. Hindi Language Curated Scripts (Devanagari) ─────────────
        if (lang == "hi" or any("\u0900" <= c <= "\u097f" for c in topic)) and niche in ("fitness", "health", "diet"):
            if any(w in lower_t for w in ["sugar", "चीनी", "मीठा"]):
                return ScriptV2(
                    title="14 दिन तक चीनी बंद करने से क्या होता है",
                    hook="अगर आप सिर्फ़ चौदह दिनों के लिए चीनी खाना पूरी तरह बंद कर दें, तो आपके शरीर में क्या बदलाव होंगे?",
                    scenes=[
                        SceneItem(
                            id=1,
                            narration="अगर आप सिर्फ़ चौदह दिनों के लिए चीनी खाना पूरी तरह बंद कर दें, तो आपके शरीर में क्या बदलाव होंगे?",
                            visual_keywords=["fitness coach athletic presenter", "sugar cubes falling dark", "brain scan neural glow"],
                            visual_type="character_presenter",
                            mood="tense",
                            emphasis_words=["चौदह दिन", "चीनी बंद"],
                            est_duration_sec=7.0,
                        ),
                        SceneItem(
                            id=2,
                            narration="पहले बहत्तर घंटों में आपका लिवर जमा हुआ ग्लाइकोजन निकालेगा और आपका तीन से चार किलो सिर्फ़ वॉटर वेट तुरंत घट जाएगा।",
                            visual_keywords=["liver glycogen flush 3d", "bathroom scale pounds dropping", "water weight loss diagram"],
                            visual_type="stat_card",
                            mood="mysterious",
                            emphasis_words=["ग्लाइकोजन", "वॉटर वेट"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=3,
                            narration="सातवें दिन तक दिमाग के डोपामिन रिसेप्टर्स रीसेट हो जाएंगे। बार-बार भूख लगना और मीठे की तलब पूरी तरह ख़त्म हो जाएगी।",
                            visual_keywords=["dopamine receptor brain glowing", "clear focused eyes desk", "healthy vibrant face morning"],
                            visual_type="character_presenter",
                            mood="exciting",
                            emphasis_words=["डोपामिन", "तलब ख़त्म"],
                            est_duration_sec=8.0,
                        ),
                        SceneItem(
                            id=4,
                            narration="चौदहवें दिन आपका इन्सुलिन लेवल बिल्कुल नॉर्मल हो जाएगा, चेहरे की स्किन ग्लो करेगी और शरीर डीप फ़ैट बर्निंग मोड में आ जाएगा।",
                            visual_keywords=["mitochondria cellular energy glowing", "clear glowing facial skin", "fat cell shrinking microscopic"],
                            visual_type="image",
                            mood="exciting",
                            emphasis_words=["इन्सुलिन", "स्किन ग्लो", "फ़ैट बर्न"],
                            est_duration_sec=8.5,
                        ),
                        SceneItem(
                            id=5,
                            narration="क्या आप चौदह दिन बिना चीनी के रह सकते हैं? कमेंट में बताओ और रोज़ाना फिटनेस सीक्रेट्स के लिए कोच मार्कस को फ़ॉलो करो।",
                            visual_keywords=["fitness coach energetic thumbs up", "athletic motivation gym", "healthy lifestyle fruits kitchen"],
                            visual_type="character_presenter",
                            mood="exciting",
                            emphasis_words=["कमेंट", "कोच मार्कस", "फ़ॉलो"],
                            est_duration_sec=7.5,
                        ),
                    ],
                    description="14 दिन तक चीनी बंद करने से आपके शरीर में क्या बदलाव होते हैं? जानिए चीनी छोड़ने का विज्ञान।\n\n#Shorts #hindi #fitness #health #diet #sugar",
                    tags=["hindi", "fitness", "health", "sugar", "shorts", "diet", "nutrition", "vajan ghataye"],
                    thumbnail_text="14 दिन चीनी बंद",
                )

            # Default Hindi Fitness / Health
            return ScriptV2(
                title="सुबह उठते ही कॉफ़ी क्यों नहीं पीनी चाहिए",
                hook="सुबह उठते ही खाली पेट कॉफ़ी पीना बंद करो! आप अनजाने में अपने मेटाबॉलिज़्म को बर्बाद कर रहे हो।",
                scenes=[
                    SceneItem(
                        id=1,
                        narration="सुबह उठते ही खाली पेट कॉफ़ी पीना बंद करो! आप अनजाने में अपने मेटाबॉलिज़्म को बर्बाद कर रहे हो और पेट की चर्बी बढ़ा रहे हो।",
                        visual_keywords=["fitness coach athletic presenter", "tired eyes alarm clock", "espresso pouring dark"],
                        visual_type="character_presenter",
                        mood="tense",
                        emphasis_words=["सुबह", "कॉफ़ी बंद", "मेटाबॉलिज़्म"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=2,
                        narration="जब आप सुबह जागते हैं, तो शरीर की सुस्ती भगाने के लिए प्राकृतिक कोर्टिसोल हॉर्मोन रिलीज़ होता है। तुरंत कैफीन लेने से यह नैचुरल हॉर्मोन ब्लॉक हो जाता है।",
                        visual_keywords=["cortisol hormone medical graph", "alarm clock morning sunlight", "coffee cup steam morning"],
                        visual_type="stat_card",
                        mood="mysterious",
                        emphasis_words=["कोर्टिसोल", "हॉर्मोन ब्लॉक"],
                        est_duration_sec=8.5,
                    ),
                    SceneItem(
                        id=3,
                        narration="इससे आपके एड्रेनल ग्लैंड्स स्ट्रेस मोड में चले जाते हैं। ब्लड शुगर बढ़ता है और दोपहर दो बजे तक भयंकर थकान होने लगती है।",
                        visual_keywords=["caffeine molecule bloodstream", "stress fat belly accumulation", "tired desk worker"],
                        visual_type="character_presenter",
                        mood="tense",
                        emphasis_words=["एड्रेनल ग्लैंड्स", "भयंकर थकान"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=4,
                        narration="इसका सही तरीका क्या है? जागने के कम से कम नब्बे मिनट बाद कॉफ़ी पियो। उससे पहले एक गिलास गुनगुने पानी में थोड़ा सा सेंधा नमक मिलाकर पियो।",
                        visual_keywords=["glass pure mineral water lemon", "celtic sea salt crystals counter", "healthy morning hydration routine"],
                        visual_type="image",
                        mood="exciting",
                        emphasis_words=["नब्बे मिनट", "सेंधा नमक"],
                        est_duration_sec=8.5,
                    ),
                    SceneItem(
                        id=5,
                        narration="यह छोटी सी आदत आपके शरीर की फ़ैट बर्निंग तेज़ करेगी और एनर्जी बढ़ाएगी। तीन दिन आज़माकर देखो और रोज़ाना हेल्थ सीक्रेट्स के लिए फ़ॉलो करो।",
                        visual_keywords=["fitness coach smiling energetic", "motivation gym high five", "athletic trainer camera"],
                        visual_type="character_presenter",
                        mood="exciting",
                        emphasis_words=["फ़ैट बर्निंग", "एनर्जी", "फ़ॉलो"],
                        est_duration_sec=8.0,
                    ),
                ],
                description="सुबह उठते ही खाली पेट कॉफ़ी पीना क्यों नुकसानदेह है? जानिए 90 मिनट का सही नियम।\n\n#Shorts #hindi #health #fitness #coffee #diet",
                tags=["hindi", "health", "fitness", "coffee", "shorts", "cortisol", "energy", "pet ki charbi"],
                thumbnail_text="खाली पेट कॉफ़ी बंद",
            )

        # ── 1. Jupiter Sounds ──────────────────────────────────────────
        if "jupiter" in lower_t or "sound" in lower_t and "space" in niche:
            return ScriptV2(
                title="3 Horrifying Sounds Recorded Inside Jupiter's Atmosphere",
                hook="When NASA's Juno spacecraft pierced Jupiter's magnetic field, it recorded sounds no human was prepared to hear.",
                scenes=[
                    SceneItem(
                        id=1,
                        narration="When NASA's Juno spacecraft pierced Jupiter's magnetic field, it recorded sounds no human was prepared to hear.",
                        visual_keywords=["jupiter planet glowing storm", "space telescope radio wave", "deep space aurora"],
                        visual_type="video",
                        mood="tense",
                        emphasis_words=["pierced", "horrifying"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=2,
                        narration="The roaring screech you hear is plasma waves colliding with hydrogen at three hundred thousand miles per hour.",
                        visual_keywords=["plasma wave visualization", "jupiter storm great red spot", "nasa satellite telemetry"],
                        visual_type="stat_card",
                        mood="mysterious",
                        emphasis_words=["screech", "plasma"],
                        est_duration_sec=8.0,
                    ),
                    SceneItem(
                        id=3,
                        narration="Deep within the Great Red Spot, lightning bolts discharge with twenty thousand times the power of Earth storms.",
                        visual_keywords=["cosmic lightning strike cloud", "giant gas storm swirl", "atmospheric pressure simulation"],
                        visual_type="image",
                        mood="tense",
                        emphasis_words=["lightning", "power"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=4,
                        narration="The gravitational pressure is so extreme it crushes hydrogen gas into glowing conductive liquid metallic ocean.",
                        visual_keywords=["metallic hydrogen glow core", "subsea alien ocean deep", "gravitational field vector"],
                        visual_type="text_card",
                        mood="mysterious",
                        emphasis_words=["extreme", "metallic"],
                        est_duration_sec=8.0,
                    ),
                    SceneItem(
                        id=5,
                        narration="Jupiter is less of a planet, and more of a cosmic powerhouse protecting Earth from rogue comets. Listen closely.",
                        visual_keywords=["jupiter orbit protection asteroid", "solar system cosmic view", "spacecraft voyager stars"],
                        visual_type="video",
                        mood="exciting",
                        emphasis_words=["powerhouse", "protecting"],
                        est_duration_sec=7.0,
                    ),
                ],
                description="When NASA's Juno spacecraft pierced Jupiter's magnetic field, it recorded sounds no human was prepared to hear.\n\n#Shorts #space #jupiter #science #nasa",
                tags=["jupiter", "space", "shorts", "nasa", "astronomy", "sounds of space", "cosmic facts"],
                thumbnail_text="JUPITER SOUNDS REAL",
            )

        # ── 1b. Black Hole Earth Collision ──────────────────────────────
        if "black hole" in lower_t or "wandering" in lower_t:
            return ScriptV2(
                title="What Happens If A Wandering Black Hole Enters Our Solar System",
                hook="There are over one hundred million rogue black holes silently drifting through our galaxy right now.",
                scenes=[
                    SceneItem(
                        id=1,
                        narration="There are over one hundred million rogue black holes silently drifting through our galaxy right now.",
                        visual_keywords=["black hole accretion disk space", "deep space galaxy stars", "gravitational lensing distortion"],
                        visual_type="video",
                        mood="tense",
                        emphasis_words=["rogue", "drifting"],
                        est_duration_sec=7.0,
                    ),
                    SceneItem(
                        id=2,
                        narration="Because they emit zero light, astronomers can only detect them when they distort background starlight.",
                        visual_keywords=["starlight bending gravitational lens", "telescope observatory night", "astronomy data screen"],
                        visual_type="stat_card",
                        mood="mysterious",
                        emphasis_words=["distort", "invisible"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=3,
                        narration="If an invisible stellar-mass black hole entered the Kuiper Belt, planetary orbits would immediately destabilize.",
                        visual_keywords=["solar system orbit disruption", "kuiper belt asteroids space", "spinning planet simulation"],
                        visual_type="image",
                        mood="tense",
                        emphasis_words=["destabilize", "orbits"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=4,
                        narration="Tidal gravitational forces would rip Earth's oceans into five-mile-high tsunamis before tearing the crust apart.",
                        visual_keywords=["earth tsunami massive wave", "earth tectonic destruction space", "supernova explosion dust"],
                        visual_type="text_card",
                        mood="mysterious",
                        emphasis_words=["tsunamis", "tearing"],
                        est_duration_sec=8.0,
                    ),
                    SceneItem(
                        id=5,
                        narration="Fortunately, the closest known black hole is fifteen hundred light years away. Sleep well tonight.",
                        visual_keywords=["milky way galaxy core stars", "earth beautiful orbit space", "astronaut visor reflection"],
                        visual_type="video",
                        mood="exciting",
                        emphasis_words=["fifteen hundred", "tonight"],
                        est_duration_sec=7.0,
                    ),
                ],
                description="There are over one hundred million rogue black holes silently drifting through our galaxy right now. What happens if one gets close?\n\n#Shorts #space #blackhole #astronomy #science",
                tags=["space", "black hole", "shorts", "astronomy", "universe", "physics", "science"],
                thumbnail_text="ROGUE BLACK HOLE",
            )

        # ── 1c. Astronaut Gold Helmets ──────────────────────────────────
        if "helmet" in lower_t or "gold" in lower_t and "space" in niche:
            return ScriptV2(
                title="Why Astronaut Helmets Are Coated In Real Pure Gold",
                hook="Every NASA spacewalk helmet is coated in a thin layer of real twenty-four karat pure gold.",
                scenes=[
                    SceneItem(
                        id=1,
                        narration="Every NASA spacewalk helmet is coated in a thin layer of real twenty-four karat pure gold.",
                        visual_keywords=["astronaut helmet gold visor closeup", "spacewalk earth orbit view", "international space station"],
                        visual_type="video",
                        mood="tense",
                        emphasis_words=["gold", "helmet"],
                        est_duration_sec=7.0,
                    ),
                    SceneItem(
                        id=2,
                        narration="Without Earth's protective atmosphere, unfiltered solar radiation hits astronauts with blistering intensity.",
                        visual_keywords=["sun solar flare eruption space", "solar radiation graphic 3d", "earth atmosphere thin blue"],
                        visual_type="stat_card",
                        mood="mysterious",
                        emphasis_words=["unfiltered", "blistering"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=3,
                        narration="Gold is the single most efficient element in the universe at reflecting harmful infrared thermal energy.",
                        visual_keywords=["gold atom atomic lattice 3d", "infrared thermal camera vision", "gold bullion sheet ultra thin"],
                        visual_type="image",
                        mood="tense",
                        emphasis_words=["efficient", "infrared"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=4,
                        narration="The gold layer is only point zero zero zero one millimeters thick, letting visible light pass while blocking blindness.",
                        visual_keywords=["microscopic thickness cross section", "astronaut floating spacewalk stars", "nasa spacesuit glove"],
                        visual_type="text_card",
                        mood="mysterious",
                        emphasis_words=["millimeters", "blindness"],
                        est_duration_sec=8.0,
                    ),
                    SceneItem(
                        id=5,
                        narration="Without that microscopic golden shield, an astronaut's eyes would suffer permanent blindness in seconds. Follow for more space facts.",
                        visual_keywords=["astronaut looking earth sunrise", "galaxy milky way background", "space shuttle orbit glow"],
                        visual_type="video",
                        mood="exciting",
                        emphasis_words=["shield", "seconds"],
                        est_duration_sec=7.5,
                    ),
                ],
                description="Every NASA spacewalk helmet is coated in a thin layer of real twenty-four karat pure gold. Here is why.\n\n#Shorts #space #nasa #astronomy #science",
                tags=["space", "nasa", "astronaut", "shorts", "gold", "science", "astronomy"],
                thumbnail_text="REAL GOLD HELMETS",
            )

        # ── 2. Venus Retrograde ─────────────────────────────────────────
        if "venus" in lower_t:
            return ScriptV2(
                title="Why Venus Spins Completely Backwards Compared To Every Planet",
                hook="Venus is the only planet in our entire solar system that spins backwards. Scientists were baffled for decades.",
                scenes=[
                    SceneItem(
                        id=1,
                        narration="Venus is the only planet in our entire solar system that spins backwards. Scientists were baffled for decades.",
                        visual_keywords=["venus planet glowing yellow", "solar system retrograde orbit", "deep space telescope"],
                        visual_type="video",
                        mood="tense",
                        emphasis_words=["backwards", "baffled"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=2,
                        narration="On Venus, the sun rises in the west and sets in the east. Its toxic clouds trap crushing furnace heat.",
                        visual_keywords=["alien sunset horizon west", "toxic atmosphere clouds yellow", "volcanic planet surface"],
                        visual_type="stat_card",
                        mood="mysterious",
                        emphasis_words=["west", "crushing"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=3,
                        narration="Billions of years ago, a massive rogue protoplanet slammed directly into it with unfathomable momentum.",
                        visual_keywords=["protoplanet collision space", "supernova dust debris ring", "asteroid impact explosion"],
                        visual_type="image",
                        mood="tense",
                        emphasis_words=["slammed", "rogue"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=4,
                        narration="The catastrophic impact completely inverted the planet's axis, flipping its rotational momentum upside down.",
                        visual_keywords=["planetary axis tilt 3d", "magnetic field reversal simulation", "spinning core magma"],
                        visual_type="text_card",
                        mood="mysterious",
                        emphasis_words=["inverted", "flipping"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=5,
                        narration="Today, one single day on Venus lasts longer than its entire year around the sun. What would you do there?",
                        visual_keywords=["venus orbit year clock", "earth horizon space view", "astronaut suit reflection"],
                        visual_type="video",
                        mood="exciting",
                        emphasis_words=["longer", "year"],
                        est_duration_sec=7.0,
                    ),
                ],
                description="Venus is the only planet in our entire solar system that spins backwards. Scientists were baffled for decades.\n\n#Shorts #space #venus #astronomy #science",
                tags=["venus", "space", "astronomy", "shorts", "solar system", "physics", "universe"],
                thumbnail_text="VENUS SPINS BACKWARDS",
            )

        # ── 3. Gold Vaults / Manhattan ──────────────────────────────────
        if "vault" in lower_t or "gold" in lower_t or "manhattan" in lower_t:
            return ScriptV2(
                title="The Secret Gold Vaults Buried Deep Under Manhattan",
                hook="Eighty feet below the streets of Manhattan sits the largest concentration of pure gold in human history.",
                scenes=[
                    SceneItem(
                        id=1,
                        narration="Eighty feet below the streets of Manhattan sits the largest concentration of pure gold in human history.",
                        visual_keywords=["gold bars vault underground", "manhattan street night traffic", "bank vault door massive"],
                        visual_type="video",
                        mood="tense",
                        emphasis_words=["eighty", "gold"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=2,
                        narration="Resting directly on bedrock, the Federal Reserve vault holds over five hundred thousand bullion bars worth billions.",
                        visual_keywords=["gold bullion stacked high", "bedrock subterranean bunker", "security guard vault hallway"],
                        visual_type="stat_card",
                        mood="mysterious",
                        emphasis_words=["bedrock", "billions"],
                        est_duration_sec=8.0,
                    ),
                    SceneItem(
                        id=3,
                        narration="Not a single dollar of this gold belongs to the Fed. It is stored safely for foreign central governments.",
                        visual_keywords=["foreign treasury seals", "sovereign debt documents", "gold bar weighed scale"],
                        visual_type="image",
                        mood="tense",
                        emphasis_words=["foreign", "governments"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=4,
                        narration="The vault's ninety-ton steel entrance rotates inside a airtight cylinder so secure not even air can leak.",
                        visual_keywords=["revolving cylinder vault steel", "hydraulic security locks", "pressure gauge vault"],
                        visual_type="text_card",
                        mood="mysterious",
                        emphasis_words=["ninety-ton", "airtight"],
                        est_duration_sec=8.0,
                    ),
                    SceneItem(
                        id=5,
                        narration="In over a century, no human ever succeeded in breaching it. The bedrock itself is the ultimate fortress.",
                        visual_keywords=["wall street skyline sunrise", "gold coins falling slow motion", "luxury bank architecture"],
                        visual_type="video",
                        mood="exciting",
                        emphasis_words=["breaching", "fortress"],
                        est_duration_sec=7.0,
                    ),
                ],
                description="Eighty feet below the streets of Manhattan sits the largest concentration of pure gold in human history.\n\n#Shorts #finance #gold #manhattan #fed",
                tags=["gold", "finance", "manhattan", "shorts", "wall street", "banking", "wealth"],
                thumbnail_text="SECRET MANHATTAN VAULT",
            )

        # ── 4. Antwerp Diamond Heist ────────────────────────────────────
        if "heist" in lower_t or "diamond" in lower_t or "antwerp" in lower_t:
            return ScriptV2(
                title="Why Not A Single Alarm Triggered In The Antwerp Diamond Heist",
                hook="In the world's most impossible heist, thieves cleaned out a diamond vault without triggering a single alarm.",
                scenes=[
                    SceneItem(
                        id=1,
                        narration="In the world's most impossible heist, thieves cleaned out a diamond vault without triggering a single alarm.",
                        visual_keywords=["diamond vault steel lock", "security camera night red", "antwerp street night"],
                        visual_type="video",
                        mood="tense",
                        emphasis_words=["impossible", "alarm"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=2,
                        narration="Ten layers of high-tech defense, including Doppler radar, seismic sensors, and magnetic seals were defeated.",
                        visual_keywords=["laser security grid green", "seismic sensor readout", "bank vault door thick"],
                        visual_type="stat_card",
                        mood="mysterious",
                        emphasis_words=["ten", "defeated"],
                        est_duration_sec=8.0,
                    ),
                    SceneItem(
                        id=3,
                        narration="The mastermind insulated the infrared detectors with cheap hairspray and simulated the magnetic lock circuit.",
                        visual_keywords=["spray aerosol macro", "thermal infrared camera view", "electronic circuit breadboard"],
                        visual_type="image",
                        mood="tense",
                        emphasis_words=["insulated", "hairspray"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=4,
                        narration="They walked away with one hundred million dollars in uncut diamonds and vanished into the European fog.",
                        visual_keywords=["uncut diamonds sparkling", "leather briefcase cash", "getaway car night rain"],
                        visual_type="text_card",
                        mood="mysterious",
                        emphasis_words=["hundred", "vanished"],
                        est_duration_sec=8.0,
                    ),
                    SceneItem(
                        id=5,
                        narration="To this day, over ninety percent of the loot was never recovered. The ultimate masterclass in evasion.",
                        visual_keywords=["foggy bridge streetlamps", "empty safe open dark", "detective silhouette smoke"],
                        visual_type="video",
                        mood="exciting",
                        emphasis_words=["never", "recovered"],
                        est_duration_sec=7.0,
                    ),
                ],
                description="In the world's most impossible heist, thieves cleaned out a diamond vault without triggering a single alarm.\n\n#Shorts #truecrime #heist #diamonds #mystery",
                tags=["true crime", "heist", "diamonds", "shorts", "mystery", "investigation", "crime"],
                thumbnail_text="NO ALARMS TRIGGERED",
            )

        # ── 5. AI Jobs / Silicon Valley ─────────────────────────────────
        if "ai" in lower_t or "job" in lower_t or "automate" in lower_t:
            return ScriptV2(
                title="How AI Will Automate 4 Million White-Collar Jobs In 12 Months",
                hook="Artificial intelligence is no longer coming for manual labor. It is targeting six-figure knowledge workers right now.",
                scenes=[
                    SceneItem(
                        id=1,
                        narration="Artificial intelligence is no longer coming for manual labor. It is targeting six-figure knowledge workers right now.",
                        visual_keywords=["server room blue glow", "ai neural network brain", "office desk empty night"],
                        visual_type="video",
                        mood="tense",
                        emphasis_words=["targeting", "now"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=2,
                        narration="Over four million corporate positions in coding, accounting, legal research, and copy are being reorganized.",
                        visual_keywords=["financial charts screen code", "data streaming particles", "ai terminal typing fast"],
                        visual_type="stat_card",
                        mood="mysterious",
                        emphasis_words=["four", "million"],
                        est_duration_sec=8.0,
                    ),
                    SceneItem(
                        id=3,
                        narration="Autonomous agents execute multi-step workflows in seconds that once took specialized corporate departments weeks.",
                        visual_keywords=["microchip processor glowing", "digital robot hand typing", "fiber optic cables glow"],
                        visual_type="image",
                        mood="tense",
                        emphasis_words=["workflows", "seconds"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=4,
                        narration="The workers who survive will not be replaced by AI. They will be replaced by individuals leveraging it daily.",
                        visual_keywords=["holographic interface futuristic", "cyberpunk city skyline", "laptop screen glowing"],
                        visual_type="text_card",
                        mood="mysterious",
                        emphasis_words=["survive", "leveraging"],
                        est_duration_sec=8.0,
                    ),
                    SceneItem(
                        id=5,
                        narration="The divide between the operators and the obsolete is widening today. Which side of the prompt are you on?",
                        visual_keywords=["sunrise modern glass skyscraper", "humanoid robot gaze", "light tunnel speed"],
                        visual_type="video",
                        mood="exciting",
                        emphasis_words=["operators", "prompt"],
                        est_duration_sec=7.0,
                    ),
                ],
                description="Artificial intelligence is no longer coming for manual labor. It is targeting six-figure knowledge workers right now.\n\n#Shorts #tech #ai #jobs #future",
                tags=["ai", "tech", "artificial intelligence", "jobs", "future", "shorts", "automation"],
                thumbnail_text="4 MILLION JOBS GONE",
            )

        # ── 6a. Burning Muscle vs. Fat ──────────────────────────────────
        if "muscle" in lower_t or "burning muscle" in lower_t:
            return ScriptV2(
                title="3 Warning Signs Your Body Is Burning Muscle Instead Of Fat",
                hook="Are you actually burning stubborn body fat during your workouts, or is your body silently eating away at your hard-earned muscle?",
                scenes=[
                    SceneItem(
                        id=1,
                        narration="Are you actually burning stubborn body fat during your workouts, or is your body silently eating away at your hard-earned muscle?",
                        visual_keywords=["fitness coach athletic presenter", "bodybuilder mirror physique", "intense gym workout sweat"],
                        visual_type="character_presenter",
                        mood="tense",
                        emphasis_words=["burning", "eating", "muscle"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=2,
                        narration="Sign number one. If your sweat smells slightly like ammonia after intense training, your liver is breaking down muscle amino acids into emergency glucose.",
                        visual_keywords=["sweat dripping forehead gym", "ammonia chemical molecule 3d", "liver metabolic diagram"],
                        visual_type="stat_card",
                        mood="mysterious",
                        emphasis_words=["ammonia", "breaking down", "amino acids"],
                        est_duration_sec=8.5,
                    ),
                    SceneItem(
                        id=3,
                        narration="Sign number two. Your gym strength suddenly drops on heavy compound lifts like squats and presses, even while your body scale weight stays identical.",
                        visual_keywords=["heavy barbell squat rack gym", "barbell bench press strain", "gym chalk dust hands"],
                        visual_type="image",
                        mood="tense",
                        emphasis_words=["strength drops", "squats", "scale weight"],
                        est_duration_sec=8.0,
                    ),
                    SceneItem(
                        id=4,
                        narration="Sign number three. You lose that full muscle pump and look flatter in the mirror. This means your intramuscular glycogen stores are completely drained.",
                        visual_keywords=["flat muscle physique mirror", "glycogen depleted muscle fibers", "exhausted athlete bench"],
                        visual_type="character_presenter",
                        mood="mysterious",
                        emphasis_words=["muscle pump", "flatter", "glycogen"],
                        est_duration_sec=8.0,
                    ),
                    SceneItem(
                        id=5,
                        narration="The fix? Never lift in a severe calorie deficit without twenty grams of essential amino acids. Follow Coach Marcus for daily physique protocols.",
                        visual_keywords=["protein shaker bottle gym counter", "athletic trainer smiling camera", "fitness high five motivation"],
                        visual_type="character_presenter",
                        mood="exciting",
                        emphasis_words=["calorie deficit", "essential amino acids", "Coach Marcus"],
                        est_duration_sec=8.0,
                    ),
                ],
                description="Are you actually burning stubborn body fat during your workouts, or is your body silently eating away at your hard-earned muscle? Here are the 3 warning signs.\n\n#Shorts #fitness #muscle #fatloss #workout",
                tags=["fitness", "muscle", "fat loss", "bodybuilding", "shorts", "gym", "hypertrophy", "diet"],
                thumbnail_text="BURNING MUSCLE SIGNS",
            )

        # ── 6b. Cutting Sugar For 14 Days ──────────────────────────────
        if "sugar" in lower_t:
            return ScriptV2(
                title="What Happens When You Cut Sugar For Exactly 14 Days",
                hook="What actually happens to your brain and internal organs when you completely stop eating sugar for fourteen days?",
                scenes=[
                    SceneItem(
                        id=1,
                        narration="What actually happens to your brain and internal organs when you completely stop eating sugar for fourteen days?",
                        visual_keywords=["fitness coach athletic presenter", "sugar cubes falling dark", "brain scan neural glow"],
                        visual_type="character_presenter",
                        mood="tense",
                        emphasis_words=["brain", "sugar", "fourteen days"],
                        est_duration_sec=7.0,
                    ),
                    SceneItem(
                        id=2,
                        narration="In the first seventy-two hours, your liver flushes stored glycogen. You drop four to seven pounds of inflammatory water weight almost immediately.",
                        visual_keywords=["liver glycogen flush 3d", "bathroom scale pounds dropping", "water weight loss diagram"],
                        visual_type="stat_card",
                        mood="mysterious",
                        emphasis_words=["glycogen", "water weight", "immediately"],
                        est_duration_sec=8.0,
                    ),
                    SceneItem(
                        id=3,
                        narration="By day seven, dopamine receptors in your prefrontal cortex recalibrate. The constant food cravings vanish, and afternoon brain fog completely disappears.",
                        visual_keywords=["dopamine receptor brain glowing", "clear focused eyes desk", "healthy vibrant face morning"],
                        visual_type="character_presenter",
                        mood="exciting",
                        emphasis_words=["dopamine", "cravings vanish", "brain fog"],
                        est_duration_sec=8.5,
                    ),
                    SceneItem(
                        id=4,
                        narration="By day fourteen, your fasting insulin levels plummet, your skin clears up, and your mitochondria enter twenty-four-seven deep fat oxidation mode.",
                        visual_keywords=["mitochondria cellular energy glowing", "clear glowing facial skin", "fat cell shrinking microscopic"],
                        visual_type="image",
                        mood="exciting",
                        emphasis_words=["fasting insulin", "fat oxidation", "mitochondria"],
                        est_duration_sec=8.5,
                    ),
                    SceneItem(
                        id=5,
                        narration="Could you survive two full weeks without added sugar? Drop your biggest craving in the comments and follow Coach Marcus for daily health hacks.",
                        visual_keywords=["fitness coach energetic thumbs up", "athletic motivation gym", "healthy lifestyle fruits kitchen"],
                        visual_type="character_presenter",
                        mood="exciting",
                        emphasis_words=["survive", "comments", "Coach Marcus"],
                        est_duration_sec=7.5,
                    ),
                ],
                description="What actually happens to your brain and internal organs when you completely stop eating sugar for fourteen days? The science of sugar withdrawal.\n\n#Shorts #health #sugar #diet #nutrition",
                tags=["sugar", "health", "diet", "nutrition", "shorts", "fat loss", "wellness", "insulin"],
                thumbnail_text="NO SUGAR 14 DAYS",
            )

        # ── 6c. Health & Fitness / Morning Coffee Routine ────────────────
        if any(w in lower_t for w in ["coffee", "caffeine", "cortisol", "morning habit"]):
            return ScriptV2(
                title="Why Drinking Coffee When You Wake Up Is Ruining Your Energy",
                hook="Stop drinking coffee the second you open your eyes. You are silently sabotaging your morning energy and spiking stubborn belly fat.",
                scenes=[
                    SceneItem(
                        id=1,
                        narration="Stop drinking coffee the second you open your eyes. You are silently sabotaging your morning energy and spiking stubborn belly fat.",
                        visual_keywords=["fitness coach athletic presenter", "tired eyes alarm clock", "espresso pouring dark"],
                        visual_type="character_presenter",
                        mood="tense",
                        emphasis_words=["Stop", "sabotaging", "belly fat"],
                        est_duration_sec=7.0,
                    ),
                    SceneItem(
                        id=2,
                        narration="When you wake up, your body releases a natural cortisol surge to clear sleep inertia. Downing caffeine immediately blunts this surge and traps adenosine, causing a brutal afternoon crash.",
                        visual_keywords=["cortisol hormone medical graph", "alarm clock morning sunlight", "coffee cup steam morning"],
                        visual_type="stat_card",
                        mood="mysterious",
                        emphasis_words=["cortisol", "blunts", "afternoon crash"],
                        est_duration_sec=8.0,
                    ),
                    SceneItem(
                        id=3,
                        narration="Your adrenal glands panic into chronic fight-or-flight mode. This spikes blood sugar, kills natural fat oxidation, and forces your body into emergency fat storage.",
                        visual_keywords=["caffeine molecule bloodstream", "stress fat belly accumulation", "tired desk worker"],
                        visual_type="character_presenter",
                        mood="tense",
                        emphasis_words=["panic", "fat oxidation", "fat storage"],
                        est_duration_sec=7.5,
                    ),
                    SceneItem(
                        id=4,
                        narration="The science-backed fix? Wait ninety minutes before your first coffee. Start your morning with sixteen ounces of pure water and a pinch of Celtic sea salt instead.",
                        visual_keywords=["glass pure mineral water lemon", "celtic sea salt crystals counter", "healthy morning hydration routine"],
                        visual_type="image",
                        mood="exciting",
                        emphasis_words=["ninety minutes", "pure water", "Celtic sea salt"],
                        est_duration_sec=8.5,
                    ),
                    SceneItem(
                        id=5,
                        narration="This recharges your adrenal system and accelerates fat burning all day long. Try this for three days and watch your energy explode. Follow Coach Marcus for daily health hacks.",
                        visual_keywords=["fitness coach smiling energetic", "motivation gym high five", "athletic trainer camera"],
                        visual_type="character_presenter",
                        mood="exciting",
                        emphasis_words=["fat burning", "three days", "Coach Marcus"],
                        est_duration_sec=8.0,
                    ),
                ],
                description="Stop drinking coffee the second you open your eyes. You are silently sabotaging your morning energy and spiking stubborn belly fat. Here is the 90-minute protocol.\n\n#Shorts #health #fitness #longevity #wellness",
                tags=["health", "fitness", "wellness", "shorts", "coffee", "cortisol", "energy", "biohacking", "nutrition"],
                thumbnail_text="STOP MORNING COFFEE",
            )

        return None
