import pytest
from src.database import get_db_connection
from src.ingestion import ingest_data
from src.threading import ThreadManager, normalize_subject

def test_threading_and_topic_clustering():
    ingest_data()
    tm = ThreadManager()
    result = tm.populate_threads_table()

    assert result["total_threads"] == 10

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM threads WHERE COALESCE(user_id, 'demo') = 'demo' ORDER BY thread_id ASC")
    rows = cur.fetchall()
    assert len(rows) == 10

    # Verify each thread has valid root, subject, and topic
    for r in rows:
        assert r["thread_id"].startswith("THR-")
        assert r["root_email_id"].startswith("E")
        assert len(r["topic"]) > 0
        assert r["email_count"] >= 4 # all threads have at least 4 emails

    # Test subject normalization
    assert normalize_subject("Re: CNC machine procurement") == "cnc machine procurement"
    assert normalize_subject("Fwd: Re: [EXTERNAL] Fest planning") == "[external] fest planning"

    # Test orphan linking fallback
    threads = tm.reconstruct_thread_trees()
    orphan_mock = {
        "email_id": "E_MOCK",
        "subject": "Re: CNC machine procurement",
        "cleaned_body": "Checking status of purchase order for Vendor B",
        "timestamp": "2026-09-12T10:00:00Z"
    }
    matched_t_id, matched_p_id = tm.link_orphan_email(orphan_mock, threads)
    assert matched_t_id == "THR-001"
    assert matched_p_id.startswith("E")

    conn.close()
