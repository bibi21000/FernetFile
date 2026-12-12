# Security Policy

## Supported Versions

Use this section to tell people about which versions of your project are
currently being supported with security updates.

| Version | Supported          |
| ------- | ------------------ |
| 5.1.x   | :white_check_mark: |
| 5.0.x   | :x:                |
| 4.0.x   | :white_check_mark: |
| < 4.0   | :x:                |

## Fernet token timestamps (finding F-7)

A Fernet token is `version ‖ timestamp ‖ IV ‖ ciphertext ‖ HMAC`: the 8-byte
timestamp is authenticated but **not encrypted**. FernetFile stores one raw
token per chunk, so anyone holding the file — not the key — can read when
each chunk was written (when the file was created, grown or appended to).
This leaks activity patterns and is inherent to the Fernet format: it cannot
be fixed without abandoning Fernet tokens (see finding F-7 in
[AUDITS.md](AUDITS.md), characterized by
`tests/test_audit_edges.py::test_chunk_timestamps_are_readable_without_the_key_characterization`).
If this metadata leak matters to your use case, use a wrapper without
clear-text per-chunk metadata (CofferFile, AesFile, NaclFile or TinkFile).

## Reporting a Vulnerability

Use this section to tell people how to report a vulnerability.

Tell them where to go, how often they can expect to get an update on a
reported vulnerability, what to expect if the vulnerability is accepted or
declined, etc.
