# ruff: noqa: SIM117
"""Behaviours brought by the cofferfile update: an interrupted write is not
sealed (also through the zstd / tar / text layers), tampering raises
AuthenticationError, appending is checked, tar extraction fails closed,
derive refuses empty passwords."""
import io
import os
import tarfile
import unicodedata

import cofferfile
import pytest
from cofferfile import AuthenticationError, IntegrityError, TruncatedError
from cryptography.fernet import Fernet, InvalidToken

import fernetfile
import fernetfile.tar
import fernetfile.zstd

DATA = b"".join(b"%06d-line\n" % i for i in range(2000))


class KeepBytesIO(io.BytesIO):
    """BytesIO that survives close(): the content stays readable."""

    def close(self):
        pass


@pytest.fixture
def key():
    return Fernet.generate_key()


def _crash(opener, mode, key, write):
    buf = KeepBytesIO()
    with pytest.raises(RuntimeError):
        with opener(buf, mode, fernet_key=key) as f:
            write(f)
            raise RuntimeError("application crashed")
    return buf.getvalue()


def _tar_member(f):
    info = tarfile.TarInfo("a.txt")
    info.size = len(DATA)
    f.addfile(info, io.BytesIO(DATA))


# --------------------------------------------------- abort through the layers

def test_abort_binary(key):
    blob = _crash(fernetfile.open, "wb", key, lambda f: f.write(DATA))
    with pytest.raises(TruncatedError), fernetfile.open(KeepBytesIO(blob), "rb", fernet_key=key) as f:
        f.read()


def test_abort_text(key):
    blob = _crash(fernetfile.open, "wt", key, lambda f: f.write(DATA.decode()))
    with pytest.raises(TruncatedError), fernetfile.open(KeepBytesIO(blob), "rt", fernet_key=key) as f:
        f.read()


def test_abort_zstd(key):
    blob = _crash(fernetfile.zstd.open, "wb", key, lambda f: f.write(DATA))
    with pytest.raises(TruncatedError), fernetfile.zstd.open(KeepBytesIO(blob), "rb", fernet_key=key) as f:
        f.read()


def test_abort_tar(key):
    blob = _crash(fernetfile.tar.open, "w", key, _tar_member)
    with pytest.raises(TruncatedError), fernetfile.tar.open(KeepBytesIO(blob), "r", fernet_key=key) as f:
        f.getmembers()


def test_clean_exit_is_still_sealed(key):
    buf = KeepBytesIO()
    with fernetfile.zstd.open(buf, "wb", fernet_key=key) as f:
        f.write(DATA)
    with fernetfile.zstd.open(KeepBytesIO(buf.getvalue()), "rb", fernet_key=key) as f:
        assert f.read() == DATA
    buf = KeepBytesIO()
    with fernetfile.tar.open(buf, "w", fernet_key=key) as f:
        _tar_member(f)
    with fernetfile.tar.open(KeepBytesIO(buf.getvalue()), "r", fernet_key=key) as f:
        assert f.extractfile("a.txt").read() == DATA


# --------------------------------------------------- authentication errors

def test_tampered_chunk_raises_authentication_error(key):
    buf = KeepBytesIO()
    with fernetfile.open(buf, "wb", fernet_key=key, chunk_size=1024) as f:
        f.write(DATA)
    bad = bytearray(buf.getvalue())
    bad[100] ^= 1
    with pytest.raises(AuthenticationError) as exc, \
            fernetfile.open(KeepBytesIO(bytes(bad)), "rb", fernet_key=key) as f:
        f.read()
    err = exc.value
    assert isinstance(err, IntegrityError)
    assert isinstance(err, InvalidToken), "old `except InvalidToken` clauses keep working"
    assert isinstance(err.__cause__, InvalidToken)


def test_wrong_key_raises_authentication_error(key):
    buf = KeepBytesIO()
    with fernetfile.open(buf, "wb", fernet_key=key) as f:
        f.write(b"secret")
    with pytest.raises(AuthenticationError), \
            fernetfile.open(KeepBytesIO(buf.getvalue()), "rb", fernet_key=Fernet.generate_key()) as f:
        f.read()


# --------------------------------------------------- verify() and append

def test_verify(key):
    buf = KeepBytesIO()
    with fernetfile.open(buf, "wb", fernet_key=key, chunk_size=1024) as f:
        f.write(DATA)
    with fernetfile.open(KeepBytesIO(buf.getvalue()), "rb", fernet_key=key) as f:
        assert f.verify() == len(DATA)
        assert f.read() == DATA
    with fernetfile.open(KeepBytesIO(buf.getvalue()[:-40]), "rb", fernet_key=key) as f:
        with pytest.raises(IntegrityError):
            f.verify()


def test_append_with_wrong_key_is_refused(tmp_path, key):
    path = str(tmp_path / "a.bin")
    with fernetfile.open(path, "wb", fernet_key=key) as f:
        f.write(b"one")
    before = (tmp_path / "a.bin").read_bytes()
    with pytest.raises(AuthenticationError), \
            fernetfile.open(path, "ab", fernet_key=Fernet.generate_key()) as f:
        f.write(b"two")
    assert (tmp_path / "a.bin").read_bytes() == before


def test_append_to_unsealed_file_is_refused(tmp_path, key):
    path = str(tmp_path / "a.bin")
    with pytest.raises(RuntimeError), fernetfile.open(path, "wb", fernet_key=key) as f:
        f.write(DATA)
        raise RuntimeError("crash")
    with pytest.raises(TruncatedError), fernetfile.open(path, "ab", fernet_key=key) as f:
        f.write(b"more")


def test_append_to_sealed_file_works(tmp_path, key):
    path = str(tmp_path / "a.bin")
    with fernetfile.open(path, "wb", fernet_key=key) as f:
        f.write(b"one-")
    with fernetfile.open(path, "ab", fernet_key=key) as f:
        f.write(b"two")
    with fernetfile.open(path, "rb", fernet_key=key) as f:
        assert f.read() == b"one-two"


# --------------------------------------------------- tar extraction

def test_tar_uses_the_safe_extraction_mixin():
    """The safe default lives in cofferfile.SafeExtractionMixin (inherited)"""
    assert issubclass(fernetfile.tar.TarFile, cofferfile.SafeExtractionMixin)
    if cofferfile.SAFE_EXTRACTION_FILTER is not None:
        assert fernetfile.tar.TarFile.extraction_filter is cofferfile.SAFE_EXTRACTION_FILTER


def _evil_tar(path, key):
    with fernetfile.tar.open(path, "w", fernet_key=key) as t:
        info = tarfile.TarInfo("../escaped.txt")
        info.size = 4
        t.addfile(info, io.BytesIO(b"evil"))


@pytest.mark.skipif(cofferfile.SAFE_EXTRACTION_FILTER is None, reason="no tarfile filter on this python")
def test_tar_blocks_path_traversal_by_default(tmp_path, key):
    path = str(tmp_path / "evil.tar")
    _evil_tar(path, key)
    dest = tmp_path / "dest"
    dest.mkdir()
    with fernetfile.tar.open(path, "r", fernet_key=key) as t:
        with pytest.raises(tarfile.FilterError):
            t.extractall(dest)
    assert not (tmp_path / "escaped.txt").exists()


def test_tar_without_safe_filter_refuses_to_extract(tmp_path, key):
    """Old Python (no tarfile filter): extraction is refused, not done unsafely.
    The fallback is built by the factory of cofferfile, as on such a Python."""
    path = str(tmp_path / "evil.tar")
    _evil_tar(path, key)

    class OldPythonTar(cofferfile._make_safe_extraction_mixin(None), fernetfile.tar.TarFile):
        pass

    dest = tmp_path / "dest"
    dest.mkdir()
    with OldPythonTar(path, mode="r", fernet_key=key) as t, \
            pytest.raises(cofferfile.UnsafeExtractionError):
        t.extractall(dest)
    assert not (tmp_path / "escaped.txt").exists()
    assert os.listdir(dest) == []


# --------------------------------------------------- derive

LIGHT = {"iterations": 1, "lanes": 1, "memory_cost": 64, "allow_weak": True}


@pytest.mark.parametrize("empty", ["", b""])
def test_derive_refuses_an_empty_password(empty):
    with pytest.raises(ValueError, match="Empty password"):
        fernetfile.FernetCryptor.derive(empty, salt=b"S" * 16, **LIGHT)


def test_derive_normalization_is_opt_in():
    derive = fernetfile.FernetCryptor.derive
    nfc = unicodedata.normalize("NFC", "caf\u00e9")
    nfd = unicodedata.normalize("NFD", "caf\u00e9")
    salt = b"S" * 16
    assert derive(nfc, salt=salt, **LIGHT)[1] != derive(nfd, salt=salt, **LIGHT)[1]
    assert (derive(nfc, salt=salt, normalize="NFC", **LIGHT)[1]
        == derive(nfd, salt=salt, normalize="NFC", **LIGHT)[1])
    assert derive("pw", salt=salt, **LIGHT)[1] == derive(b"pw", salt=salt, **LIGHT)[1]


def test_header_is_authenticated():
    """Relabelling the chunks as legacy (format 0) fails the authentication
    instead of silently skipping the checks of the sequence."""
    import struct
    key = Fernet.generate_key()
    buf = io.BytesIO()
    buf.close = lambda: None
    with fernetfile.open(buf, "wb", fernet_key=key, chunk_size=100) as f:
        f.write(b"a" * 450)
    blob, pos, out = buf.getvalue(), 0, []
    while pos < len(blob):
        head = list(struct.unpack_from("<8I", blob, pos))
        end = pos + cofferfile.META_SIZE + head[0]
        head[1] = 0
        out.append(struct.pack("<8I", *head) + blob[pos + cofferfile.META_SIZE:end])
        pos = end
    with pytest.raises(AuthenticationError):
        with fernetfile.open(io.BytesIO(b"".join(out)), "rb", fernet_key=key) as f:
            f.read()


def test_suite_0_files_are_still_readable():
    """Files written before the header was authenticated (suite 0)."""
    from fernetfile import FernetCryptor
    key = Fernet.generate_key()
    old = FernetCryptor(fernet_key=key, chunk_size=100)
    old.SUITE_VERSION = 0  # instance only: behaves as the previous release
    old.AAD_SUITE = None
    blob = old.crypt(b"b" * 250) + old.finish(new_file=True)
    with fernetfile.open(io.BytesIO(blob), "rb", fernet_key=key) as f:
        assert f.read() == b"b" * 250


def test_atomic_and_permissions(tmp_path):
    key = Fernet.generate_key()
    path = tmp_path / "x.frnt"
    with fernetfile.open(str(path), "wb", fernet_key=key, atomic=True, permissions=0o600) as f:
        f.write(b"data")
    assert os.stat(path).st_mode & 0o777 == 0o600
    with fernetfile.open(str(path), "rb", fernet_key=key) as f:
        assert f.read() == b"data"
