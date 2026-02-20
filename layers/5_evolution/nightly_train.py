import asyncio
import logging
from aios.layers.layer5_evolution.experience_buffer import ExperienceBuffer
from aios.layers.layer5_evolution.self_reflection import SelfReflection

logger = logging.getLogger("aios.evolution.nightly")


async def run_nightly_evolution():
    """
    AIOS Nightly Self-Improvement Cycle.

    This runs at 2:00 AM when the system is idle. Steps:

    1. REFLECT: Generate a performance report — what went wrong today?
    2. CURATE: Pull the worst failures and best successes from the experience buffer.
    3. PRIORITIZE: If driver_generation success < 60%, weight those samples higher.
    4. TRAIN: Run a QLoRA fine-tuning pass on the local GPU (Jetson Orin/Nano).
    5. VALIDATE: Run the new adapter against a benchmark suite.
    6. SWAP or ROLLBACK: Only deploy if the new adapter is better.
    7. REPORT: Log what changed. The user can ask "how did you improve?" in the morning.
    """
    logger.info("=" * 60)
    logger.info("[NIGHTLY] ========= STARTING EVOLUTION CYCLE =========")
    logger.info("=" * 60)

    reflection = SelfReflection()
    buffer = ExperienceBuffer()

    # ── Phase 1: Self-Reflection ──
    report = reflection.get_performance_report()
    logger.info(f"[NIGHTLY] Performance: {report['success_rate']:.1f}% overall, "
                f"{report['recent_7d_rate']:.1f}% last 7 days")
    logger.info(f"[NIGHTLY] Weakest areas: {[w['type'] for w in report['weakest_areas']]}")

    # ── Phase 2: Data Curation ──
    experiences = buffer.fetch_for_training(limit=200)
    if len(experiences) < 10:
        logger.info("[NIGHTLY] Not enough new data. Sleeping until tomorrow.")
        return

    # ── Phase 3: Prioritization ──
    training_data = []
    priority_types = set()

    for exp in experiences:
        sample = {
            "input": exp["payload"],
            "reward": exp["reward"],
            "type": exp["type"],
        }

        # Up-weight areas the OS is weak at
        task_type = exp["payload"].get("step", {}).get("action", "general")
        if reflection.should_prioritize_learning(task_type):
            sample["weight"] = 3.0  # 3x weight for weak areas
            priority_types.add(task_type)
        else:
            sample["weight"] = 1.0

        # Failures get extra weight
        if exp["type"] == "failure":
            sample["weight"] *= 2.0

        training_data.append(sample)

    logger.info(f"[NIGHTLY] Curated {len(training_data)} samples. "
                f"Priority areas: {priority_types or 'none'}")

    # ── Phase 4: QLoRA Fine-Tuning ──
    logger.info("[NIGHTLY] Starting QLoRA adapter training...")
    # In production:
    # from aios.layers.layer2_cognition.brain.qlora_trainer import QLoRATrainer
    # trainer = QLoRATrainer(base_model="llama3_2_3b", adapter_path="adapters/v_latest")
    # metrics = await trainer.train(training_data, epochs=1, lr=2e-4)

    # ── Phase 5: Validation ──
    # benchmark_score = await trainer.evaluate(benchmark_suite)
    # old_score = reflection.get_last_benchmark()
    benchmark_score = 0.85  # Mock
    old_score = 0.82        # Mock

    # ── Phase 6: Swap or Rollback ──
    if benchmark_score >= old_score:
        logger.info(f"[NIGHTLY] ✓ New adapter is better ({old_score:.2f} → {benchmark_score:.2f}). Deploying.")
        # await trainer.deploy_adapter()
        reflection.record_health("nightly_benchmark", benchmark_score)
    else:
        logger.warning(f"[NIGHTLY] ✗ New adapter degraded ({old_score:.2f} → {benchmark_score:.2f}). Rolling back.")
        reflection.record_health("nightly_rollback", benchmark_score)

    # ── Phase 7: Mark data as consumed ──
    buffer.mark_trained([e["id"] for e in experiences])

    # ── Phase 8: Morning Report ──
    assessment = reflection.generate_self_assessment_text()
    logger.info(f"[NIGHTLY] Morning report for user: \"{assessment}\"")
    logger.info("[NIGHTLY] ========= EVOLUTION CYCLE COMPLETE =========")


if __name__ == "__main__":
    asyncio.run(run_nightly_evolution())
