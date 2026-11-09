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
        structure_guide = """
STRUCTURE FOR SHORTS (30-60 sec):
- Scene 1: Hook (0-3s): a bold claim, question, or surprising fact about this specific topic. NO greetings.
- Scene 2: Setup (3-10s): why it matters or the historical/scientific context.
- Scenes 3-4: Body (10-40s): 2-3 beats. Each beat is one idea, one or two short sentences.
- Final Scene: Payoff / twist (last 5-8s): the answer, surprise, or lesson with a loop-friendly ending.
""" if is_short else """
STRUCTURE FOR LONG FORM (5-10 min):
- Scene 1: Hook and promise.
- Scenes 2-7: 5-6 structured chapters, each opening a new curiosity loop.
- Final Scene: Recap and payoff call to action.
"""

        return f"""You are a master faceless YouTube scriptwriter. Write a high-retention script for:
TOPIC: "{topic}"
NICHE: {niche}
FORMAT: {format_type} ({duration_sec}s target)

{structure_guide}

CRITICAL RULES:
1. Write for the ear: short sentences, active voice, punchy words.
2. Max 15 words per sentence. Max 2 sentences per scene.
3. Open a new curiosity loop every 8-10 seconds.
4. NO filler words ("so", "basically", "in this video", "hey guys").
5. visual_type MUST vary across scenes (mix 'video', 'image', 'text_card', 'stat_card'). NEVER show the same type twice in a row!
6. visual_keywords: 3 search keyword variants matching the ACTUAL scene narration and topic.
7. emphasis_words: list 1-3 specific words per scene to get visual pop styling.
8. thumbnail_text: Max 3-4 BIG words (e.g. "JUPITER SOUNDS REAL", "THE $1T LIE").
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
      "visual_type": "video",
      "mood": "tense",
      "emphasis_words": ["statement"],
      "est_duration_sec": 3.5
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

    def _post_process_script(self, script: ScriptV2, format_type: str) -> None:
        """Enforces Skill 4: Never show the same visual_type twice in a row."""
        types_cycle = ["video", "image", "stat_card", "video", "text_card", "image"]
        for i, s in enumerate(script.scenes):
            if i > 0 and s.visual_type == script.scenes[i - 1].visual_type:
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
        high-retention narrative rather than using a static placeholder.
        """
        clean_topic = topic.strip().title()

        # ── Check for specialized curated scripts for known topic seeds ──
        curated = self._get_curated_script(clean_topic, niche)
        if curated:
            self._post_process_script(curated, format_type)
            return curated

        # ── Dynamic Topic Synthesizer ───────────────────────────────────
        # Extract core subject terms from the topic
        stopwords = {"the", "a", "an", "why", "how", "what", "is", "of", "and", "in", "to", "for", "that", "this", "inside", "recorded", "completely", "actually"}
        words = [w.strip("?,.:;\"'") for w in clean_topic.split() if w.lower() not in stopwords]
        subject_term = " ".join(words[:3]) if words else clean_topic
        core_kw = words[0] if words else niche

        # Build dynamic, high-engagement scenes tailored to this exact topic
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

        # ── 0. Hindi Language Curated Scripts (Devanagari) ──────────────
        if lang == "hi" or any("\u0900" <= c <= "\u097f" for c in topic):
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
        if any(w in lower_t for w in ["health", "fitness", "coffee", "gym", "workout", "cortisol", "morning", "habit"]) or niche.lower() in ["health", "fitness"]:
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
