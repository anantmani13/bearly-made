import imaplib
import email
import hashlib
import json
import re
import threading
import time
from datetime import datetime
from email.header import decode_header
from email.utils import parsedate_to_datetime
from typing import Dict, Any, List, Optional, Tuple

from src.database import get_db_connection
from src.auth_vault import encrypt_secret, decrypt_secret
from src.ingestion import clean_email_text
from src.live_ingest import extract_text_from_uploaded_file, _split_sentences, _predict_tags_with_bigru
from src.llm_extractor import extract_general_intelligence

# Track active background polling threads per user_id
_ACTIVE_POLLERS: Dict[str, threading.Event] = {}


def infer_imap_host(email_addr: str) -> str:
    """Auto-detects standard IMAP hostnames from common email domains."""
    domain = email_addr.split("@")[-1].strip().lower() if "@" in email_addr else ""
    if domain in ("gmail.com", "googlemail.com"):
        return "imap.gmail.com"
    if domain in ("outlook.com", "hotmail.com", "live.com", "office365.com"):
        return "outlook.office365.com"
    if domain in ("yahoo.com", "ymail.com"):
        return "imap.mail.yahoo.com"
    return f"imap.{domain}" if domain else "imap.gmail.com"


def _decode_header_str(raw_val: Optional[str]) -> str:
    if not raw_val:
        return ""
    parts = decode_header(raw_val)
    decoded = []
    for chunk, enc in parts:
        if isinstance(chunk, bytes):
            decoded.append(chunk.decode(enc or "utf-8", errors="replace"))
        else:
            decoded.append(str(chunk))
    return "".join(decoded).strip()


def _strip_html(html_str: str) -> str:
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html_str, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _parse_imap_message(raw_bytes: bytes) -> Tuple[str, str, str, str, str, Optional[str], List[Tuple[str, bytes]]]:
    """Parses raw RFC822 email bytes into (sender, recipients, subject, timestamp, body, in_reply_to, attachments)."""
    msg = email.message_from_bytes(raw_bytes)
    subject = _decode_header_str(msg.get("Subject")) or "(No Subject)"
    sender = _decode_header_str(msg.get("From")) or "unknown@mail"
    recipients = _decode_header_str(msg.get("To")) or ""
    in_reply_to = _decode_header_str(msg.get("In-Reply-To")) or None

    raw_date = msg.get("Date")
    try:
        dt = parsedate_to_datetime(raw_date) if raw_date else datetime.now()
        ts = dt.isoformat(timespec="seconds")
    except Exception:
        ts = datetime.now().isoformat(timespec="seconds")

    plain_parts = []
    html_parts = []
    attachments: List[Tuple[str, bytes]] = []

    if msg.is_multipart():
        for part in msg.walk():
            cdisp = str(part.get("Content-Disposition") or "").lower()
            ctype = part.get_content_type()
            fname = part.get_filename()
            if fname or "attachment" in cdisp:
                decoded_name = _decode_header_str(fname) or "attachment.bin"
                payload = part.get_payload(decode=True)
                if payload:
                    attachments.append((decoded_name, payload))
            elif ctype == "text/plain":
                payload = part.get_payload(decode=True)
                if payload:
                    plain_parts.append(payload.decode(part.get_content_charset() or "utf-8", errors="replace"))
            elif ctype == "text/html":
                payload = part.get_payload(decode=True)
                if payload:
                    html_parts.append(payload.decode(part.get_content_charset() or "utf-8", errors="replace"))
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            text_val = payload.decode(msg.get_content_charset() or "utf-8", errors="replace")
            if msg.get_content_type() == "text/html":
                html_parts.append(text_val)
            else:
                plain_parts.append(text_val)

    body = "\n".join(plain_parts).strip()
    if not body and html_parts:
        body = _strip_html("\n".join(html_parts))
    if not body:
        body = "(Empty email body)"

    return sender, recipients, subject, ts, body, in_reply_to, attachments


def register_and_verify_user(
    email_addr: str,
    app_password: str,
    imap_host: Optional[str] = None,
    imap_port: int = 993
) -> Dict[str, Any]:
    """
    Verifies IMAP login credentials live against the mail server, encrypts the
    password with Fernet, and registers the user in SQLite.
    """
    clean_email = email_addr.strip().lower()
    host = (imap_host or infer_imap_host(clean_email)).strip()

    try:
        mail = imaplib.IMAP4_SSL(host, int(imap_port))
        mail.login(clean_email, app_password)
        mail.select("INBOX")
        mail.logout()
    except Exception as e:
        return {
            "success": False,
            "message": f"IMAP login failed for {clean_email} on {host}: {e}. (For Gmail, use a 16-char App Password.)"
        }

    user_id = "usr_" + hashlib.sha256(clean_email.encode("utf-8")).hexdigest()[:12]
    enc_pw = encrypt_secret(app_password)
    now_str = datetime.now().isoformat(timespec="seconds")

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO users (user_id, email, imap_host, imap_port, encrypted_password, last_uid, sync_status, created_at)
        VALUES (?, ?, ?, ?, ?, 0, 'connected', ?)
        ON CONFLICT(email) DO UPDATE SET
            imap_host = excluded.imap_host,
            imap_port = excluded.imap_port,
            encrypted_password = excluded.encrypted_password,
            sync_status = 'connected'
    """, (user_id, clean_email, host, int(imap_port), enc_pw, now_str))
    conn.commit()
    conn.close()

    return {
        "success": True,
        "user_id": user_id,
        "email": clean_email,
        "imap_host": host,
        "message": f"Connected securely to {clean_email} ({host})."
    }


def sync_user_mailbox(user_id: str, initial_limit: int = 20) -> Dict[str, Any]:
    """
    Incrementally fetches new emails (UID > last_uid) for a logged-in user,
    parses attachments, runs PyTorch BiGRU tagging & LLM/fallback extraction,
    and stores all records isolated under user_id.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user_row = cur.fetchone()
    if not user_row:
        conn.close()
        return {"success": False, "new_emails": 0, "message": "User account not found."}

    email_addr = user_row["email"]
    host = user_row["imap_host"]
    port = user_row["imap_port"]
    last_uid = int(user_row["last_uid"] or 0)
    app_pw = decrypt_secret(user_row["encrypted_password"])

    try:
        mail = imaplib.IMAP4_SSL(host, port)
        mail.login(email_addr, app_pw)
        mail.select("INBOX")

        if last_uid > 0:
            status, data = mail.uid("search", None, f"UID {last_uid + 1}:*")
        else:
            status, data = mail.uid("search", None, "ALL")

        if status != "OK" or not data or not data[0]:
            cur.execute("UPDATE users SET last_sync_at = ?, sync_status = 'active' WHERE user_id = ?",
                        (datetime.now().isoformat(timespec="seconds"), user_id))
            conn.commit()
            conn.close()
            mail.logout()
            return {"success": True, "new_emails": 0, "message": "Inbox up to date."}

        all_uids = [int(u) for u in data[0].split() if int(u) > last_uid]
        target_uids = all_uids[-initial_limit:] if last_uid == 0 else all_uids

        ingested_count = 0
        max_uid = last_uid

        for uid in target_uids:
            res_status, msg_data = mail.uid("fetch", str(uid), "(RFC822)")
            if res_status != "OK" or not msg_data:
                continue

            raw_bytes = None
            for item in msg_data:
                if isinstance(item, tuple):
                    raw_bytes = item[1]
                    break
            if not raw_bytes:
                continue

            sender, recipients, subject, ts, body, in_reply_to, attachments = _parse_imap_message(raw_bytes)
            cleaned = clean_email_text(body)
            email_id = f"E_{user_id}_{uid}"

            # Skip if already ingested
            cur.execute("SELECT 1 FROM emails WHERE email_id = ?", (email_id,))
            if cur.fetchone():
                max_uid = max(max_uid, uid)
                continue

            norm_subj = re.sub(r"^((re|fwd|fw):\s*)+", "", subject.strip(), flags=re.IGNORECASE).strip() or "(No Subject)"
            cur.execute("SELECT thread_id FROM threads WHERE user_id = ? AND LOWER(subject) = LOWER(?)", (user_id, norm_subj))
            ex_th = cur.fetchone()

            if ex_th:
                thread_id = ex_th["thread_id"]
                is_root, has_parent, ohe = 0, 1, json.dumps([0, 1])
            else:
                subj_hash = hashlib.md5(norm_subj.lower().encode("utf-8")).hexdigest()[:8]
                thread_id = f"THR_{user_id}_{subj_hash}"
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
                    VALUES (?, ?, ?, 'Personal Inbox', 1, ?, ?, ?, 0.90, ?)
                """, (thread_id, email_id, norm_subj, ts, ts, pred_status, user_id))

            for dec in intel["decisions"]:
                cur.execute("""
                    INSERT INTO decisions (
                        thread_id, topic, decision_text, amount_or_limit, approver_or_owner,
                        status, effective_date, is_active, source_email_ids, source_sentences, user_id
                    ) VALUES (?, 'Personal Inbox', ?, ?, ?, ?, ?, ?, ?, ?, ?)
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

            max_uid = max(max_uid, uid)
            ingested_count += 1

        cur.execute("""
            UPDATE users SET last_uid = ?, last_sync_at = ?, sync_status = 'active'
            WHERE user_id = ?
        """, (max_uid, datetime.now().isoformat(timespec="seconds"), user_id))
        conn.commit()
        conn.close()
        mail.logout()

        return {
            "success": True,
            "new_emails": ingested_count,
            "last_uid": max_uid,
            "message": f"Synced {ingested_count} new email(s) from {email_addr}."
        }
    except Exception as e:
        cur.execute("UPDATE users SET sync_status = ? WHERE user_id = ?", (f"error: {str(e)[:60]}", user_id))
        conn.commit()
        conn.close()
        return {"success": False, "new_emails": 0, "message": f"Sync error: {e}"}


def start_background_poller(user_id: str, interval_sec: int = 30) -> bool:
    """Starts a daemon background thread polling the user's IMAP inbox at interval_sec."""
    if user_id in _ACTIVE_POLLERS:
        return False
    stop_event = threading.Event()
    _ACTIVE_POLLERS[user_id] = stop_event

    def _loop():
        while not stop_event.is_set():
            sync_user_mailbox(user_id, initial_limit=15)
            stop_event.wait(interval_sec)

    t = threading.Thread(target=_loop, daemon=True, name=f"imap_poller_{user_id}")
    t.start()
    return True


def stop_background_poller(user_id: str) -> None:
    """Stops the background IMAP poller for user_id."""
    ev = _ACTIVE_POLLERS.pop(user_id, None)
    if ev:
        ev.set()


def is_poller_running(user_id: str) -> bool:
    return user_id in _ACTIVE_POLLERS


def get_user_status(user_id: str) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT user_id, email, imap_host, last_uid, sync_status, last_sync_at FROM users WHERE user_id = ?", (user_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def wipe_user_data(user_id: str) -> None:
    """Stops polling and permanently deletes all emails, threads, decisions, and credentials for user_id."""
    stop_background_poller(user_id)
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("PRAGMA foreign_keys = OFF;")
    for table in ("action_items", "decisions", "sentences", "threads", "emails", "users"):
        cur.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
    cur.execute("PRAGMA foreign_keys = ON;")
    conn.commit()
    conn.close()
