import sqlite3
import json
from pathlib import Path
from typing import Optional, List, Dict, Any
from src.config import DB_PATH

def get_db_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Returns an SQLite connection configured with dict-like row factory and multi-threading enabled."""
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

def init_db(db_path: Optional[Path] = None) -> None:
    """Initializes the database schema."""
    conn = get_db_connection(db_path)
    cur = conn.cursor()

    cur.executescript("""
    CREATE TABLE IF NOT EXISTS emails (
        email_id TEXT PRIMARY KEY,
        thread_id TEXT NOT NULL,
        sender TEXT NOT NULL,
        recipients TEXT NOT NULL,
        subject TEXT NOT NULL,
        timestamp TEXT NOT NULL,
        body TEXT NOT NULL,
        in_reply_to TEXT,
        attachments TEXT,
        cleaned_body TEXT NOT NULL,
        is_root INTEGER NOT NULL DEFAULT 0,
        has_parent INTEGER NOT NULL DEFAULT 1,
        root_encoding_ohe TEXT,
        parent_imputed INTEGER NOT NULL DEFAULT 0,
        security_level TEXT NOT NULL DEFAULT 'public'
    );

    CREATE TABLE IF NOT EXISTS attachments (
        attachment_id INTEGER PRIMARY KEY AUTOINCREMENT,
        email_id TEXT NOT NULL,
        filename TEXT NOT NULL,
        file_type TEXT NOT NULL,
        raw_content TEXT NOT NULL,
        FOREIGN KEY(email_id) REFERENCES emails(email_id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS threads (
        thread_id TEXT PRIMARY KEY,
        root_email_id TEXT NOT NULL,
        subject TEXT NOT NULL,
        topic TEXT,
        email_count INTEGER NOT NULL,
        start_time TEXT NOT NULL,
        last_time TEXT NOT NULL,
        predicted_status TEXT DEFAULT 'open',
        status_confidence REAL DEFAULT 1.0,
        FOREIGN KEY(root_email_id) REFERENCES emails(email_id)
    );

    CREATE TABLE IF NOT EXISTS sentences (
        sentence_id INTEGER PRIMARY KEY AUTOINCREMENT,
        email_id TEXT NOT NULL,
        thread_id TEXT NOT NULL,
        sentence_idx INTEGER NOT NULL,
        text TEXT NOT NULL,
        tag TEXT,
        confidence REAL DEFAULT 1.0,
        FOREIGN KEY(email_id) REFERENCES emails(email_id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS decisions (
        decision_id INTEGER PRIMARY KEY AUTOINCREMENT,
        thread_id TEXT NOT NULL,
        topic TEXT NOT NULL,
        decision_text TEXT NOT NULL,
        amount_or_limit TEXT,
        approver_or_owner TEXT,
        status TEXT NOT NULL,
        effective_date TEXT NOT NULL,
        is_active INTEGER NOT NULL DEFAULT 1,
        superseded_by_id INTEGER,
        source_email_ids TEXT NOT NULL,
        source_sentences TEXT NOT NULL,
        FOREIGN KEY(superseded_by_id) REFERENCES decisions(decision_id)
    );

    CREATE TABLE IF NOT EXISTS action_items (
        action_id INTEGER PRIMARY KEY AUTOINCREMENT,
        thread_id TEXT NOT NULL,
        task_description TEXT NOT NULL,
        owner TEXT,
        deadline TEXT,
        status TEXT NOT NULL DEFAULT 'PENDING',
        source_email_id TEXT NOT NULL,
        FOREIGN KEY(source_email_id) REFERENCES emails(email_id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS kg_nodes (
        node_id TEXT PRIMARY KEY,
        node_type TEXT NOT NULL,
        name TEXT NOT NULL,
        attributes_json TEXT
    );

    CREATE TABLE IF NOT EXISTS users (
        user_id TEXT PRIMARY KEY,
        email TEXT UNIQUE NOT NULL,
        imap_host TEXT NOT NULL,
        imap_port INTEGER NOT NULL DEFAULT 993,
        encrypted_password TEXT NOT NULL,
        last_uid INTEGER NOT NULL DEFAULT 0,
        sync_status TEXT NOT NULL DEFAULT 'idle',
        last_sync_at TEXT,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS kg_edges (
        edge_id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_node TEXT NOT NULL,
        target_node TEXT NOT NULL,
        relation TEXT NOT NULL,
        valid_from TEXT,
        valid_to TEXT,
        evidence_email_id TEXT NOT NULL,
        FOREIGN KEY(source_node) REFERENCES kg_nodes(node_id),
        FOREIGN KEY(target_node) REFERENCES kg_nodes(node_id)
    );
    """)

    # Safe multi-tenant migration for existing SQLite databases
    for table in ("emails", "threads", "sentences", "decisions", "action_items"):
        cur.execute(f"PRAGMA table_info({table});")
        cols = {r[1] for r in cur.fetchall()}
        if "user_id" not in cols:
            cur.execute(f"ALTER TABLE {table} ADD COLUMN user_id TEXT NOT NULL DEFAULT 'demo';")

    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
    print("Database initialized successfully at", DB_PATH)
