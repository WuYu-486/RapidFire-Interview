"""SQLite 数据库管理 — 业务表（sessions/answers/scores/reports）"""

import aiosqlite
from pathlib import Path
from app.config import settings

_CREATE_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    position TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'running',
    created_at TEXT NOT NULL,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS answers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES sessions(id),
    question_index INTEGER NOT NULL,
    question_id TEXT NOT NULL,
    question_text TEXT NOT NULL,
    user_answer TEXT NOT NULL,
    followup_round INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS scores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES sessions(id),
    question_index INTEGER NOT NULL,
    knowledge INTEGER NOT NULL,
    depth INTEGER NOT NULL,
    practice INTEGER NOT NULL,
    expression INTEGER NOT NULL,
    total REAL NOT NULL,
    comment TEXT NOT NULL,
    followup_used INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL UNIQUE REFERENCES sessions(id),
    total_score REAL NOT NULL,
    dim_knowledge REAL NOT NULL,
    dim_depth REAL NOT NULL,
    dim_practice REAL NOT NULL,
    dim_expression REAL NOT NULL,
    suggestions TEXT NOT NULL,
    summary TEXT NOT NULL,
    completed INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES sessions(id),
    msg_id TEXT NOT NULL,
    role TEXT NOT NULL,
    message_type TEXT NOT NULL,
    question_index INTEGER,
    followup_round INTEGER,
    content TEXT NOT NULL,
    score_json TEXT,
    created_at TEXT NOT NULL
);
"""


async def get_db() -> aiosqlite.Connection:
    """获取数据库连接（确保目录存在）"""
    db_path = settings.db_abs_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = await aiosqlite.connect(str(db_path))
    conn.row_factory = aiosqlite.Row
    await conn.execute("PRAGMA journal_mode=WAL")
    return conn


async def init_db():
    """初始化数据库表结构"""
    conn = await get_db()
    try:
        await conn.executescript(_CREATE_TABLES_SQL)
        await conn.commit()
    finally:
        await conn.close()
