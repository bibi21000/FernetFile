# AUDITS — Security & Robustness audit reports for FernetFile

This file accumulates the security and robustness audits of FernetFile. Reports are
versioned and dated; **the newest report comes first** and older ones are kept
unmodified below it, so that reports from different auditors can be archived and
compared over time.

The shared engine (`cofferfile`) has the master report, with the cross-project
summary of all findings: [CofferFile/AUDITS.md](https://github.com/bibi21000/CofferFile/blob/main/AUDITS.md).
Findings of the engine are referenced here by their IDs (`F-n` for report v1.0,
`v2-C-n` for report v2.0). Sibling reports: [CofferFile (engine)](https://github.com/bibi21000/CofferFile/blob/main/AUDITS.md) · [AesFile](https://github.com/bibi21000/AesFile/blob/main/AUDITS.md) · [NaclFile](https://github.com/bibi21000/NaclFile/blob/main/AUDITS.md) · [TinkFile](https://github.com/bibi21000/TinkFile/blob/main/AUDITS.md).

| Report | Date | Auditor | Agent / version |
|---|---|---|---|
| **v2.0** (below, first) | 2026-12-12 | Claude (Anthropic) | Claude Sonnet 5.5 (`claude-sonnet-5-5`) |
| v1.0 ([archived](#archived-report-v10--2026-12-12-mistral-ai)) | 2026-12-12 | Vibe Code (Mistral AI) | `zai-glm-5-3-flash-vibe-free` |

---

## Report v2.0 — 2026-12-12

| Field | Value |
|---|---|
| **Report version** | 2.0 (independent second audit; v1.0 is kept below as an archive) |
| **Date** | 2026-12-12 (UTC) |
| **Auditor** | Claude — AI assistant by Anthropic |
| **Agent / model version** | Claude Sonnet 5.5 (`claude-sonnet-5-5`) |
| **Audited repository** | https://github.com/bibi21000/FernetFile — commit `d4e0e51`, branch `main` (HEAD, **unreleased**, see v2-C-6) |
| **Package version** | `fernetfile 1.0.1` (engine `cofferfile` 1.0.1 at `201b99d`) |
| **Scope** | `fernetfile/` sources (421 LOC), `tar`/`zstd` layers, packaging, tests; behaviour through the engine; PyPI sdist vs HEAD |
| **Threat model** | Attacker who can modify/truncate/splice or provide an encrypted file without the key; caller passing hostile or mistyped parameters; resource exhaustion; local attacker on a shared directory; release/supply-chain hygiene |
| **Previous report** | v1.0 — Vibe Code (Mistral AI), archived unmodified below |

Method, environment, evidence and the engine findings (`v2-C-n`) are described in the
**[master report v2.0 of CofferFile](https://github.com/bibi21000/CofferFile/blob/main/AUDITS.md)**; this report adds what is
specific to FernetFile. 

### 1. Executive summary

**Verdict: no critical or high vulnerability.** Fernet gives sound authenticated
encryption per chunk, and the sequence framing around it holds (10 000+ exhaustive
mutations: no plaintext change). Three things deserve attention: FernetFile is
**affected by the suite-0 downgrade v2-C-1** (the header is bound by a plaintext copy
that the suite-0 path never checks); the **Fernet format itself** limits what the
wrapper can promise (AES-128, clear timestamps, base64 malleability); and the
argon2id KDF path has **no cost floor** (v2-C-3).

### 2. Verified strengths

* 10 016 single-bit mutations of a 1 252-byte file: none changed the plaintext; accepted flips are the 800 reserved-word bits and 2–3 base64 padding bits.
* Truncation at all 1 252 offsets, trailing garbage, chunk drop/swap/replay: refused.
* Header downgrade `(0,1)` and `(1,0)`: refused; `(0,0)`: **accepted** (v2-C-1).
* The caller's key buffer is copied (`Fernet(key)`): wiping it afterwards is harmless (regression test).
* No key in errors; malformed keys refused before any file is opened or truncated.

### 3. Findings

**Specific to FernetFile**

| ID | Severity | Finding |
|---|---|---|
| v2-F-1 | Info | Fernet = AES-128-CBC + HMAC-SHA256 with a 256-bit key split in two halves: confidentiality is capped at 128 bits whatever the 256-bit KDF output suggests; overhead measured: +33 % (base64) + 32 bytes header copy per chunk (`chunk_size=1` ⇒ 197× growth) |
| v2-F-2 | Info | Base64 decoding ignores the unused low bits of the last character of a token: 2–3 bit flips per such token are accepted with the *same* plaintext (non-canonical ciphertext). Never an integrity loss (tested exhaustively) |
| v2-F-3 | Low | (= v1 **F-7**, re-verified, documented in `SECURITY.md`) each chunk's token carries its write time in clear (decoded timestamp = now, delta 0 s) |

**Inherited from the engine** (details and evidence in the master report)

| ID | Severity | Applies to FernetFile? |
|---|---|---|
| v2-C-1 | Medium | **Yes** — `(0,0)` header rewrite accepted; the 6-line guard (see master report) closes it and keeps the 6 golden legacy Fernet files readable |
| v2-C-2 | Low | `max_chunk_size` cannot be set through `FernetFile`, `open()`, `.tar` or `.zstd` (`TypeError`, verified): the unauthenticated-allocation cap stays at 64 MiB (measured: 125 MiB of RAM for one hostile 60 MiB chunk) |
| v2-C-3 | Low | argon2id has **no** project floor: `iterations=1, lanes=1, memory_cost=8` (8 KiB) derives a key in ~1 ms; the default profile 2 (3 passes, 256 MiB) is fine |
| v2-C-4 | Low | Whole streams of other files with the same key can be spliced/reordered (verified on FernetFile) |
| v2-C-5 | Low | `atomic=True` fails for destination names longer than 241 bytes |
| v2-C-6 | **Medium** | The PyPI release of `fernetfile` contains none of the hardening (header authentication, salt validation, `0600`, `atomic`, `verify_append`); version number unchanged; `cofferfile` is required without a lower bound |
| v2-C-7 | Low | `SECURITY.md` is the unedited template (no reporting channel) |

**v1.0 items re-verified for FernetFile:** F-1 fixed (`_derive_salt`), F-7 documented as promised in `SECURITY.md` (the rest of that file is still the unedited template, v2-C-7).

### 4. Recommendations

1. Apply the engine's v2-C-1 guard in `FernetCryptor._decrypt_suite_0` (and run the golden files).
2. Add an argon2id cost floor in `derive` (v2-C-3).
3. Document v2-F-1 / v2-F-3 next to the cipher choice: if metadata and 256-bit confidentiality matter, prefer AesFile, NaclFile or TinkFile.
4. Engine: release + lower bound, `max_chunk_size`.

### Tests added

`tests/test_audit_boundaries.py` — 50 tests (47 pass, 3 `xfail(strict=True)`);
suite after the change: **150 passed, 3 xfailed**. Boundaries covered: chunk count and
round-trip at every multiple of `chunk_size` ±1 (0, 1 included); truncation at
**every** offset; trailing garbage around the 32-byte header size; two bit flips of
every byte (only reserved header words may be accepted, never altering the data);
single chunk drop/swap/replay; stream splice (characterization); reader returning
1 byte per read; every header downgrade combination; bad keys never truncating an
existing file; wrong key ⇒ `AuthenticationError`; no key material in errors/`repr`;
`derive()` determinism, salt length boundary **for every frozen KDF profile**,
unknown profiles, password types, empty passwords, Unicode normalization, OWASP
guard on the default profile; zstd layer (empty / exact chunk / truncated); tar layer
(member sizes `0, 1, cs-1, cs, cs+1, 3cs`, empty archive, truncated archive, path
traversal refused); `max_chunk_size` reachability and hostile-header refusal.
The `xfail(strict=True)` tests pin the **open** findings: they fail today for the
intended reason and will turn the run red (XPASS) when the finding is fixed, which
is the cue to remove the marker.

### Report history

| Version | Date | Auditor | Changes |
|---|---|---|---|
| 2.0 | 2026-12-12 | Claude Sonnet 5.5 (`claude-sonnet-5-5`, Anthropic) | Independent audit; findings below; boundary tests added; no production code changed |
| 1.0 | 2026-12-12 | Vibe Code (`zai-glm-5-3-flash-vibe-free`, Mistral AI) | archived below |

---
*End of report v2.0.*

---

<!-- ARCHIVE: report v1.0, kept exactly as delivered by the previous auditor (Vibe Code, Mistral AI). Do not edit; add newer reports ABOVE this line. -->

## Archived report v1.0 — 2026-12-12 (Mistral AI)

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
