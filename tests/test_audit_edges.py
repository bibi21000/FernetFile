"""Boundary tests added by the security audit of 2026-12 (see AUDITS.md in
CofferFile). Tests marked *characterization* document the current behaviour
of a point flagged by the audit: update them if the behaviour is hardened.
"""
import base64
import struct
import time

import pytest
from cofferfile import AuthenticationError, UnsupportedVersionError
from cryptography.fernet import Fernet, InvalidToken

from fernetfile import FernetCryptor, FernetFile

KEY = Fernet.generate_key()


def write_file(path, data=b"0123456789abcdef", fernet_key=None, **kwargs):
    with FernetFile(path, "wb", fernet_key=fernet_key or KEY, **kwargs) as f:
        f.write(data)


# ------------------------------------------------------------------ the key

@pytest.mark.parametrize("bad", ["not-a-key", b"", b"0" * 31, b"0" * 33, 12345])
def test_invalid_keys_are_refused(bad):
    with pytest.raises((ValueError, TypeError)):
        FernetCryptor(fernet_key=bad)


def test_none_key_is_refused():
    with pytest.raises(ValueError, match="fernet_key"):
        FernetCryptor()


@pytest.mark.parametrize("kind", [str, bytes])
def test_str_and_bytes_keys_are_accepted(kind):
    key = KEY if kind is str else Fernet.generate_key()
    cryptor = FernetCryptor(fernet_key=key)
    assert cryptor._decrypt(cryptor._encrypt(b"data")) == b"data"


def test_error_message_does_not_echo_the_key():
    bad = "not-a-key-at-all"
    with pytest.raises(ValueError) as excinfo:
        FernetCryptor(fernet_key=bad)
    assert bad not in str(excinfo.value)


def test_bad_key_does_not_truncate_the_existing_file(tmp_path):
    path = tmp_path / "x.enc"
    write_file(path)
    before = path.read_bytes()
    with pytest.raises(ValueError):
        FernetFile(path, "wb", fernet_key="not-a-key")
    assert path.read_bytes() == before


# ------------------------------------------------------------ authentication

def _tamper(path, offset):
    blob = bytearray(path.read_bytes())
    blob[offset] ^= 0x01
    path.write_bytes(bytes(blob))


def test_tampered_payload_fails_authentication(tmp_path):
    path = tmp_path / "x.enc"
    write_file(path, b"A" * 100)
    _tamper(path, 40)  # inside the first encrypted payload
    with pytest.raises(UnsupportedVersionError), FernetFile(path, "rb", fernet_key=KEY) as f:
        f.read()


def test_tampered_header_fails_authentication(tmp_path):
    """Since suite 1 a copy of the chunk header is authenticated inside the
    Fernet token: flipping the format version word fails the comparison."""
    path = tmp_path / "x.enc"
    write_file(path, b"A" * 100)
    _tamper(path, 12)  # first reserved word of the first chunk header
    with pytest.raises(UnsupportedVersionError), FernetFile(path, "rb", fernet_key=KEY) as f:
        f.read()


def test_wrong_key_fails_authentication(tmp_path):
    path = tmp_path / "x.enc"
    write_file(path, b"A" * 100)
    with pytest.raises(AuthenticationError), \
            FernetFile(path, "rb", fernet_key=Fernet.generate_key()) as f:
        f.read()


def test_authentication_error_is_also_an_invalid_token(tmp_path):
    """Existing ``except InvalidToken`` clauses keep working."""
    path = tmp_path / "x.enc"
    write_file(path, b"A" * 100)
    _tamper(path, 40)
    with pytest.raises(InvalidToken), FernetFile(path, "rb", fernet_key=KEY) as f:
        f.read()


# ------------------------------------------------------------- derivation

def test_derive_rejects_invalid_costs():
    with pytest.raises(ValueError):
        FernetCryptor.derive("pw", salt=b"0" * 16, iterations=0)
    with pytest.raises(ValueError):
        FernetCryptor.derive("pw", salt=b"0" * 16, iterations=1,
            memory_cost=8 * 4 - 1, lanes=4)


def test_derive_unknown_profile_is_refused():
    from cofferfile import UnsupportedVersionError
    with pytest.raises(UnsupportedVersionError):
        FernetCryptor.derive("pw", profile=99)


def test_derive_rejects_an_empty_password():
    with pytest.raises(ValueError):
        FernetCryptor.derive("", salt=b"0" * 16)


def test_derive_refuses_salts_below_the_profile_length():
    """Audit finding F-1 (argon2 variant), fixed: a caller-supplied salt must
    be bytes-like and at least salt_len (16) bytes long (the backend floor is
    only 8 bytes)."""
    with pytest.raises(ValueError, match="salt must be at least 16 bytes, not 0"):
        FernetCryptor.derive("pw", salt=b"")
    with pytest.raises(ValueError, match="salt must be at least 16 bytes, not 8"):
        FernetCryptor.derive("pw", salt=b"x" * 8)
    with pytest.raises(TypeError, match="salt must be bytes, not str"):
        FernetCryptor.derive("pw", salt="0" * 16)
    derived = FernetCryptor.derive("pw", salt=b"0" * 16)
    assert derived[0] == b"0" * 16


# ---------------------------------------------------------------- metadata

def test_chunk_timestamps_are_readable_without_the_key_characterization():
    """Audit finding F-7: the Fernet token stores its (authenticated but not
    encrypted) creation timestamp in clear at offset 1. Anyone holding the
    file - not the key - can read when each chunk was written. Inherent to
    the Fernet format: keep it in mind when using FernetFile."""
    cryptor = FernetCryptor(fernet_key=KEY)
    payload = cryptor._encrypt(b"secret data")
    raw = base64.urlsafe_b64decode(payload)
    assert raw[0] == 0x80
    timestamp = struct.unpack(">Q", raw[1:9])[0]
    assert abs(timestamp - time.time()) < 60
