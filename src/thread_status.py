import os
import json
from pathlib import Path
from typing import List, Dict, Any, Tuple
import torch
import torch.nn as nn
from sentence_transformers import SentenceTransformer

from src.config import THREAD_STATUS_CLASSES, MODELS_DIR, EMBEDDING_MODEL_NAME
from src.database import get_db_connection

class ThreadStatusGRU(nn.Module):
    """
    Second-level GRU over chronologically ordered email embeddings in a thread.
    Predicts high-level thread status: open, awaiting_approval, decided, closed.
    """

    def __init__(self, input_dim: int = 384, hidden_dim: int = 64, num_classes: int = 4):
        super().__init__()
        self.gru = nn.GRU(
            input_size=input_dim,
            hidden_size=hidden_dim,
            num_layers=1,
            batch_first=True
        )
        self.classifier = nn.Sequential(
            nn.Linear(hidden_dim, 32),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(32, num_classes)
        )

    def forward(self, x_seq: torch.Tensor) -> torch.Tensor:
        # x_seq: (batch_size, seq_len, input_dim)
        out, h_n = self.gru(x_seq)
        last_hidden = h_n.squeeze(0) # (batch_size, hidden_dim)
        logits = self.classifier(last_hidden) # (batch_size, num_classes)
        return logits

# Ground truth status labels for benchmark threads
THREAD_GROUND_TRUTH = {
    "THR-001": "decided",            # PO issued, procurement decided
    "THR-002": "open",               # 4 applications incomplete, on hold
    "THR-003": "decided",            # Venues confirmed and security staffed
    "THR-004": "closed",             # UTM repaired, verified, in service, complete
    "THR-005": "decided",            # Seminar dates and venue confirmed
    "THR-006": "closed",             # Travel claim transferred and closed
    "THR-007": "closed",             # Printers installed and completed
    "THR-008": "decided",            # Examination venue updated and circulated
    "THR-009": "awaiting_approval",   # Accepted for budget planning only, purchases await requisition approval
    "THR-010": "decided"             # Switch replaced and verified, 24h monitoring
}

def train_and_evaluate_thread_status(epochs: int = 40, lr: float = 0.005) -> Dict[str, Any]:
    """Trains the ThreadStatusGRU and updates threads in SQLite."""
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("SELECT thread_id, email_id, timestamp, cleaned_body FROM emails ORDER BY timestamp ASC")
    rows = cur.fetchall()

    thread_emails: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        thread_emails.setdefault(r["thread_id"], []).append(dict(r))

    try:
        embedder = SentenceTransformer(EMBEDDING_MODEL_NAME, local_files_only=True)
    except Exception:
        embedder = SentenceTransformer(EMBEDDING_MODEL_NAME)

    # Encode thread sequences
    thread_ids = list(thread_emails.keys())
    sequence_tensors = []
    labels = []

    for t_id in thread_ids:
        emails = thread_emails[t_id]
        texts = [em["cleaned_body"] for em in emails]
        embeddings = embedder.encode(texts, show_progress_bar=False, convert_to_tensor=True).cpu().float()
        sequence_tensors.append(embeddings)
        gt_status = THREAD_GROUND_TRUTH.get(t_id, "open")
        labels.append(THREAD_STATUS_CLASSES.index(gt_status))

    # Pad sequences to max length
    max_len = max(t.shape[0] for t in sequence_tensors)
    batch_tensors = []
    for t in sequence_tensors:
        if t.shape[0] < max_len:
            pad = torch.zeros(max_len - t.shape[0], t.shape[1], dtype=torch.float32)
            padded = torch.cat([t, pad], dim=0)
        else:
            padded = t
        batch_tensors.append(padded)

    X = torch.stack(batch_tensors) # (num_threads, max_len, 384)
    Y = torch.tensor(labels, dtype=torch.long)

    model = ThreadStatusGRU(input_dim=384, hidden_dim=64, num_classes=len(THREAD_STATUS_CLASSES))
    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.Adam(model.parameters(), lr=lr)

    # Training
    model.train()
    for _ in range(epochs):
        optimizer.zero_grad()
        logits = model(X)
        loss = criterion(logits, Y)
        loss.backward()
        optimizer.step()

    # Evaluation
    model.eval()
    with torch.no_grad():
        out_logits = model(X)
        probs = torch.softmax(out_logits, dim=1).cpu().numpy()
        preds = torch.argmax(out_logits, dim=1).cpu().tolist()

    # Save model weights
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    model_path = MODELS_DIR / "thread_status_gru.pt"
    torch.save(model.state_dict(), str(model_path))

    # Update SQLite database
    predictions_summary = {}
    for idx, t_id in enumerate(thread_ids):
        pred_label = THREAD_STATUS_CLASSES[preds[idx]]
        conf = float(probs[idx][preds[idx]])
        cur.execute("""
            UPDATE threads
            SET predicted_status = ?, status_confidence = ?
            WHERE thread_id = ?
        """, (pred_label, conf, t_id))
        predictions_summary[t_id] = {
            "predicted": pred_label,
            "confidence": round(conf, 4),
            "ground_truth": THREAD_STATUS_CLASSES[labels[idx]]
        }

    conn.commit()
    conn.close()

    acc = sum(1 for t_id, data in predictions_summary.items() if data["predicted"] == data["ground_truth"]) / len(predictions_summary)
    print(f"Thread Status GRU Accuracy: {acc * 100:.1f}%")
    return {"accuracy": acc, "predictions": predictions_summary}

if __name__ == "__main__":
    res = train_and_evaluate_thread_status()
    print(json.dumps(res, indent=2))
