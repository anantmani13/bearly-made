import pytest
import sqlite3
from src.config import DB_PATH
from src.ingestion import ingest_data
from src.database import get_db_connection

def test_ingestion_and_root_encoding():
    # Run ingestion
    summary = ingest_data()
    assert summary["total_emails_ingested"] == 52
    assert summary["root_emails_handled"] == 10
    assert summary["attachments_ingested"] == 11

    conn = get_db_connection()
    cur = conn.cursor()

    # Check root emails OHE
    cur.execute("SELECT email_id, is_root, has_parent, root_encoding_ohe, in_reply_to FROM emails WHERE is_root = 1 AND COALESCE(user_id, 'demo') = 'demo'")
    roots = cur.fetchall()
    assert len(roots) == 10
    for r in roots:
        assert r["is_root"] == 1
        assert r["has_parent"] == 0
        assert r["root_encoding_ohe"] == "[1, 0]"
        assert r["in_reply_to"].startswith("ROOT:")

    # Check replies
    cur.execute("SELECT count(*) FROM emails WHERE is_root = 0")
    replies_count = cur.fetchone()[0]
    assert replies_count == 42

    # Check attachments
    cur.execute("SELECT count(*) FROM attachments")
    att_count = cur.fetchone()[0]
    assert att_count == 11

    conn.close()
