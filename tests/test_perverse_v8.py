"""Perverse boundary tests for FernetFile, added by security audit v8.0 (2027-01-02).

Tests specific to Fernet cipher suite.
"""
import struct

import pytest

from cofferfile import (
    META_SIZE,
    AuthenticationError,
    IntegrityError,
    UnsupportedVersionError,
    read_format_info,
)

import fernetfile
from fernetfile import FernetCryptor, FernetFile
from cryptography.fernet import Fernet

KEY = Fernet.generate_key()


class Keep(__import__("io").BytesIO):
    def close(self):
        pass


def encrypt(data, chunk_size=64 * 1024, **kwargs):
    out = Keep()
    with FernetFile(fileobj=out, mode="wb", fernet_key=KEY, chunk_size=chunk_size, **kwargs) as f:
        f.write(data)
    return out.getvalue()


def decrypt(blob, **kwargs):
    with FernetFile(fileobj=__import__("io").BytesIO(blob), mode="rb", fernet_key=KEY, **kwargs) as f:
        return f.read()


# ---------------------------------------------------------------------------
# Fernet-specific tests
# ---------------------------------------------------------------------------

def test_fernet_key_must_be_urlsafe_base64():
    """Fernet keys must be valid urlsafe base64."""
    with pytest.raises(ValueError):
        FernetCryptor(fernet_key=b"not-valid-base64!!!")


def test_fernet_key_is_copied():
    key = bytearray(KEY)
    blob = encrypt(b"data")
    key[:] = b"\x00" * len(KEY)
    with FernetFile(fileobj=__import__("io").BytesIO(blob), mode="rb", fernet_key=KEY) as f:
        assert f.read() == b"data"


# ---------------------------------------------------------------------------
# Header attacks
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("word", range(3, 8))
def test_reserved_header_words_are_refused(word):
    blob = bytearray(encrypt(b"data"))
    struct.pack_into("<I", blob, word * 4, 0xDEADBEEF)
    with pytest.raises(UnsupportedVersionError, match="reserved"):
        decrypt(bytes(blob))


def test_replay_is_detected():
    blob = encrypt(b"data")
    with pytest.raises(IntegrityError):
        decrypt(blob + blob)


def test_format_info_empty():
    info = read_format_info(__import__("io").BytesIO(b""))
    assert info.format_versions == ()
    assert info.chunks == 0
