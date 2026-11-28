import os
import imaplib
import email
from email.header import decode_header
from typing import List, Dict, Any
from src.live_ingest import ingest_live_email


class InboxSyncConnector:
    """
    Live IMAP Inbox Connector (compatible with Gmail, Outlook/Exchange, and institutional mail servers).
    Reads credentials from environment variables (IMAP_HOST, IMAP_USER, IMAP_PASSWORD)
    and supports a safe Demo Simulation mode when no live mail server is configured.
    """

    def __init__(self):
        self.host = os.getenv("IMAP_HOST", "")
        self.user = os.getenv("IMAP_USER", "")
        self.password = os.getenv("IMAP_PASSWORD", "")

    def is_configured(self) -> bool:
        return bool(self.host and self.user and self.password)

    def sync_imap_unread(self, limit: int = 5) -> Dict[str, Any]:
        """Connects to IMAP server over SSL and ingests unread official messages."""
        if not self.is_configured():
            return {
                "mode": "unconfigured",
                "ingested": [],
                "message": "IMAP credentials not set in .env (IMAP_HOST, IMAP_USER, IMAP_PASSWORD)."
            }

        ingested = []
        mail = imaplib.IMAP4_SSL(self.host)
        mail.login(self.user, self.password)
        mail.select("inbox")
        status, messages = mail.search(None, "UNSEEN")
        if status == "OK":
            msg_ids = messages[0].split()[-limit:]
            for num in msg_ids:
                _, msg_data = mail.fetch(num, "(RFC822)")
                for response_part in msg_data:
                    if isinstance(response_part, tuple):
                        msg = email.message_from_bytes(response_part[1])
                        subj, encoding = decode_header(msg.get("Subject", "No Subject"))[0]
                        if isinstance(subj, bytes):
                            subj = subj.decode(encoding or "utf-8", errors="replace")
                        sender = msg.get("From", "unknown@college.edu")
                        body = ""
                        if msg.is_multipart():
                            for part in msg.walk():
                                if part.get_content_type() == "text/plain":
                                    body = part.get_payload(decode=True).decode("utf-8", errors="replace")
                                    break
                        else:
                            body = msg.get_payload(decode=True).decode("utf-8", errors="replace")

                        res = ingest_live_email(sender=sender, subject=subj, body=body)
                        ingested.append(res)
        mail.logout()
        return {"mode": "live_imap", "ingested": ingested, "message": f"Synced {len(ingested)} emails."}

    def simulate_demo_sync(self) -> Dict[str, Any]:
        """
        Simulates pulling a fresh incoming departmental email from an external inbox
        so judges can watch the live pipeline run without entering personal mail passwords.
        """
        sample_incoming = {
            "sender": "dean.admin@college.edu",
            "subject": "Approval: Lab Safety Upgrade & Fire Extinguisher Refill",
            "body": (
                "Approved the annual safety audit request for Mechanical Engineering Block. "
                "Purchase order PO-2026-142 is approved for INR 42,000 with SafeCampus Vendors. "
                "Workshop Superintendent must complete extinguisher mounting by 20 November 2026."
            ),
            "security_level": "hod"
        }
        res = ingest_live_email(**sample_incoming)
        return {
            "mode": "demo_simulation",
            "ingested": [res],
            "message": f"Pulled and analyzed new email: '{res['subject']}' ({res['sentences_tagged']} sentences tagged)."
        }
