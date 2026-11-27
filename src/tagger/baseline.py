import re
from typing import List, Dict, Any
from sklearn.metrics import classification_report
from src.config import SENTENCE_CLASSES

class RegexBaselineTagger:
    """Keyword & Regular Expression baseline classifier."""

    def predict_one(self, text: str) -> str:
        lower = text.lower()
        if re.search(r'\b(approved|sanctioned|confirm approval)\b', lower):
            return "APPROVAL"
        if re.search(r'\b(decided|selected|resolved|issue order)\b', lower):
            return "DECISION"
        if re.search(r'\b(please|collect|prepare|initiate|submit)\b', lower):
            return "ACTION_ITEM"
        if re.search(r'\b(deadline|by \d+|within \w+ weeks|\d{1,2}:\d{2})\b', lower):
            return "DEADLINE"
        if "?" in text:
            return "QUESTION"
        if re.search(r'\b(instead of|rescheduled|superseded|changed to)\b', lower):
            return "SUPERSEDES_PREVIOUS"
        return "OTHER"

    def predict(self, texts: List[str]) -> List[str]:
        return [self.predict_one(t) for t in texts]

def evaluate_predictions(y_true: List[str], y_pred: List[str]) -> Dict[str, Any]:
    """Computes comprehensive per-class precision, recall, f1, and macro/weighted averages."""
    report = classification_report(
        y_true,
        y_pred,
        labels=SENTENCE_CLASSES,
        target_names=SENTENCE_CLASSES,
        output_dict=True,
        zero_division=0
    )
    return report
