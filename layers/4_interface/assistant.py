import logging
import asyncio
import time
import os
import sys
import importlib.util

logger = logging.getLogger("aios.interface.assistant")

# ── Dynamic loader for numeric-prefixed dirs ──
_ROOT = os.path.dirname(os.path.abspath(__file__))
_PROJECT = os.path.abspath(os.path.join(_ROOT, "..", ".."))

def _load(name, rel_path):
    full = os.path.join(_PROJECT, rel_path.replace("/", os.sep))
    spec = importlib.util.spec_from_file_location(name, full)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class ProactiveAssistant:
    """
    The "Personality" layer of AIOS (Layer 4).

    This is what makes the OS feel alive. Instead of passively waiting
    for commands, the ProactiveAssistant:

    1. Monitors the environment and offers help before you ask.
    2. Learns your daily patterns and suggests automations.
    3. Explains what it's doing and why.
    4. Adapts its communication style to your mood.
    5. Handles progressive autonomy — starts cautious, gains trust.
    """

    def __init__(self, context):
        self.context = context
        self.knowledge = context.knowledge
        self.autonomy_level = 0  # 0=ask everything, 5=fully autonomous
        self.trust_scores = {}   # action -> trust level (0-1)

    async def on_user_message(self, text: str) -> dict:
        self.context.add_turn("user", text)
        intent = self.context.detect_user_intent(text)
        logger.info(f"[ASSISTANT] Intent: {intent}")

        if intent["fast_path"]:
            return await self._handle_fast_path(intent, text)
        if intent["intent"] == "learning":
            return await self._handle_learning(text)
        return await self._handle_with_llm(text)

    async def on_hardware_event(self, event: dict):
        device = event.get("device_class", "Unknown Device")
        action = event.get("action", "detected")

        if action == "add":
            message = f"I've detected a new {device}. I'm configuring it now..."
            self.knowledge.learn_fact("environment", "has_device", device)
        elif action == "remove":
            message = f"The {device} was disconnected. I've updated my hardware map."
        else:
            message = f"Hardware event: {device} ({action})"

        self.context.update_environment(f"device_{event.get('vid', 'x')}", device)
        logger.info(f"[ASSISTANT] {message}")
        return {"speech": message, "action": action}

    async def on_idle_tick(self):
        suggestions = self.knowledge.get_suggestions(
            self.context.time_context.get("period", "")
        )
        for suggestion in suggestions:
            action = suggestion["action"]
            count = suggestion["seen_count"]

            if count >= 5 and action not in self.trust_scores:
                logger.info(f"[PROACTIVE] Suggesting: '{action}' (seen {count} times)")
                return {
                    "speech": f"I noticed you often {action} around this time. "
                              f"Would you like me to do that automatically from now on?",
                    "proposed_automation": action,
                }
            elif self.trust_scores.get(action, 0) >= 0.8:
                logger.info(f"[PROACTIVE] Auto-executing trusted action: '{action}'")
                return {
                    "speech": f"Running your usual routine: {action}",
                    "auto_executed": True, "action": action,
                }
        return None

    async def on_user_feedback(self, action: str, feedback: str):
        if feedback == "approve":
            self.trust_scores[action] = min(self.trust_scores.get(action, 0) + 0.3, 1.0)
            self.knowledge.learn_fact("user", "trusts_action", action, confidence=0.9)
            logger.info(f"[TRUST] Action '{action}' trust -> {self.trust_scores[action]}")
        elif feedback == "reject":
            self.trust_scores[action] = max(self.trust_scores.get(action, 0.5) - 0.3, 0)
            logger.info(f"[TRUST] Action '{action}' trust -> {self.trust_scores[action]}")

        if self.trust_scores:
            avg_trust = sum(self.trust_scores.values()) / len(self.trust_scores)
            self.autonomy_level = int(avg_trust * 5)
            logger.info(f"[AUTONOMY] Level updated to {self.autonomy_level}/5")

    async def _handle_fast_path(self, intent, text):
        routes = {
            "hardware_control": "On it.",
            "status_query": "Let me check...",
            "automation": "I'll set that up.",
            "driver_request": "Scanning hardware buses...",
        }
        return {"route": intent["intent"], "text": text,
                "speech": routes.get(intent["intent"], "Processing...")}

    async def _handle_learning(self, text):
        return {"speech": "Got it. I'll remember that.", "learned": True}

    async def _handle_with_llm(self, text):
        system_prompt = self.context.build_system_prompt()
        return {"route": "llm", "system_prompt": system_prompt, "text": text}
