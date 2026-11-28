from email.message import EmailMessage
from src.auth_vault import encrypt_secret, decrypt_secret
from src.realtime_sync import infer_imap_host, _parse_imap_message
from src.llm_extractor import extract_general_intelligence, synthesize_user_qa
from src.database import init_db
from src.rag import AgenticRAG


def test_vault_encrypt_decrypt_roundtrip():
    secret = "abcd efgh ijkl mnop"
    enc = encrypt_secret(secret)
    assert enc != secret
    assert decrypt_secret(enc) == secret


def test_infer_imap_host():
    assert infer_imap_host("user@gmail.com") == "imap.gmail.com"
    assert infer_imap_host("prof@outlook.com") == "outlook.office365.com"
    assert infer_imap_host("admin@college.edu") == "imap.college.edu"


def test_parse_imap_message():
    msg = EmailMessage()
    msg["Subject"] = "Approved: Travel Claim"
    msg["From"] = "dean@college.edu"
    msg["To"] = "faculty@college.edu"
    msg.set_content("Approved INR 12,000 for conference travel. Submit receipts by 20 November 2026.")
    sender, recipients, subject, ts, body, in_reply_to, attachments = _parse_imap_message(msg.as_bytes())
    assert "dean@college.edu" in sender
    assert subject == "Approved: Travel Claim"
    assert "INR 12,000" in body
    assert attachments == []


def test_general_llm_fallback_and_tenant_isolation():
    init_db()
    tagged = [
        {"text": "Approved INR 12,000 for conference travel.", "tag": "APPROVAL", "confidence": 0.95},
        {"text": "Submit receipts by 20 November 2026.", "tag": "DEADLINE", "confidence": 0.92},
    ]
    intel = extract_general_intelligence(
        subject="Approved: Travel Claim",
        sender="dean@college.edu",
        body="Approved INR 12,000 for conference travel. Submit receipts by 20 November 2026.",
        tagged_sentences=tagged,
        date_str="2026-11-10"
    )
    assert len(intel["decisions"]) == 1
    assert "12,000" in intel["decisions"][0]["amount_or_limit"]
    assert len(intel["actions"]) == 1

    # Verify tenant isolation: an empty user_id cannot see demo emails
    rag = AgenticRAG()
    res = rag.answer_query("What was the final decision on the CNC machine procurement?", role="admin", user_id="usr_nonexistent")
    assert res["cited_email_ids"] == []
    assert res["confidence"] == 0.0
