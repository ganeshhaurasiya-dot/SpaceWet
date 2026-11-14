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

    def is_repeat_or_paraphrase(self, topic: str) -> bool:
        """
        Skill 1: Never repeat a topic or close paraphrase.
        Checks normalized word overlap and similarity.
        """
        words_new = set(re.findall(r"\w+", topic.lower()))
        stopwords = {"the", "a", "an", "why", "how", "what", "is", "of", "and", "in", "to", "for", "that"}
        core_new = words_new - stopwords

        for item in self.history.get("topics", []):
            prev_topic = item.get("topic", "")
            if prev_topic.lower() == topic.lower():
                return True
            words_prev = set(re.findall(r"\w+", prev_topic.lower()))
            core_prev = words_prev - stopwords
            if core_new and core_prev:
                jaccard = len(core_new & core_prev) / len(core_new | core_prev)
                if jaccard > 0.65:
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
        Skill 1: Generate 10 candidate ideas, score each 1-10 on:
        curiosity, novelty, visual potential, and niche fit. Pick the highest.
        """
        niche = (niche or self.config.channel.niche).lower()

        # Try LLM generation first
        candidates = self._generate_with_llm(niche)

        # Fallback to smart algorithmic generation if LLM fails or is unavailable
        if not candidates or len(candidates) < 5:
            candidates = self._generate_programmatic_candidates(niche)

        # Filter out duplicates or paraphrases
        fresh_candidates = [c for c in candidates if not self.is_repeat_or_paraphrase(c.topic)]
        if not fresh_candidates:
            fresh_candidates = candidates

        # Sort by total score descending
        fresh_candidates.sort(key=lambda c: c.total_score, reverse=True)
        winner = fresh_candidates[0]

        # Record winner
        self.record_topic(winner.topic, niche, winner.total_score, winner.formula)

        return winner, fresh_candidates

    def _generate_with_llm(self, niche: str) -> List[TopicCandidate]:
        lang = getattr(self.config.channel, "language", "en")
        lang_note = ""
        if lang == "hinglish":
            lang_note = "\n5. Write all topics in natural, viral ROMAN HINGLISH (Hindi + English mix in Roman Latin alphabet, e.g. 'Subah Khali Pet Coffee Peena Band Karo Boss', '14 Din Tak Sugar Chhodne Se Kya Hoga')."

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
4. Calculate total_score = curiosity + novelty + visual_potential + niche_fit (max 40).{lang_note}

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
                {"topic": "Why Venus Spins Completely Backwards Compared To Every Planet", "formula": "question", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "Planetary retrograde tidal friction"},
                {"topic": "3 Horrifying Sounds Recorded Inside Jupiter's Atmosphere", "formula": "number_list", "cur": 10, "nov": 9, "vis": 10, "fit": 10, "angle": "Juno plasma wave acoustic conversion"},
                {"topic": "The Star That Is Older Than The Universe Itself", "formula": "contradiction", "cur": 10, "nov": 10, "vis": 9, "fit": 9, "angle": "Methuselah star HD 140283 subgiant age"},
                {"topic": "The Classified Radio Signal From Proxima Centauri That Repeated", "formula": "secret", "cur": 10, "nov": 9, "vis": 9, "fit": 10, "angle": "BLC1 narrowband frequency shift"},
                {"topic": "What Happens If Earth Crosses Paths With A Wandering Black Hole", "formula": "what_happens_if", "cur": 10, "nov": 8, "vis": 10, "fit": 10, "angle": "Spaghettification and orbital ejection"},
                {"topic": "Why Astronaut Helmets Are Coated In Real Pure Gold", "formula": "question", "cur": 9, "nov": 8, "vis": 10, "fit": 9, "angle": "Infrared thermal reflection physics"},
                {"topic": "4 Dead Spacecraft Currently Drifting Beyond The Solar System", "formula": "number_list", "cur": 9, "nov": 8, "vis": 9, "fit": 9, "angle": "Voyager and Pioneer interstellar vectors"},
                {"topic": "The Secret Underground Ocean Inside Saturn's Tiny Moon", "formula": "secret", "cur": 9, "nov": 9, "vis": 10, "fit": 10, "angle": "Enceladus hydrothermal cryovolcanism"},
                {"topic": "What Happens In The Exact First Microsecond Of A Supernova", "formula": "what_happens_if", "cur": 9, "nov": 8, "vis": 10, "fit": 9, "angle": "Core collapse neutrino shockwave"},
                {"topic": "The Coldest Place In The Universe Built Inside A Lab In Italy", "formula": "contradiction", "cur": 9, "nov": 9, "vis": 9, "fit": 9, "angle": "CUORE cryogenic copper chamber"},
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
        ]

        lang = getattr(self.config.channel, "language", "en")
        if lang == "hinglish" and niche in ["fitness", "health", "diet"]:
            niche_list = HINGLISH_FITNESS_ANGLES
        else:
            niche_list = SEED_ANGLES.get(niche, SEED_ANGLES["finance"])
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
