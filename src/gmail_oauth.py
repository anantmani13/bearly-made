import base64
import hashlib
import json
import re
import threading
from datetime import datetime
from typing import Dict, Any, Optional

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from src.config import BASE_DIR
from src.database import get_db_connection
from src.auth_vault import encrypt_secret, decrypt_secret
from src.ingestion import clean_email_text
from src.live_ingest import extract_text_from_uploaded_file, _split_sentences, _predict_tags_with_bigru
from src.llm_extractor import extract_general_intelligence
from src.realtime_sync import _parse_imap_message

CREDENTIALS_PATH = BASE_DIR / "credentials.json"
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]

_GMAIL_POLLERS: Dict[str, threading.Event] = {}


def has_google_credentials_file() -> bool:
    return CREDENTIALS_PATH.exists()


def login_with_google() -> Dict[str, Any]:
    """
    Launches Google's official OAuth2 browser consent flow (1-click Sign in with Google),
    retrieves the user's Gmail profile, encrypts the OAuth refresh token with Fernet,
    and registers the user in SQLite.
    """
    if not CREDENTIALS_PATH.exists():
        return {
            "success": False,
            "message": "Missing credentials.json in project root. Download OAuth Desktop Client JSON from Google Cloud Console."
        }

    try:
        flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_PATH), SCOPES)
        creds = flow.run_local_server(port=0, prompt="consent")
        service = build("gmail", "v1", credentials=creds)
        profile = service.users().getProfile(userId="me").execute()
        email_addr = profile["emailAddress"].strip().lower()
    except Exception as e:
        return {"success": False, "message": f"Google Sign-In failed: {e}"}

    user_id = "usr_" + hashlib.sha256(email_addr.encode("utf-8")).hexdigest()[:12]
    enc_token = encrypt_secret(creds.to_json())
    now_str = datetime.now().isoformat(timespec="seconds")

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO users (user_id, email, imap_host, imap_port, encrypted_password, last_uid, sync_status, created_at)
        VALUES (?, ?, 'gmail_oauth', 443, ?, 0, 'connected', ?)
        ON CONFLICT(email) DO UPDATE SET
            imap_host = 'gmail_oauth',
            encrypted_password = excluded.encrypted_password,
            sync_status = 'connected'
    """, (user_id, email_addr, enc_token, now_str))
    conn.commit()
    conn.close()

    return {
        "success": True,
        "user_id": user_id,
        "email": email_addr,
        "message": f"Signed in as {email_addr} via Google OAuth2."
    }


def _get_gmail_service(user_row: Dict[str, Any]):
    creds_json = decrypt_secret(user_row["encrypted_password"])
    creds = Credentials.from_authorized_user_info(json.loads(creds_json), SCOPES)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        # Persist refreshed token
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("UPDATE users SET encrypted_password = ? WHERE user_id = ?",
                    (encrypt_secret(creds.to_json()), user_row["user_id"]))
        conn.commit()
        conn.close()
    return build("gmail", "v1", credentials=creds)


def sync_gmail_oauth(user_id: str, initial_limit: int = 20) -> Dict[str, Any]:
    """
    Incrementally syncs new Gmail messages using Gmail API historyId,
    parses attachments, runs PyTorch BiGRU tagging & Gemini/local extraction,
    and isolates everything under user_id.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return {"success": False, "new_emails": 0, "message": "User not found."}
    user_row = dict(row)

    try:
        service = _get_gmail_service(user_row)
        profile = service.users().getProfile(userId="me").execute()
        latest_history_id = int(profile.get("historyId", 0))
        last_history_id = int(user_row["last_uid"] or 0)
        cur.execute("SELECT COUNT(*) FROM emails WHERE user_id = ?", (user_id,))
        existing_email_count = cur.fetchone()[0]

        msg_ids = []
        if last_history_id > 0 and existing_email_count > 0:
            try:
                hist = service.users().history().list(
                    userId="me",
                    startHistoryId=str(last_history_id),
                    historyTypes=["messageAdded"]
                ).execute()
                for h in hist.get("history", []):
                    for added in h.get("messagesAdded", []):
                        msg_ids.append(added["message"]["id"])
            except Exception:
                # HistoryId expired; fallback to recent 10 messages
                lst = service.users().messages().list(userId="me", maxResults=10).execute()
                msg_ids = [m["id"] for m in lst.get("messages", [])]
        else:
            lst = service.users().messages().list(userId="me", maxResults=initial_limit).execute()
            msg_ids = [m["id"] for m in lst.get("messages", [])]

        msg_ids = list(dict.fromkeys(msg_ids))
        ingested_count = 0

        for mid in msg_ids:
            email_id = f"E_{user_id}_{mid}"
            cur.execute("SELECT 1 FROM emails WHERE email_id = ?", (email_id,))
            if cur.fetchone():
                continue

            raw_msg = service.users().messages().get(userId="me", id=mid, format="raw").execute()
            raw_bytes = base64.urlsafe_b64decode(raw_msg["raw"].encode("ASCII"))
            sender, recipients, subject, ts, body, in_reply_to, attachments = _parse_imap_message(raw_bytes)
            cleaned = clean_email_text(body)

            norm_subj = re.sub(r"^((re|fwd|fw):\s*)+", "", subject.strip(), flags=re.IGNORECASE).strip() or "(No Subject)"
            gmail_tid = raw_msg.get("threadId", "")
            thread_id = f"THR_{user_id}_{gmail_tid}" if gmail_tid else f"THR_{user_id}_{hashlib.md5(norm_subj.lower().encode()).hexdigest()[:8]}"

            cur.execute("SELECT 1 FROM threads WHERE thread_id = ?", (thread_id,))
            ex_th = cur.fetchone()
            if ex_th:
                is_root, has_parent, ohe = 0, 1, json.dumps([0, 1])
            else:
                is_root, has_parent, ohe = 1, 0, json.dumps([1, 0])

            att_names = "; ".join(fname for fname, _ in attachments)
            cur.execute("""
                INSERT INTO emails (
                    email_id, thread_id, sender, recipients, subject,
                    timestamp, body, in_reply_to, attachments, cleaned_body,
                    is_root, has_parent, root_encoding_ohe, parent_imputed, security_level, user_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'public', ?)
            """, (
                email_id, thread_id, sender, recipients, subject,
                ts, body, in_reply_to, att_names, cleaned,
                is_root, has_parent, ohe, 1 if is_root else 0, user_id
            ))

            att_texts = []
            for fname, fbytes in attachments:
                ftype, ftext = extract_text_from_uploaded_file(fname, fbytes)
                att_texts.append(ftext[:800])
                cur.execute("""
                    INSERT INTO attachments (email_id, filename, file_type, raw_content)
                    VALUES (?, ?, ?, ?)
                """, (email_id, fname, ftype, ftext))

            combined_text = cleaned + (" " + " ".join(att_texts) if att_texts else "")
            sents = _split_sentences(combined_text)[:30]
            tagged = _predict_tags_with_bigru(sents)

            tagged_records = []
            for idx, (stext, (tag, conf)) in enumerate(zip(sents, tagged)):
                cur.execute("""
                    INSERT INTO sentences (email_id, thread_id, sentence_idx, text, tag, confidence, user_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (email_id, thread_id, idx, stext, tag, conf, user_id))
                tagged_records.append({"text": stext, "tag": tag, "confidence": conf})

            intel = extract_general_intelligence(subject, sender, combined_text, tagged_records, ts[:10])
            pred_status = "decided" if intel["decisions"] else ("awaiting_approval" if intel["actions"] else "open")

            if ex_th:
                cur.execute("""
                    UPDATE threads SET email_count = email_count + 1, last_time = ?, predicted_status = ?
                    WHERE thread_id = ?
                """, (ts, pred_status, thread_id))
            else:
                cur.execute("""
                    INSERT INTO threads (thread_id, root_email_id, subject, topic, email_count, start_time, last_time, predicted_status, status_confidence, user_id)
                    VALUES (?, ?, ?, 'Gmail Inbox', 1, ?, ?, ?, 0.90, ?)
                """, (thread_id, email_id, norm_subj, ts, ts, pred_status, user_id))

            for dec in intel["decisions"]:
                cur.execute("""
                    INSERT INTO decisions (
                        thread_id, topic, decision_text, amount_or_limit, approver_or_owner,
                        status, effective_date, is_active, source_email_ids, source_sentences, user_id
                    ) VALUES (?, 'Gmail Inbox', ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    thread_id, dec["decision_text"], dec.get("amount_or_limit", "General"),
                    dec.get("approver_or_owner", sender), dec.get("status", "APPROVED"),
                    ts[:10], 0 if dec.get("is_superseded") else 1,
                    email_id, dec.get("source_sentence", dec["decision_text"]), user_id
                ))

            for act in intel["actions"]:
                cur.execute("""
                    INSERT INTO action_items (thread_id, task_description, owner, deadline, status, source_email_id, user_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    thread_id, act["task_description"], act.get("owner", sender),
                    act.get("deadline"), act.get("status", "PENDING"), email_id, user_id
                ))

            ingested_count += 1

        cur.execute("""
            UPDATE users SET last_uid = ?, last_sync_at = ?, sync_status = 'active'
            WHERE user_id = ?
        """, (latest_history_id, datetime.now().isoformat(timespec="seconds"), user_id))
        conn.commit()
        conn.close()

        return {
            "success": True,
            "new_emails": ingested_count,
            "message": f"Synced {ingested_count} new Gmail message(s) for {user_row['email']}."
        }
    except Exception as e:
        cur.execute("UPDATE users SET sync_status = ? WHERE user_id = ?", (f"error: {str(e)[:60]}", user_id))
        conn.commit()
        conn.close()
        return {"success": False, "new_emails": 0, "message": f"Gmail sync error: {e}"}


def start_gmail_poller(user_id: str, interval_sec: int = 25) -> bool:
    if user_id in _GMAIL_POLLERS:
        return False
    stop_event = threading.Event()
    _GMAIL_POLLERS[user_id] = stop_event

    def _loop():
        while not stop_event.is_set():
            sync_gmail_oauth(user_id, initial_limit=15)
            stop_event.wait(interval_sec)

    t = threading.Thread(target=_loop, daemon=True, name=f"gmail_poller_{user_id}")
    t.start()
    return True


def stop_gmail_poller(user_id: str) -> None:
    ev = _GMAIL_POLLERS.pop(user_id, None)
    if ev:
        ev.set()
