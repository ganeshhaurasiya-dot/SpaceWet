"""
Skill 1: Topic & Idea Generation (v2: Rich Video Edition).
Generates 10 candidate ideas scored 1-10 on:
  - Curiosity
  - Novelty
  - Visual Potential
  - Niche Fit
Selects the highest scoring topic.
Stores used topics in data/history.json and prevents repeats or close paraphrases.
Rotates title formulas: question, number list, contradiction, secret, 'what happens if'.
"""

from __future__ import annotations

import json
import os
import random
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from pipeline.config import AppConfig
from pipeline.llm_provider import LLMManager


@dataclass
class TopicCandidate:
    topic: str
    formula: str  # question | number_list | contradiction | secret | what_happens_if
    curiosity: int
    novelty: int
    visual_potential: int
    niche_fit: int
    total_score: int
    specific_angle: str


FORMULAS = ["question", "number_list", "contradiction", "secret", "what_happens_if"]


class TopicGenerator:
    def __init__(self, config: AppConfig):
        self.config = config
        self.history_path = Path(config.paths.history_file)
        self.history = self._load_history()
        self.llm = LLMManager(config.llm.provider_order)

    def _load_history(self) -> Dict[str, Any]:
        """Loads data/history.json."""
        self.history_path.parent.mkdir(parents=True, exist_ok=True)
        if self.history_path.exists():
            try:
                with open(self.history_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                print(f"[Topic] Warning loading history.json ({e}), initializing fresh.")
        return {
            "topics": [],
            "used_clip_ids": [],
            "used_music": [],
            "used_voices": [],
        }

    def _save_history(self) -> None:
        """Saves data/history.json atomically."""
        temp_path = self.history_path.with_suffix(".tmp")
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(self.history, f, indent=2)
        temp_path.replace(self.history_path)

    def is_repeat_or_paraphrase(self, topic: str, lookback: int = 35) -> bool:
        """
        Skill 1: Never repeat a topic or close paraphrase recently used.
        Checks normalized word overlap and similarity against the last `lookback` topics.
        """
        words_new = set(re.findall(r"\w+", topic.lower()))
        stopwords = {
            "the", "a", "an", "why", "how", "what", "is", "of", "and", "in", "to", "for", "that",
            "ke", "ka", "ki", "ko", "se", "me", "hi", "bhi", "par", "hai", "hain", "kya", "aur"
        }
        core_new = words_new - stopwords

        recent_history = self.history.get("topics", [])[-lookback:]
        for item in reversed(recent_history):
            prev_topic = item.get("topic", "")
            if prev_topic.lower() == topic.lower():
                return True
            words_prev = set(re.findall(r"\w+", prev_topic.lower()))
            core_prev = words_prev - stopwords
            if core_new and core_prev:
                jaccard = len(core_new & core_prev) / len(core_new | core_prev)
                if jaccard > 0.60:
                    return True
        return False

    def record_topic(self, topic: str, niche: str, score: int, formula: str) -> None:
        """Stores topic in history.json."""
        self.history.setdefault("topics", []).append({
            "topic": topic,
            "niche": niche,
            "score": score,
            "formula": formula,
            "used_at": datetime.now().isoformat(),
        })
        self._save_history()

    def record_used_clip(self, clip_id: str) -> None:
        """Skill 4: Track used clip IDs in history file."""
        if clip_id not in self.history.setdefault("used_clip_ids", []):
            self.history["used_clip_ids"].append(clip_id)
            self._save_history()

    def get_used_clip_ids(self) -> List[str]:
        return self.history.get("used_clip_ids", [])

    def generate_scored_candidates(self, niche: Optional[str] = None) -> Tuple[TopicCandidate, List[TopicCandidate]]:
        """
        Skill 1: Generate candidates scored 1-10 on curiosity, novelty, visual potential, niche fit.
        Rotates topics seamlessly with Least Recently Used (LRU) anti-repetition:
        - Prioritizes completely fresh topics that have NEVER been used.
        - When all topics have been cycled, picks the oldest used topic (LRU).
        - Strictly prevents repeating the same topic across runs.
        """
        niche = (niche or self.config.channel.niche).lower()

        # Try LLM generation first
        candidates = self._generate_with_llm(niche)

        # Fallback to smart algorithmic generation if LLM fails or is unavailable
        if not candidates or len(candidates) < 5:
            candidates = self._generate_programmatic_candidates(niche)

        # Build usage recency map from history: topic_lower -> last_used_index
        history_topics = self.history.get("topics", [])
        total_history = len(history_topics)
        last_used_map: Dict[str, int] = {}
        for idx, item in enumerate(history_topics):
            t_name = item.get("topic", "").strip().lower()
            if t_name:
                last_used_map[t_name] = idx

        # Classify candidates into never-used vs stale (with distance from recent)
        never_used_candidates: List[TopicCandidate] = []
        stale_candidates: List[Tuple[TopicCandidate, int]] = []  # (candidate, distance_from_recent)

        # Topics used in the last 30 runs are considered hot/stale
        recent_window = min(30, max(1, total_history))
        recent_cutoff = total_history - recent_window

        for c in candidates:
            c_lower = c.topic.strip().lower()
            if c_lower in last_used_map:
                last_idx = last_used_map[c_lower]
                distance = total_history - last_idx  # Higher distance = used longer ago
                if last_idx >= recent_cutoff:
                    # Used very recently: exclude from immediate selection
                    continue
                stale_candidates.append((c, distance))
            else:
                # Never used before! Check paraphrase against recent 25 runs
                if not self.is_repeat_or_paraphrase(c.topic, lookback=25):
                    never_used_candidates.append(c)

        if never_used_candidates:
            # 1. Prioritize completely fresh, never-used candidates
            never_used_candidates.sort(key=lambda c: c.total_score, reverse=True)
            # Pick randomly among top 3 to add topic novelty & prevent deterministic order
            top_tier = never_used_candidates[:min(3, len(never_used_candidates))]
            winner = random.choice(top_tier)
        elif stale_candidates:
            # 2. All candidates have been used once: pick the Least Recently Used (LRU)
            stale_candidates.sort(key=lambda pair: (pair[1], pair[0].total_score), reverse=True)
            top_distance = stale_candidates[0][1]
            top_tier = [c for c, dist in stale_candidates if dist >= top_distance - 2]
            winner = random.choice(top_tier) if top_tier else stale_candidates[0][0]
        else:
            # 3. Fallback: filter out the immediately preceding 3 topics
            recent_3 = [item.get("topic", "").strip().lower() for item in history_topics[-3:]]
            eligible = [c for c in candidates if c.topic.strip().lower() not in recent_3]
            pool = eligible if eligible else candidates
            winner = random.choice(pool)

        # Record winner
        self.record_topic(winner.topic, niche, winner.total_score, winner.formula)
        return winner, candidates

    def _generate_with_llm(self, niche: str) -> List[TopicCandidate]:
        lang = getattr(self.config.channel, "language", "en")
        lang_note = ""
        if lang == "hinglish":
            lang_note = "\n5. Write all topics in natural, viral ROMAN HINGLISH (Hindi + English mix in Roman Latin alphabet, e.g. 'Subah Khali Pet Coffee Peena Band Karo Boss', '14 Din Tak Sugar Chhodne Se Kya Hoga')."

        recent_history = [item.get("topic", "") for item in self.history.get("topics", [])[-20:] if item.get("topic")]
        recent_clause = f"\nDO NOT repeat or closely paraphrase any of these recently used topics: {recent_history}\n" if recent_history else ""
        niche_scope = ""
        if niche in ("fitness", "health", "diet"):
            niche_scope = (
                "\n6. Cover a diverse mix of high-demand subtopics across the 10 ideas—specifically include "
                "healthy weight gain & clean bulking, lean muscle gain & hypertrophy, disease prevention "
                "(diabetes, heart health, fatty liver, high BP, immunity, gut & metabolic health), fat loss, and longevity."
            )
        elif niche == "space":
            niche_scope = (
                "\n6. Focus heavily on visually breathtaking cosmic objects: nebulae (Pillars of Creation, Carina Nebula, "
                "Orion Nebula, Crab Nebula), galaxies (Andromeda, Milky Way, Sombrero, Whirlpool), black holes, "
                "neutron stars, supernovae, quasars, exoplanets, and James Webb Space Telescope discoveries."
            )

        prompt = f"""You are an elite YouTube strategist. Generate 10 specific, viral topic candidates for a faceless YouTube Shorts channel in the '{niche}' niche.

CRITICAL RULES:
1. Prefer specific angles over broad topics ("Why Venus spins backwards" beats "Facts about Venus").
2. Rotate these 5 title formulas across the 10 ideas:
   - Question ("Why does...")
   - Number List ("3 signs that...")
   - Contradiction ("The billionaire who died broke...")
   - Secret ("The classified room inside...")
   - "What happens if" ("What happens if you never sleep for 72 hours...")
3. Score each 1-10 on: curiosity, novelty, visual_potential, niche_fit.
4. Calculate total_score = curiosity + novelty + visual_potential + niche_fit (max 40).{lang_note}{niche_scope}{recent_clause}

Return ONLY a valid JSON array of 10 objects matching:
[
  {{
    "topic": "Why Venus Spins Backwards",
    "formula": "question",
    "curiosity": 9,
    "novelty": 9,
    "visual_potential": 8,
    "niche_fit": 10,
    "total_score": 36,
    "specific_angle": "Planetary collision physics"
  }}
]
"""
        raw = self.llm.generate(prompt, json_mode=True)
        if not raw:
            return []

        try:
            # Extract JSON array
            start = raw.find("[")
            end = raw.rfind("]")
            if start != -1 and end != -1:
                items = json.loads(raw[start:end+1])
                candidates = []
                for item in items:
                    c = TopicCandidate(
                        topic=item["topic"].strip(),
                        formula=item.get("formula", "question"),
                        curiosity=int(item.get("curiosity", 8)),
                        novelty=int(item.get("novelty", 8)),
                        visual_potential=int(item.get("visual_potential", 8)),
                        niche_fit=int(item.get("niche_fit", 9)),
                        total_score=int(item.get("total_score", 33)),
                        specific_angle=item.get("specific_angle", ""),
                    )
                    candidates.append(c)
                return candidates
        except Exception as e:
            print(f"[Topic] Error parsing LLM topic candidates ({e})")

        return []

    def _generate_programmatic_candidates(self, niche: str) -> List[TopicCandidate]:
        """High-scoring programmatic candidates rotating all 5 formulas."""
        SEED_ANGLES: Dict[str, List[Dict[str, Any]]] = {
            "finance": [
                {"topic": "Why Wall Street Secretly Fears A Tuesday Crash", "formula": "question", "cur": 9, "nov": 8, "vis": 8, "fit": 10, "angle": "Algorithmic liquidity drain"},
                {"topic": "3 Classified Bank Vaults Buried Deep Under New York", "formula": "number_list", "cur": 9, "nov": 9, "vis": 10, "fit": 9, "angle": "Federal Reserve subterranean bedrock"},
                {"topic": "The Trillion Dollar Asset That Legally Cannot Be Sold", "formula": "contradiction", "cur": 10, "nov": 9, "vis": 8, "fit": 9, "angle": "Sovereign debt covenants"},
                {"topic": "The Secret Currency Code Hidden Inside Every Dollar Bill", "formula": "secret", "cur": 9, "nov": 8, "vis": 9, "fit": 10, "angle": "Security thread microscopic typography"},
                {"topic": "What Happens If Every Citizen Withdraws Cash On Monday", "formula": "what_happens_if", "cur": 10, "nov": 8, "vis": 9, "fit": 10, "angle": "Fractional reserve mathematical limits"},
                {"topic": "Why Billionaires Never Leave Cash In Savings Accounts", "formula": "question", "cur": 9, "nov": 7, "vis": 8, "fit": 9, "angle": "Asset depreciation mechanics"},
                {"topic": "4 Accidental Trades That Erased 500 Billion Dollars", "formula": "number_list", "cur": 9, "nov": 9, "vis": 9, "fit": 10, "angle": "Fat-finger algorithmic cascades"},
                {"topic": "The Man Who Broke The Bank of England In 4 Hours", "formula": "secret", "cur": 9, "nov": 8, "vis": 8, "fit": 9, "angle": "Black Wednesday currency arbitrage"},
                {"topic": "What Happens If The US National Debt Hits 50 Trillion", "formula": "what_happens_if", "cur": 8, "nov": 7, "vis": 8, "fit": 9, "angle": "Treasury yield curve inversion"},
                {"topic": "The Richest Company In History That You Never Heard Of", "formula": "contradiction", "cur": 9, "nov": 9, "vis": 8, "fit": 9, "angle": "Dutch East India Company market cap"},
            ],
            "tech": [
                {"topic": "Why AI Companies Are Building Bunkers Under Oceans", "formula": "question", "cur": 10, "nov": 9, "vis": 10, "fit": 10, "angle": "Subsea server pod thermodynamic cooling"},
                {"topic": "3 Microchips That Silently Run 90% of Global Satellites", "formula": "number_list", "cur": 9, "nov": 9, "vis": 9, "fit": 10, "angle": "Radiation-hardened silicon architecture"},
                {"topic": "The Self-Deleting Code Accidentally Discovered Inside GPT-4", "formula": "secret", "cur": 10, "nov": 10, "vis": 9, "fit": 9, "angle": "Latent space emergent pruning"},
                {"topic": "The Supercomputer That Freezes Itself To Prevent Melting", "formula": "contradiction", "cur": 9, "nov": 8, "vis": 10, "fit": 9, "angle": "Liquid nitrogen cryogenic throttling"},
                {"topic": "What Happens If A Solar Flare Knocks Out Global GPS For 1 Hour", "formula": "what_happens_if", "cur": 10, "nov": 9, "vis": 10, "fit": 10, "angle": "Synchronized telecom clock drift"},
                {"topic": "Why Modern Submarines Still Use 1980s Floppy Disks", "formula": "question", "cur": 9, "nov": 9, "vis": 9, "fit": 9, "angle": "Air-gapped legacy missile silo security"},
                {"topic": "5 Dark Web Servers Hidden In Arctic Military Svalbard", "formula": "number_list", "cur": 9, "nov": 8, "vis": 9, "fit": 9, "angle": "Permafrost data seed vaults"},
                {"topic": "The Quantum Algorithm That Breaks RSA Encryption In 3 Seconds", "formula": "secret", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Shor's algorithm fault-tolerant qubits"},
                {"topic": "What Happens When An AI Model Is Trained On Pure Silence", "formula": "what_happens_if", "cur": 9, "nov": 10, "vis": 8, "fit": 8, "angle": "Zero-input hallucination harmonics"},
                {"topic": "The Chip Inside Your Smartphone That Watches While Powered Off", "formula": "secret", "cur": 10, "nov": 8, "vis": 9, "fit": 10, "angle": "Ultra-low power coprocessor telemetry"},
            ],
            "space": [
                {"topic": "What Actually Lies Inside The Pillars Of Creation Nebula", "formula": "secret", "cur": 10, "nov": 9, "vis": 10, "fit": 10, "angle": "Eagle Nebula stellar nursery gas pillars"},
                {"topic": "What Happens When Andromeda Galaxy Collides With Milky Way", "formula": "what_happens_if", "cur": 10, "nov": 9, "vis": 10, "fit": 10, "angle": "Galactic merger and supermassive core dance"},
                {"topic": "Why James Webb's Carina Nebula Photo Shocked Astronomers", "formula": "question", "cur": 10, "nov": 9, "vis": 10, "fit": 10, "angle": "Infrared dust penetration revealing hidden newborn stars"},
                {"topic": "Crab Nebula: The 1000 Year Old Supernova Still Expanding Today", "formula": "contradiction", "cur": 9, "nov": 9, "vis": 10, "fit": 10, "angle": "Pulsar wind nebula spinning 30 times per second"},
                {"topic": "Why Venus Spins Completely Backwards Compared To Every Planet", "formula": "question", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Planetary retrograde tidal friction"},
                {"topic": "3 Horrifying Sounds Recorded Inside Jupiter's Atmosphere", "formula": "number_list", "cur": 10, "nov": 9, "vis": 10, "fit": 10, "angle": "Juno plasma wave acoustic conversion"},
                {"topic": "The Star That Is Older Than The Universe Itself", "formula": "contradiction", "cur": 10, "nov": 10, "vis": 9, "fit": 9, "angle": "Methuselah star HD 140283 subgiant age"},
                {"topic": "What Happens If Earth Crosses Paths With A Wandering Black Hole", "formula": "what_happens_if", "cur": 10, "nov": 8, "vis": 10, "fit": 10, "angle": "Spaghettification and orbital ejection"},
                {"topic": "3 Galaxies Larger Than Anything Scientists Thought Possible", "formula": "number_list", "cur": 10, "nov": 9, "vis": 10, "fit": 10, "angle": "Alcyoneus radio galaxy and IC 1101 scale"},
                {"topic": "The Secret Underground Ocean Inside Saturn's Tiny Moon", "formula": "secret", "cur": 9, "nov": 9, "vis": 10, "fit": 10, "angle": "Enceladus hydrothermal cryovolcanism"},
                {"topic": "What Happens In The Exact First Microsecond Of A Supernova", "formula": "what_happens_if", "cur": 9, "nov": 8, "vis": 10, "fit": 9, "angle": "Core collapse neutrino shockwave"},
                {"topic": "The Boomerang Nebula: The Coldest Natural Place In The Universe", "formula": "secret", "cur": 10, "nov": 9, "vis": 10, "fit": 10, "angle": "1 Kelvin adiabatic stellar wind expansion"},
            ],
            "mindset": [
                {"topic": "Why Waking Up At 5 AM Rewires Your Prefrontal Cortex", "formula": "question", "cur": 9, "nov": 8, "vis": 9, "fit": 10, "angle": "Cortisol awakening response circadian phase"},
                {"topic": "3 Brutal Ancient Stoic Tests Of Mental Toughness", "formula": "number_list", "cur": 9, "nov": 8, "vis": 8, "fit": 10, "angle": "Voluntary discomfort and premeditatio malorum"},
                {"topic": "The 20 Minute Rule That Cured Steve Jobs Of Cognitive Fatigue", "formula": "secret", "cur": 9, "nov": 8, "vis": 8, "fit": 9, "angle": "Walking meetings and default mode network"},
                {"topic": "The Monk Who Spent 40 Years Doing Literally Nothing", "formula": "contradiction", "cur": 9, "nov": 9, "vis": 8, "fit": 9, "angle": "Zazen sensory deprivation neuroplasticity"},
                {"topic": "What Happens To Your Dopamine After 7 Days Without Social Media", "formula": "what_happens_if", "cur": 10, "nov": 8, "vis": 9, "fit": 10, "angle": "D2 receptor upregulation and baseline reset"},
                {"topic": "Why The Most Successful People Wear The Same Shirt Everyday", "formula": "question", "cur": 8, "nov": 7, "vis": 7, "fit": 8, "angle": "Decision fatigue preservation"},
                {"topic": "4 Psychological Traps That Keep 99% Of People Broke", "formula": "number_list", "cur": 9, "nov": 7, "vis": 8, "fit": 9, "angle": "Hyperbolic discounting and lifestyle creep"},
                {"topic": "The Navy SEAL 40 Percent Rule For Overcoming Exhaustion", "formula": "secret", "cur": 9, "nov": 8, "vis": 9, "fit": 10, "angle": "Psychological reserve governor inhibition"},
                {"topic": "What Happens When You Stare At A Candle Flame For 10 Minutes", "formula": "what_happens_if", "cur": 9, "nov": 9, "vis": 9, "fit": 9, "angle": "Trataka ocular fixation alpha brainwaves"},
                {"topic": "Why High Performers Practice Negative Visualization Every Dawn", "formula": "question", "cur": 9, "nov": 8, "vis": 8, "fit": 9, "angle": "Adversity inoculation neurobiology"},
            ],
            "fitness": [
                {"topic": "Why Drinking Coffee When You Wake Up Is Ruining Your Energy", "formula": "question", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Cortisol blunting and adenosine crash"},
                {"topic": "3 Warning Signs Your Body Is Burning Muscle Instead Of Fat", "formula": "number_list", "cur": 9, "nov": 8, "vis": 9, "fit": 10, "angle": "Catabolic state markers and gluconeogenesis"},
                {"topic": "The 10-Second Morning Habit That Boosts Testosterone By 25%", "formula": "secret", "cur": 10, "nov": 9, "vis": 8, "fit": 10, "angle": "Cold exposure and luteinizing hormone"},
                {"topic": "The Marathon Runner Who Gained 20 Pounds Of Pure Fat", "formula": "contradiction", "cur": 9, "nov": 9, "vis": 8, "fit": 9, "angle": "Chronic aerobic stress and insulin resistance"},
                {"topic": "What Happens To Your Internal Organs During A 24-Hour Fast", "formula": "what_happens_if", "cur": 10, "nov": 8, "vis": 10, "fit": 10, "angle": "Autophagy and cellular cleanup kinetics"},
                {"topic": "Why Heavy Squats Trigger Instant Growth Hormone Release", "formula": "question", "cur": 9, "nov": 8, "vis": 9, "fit": 9, "angle": "Central nervous system recruitment threshold"},
                {"topic": "4 Common Foods That Silently Inflame Your Gut Lining", "formula": "number_list", "cur": 9, "nov": 7, "vis": 8, "fit": 10, "angle": "Seed oil oxidation and endotoxemia"},
                {"topic": "The Classified Olympic Breathing Technique For Instant Recovery", "formula": "secret", "cur": 9, "nov": 8, "vis": 8, "fit": 9, "angle": "Physiological sigh and vagal nerve tone"},
                {"topic": "What Happens If You Walk 10,000 Steps Every Single Day", "formula": "what_happens_if", "cur": 8, "nov": 7, "vis": 8, "fit": 10, "angle": "Non-exercise activity thermogenesis"},
                {"topic": "The Bodybuilder Who Stopped Lifting And Got Stronger", "formula": "contradiction", "cur": 9, "nov": 9, "vis": 8, "fit": 8, "angle": "Systemic deload and neural recovery"},
                {"topic": "Why Eating 30g Of Protein In 30 Minutes Explodes Fat Loss", "formula": "question", "cur": 10, "nov": 8, "vis": 9, "fit": 10, "angle": "Thermogenic effect and satiety signaling"},
                {"topic": "3 Deadliest Mistakes People Make During Intermittent Fasting", "formula": "number_list", "cur": 9, "nov": 8, "vis": 9, "fit": 10, "angle": "Electrolyte depletion and cortisol spike"},
                {"topic": "The 1 Drink That Melts Visceral Belly Fat While You Sleep", "formula": "secret", "cur": 10, "nov": 9, "vis": 8, "fit": 10, "angle": "Apple cider vinegar and AMPK activation"},
                {"topic": "The Vegetarian Athlete Who Outlifted World Champions", "formula": "contradiction", "cur": 9, "nov": 9, "vis": 9, "fit": 9, "angle": "Plant protein bioavailability kinetics"},
                {"topic": "What Happens When You Cut Sugar For Exactly 14 Days", "formula": "what_happens_if", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Insulin sensitivity and dopamine recalibration"},
                {"topic": "Why Skinny Hardgainers Fail To Gain Weight Even Eating 3000 Calories", "formula": "question", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Liquid calorie surplus and digestive enzyme assimilation"},
                {"topic": "3 Compound Exercises That Trigger 2x Faster Muscle Gain", "formula": "number_list", "cur": 10, "nov": 8, "vis": 10, "fit": 10, "angle": "Mechanical tension and multi-joint hypertrophy"},
                {"topic": "The 5-Minute Homemade Weight Gain Shake With 800 Clean Calories", "formula": "secret", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Oats banana peanut butter clean lean bulk"},
                {"topic": "Why Lifting Lighter Weights To Failure Builds Just As Much Muscle", "formula": "contradiction", "cur": 9, "nov": 9, "vis": 9, "fit": 10, "angle": "High-threshold motor unit recruitment"},
                {"topic": "What Happens To Your Heart Disease Risk If You Strength Train Weekly", "formula": "what_happens_if", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Vascular endothelial repair and blood pressure control"},
            ],
            "health": [
                {"topic": "Why Seed Oils Destroy Your Gut Microbiome In 48 Hours", "formula": "question", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Linoleic acid peroxidation"},
                {"topic": "3 Signs Your Liver Is Silently Begging For A Detox", "formula": "number_list", "cur": 10, "nov": 8, "vis": 9, "fit": 10, "angle": "Elevated ALT enzymes and bilirubin"},
                {"topic": "The Military 2-Minute Trick To Fall Asleep Anywhere", "formula": "secret", "cur": 10, "nov": 8, "vis": 8, "fit": 10, "angle": "Progressive muscular de-escalation"},
                {"topic": "The Doctor Who Injected Himself With Bacteria To Prove An Ulcer Cure", "formula": "contradiction", "cur": 10, "nov": 10, "vis": 8, "fit": 9, "angle": "Barry Marshall H. Pylori discovery"},
                {"topic": "What Happens To Your Brain When You Don't Sleep For 36 Hours", "formula": "what_happens_if", "cur": 10, "nov": 8, "vis": 10, "fit": 10, "angle": "Microglial synaptic pruning failure"},
                {"topic": "Why Drinking Ice Water Destroys Your Digestive Enzymes", "formula": "question", "cur": 9, "nov": 8, "vis": 8, "fit": 9, "angle": "Vagal vasoconstriction kinetics"},
                {"topic": "4 Daily Habits That Age Your Facial Skin 10 Years Faster", "formula": "number_list", "cur": 9, "nov": 7, "vis": 9, "fit": 10, "angle": "Advanced glycation end-products"},
                {"topic": "The Secret Mineral That 80% Of Adults Are Lacking", "formula": "secret", "cur": 9, "nov": 8, "vis": 8, "fit": 10, "angle": "Magnesium glycinate ATP synthesis"},
                {"topic": "What Happens If You Drink One Gallon Of Water Daily", "formula": "what_happens_if", "cur": 8, "nov": 7, "vis": 8, "fit": 10, "angle": "Hyponatremia vs renal filtration"},
                {"topic": "The 90-Year-Old Athlete With Arteries Of A 20-Year-Old", "formula": "contradiction", "cur": 9, "nov": 9, "vis": 8, "fit": 9, "angle": "Arterial elasticity and nitric oxide"},
                {"topic": "3 Silent Early Signs Of Type 2 Diabetes People Ignore For Years", "formula": "number_list", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Post-meal fatigue, acanthosis nigricans, insulin resistance"},
                {"topic": "How 15 Minutes Of Sunlight Prevents 5 Major Chronic Diseases", "formula": "question", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Vitamin D3 immune modulation and bone density"},
                {"topic": "The Japanese Disease Prevention Habit That Extends Lifespan By 10 Years", "formula": "secret", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Hara hachi bu cellular autophagy and polyphenol intake"},
                {"topic": "What Happens To Your Arteries When You Eat Garlic And Turmeric Daily", "formula": "what_happens_if", "cur": 10, "nov": 8, "vis": 9, "fit": 10, "angle": "Allicin vasodilation and curcumin anti-inflammatory action"},
                {"topic": "Why Underweight Adults Actually Face Higher Chronic Disease Risk", "formula": "contradiction", "cur": 9, "nov": 10, "vis": 8, "fit": 10, "angle": "Sarcopenia, bone loss, and immune deficiency"},
            ],
            "crime": [
                {"topic": "Why Not A Single Alarm Triggered During The Antwerp Diamond Heist", "formula": "question", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Infrared sensor insulation and lock simulation"},
                {"topic": "3 Classified Audio Tapes Left Behind Before Planes Vanished", "formula": "number_list", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Cockpit voice recorder anomalies"},
                {"topic": "The Bank Robber Who Stole Millions And Donated It All To Shelters", "formula": "contradiction", "cur": 10, "nov": 9, "vis": 8, "fit": 9, "angle": "Modern Robin Hood forensic profile"},
                {"topic": "The Unsolved Flannan Isles Mystery Where 3 Keepers Disappeared", "formula": "secret", "cur": 9, "nov": 9, "vis": 10, "fit": 9, "angle": "Locked lighthouse storm log anomaly"},
                {"topic": "What Happens When Forensics Finds Fingerprints From Two Different People", "formula": "what_happens_if", "cur": 9, "nov": 9, "vis": 8, "fit": 9, "angle": "Chimerism genetic forensic clash"},
                {"topic": "Why Cold War Spies Carried Hollowed-Out Mercury Dimes", "formula": "question", "cur": 9, "nov": 8, "vis": 9, "fit": 9, "angle": "Microdot concealment dead drops"},
                {"topic": "4 Unsolved Heists Where Thieves Left Behind Strange Notes", "formula": "number_list", "cur": 9, "nov": 8, "vis": 9, "fit": 9, "angle": "Psychological taunts in vault breaches"},
                {"topic": "The Classified Hotel Room In Zurich Kept Locked For 40 Years", "formula": "secret", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Espionage safehouse sealed inventory"},
                {"topic": "The Murder Solved By A Seed Trapped Inside A Car Radiator", "formula": "contradiction", "cur": 9, "nov": 9, "vis": 9, "fit": 9, "angle": "Forensic palynology and botany"},
                {"topic": "What Happens If A Smuggler Swallows A Class-A GPS Transmitter", "formula": "what_happens_if", "cur": 9, "nov": 8, "vis": 8, "fit": 8, "angle": "Customs signal triangulations"},
            ],
        }

        HINGLISH_FITNESS_ANGLES = [
            {"topic": "Subah Uthte Hi Paani Peene Ke 3 Magical Fayde", "formula": "number_list", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Metabolic hydration surge"},
            {"topic": "Subah Khali Pet Coffee Peena Band Karo Boss", "formula": "secret", "cur": 10, "nov": 9, "vis": 8, "fit": 10, "angle": "Cortisol blunting and afternoon crash"},
            {"topic": "14 Din Tak Sugar Band Karne Se Sharir Me Kya Hoga", "formula": "what_happens_if", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Insulin sensitivity and dopamine recalibration"},
            {"topic": "Pet Ki Ziddi Charbi Pighlane Ka No-Cardio Secret Rule", "formula": "secret", "cur": 10, "nov": 8, "vis": 9, "fit": 10, "angle": "Caloric deficit and 7 PM fasting rule"},
            {"topic": "Daily 4 Eggs Khane Se Kya Body Me Cholesterol Badhta Hai", "formula": "question", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Dietary vs blood serum cholesterol myths"},
            {"topic": "Raat Ko 2 Minute Me Gehri Neend Paane Ka Military Hack", "formula": "secret", "cur": 9, "nov": 8, "vis": 8, "fit": 10, "angle": "4-7-8 parasympathetic de-escalation"},
            {"topic": "Creatine Lene Ka Sahi Samay Aur Sabse Bada Myth", "formula": "question", "cur": 9, "nov": 8, "vis": 9, "fit": 10, "angle": "Cellular ATP saturation and hydration"},
            {"topic": "3 Warning Signs Ki Aapki Body Fat Nahi Muscle Burn Kar Rahi Hai", "formula": "number_list", "cur": 9, "nov": 8, "vis": 9, "fit": 10, "angle": "Catabolic breakdown and gluconeogenesis"},
            {"topic": "Khana Khane Ke Turant Baad Paani Peene Se Kya Hota Hai", "formula": "what_happens_if", "cur": 10, "nov": 8, "vis": 8, "fit": 10, "angle": "Gastric enzyme dilution physics"},
            {"topic": "Gym Me Heavy Squats Lagane Se Testosterone Kaise Badhta Hai", "formula": "question", "cur": 9, "nov": 8, "vis": 9, "fit": 10, "angle": "Central nervous system hormonal spike"},
            {"topic": "3 Desi Foods Jo Pet Ki Charbi Mom Ki Tarah Pighlate Hain", "formula": "number_list", "cur": 10, "nov": 9, "vis": 8, "fit": 10, "angle": "Thermogenic spices and gut microbiome"},
            {"topic": "Intermittent Fasting Me 90 Percent Log Ye Badi Galti Karte Hain", "formula": "contradiction", "cur": 10, "nov": 8, "vis": 9, "fit": 10, "angle": "Electrolyte depletion and cortisol spike"},
            {"topic": "Daily 10,000 Steps Chalne Se Body Me Kya Badalta Hai", "formula": "what_happens_if", "cur": 9, "nov": 8, "vis": 9, "fit": 10, "angle": "Non-exercise activity thermogenesis and longevity"},
            {"topic": "Dopamine Reset: 7 Din Phone Chhodne Se Dimaag Par Asar", "formula": "what_happens_if", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Neurotransmitter receptor sensitivity reset"},
            {"topic": "Soya Chunks Khane Se Estrogen Badhta Hai Ya Muscle", "formula": "question", "cur": 10, "nov": 9, "vis": 8, "fit": 10, "angle": "Phytoestrogens vs bioavailable plant protein"},
            {"topic": "Chai Ke Saath Paratha Khane Ki Aadat Kyun Hai Khatarnak", "formula": "question", "cur": 9, "nov": 9, "vis": 8, "fit": 10, "angle": "Tannins inhibiting iron absorption kinetics"},
            {"topic": "Subah 15 Minute Dhoop Lene Ke Hairan Karne Wale Fayde", "formula": "number_list", "cur": 9, "nov": 8, "vis": 9, "fit": 10, "angle": "Circadian retinal cues and Vitamin D3 synthesis"},
            {"topic": "Desk Par 8 Ghante Baithne Walo Ke Liye 3 Life-Saving Stretches", "formula": "number_list", "cur": 9, "nov": 8, "vis": 9, "fit": 10, "angle": "Hip flexor deactivation and glute amnesia"},
            {"topic": "Bina Gym Gaye Ghar Par Chest Aur Biceps Kaise Banaye", "formula": "question", "cur": 10, "nov": 8, "vis": 9, "fit": 10, "angle": "Calisthenics mechanical tension and progressive overload"},
            {"topic": "Raat Ko 7 Baje Ke Baad Khana Band Karne Se Kya Hoga", "formula": "what_happens_if", "cur": 10, "nov": 9, "vis": 8, "fit": 10, "angle": "Nighttime insulin clearance and growth hormone release"},
            {"topic": "Green Tea Peene Ka Sahi Tarika Aur Fat Loss Truth", "formula": "secret", "cur": 9, "nov": 8, "vis": 8, "fit": 10, "angle": "EGCG bioavailability and metabolism boost"},
            {"topic": "Ashwagandha Lene Se Cortisol Stress Kitna Kam Hota Hai", "formula": "question", "cur": 9, "nov": 8, "vis": 8, "fit": 10, "angle": "Adaptogenic adrenal axis stabilization"},
            {"topic": "Khana Khane Ke Baad 100 Kadam Chalne Ka Chamatkar", "formula": "secret", "cur": 9, "nov": 9, "vis": 8, "fit": 10, "angle": "Postprandial glucose uptake without insulin spike"},
            {"topic": "Cold Shower Lene Se Immune System Aur Energy Par Asar", "formula": "what_happens_if", "cur": 10, "nov": 8, "vis": 9, "fit": 10, "angle": "Norepinephrine release and brown fat thermogenesis"},
            {"topic": "Desi Ghee Khane Se Vajan Badhta Hai Ya Kam Hota Hai", "formula": "contradiction", "cur": 10, "nov": 9, "vis": 8, "fit": 10, "angle": "Butyric acid gut healing and fat soluble vitamins"},
            {"topic": "Kharate Rokne Aur Oxygen Badhane Ka 1 Simple Tongue Exercise", "formula": "secret", "cur": 9, "nov": 9, "vis": 8, "fit": 10, "angle": "Myofunctional airway resistance dilation"},
            {"topic": "Post Workout Meal Me Kya Khaye Turant Muscle Recovery Ke Liye", "formula": "question", "cur": 9, "nov": 8, "vis": 9, "fit": 10, "angle": "Glycogen replenishment and anabolic window"},
            {"topic": "Apple Cider Vinegar Peene Ka Sahi Tarika Aur Timing", "formula": "secret", "cur": 9, "nov": 8, "vis": 8, "fit": 10, "angle": "Acetic acid enzyme activation and glycemic control"},
            {"topic": "Back Pain Aur Slip Disc Se Bachne Ka 1 Daily Habit", "formula": "secret", "cur": 9, "nov": 8, "vis": 9, "fit": 10, "angle": "Lumbar spine decompression and core brace"},
            {"topic": "Haldi Aur Kaali Mirch Ka Combination Kyun Hai Superpower", "formula": "question", "cur": 9, "nov": 9, "vis": 8, "fit": 10, "angle": "Piperine boosting curcumin absorption by 2000 percent"},
            {"topic": "Belly Bloating Aur Gas Khatam Karne Ka 2 Minute Trick", "formula": "secret", "cur": 10, "nov": 8, "vis": 8, "fit": 10, "angle": "Abdominal wall relaxation and digestive peristalsis"},
            {"topic": "1 Mahine Tak Processed Fast Food Na Khaye To Kya Hoga", "formula": "what_happens_if", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Systemic inflammation drop and arterial recovery"},
            {"topic": "High Protein Breakfast Khane Se Pure Din Craving Kyun Nahi Hoti", "formula": "question", "cur": 9, "nov": 8, "vis": 9, "fit": 10, "angle": "Peptide YY and ghrelin suppression kinetics"},
            {"topic": "Daily 2 Banana Khane Se Blood Pressure Aur Stamina Par Asar", "formula": "what_happens_if", "cur": 9, "nov": 8, "vis": 8, "fit": 10, "angle": "Potassium sodium balance and natural endurance fuel"},
            {"topic": "Dahi Aur Chaas Khane Ka Sahi Samay Aur Gut Health Secrets", "formula": "secret", "cur": 9, "nov": 8, "vis": 8, "fit": 10, "angle": "Lactobacillus probiotics colonization timing"},
            {"topic": "Weak Metabolism Ko Fast Machine Banane Ke 3 Tarike", "formula": "number_list", "cur": 10, "nov": 8, "vis": 9, "fit": 10, "angle": "Thyroid activation and thermic effect of food"},
            {"topic": "Forward Head Posture Aur Text Neck Theek Karne Ka Tarika", "formula": "question", "cur": 9, "nov": 8, "vis": 9, "fit": 10, "angle": "Deep cervical flexor recruitment exercises"},
            {"topic": "Peanut Butter Khate Waqt Ye 2 Badi Galtiyan Mat Karna", "formula": "contradiction", "cur": 9, "nov": 8, "vis": 8, "fit": 10, "angle": "Hydrogenated vegetable oil and portion control"},
            {"topic": "Liver Ko Naturally Detox Aur Clean Karne Wale 3 Powerful Foods", "formula": "number_list", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Glutathione production and hepatic cleansing"},
            {"topic": "Raat Me Baar Baar Aankh Khulna Kis Vitamin Ki Kami Hai", "formula": "question", "cur": 10, "nov": 9, "vis": 8, "fit": 10, "angle": "Magnesium and Vitamin D sleep architecture disruption"},
            {"topic": "Whey Protein Se Kidney Damage Hoti Hai Ya Sirf Myth Hai", "formula": "contradiction", "cur": 10, "nov": 9, "vis": 8, "fit": 10, "angle": "Glomerular filtration rate in healthy athletic bodies"},
            {"topic": "Khade Hokar Paani Peene Se Ghutno Me Dard Hota Hai Kya", "formula": "question", "cur": 10, "nov": 8, "vis": 8, "fit": 10, "angle": "Esophageal sphincter velocity and joint fluid truth"},
            {"topic": "Bodybuilding Me Salt Ya Namak Kam Karne Ka Bada Khatra", "formula": "contradiction", "cur": 9, "nov": 9, "vis": 8, "fit": 10, "angle": "Sodium potassium pump and muscle contraction cramps"},
            {"topic": "Jeera Water Peene Se Belly Fat Kitna Fast Pighalta Hai", "formula": "question", "cur": 9, "nov": 8, "vis": 8, "fit": 10, "angle": "Cuminaldehyde and thermogenic digestive rate"},
            {"topic": "Hair Fall Aur Baldness Rokne Ke Liye 3 Essential Nutrients", "formula": "number_list", "cur": 10, "nov": 8, "vis": 9, "fit": 10, "angle": "Biotin, iron ferritin, and DHT follicular sensitivity"},
            {"topic": "Testosterone Naturally Boost Karne Wale 3 Powerful Superfoods", "formula": "number_list", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Zinc, boron, and saturated healthy fats"},
            {"topic": "Morning Walk Vs Evening Workout: Kaun Sa Hai Zyada Fayedemand", "formula": "question", "cur": 9, "nov": 8, "vis": 9, "fit": 10, "angle": "Core body temperature and athletic power peaks"},
            {"topic": "Shilajit Ka Asli Sach Aur Istemal Karne Ka Sahi Tarika", "formula": "secret", "cur": 10, "nov": 9, "vis": 8, "fit": 10, "angle": "Fulvic acid cellular mineral transport and authenticity"},
            {"topic": "Magnesium Ki Kami Ke 4 Lakshan Jo 80 Percent Log Ignore Karte Hain", "formula": "number_list", "cur": 10, "nov": 8, "vis": 9, "fit": 10, "angle": "Muscle twitches, anxiety, and ATP synthesis deficit"},
            {"topic": "Deadlift Lagate Waqt Lower Back Ko Safe Rakhne Ka Master Rule", "formula": "secret", "cur": 9, "nov": 8, "vis": 9, "fit": 10, "angle": "Intra-abdominal pressure and lat engagement"},
            {"topic": "Chia Seeds Aur Flax Seeds Khane Ka Sahi Tarika", "formula": "secret", "cur": 9, "nov": 8, "vis": 8, "fit": 10, "angle": "Soluble mucilage fiber and omega 3 grinding rule"},
            # Weight Gain & Healthy Bulking
            {"topic": "Patle Logon Ke Liye Healthy Weight Gain Karne Ka 3-Step Formula", "formula": "number_list", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Caloric surplus, liquid calories, and strength training"},
            {"topic": "Weight Gain Shake: 800 Calories Wala Desi Homemade Mass Gainer", "formula": "secret", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Oats, banana, peanut butter, and dates without sugar"},
            {"topic": "Zyada Khane Ke Baad Bhi Aapka Weight Gain Kyun Nahi Ho Raha", "formula": "question", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Poor gut absorption, NEAT burn, and missing protein"},
            {"topic": "Dirty Bulk Vs Lean Bulk: Pet Nahi Sirf Muscle Weight Gain Kaise Karein", "formula": "contradiction", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "300-calorie clean surplus for lean tissue growth"},
            {"topic": "30 Din Rozana Kela Aur Doodh Khane Se Weight Gain Par Asar", "formula": "what_happens_if", "cur": 10, "nov": 8, "vis": 9, "fit": 10, "angle": "Glycogen replenishment and healthy potassium-rich mass"},
            # Muscle Gain & Hypertrophy
            {"topic": "Pure Vegetarian Diet Se Tezi Se Muscle Gain Karne Ke 4 Foods", "formula": "number_list", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Paneer, soya chunks, moong dal, and whey amino completeness"},
            {"topic": "Gym Jaakar Bhi Muscle Gain Nahi Ho Raha To Ye 3 Galtiyan Band Karo", "formula": "contradiction", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Junk volume, under-sleeping, and low progressive overload"},
            {"topic": "Muscle Gain Ke Liye Din Me Kitna Protein Lena Jaruri Hai", "formula": "question", "cur": 10, "nov": 8, "vis": 9, "fit": 10, "angle": "1.6g to 2.2g per kg leucine threshold and MPS timing"},
            {"topic": "Neend Puri Na Hone Se Muscle Gain Kyun Ruk Jata Hai", "formula": "question", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Testosterone drop, elevated cortisol, and myofibrillar repair"},
            {"topic": "Skinny Fat Body Ko Muscular Physique Me Badalne Ka Master Plan", "formula": "secret", "cur": 10, "nov": 9, "vis": 10, "fit": 10, "angle": "Body recomposition with resistance training and protein"},
            # Disease Prevention & Long-Term Health
            {"topic": "Diabetes Se Hamesha Bachne Ke Liye Khane Ka Ye 1 Order Rule Follow Karo", "formula": "secret", "cur": 10, "nov": 10, "vis": 9, "fit": 10, "angle": "Fiber first, protein second, carbs last to blunt glucose spike"},
            {"topic": "Heart Attack Aur Artery Blockage Rokne Wale 3 Natural Habits", "formula": "number_list", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Omega-3, nitric oxide greens, and Zone-2 cardio"},
            {"topic": "Fatty Liver Ko Bina Dawai Reverse Karne Ke 3 Daily Habits", "formula": "number_list", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Fructose elimination, black coffee polyphenols, and walking"},
            {"topic": "High Blood Pressure Naturally Control Karne Ka 5-Minute Breathing Hack", "formula": "secret", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Slow nasal cadence and potassium-rich diet"},
            {"topic": "Disease Prevention: Roz 15 Minute Dhoop Aur Walk 10 Bimariyan Dur Rakhti Hai", "formula": "what_happens_if", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Vitamin D3 immune activation and cardiovascular longevity"},
            {"topic": "Joint Pain Aur Arthritis Se Bachne Ke Liye 3 Anti-Inflammatory Foods", "formula": "number_list", "cur": 9, "nov": 9, "vis": 9, "fit": 10, "angle": "Turmeric curcumin, omega-3, and collagen synthesis"},
            {"topic": "Vitamin B12 Aur D3 Ki Kami Se Kaun Si 4 Gambhir Bimariyan Hoti Hain", "formula": "question", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Nerve damage, chronic fatigue, and weak bone prevention"},
            {"topic": "Immune System Ko Rock-Solid Banane Ka Morning Kadha Aur Habit", "formula": "secret", "cur": 9, "nov": 8, "vis": 9, "fit": 10, "angle": "Ginger, tulsi, turmeric, and Vitamin C antioxidant defense"},
        ]

        HINGLISH_SPACE_ANGLES = [
            {"topic": "Pillars Of Creation Nebula Ke Andar Kya Chhupa Hai", "formula": "secret", "cur": 10, "nov": 9, "vis": 10, "fit": 10, "angle": "Eagle Nebula stellar nursery gas pillars and JWST infrared view"},
            {"topic": "Andromeda Galaxy Jab Milky Way Se Takrayegi To Kya Hoga", "formula": "what_happens_if", "cur": 10, "nov": 9, "vis": 10, "fit": 10, "angle": "4.5 billion year galactic collision and gravitational dance"},
            {"topic": "Carina Nebula Ki James Webb Photo Ne Scientists Ko Kyun Hila Diya", "formula": "question", "cur": 10, "nov": 9, "vis": 10, "fit": 10, "angle": "Cosmic Cliffs hidden protostars revealed by NIRCam"},
            {"topic": "Crab Nebula: 1000 Saal Purane Supernova Explosion Ka Zinda Saboot", "formula": "contradiction", "cur": 10, "nov": 9, "vis": 10, "fit": 10, "angle": "Spinning pulsar core powering a glowing supernova remnant"},
            {"topic": "Black Hole Ke Event Horizon Ke Andar Jaane Par Time Kyun Ruk Jata Hai", "formula": "question", "cur": 10, "nov": 9, "vis": 10, "fit": 10, "angle": "Gravitational time dilation and spaghettification"},
            {"topic": "Space Ki Sabse Badi Galaxy Jo Hamari Milky Way Se 100 Guna Badi Hai", "formula": "secret", "cur": 10, "nov": 9, "vis": 10, "fit": 10, "angle": "IC 1101 and Alcyoneus giant elliptical radio galaxy"},
            {"topic": "Orion Nebula: Space Ki Wo Factory Jahan Har Roz Naye Tare Bante Hain", "formula": "secret", "cur": 9, "nov": 9, "vis": 10, "fit": 10, "angle": "Trapezium cluster and protoplanetary disks visible from Earth"},
            {"topic": "Neutron Star Ka Ek Chammach Matter Mount Everest Se Zyada Bhari Kyun Hai", "formula": "question", "cur": 10, "nov": 9, "vis": 10, "fit": 10, "angle": "Degenerate neutron density after core-collapse supernova"},
            {"topic": "Boomerang Nebula: Universe Ki Sabse Thandi Jagah Jahan Temp -272 Degree Hai", "formula": "contradiction", "cur": 10, "nov": 10, "vis": 10, "fit": 10, "angle": "Adiabatic stellar outflow colder than cosmic microwave background"},
            {"topic": "3 Aise Nebulae Jinhe James Webb Telescope Ne Sabse Khubsurat Dikhaya", "formula": "number_list", "cur": 10, "nov": 9, "vis": 10, "fit": 10, "angle": "Southern Ring, Carina, and Tarantula Nebula comparisons"},
            {"topic": "Rogue Black Holes Jo Hamari Milky Way Galaxy Me Chupke Se Ghoom Rahe Hain", "formula": "what_happens_if", "cur": 10, "nov": 9, "vis": 10, "fit": 10, "angle": "Isolated stellar-mass black holes detected via microlensing"},
            {"topic": "Sombrero Galaxy Aur Whirlpool Galaxy Ke Beech Ka Sabse Bada Mystery", "formula": "secret", "cur": 9, "nov": 9, "vis": 10, "fit": 10, "angle": "Dust lane ring structure and spiral density waves"},
            {"topic": "Quasar: Universe Ka Sabse Chamakdar Object Jo Ek Puri Galaxy Se Tez Chamakta Hai", "formula": "contradiction", "cur": 10, "nov": 9, "vis": 10, "fit": 10, "angle": "Active galactic nucleus relativistic jets"},
            {"topic": "Saturn Ke Rings 100 Million Saal Baad Hamesha Ke Liye Gayab Kyun Ho Jayenge", "formula": "question", "cur": 9, "nov": 9, "vis": 10, "fit": 10, "angle": "Ring rain magnetic ice depletion"},
        ]

        lang = getattr(self.config.channel, "language", "en")
        if lang == "hinglish" and niche in ["fitness", "health", "diet"]:
            niche_list = HINGLISH_FITNESS_ANGLES
        elif lang == "hinglish" and niche == "space":
            niche_list = HINGLISH_SPACE_ANGLES
        elif niche == "diet":
            niche_list = SEED_ANGLES["fitness"] + SEED_ANGLES["health"]
        else:
            niche_list = SEED_ANGLES.get(niche, SEED_ANGLES["space"])
        candidates = []
        for item in niche_list:
            total = item["cur"] + item["nov"] + item["vis"] + item["fit"]
            candidates.append(
                TopicCandidate(
                    topic=item["topic"],
                    formula=item["formula"],
                    curiosity=item["cur"],
                    novelty=item["nov"],
                    visual_potential=item["vis"],
                    niche_fit=item["fit"],
                    total_score=total,
                    specific_angle=item["angle"],
                )
            )
        return candidates
