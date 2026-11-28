import pytest
import torch
from src.config import MODELS_DIR, THREAD_STATUS_CLASSES
from src.thread_status import ThreadStatusGRU, train_and_evaluate_thread_status
from src.database import get_db_connection

def test_thread_status_model_forward():
    model = ThreadStatusGRU(input_dim=384, hidden_dim=64, num_classes=4)
    dummy_seq = torch.randn(2, 6, 384)
    logits = model(dummy_seq)
    assert logits.shape == (2, 4)

def test_train_and_evaluate_thread_status():
    res = train_and_evaluate_thread_status(epochs=35)
    assert res["accuracy"] >= 0.70
    assert (MODELS_DIR / "thread_status_gru.pt").exists()

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT thread_id, predicted_status, status_confidence FROM threads WHERE COALESCE(user_id, 'demo') = 'demo'")
    rows = cur.fetchall()
    assert len(rows) >= 10
    for r in rows:
        assert r["predicted_status"] in THREAD_STATUS_CLASSES
        assert 0.0 <= r["status_confidence"] <= 1.0
    conn.close()
