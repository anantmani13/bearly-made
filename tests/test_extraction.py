import pytest
from src.database import get_db_connection
from src.extraction import StructuredExtractor

def test_structured_extraction():
    extractor = StructuredExtractor()
    summary = extractor.extract_and_store_all()
    assert summary["threads_extracted"] == 10

    conn = get_db_connection()
    cur = conn.cursor()

    # Check decisions
    cur.execute("SELECT * FROM decisions")
    decisions = cur.fetchall()
    assert len(decisions) >= 10

    # Verify supersessions
    superseded = [d for d in decisions if d["is_active"] == 0]
    assert len(superseded) >= 2 # THR-003 and THR-008 both have superseded decisions

    for s in superseded:
        assert s["status"] == "SUPERSEDED"
        assert len(s["source_email_ids"]) > 0
        assert len(s["source_sentences"]) > 0

    # Check action items
    cur.execute("SELECT * FROM action_items")
    actions = cur.fetchall()
    assert len(actions) >= 8

    conn.close()
