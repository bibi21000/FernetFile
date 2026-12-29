"""Boundary tests added by the second security audit (report v2.0, 2026-12-12,
Claude Sonnet 5.5 -- see AUDITS.md). They complement ``test_audit_edges.py``
(report v1.0) and are specific to FernetFile.

* plain tests pin a limit of the public API at (or just past) its boundary;
* ``*_characterization`` tests document the CURRENT behaviour of a point flagged
  by the audit: update them if it is hardened;
* ``xfail(strict=True)`` tests assert the DESIRED behaviour of a finding that is
  still open (id ``v2-X-n`` in AUDITS.md): they XPASS -- and, being strict, fail the
  run -- once the finding is fixed, which tells you to remove the marker.
"""
import gc
import io
import os
import random
import unicodedata

import pytest
from cofferfile import (
    META_SIZE,
    META_STRUCT,
    AuthenticationError,
    CofferError,
    IntegrityError,
    LegacyFormatError,
    TruncatedError,
    UnsupportedVersionError,
)

import fernetfile
import fernetfile.tar
import fernetfile.zstd
from fernetfile import FernetFile, FernetCryptor

CS = 64
PAYLOAD = bytes(range(200))
FAST = {"iterations": 1, "lanes": 1, "memory_cost": 8, "allow_weak": True}   # cheapest accepted KDF cost: the production profiles are slow by design
from cryptography.fernet import Fernet

KEY = Fernet.generate_key()


class Keep(io.BytesIO):
    """BytesIO that survives the close() of the encrypted file."""

    def close(self):
        pass


def enc(data=PAYLOAD, chunk_size=CS, key=None, **kw):
    buf = Keep()
    with FernetFile(fileobj=buf, mode="wb", chunk_size=chunk_size, fernet_key=key or KEY, **kw) as f:
        f.write(data)
    return buf.getvalue()


def dec(blob, key=None, **kw):
    with FernetFile(fileobj=Keep(blob), mode="rb", fernet_key=key or KEY, **kw) as f:
        return f.read()


def chunks(blob):
    pos, out = 0, []
    while pos < len(blob):
        out.append(blob[pos:pos + META_SIZE + META_STRUCT.unpack_from(blob, pos)[0]])
        pos += len(out[-1])
    return out


def rewrite_headers(blob, fmt, suite):
    out = []
    for c in chunks(blob):
        words = list(META_STRUCT.unpack_from(c))
        words[1], words[2] = fmt, suite
        out.append(META_STRUCT.pack(*words) + c[META_SIZE:])
    return b"".join(out)


def zone(blob, offset):
    pos = 0
    for c in chunks(blob):
        if pos <= offset < pos + len(c):
            rel = offset - pos
            if rel < 12:
                return "header", 0
            if rel < META_SIZE:
                return "reserved", 0
            return "payload", pos + len(c) - offset
        pos += len(c)
    raise AssertionError(offset)


# ------------------------------------------------------------------ chunking

@pytest.mark.parametrize("length", [0, 1, CS - 1, CS, CS + 1, 2 * CS, 2 * CS + 1])
def test_chunk_count_and_round_trip_around_chunk_size_multiples(length):
    data = bytes(random.Random(length).randrange(256) for _ in range(length))
    blob = enc(data)
    assert len(chunks(blob)) == -(-length // CS) + 1  # data chunks + ONE end marker
    assert dec(blob) == data


def test_truncation_at_every_offset_is_detected():
    blob = enc()
    for cut in range(len(blob)):
        with pytest.raises(TruncatedError):
            dec(blob[:cut])


@pytest.mark.parametrize("extra, error", [(1, TruncatedError), (META_SIZE - 1, TruncatedError),
    (META_SIZE, CofferError), (META_SIZE + 1, CofferError)])
def test_trailing_garbage_boundaries(extra, error):
    with pytest.raises(error):
        dec(enc() + b"\0" * extra)


def test_two_bit_flips_per_byte_never_change_the_plaintext():
    """Only the unauthenticated zones accept a flip, and then the data is unchanged:
    the reserved header words (F-4), and the unused low bits of Fernet's last base64 character (v2-F-2)."""
    payload = PAYLOAD[:100]
    blob = enc(payload, chunk_size=40)
    for offset in range(len(blob)):
        for bit in (offset % 8, (offset * 3 + 1) % 8):
            mutated = bytearray(blob)
            mutated[offset] ^= 1 << bit
            try:
                data = dec(bytes(mutated))
            except Exception:  # noqa: BLE001
                continue
            assert data == payload, f"plaintext changed (offset {offset}, bit {bit})"
            where, from_end = zone(blob, offset)
            assert where == "reserved" or (where == "payload" and from_end <= 4), (offset, where, from_end)


def test_a_single_chunk_cannot_be_dropped_swapped_or_replayed():
    c = chunks(enc())
    for forged in (c[:2] + c[1:], [c[1], c[0]] + c[2:], c[:1] + c[2:], c[:-1]):
        with pytest.raises(CofferError):
            dec(b"".join(forged))


def test_whole_streams_can_be_spliced_and_reordered_characterization():
    """v2-C-4 (engine, Low): each stream only proves itself, so streams of other
    files written with the same key can be inserted, and streams reordered."""
    a, b = enc(b"A" * 100), enc(b"B" * 100)
    assert dec(a + b) == b"A" * 100 + b"B" * 100
    assert dec(b + a) == b"B" * 100 + b"A" * 100


def test_reader_returning_one_byte_per_read():
    class Dribble(Keep):
        def read(self, size=-1):
            return super().read(1)

    with FernetFile(fileobj=Dribble(enc()), mode="rb", fernet_key=KEY) as f:
        assert f.read() == PAYLOAD


# ----------------------------------------------- downgrade of the chunk header

@pytest.mark.parametrize("fmt, suite", [(0, 1), (1, 0), (0, 0)])
def test_downgrade_refused_with_allow_legacy_false(fmt, suite):
    with pytest.raises((LegacyFormatError, IntegrityError)):
        dec(rewrite_headers(enc(), fmt, suite), allow_legacy=False)


@pytest.mark.parametrize("fmt, suite", [(0, 1), (1, 0)])
def test_partial_downgrade_is_refused_by_default(fmt, suite):
    with pytest.raises(CofferError):
        dec(rewrite_headers(enc(), fmt, suite))


def test_downgrade_00_must_be_refused_by_default():
    """FINDING v2-C-1 (engine, FIXED, refines F-3): the header is bound by a COPY in the
    plaintext, which the suite-0 path used not to check. Rewriting both header words to 0
    made every chunk a 'legacy' chunk. Expected, and now true: refused."""
    with pytest.raises(CofferError):
        dec(rewrite_headers(enc(), 0, 0))


def test_forged_removal_after_downgrade_must_not_be_accepted():
    """v2-C-1 (FIXED), impact version: drop a data chunk and the end marker."""
    c = chunks(rewrite_headers(enc(), 0, 0))
    with pytest.raises(CofferError):
        dec(b"".join(c[:1] + c[2:-1]))  # no chunk 1, no end marker


# ---------------------------------------------------------------- the key

def test_a_bad_key_never_truncates_an_existing_file(tmp_path):
    path = tmp_path / "precious.enc"
    path.write_bytes(b"PRECIOUS")
    for bad in [b"short", KEY[:-4] + b"!!!!", os.urandom(32), "not a key"]:
        with pytest.raises(Exception):  # noqa: B017 - the type depends on the backend
            FernetFile(str(path), "wb", fernet_key=bad)
        assert path.read_bytes() == b"PRECIOUS"


def test_missing_key_is_refused():
    with pytest.raises(ValueError):
        FernetFile(fileobj=Keep(), mode="wb")


def test_wrong_key_is_an_authentication_error():
    with pytest.raises(AuthenticationError):
        dec(enc(), key=Fernet.generate_key())


def test_key_material_is_not_in_repr_or_errors():
    secret = KEY.decode()
    f = FernetFile(fileobj=Keep(), mode="wb", fernet_key=KEY)
    assert secret not in repr(f) + str(vars(f))
    f.close()
    with pytest.raises(Exception) as info:  # noqa: B017
        FernetFile(fileobj=Keep(), mode="wb", fernet_key=KEY[:-4] + b"!!!!")
    assert secret not in repr(info.value) + str(info.value)


def test_wiping_the_callers_key_buffer_after_opening_changes_nothing():
    """Regression guard (v2-A-1 is AesFile only): the Fernet object copies the key."""
    key = bytearray(KEY)
    buf = Keep()
    try:
        f = FernetFile(fileobj=buf, mode="wb", fernet_key=key)
    except (TypeError, ValueError):
        pytest.skip("a bytearray key is refused")
    key[:] = bytes(len(key))
    f.write(b"top secret" * 10)
    f.close()
    assert dec(buf.getvalue()) == b"top secret" * 10


# --------------------------------------------------------------- derive()

def test_derive_is_deterministic_and_the_key_is_usable():
    salt = os.urandom(FernetCryptor.kdf_params()["salt_len"])
    s1, k1 = FernetCryptor.derive("pw", salt=salt, **FAST)
    s2, k2 = FernetCryptor.derive("pw", salt=salt, **FAST)
    assert s1 == s2 == salt and k1 == k2
    assert FernetCryptor.derive("pw2", salt=salt, **FAST)[1] != k1
    assert dec(enc(key=k1), key=k1) == PAYLOAD


@pytest.mark.parametrize("profile", FernetCryptor.KDF_PROFILES.numbers)
def test_salt_length_boundary_for_every_profile(profile):
    n = FernetCryptor.kdf_params(profile)["salt_len"]
    with pytest.raises((ValueError, TypeError)):
        FernetCryptor.derive("pw", salt=os.urandom(n - 1), profile=profile, **FAST)
    salt, _ = FernetCryptor.derive("pw", salt=os.urandom(n), profile=profile, **FAST)
    assert len(salt) == n


def test_unknown_profile_is_refused():
    for bad in (0, max(FernetCryptor.KDF_PROFILES.numbers) + 1, -1, "1", 1.5):
        with pytest.raises(UnsupportedVersionError):
            FernetCryptor.derive("pw", profile=bad, **FAST)


def test_password_types_and_emptiness():
    salt = os.urandom(FernetCryptor.kdf_params()["salt_len"])
    keys = {FernetCryptor.derive(p, salt=salt, **FAST)[1] for p in ("pw", b"pw", bytearray(b"pw"), memoryview(b"pw"))}
    assert len(keys) == 1
    for bad in ("", b"", bytearray()):
        with pytest.raises(ValueError):
            FernetCryptor.derive(bad, salt=salt, **FAST)
    for bad in (None, 1234, 1.5, ["pw"]):
        with pytest.raises(TypeError):
            FernetCryptor.derive(bad, salt=salt, **FAST)


def test_unicode_normalization_boundary():
    """Same text, two spellings of 'e acute': two keys unless normalize= is given."""
    salt = os.urandom(FernetCryptor.kdf_params()["salt_len"])
    nfc, nfd = "caf\u00e9", unicodedata.normalize("NFD", "caf\u00e9")
    assert nfc != nfd
    assert FernetCryptor.derive(nfc, salt=salt, **FAST)[1] != FernetCryptor.derive(nfd, salt=salt, **FAST)[1]
    assert (FernetCryptor.derive(nfc, salt=salt, normalize="NFC", **FAST)[1]
            == FernetCryptor.derive(nfd, salt=salt, normalize="NFC", **FAST)[1])
    with pytest.raises(ValueError):
        FernetCryptor.derive(nfc, salt=salt, normalize="NFX", **FAST)


def test_default_kdf_profile_meets_the_owasp_minimum():
    """Regression guard on the DEFAULT profile (frozen old profiles may be lower)."""
    p = FernetCryptor.kdf_params()
    assert p["memory_cost"] >= 19 * 1024 and p["iterations"] >= 2


# ------------------------------------------------- zstd and tar layers

def test_zstd_layer_empty_exact_and_truncated():
    for data in (b"", b"x", os.urandom(CS), os.urandom(CS + 1)):
        buf = Keep()
        with fernetfile.zstd.open(buf, "wb", fernet_key=KEY, chunk_size=CS) as f:
            f.write(data)
        with fernetfile.zstd.open(Keep(buf.getvalue()), "rb", fernet_key=KEY) as f:
            assert f.read() == data
    blob = buf.getvalue()
    for cut in range(0, len(blob), 7):
        with pytest.raises((CofferError, EOFError)):
            with fernetfile.zstd.open(Keep(blob[:cut]), "rb", fernet_key=KEY) as f:
                f.read()


@pytest.mark.parametrize("size", [0, 1, CS - 1, CS, CS + 1, 3 * CS])
def test_tar_layer_member_sizes_around_chunk_size(tmp_path, size):
    import tarfile
    data = os.urandom(size)
    src = tmp_path / "member.bin"
    src.write_bytes(data)
    arc = str(tmp_path / "a.tar.enc")
    with fernetfile.tar.open(arc, "w", fernet_key=KEY, chunk_size=CS) as t:
        t.add(str(src), arcname="member.bin")
    with fernetfile.tar.open(arc, "r", fernet_key=KEY) as t:
        assert t.extractfile(t.getmember("member.bin")).read() == data
    blob = open(arc, "rb").read()
    with pytest.raises((CofferError, EOFError, tarfile.TarError)):
        with fernetfile.tar.open(Keep(blob[:-1]), "r", fernet_key=KEY) as t:
            t.extractfile(t.getmember("member.bin")).read()


def test_tar_layer_empty_archive_round_trips(tmp_path):
    arc = str(tmp_path / "empty.tar.enc")
    with fernetfile.tar.open(arc, "w", fernet_key=KEY):
        pass
    with fernetfile.tar.open(arc, "r", fernet_key=KEY) as t:
        assert t.getmembers() == []


def test_tar_extraction_refuses_path_traversal(tmp_path):
    import tarfile
    arc = str(tmp_path / "evil.tar.enc")
    with fernetfile.tar.open(arc, "w", fernet_key=KEY) as t:
        info = tarfile.TarInfo("../escaped.txt")
        info.size = 3
        t.addfile(info, io.BytesIO(b"bad"))
    out = tmp_path / "out"
    out.mkdir()
    with fernetfile.tar.open(arc, "r", fernet_key=KEY) as t:
        with pytest.raises((tarfile.TarError, CofferError)):
            t.extractall(str(out))
    assert not (tmp_path / "escaped.txt").exists()


# --------------------------------------------- reachability of the DoS cap

def test_max_chunk_size_must_be_reachable_from_the_public_class():
    with FernetFile(fileobj=Keep(enc()), mode="rb", fernet_key=KEY, max_chunk_size=1024) as f:
        assert f.read() == PAYLOAD


def test_hostile_chunk_larger_than_the_cap_is_refused_before_buffering():
    from cofferfile import EncryptFile
    header = META_STRUCT.pack(4096, 1, 1, 0, 0, 0, 0, 0)
    with EncryptFile(None, "rb", fileobj=Keep(header), cryptor="fernet", max_chunk_size=1024, fernet_key=KEY) as f:
        with pytest.raises(ValueError, match="too large"):
            f.read()


# ---------------------------------------------------------- Fernet specifics

def test_chunk_timestamps_are_readable_without_the_key_characterization():
    """F-7 (documented): each chunk is a raw Fernet token whose 8-byte timestamp is in
    clear. Anyone with the file learns WHEN it was written."""
    import base64
    import struct
    import time
    token = base64.urlsafe_b64decode(chunks(enc())[0][META_SIZE:])
    assert abs(struct.unpack(">Q", token[1:9])[0] - time.time()) < 60


def test_base64_padding_bits_are_malleable_characterization():
    """v2-F-2 (Info): base64 decoding ignores the unused low bits of a token's last
    character, so a few ciphertext bytes can change without any effect: the file is
    not canonical. Never a plaintext change (see the exhaustive flip test). Some versions
    of ``cryptography`` (51.0.0) refuse these changes: that is fine too."""
    blob = enc()
    start = 0
    for c in chunks(blob):
        for off in range(len(c) - 4, len(c)):
            for bit in range(8):
                mutated = bytearray(blob)
                mutated[start + off] ^= 1 << bit
                try:
                    assert dec(bytes(mutated)) == PAYLOAD
                except CofferError:
                    pass
        start += len(c)


def test_overhead_per_chunk_is_documented():
    """Fernet is base64 (+33%) and suite 1 embeds a 32-byte header copy."""
    plain = len(chunks(enc(bytes(CS), chunk_size=CS))[0]) - META_SIZE
    assert 1.33 * (CS + 26 + 32) < plain < 1.33 * (CS + 26 + 32) + 100


def test_derive_argon2_cost_floor_is_the_weakest_frozen_profile():
    """FINDING v2-C-3 (FIXED): argon2id had no project floor (1 pass, 8 KiB derived a
    key in ~1 ms). ``memory_cost`` and ``iterations`` are now floored at the weakest
    frozen profile (64 MiB, 1 pass); ``allow_weak=True`` lifts it on purpose."""
    assert FernetCryptor.kdf_floors() == {"iterations": 1, "memory_cost": 64 * 1024}
    with pytest.raises(ValueError, match="memory_cost=8 "):
        FernetCryptor.derive("pw", iterations=1, lanes=1, memory_cost=8)
    with pytest.raises(ValueError, match="allow_weak"):
        FernetCryptor.derive("pw", memory_cost=64 * 1024 - 1)
    with pytest.raises(ValueError, match="iterations=0"):
        FernetCryptor.derive("pw", iterations=0)
    assert FernetCryptor.derive("pw", iterations=1, memory_cost=64 * 1024)[1]      # at the floor
    salt, key = FernetCryptor.derive("pw", iterations=1, lanes=1, memory_cost=8, allow_weak=True)
    assert dec(enc(key=key), key=key) == PAYLOAD
    with pytest.raises(ValueError):                  # allow_weak does not turn off the backend
        FernetCryptor.derive("pw", iterations=0, lanes=1, memory_cost=8, allow_weak=True)

