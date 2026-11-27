import os
from pathlib import Path

# Paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
MODELS_DIR = BASE_DIR / "models"
PRD_DIR = BASE_DIR / "PRD"
ATTACHMENTS_DIR = PRD_DIR / "attachments"
DB_PATH = DATA_DIR / "email_intel.db"

# Create directories if needed
DATA_DIR.mkdir(parents=True, exist_ok=True)
MODELS_DIR.mkdir(parents=True, exist_ok=True)

# Settings
EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
DEVICE = "cpu"
SENTENCE_CLASSES = [
    "DECISION",
    "APPROVAL",
    "ACTION_ITEM",
    "DEADLINE",
    "QUESTION",
    "SUPERSEDES_PREVIOUS",
    "OTHER"
]
THREAD_STATUS_CLASSES = [
    "open",
    "awaiting_approval",
    "decided",
    "closed"
]

# RBAC Definitions
ROLE_PERMISSIONS = {
    "admin": ["public", "faculty", "hod", "admin"],
    "hod": ["public", "faculty", "hod"],
    "faculty": ["public", "faculty"],
    "student": ["public"]
}
