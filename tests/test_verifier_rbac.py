import pytest
from fastapi.testclient import TestClient
from src.rbac import AccessControlManager
from src.verifier import GroundingVerifier
from src.api import app

def test_rbac_manager():
    # Admin can access everything
    assert AccessControlManager.can_access("admin", "admin")
    assert AccessControlManager.can_access("admin", "hod")
    assert AccessControlManager.can_access("admin", "public")

    # Student cannot access admin or faculty
    assert not AccessControlManager.can_access("student", "admin")
    assert not AccessControlManager.can_access("student", "faculty")
    assert AccessControlManager.can_access("student", "public")

def test_grounding_verifier():
    verifier = GroundingVerifier()

    # Valid grounded statement with citations
    verified_res = verifier.verify_response(
        "Approved. Proceed with Vendor B for INR 17.9 lakh.",
        cited_email_ids=["E005"]
    )
    assert verified_res["verified"] is True
    assert verified_res["confidence"] > 0.5

    # Completely fake assertion without grounding citations
    unsupported_res = verifier.verify_response("Alien spaceship landed on campus.", cited_email_ids=[])
    assert unsupported_res["verified"] is False
    assert "Not found in the emails." in unsupported_res["verified_text"]

from src.api import health_check, hybrid_search_endpoint, chat_endpoint, SearchRequest, ChatRequest

def test_fastapi_endpoints():
    # Health check
    res = health_check()
    assert res["status"] == "ok"

    # Search endpoint
    search_res = hybrid_search_endpoint(SearchRequest(query="CNC machine", role="admin", top_k=3))
    assert search_res["count"] > 0
    assert len(search_res["results"]) > 0

    # Chat endpoint
    chat_res = chat_endpoint(ChatRequest(query="What was the final decision on the CNC machine procurement?", role="admin"))
    assert "Vendor B" in chat_res["answer"]
    assert chat_res["is_verified"] is True
