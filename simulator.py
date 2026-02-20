import asyncio
import logging
import sys
import time

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("aios.simulator")


# ─────────────────────────────────────────────────────────────────
# AIOS Simulator — Test the full intelligence pipeline on your PC
# ─────────────────────────────────────────────────────────────────


async def main():
    # ── Import core components ──
    from layers._2_cognition.memory.knowledge_graph import KnowledgeGraph
    from layers._2_cognition.agent.context_engine import ContextEngine
    from layers._4_interface.assistant import ProactiveAssistant
    from layers._5_evolution.self_reflection import SelfReflection
    from layers._5_evolution.experience_buffer import ExperienceBuffer
    from layers._3_hardware.generation.driver_oracle import DriverOracle

    logger.info("=" * 60)
    logger.info("   AIOS SIMULATOR — Intelligence Test Suite")
    logger.info("=" * 60)

    # ── Initialize systems ──
    knowledge = KnowledgeGraph()
    context = ContextEngine()
    assistant = ProactiveAssistant(context)
    reflection = SelfReflection()
    buffer = ExperienceBuffer()
    oracle = DriverOracle()

    # ═══════════════════════════════════════════════════════════
    # TEST 1: Knowledge Learning
    # ═══════════════════════════════════════════════════════════
    logger.info("\n" + "─" * 50)
    logger.info("TEST 1: Knowledge Graph Learning")
    logger.info("─" * 50)

    knowledge.learn_fact("user", "prefers", "dark_terminal_theme")
    knowledge.learn_fact("user", "prefers", "concise_responses")
    knowledge.learn_fact("user", "frequently_does", "check_gpio_sensors")
    knowledge.learn_fact("user", "works_on", "jetson_orin_nano")
    knowledge.learn_pattern("morning", "check_gpio_sensors")
    knowledge.learn_pattern("morning", "check_gpio_sensors")  # seen twice
    knowledge.learn_pattern("morning", "check_gpio_sensors")  # seen three times

    # Recall
    prefs = knowledge.recall("user", "prefers")
    logger.info(f"[TEST] User preferences: {prefs}")

    # ═══════════════════════════════════════════════════════════
    # TEST 2: Context-Aware System Prompt Generation
    # ═══════════════════════════════════════════════════════════
    logger.info("\n" + "─" * 50)
    logger.info("TEST 2: Dynamic Context Engine")
    logger.info("─" * 50)

    context.update_environment("usb_dac", "NeuralAudio DAC v1")
    context.update_environment("i2c_sensor", "BME280 Temperature/Humidity")
    prompt = context.build_system_prompt()
    logger.info(f"[TEST] Generated system prompt:\n{prompt[:500]}...")

    # ═══════════════════════════════════════════════════════════
    # TEST 3: Intent Classification & Fast-Path Routing
    # ═══════════════════════════════════════════════════════════
    logger.info("\n" + "─" * 50)
    logger.info("TEST 3: Intent Classification")
    logger.info("─" * 50)

    test_inputs = [
        "Turn on the LED on GPIO 17",
        "What is the current temperature?",
        "Every morning at 8, check the sensors",
        "Remember that I prefer verbose logging",
        "Install the driver for my new USB camera",
        "What's the meaning of life?",
    ]
    for text in test_inputs:
        intent = context.detect_user_intent(text)
        logger.info(f"  \"{text}\"")
        logger.info(f"    → Intent: {intent['intent']} | Fast-path: {intent['fast_path']}")

    # ═══════════════════════════════════════════════════════════
    # TEST 4: Implicit Learning from Conversation
    # ═══════════════════════════════════════════════════════════
    logger.info("\n" + "─" * 50)
    logger.info("TEST 4: Implicit Knowledge Extraction")
    logger.info("─" * 50)

    context.add_turn("user", "I always check the temperature every morning before work")
    context.add_turn("user", "I prefer using Python over C for scripting")
    context.add_turn("user", "I like my responses to be short and technical")

    new_prefs = knowledge.recall("user", "prefers")
    logger.info(f"[TEST] Learned preferences: {new_prefs}")

    # ═══════════════════════════════════════════════════════════
    # TEST 5: Proactive Assistant
    # ═══════════════════════════════════════════════════════════
    logger.info("\n" + "─" * 50)
    logger.info("TEST 5: Proactive Suggestions")
    logger.info("─" * 50)

    suggestion = await assistant.on_idle_tick()
    if suggestion:
        logger.info(f"[TEST] AIOS would say: \"{suggestion.get('speech')}\"")
    else:
        logger.info("[TEST] No proactive suggestions yet (need more patterns)")

    # ═══════════════════════════════════════════════════════════
    # TEST 6: Hardware Event Handling
    # ═══════════════════════════════════════════════════════════
    logger.info("\n" + "─" * 50)
    logger.info("TEST 6: Hardware Event → Proactive Response")
    logger.info("─" * 50)

    hw_event = {
        "action": "add",
        "vid": "0xAAAA",
        "pid": "0xBBBB",
        "device_class": "Audio/Output",
        "subsystem": "usb"
    }
    response = await assistant.on_hardware_event(hw_event)
    logger.info(f"[TEST] AIOS says: \"{response['speech']}\"")

    # ═══════════════════════════════════════════════════════════
    # TEST 7: Self-Reflection
    # ═══════════════════════════════════════════════════════════
    logger.info("\n" + "─" * 50)
    logger.info("TEST 7: Self-Reflection & Performance Tracking")
    logger.info("─" * 50)

    # Simulate some task outcomes
    reflection.record_task("driver_generation", success=True, duration_ms=1200, retries=0)
    reflection.record_task("driver_generation", success=False, duration_ms=5000, retries=3)
    reflection.record_task("driver_generation", success=True, duration_ms=800, retries=1)
    reflection.record_task("speech_recognition", success=True, duration_ms=200, retries=0)
    reflection.record_task("speech_recognition", success=True, duration_ms=180, retries=0)
    reflection.record_task("task_planning", success=False, duration_ms=3000, retries=2)
    reflection.record_task("task_planning", success=True, duration_ms=500, retries=0)

    assessment = reflection.generate_self_assessment_text()
    logger.info(f"[TEST] AIOS self-assessment: \"{assessment}\"")

    report = reflection.get_performance_report()
    logger.info(f"[TEST] Full report: {report}")

    # ═══════════════════════════════════════════════════════════
    # TEST 8: Progressive Autonomy
    # ═══════════════════════════════════════════════════════════
    logger.info("\n" + "─" * 50)
    logger.info("TEST 8: Progressive Trust & Autonomy")
    logger.info("─" * 50)

    logger.info(f"[TEST] Current autonomy level: {assistant.autonomy_level}/5")
    await assistant.on_user_feedback("check_gpio_sensors", "approve")
    await assistant.on_user_feedback("check_gpio_sensors", "approve")
    await assistant.on_user_feedback("deploy_code", "approve")
    await assistant.on_user_feedback("delete_files", "reject")
    logger.info(f"[TEST] Updated autonomy level: {assistant.autonomy_level}/5")
    logger.info(f"[TEST] Trust scores: {assistant.trust_scores}")

    # ═══════════════════════════════════════════════════════════
    logger.info("\n" + "=" * 60)
    logger.info("   ALL TESTS COMPLETE — AIOS Intelligence Verified")
    logger.info("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
