"""Exact-boundary tests for the unauthenticated Fernet chunk-length field.

These tests complement test_max_chunk_size.py: they pin the inclusive upper
boundary (the largest declared encrypted chunk is accepted) and prove that
lowering the configured cap by exactly one byte rejects the same file.
"""
import io

import pytest
from cofferfile import META_SIZE, META_STRUCT
from cryptography.fernet import Fernet

from fernetfile import FernetFile

KEY = Fernet.generate_key()
CHUNK_SIZE = 64


class Keep(io.BytesIO):
    def close(self):
        pass


def _encrypted_blob(payload):
    stream = Keep()
    with FernetFile(
        fileobj=stream,
        mode="wb",
        chunk_size=CHUNK_SIZE,
        fernet_key=KEY,
    ) as encrypted:
        encrypted.write(payload)
    return stream.getvalue()


def _declared_chunk_sizes(blob):
    sizes = []
    offset = 0
    while offset < len(blob):
        size = META_STRUCT.unpack_from(blob, offset)[0]
        sizes.append(size)
        offset += META_SIZE + size
    assert offset == len(blob), "test fixture must contain complete chunk frames"
    return sizes


@pytest.mark.parametrize("length", [0, 1, CHUNK_SIZE - 1, CHUNK_SIZE,
                                    CHUNK_SIZE + 1, 2 * CHUNK_SIZE,
                                    2 * CHUNK_SIZE + 1])
def test_max_chunk_size_is_inclusive_at_the_exact_declared_boundary(length):
    payload = bytes(index % 251 for index in range(length))
    blob = _encrypted_blob(payload)
    exact_limit = max(_declared_chunk_sizes(blob))

    with FernetFile(
        fileobj=Keep(blob),
        mode="rb",
        fernet_key=KEY,
        max_chunk_size=exact_limit,
    ) as encrypted:
        assert encrypted.read() == payload

    if exact_limit > 0:
        with FernetFile(
            fileobj=Keep(blob),
            mode="rb",
            fernet_key=KEY,
            max_chunk_size=exact_limit - 1,
        ) as encrypted:
            with pytest.raises(ValueError, match="too large"):
                encrypted.read()
