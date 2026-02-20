import logging
import asyncio
import time
from aios.layers.layer2_cognition.memory.knowledge_graph import KnowledgeGraph
from aios.layers.layer2_cognition.agent.context_engine import ContextEngine

logger = logging.getLogger("aios.interface.assistant")


class ProactiveAssistant:
    """
    The "Personality" layer of AIOS (Layer 4).

    This is what makes the OS feel alive. Instead of passively waiting
    for commands, the ProactiveAssistant:

    1. Monitors the environment and offers help before you ask.
    2. Learns your daily patterns and suggests automations.
    3. Explains what it's doing and why. ("I noticed your sensor ...")
    4. Adapts its communication style to your mood.
    5. Handles progressive autonomy — starts cautious, gains trust.
    """

    def __init__(self, context: ContextEngine):
        self.context = context
        self.knowledge = context.knowledge
        self.autonomy_level = 0  # 0=ask everything, 5=fully autonomous
        self.trust_scores = {}   # action -> trust level (0-1)

    async def on_user_message(self, text: str) -> dict:
        """
        Main entry point when user speaks or types.
        Routes to fast-path or full LLM based on intent classification.
        """
        self.context.add_turn("user", text)

        # 1. Classify intent
        intent = self.context.detect_user_intent(text)
        logger.info(f"[ASSISTANT] Intent: {intent}")

        # 2. Fast-path execution (no LLM needed)
        if intent["fast_path"]:
            return await self._handle_fast_path(intent, text)

        # 3. Learning from implicit statements
        if intent["intent"] == "learning":
            return await self._handle_learning(text)

        # 4. Full LLM reasoning
        return await self._handle_with_llm(text)

    async def on_hardware_event(self, event: dict):
        """
        Called by HAL when hardware changes.
        The assistant proactively informs the user.
        """
        device = event.get("device_class", "Unknown Device")
        action = event.get("action", "detected")

        if action == "add":
            message = f"I've detected a new {device}. I'm configuring it now..."
            # Learn that this hardware exists in the environment
            self.knowledge.learn_fact("environment", "has_device", device)
        elif action == "remove":
            message = f"The {device} was disconnected. I've updated my hardware map."
        else:
            message = f"Hardware event: {device} ({action})"

        self.context.update_environment(f"device_{event.get('vid', 'x')}", device)
        logger.info(f"[ASSISTANT] {message}")
        return {"speech": message, "action": action}

    async def on_idle_tick(self):
        """
        Called periodically (every 5 min). This is the "proactive" loop.
        The OS thinks about what it could be doing even when idle.
        """
        suggestions = self.knowledge.get_suggestions(
            self.context.time_context.get("period", "")
        )

        for suggestion in suggestions:
            action = suggestion["action"]
            count = suggestion["seen_count"]

            if count >= 5 and action not in self.trust_scores:
                # Suggest automation
                logger.info(f"[PROACTIVE] Suggesting: '{action}' (seen {count} times)")
                return {
                    "speech": f"I noticed you often {action} around this time. "
                              f"Would you like me to do that automatically from now on?",
                    "proposed_automation": action,
                }

            elif self.trust_scores.get(action, 0) >= 0.8:
                # Trusted action — execute without asking
                logger.info(f"[PROACTIVE] Auto-executing trusted action: '{action}'")
                return {
                    "speech": f"Running your usual routine: {action}",
                    "auto_executed": True,
                    "action": action,
                }

        return None

    async def on_user_feedback(self, action: str, feedback: str):
        """
        User says "yes, do that automatically" or "no, don't".
        This adjusts the trust and autonomy levels.
        """
        if feedback == "approve":
            self.trust_scores[action] = min(self.trust_scores.get(action, 0) + 0.3, 1.0)
            self.knowledge.learn_fact("user", "trusts_action", action, confidence=0.9)
            logger.info(f"[TRUST] Action '{action}' trust increased to {self.trust_scores[action]}")
        elif feedback == "reject":
            self.trust_scores[action] = max(self.trust_scores.get(action, 0.5) - 0.3, 0)
            logger.info(f"[TRUST] Action '{action}' trust decreased to {self.trust_scores[action]}")

        # Update global autonomy level
        if self.trust_scores:
            avg_trust = sum(self.trust_scores.values()) / len(self.trust_scores)
            self.autonomy_level = int(avg_trust * 5)
            logger.info(f"[AUTONOMY] Level updated to {self.autonomy_level}/5")

    async def _handle_fast_path(self, intent: dict, text: str) -> dict:
        """Direct execution without LLM for simple commands."""
        intent_type = intent["intent"]

        if intent_type == "hardware_control":
            return {"route": "hal", "text": text, "speech": "On it."}
        elif intent_type == "status_query":
            return {"route": "memory", "text": text, "speech": "Let me check..."}
        elif intent_type == "automation":
            return {"route": "scheduler", "text": text, "speech": "I'll set that up."}
        elif intent_type == "driver_request":
            return {"route": "driver_oracle", "text": text, "speech": "Scanning hardware buses..."}
        else:
            return {"route": "llm", "text": text}

    async def _handle_learning(self, text: str) -> dict:
        """User is explicitly teaching the OS something."""
        # The implicit extraction already happened in context_engine
        return {
            "speech": "Got it. I'll remember that.",
            "learned": True,
        }

    async def _handle_with_llm(self, text: str) -> dict:
        """Full LLM reasoning with enriched context."""
        system_prompt = self.context.build_system_prompt()
        # In production: await self.model.generate(system_prompt + text)
        return {
            "route": "llm",
            "system_prompt": system_prompt,
            "text": text,
        }
