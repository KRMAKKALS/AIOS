import logging
import json
import time
import sqlite3
import pathlib

logger = logging.getLogger("aios.evolution.self_reflection")

BASE = pathlib.Path(__file__).resolve().parents[2]
METRICS_DB = BASE / "layers" / "5_evolution" / "metrics.db"


class SelfReflection:
    """
    The OS's ability to evaluate its own performance.

    After every interaction, the system asks itself:
    - Did I complete the task?
    - Was the user satisfied? (detected from tone / explicit feedback)
    - How long did it take?
    - Did I need to retry?

    These metrics feed into the nightly LoRA training loop,
    allowing the OS to progressively get better at tasks it struggles with.
    """

    def __init__(self):
        METRICS_DB.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(METRICS_DB)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS task_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_type TEXT,
                success INTEGER,
                duration_ms REAL,
                retries INTEGER DEFAULT 0,
                user_satisfaction TEXT DEFAULT 'unknown',
                confidence_before REAL,
                confidence_after REAL,
                timestamp REAL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS system_health (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                metric_name TEXT,
                value REAL,
                timestamp REAL
            )
        """)
        conn.commit()
        conn.close()

    def record_task(self, task_type: str, success: bool, duration_ms: float,
                    retries: int = 0, confidence: float = 0.5):
        """Record the outcome of a completed task."""
        conn = sqlite3.connect(METRICS_DB)
        conn.execute("""
            INSERT INTO task_metrics
            (task_type, success, duration_ms, retries, confidence_before, timestamp)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (task_type, int(success), duration_ms, retries, confidence, time.time()))
        conn.commit()
        conn.close()
        logger.info(f"[REFLECT] Task '{task_type}': {'✓' if success else '✗'} in {duration_ms:.0f}ms")

    def record_health(self, metric: str, value: float):
        """Track system-level metrics."""
        conn = sqlite3.connect(METRICS_DB)
        conn.execute(
            "INSERT INTO system_health (metric_name, value, timestamp) VALUES (?,?,?)",
            (metric, value, time.time())
        )
        conn.commit()
        conn.close()

    def get_performance_report(self) -> dict:
        """
        Generates a self-assessment that can be shown to the user
        or used by the nightly training loop.
        """
        conn = sqlite3.connect(METRICS_DB)

        # Overall success rate
        total = conn.execute("SELECT COUNT(*) FROM task_metrics").fetchone()[0]
        successes = conn.execute("SELECT COUNT(*) FROM task_metrics WHERE success=1").fetchone()[0]

        # Per-type breakdown
        types = conn.execute("""
            SELECT task_type,
                   COUNT(*) as total,
                   SUM(success) as wins,
                   AVG(duration_ms) as avg_time,
                   AVG(retries) as avg_retries
            FROM task_metrics
            GROUP BY task_type
            ORDER BY total DESC
        """).fetchall()

        # Trend: last 7 days
        week_ago = time.time() - (7 * 86400)
        recent_success = conn.execute(
            "SELECT COUNT(*) FROM task_metrics WHERE success=1 AND timestamp>?",
            (week_ago,)
        ).fetchone()[0]
        recent_total = conn.execute(
            "SELECT COUNT(*) FROM task_metrics WHERE timestamp>?",
            (week_ago,)
        ).fetchone()[0]

        conn.close()

        report = {
            "total_tasks": total,
            "success_rate": (successes / total * 100) if total > 0 else 0,
            "recent_7d_rate": (recent_success / recent_total * 100) if recent_total > 0 else 0,
            "weakest_areas": [],
            "strongest_areas": [],
        }

        for t in types:
            entry = {
                "type": t[0],
                "total": t[1],
                "success_rate": (t[2] / t[1] * 100) if t[1] > 0 else 0,
                "avg_time_ms": t[3],
                "avg_retries": t[4],
            }
            if entry["success_rate"] < 60:
                report["weakest_areas"].append(entry)
            elif entry["success_rate"] > 90:
                report["strongest_areas"].append(entry)

        return report

    def should_prioritize_learning(self, task_type: str) -> bool:
        """
        Called by the nightly trainer.
        If a task type has a <60% success rate, the trainer
        should collect more data and weight it higher for LoRA.
        """
        conn = sqlite3.connect(METRICS_DB)
        row = conn.execute("""
            SELECT COUNT(*), SUM(success) FROM task_metrics WHERE task_type=?
        """, (task_type,)).fetchone()
        conn.close()

        if not row or row[0] < 5:
            return True  # Not enough data — prioritize by default

        success_rate = row[1] / row[0]
        return success_rate < 0.6

    def generate_self_assessment_text(self) -> str:
        """
        The OS can speak this to the user when asked 'how are you doing?'
        """
        report = self.get_performance_report()
        rate = report["success_rate"]
        trend = report["recent_7d_rate"]

        if rate > 90:
            mood = "I'm performing well"
        elif rate > 70:
            mood = "I'm doing okay, but I have room to improve"
        elif rate > 50:
            mood = "I'm struggling with some tasks"
        else:
            mood = "I need significant improvement"

        text = f"{mood}. My overall success rate is {rate:.0f}%."

        if report["weakest_areas"]:
            weak = ", ".join([w["type"] for w in report["weakest_areas"]])
            text += f" I'm weakest at: {weak}."

        if trend > rate:
            text += " But I'm improving — my last 7 days are better than my lifetime average."
        elif trend < rate:
            text += " My recent performance has dipped. I'll focus on that tonight during training."

        return text
