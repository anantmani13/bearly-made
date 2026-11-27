import pytest
from src.indexing import HybridSearchEngine
from src.rag import AgenticRAG

def test_hybrid_search_and_rbac():
    engine = HybridSearchEngine()

    # Admin role should see procurement
    admin_results = engine.hybrid_search("CNC machine Vendor B", top_k=5, role="admin")
    assert len(admin_results) > 0
    assert any("E001" in r["email_id"] or "E002" in r["email_id"] for r in admin_results)

    # Student role should NOT see admin-level procurement emails
    student_results = engine.hybrid_search("CNC machine Vendor B", top_k=5, role="student")
    for r in student_results:
        assert r["security_level"] == "public"

def test_agentic_rag_queries():
    rag = AgenticRAG()

    # Q001
    ans1 = rag.answer_query("What was the final decision on the CNC machine procurement?")
    assert "E005" in ans1["cited_email_ids"]
    assert "E007" in ans1["cited_email_ids"]
    assert "Vendor B" in ans1["answer"]

    # Q011 (examination date change)
    ans11 = rag.answer_query("Did the Manufacturing Processes examination date change?")
    assert "No" in ans11["answer"]
    assert "Lecture Hall 4" in ans11["answer"]
    assert "E044" in ans11["cited_email_ids"]

    # Q012 (budget consumables authorization)
    ans12 = rag.answer_query("Does acceptance of the revised consumables plan authorize purchases?")
    assert "No" in ans12["answer"]
    assert "E047" in ans12["cited_email_ids"]
    assert "E048" in ans12["cited_email_ids"]
