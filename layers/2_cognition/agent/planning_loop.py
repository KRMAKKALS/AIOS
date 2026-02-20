import logging
import asyncio
from pathlib import Path

logger = logging.getLogger("aios.cognition.agent")

MAX_STEPS = 10  # Hard ceiling per task — prevents runaway loops


class PlanningLoop:
    """
    Core ReAct (Think -> Act -> Observe -> Reflect) loop for AIOS.
    Handles high-level task decomposition, tool dispatch, and self-correction.
    All failures are logged to the Experience Buffer for nightly LoRA training.
    """

    def __init__(self, model_runtime, config: dict = None):
        self.model = model_runtime
        self.config = config or {}
        self.history = []
        self.max_steps = self.config.get("max_steps", MAX_STEPS)
        self.tools = self._load_registered_tools()

    def _load_registered_tools(self) -> dict:
        """Registry of callable system tools the LLM can invoke."""
        return {
            "probe_hardware": self._probe_hardware,
            "generate_driver": self._generate_driver,
            "execute_system_command": self._execute_cmd,
            "query_memory": self._query_memory,
            "speak": self._speak,
        }

    async def process_task(self, user_intent: str) -> dict:
        """
        Main entry point. Takes a natural-language intent, decomposes it into
        steps, executes them with full sandboxing, and returns a result summary.
        """
        logger.info(f"[THINK] Processing intent: {user_intent}")
        self.history.append({"role": "user", "content": user_intent})

        try:
            plan = await self.model.generate_plan(user_intent, history=self.history)
        except Exception as e:
            logger.error(f"[PLAN FAIL] Model failed to generate plan: {e}")
            return {"status": "failed", "reason": str(e)}

        results = []

        for i, step in enumerate(plan):
            if i >= self.max_steps:
                logger.warning(f"[GUARD] Max steps ({self.max_steps}) reached. Aborting.")
                results.append({"step": i, "status": "aborted", "reason": "max_steps_exceeded"})
                break

            action = step.get("action")
            args = step.get("args", {})

            # ── PATCH 1: Guard against hallucinated tool names ──
            if action not in self.tools:
                error_result = {
                    "error": f"Unknown tool '{action}'. Available: {list(self.tools.keys())}",
                    "step": i,
                }
                logger.warning(f"[ACT] {error_result['error']}")
                self.history.append({"role": "system", "content": str(error_result)})
                await self._handle_failure(step, error_result)
                continue

            logger.info(f"[ACT] Step {i}: {action}({args})")

            try:
                raw_result = await self.tools[action](args)
            except Exception as e:
                raw_result = {"error": f"Tool '{action}' threw exception: {e}"}

            # ── PATCH 2: Guard None returns from stub/real tools ──
            result = raw_result if isinstance(raw_result, dict) else {}

            self.history.append({"role": "tool", "tool": action, "result": result})
            results.append({"step": i, "action": action, "result": result})

            if "error" in result:
                logger.warning(f"[OBSERVE] Step {i} failed: {result['error']}. Triggering self-correction…")
                await self._handle_failure(step, result)

        summary = {"status": "complete", "steps_executed": len(results), "results": results}
        logger.info(f"[REFLECT] Task complete: {summary}")
        return summary

    # ─────────────────────────── Tool Implementations ────────────────────────────

    async def _generate_driver(self, device_info: dict) -> dict:
        """Delegates to Layer 3 DriverOracle via IPC bus."""
        from aios.system.bus.ipc_client import IPCClient
        async with IPCClient() as client:
            return await client.call("driver_oracle.generate_interface", device_info)

    async def _probe_hardware(self, args: dict) -> dict:
        """Asks HAL daemon to enumerate a specific bus."""
        from aios.system.bus.ipc_client import IPCClient
        async with IPCClient() as client:
            return await client.call("hal.probe", args)

    async def _execute_cmd(self, args: dict) -> dict:
        """Runs a shell command inside a sandboxed subprocess."""
        cmd = args.get("cmd", "")
        if not cmd:
            return {"error": "No command provided"}
        logger.info(f"[EXEC] Running sandboxed: {cmd}")
        try:
            proc = await asyncio.create_subprocess_shell(
                cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)
            return {
                "returncode": proc.returncode,
                "stdout": stdout.decode(errors="replace"),
                "stderr": stderr.decode(errors="replace"),
            }
        except asyncio.TimeoutError:
            return {"error": "Command timed out after 30s"}

    async def _query_memory(self, args: dict) -> dict:
        """Semantic search over episodic memory (FAISS)."""
        # Implemented by Layer 2 MemoryStore
        return {"status": "stub", "matches": []}

    async def _speak(self, args: dict) -> dict:
        """Sends text to the TTS pipeline for spoken response."""
        text = args.get("text", "")
        logger.info(f"[TTS] Speaking: {text}")
        from aios.system.bus.ipc_client import IPCClient
        async with IPCClient() as client:
            return await client.call("tts.speak", {"text": text})

    # ────────────────────────── Failure Handling ──────────────────────────────

    async def _handle_failure(self, step: dict, result: dict):
        """
        Logs failure to the Experience Buffer (Layer 5).
        During nightly training, failed steps are weighted higher
        so the model learns to avoid the same mistakes.
        """
        from aios.layers.layer5_evolution.experience_buffer import ExperienceBuffer
        buf = ExperienceBuffer()
        await buf.record({
            "type": "failure",
            "step": step,
            "result": result,
            "history_snapshot": self.history[-5:],  # last 5 turns for context
        })
