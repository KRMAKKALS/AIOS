import logging
import sqlite3
import json
import pathlib
import time
from collections import defaultdict

logger = logging.getLogger("aios.cognition.memory")

BASE = pathlib.Path(__file__).resolve().parents[3]
MEMORY_DB = BASE / "layers" / "2_cognition" / "memory" / "knowledge.db"


class KnowledgeGraph:
    """
    The OS's long-term brain. Stores facts, relationships, preferences,
    and learned patterns as a graph of connected nodes.

    Examples of what it learns over time:
        - "User prefers dark terminal themes"
        - "USB device 0x1234 is a DAC that works with the usb_audio driver"
        - "User usually checks GPIO sensors at 8:15 AM on weekdays"
        - "When user says 'deploy', they mean 'git push && restart service'"
    """

    def __init__(self):
        MEMORY_DB.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(MEMORY_DB)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS nodes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT NOT NULL,
                label TEXT NOT NULL,
                properties TEXT DEFAULT '{}',
                confidence REAL DEFAULT 0.5,
                created_at REAL,
                last_accessed REAL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS edges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id INTEGER REFERENCES nodes(id),
                target_id INTEGER REFERENCES nodes(id),
                relation TEXT NOT NULL,
                weight REAL DEFAULT 1.0,
                created_at REAL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS patterns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trigger TEXT NOT NULL,
                action TEXT NOT NULL,
                frequency INTEGER DEFAULT 1,
                last_seen REAL,
                auto_approved INTEGER DEFAULT 0
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_nodes_label ON nodes(label)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_edges_source ON edges(source_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_patterns_trigger ON patterns(trigger)")
        conn.commit()
        conn.close()

    def learn_fact(self, subject: str, relation: str, obj: str, confidence: float = 0.7) -> int:
        """
        Store a new fact or strengthen an existing one.
        e.g., learn_fact("user", "prefers", "dark_theme")
        """
        conn = sqlite3.connect(MEMORY_DB)
        now = time.time()

        # Get or create subject node
        sub_id = self._get_or_create_node(conn, "entity", subject, now)
        obj_id = self._get_or_create_node(conn, "entity", obj, now)

        # Check if edge exists
        existing = conn.execute(
            "SELECT id, weight FROM edges WHERE source_id=? AND target_id=? AND relation=?",
            (sub_id, obj_id, relation)
        ).fetchone()

        if existing:
            # Reinforce — the more we see it, the more confident we are
            new_weight = min(existing[1] + 0.1, 1.0)
            conn.execute("UPDATE edges SET weight=? WHERE id=?", (new_weight, existing[0]))
            edge_id = existing[0]
        else:
            conn.execute(
                "INSERT INTO edges (source_id, target_id, relation, weight, created_at) VALUES (?,?,?,?,?)",
                (sub_id, obj_id, relation, confidence, now)
            )
            edge_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        conn.commit()
        conn.close()
        logger.info(f"[KNOWLEDGE] Learned: {subject} --[{relation}]--> {obj} (conf={confidence})")
        return edge_id

    def recall(self, subject: str, relation: str = None) -> list[dict]:
        """
        Query the knowledge graph.
        e.g., recall("user", "prefers") -> [{"object": "dark_theme", "weight": 0.9}]
        """
        conn = sqlite3.connect(MEMORY_DB)
        now = time.time()

        sub = conn.execute("SELECT id FROM nodes WHERE label=?", (subject,)).fetchone()
        if not sub:
            conn.close()
            return []

        if relation:
            rows = conn.execute("""
                SELECT n.label, e.relation, e.weight FROM edges e
                JOIN nodes n ON e.target_id = n.id
                WHERE e.source_id=? AND e.relation=?
                ORDER BY e.weight DESC
            """, (sub[0], relation)).fetchall()
        else:
            rows = conn.execute("""
                SELECT n.label, e.relation, e.weight FROM edges e
                JOIN nodes n ON e.target_id = n.id
                WHERE e.source_id=?
                ORDER BY e.weight DESC
            """, (sub[0],)).fetchall()

        # Update access time
        conn.execute("UPDATE nodes SET last_accessed=? WHERE id=?", (now, sub[0]))
        conn.commit()
        conn.close()

        return [{"object": r[0], "relation": r[1], "confidence": r[2]} for r in rows]

    def learn_pattern(self, trigger: str, action: str):
        """
        Record a behavioral pattern.
        e.g., learn_pattern("morning_routine", "check_gpio_sensors")
        """
        conn = sqlite3.connect(MEMORY_DB)
        now = time.time()

        existing = conn.execute(
            "SELECT id, frequency FROM patterns WHERE trigger=? AND action=?",
            (trigger, action)
        ).fetchone()

        if existing:
            conn.execute(
                "UPDATE patterns SET frequency=?, last_seen=? WHERE id=?",
                (existing[1] + 1, now, existing[0])
            )
        else:
            conn.execute(
                "INSERT INTO patterns (trigger, action, last_seen) VALUES (?,?,?)",
                (trigger, action, now)
            )

        conn.commit()
        conn.close()
        logger.info(f"[PATTERN] Recorded: '{trigger}' -> '{action}'")

    def get_suggestions(self, context: str) -> list[dict]:
        """
        Returns proactive suggestions based on learned patterns.
        Called by the Assistant Interface to offer help before the user asks.
        """
        conn = sqlite3.connect(MEMORY_DB)
        rows = conn.execute("""
            SELECT action, frequency FROM patterns
            WHERE trigger LIKE ? AND frequency >= 3
            ORDER BY frequency DESC LIMIT 5
        """, (f"%{context}%",)).fetchall()
        conn.close()

        return [{"action": r[0], "seen_count": r[1]} for r in rows]

    def _get_or_create_node(self, conn, node_type, label, now):
        row = conn.execute("SELECT id FROM nodes WHERE label=?", (label,)).fetchone()
        if row:
            return row[0]
        conn.execute(
            "INSERT INTO nodes (type, label, created_at, last_accessed) VALUES (?,?,?,?)",
            (node_type, label, now, now)
        )
        return conn.execute("SELECT last_insert_rowid()").fetchone()[0]
