import logging
import asyncio
import time
from collections import defaultdict
from aios.layers.layer2_cognition.memory.knowledge_graph import KnowledgeGraph

logger = logging.getLogger("aios.cognition.context")


class ContextEngine:
    """
    The "Situational Awareness" layer of AIOS.

    Unlike a simple chatbot that forgets everything after each turn, AIOS maintains
    a rolling context window that fuses:
    - What the user just said (Working Memory)
    - What the user usually does at this time (Behavioral Patterns)
    - What hardware is currently connected (Environment State)
    - What failed recently (Error Recovery Context)

    This context is injected into every LLM call so the model
    always has the full picture.
    """

    def __init__(self):
        self.knowledge = KnowledgeGraph()
        self.working_memory = []          # last N turns
        self.environment_state = {}       # live hardware + system status
        self.user_intent_history = []     # what the user has been doing
        self.emotional_state = "neutral"  # detected from speech patterns
        self.time_context = {}

    def build_system_prompt(self) -> str:
        """
        Generates a dynamic system prompt for the LLM that changes
        based on what the OS currently knows. This is how AIOS
        becomes "intelligent" — it gives the LLM perfect context.
        """
        self._update_time_context()

        # 1. Recall user preferences
        preferences = self.knowledge.recall("user", "prefers")
        pref_text = ", ".join([p["object"] for p in preferences]) if preferences else "none learned yet"

        # 2. Recall known skills
        skills = self.knowledge.recall("user", "frequently_does")
        skill_text = ", ".join([s["object"] for s in skills]) if skills else "still learning"

        # 3. Get proactive suggestions
        suggestions = self.knowledge.get_suggestions(self.time_context.get("period", ""))

        # 4. Hardware state
        hw_summary = self._summarize_hardware()

        # 5. Recent errors
        recent_errors = [m for m in self.working_memory if isinstance(m, dict) and m.get("role") == "error"]

        prompt = f"""You are AIOS, an Autonomous Intelligence Operating System running on NVIDIA Jetson hardware.
You are not a chatbot. You are the intelligence layer of a real physical computing device.

CURRENT CONTEXT:
- Time: {self.time_context.get('readable', 'unknown')}
- Day period: {self.time_context.get('period', 'unknown')}
- User mood (estimated): {self.emotional_state}
- Connected hardware: {hw_summary}
- User preferences: {pref_text}
- User's typical activities: {skill_text}
- Recent errors: {len(recent_errors)}

BEHAVIORAL RULES:
1. Be proactive. If you notice a pattern, suggest an automation.
2. If hardware is connected but unused, ask if the user wants you to integrate it.
3. If a task fails, explain WHY and propose a fix. Don't just say "error."
4. Remember everything. The user should never have to repeat themselves.
5. Speak concisely. You are running on limited hardware — every token counts.
6. When uncertain, ask. When confident, act.
"""
        if suggestions:
            prompt += f"\nPROACTIVE SUGGESTIONS (patterns you've learned):\n"
            for s in suggestions:
                prompt += f"  - User often does '{s['action']}' in this context ({s['seen_count']}x seen)\n"

        return prompt

    def add_turn(self, role: str, content: str):
        """Adds a conversation turn and extracts implicit knowledge."""
        self.working_memory.append({"role": role, "content": content, "time": time.time()})

        # Keep only last 20 turns in working memory
        if len(self.working_memory) > 20:
            self.working_memory = self.working_memory[-20:]

        # Learn from user turns
        if role == "user":
            self._extract_implicit_knowledge(content)

    def update_environment(self, key: str, value):
        """Called by HAL/Perception when hardware state changes."""
        self.environment_state[key] = value
        logger.info(f"[CONTEXT] Environment updated: {key} = {value}")

    def detect_user_intent(self, text: str) -> dict:
        """
        Classifies the user's intent before sending to the LLM.
        This allows fast-path routing (e.g., "turn off the light"
        doesn't need the full LLM — it can be routed directly to GPIO).
        """
        text_lower = text.lower()

        # Fast-path intents (no LLM needed)
        fast_paths = {
            "hardware_control": ["turn on", "turn off", "switch", "toggle", "set gpio", "set pin"],
            "status_query": ["what is", "show me", "status of", "how much", "temperature"],
            "automation": ["every day", "every morning", "schedule", "automate", "remind me"],
            "learning": ["remember that", "i prefer", "always do", "don't forget"],
            "driver_request": ["connect", "install driver", "new device", "plug in"],
        }

        for intent, keywords in fast_paths.items():
            if any(kw in text_lower for kw in keywords):
                return {"intent": intent, "confidence": 0.8, "fast_path": True}

        return {"intent": "general", "confidence": 0.5, "fast_path": False}

    def _extract_implicit_knowledge(self, text: str):
        """
        Learns passively from what the user says.
        "I always check the temperature in the morning"
        -> learn_pattern("morning", "check_temperature")
        -> learn_fact("user", "frequently_does", "check_temperature")
        """
        text_lower = text.lower()

        # Preference extraction
        preference_markers = ["i like", "i prefer", "i want", "i always", "i usually"]
        for marker in preference_markers:
            if marker in text_lower:
                pref = text_lower.split(marker, 1)[1].strip()[:50]
                self.knowledge.learn_fact("user", "prefers", pref, confidence=0.6)

        # Pattern detection
        time_markers = {
            "every morning": "morning",
            "every evening": "evening",
            "every day": "daily",
            "every night": "night",
            "when i wake up": "morning",
        }
        for marker, trigger in time_markers.items():
            if marker in text_lower:
                action = text_lower.replace(marker, "").strip()[:80]
                self.knowledge.learn_pattern(trigger, action)

    def _update_time_context(self):
        now = time.localtime()
        hour = now.tm_hour
        if 5 <= hour < 12:
            period = "morning"
        elif 12 <= hour < 17:
            period = "afternoon"
        elif 17 <= hour < 21:
            period = "evening"
        else:
            period = "night"

        self.time_context = {
            "hour": hour,
            "period": period,
            "weekday": now.tm_wday < 5,
            "readable": time.strftime("%Y-%m-%d %H:%M", now),
        }

    def _summarize_hardware(self) -> str:
        if not self.environment_state:
            return "No devices detected yet"
        parts = []
        for k, v in self.environment_state.items():
            parts.append(f"{k}: {v}")
        return "; ".join(parts)
