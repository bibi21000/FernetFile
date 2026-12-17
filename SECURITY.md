# Security Policy

## Supported versions

| Version | Supported |
| ------- | --------- |
| 2.0.x   | yes: security fixes are released as 2.0.y |
| < 2.0   | **no**: upgrade. The files written by 1.0.x stay readable (see [UPGRADING.md](https://github.com/bibi21000/CofferFile/blob/main/UPGRADING.md)) |

## Reporting a vulnerability

**Please do not open a public issue** for a vulnerability.

Use the private reporting of GitHub: on the page of the repository, *Security* tab, then
*Report a vulnerability*, or directly
<https://github.com/bibi21000/FernetFile/security/advisories/new>.

Please give the version of the package and of Python, what you expected and what
happens, and a minimal reproduction (a file and the key to open it, when it is
about the format). Say whether it breaks confidentiality, integrity (a modified,
removed, reordered or replayed chunk read without error) or availability
(memory, disk, CPU).

This is a project maintained by one person, on a best-effort basis: expect an
acknowledgement within about a week and no fixed deadline for the fix. A confirmed
vulnerability is fixed in a new release, published with a GitHub security advisory
and an entry in [CHANGELOG.md](CHANGELOG.md); the reporter is credited unless they
prefer not to be.

## What is protected, and what is not

With the key, the library protects the **confidentiality and the integrity** of
the data, of the **order and number of the chunks**, of the **end of the stream**
(a truncated, reordered or spliced stream raises an error) and, since 2.0, of the
**chunk header** (cipher suite 1). See [FORMAT.md](https://github.com/bibi21000/CofferFile/blob/main/FORMAT.md).

It does **not** protect:

* the metadata: the size of the file, the number of chunks and the moments at
  which they were written are visible to whoever holds the file;
* the key: how you store it, rotate it and erase it is up to you. The KDF
  (`derive()`) turns a password into a key, but its **salt and profile are not
  stored in the file**: keep them with your data;
* the identity of a file: a whole stream from another file encrypted with the same
  key can be inserted, replayed or swapped. Bind a name or a record id to the data
  yourself when it matters (see *Documented limits* in [FORMAT.md](https://github.com/bibi21000/CofferFile/blob/main/FORMAT.md));
* anything against someone who holds the key.

Things to do on your side:

* **Streaming.** Data is returned as it is decrypted, and the end-of-stream marker is
  only checked at the end. Do not act on what you read (extract, parse, execute,
  delete the source) before the end was reached without error, or call `verify()`
  first.
* **Untrusted files.** A reader allocates a chunk *before* it can authenticate it.
  The default limit is 64 MiB; pass `max_chunk_size` (for example
  `max_chunk_size=1024 * 1024`) when you open files you do not trust and know the
  `chunk_size` they were written with.
* **tar archives.** `extract()` and `extractall()` use the `data` filter of
  `tarfile`, which was bypassable (CVE-2025-4517 and related CVEs) before Python
  3.9.23, 3.10.18, 3.11.13, 3.12.11 and 3.13.4. Run a patched Python when you
  extract an archive you do not fully trust. Where the interpreter has no extraction
  filter at all, `UnsafeExtractionError` is raised.
* **Legacy chunks.** By default (`allow_legacy=True`) a reader still accepts
  pre-2.0 legacy chunks, and they are accepted wherever they appear: a valid legacy
  chunk encrypted with the same key can be spliced after, or between, current-format
  streams and its plaintext is returned (reproduced, finding F4-C-1 in
  [AUDITS.md](AUDITS.md)). When you open files that may be attacker-modified and
  that you know are in the current format, pass `allow_legacy=False`: any legacy
  chunk is then refused. See [UPGRADING.md](UPGRADING.md) to migrate old files.
* **Permissions.** New files are created with mode 0600; `atomic=True` writes a
  temporary file in the destination directory and renames it when the file is closed.
  It protects against partial writes, **not** against another local user who can
  write in that directory: use a directory only you can write to (finding F4-C-2
  in [AUDITS.md](AUDITS.md)).

The reports in [AUDITS.md](AUDITS.md) were produced with AI models: they record what
was checked and what was found, they are **not** the certification of an independent
audit.

## Fernet token timestamps (finding F-7, F4-I-1 in report v4.0)

A Fernet token is `version ‖ timestamp ‖ IV ‖ ciphertext ‖ HMAC`: the 8-byte
timestamp is authenticated but **not encrypted**. FernetFile stores one raw
token per chunk, so anyone holding the file, not the key, can read when
each chunk was written (when the file was created, grown or appended to).
This leaks activity patterns and is inherent to the Fernet format: it cannot
be fixed without abandoning Fernet tokens (see finding F-7 in
[AUDITS.md](AUDITS.md), characterized by
`tests/test_audit_edges.py::test_chunk_timestamps_are_readable_without_the_key_characterization`).
If this metadata leak matters to your use case, use a package without
clear-text per-chunk metadata (AesFile, NaclFile or TinkFile).

## Other Fernet specifics

* Fernet is AES-128-CBC with HMAC-SHA256, and a 256-bit key is split in two halves:
  the confidentiality is capped at 128 bits whatever the size of the key.
* Tokens are base64 text: about 33 % bigger than the data, plus 32 bytes per chunk
  for the copy of the header (suite 1).
