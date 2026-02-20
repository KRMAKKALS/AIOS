import asyncio
import json
import logging
import time
import sqlite3
import pathlib

logger = logging.getLogger("aios.evolution.experience_buffer")

BASE = pathlib.Path(__file__).resolve().parents[3]
DB_PATH = BASE / "layers" / "5_evolution" / "experience.db"


class ExperienceBuffer:
    """
    Stores every interaction, action, and failure for nightly self-improvement.
    The LoRA fine-tuning loop reads from this buffer and weights failures
    higher to teach the model what NOT to do next time.
    """

    def __init__(self):
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(DB_PATH)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS experiences (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT NOT NULL,
                payload TEXT NOT NULL,
                reward REAL DEFAULT 0.0,
                used_in_training INTEGER DEFAULT 0,
                timestamp REAL NOT NULL
            )
        """)
        conn.commit()
        conn.close()

    async def record(self, entry: dict, reward: float = 0.0):
        """Stores an experience entry asynchronously."""
        conn = sqlite3.connect(DB_PATH)
        conn.execute(
            "INSERT INTO experiences (type, payload, reward, timestamp) VALUES (?, ?, ?, ?)",
            (entry.get("type", "generic"), json.dumps(entry), reward, time.time())
        )
        conn.commit()
        conn.close()
        logger.debug(f"[BUFFER] Recorded experience: {entry.get('type')}")

    async def record_interaction(self, user_input: str, response: str, feedback: str = None):
        """Records a full user turn for ASR + planning fine-tuning."""
        reward = 1.0 if feedback == "positive" else (-1.0 if feedback == "negative" else 0.0)
        await self.record({
            "type": "interaction",
            "user_input": user_input,
            "response": response,
            "feedback": feedback,
        }, reward=reward)

    def fetch_for_training(self, limit: int = 1000) -> list[dict]:
        """Returns unprocessed experiences sorted by priority (failures first)."""
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute("""
            SELECT id, type, payload, reward FROM experiences
            WHERE used_in_training = 0
            ORDER BY reward ASC, timestamp DESC
            LIMIT ?
        """, (limit,)).fetchall()
        conn.close()
        return [{"id": r[0], "type": r[1], "payload": json.loads(r[2]), "reward": r[3]} for r in rows]

    def mark_trained(self, ids: list[int]):
        """Marks experiences as consumed so they're not repeated."""
        conn = sqlite3.connect(DB_PATH)
        conn.executemany(
            "UPDATE experiences SET used_in_training=1 WHERE id=?",
            [(i,) for i in ids]
        )
        conn.commit()
        conn.close()
