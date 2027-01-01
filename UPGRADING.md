# Upgrading FernetFile

FernetFile is part of the [CofferFile](https://github.com/bibi21000/CofferFile)
family: the chunk format, the cipher-suite versioning and the KDF-profile rules
are defined and documented in the engine's
[UPGRADING.md](https://github.com/bibi21000/CofferFile/blob/main/UPGRADING.md).
This file only lists what is specific to the Fernet wrapper. The security
audit of 2026-12 lives in [AUDITS.md](AUDITS.md).

Three independent things are versioned:

| what | where stored | written by default | read |
|------|--------------|--------------------|------|
| chunk format (integrity of the sequence) | header word 1 of every chunk | `CURRENT_FORMAT_VERSION` (2, set by the engine) | all versions |
| cipher suite (algorithm, nonce layout, header authentication) | header word 2 of every chunk | `FernetCryptor.SUITE_VERSION` (1) | all versions |
| key derivation profile | **nowhere** - your application keeps it | strongest profile (2) | all profiles, `derive(profile=n)` |

## Upgrading to 3.0

`fernetfile` 3.0 needs Python 3.11+ and `cofferfile` 3.

### Compatibility

| file written by | read by 3.0 | read by 2.x |
|---|---|---|
| before 1.0 (format 0) | only with `allow_legacy=True` | see the 2.x notes below |
| 1.0.x (format 1, suite 0) | yes | yes |
| 2.0, 2.1 (format 1, suite 1) | yes | yes |
| 3.0 (format 2) | yes | **no** (`UnsupportedVersionError`) |
| 3.0 with `format_version=1` | yes | yes |

Keys and KDF profiles do not change.

### Procedure

1. Move to Python 3.11 or later.
2. Upgrade `fernetfile` and `cofferfile` together.
3. Upgrade **every reader before the first writer**. During a rolling upgrade, write with `format_version=1`.
4. Convert the files you keep (optional):
   `cofferf convert --cipher fernet --key-file KEY --dry-run FILE...`, then with `--backup` instead of `--dry-run`.

### What may break in your code

| change | what to do |
|---|---|
| `allow_legacy` is `False` | convert the legacy files, or pass `allow_legacy=True` |
| appending to a 1.x / 2.x file with format 2 is refused | convert it, or append with `format_version=1` |
| `cat a b` of two files is refused | append with mode `'a'` |
| a second appender raises `BlockingIOError` (POSIX) | retry, or serialise the writers |
| `close()` leaves your `fileobj` open | close it yourself |
| symbolic links are refused when writing | pass `nofollow=False` |
| tar mode `'a'` works and rewrites the archive | remove the handling of `io.UnsupportedOperation` |
| encrypted chunks are bigger | review a `max_chunk_size` set close to `chunk_size` |

New arguments: `context=` and `anchor=`. The full list is in the engine's
[UPGRADING.md](https://github.com/bibi21000/CofferFile/blob/main/UPGRADING.md).

## What changed

### In 2.1.0 (coming from 2.0.0)

No change of the file format nor of the keys. The engine must be upgraded:
`pip install -U "fernetfile>=2.1.0"` installs `cofferfile` 2.1.0 or later.

* `fernetfile.tar.open()` raises `ValueError` for a text mode;
* the mode `'a'` of `fernetfile.tar`, which never worked, raises `io.UnsupportedOperation` at once;
* a `with` block of a tar archive left by an exception now closes the archive (without sealing it);
* `allow_legacy`, `allow_weak` and the `unsafe` of `extract()` must be `True` or `False` (`0` raises `TypeError`);
* a writer which is garbage collected without `close()` is never sealed, and emits `ResourceWarning`;
* after a failed `write()` or `flush()`, `close()` raises `OSError` and the file stays unsealed;
* Python 3.9, and older patch releases of the others, emit `UnpatchedTarfileWarning` when extracting.

### In 2.0 (coming from 1.0.x)

2.0 is a major release: the files it writes use cipher suite 1 and **can not be
read by 1.0.x** (`UnsupportedVersionError`), while 2.0 reads every file written
by 1.0.x. Keys derived from a password are unchanged (same default profile, same
frozen profiles). Upgrade the programs which read the files first, together with
`cofferfile` (this package requires `cofferfile>=2.1.0,<3` and `cryptography>=44.0.0`: the
2.0.0 published on PyPI declared `cofferfile>=2.0.0` and `cryptography>=43.0.0`, which allow
an engine with quadratic reads and a `cryptography` without Argon2id, so install 2.1.0 or later).

* **Suite 1 (header authentication)** — Fernet has no associated data, so a
  copy of the 32-byte chunk header is put at the start of the encrypted data,
  where the HMAC of Fernet authenticates it (cost: 32 bytes per chunk). A
  modified header fails the authentication and raises `AuthenticationError`.
  Files written by 1.0.x (suite 0) are still readable; rewrite them to
  get the protection.
* **2026-12 audit** — no code change; the audit documented that Fernet tokens
  carry a clear-text timestamp (readable without the key — inherent to the
  Fernet format, see finding F-7 in [AUDITS.md](AUDITS.md)).
* **2026-12 hardening (implemented)** — `derive()` now validates a
  caller-supplied `salt` (bytes-like, at least `salt_len` = 16 bytes, else
  `ValueError`/`TypeError`; `None` still generates a random salt): an 8-byte
  salt used to be accepted although the library itself always generates 16.
  Explicit `iterations` and `memory_cost` are refused below the weakest frozen profile (1 pass,
  64 MiB; finding v2-C-3) unless `allow_weak=True` (same key); the frozen profiles are untouched.
* **Downgrade guard (finding v2-C-1)** — a suite 1 chunk whose format and suite words were both rewritten to 0 used to be accepted as a legacy chunk, without any check of the sequence. It is now refused (`AuthenticationError`). Nothing which is written changes. Found before the release: no published version has a cipher suite 1, so none was affected. Needs the 2.0 `cofferfile` (`Cryptor._refuse_header_copy`).
* **`max_chunk_size`** (finding v2-C-2) — new option of `open()`, of the class and of the `zstd` and
  `tar` layers: the biggest encrypted chunk a reader accepts (default 64 MiB). Lower it for files you do
  not trust. The `atomic=True` temporary name (v2-C-5), the entry point check (F-13) and the
  `UnpatchedTarfileWarning` (v2-C-12) come from the engine: see its UPGRADING.md and [SECURITY.md](SECURITY.md).

### In 1.0 (coming from an older release)

* **Files written by fernetfile 0.0.4 to 0.0.9** (the first generation, before the
  engine) cannot be read by any release since 0.1.0: their chunks are a 4-byte
  little-endian size followed by the Fernet token, with no header and no end marker.
  Reading them with 2.x raises `UnsupportedVersionError` ("written by a newer
  release, or corrupted"), which is misleading for an older file. They can be read with
  `cryptography` alone and written again. A truncated file cannot be told apart in
  this format, so check what you read by other means:

  ```python
  import struct

  import fernetfile
  from cryptography.fernet import Fernet


  def read_first_generation(path, key):
      """The data of a file written by fernetfile 0.0.4 to 0.0.9."""
      fernet, parts = Fernet(key), []
      with open(path, "rb") as f:
          data = f.read()
      position = 0
      while position < len(data):
          (size,) = struct.unpack_from("<I", data, position)
          position += 4
          parts.append(fernet.decrypt(data[position:position + size]))
          position += size
      return b"".join(parts)


  with fernetfile.open("new.fernet", "wb", fernet_key=key) as f:
      f.write(read_first_generation("old.fernet", key))
  ```


* **KDF** — since 1.0, the default profile is 2 (Argon2id, 3 iterations, 256 MiB); the
  same password and salt give a different key than with the previous default.

## Keys derived from a password

The salt and the profile are not stored in the encrypted file: keep them with
your data. Explicit `iterations`, `lanes` and `memory_cost` (KiB) override the
profile; a caller-supplied salt must be at least 16 bytes (`salt_len`) — the
backend (cryptography) itself only requires 8.

| profile | parameters | notes |
|---------|-----------|-------|
| 1 | Argon2id, 1 iteration, 64 MiB | the first releases |
| 2 | Argon2id, 3 iterations, 256 MiB | **current default** |

```python
# Opening old data: pass the profile explicitly with the old salt
salt = load_salt_from_somewhere()
_, key = fernetfile.FernetCryptor.derive(password, salt, profile=1)

# Migrating: derive a new key with a new salt, rewrite the file, and store
# the profile with the salt.
salt, new_key = fernetfile.FernetCryptor.derive(password)
save(salt=salt, profile=fernetfile.FernetCryptor.KDF_PROFILES.default)
```

## Legacy files and strict mode

Read the full recipes (finding the old files with
`cofferfile.read_format_info`, streaming rewrite, deployment order) in the
engine's [UPGRADING.md](https://github.com/bibi21000/CofferFile/blob/main/UPGRADING.md).
In short: a file must be rewritten when `info.has_legacy` is true (format 0
chunks, written by 0.1.x) or `0 in info.suite_versions` (written by 1.0.x: its headers are not
authenticated, so anybody who can modify the file can drop or reorder its chunks without the key
when it is read with the default `allow_legacy=True`; `info.is_current` only looks at the chunk
format). A 1.0.x file is readable with `allow_legacy=False` too, which refuses that
forgery: read it that way, and write it again with 2.x. Once every
file is rewritten, refuse the legacy format with
`fernetfile.open(path, "rb", fernet_key=key, allow_legacy=False)`.

The engine-level hardening is implemented (files default to mode 0600,
`derive()` validates its salts and floors the KDF costs) and applies to
this wrapper too. Still planned: `allow_legacy=False` becoming the default
for reads — see the *Hardening from the security audits* section of the engine's
[UPGRADING.md](https://github.com/bibi21000/CofferFile/blob/main/UPGRADING.md).

## Recovering after an interrupted append

An exception (or a crash) during an append leaves the file without its final
end-of-stream marker: `read()` raises `TruncatedError` and a new append is refused.
The sessions written before are still there. Read the chunks one by one, keep what
comes before the error, and write it into a new file. For a `fernetfile.zstd` file:

```python
import fernetfile
import pyzstd


def recover(path, key):
    """Return (data read before the error, the error or None)."""
    data, decompressor = [], pyzstd.EndlessZstdDecompressor()
    source = fernetfile.FernetFile(path, "rb", fernet_key=key)
    try:
        while block := source.read1(65536):
            data.append(decompressor.decompress(block))
    except Exception as error:
        return b"".join(data), error
    finally:
        source.close()
    return b"".join(data), None
```

For a file written without compression, keep `block` itself instead of decompressing
it. What you recover may include a part of the interrupted session: check it.
To avoid the situation, rewrite the whole file with `atomic=True` instead of appending.

## For maintainers

* **Add a KDF profile**: append a frozen-literal entry to
  `FernetCryptor.KDF_PROFILES` and make it the `default`; never edit an
  existing profile. Compute the known-answer keys with the new profile and add
  them to `tests/test_kdf.py`, then add a row to the table above.
* **Change the cipher**: move the current `_decrypt` logic to
  `_decrypt_suite_1`, implement the new `_encrypt` / `_decrypt` and bump
  `SUITE_VERSION`. Fernet has no associated data: keep the
  header-copy-then-compare pattern (`_encrypt_aad` / `_decrypt_aad`), with a
  32-byte-per-chunk cost.
* **Key format**: a `fernet_key` is a Fernet key (32 random bytes,
  url-safe-base64-encoded); the key itself is never echoed in error messages.
