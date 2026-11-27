import pytest
import os
import json
import torch
from src.config import MODELS_DIR, SENTENCE_CLASSES
from src.tagger.model import BiGRUSentenceTagger
from src.tagger.baseline import RegexBaselineTagger

def test_model_architecture():
    model = BiGRUSentenceTagger(input_dim=384, hidden_dim=64, num_layers=2, num_classes=7)
    dummy_input = torch.randn(4, 384)
    logits = model(dummy_input)
    assert logits.shape == (4, 7)

def test_saved_model_and_metrics():
    model_path = MODELS_DIR / "tagger_bigru.pt"
    metrics_path = MODELS_DIR / "tagger_metrics.json"

    assert model_path.exists(), "Model weights file should exist"
    assert metrics_path.exists(), "Metrics JSON should exist"

    with open(metrics_path, "r", encoding="utf-8") as f:
        metrics = json.load(f)

    assert "bigru_metrics" in metrics
    assert "regex_baseline_metrics" in metrics

def test_regex_baseline():
    tagger = RegexBaselineTagger()
    assert tagger.predict_one("Approved by the Dean on 8 September.") == "APPROVAL"
    assert tagger.predict_one("Please collect three technical quotations.") == "ACTION_ITEM"
    assert tagger.predict_one("Can we proceed with Vendor B?") == "QUESTION"
    assert tagger.predict_one("The venue is changed to Lecture Hall 4 instead of Hall 1.") == "SUPERSEDES_PREVIOUS"
