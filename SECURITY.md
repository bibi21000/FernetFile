# Security Policy

## Supported versions

| Version | Supported |
| ------- | --------- |
| 2.0.x   | yes: security fixes are released as 2.0.y |
| < 2.0   | **no**: upgrade. The files written by 1.0.x stay readable, but read them with `allow_legacy=False` and rewrite them (see *Legacy chunks* below and [UPGRADING.md](https://github.com/bibi21000/FernetFile/blob/main/UPGRADING.md)) |

Use `cofferfile` **2.1.0 or later** and `cryptography` **44 or later**. The package still accepts `cofferfile`
2.0.2, but with it a writer dropped without `close()` can seal partial data (with `atomic=True`, replace the previous
file), and a failed write caught by your code can end in a `close()` without error for an unreadable file (finding
F7-M-3 in [AUDITS.md](AUDITS.md)). `cofferfile` 2.0.0 and 2.0.1 also have quadratic small reads and weak argument
checks; `derive()` needs the Argon2id of `cryptography` 44.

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
**chunk header** (cipher suite 1), **provided the file is opened with `allow_legacy=False`**
(see *Legacy chunks* below). See [FORMAT.md](https://github.com/bibi21000/CofferFile/blob/main/FORMAT.md).

It does **not** protect:

* the metadata: the size of the file, the number of chunks and the moments at
  which they were written are visible to whoever holds the file;
* the key: how you store it, rotate it and erase it is up to you. The KDF
  (`derive()`) turns a password into a key, but its **salt and profile are not
  stored in the file**: keep them with your data;
* the identity of a file: a whole stream from another file encrypted with the same
  key can be inserted, replayed or swapped. Bind a name or a record id to the data
  yourself when it matters (see *Documented limits* in [FORMAT.md](https://github.com/bibi21000/CofferFile/blob/main/FORMAT.md));
* **the legacy formats, while `allow_legacy=True`** (the default): files written before cipher suite 1
  have no authenticated sequence number, stream identifier or end marker, so the guarantees on the
  order, the number and the end of the chunks above do not hold for them.
  * A valid legacy chunk encrypted with the same key can be replayed or spliced before or after a
    complete current stream (finding F4-C-1 in [AUDITS.md](AUDITS.md)); the attacker needs a valid
    legacy ciphertext under your key.
  * The header of the chunks of a file written by **1.0.x** (format 1, cipher suite 0) is not
    authenticated: anybody who can modify such a file can rewrite its chunks as legacy ones
    **without the key**, then drop, reorder, duplicate or cut chunks without any error (finding
    F6-M-1, shown on a file written by the published 1.0.1). Read these files with
    `allow_legacy=False` and rewrite them.

  Files written by 2.0 are not affected;
* the **form of the file**: a Fernet token is base64 text, and the decoder of `cryptography` does
  not require the canonical form. White space can be inserted anywhere in a token (the size of
  the chunk header being corrected), the `=` padding is optional and the unused bits of the last
  character can change, all without an error. The data is never altered, but a hash of the
  encrypted file is not an integrity check, and a chunk can carry hidden data (finding F6-L-1);
* anything against someone who holds the key.

Things to do on your side:

* **Streaming.** Data is returned as it is decrypted, and the end-of-stream marker is
  only checked at the end. Do not act on what you read (extract, parse, execute,
  delete the source) before the end was reached without error, or call `verify()`
  first.
* **Untrusted files.** A reader allocates a chunk *before* it can authenticate it.
  The default limit is 64 MiB; pass `max_chunk_size` (for example
  `max_chunk_size=1024 * 1024`) when you open files you do not trust and know the
  `chunk_size` they were written with: an encrypted chunk is **a third bigger** than the data it
  holds, `4 * ceil((57 + 16 * ((chunk_size + 58) // 16 + 1)) / 3)` bytes (87500 for the default
  `chunk_size`, 65504). Combine it with `allow_legacy=False`.
* **tar archives.** `extract()` and `extractall()` use the `data` filter of
  `tarfile`, which was bypassable (CVE-2025-4517, CVE-2026-82049 and others) before Python
  3.10.22, 3.11.17, 3.12.15, 3.13.16 and 3.14.9; Python 3.9 has no upstream fix. Run a patched Python when you
  extract an archive you do not fully trust. Where the interpreter has no extraction
  filter at all, `UnsafeExtractionError` is raised. Do not call `fernetfile.tar.open()` with a text mode:
  `'wt'` empties the archive before raising (finding F7-M-1).
* **Compression bombs.** A few kilobytes can expand to gigabytes (`zstd`, `tar`). Read by blocks and set your own
  limit on the total size and on the size of the members.
* **One writer.** There is no locking: two processes appending at the same time make the file unreadable. An
  exception during an append leaves the whole file unsealed ([recovery](UPGRADING.md#recovering-after-an-interrupted-append)).
* **Legacy chunks.** By default (`allow_legacy=True`) a reader still accepts
  pre-2.0 legacy chunks, and they are accepted wherever they appear: a valid legacy
  chunk encrypted with the same key can be spliced after, or between, current-format
  streams and its plaintext is returned (reproduced, finding F4-C-1 in
  [AUDITS.md](AUDITS.md)). When you open files that may be attacker-modified and
  that you know are in the current format, pass `allow_legacy=False`: any legacy
  chunk is then refused. See [UPGRADING.md](UPGRADING.md) to migrate old files. To find them
  without the key, `cofferfile.read_format_info(file)` has `info.has_legacy` (format 0, the
  0.1.x) or `0 in info.suite_versions` (written by 1.0.x). A 1.0.x file is readable with
  `allow_legacy=False` too, and that is how to read it: it refuses the downgrade of finding
  F6-M-1. Rewrite it by reading it that way and writing it again with 2.x; only a 0.1.x file has
  to be read with the default. Files written by fernetfile 0.0.4 to 0.0.9 are **not readable by
  any release since 0.1.0** (see [UPGRADING.md](UPGRADING.md)).
* **Close what you write.** Use a `with` block or call `close()`. A file dropped without it is
  closed by the garbage collector, in no fixed order: it may be left without its end-of-stream
  marker (and with the last data not written), and a reader then reports it as truncated (finding
  F6-L-2). With `cofferfile` 2.1.0 such a writer is never sealed and a
  `ResourceWarning` is emitted.
* **Permissions.** New files are created with mode 0600; `permissions` is `None` or an `int` from 0
  to `0o777` (`ValueError` otherwise); `atomic=True` writes a
  temporary file in the destination directory and renames it when the file is closed; the umask
  applies to an explicit `permissions` as it does to a plain file.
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
  for the copy of the header (suite 1). The exact size of an encrypted chunk is given above
  (*Untrusted files*).
