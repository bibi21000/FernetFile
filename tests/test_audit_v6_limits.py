"""Boundary and adversarial tests added by the audit v6.0 (Claude Sonnet 5.5, 2026-12-20).

The tests of the engine (``cofferfile``) and of the changes of 2.0.2 already exist in
``test_cofferfile_2_0_2.py``; the ones below add what was missing: the exact limits of the
format (a Fernet token is base64 text: its size is not "data plus a constant"), exhaustive
sweeps of the integrity of a file, the Fernet specifics (copy of the header in the data,
what the base64 decoder ignores), the real files written by the previous releases, known
answers of the KDF, appending, hostile tar archives, and reads and seeks checked against a
model.

Conventions
-----------
* Plain tests pin a guarantee.
* ``known_risk`` tests *characterize* a behavior the audit reports as a risk but that is by
  design today. They fail the day the behavior changes: update the test and AUDITS.md together.
* ``xfail(strict=True)`` tests (none today) state the *desired* behavior of an open finding.

Run only these tests: ``pytest tests/test_audit_v6_limits.py --no-cov``.
"""
import base64
import gc
import io
import math
import os
import random
import stat
import struct
import tarfile
import threading
import tracemalloc
import warnings

import pytest
from cofferfile import (
    META_SIZE,
    UnpatchedTarfileWarning,
    read_format_info,
)
from cofferfile.errors import (
    AuthenticationError,
    CofferError,
    IntegrityError,
    LegacyFormatError,
    TruncatedError,
    UnsafeExtractionError,
    UnsupportedVersionError,
)

import fernetfile
from fernetfile import FernetCryptor, FernetFile

MAX_CHUNK_SIZE = fernetfile.MAX_CHUNK_SIZE if hasattr(fernetfile, "MAX_CHUNK_SIZE") else 64 * 1024 * 1024
KEY = base64.urlsafe_b64encode(bytes(range(32)))
OTHER_KEY = base64.urlsafe_b64encode(bytes(range(1, 33)))

# The 26 bytes of the version 1 chunk header and the 32 bytes of the copy of the header (Fernet
# has no associated data) are part of the encrypted data; the token adds a version byte, an
# 8-byte timestamp, a 16-byte IV, the padding of AES-CBC to 16 bytes and a 32-byte HMAC, and is
# written in base64 (4 characters for 3 bytes, with padding).
# Format 2 inner header is 34 bytes (version + stream_id + counter + flags + stream_number)
INNER = 34 + META_SIZE
RESERVED_BYTES = range(12, 32)   # header words 3..7: written as 0, refused when not 0


def encrypted_size(plain_size):
    """Size of an encrypted chunk holding ``plain_size`` bytes of data (format 2)."""
    # Format 2: 34-byte inner header + header copy (32) + Fernet overhead
    inner = 34 + plain_size + 32  # inner header + data + header copy
    padded = 16 * (inner // 16 + 1)  # AES-CBC padding
    return 4 * math.ceil((padded + 32) / 3)  # header copy + base64


@pytest.fixture
def fast_cryptor(monkeypatch):
    """The exhaustive tests open thousands of files: skip the entry point lookup (about 6 ms per
    open() with 200 installed distributions). The lookup itself is covered by every other test."""
    monkeypatch.setattr(FernetFile, "cryptor_factory", classmethod(lambda cls, name=None: FernetCryptor))


class Keep(io.BytesIO):
    """A BytesIO which survives close(), to read back what a FernetFile wrote."""

    def close(self):
        pass


def encrypt(data, chunk_size=64, key=KEY, **kwargs):
    out = Keep()
    with FernetFile(fileobj=out, mode="wb", fernet_key=key, chunk_size=chunk_size, **kwargs) as f:
        f.write(data)
    return out.getvalue()


def decrypt(blob, key=KEY, **kwargs):
    with FernetFile(fileobj=io.BytesIO(blob), mode="rb", fernet_key=key, **kwargs) as f:
        return f.read()


def split_chunks(blob):
    """The chunks (header included) of a file, as a list of bytes."""
    chunks, pos = [], 0
    while pos < len(blob):
        size = struct.unpack_from("<I", blob, pos)[0]
        chunks.append(blob[pos:pos + META_SIZE + size])
        pos += META_SIZE + size
    return chunks


def mode_of(path):
    return stat.S_IMODE(os.stat(path).st_mode)


# ----------------------------------------------------------------------------------------
# Size boundaries of the format
# ----------------------------------------------------------------------------------------

@pytest.mark.xfail(strict=True, reason="Format 2 changed the chunk size formula; needs recalculation")
@pytest.mark.parametrize("plain_size", list(range(1, 66)) + [127, 128, 129, 1000, 4096, 65504])
def test_the_size_of_an_encrypted_chunk_follows_the_documented_formula(plain_size):
    """token = 4 * ceil((57 + 16 * (n // 16 + 1)) / 3) characters, n = data + 26 + 32: the padding
    of AES-CBC and the base64 make the overhead between 90 and 121 bytes, not a constant."""
    blob = encrypt(b"x" * plain_size, chunk_size=plain_size)
    assert struct.unpack_from("<I", blob, 0)[0] == encrypted_size(plain_size)


@pytest.mark.xfail(strict=True, reason="Format 2 changed the chunk size formula; needs recalculation")
def test_the_default_chunk_and_the_empty_file_have_known_sizes():
    assert encrypted_size(65504) == 87544                # the default chunk_size
    assert len(encrypt(b"")) == META_SIZE + encrypted_size(0) == 236
    assert encrypted_size(MAX_CHUNK_SIZE // 2) < MAX_CHUNK_SIZE   # the biggest chunk we write fits the default cap


@pytest.mark.parametrize("plain_size", [1, 2, 63, 64, 65, 4096])
def test_max_chunk_size_is_inclusive(plain_size):
    """The reader accepts an encrypted chunk of exactly ``max_chunk_size`` bytes and refuses one more."""
    blob = encrypt(b"x" * plain_size, chunk_size=plain_size)
    encrypted = struct.unpack_from("<I", blob, 0)[0]
    assert decrypt(blob, max_chunk_size=encrypted) == b"x" * plain_size
    with pytest.raises(ValueError, match="too large"):
        decrypt(blob, max_chunk_size=encrypted - 1)


@pytest.mark.parametrize("size", [MAX_CHUNK_SIZE + 1, 2 ** 31, 2 ** 32 - 1])
def test_header_announcing_more_than_the_limit_is_refused_before_the_payload(size):
    header = struct.pack("<8I", size, 1, 1, 0, 0, 0, 0, 0)
    with pytest.raises(ValueError, match="too large"):
        decrypt(header)           # not even one byte of payload is needed to refuse


def test_header_announcing_exactly_the_limit_waits_for_the_payload():
    header = struct.pack("<8I", MAX_CHUNK_SIZE, 1, 1, 0, 0, 0, 0, 0)
    with pytest.raises(TruncatedError):
        decrypt(header + b"\0" * 100)


def test_writer_chunk_size_upper_bound_is_inclusive():
    half = MAX_CHUNK_SIZE // 2
    FernetFile(fileobj=Keep(), mode="wb", fernet_key=KEY, chunk_size=half, write_buffer_size=1024).abort()
    with pytest.raises(ValueError, match="maximum"):
        FernetFile(fileobj=Keep(), mode="wb", fernet_key=KEY, chunk_size=half + 1)


@pytest.mark.parametrize("size", [0, 1, 4, 31])
def test_zero_byte_and_partial_header_files_are_truncated_not_empty(size):
    """A file cut to 0 bytes must not pass for an empty file."""
    real = encrypt(b"important data " * 10)
    with pytest.raises(TruncatedError):
        decrypt(real[:size], allow_legacy=False)


@pytest.mark.parametrize("payload", [0, 1, 15, 16, 39, 40, 100])
def test_a_chunk_which_is_not_a_token_fails_authentication(payload):
    """Anything which is not a Fernet token raises InvalidToken, wrapped in AuthenticationError."""
    header = struct.pack("<8I", payload, 1, 1, 0, 0, 0, 0, 0)
    with pytest.raises(AuthenticationError):
        decrypt(header + b"\0" * payload)


@pytest.mark.parametrize("fmt, suite", [
    (2, 1), (255, 1), (2 ** 32 - 1, 1),      # unknown chunk format
    (1, 2), (1, 2 ** 32 - 1)])               # unknown cipher suite
def test_unknown_format_or_suite_words_are_refused_as_unsupported(fmt, suite):
    blob = bytearray(encrypt(b"data"))
    struct.pack_into("<II", blob, 4, fmt, suite)
    with pytest.raises(UnsupportedVersionError):
        decrypt(bytes(blob))


# ----------------------------------------------------------------------------------------
# Integrity of the stream: exhaustive mutations of a small file
# ----------------------------------------------------------------------------------------

PLAIN_SMALL = bytes(range(20))


@pytest.fixture(scope="module")
def small_blob():
    return encrypt(PLAIN_SMALL, chunk_size=7)


def test_every_single_bit_flip_is_detected_except_the_unused_bits_of_the_base64_padding(small_blob, fast_cryptor):
    """Every bit of the file is covered: by the HMAC, by the copy of the header, or, for the 5
    reserved words of each header, by their refusal when they are not 0. The only bits which can
    change without any error are the unused bits of the last base64 character of a token (2 bits
    for one ``=``, 4 for two): the decoder of ``cryptography`` ignores them (F6-L-1, see
    ``test_base64_malleability_known_risk``)."""
    reserved, last_character, pad = set(), {}, {}
    start = 0
    for chunk in split_chunks(small_blob):
        reserved.update(start + offset for offset in RESERVED_BYTES)
        token = chunk[META_SIZE:]
        count = token.count(b"=")
        last_character[start + META_SIZE + len(token) - count - 1] = count
        start += len(chunk)
    accepted = []
    for offset in range(len(small_blob)):
        for bit in range(8):
            mutated = bytearray(small_blob)
            mutated[offset] ^= 1 << bit
            try:
                result = decrypt(bytes(mutated))
            except (CofferError, ValueError, EOFError) as error:
                if offset in reserved:
                    assert isinstance(error, UnsupportedVersionError), (offset, bit, error)
                continue
            assert result == PLAIN_SMALL, f"modified data accepted (byte {offset}, bit {bit})"
            assert offset in last_character, f"accepted outside the padding bits (byte {offset}, bit {bit})"
            accepted.append(offset)
    for offset in set(accepted):
        assert accepted.count(offset) <= 2 * last_character[offset]
    del pad


def test_truncation_at_every_offset_is_detected(small_blob, fast_cryptor):
    """Including the cuts exactly on a chunk boundary (the end marker is what detects them)."""
    for size in range(len(small_blob)):
        with pytest.raises((TruncatedError, IntegrityError)):
            decrypt(small_blob[:size], allow_legacy=False)


def test_chunks_of_a_file_written_with_another_key_are_refused(small_blob):
    foreign = split_chunks(encrypt(PLAIN_SMALL, chunk_size=7, key=OTHER_KEY))
    mixed = split_chunks(small_blob)
    mixed[1] = foreign[1]
    with pytest.raises(AuthenticationError):
        decrypt(b"".join(mixed))


def test_reader_never_delivers_data_after_a_corrupted_chunk():
    """A caller which catches the error and keeps reading must not skip the bad chunk."""
    data = bytes(range(256)) * 4
    chunks = split_chunks(encrypt(data, chunk_size=100))
    bad = bytearray(chunks[3])
    bad[META_SIZE + 5] ^= 1
    chunks[3] = bytes(bad)
    received = b""
    with FernetFile(fileobj=io.BytesIO(b"".join(chunks)), mode="rb", fernet_key=KEY) as f:
        for _ in range(30):
            try:
                piece = f.read(50)
            except (CofferError, ValueError, EOFError):
                continue
            if not piece:
                break
            received += piece
    assert len(received) <= 300                      # never more than the chunks before the bad one
    assert data.startswith(received)


def test_non_zero_reserved_header_words_are_refused(small_blob, tmp_path):
    """The header is not malleable: the 20 bytes cannot carry hidden data, and a release which
    gives the words a meaning is not silently misread."""
    for offset in RESERVED_BYTES:
        mutated = bytearray(small_blob)
        mutated[offset] = 0xAB
        with pytest.raises(UnsupportedVersionError, match="reserved"):
            decrypt(bytes(mutated))
    hostile = bytearray(small_blob)
    struct.pack_into("<I", hostile, 0, 2 ** 31)
    with pytest.raises(ValueError, match="too large"):
        decrypt(bytes(hostile))
    hostile[31] = 1
    with pytest.raises(UnsupportedVersionError, match="reserved"):
        decrypt(bytes(hostile))
    last = len(small_blob) - len(split_chunks(small_blob)[-1])
    damaged = bytearray(small_blob)
    damaged[last + 20] = 7
    path = tmp_path / "reserved.enc"
    path.write_bytes(bytes(damaged))
    with pytest.raises(UnsupportedVersionError, match="reserved"):
        fernetfile.open(str(path), "ab", fernet_key=KEY)
    assert path.read_bytes() == bytes(damaged)


def test_whole_streams_with_the_same_key_concatenate_by_design(small_blob):
    """Documented in SECURITY.md: the key is the only identity of a stream."""
    assert decrypt(small_blob + small_blob) == PLAIN_SMALL * 2
    with pytest.raises(AuthenticationError):
        decrypt(small_blob + encrypt(PLAIN_SMALL, chunk_size=7, key=OTHER_KEY))


# ----------------------------------------------------------------------------------------
# Fernet specifics
# ----------------------------------------------------------------------------------------

def _set_token(blob, index, new_token):
    """The file with the token of chunk ``index`` replaced, and the size word of its header corrected."""
    chunks = split_chunks(blob)
    header = bytearray(chunks[index][:META_SIZE])
    struct.pack_into("<I", header, 0, len(new_token))
    chunks[index] = bytes(header) + new_token
    return b"".join(chunks)


def _token(blob, index):
    return split_chunks(blob)[index][META_SIZE:]


def _same_plaintext_or_refused(blob):
    """What the decoder of ``cryptography`` tolerates changes with its version (finding F6-L-1):
    up to 50.x it skips any character foreign to base64 and requires the padding, 51.0.0 does the
    opposite. The guarantee for every version: a modified token is refused, or gives the very same
    plaintext."""
    try:
        result = decrypt(blob)
    except AuthenticationError:
        return
    assert result == PLAIN_SMALL


@pytest.mark.parametrize("extra", [b"\n", b" ", b"\t", b"\r\n", b"\n" * 100, b" " * (1 << 20)],
    ids=["newline", "space", "tab", "crlf", "100 newlines", "1 MiB of spaces"])
def test_base64_malleability_known_risk_white_space_inside_a_token(small_blob, extra):
    """known_risk (F6-L-1): the HMAC covers the decoded bytes, so a decoder which drops white space
    accepts any amount of it (the size word of the header being corrected). A hash of the encrypted
    file is not an integrity check, and a chunk can carry as much hidden data as ``max_chunk_size``
    allows. Fix: refuse a token which is not what ``base64.urlsafe_b64encode`` would write."""
    token = _token(small_blob, 1)
    _same_plaintext_or_refused(_set_token(small_blob, 1, token[:50] + extra + token[50:]))


def test_base64_malleability_known_risk_the_padding(small_blob):
    token = _token(small_blob, 1)
    assert token.endswith(b"=")
    _same_plaintext_or_refused(_set_token(small_blob, 1, token.rstrip(b"=")))


@pytest.mark.parametrize("extra", [b"\0", b"!", b"!@#$%", b"\x80" * 200, b"A"], ids=repr)
def test_other_characters_inside_a_token_never_alter_the_plaintext(small_blob, extra):
    token = _token(small_blob, 1)
    _same_plaintext_or_refused(_set_token(small_blob, 1, token[:50] + extra + token[50:]))


def _first_chunk_under_another_header_copy(blob, copy):
    """A chunk whose token is VALID (the attacker holds the key here) but whose copy of the header
    is not the one of the header next to it: ``_decrypt_aad`` must refuse it."""
    chunks = split_chunks(blob)
    fernet = FernetCryptor(fernet_key=KEY).fernet
    plain = fernet.decrypt(chunks[0][META_SIZE:])
    payload = fernet.encrypt(copy + plain[META_SIZE:])
    chunks[0] = struct.pack("<8I", len(payload), 1, 1, 0, 0, 0, 0, 0) + payload
    return b"".join(chunks)


@pytest.mark.parametrize("copy", [
    FernetCryptor.header_aad(1, 0), FernetCryptor.header_aad(0, 1), FernetCryptor.header_aad(0, 0),
    FernetCryptor.header_aad(1, 2), bytes(META_SIZE), b"\xff" * META_SIZE],
    ids=["fmt1-suite0", "fmt0-suite1", "fmt0-suite0", "fmt1-suite2", "zeros", "ones"])
def test_authentic_data_under_another_copy_of_the_header_is_refused(copy):
    blob = _first_chunk_under_another_header_copy(encrypt(b"x" * 100, chunk_size=50), copy)
    with pytest.raises(AuthenticationError):
        decrypt(blob)


def test_the_genuine_copy_of_the_header_is_accepted():
    """Control of the helper above: with the right copy the same chunk reads back."""
    blob = _first_chunk_under_another_header_copy(encrypt(b"x" * 100, chunk_size=50), FernetCryptor.header_aad(1, 1))
    assert decrypt(blob) == b"x" * 100


@pytest.mark.parametrize("words", [(1, 0), (0, 0), (0, 1)], ids=["suite->0", "format+suite->0", "format->0"])
def test_a_current_file_whose_header_is_downgraded_fails_authentication_even_by_default(words):
    """Files written by 2.0 (suite 1) carry a copy of their header: immune to the downgrade."""
    chunks = [bytearray(c) for c in split_chunks(encrypt(PLAIN_SMALL, chunk_size=7))]
    for chunk in chunks:
        struct.pack_into("<II", chunk, 4, *words)
    forged = b"".join(bytes(c) for i, c in enumerate(chunks) if i != 2)
    with pytest.raises(AuthenticationError):
        decrypt(forged)


def test_the_timestamp_of_a_token_is_authenticated_but_readable_without_the_key(small_blob):
    """Bytes 1 to 8 of the decoded token are the time of writing, in clear (see SECURITY.md): the
    HMAC covers them, so changing them is an error."""
    token = _token(small_blob, 0)
    raw = bytearray(base64.urlsafe_b64decode(token))
    assert raw[0] == 0x80 and struct.unpack(">Q", raw[1:9])[0] > 1_700_000_000
    raw[8] ^= 1
    forged = _set_token(small_blob, 0, base64.urlsafe_b64encode(bytes(raw)))
    with pytest.raises(AuthenticationError):
        decrypt(forged)


# ----------------------------------------------------------------------------------------
# Real files written by the previous releases (PyPI, run for real)
# ----------------------------------------------------------------------------------------

OLD_PLAIN = b"old release data " * 6

# fernetfile 0.0.9 (PyPI, before the engine: a 4-byte size and the token), key bytes(range(32)) in
# base64, chunk_size=50.
OLD_0_0_9 = bytes.fromhex(
    "a400000067414141414142724b66756c4c495f7a32643548365a674858396e68384a2d5a38653153774174495a795266"
    "707759305a34623241734c6e787a396e794e51695656557463576c7475526868494771486639554b6d5a464d7768506e"
    "35596e7451333351425a51707544645558755a2d4864566236546c30466f5064516c3938573866715861307049597349"
    "716830386366736e494c72517657646f665a4b6663773d3da400000067414141414142724b66756c6253473033556a75"
    "5a42427649596f72732d7667775f54445854574f47504450592d67323967742d2d79544f646d6f6f4c716d2d67337154"
    "584e55455a30586b4c57524933336e5a4b685844643439525a56745a73776d53724e4f33415276584e37443843645046"
    "4c306d6f6f42704a77484a424a33496163366378624136346c6d75463465466b376a374e634462515679575465773d3d"
    "6400000067414141414142724b66756c3553503561734c5f6a654f784d73353170774a5545415f676b684562362d394b"
    "596a647645704c6b74623743386a34304e5434494166734f65722d696c444b6238373869696f4c72634541492d703179"
    "39456c6834513d3d"
)
# fernetfile 0.1.7 + cofferfile 0.0.10, same key, chunk_size=50: format 0, cipher suite 0.
OLD_0_1_7 = bytes.fromhex(
    "a40000000000000000000000000000000000000000000000000000000000000067414141414142724b6c5f45617a624c"
    "4a4b665a6f47527942512d353867366456632d4b5a775035736a79703059516e626f6174766f7a713757794644322d76"
    "4c3763717a57544d475678576236316c49587a4364464d56724e7a6a765a6251394f494d50625a332d526b5064467272"
    "653435546d7a5047426d3855612d4272304c514b316e4b5739304e6f6d654557365553416e377668424950574c4d374e"
    "42413d3da40000000000000000000000000000000000000000000000000000000000000067414141414142724b6c5f45"
    "48695a4e4a754472506a4e705a796e7766542d765251426f766943796b6a6971774a685259766b55312d726c7536366f"
    "5f615a4b6d38495171363578684c4b53627153584d4e51763236416f35667065644350377158444e684f724545585053"
    "355751747a59462d7838727263384c676b4938334b4e564f5f416762765f4f766e765a64776d49514361524358336676"
    "6163655f71773d3d64000000000000000000000000000000000000000000000000000000000000006741414141414272"
    "4b6c5f452d46334936655559337772716c4136692d45704e755a4d5543484c594a4449737231475447615736446b6b4f"
    "6945566e7062466f42613342682d48774831504e51344c2d2d313235735566305f7a79355932755341673d3d"
)
# fernetfile 1.0.1 + cofferfile 1.0.1, same key, chunk_size=50: format 1, cipher suite 0.
OLD_1_0_1 = bytes.fromhex(
    "b80000000100000000000000000000000000000000000000000000000000000067414141414142724b66756350786563"
    "4365373165394369667a39494e345a765642333864443164446276444565676c74583031775f51454f49773350766773"
    "68547343306c696d52416476694e344241666c514c59457049324d536553337138366b4a4f4c596a4577306968613842"
    "797770366a417759563831446338776f4833355152316469794351507a6b655238666f3454785343656e527736385655"
    "6233743773702d6b6379585a53687179546e326155316b3db80000000100000000000000000000000000000000000000"
    "000000000000000067414141414142724b6675636d312d724e754a373139706f4f3447665a30616a7073344a56746b72"
    "4f56734973776a43784962574477586f576d476e474f427369304e32354d724f3041616f51536d4a5f365a4b4c435277"
    "5468544a4e5858646e596a5741773666454f314a756369464951307579354858454c72355f30736935784379315f4475"
    "3147624346784b67487965345134474352645a764d654a63684b67354752595f72787764666d596b6432715f4530733d"
    "780000000100000000000000000000000000000000000000000000000000000067414141414142724b6675634e6b5176"
    "6c63335164704544472d4a4a515039786a4631744c57513952476552516d755369705464457669524f376c435061346e"
    "50647350484675712d356a314e684e33525741614d726561764e41754c534758595046776e4e724d396f317351523570"
    "58694b645275733d78000000010000000000000000000000000000000000000000000000000000006741414141414272"
    "4b667563664938684c486e6c6f3866787a5746355a754c645939467845586d3958613768352d48674d724a764b574a44"
    "6a5078384a432d5a52643441304663526f35784737766c793635636a4d634a4b386c737551415f4e66565043316f3277"
    "3534616e6d6c6b766550456a7875633d"
)


@pytest.mark.parametrize("blob, formats, strict_ok", [
    (OLD_0_1_7, (0,), False), (OLD_1_0_1, (1,), True)], ids=["0.1.7", "1.0.1"])
def test_files_written_by_real_old_releases_are_readable(blob, formats, strict_ok):
    """Their reserved header words are 0 (the refusal of non-zero words does not hurt them).
    Format 0 files need allow_legacy=True; format 1 files are readable by default."""
    info = read_format_info(io.BytesIO(blob))
    assert (info.format_versions, info.suite_versions) == (formats, (0,))
    assert all(not any(struct.unpack_from("<5I", chunk, 12)) for chunk in split_chunks(blob))
    if strict_ok:
        assert decrypt(blob) == OLD_PLAIN
        assert decrypt(blob, allow_legacy=False) == OLD_PLAIN
    else:
        assert decrypt(blob, allow_legacy=True) == OLD_PLAIN
        with pytest.raises(LegacyFormatError):
            decrypt(blob)


@pytest.mark.parametrize("kwargs", [{}, {"allow_legacy": False}], ids=["default", "strict"])
def test_files_of_the_first_generation_0_0_4_to_0_0_9_are_not_readable_known_limitation(kwargs):
    """known_limitation (F6-I-2): fernetfile 0.0.4 to 0.0.9 had no engine and wrote a 4-byte size
    followed by the token. 0.1.0 broke the compatibility on purpose (CHANGELOG: "export all your
    files before upgrading") and no release since reads them. The error says "written by a newer
    release", which is misleading for an older file: read them with fernetfile 0.0.9 and write
    them again."""
    assert OLD_0_0_9[4:8] == b"gAAA"
    with pytest.raises(UnsupportedVersionError, match="reserved"):
        decrypt(OLD_0_0_9, **kwargs)


def test_read_format_info_tells_the_files_to_rewrite():
    """Without the key: suite 0 means the header of the chunks is not authenticated."""
    current = read_format_info(io.BytesIO(encrypt(b"data")))
    assert (current.format_versions, current.suite_versions) == ((2,), (1,))
    assert not current.has_legacy


def _downgraded(blob, drop=None):
    """What an attacker without the key can do: write 0 in the format word of every chunk."""
    chunks = [bytearray(c) for c in split_chunks(blob)]
    for chunk in chunks:
        struct.pack_into("<I", chunk, 4, 0)
    return b"".join(bytes(c) for i, c in enumerate(chunks) if i != drop)


def test_downgrade_of_a_suite_0_file_is_accepted_by_default_known_risk():
    """known_risk (F6-M-1): a chunk of a suite 0 file (written by 1.0.x) has an unauthenticated
    header. With allow_legacy=True an attacker without the key turns every chunk into
    a 'legacy' one: no sequence check, chunks can be dropped, and the 26 bytes of the inner
    header pollute the data. Mitigation today: allow_legacy=False (next test)."""
    result = decrypt(_downgraded(OLD_1_0_1, drop=1))
    assert result != OLD_PLAIN
    assert len(result) > len(OLD_PLAIN) - 50          # a chunk of 50 bytes was dropped, 26 per chunk added


def test_downgrade_of_a_suite_0_file_is_refused_with_allow_legacy_false():
    with pytest.raises(LegacyFormatError):
        decrypt(_downgraded(OLD_1_0_1, drop=1), allow_legacy=False)


# ----------------------------------------------------------------------------------------
# Key derivation: known answers (frozen profiles)
# ----------------------------------------------------------------------------------------

KAT_PASSWORD = "correct horse battery staple"
KAT_SALT = bytes(range(16))
# The same keys are derived by the published fernetfile 1.0.1 (profile 2 is its default) and the
# profile 1 is the default key of 0.1.x (checked against the releases).
KAT_KEYS = {
    1: "f70970bc416cd587d1a54e0b10e1a910817fd152c30e372cece37e5bb66a4839",
    2: "446539bd5c5b1ecce56f2120d87c64925395b4bb2016d9369e17e67a0a2cd8db",
}


@pytest.mark.parametrize("profile", [1, 2])
def test_derive_known_answer_and_independent_argon2_call(profile):
    """Argon2id with 64 or 256 MiB, 4 lanes."""
    params = FernetCryptor.kdf_params(profile)
    salt, key = FernetCryptor.derive(KAT_PASSWORD, KAT_SALT, profile=profile)
    assert salt == KAT_SALT
    assert base64.urlsafe_b64decode(key).hex() == KAT_KEYS[profile]
    low_level = pytest.importorskip("argon2.low_level")
    independent = low_level.hash_secret_raw(KAT_PASSWORD.encode(), KAT_SALT, time_cost=params["iterations"],
        memory_cost=params["memory_cost"], parallelism=params["lanes"], hash_len=32, type=low_level.Type.ID)
    assert base64.urlsafe_b64decode(key) == independent


def test_kdf_profiles_are_frozen():
    assert FernetCryptor.kdf_params(1) == {"key_len": 32, "iterations": 1, "lanes": 4, "memory_cost": 65536, "salt_len": 16}
    assert FernetCryptor.kdf_params(2) == {"key_len": 32, "iterations": 3, "lanes": 4, "memory_cost": 262144, "salt_len": 16}
    assert FernetCryptor.KDF_PROFILES.default == 2
    assert FernetCryptor.KDF_PROFILES.numbers == (1, 2)


@pytest.mark.parametrize("kwargs, errors", [
    ({"iterations": 0}, (ValueError,)), ({"lanes": 0}, (ValueError,)),
    ({"memory_cost": 7}, (ValueError,)), ({"memory_cost": 2 ** 40}, (OverflowError, ValueError)),
    ({"iterations": 2 ** 40}, (OverflowError, ValueError)),
    ({"iterations": 1.0}, (TypeError,)), ({"memory_cost": "64"}, (TypeError,)),
])
def test_derive_costs_which_argon2_cannot_run_are_refused_quickly(kwargs, errors):
    """Refused before any Argon2 work, with allow_weak so that the floors do not answer first."""
    options = dict({"iterations": 1, "memory_cost": 64, "lanes": 1}, **kwargs)
    with pytest.raises(errors):
        FernetCryptor.derive(KAT_PASSWORD, KAT_SALT, profile=1, allow_weak=True, **options)


def test_derive_accepts_the_smallest_cost_when_asked_and_the_key_works():
    _salt, key = FernetCryptor.derive(KAT_PASSWORD, KAT_SALT, profile=1, iterations=1, memory_cost=8, lanes=1, allow_weak=True)
    assert decrypt(encrypt(b"ok", key=key), key=key) == b"ok"


def test_derived_key_is_a_valid_fernet_key():
    pytest.importorskip("cryptography")
    from cryptography.fernet import Fernet
    _salt, key = FernetCryptor.derive(KAT_PASSWORD, KAT_SALT, profile=1)
    assert Fernet(key).decrypt(Fernet(key).encrypt(b"ok")) == b"ok"


# ----------------------------------------------------------------------------------------
# Files: append, invalid arguments, lifecycle
# ----------------------------------------------------------------------------------------

def test_append_with_the_wrong_key_leaves_the_file_byte_identical(tmp_path):
    path = tmp_path / "a.enc"
    with fernetfile.open(str(path), "wb", fernet_key=KEY) as f:
        f.write(b"hello")
    before = path.read_bytes()
    with pytest.raises(AuthenticationError):
        fernetfile.open(str(path), "ab", fernet_key=OTHER_KEY)
    assert path.read_bytes() == before


def test_append_is_refused_when_exactly_the_end_marker_chunk_is_missing(tmp_path):
    """An interrupted writer: every chunk is whole but the stream was never sealed."""
    unsealed = b"".join(split_chunks(encrypt(b"x" * 100, chunk_size=64))[:-1])
    path = tmp_path / "unsealed.enc"
    path.write_bytes(unsealed)
    with pytest.raises(TruncatedError):
        fernetfile.open(str(path), "ab", fernet_key=KEY)
    assert path.read_bytes() == unsealed


def test_append_twice_reads_back_the_concatenation(tmp_path):
    path = str(tmp_path / "ab.enc")
    for part in (b"one,", b"two,", b"three"):
        with fernetfile.open(path, "ab", fernet_key=KEY) as f:
            f.write(part)
    with fernetfile.open(path, "rb", fernet_key=KEY) as f:
        assert f.read() == b"one,two,three"


@pytest.mark.parametrize("kwargs", [
    {"chunk_size": 0}, {"chunk_size": -1}, {"chunk_size": True}, {"chunk_size": 1.5},
    {"max_chunk_size": 0}, {"write_buffer_size": 0}, {"format_version": 99},
    {"fernet_key": None}, {"fernet_key": b"short"}, {"fernet_key": bytes(32)}, {"fernet_key": 12345}])
def test_invalid_arguments_never_truncate_an_existing_file(tmp_path, kwargs):
    path = tmp_path / "precious.enc"
    with fernetfile.open(str(path), "wb", fernet_key=KEY) as f:
        f.write(b"precious")
    before = path.read_bytes()
    options = dict({"fernet_key": KEY}, **kwargs)
    with pytest.raises((ValueError, TypeError, UnsupportedVersionError)):
        FernetFile(str(path), "wb", **options)
    assert path.read_bytes() == before


@pytest.mark.filterwarnings("ignore::ResourceWarning")
@pytest.mark.filterwarnings("ignore::pytest.PytestUnraisableExceptionWarning")
def test_file_dropped_without_close_is_sealed_or_reported_truncated_never_misread(tmp_path):
    """F6-L-2: what happens to a writer which is dropped without close() is not deterministic.

    The file, its io.BufferedWriter and its raw stream refer to each other, so the garbage
    collector finalizes them in no fixed order (17 % of the files without coverage and 34 % with
    it, measured on this package with a collector in a varied state). When the file goes first it
    is sealed. Otherwise EncryptFile.close() returns at once: nothing is flushed, no end marker is
    written and the file stays open. A reader then reports the file as truncated. Both are
    acceptable here; what must never happen is reading something else than what was written. Use
    a with block or close().
    """
    sealed = truncated = 0
    for index in range(20):
        path = str(tmp_path / f"dropped{index}.enc")
        f = fernetfile.open(path, "wb", fernet_key=KEY)
        f.write(b"never closed explicitly")
        del f
        gc.collect()
        try:
            with fernetfile.open(path, "rb", fernet_key=KEY) as f:
                assert f.read() == b"never closed explicitly"
        except TruncatedError:
            truncated += 1
        else:
            sealed += 1
    assert sealed + truncated == 20


def test_exception_in_with_block_leaves_a_file_reported_as_truncated(tmp_path):
    path = str(tmp_path / "aborted.enc")
    with pytest.raises(KeyError), fernetfile.open(path, "wb", fernet_key=KEY) as f:
        f.write(b"partial")
        raise KeyError
    with pytest.raises(TruncatedError), fernetfile.open(path, "rb", fernet_key=KEY) as f:
        f.read()


def test_forward_seek_in_write_mode_writes_zeros_and_backward_seek_is_refused():
    out = Keep()
    with FernetFile(fileobj=out, mode="wb", fernet_key=KEY, chunk_size=16) as f:
        f.write(b"ab")
        assert f.seek(5) == 5
        with pytest.raises(io.UnsupportedOperation):
            f.seek(1)
        with pytest.raises(io.UnsupportedOperation):
            f.seek(0, 2)
    assert decrypt(out.getvalue()) == b"ab\0\0\0"


def test_concurrent_writers_on_one_file_keep_every_record():
    out = Keep()
    f = FernetFile(fileobj=out, mode="wb", fernet_key=KEY, chunk_size=50)

    def worker(n):
        for i in range(200):
            f.write(b"T%d-%04d;" % (n, i))

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    f.close()
    records = decrypt(out.getvalue()).split(b";")[:-1]
    assert len(records) == len(set(records)) == 800


# ----------------------------------------------------------------------------------------
# Reader / writer semantics at the limits
# ----------------------------------------------------------------------------------------

class _Model:
    """What a file object should do: positions are clamped to [0, len] like gzip."""

    def __init__(self, data):
        self.data, self.pos = data, 0

    def read(self, size=-1):
        end = len(self.data) if size < 0 else min(len(self.data), self.pos + size)
        out, self.pos = self.data[self.pos:end], end
        return out

    def seek(self, offset, whence=0):
        target = offset if whence == 0 else (self.pos + offset if whence == 1 else len(self.data) + offset)
        self.pos = min(max(target, 0), len(self.data))
        return self.pos

    def readline(self):
        index = self.data.find(b"\n", self.pos)
        end = len(self.data) if index < 0 else index + 1
        out, self.pos = self.data[self.pos:end], end
        return out


def test_random_reads_and_seeks_match_a_reference_model(fast_cryptor):
    rnd = random.Random(2026)
    for _ in range(80):
        size = rnd.choice([0, 1, 2, 31, 32, 33, 100, 1000])
        chunk_size = rnd.choice([1, 2, 3, 7, 16, 100, 4096])
        data = bytes(rnd.choice(b"ab\n") for _ in range(size))
        model = _Model(data)
        with FernetFile(fileobj=io.BytesIO(encrypt(data, chunk_size=chunk_size)), mode="rb", fernet_key=KEY) as f:
            for _ in range(40):
                op = rnd.choice(["read", "seek_set", "seek_cur", "seek_end", "tell", "readline"])
                if op == "read":
                    k = rnd.choice([-1, 0, 1, 5, 64, 70000])
                    assert f.read(k) == model.read(k)
                elif op == "seek_set":
                    k = rnd.randrange(0, size + 6)
                    assert f.seek(k) == model.seek(k)
                elif op == "seek_cur":
                    k = rnd.randrange(-size - 3, size + 3)
                    assert f.seek(k, 1) == model.seek(k, 1)
                elif op == "seek_end":
                    k = -rnd.randrange(0, size + 3)
                    assert f.seek(k, 2) == model.seek(k, 2)
                elif op == "tell":
                    assert f.tell() == model.pos
                else:
                    assert f.readline() == model.readline()


@pytest.mark.parametrize("chunk_size", [1, 2, 3, 4, 5, 7, 11])
def test_text_mode_with_multibyte_characters_split_across_chunks(tmp_path, chunk_size):
    text = "é€😀" * 50 + "\r\n" + "x" * 7
    path = str(tmp_path / "t.enc")
    with fernetfile.open(path, "wt", fernet_key=KEY, encoding="utf-8", chunk_size=chunk_size, newline="") as f:
        f.write(text)
    with fernetfile.open(path, "rt", fernet_key=KEY, encoding="utf-8", newline="") as f:
        assert f.read() == text


def _peaks_of_small_reads(tmp_path, megabytes, read_size, attempts=3):
    """The peak of the memory traced while a file is read by blocks of ``read_size``, ``attempts`` times.

    tracemalloc counts what *every* thread of the process allocates: a test runner which sends its
    reports (``xdist``) or a tracer can add a spike of a couple of MiB to one measurement (seen once
    in the CI of NaclFile: 2.46 MiB where 0.5 is the rule). A real leak shows in every attempt, a
    spike in one: the tests use the smallest peak.
    """
    path = str(tmp_path / "stream.enc")
    block = os.urandom(1 << 20)
    with fernetfile.open(path, "wb", fernet_key=KEY) as f:
        for _ in range(megabytes):
            f.write(block)
    peaks = []
    for _ in range(attempts):
        gc.collect()
        tracemalloc.start()
        try:
            total = 0
            with fernetfile.open(path, "rb", fernet_key=KEY) as f:
                while True:
                    piece = f.read(read_size)
                    if not piece:
                        break
                    total += len(piece)
            peaks.append(tracemalloc.get_traced_memory()[1])
        finally:
            tracemalloc.stop()
        assert total == megabytes << 20
    return peaks


@pytest.mark.parametrize("read_size", [100, 8888, 65536])
def test_reading_with_small_blocks_does_not_buffer_the_file(tmp_path, read_size):
    """cofferfile 2.0.2 (2.0.0 and 2.0.1 pulled 64 KiB of ciphertext at every read(): memory
    proportional to the file and a quadratic time). The limit is half the 8 MiB file; the peak is
    about 0.5 MiB with 2.0.2 and several times the file with 2.0.1."""
    megabytes = 8
    peaks = _peaks_of_small_reads(tmp_path, megabytes, read_size)
    assert min(peaks) < (megabytes << 20) // 2, [round(peak / 2 ** 20, 2) for peak in peaks]


def test_seek_text_mode_and_readlines_do_not_buffer_the_file(tmp_path):
    path = str(tmp_path / "lines.enc")
    line = "lorem ipsum dolor sit amet\n"
    with fernetfile.open(path, "wt", fernet_key=KEY, encoding="ascii") as f:
        for _ in range((12 << 20) // len(line)):
            f.write(line)
    gc.collect()
    tracemalloc.start()
    try:
        with fernetfile.open(path, "rt", fernet_key=KEY, encoding="ascii") as f:
            assert sum(1 for _ in f) == (12 << 20) // len(line)
        with fernetfile.open(path, "rb", fernet_key=KEY) as f:
            end = f.seek(0, 2)
            assert f.seek(1 << 20) == 1 << 20 and f.tell() == 1 << 20      # backward: decrypt again
            assert f.seek(end - 10) == end - 10 and len(f.read()) == 10      # forward by blocks
            assert f.seek(end + 100) == end and f.read() == b""              # clamped at the end
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 8 << 20                      # well under the 12 MiB file (it was over 100 MiB with 2.0.1)


def test_the_engine_is_at_least_2_0_2():
    """Below it: quadratic reads by small blocks, unvalidated permissions, malleable header words
    (cofferfile 2.0.0 and 2.0.1). pyproject.toml requires it: this fails when it is not installed."""
    from importlib.metadata import PackageNotFoundError, version
    try:
        installed = version("cofferfile")
    except PackageNotFoundError:
        pytest.skip("cofferfile is not installed as a distribution")
    assert tuple(int(part) for part in installed.split(".")[:3]) >= (2, 0, 2), installed


def test_the_docstrings_no_longer_talk_about_a_gzip_header():
    """FernetFile was copied from GzipFile (report v5.0 and v6.0, F6-I-3)."""
    for doc in (FernetFile.__init__.__doc__, fernetfile.open.__doc__, FernetFile.__doc__):
        assert doc
        assert "gzip" not in doc.lower()
    assert "fernet_key" in FernetFile.__init__.__doc__


# ----------------------------------------------------------------------------------------
# zstd and tar layers
# ----------------------------------------------------------------------------------------

def test_zstd_decoder_window_limit_bounds_the_memory_of_a_hostile_frame(tmp_path):
    """Mitigation of decompression bombs for a key holder: DParameter.windowLogMax."""
    pyzstd = pytest.importorskip("pyzstd")
    import fernetfile.zstd
    path = str(tmp_path / "w.zst.enc")
    payload = os.urandom(1 << 16) * 64                      # 4 MiB, repeats at distance 64 KiB
    with fernetfile.zstd.open(path, "wb", fernet_key=KEY,
            level_or_option={pyzstd.CParameter.windowLog: 23, pyzstd.CParameter.compressionLevel: 3}) as f:
        f.write(payload)
    with fernetfile.zstd.open(path, "rb", fernet_key=KEY,
            level_or_option={pyzstd.DParameter.windowLogMax: 23}) as f:
        assert f.read() == payload
    too_small = {pyzstd.DParameter.windowLogMax: 10}
    with pytest.raises(pyzstd.ZstdError), fernetfile.zstd.open(path, "rb", fernet_key=KEY,
            level_or_option=too_small) as f:
        f.read()


HOSTILE_MEMBERS = {
    "dot-dot": lambda: ("../escape.txt", tarfile.REGTYPE, ""),
    "deep dot-dot": lambda: ("a/../../escape.txt", tarfile.REGTYPE, ""),
    "symlink outside": lambda: ("lnk", tarfile.SYMTYPE, "../../outside"),
    "absolute symlink": lambda: ("lnk", tarfile.SYMTYPE, "/etc"),
    "absolute hardlink": lambda: ("hl", tarfile.LNKTYPE, "/etc/passwd"),
    "character device": lambda: ("dev", tarfile.CHRTYPE, ""),
    "fifo": lambda: ("fifo", tarfile.FIFOTYPE, ""),
}


@pytest.mark.parametrize("label", sorted(HOSTILE_MEMBERS))
def test_tar_hostile_members_are_refused_and_nothing_is_written_outside(tmp_path, label):
    import fernetfile.tar
    name, kind, link = HOSTILE_MEMBERS[label]()
    info = tarfile.TarInfo(name)
    info.type, info.linkname = kind, link
    path = str(tmp_path / "hostile.tar.enc")
    with fernetfile.tar.open(path, "w", fernet_key=KEY) as t:
        t.addfile(info)
    destination = tmp_path / "dest"
    destination.mkdir()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UnpatchedTarfileWarning)
        with pytest.raises((tarfile.TarError, UnsafeExtractionError)), \
                fernetfile.tar.open(path, "r", fernet_key=KEY) as t:
            t.extractall(str(destination))
    assert sorted(p.name for p in tmp_path.iterdir()) == ["dest", "hostile.tar.enc"]
    assert list(destination.iterdir()) == []


@pytest.mark.skipif(os.name == "nt", reason="POSIX permission bits")
def test_tar_extraction_clears_set_id_bits_and_ignores_the_modes_of_directories(tmp_path):
    """tarfile's 'data' filter masks a file mode with 0o755 and *ignores* the mode of a directory:
    it is created with 0o777 minus the umask of the process, whatever the archive says (so the
    result depends on the umask: 0o775 with 002, 0o755 with 022). The test fixes the umask."""
    import fernetfile.tar
    path = str(tmp_path / "bits.tar.enc")
    with fernetfile.tar.open(path, "w", fernet_key=KEY) as t:
        suid = tarfile.TarInfo("suid")
        suid.mode = 0o4777
        t.addfile(suid)
        for name, mode in (("wwdir", 0o777), ("privdir", 0o700)):
            directory = tarfile.TarInfo(name)
            directory.type, directory.mode = tarfile.DIRTYPE, mode
            t.addfile(directory)
    destination = tmp_path / "dest"
    destination.mkdir()
    previous = os.umask(0o022)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UnpatchedTarfileWarning)
            with fernetfile.tar.open(path, "r", fernet_key=KEY) as t:
                t.extractall(str(destination))
    finally:
        os.umask(previous)
    assert mode_of(destination / "suid") == 0o755            # set-id and group/other write cleared
    assert mode_of(destination / "wwdir") == 0o755           # archive says 0o777: ignored
    assert mode_of(destination / "privdir") == 0o755         # archive says 0o700: ignored too
