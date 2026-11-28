import csv
import os
import re
import json
from pathlib import Path
from typing import Dict, List, Tuple, Any, Optional
import numpy as np

from src.config import PRD_DIR, ATTACHMENTS_DIR, DB_PATH
from src.database import get_db_connection, init_db

def clean_email_text(body: str) -> str:
    """Strips email headers, quoted reply chains, and trailing signatures."""
    lines = body.split("\n")
    cleaned_lines = []
    for line in lines:
        stripped = line.strip()
        # Skip quotes
        if stripped.startswith(">"):
            continue
        if re.match(r"^On\s+.*wrote:$", stripped, re.IGNORECASE):
            break
        if re.match(r"^From:.*Sent:.*", stripped, re.IGNORECASE):
            break
        # Skip standard signoff blocks
        if re.match(r"^(--|Regards,|Best regards,|Sincerely,|Thanks & Regards)", stripped, re.IGNORECASE):
            break
        if stripped:
            cleaned_lines.append(stripped)
    return " ".join(cleaned_lines)

def determine_security_level(thread_id: str, sender: str, subject: str) -> str:
    """Assigns RBAC security level to email based on institutional role and sensitivity."""
    lower_sender = sender.lower()
    lower_subj = subject.lower()
    if "dean" in lower_sender or "accounts" in lower_sender or "procurement" in lower_subj:
        return "admin"
    if "hod" in lower_sender or "repair" in lower_subj or "quote" in lower_subj:
        return "hod"
    if "faculty" in lower_sender or "reimbursement" in lower_subj or "travel" in lower_subj:
        return "faculty"
    return "public"

def parse_attachments(attachments_dir: Path) -> Dict[str, Tuple[str, str]]:
    """Reads all attachment files into (file_type, content) mapping."""
    parsed = {}
    if not attachments_dir.exists():
        return parsed

    for p in attachments_dir.iterdir():
        if p.is_file():
            suffix = p.suffix.lower()
            try:
                if suffix == ".csv":
                    with open(p, "r", encoding="utf-8-sig") as f:
                        content = f.read()
                    parsed[p.name] = ("CSV", content)
                else:
                    with open(p, "r", encoding="utf-8") as f:
                        content = f.read()
                    parsed[p.name] = ("TXT", content)
            except Exception as e:
                parsed[p.name] = ("ERROR", f"Error reading file: {e}")
    return parsed

def compute_thread_embedding_metrics(emails: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Computes lightweight term-frequency vector representations for emails.
    Quantifies MAE and MSE between the 10 root emails and their thread member emails
    to measure semantic thread dispersion and parent imputation fidelity.
    """
    # Build vocabulary from all emails
    vocab = {}
    for email in emails:
        words = re.findall(r"\b[a-zA-Z]{3,}\b", email["cleaned_body"].lower())
        for w in words:
            if w not in vocab:
                vocab[w] = len(vocab)
    vocab_size = len(vocab)

    def vectorize(text: str) -> np.ndarray:
        vec = np.zeros(vocab_size, dtype=np.float32)
        words = re.findall(r"\b[a-zA-Z]{3,}\b", text.lower())
        for w in words:
            if w in vocab:
                vec[vocab[w]] += 1.0
        norm = np.linalg.norm(vec)
        return vec / norm if norm > 0 else vec

    # Group vectors by thread
    threads: Dict[str, List[Tuple[str, np.ndarray, bool]]] = {}
    for email in emails:
        t_id = email["thread_id"]
        v = vectorize(email["cleaned_body"])
        is_root = email["is_root"]
        threads.setdefault(t_id, []).append((email["email_id"], v, is_root))

    thread_metrics = {}
    for t_id, members in threads.items():
        root_vec = next((v for _, v, is_r in members if is_r), None)
        child_vecs = [v for _, v, is_r in members if not is_r]
        if root_vec is not None and child_vecs:
            child_stack = np.stack(child_vecs)
            mae = float(np.mean(np.abs(child_stack - root_vec)))
            mse = float(np.mean((child_stack - root_vec) ** 2))
            thread_metrics[t_id] = {"mae": mae, "mse": mse, "children_count": len(child_vecs)}
        else:
            thread_metrics[t_id] = {"mae": 0.0, "mse": 0.0, "children_count": 0}

    return thread_metrics

def ingest_data(
    emails_csv_path: Optional[Path] = None,
    attachments_dir: Optional[Path] = None,
    db_path: Optional[Path] = None
) -> Dict[str, Any]:
    """Parses emails, processes attachments, encodes root relations (OHE/imputation), and saves to SQLite."""
    init_db(db_path)
    conn = get_db_connection(db_path)
    cur = conn.cursor()

    csv_path = emails_csv_path or (PRD_DIR / "emails.csv")
    att_dir = attachments_dir or ATTACHMENTS_DIR

    # 1. Parse attachments
    parsed_attachments = parse_attachments(att_dir)

    # 2. Read emails
    with open(csv_path, mode="r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        raw_rows = list(reader)

    emails_to_insert = []
    root_count = 0

    for row in raw_rows:
        e_id = row["email_id"].strip()
        t_id = row["thread_id"].strip()
        sender = row["sender"].strip()
        recipients = row["recipients"].strip()
        subject = row["subject"].strip()
        timestamp = row["timestamp"].strip()
        body = row["body"].strip()
        in_reply_to = row.get("in_reply_to", "").strip()
        attachments = row.get("attachments", "").strip()

        cleaned_body = clean_email_text(body)
        sec_level = determine_security_level(t_id, sender, subject)

        # Handle empty root parent: One-Hot Encoding (OHE) and parent indicators
        is_root = 1 if not in_reply_to else 0
        has_parent = 0 if is_root else 1
        # OHE: [is_root, has_parent] -> "[1, 0]" for root, "[0, 1]" for replies
        root_ohe = json.dumps([is_root, has_parent])
        imputed_parent = 1 if is_root else 0

        if is_root:
            root_count += 1
            # Fill empty in_reply_to with explicit ROOT identifier for relational consistency
            final_in_reply_to = f"ROOT:{t_id}"
        else:
            final_in_reply_to = in_reply_to

        emails_to_insert.append({
            "email_id": e_id,
            "thread_id": t_id,
            "sender": sender,
            "recipients": recipients,
            "subject": subject,
            "timestamp": timestamp,
            "body": body,
            "in_reply_to": final_in_reply_to,
            "attachments": attachments,
            "cleaned_body": cleaned_body,
            "is_root": is_root,
            "has_parent": has_parent,
            "root_encoding_ohe": root_ohe,
            "parent_imputed": imputed_parent,
            "security_level": sec_level
        })

    # 3. Compute MAE & MSE error metrics on thread vector dispersion
    thread_metrics = compute_thread_embedding_metrics(emails_to_insert)

    # 4. Insert into SQLite (only reset 'demo' data; preserve logged-in users' synced mail)
    cur.execute("PRAGMA foreign_keys = OFF;")
    cur.execute("DELETE FROM threads WHERE COALESCE(user_id, 'demo') = 'demo';")
    cur.execute("DELETE FROM attachments WHERE email_id IN (SELECT email_id FROM emails WHERE COALESCE(user_id, 'demo') = 'demo');")
    cur.execute("DELETE FROM sentences WHERE COALESCE(user_id, 'demo') = 'demo';")
    cur.execute("DELETE FROM decisions WHERE COALESCE(user_id, 'demo') = 'demo';")
    cur.execute("DELETE FROM action_items WHERE COALESCE(user_id, 'demo') = 'demo';")
    cur.execute("DELETE FROM emails WHERE COALESCE(user_id, 'demo') = 'demo';")
    cur.execute("PRAGMA foreign_keys = ON;")

    for em in emails_to_insert:
        cur.execute("""
            INSERT INTO emails (
                email_id, thread_id, sender, recipients, subject,
                timestamp, body, in_reply_to, attachments, cleaned_body,
                is_root, has_parent, root_encoding_ohe, parent_imputed, security_level
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            em["email_id"], em["thread_id"], em["sender"], em["recipients"],
            em["subject"], em["timestamp"], em["body"], em["in_reply_to"],
            em["attachments"], em["cleaned_body"], em["is_root"], em["has_parent"],
            em["root_encoding_ohe"], em["parent_imputed"], em["security_level"]
        ))

        # Insert attachments if present
        if em["attachments"]:
            for att_file in em["attachments"].split(";"):
                fname = att_file.strip()
                if fname in parsed_attachments:
                    f_type, f_content = parsed_attachments[fname]
                    cur.execute("""
                        INSERT INTO attachments (email_id, filename, file_type, raw_content)
                        VALUES (?, ?, ?, ?)
                    """, (em["email_id"], fname, f_type, f_content))

    conn.commit()

    # Automatically populate sentences, threads, and decisions so DB is always complete
    from src.tagger.dataset import generate_labeled_dataset
    from src.threading import ThreadManager
    from src.extraction import StructuredExtractor

    generate_labeled_dataset(conn)
    tm = ThreadManager(conn)
    tm.populate_threads_table()
    extractor = StructuredExtractor(conn)
    extractor.extract_and_store_all()

    conn.close()

    summary = {
        "total_emails_ingested": len(emails_to_insert),
        "root_emails_handled": root_count,
        "attachments_ingested": len(parsed_attachments),
        "thread_embedding_dispersion": thread_metrics
    }
    return summary

if __name__ == "__main__":
    result = ingest_data()
    print("Ingestion complete:")
    print(json.dumps(result, indent=2))
