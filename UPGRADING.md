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
| chunk format (integrity of the sequence) | header word 1 of every chunk | `CURRENT_FORMAT_VERSION` (1, set by the engine) | all versions |
| cipher suite (algorithm, nonce layout, header authentication) | header word 2 of every chunk | `FernetCryptor.SUITE_VERSION` (1) | all versions |
| key derivation profile | **nowhere** - your application keeps it | strongest profile (2) | all profiles, `derive(profile=n)` |

## What changed in recent releases

* **Suite 1 (header authentication)** — Fernet has no associated data, so a
  copy of the 32-byte chunk header is put at the start of the encrypted data,
  where the HMAC of Fernet authenticates it (cost: 32 bytes per chunk). A
  modified header fails the authentication and raises `AuthenticationError`.
  Files of the previous releases (suite 0) are still readable; rewrite them to
  get the protection.
* **KDF** — the default profile is 2 (Argon2id, 3 iterations, 256 MiB); the
  same password and salt give a different key than with the previous default.
* **2026-12 audit** — no code change; the audit documented that Fernet tokens
  carry a clear-text timestamp (readable without the key — inherent to the
  Fernet format, see finding F-7 in [AUDITS.md](AUDITS.md)).
* **2026-12 hardening (implemented)** — `derive()` now validates a
  caller-supplied `salt` (bytes-like, at least `salt_len` = 16 bytes, else
  `ValueError`/`TypeError`; `None` still generates a random salt): an 8-byte
  salt used to be accepted although the library itself always generates 16.
  The backend floors the Argon2id costs; the frozen profiles are untouched.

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
In short: `info.has_legacy` tells you a file must be rewritten; once every
file is rewritten, refuse the legacy format with
`fernetfile.open(path, "rb", fernet_key=key, allow_legacy=False)`.

The engine-level hardening is implemented (files default to mode 0600,
`derive()` validates its salts and floors the scrypt costs) and applies to
this wrapper too. Still planned: `allow_legacy=False` becoming the default
for reads — see the *Planned hardening* section of the engine's
[UPGRADING.md](https://github.com/bibi21000/CofferFile/blob/main/UPGRADING.md).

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
