import re
import csv
from pathlib import Path
from typing import List, Dict, Any, Tuple
import torch
from torch.utils.data import Dataset
from sentence_transformers import SentenceTransformer

from src.config import SENTENCE_CLASSES, DATA_DIR
from src.database import get_db_connection

SENTENCE_SPLIT_REGEX = re.compile(r'(?<=[.!?])\s+(?=[A-Z0-9"\'\(\[])')

def split_into_sentences(text: str) -> List[str]:
    """Splits email text into distinct clean sentences."""
    # Normalize spacing
    cleaned = re.sub(r'\s+', ' ', text).strip()
    if not cleaned:
        return []
    raw_sents = SENTENCE_SPLIT_REGEX.split(cleaned)
    sents = []
    for s in raw_sents:
        st = s.strip()
        if len(st) > 3:
            sents.append(st)
    return sents

def weak_label_sentence(text: str) -> str:
    """Heuristic / weak labeler for college administration email domain."""
    lower = text.lower()

    if re.search(r'\b(superseded|instead of|revised|venue changed|date changed|rescheduled|ignore (my |the )?previous)\b', lower):
        return "SUPERSEDES_PREVIOUS"
    if re.search(r'\b(approved|sanctioned|confirmed|agreed|claim closed|accepted for budget)\b', lower):
        return "APPROVAL"
    if re.search(r'\b(selected|decided|resolved|repaired and returned|issued|purchased and installed|outage caused by|tests passed)\b', lower):
        return "DECISION"
    if re.search(r'\b(by \d{1,2} [a-z]+|\d{1,2}:\d{2}|within \w+ weeks|on 16 november|on 5 november|12 november)\b', lower):
        return "DEADLINE"
    if re.search(r'\b(please|collect|issue|prepare|initiate|submit|execute|monitor|obtain|verify)\b', lower):
        return "ACTION_ITEM"
    if "?" in text or re.search(r'\b(can we|could you|is it|what|when|where|which|who|how many)\b', lower):
        return "QUESTION"
    return "OTHER"

def generate_labeled_dataset(db_conn=None) -> Path:
    """Extracts all sentences from SQLite emails, labels them, and saves to CSV & database."""
    conn = db_conn or get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT email_id, thread_id, cleaned_body FROM emails WHERE COALESCE(user_id, 'demo') = 'demo' ORDER BY timestamp ASC")
    emails = cur.fetchall()

    labeled_rows = []
    cur.execute("DELETE FROM sentences WHERE COALESCE(user_id, 'demo') = 'demo';")

    for em in emails:
        e_id = em["email_id"]
        t_id = em["thread_id"]
        sents = split_into_sentences(em["cleaned_body"])

        for idx, s_text in enumerate(sents):
            tag = weak_label_sentence(s_text)
            cur.execute("""
                INSERT INTO sentences (email_id, thread_id, sentence_idx, text, tag, confidence)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (e_id, t_id, idx, s_text, tag, 1.0))

            labeled_rows.append({
                "sentence_id": len(labeled_rows) + 1,
                "email_id": e_id,
                "thread_id": t_id,
                "sentence_idx": idx,
                "text": s_text,
                "label": tag
            })

    conn.commit()

    out_csv = DATA_DIR / "labeled_sentences.csv"
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["sentence_id", "email_id", "thread_id", "sentence_idx", "text", "label"])
        writer.writeheader()
        writer.writerows(labeled_rows)

    return out_csv

class SentenceDataset(Dataset):
    """PyTorch Dataset returning sentence embedding tensors and label integers."""

    def __init__(self, records: List[Dict[str, Any]], embedder: SentenceTransformer):
        self.records = records
        self.texts = [r["text"] for r in records]
        self.labels = [SENTENCE_CLASSES.index(r["label"]) for r in records]
        # Precompute embeddings
        embeddings = embedder.encode(self.texts, show_progress_bar=False, convert_to_tensor=True)
        self.embeddings = embeddings.cpu().float()

    def __len__(self) -> int:
        return len(self.records)

    def __getitem__(self, idx: int) -> Tuple[torch.Tensor, torch.Tensor]:
        return self.embeddings[idx], torch.tensor(self.labels[idx], dtype=torch.long)
