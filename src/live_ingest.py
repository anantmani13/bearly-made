import io
import re
import json
from datetime import datetime
from typing import Optional, Dict, Any, List, Tuple
import torch
from sentence_transformers import SentenceTransformer

from src.config import SENTENCE_CLASSES, MODELS_DIR, EMBEDDING_MODEL_NAME
from src.database import get_db_connection
from src.ingestion import clean_email_text, determine_security_level
from src.tagger.model import BiGRUSentenceTagger


def extract_text_from_uploaded_file(filename: str, file_bytes: bytes) -> Tuple[str, str]:
    """Extracts readable text from uploaded PDF, DOCX, XLSX, CSV, or TXT files."""
    lower = filename.lower()
    try:
        if lower.endswith(".pdf"):
            try:
                import pypdf
                reader = pypdf.PdfReader(io.BytesIO(file_bytes))
                text = "\n".join(page.extract_text() or "" for page in reader.pages)
                return ("PDF", text.strip())
            except ImportError:
                try:
                    import PyPDF2
                    reader = PyPDF2.PdfReader(io.BytesIO(file_bytes))
                    text = "\n".join(page.extract_text() or "" for page in reader.pages)
                    return ("PDF", text.strip())
                except Exception as e:
                    return ("PDF", f"[PDF uploaded: {filename}] ({e})")
        elif lower.endswith(".docx"):
            import docx
            doc = docx.Document(io.BytesIO(file_bytes))
            text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
            return ("DOCX", text.strip())
        elif lower.endswith(".xlsx"):
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
            lines = []
            for sheet in wb.sheetnames:
                ws = wb[sheet]
                for row in ws.iter_rows(values_only=True):
                    row_vals = [str(c) for c in row if c is not None]
                    if row_vals:
                        lines.append(" | ".join(row_vals))
            return ("XLSX", "\n".join(lines))
        elif lower.endswith(".csv"):
            return ("CSV", file_bytes.decode("utf-8-sig", errors="replace"))
        else:
            return ("TXT", file_bytes.decode("utf-8-sig", errors="replace"))
    except Exception as e:
        return ("TEXT", f"Uploaded file {filename} (parse note: {e})")


def _split_sentences(text: str) -> List[str]:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if len(p.strip()) > 4]


_CACHED_EMBEDDER = None
_CACHED_BIGRU = None


def _get_cached_tagger():
    global _CACHED_EMBEDDER, _CACHED_BIGRU
    if _CACHED_EMBEDDER is None:
        try:
            _CACHED_EMBEDDER = SentenceTransformer(EMBEDDING_MODEL_NAME, local_files_only=True)
        except Exception:
            _CACHED_EMBEDDER = SentenceTransformer(EMBEDDING_MODEL_NAME)
    if _CACHED_BIGRU is None:
        model_path = MODELS_DIR / "tagger_bigru.pt"
        if model_path.exists():
            model = BiGRUSentenceTagger(
                input_dim=384,
                hidden_dim=128,
                num_layers=2,
                num_classes=len(SENTENCE_CLASSES),
                dropout=0.3
            )
            model.load_state_dict(torch.load(model_path, map_location="cpu", weights_only=True))
            model.eval()
            _CACHED_BIGRU = model
    return _CACHED_EMBEDDER, _CACHED_BIGRU


def _predict_tags_with_bigru(sentences: List[str]) -> List[Tuple[str, float]]:
    """Runs the trained PyTorch 2-layer BiGRU sentence tagger on unseen sentences."""
    if not sentences:
        return []
    embedder, model = _get_cached_tagger()
    embs = embedder.encode(sentences, convert_to_numpy=True, show_progress_bar=False)
    if model is not None:
        with torch.no_grad():
            x = torch.tensor(embs, dtype=torch.float32)
            logits = model(x)
            probs = torch.softmax(logits, dim=-1)
            confs, preds = torch.max(probs, dim=-1)
            return [
                (SENTENCE_CLASSES[int(p)], float(c))
                for p, c in zip(preds.tolist(), confs.tolist())
            ]
    return [("OTHER", 0.5) for _ in sentences]


def ingest_live_email(
    sender: str,
    subject: str,
    body: str,
    recipients: str = "department@college.edu",
    security_level: Optional[str] = None,
    attachment_name: Optional[str] = None,
    attachment_bytes: Optional[bytes] = None,
    timestamp: Optional[str] = None
) -> Dict[str, Any]:
    """
    Ingests a brand-new live email (and optional attachment) into SQLite,
    tags its sentences using the trained PyTorch BiGRU, updates thread state,
    and extracts any decisions/action items immediately.
    """
    conn = get_db_connection()
    cur = conn.cursor()

    ts = timestamp or datetime.now().isoformat(timespec="seconds")
    cleaned = clean_email_text(body)
    sec = security_level or determine_security_level("LIVE", sender, subject)

    # Generate unique email_id
    cur.execute("SELECT COUNT(*) FROM emails")
    count = cur.fetchone()[0] + 1
    email_id = f"E_LIVE_{count:03d}"

    # Check if an existing thread matches the normalized subject
    norm_subj = re.sub(r"^((re|fwd|fw):\s*)+", "", subject.strip(), flags=re.IGNORECASE).strip()
    cur.execute("SELECT thread_id, email_count FROM threads WHERE LOWER(subject) = LOWER(?)", (norm_subj,))
    existing_th = cur.fetchone()

    if existing_th:
        thread_id = existing_th["thread_id"]
        is_root = 0
        has_parent = 1
        ohe = json.dumps([0, 1])
        parent_imp = f"ROOT:{thread_id}"
    else:
        cur.execute("SELECT COUNT(*) FROM threads")
        th_num = cur.fetchone()[0] + 1
        thread_id = f"THR-{th_num:03d}"
        is_root = 1
        has_parent = 0
        ohe = json.dumps([1, 0])
        parent_imp = f"ROOT:{thread_id}"

    att_str = attachment_name or ""
    cur.execute("""
        INSERT INTO emails (
            email_id, thread_id, sender, recipients, subject,
            timestamp, body, in_reply_to, attachments, cleaned_body,
            is_root, has_parent, root_encoding_ohe, parent_imputed, security_level
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        email_id, thread_id, sender, recipients, subject,
        ts, body, None, att_str, cleaned,
        is_root, has_parent, ohe, parent_imp, sec
    ))

    att_text = ""
    if attachment_name and attachment_bytes is not None:
        ftype, att_text = extract_text_from_uploaded_file(attachment_name, attachment_bytes)
        cur.execute("""
            INSERT INTO attachments (email_id, filename, file_type, raw_content)
            VALUES (?, ?, ?, ?)
        """, (email_id, attachment_name, ftype, att_text))

    # Tag sentences with BiGRU
    combined_for_tagging = cleaned + (" " + att_text[:800] if att_text else "")
    sentences = _split_sentences(combined_for_tagging)
    tagged = _predict_tags_with_bigru(sentences)

    extracted_decisions = []
    extracted_actions = []
    for idx, (sent, (tag, conf)) in enumerate(zip(sentences, tagged)):
        cur.execute("""
            INSERT INTO sentences (email_id, thread_id, sentence_idx, text, tag, confidence)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (email_id, thread_id, idx, sent, tag, conf))

        if tag in ("DECISION", "APPROVAL"):
            extracted_decisions.append(sent)
        elif tag in ("ACTION_ITEM", "DEADLINE"):
            extracted_actions.append(sent)

    # Infer thread status
    pred_status = "decided" if extracted_decisions else ("awaiting_approval" if extracted_actions else "open")
    if existing_th:
        cur.execute("""
            UPDATE threads SET email_count = email_count + 1, last_time = ?, predicted_status = ?
            WHERE thread_id = ?
        """, (ts, pred_status, thread_id))
    else:
        cur.execute("""
            INSERT INTO threads (thread_id, root_email_id, subject, topic, email_count, start_time, last_time, predicted_status, status_confidence)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (thread_id, email_id, norm_subj, "Live Uploaded Matter", 1, ts, ts, pred_status, 0.90))

    # Insert live decision / action if detected
    if extracted_decisions:
        cur.execute("""
            INSERT INTO decisions (
                thread_id, topic, decision_text, amount_or_limit, approver_or_owner,
                status, effective_date, is_active, source_email_ids, source_sentences
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
        """, (
            thread_id, "Live Uploaded Matter", extracted_decisions[0],
            "Extracted from Live Email", sender.split("@")[0].replace(".", " ").title(),
            "APPROVED", ts[:10], email_id, " ".join(extracted_decisions[:2])
        ))

    if extracted_actions:
        cur.execute("""
            INSERT INTO action_items (thread_id, task_description, owner, deadline, status, source_email_id)
            VALUES (?, ?, ?, ?, 'PENDING', ?)
        """, (
            thread_id, extracted_actions[0], sender.split("@")[0].replace(".", " ").title(),
            "See email", email_id
        ))

    conn.commit()
    conn.close()

    return {
        "email_id": email_id,
        "thread_id": thread_id,
        "subject": norm_subj,
        "sentences_tagged": len(sentences),
        "tags": [(s, t, round(c, 2)) for s, (t, c) in zip(sentences, tagged)],
        "decisions_found": extracted_decisions,
        "actions_found": extracted_actions,
        "attachment_extracted": bool(att_text)
    }
