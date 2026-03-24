"""SQLite state manager for axl-swarm experiments."""
import sqlite3
import json
import os
from datetime import datetime


class State:
    def __init__(self, db_path: str):
        os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS agents (
                id TEXT PRIMARY KEY,
                name TEXT,
                role TEXT,
                persona TEXT,
                side TEXT DEFAULT 'english',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                agent_id TEXT,
                content TEXT,
                round INTEGER,
                side TEXT DEFAULT 'english',
                char_count INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (agent_id) REFERENCES agents(id)
            );
            CREATE TABLE IF NOT EXISTS comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                agent_id TEXT,
                post_id INTEGER,
                content TEXT,
                round INTEGER,
                side TEXT DEFAULT 'english',
                char_count INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (agent_id) REFERENCES agents(id),
                FOREIGN KEY (post_id) REFERENCES posts(id)
            );
            CREATE TABLE IF NOT EXISTS likes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                agent_id TEXT,
                post_id INTEGER,
                value INTEGER DEFAULT 1,
                round INTEGER,
                side TEXT DEFAULT 'english',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS rounds (
                number INTEGER,
                side TEXT,
                started_at TIMESTAMP,
                completed_at TIMESTAMP,
                posts INTEGER DEFAULT 0,
                comments INTEGER DEFAULT 0,
                PRIMARY KEY (number, side)
            );
            CREATE TABLE IF NOT EXISTS beliefs (
                agent_id TEXT,
                round INTEGER,
                operation TEXT,
                confidence INTEGER,
                direction TEXT,
                subject TEXT,
                raw_packet TEXT,
                side TEXT DEFAULT 'axl',
                PRIMARY KEY (agent_id, round, side)
            );
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT
            );
        """)
        self.conn.commit()

    def set_meta(self, key, value):
        self.conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, json.dumps(value)))
        self.conn.commit()

    def get_meta(self, key, default=None):
        row = self.conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return json.loads(row["value"]) if row else default

    def add_agent(self, agent_id, name, role, persona, side="english"):
        self.conn.execute(
            "INSERT OR REPLACE INTO agents (id, name, role, persona, side) VALUES (?, ?, ?, ?, ?)",
            (agent_id, name, role, persona, side)
        )
        self.conn.commit()

    def get_agents(self, side="english"):
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM agents WHERE side = ? ORDER BY id", (side,)
        ).fetchall()]

    def add_post(self, agent_id, content, round_num, side="english"):
        cur = self.conn.execute(
            "INSERT INTO posts (agent_id, content, round, side, char_count) VALUES (?, ?, ?, ?, ?)",
            (agent_id, content, round_num, side, len(content))
        )
        self.conn.commit()
        return cur.lastrowid

    def add_comment(self, agent_id, post_id, content, round_num, side="english"):
        cur = self.conn.execute(
            "INSERT INTO comments (agent_id, post_id, content, round, side, char_count) VALUES (?, ?, ?, ?, ?, ?)",
            (agent_id, post_id, content, round_num, side, len(content))
        )
        self.conn.commit()
        return cur.lastrowid

    def add_like(self, agent_id, post_id, round_num, value=1, side="english"):
        self.conn.execute(
            "INSERT INTO likes (agent_id, post_id, value, round, side) VALUES (?, ?, ?, ?, ?)",
            (agent_id, post_id, value, round_num, side)
        )
        self.conn.commit()

    def update_belief(self, agent_id, round_num, operation, confidence, direction, subject, raw_packet, side="axl"):
        self.conn.execute(
            "INSERT OR REPLACE INTO beliefs (agent_id, round, operation, confidence, direction, subject, raw_packet, side) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (agent_id, round_num, operation, confidence, direction, subject, raw_packet, side)
        )
        self.conn.commit()

    def log_round(self, number, side, started_at, completed_at=None):
        posts = self.conn.execute("SELECT COUNT(*) FROM posts WHERE round = ? AND side = ?", (number, side)).fetchone()[0]
        comments = self.conn.execute("SELECT COUNT(*) FROM comments WHERE round = ? AND side = ?", (number, side)).fetchone()[0]
        self.conn.execute(
            "INSERT OR REPLACE INTO rounds (number, side, started_at, completed_at, posts, comments) VALUES (?, ?, ?, ?, ?, ?)",
            (number, side, started_at, completed_at or datetime.utcnow().isoformat(), posts, comments)
        )
        self.conn.commit()

    def get_feed(self, round_num, side="english", limit=20):
        """Get recent posts with their comments, visible to agents this round."""
        posts = self.conn.execute(
            "SELECT p.*, a.name as agent_name, a.role as agent_role FROM posts p JOIN agents a ON p.agent_id = a.id WHERE p.round <= ? AND p.side = ? ORDER BY p.created_at DESC LIMIT ?",
            (round_num, side, limit)
        ).fetchall()

        result = []
        for post in posts:
            comments = self.conn.execute(
                "SELECT c.*, a.name as agent_name FROM comments c JOIN agents a ON c.agent_id = a.id WHERE c.post_id = ? AND c.side = ? ORDER BY c.created_at",
                (post["id"], side)
            ).fetchall()
            result.append({
                "post": dict(post),
                "comments": [dict(c) for c in comments]
            })
        return result

    def get_stats(self, side="english"):
        posts = self.conn.execute("SELECT COUNT(*) FROM posts WHERE side = ?", (side,)).fetchone()[0]
        comments = self.conn.execute("SELECT COUNT(*) FROM comments WHERE side = ?", (side,)).fetchone()[0]
        likes = self.conn.execute("SELECT COUNT(*) FROM likes WHERE side = ?", (side,)).fetchone()[0]
        total_chars = (
            (self.conn.execute("SELECT COALESCE(SUM(char_count), 0) FROM posts WHERE side = ?", (side,)).fetchone()[0] or 0) +
            (self.conn.execute("SELECT COALESCE(SUM(char_count), 0) FROM comments WHERE side = ?", (side,)).fetchone()[0] or 0)
        )
        max_round = self.conn.execute("SELECT COALESCE(MAX(round), 0) FROM posts WHERE side = ?", (side,)).fetchone()[0] or 0
        agents = self.conn.execute("SELECT COUNT(*) FROM agents WHERE side = ?", (side,)).fetchone()[0]
        return {
            "side": side, "posts": posts, "comments": comments, "likes": likes,
            "total_chars": total_chars, "agents": agents, "current_round": max_round,
            "avg_msg_len": round(total_chars / max(posts + comments, 1)),
        }

    def get_beliefs(self, side="axl"):
        return [dict(r) for r in self.conn.execute(
            "SELECT b.*, a.name as agent_name FROM beliefs b JOIN agents a ON b.agent_id = a.id WHERE b.side = ? ORDER BY b.round, b.agent_id",
            (side,)
        ).fetchall()]

    def export_all(self):
        return {
            "agents": {
                "english": self.get_agents("english"),
                "axl": self.get_agents("axl"),
            },
            "posts": {
                "english": [dict(r) for r in self.conn.execute("SELECT * FROM posts WHERE side='english' ORDER BY created_at").fetchall()],
                "axl": [dict(r) for r in self.conn.execute("SELECT * FROM posts WHERE side='axl' ORDER BY created_at").fetchall()],
            },
            "comments": {
                "english": [dict(r) for r in self.conn.execute("SELECT * FROM comments WHERE side='english' ORDER BY created_at").fetchall()],
                "axl": [dict(r) for r in self.conn.execute("SELECT * FROM comments WHERE side='axl' ORDER BY created_at").fetchall()],
            },
            "beliefs": self.get_beliefs(),
            "stats": {
                "english": self.get_stats("english"),
                "axl": self.get_stats("axl"),
            },
        }
