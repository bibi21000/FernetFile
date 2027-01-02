# Change Log

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](http://keepachangelog.com/)
and this project adheres to [Semantic Versioning](http://semver.org/).

## [Unreleased]


## [3.0.1] - 2027/01/02

### Security

- Added security audit report v8.0 to `AUDITS.md` (aligned with cofferfile 3.0 engine fixes v11-C-1, v11-C-2).


## [3.0.0] - 2027/01/01

### Breaking

- Requires Python >= 3.11 and `cofferfile>=3.0.0,<4`: chunk format 2, `allow_legacy=False`, `nofollow`
  when writing, the caller's file object is not closed. Files of 1.x and 2.x stay readable.

### Added

- `context` and `anchor` arguments; tar `'a'` mode.

### Changed

- The zstd and tar layers are those of `cofferfile`.

### Tests and documentation

- The behaviour shared by the cipher packages is tested by `cofferfile_tests`
  (`tests/test_contract.py`), with the golden files of the releases before 1.0, 1.x, 2.0 and 2.1.
- README, UPGRADING and the documented chunk sizes are updated for format 2.
- `open()` accepts `write_buffer_size`, like the constructor.


## [2.1.0] - 2026/12/29

### Fixed

- **A bad zstd or tar option no longer empties the existing file**, with or without `atomic=True` (found by the
  `cofferfile` audit v8.0, v8-C-2). The options of a `w` or `x` opening are tried on a scratch buffer before
  the file is opened, and a constructor which fails later calls `abort()` before `close()`.
- The constructor docstrings of `FernetFile` and of `fernetfile.zstd.FernetFile` no longer describe a gzip file header; they describe the name of the file object, `allow_legacy`, `permissions` and the size of an encrypted chunk (audit F6-I-3, F6-I-1).
- `test_small_reads_keep_the_memory_bounded` takes the smallest of 3 measurements: `tracemalloc` counts what every thread allocates and a test runner can add a spike (audit F6-I-5).
- `README.md`: the `tar.bz2` example could overwrite the target file and then fail (`mode='wb'`), extracted
  without protection and did not abort on an exception (audit F7-M-2).
- `fernetfile.tar.open()` with a text mode no longer empties the existing archive: with `'wt'` it was truncated
  before an `AttributeError`. Every text mode now raises `ValueError` before any file is touched (audit F7-M-1).
- `fernetfile.tar.TarFile`: a `with` block left by an exception now closes its files (and removes the temporary
  file of `atomic=True`) instead of waiting for the garbage collector; nothing is sealed (audit F7-L-1).
- `fernetfile.tar`: the mode `'a'`, which never worked, is refused with a clear `io.UnsupportedOperation` before
  any file is touched; on a new path it used to leave an empty stream (audit F7-L-2).
- Patch leftovers (`tar.py.rej`, `zstd.py.rej`) are no longer packaged (audit F7-L-3).

### Added

- `AUDITS.md`: report v6.0 (dynamic audit: fuzzing of the container, boundary tests, compatibility with every previous release, the dependency bounds).
- `tests/conftest.py` prints the versions of `cofferfile`, `fernetfile`, `cryptography`, `pyzstd` and `coverage`, and where `cofferfile` was imported from, in the header of every run: the log of a CI then says which engine it ran.
- `tests/test_audit_v6_limits.py`: boundary and adversarial tests (the exact size of an encrypted chunk, exhaustive bit-flip and truncation sweeps, the copy of the header, the malleability of the base64 token, real files written by fernetfile 0.0.9, 0.1.7 and 1.0.1, known answers of both KDF profiles, appending, reads and seeks checked against a reference model, hostile tar members).
- `AUDITS.md`: report v7.0 (pre-release audit).
- `tests/test_audit_v7_perverse.py`: fault injection on every write, stalling and one-byte sources, truncation
  at every offset, abandoned writers, hostile arguments, the README `tar.bz2` example. Its guarantees on dropped
  writers and stalling sources need `cofferfile` 2.1.0.

### Changed

- **Requires `cofferfile>=2.1.0,<3`** (audit F7-M-3). With 2.0.2 a writer dropped without `close()` sealed partial
  data (with `atomic=True`, replaced the previous file), and a failed write caught by the caller could end in a
  `close()` without error for an unreadable file. Coming with 2.1.0: `allow_legacy`, `allow_weak` and `unsafe` must be
  booleans; a dropped writer emits `ResourceWarning`; `close()` raises `OSError` after a failed write.
- Requires `cryptography>=44.0.0` (2.0.0 declared `cofferfile>=2.0.0,<3` and `cryptography>=43.0.0`). `cofferfile` 2.0.0 and 2.0.1 also read by small blocks in a time quadratic in the size of the file (32 MiB with `read(8888)`: 9.1 s and 80 MiB, 0.38 s and 0.5 MiB with 2.0.2), accept any `permissions` (`-1` created a file with the mode `0o7777`) and accept a modified reserved word of the chunk header; with `cryptography` 43, `derive()` failed with a `ModuleNotFoundError` because Argon2id only exists since 44 (audit F6-M-2). With `atomic=True` the umask now applies to an explicit `permissions`, like for a plain file.

### Security

- Files written by 1.0.x (format 1, cipher suite 0, the 1.0.1 on PyPI included) can be altered without the key when they are read with the default `allow_legacy=True`: the header of their chunks is not authenticated, so every chunk can be turned into a legacy one and chunks can be dropped, reordered or cut without any error. Read them with `allow_legacy=False` and rewrite them with 2.x. The files written by 2.0 are not affected, and nothing can be done in the code for the old ones (audit F6-M-1, an extension of F4-C-1). Documented in `SECURITY.md`, `UPGRADING.md` and `README.md`.
- A Fernet token can be altered without the key and without an error: depending on the version of `cryptography`, white space or other foreign bytes inserted in it, a missing `=` padding, the unused bits of its last character. The data is never altered, but the file is malleable (audit F6-L-1). Documented in `SECURITY.md`.
- Extracting untrusted tar archives needs Python 3.10.22, 3.11.17, 3.12.15, 3.13.16, 3.14.9 or later
  (CVE-2026-82049 and others); Python 3.9 has no upstream fix (audit F7-M-4).

### Documentation

- `SECURITY.md`, `README.md` and `UPGRADING.md`: the guarantees on the order, the number and the end of the chunks do not hold at stream boundaries while `allow_legacy=True` (the default); `max_chunk_size` must be at least the size of an encrypted chunk (`4 * ceil((57 + 16 * ((chunk_size + 58) // 16 + 1)) / 3)` bytes); a writer must be closed (`with` or `close()`: the order in which the garbage collector finalizes a file dropped without it is not fixed, audit F6-L-2); the engine and `cryptography` versions.
- `UPGRADING.md`: a recipe to read the files of fernetfile 0.0.4 to 0.0.9, which no release since 0.1.0 reads (audit F6-I-2); the link to the upgrade notes of `SECURITY.md` points to this repository.
- `README.md`, `SECURITY.md` and `UPGRADING.md`: engine 2.1.0, patched Python versions, limits found by audit v7.0,
  recovery after an interrupted append.


## [2.0.0] - 2026/12/13

### Added

- Cipher suite 1: a copy of the header is put in front of the data, where the HMAC of Fernet covers it (32 bytes per chunk).
- New options of `open()` and of the constructors: `atomic`, `verify_append` (default `True`), `permissions` and `nofollow`.
- `max_chunk_size` option of `open()`, of the class and of the `zstd` and `tar` layers: the biggest encrypted chunk a reader accepts, 64 MiB by default (finding v2-C-2).
- `derive(allow_weak=...)` and `derive(normalize=...)` (Unicode normalization form applied to a `str` password before it is encoded; off by default, so no key changes).
- `SECURITY.md` (supported versions, private reporting of vulnerabilities, what is and is not protected).

### Changed

- Requires `cofferfile>=2.0.0,<3`.
- **Files written by 2.0 can not be read by 1.0.x** (`UnsupportedVersionError: Unsupported cipher suite 1`): cipher suite 1 is written by default. 2.0 reads every file written by 1.0.x and by the original release. Appending with 2.0 to a 1.0.x file makes it unreadable by 1.0.x. Upgrade the readers first: look at UPGRADING.md.
- New files are created with mode 0600 whatever the umask (use `permissions=` for another mode). Existing files are never touched.
- `derive()` refuses an empty password (`ValueError`), and explicit cost overrides are floored (see below). The salt was already validated by the backend. Keys derived with the default or the frozen profiles are unchanged.
- A wrong key or modified data raises `AuthenticationError`, which is also an instance of the error of the crypto backend (existing `except` clauses still work).
- An exception leaving the `with` block of a writer aborts the file: a reader reports it as truncated (`TruncatedError`) instead of accepting a partial file.
- Invalid zstd option keys raise `TypeError` (they were silently dropped).
- The `tar` classes honour `chunk_size` (it was replaced by the default).
- Release process: a tag `vX.Y.Z` triggers the GitHub workflow (build, TestPyPI rehearsal that never blocks, PyPI with Trusted Publishing, GitHub release). `make release` runs the checks, regenerates the doc, then pushes the commit and the tag; manual `twine upload` is refused (no provenance attestation).
- Explicit `iterations` and `memory_cost` of `derive()` below the weakest frozen profile (1 pass, 64 MiB) are refused (finding v2-C-3); `allow_weak=True` accepts them and gives the same key.

### Documentation

- UPGRADING.md has a 1.0.x to 2.0 section.


## [1.0.1] - 2026/12/07

### Changed

- pypi duplicate


## [1.0.0] - 2026/12/06

### Added

- Add support for python 3.13 and 3.14

### Changed

- Use new file format (Can break your old crypted files. Look at UPGRADING.md and test it)


## [0.1.6] - 2025/03/02

### Changed

- Update derivation function


## [0.1.5] - 2025/02/24

### Changed

- Test github publishing


## [0.1.4] - 2025/02/24

### Changed

- Test github publishing


## [0.1.3] - 2025/02/22

### Added

 - Add key derivation function (experimental)


## [0.1.1] - 2025/02/13

### Added

- Add test for small files


## [0.1.0] - 2025/02/11

Important !!!

This release break compatibility with old ones because of the change of the size
of the meta-informations !!! Export all your files before upgrading

### Added

### Changed

- Split for support of other cryptographic tools

### Removed


## [0.0.9] - 2025-02-09

### Added

- Add FernetStore and open method

### Changed

- Fix fileobj propagation


## [0.0.8] - 2025-02-07

### Added

- Test for lzma
- Failing test for gzip : io.UnsupportedOperation: Negative seek in write mode not supported
- Failing tests for tar append ... normal
- Add fast and furious zstd FernetFile class and open function

### Changed

- Change raised exceptions to io.* ones


## [0.0.7] - 2025-02-05

### Added

- Test for encrypting existing file
- Add documentation

### Removed

- Remove unused mtime parameter


## [0.0.6] - 2025-02-05

### Changed

- Update classifiers


## [0.0.5] - 2025-02-05

### Changed

- Fix tests
- Update doc

### Removed

- Support for python 3.8
- Support for python 3.13 (codecov-cli not compatible)


## [0.0.4] - 2025-02-04

### Changed

- Fix packaging


## [0.0.3] - 2025-02-04

### Changed

- Update doc
- Update test


## [0.0.2] - 2025-02-02

### Added

- Initial release
