import os
from pathlib import Path
from cryptography.fernet import Fernet
from src.config import DATA_DIR

VAULT_KEY_PATH = DATA_DIR / ".vault.key"


def _get_or_create_key() -> bytes:
    """Loads VAULT_SECRET_KEY from environment or a local gitignored key file."""
    env_key = os.getenv("VAULT_SECRET_KEY", "").strip()
    if env_key:
        return env_key.encode("utf-8")

    VAULT_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    if VAULT_KEY_PATH.exists():
        return VAULT_KEY_PATH.read_bytes().strip()

    new_key = Fernet.generate_key()
    VAULT_KEY_PATH.write_bytes(new_key)
    return new_key


def encrypt_secret(plaintext: str) -> str:
    """Encrypts a sensitive credential (e.g., IMAP app password) using Fernet AES."""
    f = Fernet(_get_or_create_key())
    return f.encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    """Decrypts an encrypted credential using the local vault key."""
    f = Fernet(_get_or_create_key())
    return f.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
