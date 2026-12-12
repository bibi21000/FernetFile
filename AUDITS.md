# AUDITS — Security & Robustness audit reports for FernetFile

This file accumulates the security and robustness audits of FernetFile. Each
report is versioned and dated; new reports are appended below the last one,
so that reports can be archived and compared over time.

The shared engine (`cofferfile`) has its own report:
[CofferFile/AUDITS.md](https://github.com/bibi21000/CofferFile/blob/main/AUDITS.md) —
findings of the engine that also apply here are referenced by its IDs (F-n).
Sibling reports: [AesFile](https://github.com/bibi21000/AesFile/blob/main/AUDITS.md),
[NaclFile](https://github.com/bibi21000/NaclFile/blob/main/AUDITS.md),
[TinkFile](https://github.com/bibi21000/TinkFile/blob/main/AUDITS.md).

---

## Report v1.0 — 2026-12-12

| Field | Value |
|---|---|
| **Report version** | 1.0 |
| **Date** | 2026-12-12 (UTC) |
| **Auditor** | Vibe Code — async software-engineering agent (Mistral AI) |
| **Agent / model version** | `zai-glm-5-3-flash-vibe-free` |
| **Audited repository** | https://github.com/bibi21000/FernetFile (commit `4141021`, branch `main`) |
| **Package version** | `fernetfile` 1.0.1 (engine: `cofferfile` 1.0.1) |
| **Scope** | `fernetfile/` sources (325 LOC: `__init__.py`, `tar.py`, `zstd.py`), packaging metadata, test suite |
| **Threat model** | An attacker who can modify or provide an encrypted file without knowing the key; a caller who passes hostile or mistyped parameters; resource exhaustion via hostile files |

### 1. Executive summary

**Verdict: no critical or high vulnerability found.** FernetFile is a thin,
correct wrapper around the hardened `cofferfile` engine. Since Fernet has no
associated-data concept, the project works around it cleanly: cipher suite 1
embeds a copy of the chunk header in front of the plaintext (inside the
Fernet token, hence covered by its HMAC) and the reader compares it with the
header it found using `hmac.compare_digest` — a tampered header fails with
`AuthenticationError` (verified, including a constant-time comparison).
The main project-specific finding is **inherent to the Fernet format**: the
token carries its creation **timestamp in clear**, so anyone holding the
file — not the key — can read when every chunk was written (F-7).

| Severity | Count |
|---|---|
| Critical / High | 0 |
| Medium | 2 (inherited from the engine: F-3, F-5) |
| Low | 4 (F-7, F-1, F-6, F-8) |
| Info | 3 (F-2 variant, F-4, F-9) |

### 2. Method and environment

Full read of the three modules; decoding of Fernet tokens extracted from
chunk payloads; tampering tests through the public API (payload, header,
wrong key); KDF boundary probing; full test suite run; `ruff`, `bandit`
(clean), `pip-audit`. Environment: Python 3.12.14, Linux,
`cryptography` 51.0.1, `cofferfile` 1.0.1.

### 3. Design review — what holds up

* **Fernet per chunk.** Each chunk is an independent Fernet token
  (AES-128-CBC + HMAC-SHA256, versioned format of `cryptography`). No nonce
  management is needed (CBC IV is random and covered by the HMAC) — no
  misuse surface.
* **Header authentication without AAD (suite 1).** The writer prepends
  `Cryptor.header_aad(format_version, suite)` to the plaintext before the
  Fernet encryption; the reader decrypts, then compares the recovered prefix
  with the expected header using `hmac.compare_digest`. Verified: flipping
  the format-version word of a chunk header → `AuthenticationError`, which
  is also an `InvalidToken` so existing `except InvalidToken` code keeps
  working (verified).
* **Key handling.** `FernetCryptor.__init__` validates the key through
  `Fernet(key)` *before* any file is opened: a bad key no longer truncates
  an existing file (verified). The key is never echoed in error messages.
* **KDF.** Versioned, frozen Argon2id profiles: 1 (1 pass, 64 MiB — the
  original default) and 2 (3 passes, 256 MiB — RFC 9106 "second recommended
  option", the current default). The `cryptography>=43.0.0` pin is exactly
  right: Argon2id was added to `cryptography` in 43.0. Known-answer and
  profile-equivalence tests exist in the suite.

### 4. Findings

| ID | Severity | Where | Finding |
|---|---|---|---|
| F-7 | **Low — Documented** | Fernet format (all chunks) | **Per-chunk write timestamps leak in clear.** A Fernet token is `version ‖ timestamp ‖ IV ‖ ciphertext ‖ HMAC`: the 8-byte timestamp is authenticated but **not encrypted**, and chunk payloads are raw tokens. Anyone holding the file can read when each chunk was written (verified: decoded timestamp = current time). This leaks activity patterns (when the file grew, when it was appended). **Documented:** inherent to the Fernet format, cannot be fixed without abandoning Fernet tokens; a note was added to `SECURITY.md`. Characterized by `tests/test_audit_edges.py::test_chunk_timestamps_are_readable_without_the_key_characterization`. |
| F-1 | **Low** (variant) — Fixed | `FernetCryptor.derive` | Caller-supplied **salt below the profile length accepted**: the backend refuses an empty salt (Argon2id requires ≥ 8 bytes) but an 8-byte salt is accepted although the library always generates 16 (`salt_len`). **Fixed in the engine:** `derive()` now uses `Cryptor._derive_salt` — a salt must be bytes-like and at least `salt_len` (16) bytes, otherwise `ValueError`/`TypeError`. Verified by `tests/test_audit_edges.py::test_derive_refuses_salts_below_the_profile_length`. |
| F-2 | **Info** | `FernetCryptor.derive` | Cost overrides are bounded by the backend floors (verified: `iterations=0`, `memory_cost < 8×lanes` raise `ValueError`), so this wrapper is *not* exposed to the engine's unbounded-override issue — but nothing prevents a caller from choosing a deliberately weak cost; document the expectation. |
| F-3 | **Medium** (residual, confirmed) | engine | **Legacy downgrade via the unauthenticated chunk header** while `allow_legacy=True` (default). Applies to FernetFile files exactly as to the engine. |
| F-4 | **Info** | engine | Reserved header words ignored and unauthenticated. |
| F-5 | **Medium** (hygiene) | engine | **New files inherit the umask** (0644) instead of 0600. |
| F-6 | **Low** (UX) | engine | Confusing error paths (`IndexError` for an unknown cryptor, `FileNotFoundError: ''` with no filename/fileobj). |
| F-8 | **Low** | engine | `write_buffer_size` not validated by the library. |
| F-9 | **Info** | engine | TOCTOU window between the append-mode tail check and the final open (mitigated by `nofollow=True`). |

### 5. Supply chain

`pip-audit`: **no known vulnerabilities** in `cryptography` 51.0.1 or
`cofferfile` 1.0.1. `cryptography` is actively maintained and the
`>= 43.0.0` floor is correct and meaningful (Argon2id availability).
`bandit`: clean.

### 6. Test suite

Full suite: **103 passed** (84 before this audit + 19 added, then the
remediation pass hardened the F-1 characterization into a negative test).
The new `tests/test_audit_edges.py` covers key validation boundaries, error
hygiene, no-truncation-on-bad-key, tamper/wrong-key detection (payload and
header), `AuthenticationError` ↔ `InvalidToken` compatibility, Argon2id cost
floors, unknown profile, empty password, the hardened F-1
(`test_derive_refuses_salts_below_the_profile_length`) and the F-7
timestamp disclosure proof.

### 7. Prioritized recommendations

After the remediation pass, the remaining items in priority order:

1. **F-3** — plan the `allow_legacy=False` default after a rewrite pass
   (engine).
2. **F-2** — the deliberately-weak-cost caveat is documented; the backend
   floors (`iterations=0`, `memory_cost < 8×lanes` refused) still hold.

### 8. Report history

| Version | Date | Auditor | Changes |
|---|---|---|---|
| 1.0 | 2026-12-12 | Vibe Code (`zai-glm-5-3-flash-vibe-free`, Mistral AI) | Initial full audit; 9 findings; 19 boundary tests added (`tests/test_audit_edges.py`) |
| 1.0 (updated in place) | 2026-12-12 | Vibe Code (`zai-glm-5-3-flash-vibe-free`, Mistral AI) | Remediation pass: F-1 **fixed** via the engine (`_derive_salt`), F-7 **documented** in `SECURITY.md`; wrapper tests aligned with the engine's F-6 error contract; suite at 103 passed |

---
*End of report v1.0.*
