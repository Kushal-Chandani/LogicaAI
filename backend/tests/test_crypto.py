import base64

import pytest

from app.crypto import DecryptionError, decrypt, encrypt, parse_key

KEY = base64.b64encode(b"k" * 32).decode()


def test_round_trip_hides_the_value():
    token = encrypt(KEY, "secret-value", "user-1")

    assert decrypt(KEY, token, "user-1") == "secret-value"
    assert b"secret" not in base64.b64decode(token)
    assert encrypt(KEY, "secret-value", "user-1") != token


def test_rejects_other_context_key_or_tampering():
    token = encrypt(KEY, "secret-value", "user-1")
    raw = bytearray(base64.b64decode(token))
    raw[-1] ^= 1

    with pytest.raises(DecryptionError):
        decrypt(KEY, token, "user-2")
    with pytest.raises(DecryptionError):
        decrypt(base64.b64encode(b"x" * 32).decode(), token, "user-1")
    with pytest.raises(DecryptionError):
        decrypt(KEY, base64.b64encode(raw).decode(), "user-1")


@pytest.mark.parametrize("value", ["your-base64-encoded-32-byte-key", "c2hvcnQ=", ""])
def test_invalid_keys_are_rejected(value):
    with pytest.raises(ValueError):
        parse_key(value)
