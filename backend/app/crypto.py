import base64
import binascii
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_BYTES = 12


class DecryptionError(Exception):
    pass


def parse_key(value: str) -> bytes:
    try:
        key = base64.b64decode(value, validate=True)
    except binascii.Error as exc:
        raise ValueError("encryption key must be base64") from exc
    if len(key) != 32:
        raise ValueError("encryption key must decode to 32 bytes")
    return key


def encrypt(key: str, plaintext: str, context: str) -> str:
    """Encrypt with AES-256-GCM. The context (owner of the value) must match when decrypting,
    so a ciphertext copied to another user's row cannot be used."""
    nonce = os.urandom(NONCE_BYTES)
    ciphertext = AESGCM(parse_key(key)).encrypt(nonce, plaintext.encode(), context.encode())
    return base64.b64encode(nonce + ciphertext).decode()


def decrypt(key: str, token: str, context: str) -> str:
    raw = base64.b64decode(token)
    try:
        return AESGCM(parse_key(key)).decrypt(raw[:NONCE_BYTES], raw[NONCE_BYTES:], context.encode()).decode()
    except InvalidTag as exc:
        raise DecryptionError("Stored value cannot be decrypted") from exc
