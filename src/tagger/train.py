import os
import json
import csv
from pathlib import Path
from typing import Dict, List, Any
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from sklearn.utils.class_weight import compute_class_weight
from sentence_transformers import SentenceTransformer

from src.config import SENTENCE_CLASSES, MODELS_DIR, DATA_DIR, EMBEDDING_MODEL_NAME
from src.database import get_db_connection
from src.tagger.dataset import generate_labeled_dataset, SentenceDataset
from src.tagger.model import BiGRUSentenceTagger
from src.tagger.baseline import RegexBaselineTagger, evaluate_predictions

def train_sentence_tagger(
    epochs: int = 25,
    batch_size: int = 16,
    learning_rate: float = 0.002,
    train_thread_ids: List[str] = None,
    val_thread_ids: List[str] = None
) -> Dict[str, Any]:
    """Trains the 2-layer BiGRU with attention on thread-split dataset and benchmarks against baselines."""
    train_threads = train_thread_ids or [
        "THR-001", "THR-002", "THR-003", "THR-004", "THR-005", "THR-006", "THR-007"
    ]
    val_threads = val_thread_ids or ["THR-008", "THR-009", "THR-010"]

    # 1. Ensure dataset exists
    csv_path = DATA_DIR / "labeled_sentences.csv"
    if not csv_path.exists():
        generate_labeled_dataset()

    records = []
    with open(csv_path, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            records.append(r)

    train_records = [r for r in records if r["thread_id"] in train_threads]
    val_records = [r for r in records if r["thread_id"] in val_threads]

    print(f"Total sentences: {len(records)} | Train sentences: {len(train_records)} | Val sentences: {len(val_records)}")

    # 2. Embedding Model
    try:
        embedder = SentenceTransformer(EMBEDDING_MODEL_NAME, local_files_only=True)
    except Exception:
        embedder = SentenceTransformer(EMBEDDING_MODEL_NAME)

    train_dataset = SentenceDataset(train_records, embedder)
    val_dataset = SentenceDataset(val_records, embedder)

    train_loader = DataLoader(train_dataset, batch_size=batch_size, shuffle=True)
    val_loader = DataLoader(val_dataset, batch_size=batch_size, shuffle=False)

    # 3. Class weights to handle class imbalance
    train_labels = [SENTENCE_CLASSES.index(r["label"]) for r in train_records]
    present_classes = np.unique(train_labels)
    class_weights_arr = np.ones(len(SENTENCE_CLASSES), dtype=np.float32)
    computed_weights = compute_class_weight("balanced", classes=present_classes, y=train_labels)
    for cls_idx, w in zip(present_classes, computed_weights):
        class_weights_arr[cls_idx] = float(w)

    class_weights_tensor = torch.tensor(class_weights_arr, dtype=torch.float32)

    # 4. Model, Loss, Optimizer
    model = BiGRUSentenceTagger(
        input_dim=384,
        hidden_dim=128,
        num_layers=2,
        num_classes=len(SENTENCE_CLASSES),
        dropout=0.3
    )
    criterion = nn.CrossEntropyLoss(weight=class_weights_tensor)
    optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate, weight_decay=1e-4)

    # 5. Training loop
    model.train()
    for epoch in range(epochs):
        epoch_loss = 0.0
        for batch_x, batch_y in train_loader:
            optimizer.zero_grad()
            logits = model(batch_x)
            loss = criterion(logits, batch_y)
            loss.backward()
            optimizer.step()
            epoch_loss += loss.item()

    # 6. Evaluation on Validation Set
    model.eval()
    val_preds = []
    val_targets = []
    with torch.no_grad():
        for batch_x, batch_y in val_loader:
            logits = model(batch_x)
            preds = torch.argmax(logits, dim=1).cpu().tolist()
            val_preds.extend(preds)
            val_targets.extend(batch_y.cpu().tolist())

    y_val_true_str = [SENTENCE_CLASSES[i] for i in val_targets]
    y_val_bigru_str = [SENTENCE_CLASSES[i] for i in val_preds]

    bigru_metrics = evaluate_predictions(y_val_true_str, y_val_bigru_str)

    # 7. Evaluate Regex Baseline on same Val Set
    regex_tagger = RegexBaselineTagger()
    val_texts = [r["text"] for r in val_records]
    y_val_regex_str = regex_tagger.predict(val_texts)
    regex_metrics = evaluate_predictions(y_val_true_str, y_val_regex_str)

    # 8. Save Model and Metrics
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    model_save_path = MODELS_DIR / "tagger_bigru.pt"
    torch.save(model.state_dict(), str(model_save_path))

    comparison = {
        "dataset_stats": {
            "total_sentences": len(records),
            "train_sentences": len(train_records),
            "val_sentences": len(val_records),
            "train_threads": train_threads,
            "val_threads": val_threads
        },
        "bigru_metrics": {
            "macro_f1": bigru_metrics.get("macro avg", {}).get("f1-score", 0.0),
            "weighted_f1": bigru_metrics.get("weighted avg", {}).get("f1-score", 0.0),
            "per_class": {cls: bigru_metrics.get(cls, {}) for cls in SENTENCE_CLASSES}
        },
        "regex_baseline_metrics": {
            "macro_f1": regex_metrics.get("macro avg", {}).get("f1-score", 0.0),
            "weighted_f1": regex_metrics.get("weighted avg", {}).get("f1-score", 0.0),
            "per_class": {cls: regex_metrics.get(cls, {}) for cls in SENTENCE_CLASSES}
        }
    }

    metrics_save_path = MODELS_DIR / "tagger_metrics.json"
    with open(metrics_save_path, "w", encoding="utf-8") as f:
        json.dump(comparison, f, indent=2)

    # 9. Populate SQLite sentences with predicted tags and confidences
    conn = get_db_connection()
    cur = conn.cursor()
    all_texts = [r["text"] for r in records]
    all_embeddings = embedder.encode(all_texts, show_progress_bar=False, convert_to_tensor=True).cpu().float()
    with torch.no_grad():
        all_logits = model(all_embeddings)
        all_probs = torch.softmax(all_logits, dim=1).cpu().numpy()
        all_pred_indices = np.argmax(all_probs, axis=1)

    for r, p_idx, probs in zip(records, all_pred_indices, all_probs):
        tag = SENTENCE_CLASSES[p_idx]
        conf = float(probs[p_idx])
        cur.execute("""
            UPDATE sentences
            SET tag = ?, confidence = ?
            WHERE sentence_id = ?
        """, (tag, conf, r["sentence_id"]))
    conn.commit()
    conn.close()

    print(f"BiGRU Macro F1: {comparison['bigru_metrics']['macro_f1']:.4f} | Regex Baseline Macro F1: {comparison['regex_baseline_metrics']['macro_f1']:.4f}")
    return comparison

if __name__ == "__main__":
    train_sentence_tagger()
