# AUDITS — Security & Robustness audit reports for FernetFile

This file accumulates the security and robustness audits of FernetFile. Reports are
versioned and dated; **the newest report comes first** and older ones are kept
unmodified below it, so that reports from different auditors can be archived and
compared over time.

The shared engine (`cofferfile`) has the master report, with the cross-project
summary of all findings: [CofferFile/AUDITS.md](https://github.com/bibi21000/CofferFile/blob/main/AUDITS.md).
Findings of the engine are referenced here by their IDs (`F-n` for report v1.0,
`v2-C-n` for report v2.0, `F4-x-n` for v4.0, `F5-x-n` for v5.0; `F-7` = `v2-F-3` = `F4-I-1`). Sibling reports: [CofferFile (engine)](https://github.com/bibi21000/CofferFile/blob/main/AUDITS.md) · [AesFile](https://github.com/bibi21000/AesFile/blob/main/AUDITS.md) · [NaclFile](https://github.com/bibi21000/NaclFile/blob/main/AUDITS.md) · [TinkFile](https://github.com/bibi21000/TinkFile/blob/main/AUDITS.md).

| Report | Date | Auditor | Agent / version |
|---|---|---|---|
| **v5.0** (below, first) | 2026-12-17 | Claude (Anthropic) | Claude Sonnet 5.5 |
| v4.0 | 2026-12-17 | OpenAI | GPT-6 (ChatGPT) |
| v3.0 | 2026-12-12 | OpenAI | GPT-6 (ChatGPT) |
| v2.0 | 2026-12-12 | Claude (Anthropic) | Claude Sonnet 5.5 |
| v1.0 | 2026-12-12 | Vibe Code (Mistral AI) | zai-glm-5-3-flash-vibe-free |

---

## Report v5.0 — 2026-12-17

| Field | Value |
|---|---|
| **Report version** | 5.0 — verification and correction pass on report v4.0 |
| **Date** | 2026-12-17 |
| **Auditor** | Claude (Anthropic) |
| **Agent / model version** | Claude Sonnet 5.5 (same model family as the author of report v2.0: this pass is **not** independent of v2.0) |
| **Repository** | https://github.com/bibi21000/FernetFile |
| **Reviewed baseline** | `c9c39c949c6a11453e1de085c1af36443c201d78` (`main`, commit "Update circleci" on top of the merge of the v4.0 audit, `5f7f6dd`) |
| **Package version** | `fernetfile 2.0.0` (repository) — **PyPI still serves `1.0.1`**, see F5-M-1 |
| **Engine used for the checks** | `cofferfile 2.0.1` from PyPI (v4.0 reviewed 2.0.0), `cryptography 51.0.1`, `pyzstd 0.20.1`, Python 3.12.3 |
| **Scope** | Claims of report v4.0 re-checked against the repository, CI and release configuration; dynamic verification of F4-C-1; status of the findings of v2.0 and v3.0; `SECURITY.md` consistency |
| **Method** | Configuration and source review, test execution, targeted reproduction, query of the PyPI JSON API and of the Git tags |
| **Dynamic verification** | Test suite run: **170 passed** (Python 3.12.3 only; its `tarfile` is older than the patched releases, so the tar tests print `UnpatchedTarfileWarning`). F4-C-1 and v2-C-5 reproduced or not as described below. No fuzzing, no race reproduction (F4-C-2), no run on the other Python versions of the matrix. |
| **Not verified** | GitHub repository settings (branch protection, environment reviewers, secrets exposure to forks), CircleCI project settings, PyPI artifact contents |

### 1. Summary

Report v4.0 holds up: its main finding (F4-C-1) is reproduced, and the test file it added
passes. It has four factual errors (section 2), it misses the absence of a gate before publication (F5-L-2) and does not say that the
2.0.0 hardening is not on PyPI (F5-M-1). On the CI side, the maintainer's commit
"Update circleci" (made while this pass was under way) already removes the unused system
packages and extras and the `pip-audit` fork, but it leaves the dependency audit silently
inoperative (F5-L-4). The patch moves that audit to a GitHub Actions workflow and fixes the
remaining points and `SECURITY.md`.

### 2. Corrections to report v4.0

| v4.0 statement | What the repository shows |
|---|---|
| CircleCI does not establish coverage for Python 3.13 and 3.14 (section 4) | **Incorrect.** The `test` matrix runs 3.9 to 3.14. Only a header comment of `.circleci/config.yml` still said 3.9–3.12 (fixed). |
| Mutable action tags: adopt Dependabot or Renovate (section 4) | **Partly incorrect.** `.github/dependabot.yml` already exists (github-actions and pip, weekly; three bump branches dated 2026-12-13 are open and unmerged) and `static.yml` is already pinned by SHA. The gap is `python-publish.yml` and `codeql.yml`; the publication step used `pypa/gh-action-pypi-publish@release/v1`, which is a **branch**, in a job that has `id-token: write`. |
| ruff, bandit and pip-audit must run in CI (section 5) | **bandit did not run in CI**; only `make release-check` ran it. The CI comment also referred to a `[tool.ruff]` table that does not exist in `pyproject.toml`. `bandit -c pyproject.toml -r fernetfile` now reports no issue. |
| Engine reviewed: `cofferfile 2.0.0` | The version on PyPI is **2.0.1**; the F4-C-1 reproduction below uses it. |

### 3. Findings

#### F5-M-1 — Medium — The 2.0.0 hardening is not available to PyPI users

`pyproject.toml` says `2.0.0` and the CHANGELOG dates it 2026/12/13, but the Git tags stop at
`v1.0.1` and PyPI's latest release is `1.0.1` (2026-12-07), whose metadata requires
`cofferfile` without a lower bound. `pip install fernetfile` therefore still installs the
version without header authentication, `0600` files, `atomic`, `verify_append` or
`max_chunk_size`. This is the situation of v2-C-6, which neither v3.0 nor v4.0 reports as
open or closed. **Recommendation:** release 2.0.0 with the tag workflow; until then, say
in the README that the repository and PyPI differ.

#### F5-L-1 — Low — Moving references in CI

At the time of v4.0 the `audit` job installed `pip-audit` from a **branch** of a personal
fork, in a job where `CODECOV_TOKEN` is available as an environment variable: a moved
branch would have run with that token. The commit "Update circleci" replaced the fork with
the PyPI package, which closes this reference but creates F5-L-4. Still moving:
`codecov-cli` is installed unpinned in the `test` job (it was also in the removed `audit` job), and the tests install `cofferfile` from
Git (F4-L-2, still open). **Patch applied:** the actions of `python-publish.yml` and
`codeql.yml` are pinned by SHA (they were tags, and `pypa/gh-action-pypi-publish@release/v1`
a branch, in a job with `id-token: write`). **Left open:** `codecov-cli` (pin a version) and
the `cofferfile` Git install.

#### F5-L-2 — Low — Publication has no gate

A `v*` tag publishes to PyPI without running the tests and without a human approval. The
TestPyPI rehearsal is deliberately non-blocking, and publication runs when it fails. Trusted
Publishing removes the stored token, but a bad tag is irreversible on PyPI. **Recommendation
(GitHub settings, not in the patch):** required reviewers on the `pypi` environment, and a
`needs:` on a test job in `python-publish.yml`. The commented `pypi_publish` jobs with
`twine` passwords in CircleCI contradict the policy "manual `twine upload` is refused" and
should be deleted.

#### F5-L-3 — Low — The dependency audit did not cover the optional extra, and used non-existent ones

The `audit` and `build` jobs installed `.[cli]` and `.[fido]`, extras that `pyproject.toml`
does not define (pip only warns), plus system packages for `pyperclip` and `fido2`
(`xclip`, `libpcsclite-dev`), apparently copied from another project, while `.[zstd]` was
never audited, so `pyzstd` was outside `pip-audit`. The commit "Update circleci" fixes the
`audit` job (system packages and extras removed, `.[zstd]` added). **Patch applied** for what
remains: the `build` job still installed the wheel with `[cli]` and called the step "start
the CLI"; it now installs the wheel and imports it.

#### F5-L-4 — Low — Since "Update circleci", the dependency audit produces nothing

The `pip-audit` step runs `pip-audit ... --format junit ... || true`. The format `junit` is
provided by the fork that was removed; the PyPI release (`pip-audit 2.10.1`, reproduced)
accepts only `columns`, `json`, `cyclonedx-json`, `cyclonedx-xml` and `markdown` and exits
with `invalid OutputFormatChoice value: 'junit'`. The `|| true` hides the failure, so the job
stays green while the file uploaded to Codecov is empty. This is F4-L-3 (non-blocking audit)
turning from "advisory" into "inoperative". **Patch applied:** the `audit` job is removed from
CircleCI and replaced by `.github/workflows/pip-audit.yml`, which uses the PyPI release of
`pip-audit` (pinned to `2.10.1`, or `2.9.0` on Python 3.9, which 2.10 no longer supports) with
`--format markdown`, so no fork and no `|| true`. It audits `.[zstd]` (the project itself
excluded) on **each supported Python, 3.9 to 3.14**, because pip does not install the same
versions everywhere (at the time of the check `pyzstd` was 0.18.0 on 3.9, 0.19.1 on 3.10 and
0.20.1 from 3.11, and 3.9 also pulls `importlib-metadata` and `zipp`). It runs on pull
requests, on pushes to `main`, every Monday and on demand, writes the report in the summary of
each job, and **fails** when a vulnerability is found or when the audit cannot run. This also
closes F4-L-3. Its limits: the pip-audit versions are bumped by hand, the audit uses
`--disable-pip --no-deps` on the complete `pip freeze` list (no resolution of its own), and the
Codecov upload of the audit result is gone. The job runs on `ubuntu-24.04` and not on
`ubuntu-latest`: the first run on GitHub failed for Python 3.9 at `actions/setup-python`
("version '3.9' with architecture 'x64' was not found for Ubuntu 26.04"), because `ubuntu-latest`
now points to Ubuntu 26.04 and the manifest of `actions/python-versions` has no 3.9 build for
it (it has 3.10 to 3.14). 24.04 has all six. Python 3.9 reached end of life in October 2025;
when the project stops supporting it, the pin can go back to `ubuntu-latest`. The same step (`pip install pip-audit`, then
`--format junit ... || true`) exists in the CircleCI configuration of CofferFile (commits
`f98f971` and `85af705`, which touch no source file: the engine code is the one of
`2.0.1` used for the checks above), so the engine's master report is concerned too.

#### F5-I-1 — Informational — `SECURITY.md` was behind report v4.0

It did not mention `allow_legacy` (the mitigation of F4-C-1 lived only in `UPGRADING.md`),
described `atomic=True` without the limit of F4-C-2, and used the old ID F-7 for what v4.0
calls F4-I-1. **Patch applied.**

### 4. Verification of F4-C-1 (reproduced)

With `fernetfile 2.0.0` and `cofferfile 2.0.1`, a stream written by the current format
followed by one legacy chunk (header `(0,0)`, raw Fernet token, same key) is read without
error under the default `allow_legacy=True`, and the legacy plaintext is returned after the
real data. The same holds with the legacy chunk between two current streams, and with a
legacy chunk before one. With `allow_legacy=False` every one of these files is refused.
The attacker needs a valid legacy chunk under the same key, for example taken from an old
1.x file. F4-C-1 is confirmed as v4.0 describes it.

### 5. Status of the earlier findings

| ID | Status at this baseline |
|---|---|
| v2-C-1 / F-3 (header rewrite to `(0,0)`) | Guard present; residual form is **F4-C-1 (open)**, mitigated by `allow_legacy=False` |
| v2-C-2 (`max_chunk_size`) | Fixed per CHANGELOG 2.0.0; boundary tests pass |
| v2-C-3 (KDF floor) | Fixed for `iterations` and `memory_cost`. `lanes` is not floored (`derive()` and `_check_kdf_floors` only check those two), which the v3.0 recommendation asked for; low impact, noted |
| v2-C-4 / F4-I-3 (whole-stream splicing, replay) | Open by design, documented |
| v2-C-5 (`atomic=True`, name over 241 bytes) | **Not reproduced**: names of 200 to 255 bytes were written without error |
| v2-C-6 (PyPI lacks the hardening) | **Open**, see F5-M-1 |
| v2-C-7 (`SECURITY.md` template) | Fixed (reporting channel, scope); updated again here |
| v2-F-1 / F4-I-2 (AES-128) | Open by nature of Fernet, documented |
| v2-F-2 (non-canonical base64) | Not re-tested; inherent, no integrity impact per v2.0 |
| v2-F-3 = F-7 = F4-I-1 (readable timestamps) | Open by nature of Fernet, documented in `SECURITY.md` |
| F4-C-2 (atomic path race) | Not reproduced here; `SECURITY.md` now states the limit |
| F4-L-1 / F4-L-2 | Open (F4-L-2 partly), see F5-L-1 for the CI side |
| F4-L-3 (non-blocking audit) | Closed by the patch: the audit moves to GitHub Actions and fails on findings (F5-L-4). Until it is applied, the CircleCI audit produces no output |

### 6. Remediation plan

1. Release 2.0.0 (F5-M-1).
2. Decide whether the next major version makes `allow_legacy=False` the default (F4-C-1).
3. Add reviewers on the `pypi` environment and a test gate before publication (F5-L-2).
4. Pin `codecov-cli` and use a released `cofferfile` in CI (F5-L-1, F4-L-2).
5. Merge the `pip-audit` workflow, and mark it as a required check on `main` (F4-L-3, F5-L-4).

### 7. Verification record

- `pytest` on the repository (`pip install -e ".[zstd,test]"`): 170 passed, Python 3.12.3.
- `bandit -c pyproject.toml -r fernetfile`: no issue identified.
- `pip-audit 2.10.1` from PyPI with `--format junit`: rejected as an invalid choice (F5-L-4).
- The two `run` steps of `.github/workflows/pip-audit.yml` were extracted from the file and run locally, in a clean virtual environment per interpreter (CPython 3.9.25, 3.10.20, 3.11.15, 3.12.13, 3.13.14, 3.14.6): the dependencies of `.[zstd]` report no known vulnerability on any of them (exit 0, summary written); a requirement file with `cryptography==41.0.0` makes the audit step fail (exit 1) with the report in the summary, checked on 3.9 (`pip-audit 2.9.0`) and 3.14. Two things the first attempts showed: `pip-audit 2.10` cannot be installed on 3.9, and without `--disable-pip` it creates a temporary virtual environment that failed here on 3.9 and 3.10 (`ensurepip`). The local runs could not reveal the runner problem above, since they do not use GitHub's runner images: the first run on GitHub failed on 3.9 at `setup-python` (reported by the maintainer; the results of the other five jobs were not given). The `actions/python-versions` manifest was then read: for Ubuntu 24.04 it lists 3.9.25, 3.10.22, 3.11.18, 3.12.16, 3.13.18 and 3.14.11; for 26.04 it has no 3.9. The corrected workflow was **not re-run on GitHub** by me.
- `yaml.safe_load` of the three modified workflow files: valid. The modified CircleCI and GitHub jobs were **not executed**.
- F4-C-1: reproduced with a script that builds current-format and legacy chunks (cases: legacy alone, stream + legacy, legacy + stream, stream + legacy + stream, stream + stream) under `allow_legacy` True and False.
- PyPI JSON API and `git ls-remote --tags`: latest release and tag `1.0.1`.

---

## Report v4.0 — 2026-12-17

| Field | Value |
|---|---|
| **Report version** | 4.0 — independent deep security and robustness reassessment |
| **Date** | 2026-12-17 |
| **Auditor** | OpenAI — ChatGPT |
| **Agent / model version** | GPT-6 |
| **Repository** | https://github.com/bibi21000/FernetFile |
| **Reviewed baseline** | `6a070b7ace21fd11d708440348a93ef015692c63` (`main`) |
| **Package version** | `fernetfile 2.0.0` |
| **Engine dependency** | `cofferfile>=2.0.0,<3` |
| **Scope** | Fernet wrapper, tar/zstd adapters, packaging, security policy, tests, CircleCI and GitHub release workflow; relevant CofferFile 2.0.0 engine findings |
| **Threat model** | Malicious encrypted files; ciphertext splicing, replay, truncation and tampering; untrusted tar archives; resource exhaustion; concurrent/local filesystem attackers; weak caller parameters; CI/release supply-chain risks |
| **Method** | Source and test review, configuration review, comparison with the current CofferFile master audit, and attack-path analysis |
| **Dynamic verification** | Not performed. New tests were committed but not executed by this agent. No fuzzing, dependency advisory scan, filesystem race reproduction or PyPI artifact comparison is claimed. |
| **Previous reports** | v3.0 (OpenAI GPT-6), v2.0 (Claude Sonnet 5.5), v1.0 (Vibe Code / Mistral AI) — retained unmodified below |

### 1. Executive summary

**No new Fernet-specific critical or high vulnerability was established by this source review. The principal residual concerns are inherited from the shared CofferFile engine and the compatibility defaults exposed by FernetFile.** The most consequential issue to review is legacy stream acceptance: FernetFile defaults to `allow_legacy=True`, and the current CofferFile master audit describes legacy-chunk injection at boundaries between independently sealed v1 streams. A second medium-severity inherited concern affects the filesystem race assumptions of `atomic=True` when an attacker can modify the destination directory concurrently.

The current Fernet wrapper is materially stronger than the 1.x code described by the earliest reports. The source now authenticates the chunk header by embedding its copy inside the Fernet token, rejects the suite-0 header-copy downgrade through the engine guard, enforces an Argon2id cost floor unless the caller explicitly opts into weak parameters, validates salt length, and exposes the unauthenticated chunk-length ceiling through the plain, zstd and tar APIs.

This report does not treat a compatibility option, a documented metadata leak, or a theoretical filesystem race as a remotely exploitable vulnerability. Severity depends on the prerequisites described below.

| Severity | Count | Summary |
|---|---:|---|
| Critical | 0 | None established |
| High | 0 | None established |
| Medium | 2 | Legacy chunk injection at stream boundaries when legacy input is enabled; atomic destination race inherited from CofferFile |
| Low | 3 | Pre-authentication chunk buffering; CI dependency reproducibility; non-blocking dependency audit |
| Informational / design | 3 | Fernet timestamp disclosure; AES-128 confidentiality ceiling; whole-stream replay/splicing and file identity limitation |

### 2. Verified strengths in the current source

1. **Per-chunk authenticated encryption.** Token creation and verification are delegated to `cryptography.fernet.Fernet`; invalid tokens are mapped to the project's authentication error contract.
2. **Header binding in suite 1.** Fernet has no associated-data API. The wrapper prepends the engine-provided header copy to plaintext before encryption and compares it after decryption with `hmac.compare_digest`. A modified authenticated header is rejected.
3. **Downgrade guard present.** `FernetCryptor._decrypt_suite_0()` calls the engine's `_refuse_header_copy()`. The old `(format=0, suite=0)` downgrade is therefore no longer an open finding in the current source. This is a source confirmation, not a fresh dynamic reproduction.
4. **Key validation before file opening.** `FernetCryptor.__init__` constructs a Fernet object before the engine opens or truncates the destination. Existing tests cover invalid keys and preservation of existing file contents.
5. **KDF profiles and salt validation.** The wrapper defines frozen Argon2id profiles 1 and 2, with profile 2 as default. Explicit `iterations` and `memory_cost` values below the weakest frozen profile are rejected unless `allow_weak=True`. Caller-provided salts pass through engine type/length validation. The explicit weak override remains a deliberate escape hatch and must not be used for production passwords.
6. **Resource ceiling is reachable.** `max_chunk_size` is exposed by the main constructor and `open()`, and forwarded by the zstd and tar adapters. The default remains 64 MiB.
7. **Filesystem hardening is exposed.** `atomic`, `verify_append`, `permissions` and `nofollow` are forwarded to CofferFile. Their actual filesystem semantics remain engine responsibilities.
8. **Tar extraction protections.** The tar wrapper uses the engine's safe extraction mixin. README and SECURITY.md correctly warn that extraction safety depends on running a Python release containing the relevant `tarfile` security fixes.

### 3. Findings

#### F4-C-1 — Medium — Legacy chunk injection at boundaries between sealed streams

- **Where:** `fernetfile/__init__.py` constructor and `open()`; CofferFile 2.0.0 stream state machine.
- **Evidence:** `allow_legacy=True` is the default in both public entry points. The tar and zstd adapters also default this option to true and forward it.
- **What:** The current CofferFile master audit (v4-C-1, 2026-12-15) describes a state transition in which a completed v1 stream resets stream state. With legacy input enabled, a legacy v0 chunk can then be accepted at a stream boundary — before, after, or between independently sealed v1 streams. For Fernet, this matters because suite 0 is the legacy unauthenticated-header mode. An attacker needs a valid legacy chunk encrypted under the same key; this is not a ciphertext-only forgery and does not reveal the key.
- **Impact:** Unexpected plaintext may be injected into output assembled from multiple streams, even though each v1 stream segment authenticates independently. Applications assuming that decrypted output is exactly one uninterrupted v1 stream must not silently accept legacy chunks.
- **Status:** Inherited engine concern; not dynamically reproduced in this audit. The wrapper default makes the affected engine path reachable.
- **Recommendation:** For new applications and untrusted input, explicitly use `allow_legacy=False`. Consider making strict mode the default in a future major release, with a migration path for legacy files. Add a regression test that constructs a valid legacy Fernet chunk and attempts insertion before, between and after v1 streams. The engine should reject mixed-format streams once a v1 stream has been accepted, or require an explicit compatibility mode.

#### F4-C-2 — Medium — Atomic output replacement has a destination-path race

- **Where:** CofferFile 2.0.0 `EncryptFile._open_atomic()` and `_finish_atomic()`; exposed by FernetFile's `atomic=True`.
- **What:** The current CofferFile master audit (v4-C-2) identifies a time-of-check/time-of-use window between inspecting the destination and replacing it on close. It also notes path-based permission copying and platform-dependent symlink handling. An attacker with write access to the destination directory may be able to change the destination entry during the writer's lifetime.
- **Impact:** The final replacement may not have the destination identity or permission semantics the caller assumed. Consequences depend on directory ownership, platform and filesystem behaviour; this is not a cryptographic break.
- **Status:** Inherited engine finding; not reproduced against a live filesystem here.
- **Recommendation:** Do not treat `atomic=True` or `nofollow=True` as a complete defence when writing into an attacker-controlled directory. Use a private directory with restrictive permissions. The engine should use descriptor-based permission operations and revalidate the destination immediately before replacement, with platform-specific symlink/hard-link race tests.

#### F4-L-1 — Low — Pre-authentication buffering can consume substantial memory

- **Where:** CofferFile decrypt reader; FernetFile's `max_chunk_size` default.
- **What:** The chunk length is read from an unauthenticated header before Fernet authentication can occur. The engine rejects lengths above the configured cap, but a hostile input declaring a permitted length can still cause buffering up to that cap before authentication. The default cap is 64 MiB; temporary buffers may increase peak memory beyond the declared chunk size.
- **Impact:** A malicious input can cause significant memory pressure. Multiple concurrent readers multiply the cost. The limit prevents unbounded allocation but is not a low-memory safe default for every untrusted-input service.
- **Recommendation:** Set a workload-specific smaller `max_chunk_size` for untrusted files, account for concurrent readers, and reject oversized files at the application boundary. Do not lower the cap below the legitimate encrypted chunk size. Keep the cap propagated through plain, zstd and tar wrappers.

#### F4-L-2 — Low — CI tests install a moving CofferFile checkout instead of the declared dependency

- **Where:** `.circleci/config.yml`, shared `install` command.
- **What:** CI installs `cofferfile` directly from the repository's moving default branch before installing FernetFile in editable mode. In contrast, `pyproject.toml` declares `cofferfile>=2.0.0,<3`. The test environment may therefore exercise a different engine revision from the minimum supported released dependency, and the same FernetFile commit may produce different results as the engine's default branch changes.
- **Impact:** Reduced reproducibility and a risk that compatibility regressions against the declared dependency range are missed. It also complicates attribution of failures to FernetFile versus CofferFile.
- **Recommendation:** Make the normal compatibility job install FernetFile against the declared released dependency. Add a separate integration job against a pinned CofferFile commit or release candidate. Record the engine version in test logs. Test the lowest supported dependency version and a current compatible release.

#### F4-L-3 — Low — Dependency audit is explicitly non-blocking

- **Where:** `.circleci/config.yml`, `pip-audit` step.
- **What:** The audit command ends with `|| true`, so a positive vulnerability result or an audit execution failure does not fail the job. The configuration comments also state that the audit is informative only.
- **Impact:** The pipeline can remain green while a known vulnerable dependency is present or the audit tool fails. This may be intentional, but it should not be mistaken for an enforced security gate.
- **Recommendation:** Preserve a non-blocking informational job if desired, but add a separate scheduled or release-gating policy that fails on vulnerabilities above a chosen severity after an explicit exception/allowlist mechanism. Distinguish tool failure from a clean audit.

#### F4-I-1 — Informational — Fernet token timestamps disclose write activity

- **Where:** Fernet token format; every encrypted chunk.
- **What:** Fernet tokens contain an authenticated but unencrypted timestamp. Anyone who obtains the encrypted file can decode the token timestamp without knowing the key. Since FernetFile writes one token per chunk, the file can expose approximate chunk creation or append times.
- **Impact:** Activity-pattern and timing metadata leakage. This does not enable plaintext recovery or token forgery.
- **Status:** Documented in SECURITY.md and covered by `tests/test_audit_edges.py::test_chunk_timestamps_are_readable_without_the_key_characterization`.
- **Recommendation:** Retain the warning. Do not use FernetFile where per-chunk timestamp privacy is a requirement.

#### F4-I-2 — Informational — Fernet confidentiality is AES-128, not AES-256

- **Where:** Fernet construction in `cryptography`.
- **What:** Fernet uses AES-128-CBC with HMAC-SHA256. Its 256-bit key material is split between encryption and authentication; deriving a 256-bit key does not make the confidentiality primitive AES-256.
- **Impact:** This is a property of the Fernet specification, not an implementation defect.
- **Recommendation:** Keep the cryptographic construction accurately documented and do not describe the scheme as providing AES-256 confidentiality.

#### F4-I-3 — Informational — Whole-stream replay and file identity are not prevented

- **Where:** CofferFile stream framing; FernetFile SECURITY.md.
- **What:** A complete valid stream encrypted with the same key can be concatenated with or substituted for another complete stream. The stream format authenticates each stream's contents and internal chunk order, but it does not bind ciphertext to an application-level file name, record identifier or expected destination.
- **Impact:** An application relying on the key alone to prove file identity may accept a valid but wrong file or appended stream. This is distinct from legacy chunk-boundary injection in F4-C-1.
- **Status:** Already documented in SECURITY.md and characterized in `tests/test_audit_boundaries.py::test_whole_streams_can_be_spliced_and_reordered_characterization`.
- **Recommendation:** Where identity matters, bind an expected record identifier or context in an authenticated application-level envelope, or use distinct keys per security domain. Verify the complete stream before acting on its contents.

### 4. Packaging, platform and release review

- `pyproject.toml` correctly requires `cryptography>=43.0.0` for the Argon2id API and constrains CofferFile to the 2.x series. There is no lock file in the reviewed top-level packaging configuration; this is acceptable for a library but makes CI pinning and reproducibility more important.
- Python support is declared from 3.9 through 3.14. The CircleCI configuration describes a test matrix for Python 3.9–3.12; the reviewed configuration does not establish test coverage for 3.13 or 3.14. Add those versions when dependencies and runners support them.
- The GitHub publish workflow checks that the tag matches the package version, builds distributions, runs `twine check`, and uses PyPI Trusted Publishing via OIDC. These are positive controls.
- The publish workflow does not itself run the full test suite before publishing. The separate CircleCI pipeline should be made a required release gate or the release workflow should run tests against the exact tagged source.
- GitHub Actions are referenced by version tags (for example `actions/checkout@v7`, `actions/setup-python@v7`, `actions/upload-artifact@v7`, `actions/download-artifact@v8`) and the PyPI action uses `pypa/gh-action-pypi-publish@release/v1`. Tags are mutable references. Pin third-party actions to full commit SHAs and use Dependabot/Renovate to manage updates.
- The CircleCI dependency audit is non-blocking as described in F4-L-3. The audit result should be visible and policy should clearly define which severities block release.
- No current PyPI wheel/sdist was downloaded or compared with this repository baseline in this pass. No claim is made that published 2.0.0 artifacts are byte-for-byte identical to this source tree. Verify release artifacts and provenance independently before relying on release parity.
- The security policy now provides GitHub private vulnerability reporting and describes supported versions. This is a positive improvement over the template policy described in earlier reports.

### 5. Test coverage and new boundary test

Existing coverage already includes wrong keys, malformed keys, no-truncation-on-bad-key, payload/header tampering, truncation at every offset, trailing garbage, chunk drop/swap/replay, partial header downgrade, full `(0,0)` downgrade rejection, KDF profile/salt/password boundaries, timestamp disclosure, and `max_chunk_size` propagation through plain, zstd and tar layers.

This audit adds `tests/test_gpt6_limit_boundaries.py`, a parameterized exact-limit regression test with seven payload lengths: 0, 1, chunk-size minus one, exact chunk size, chunk-size plus one, two exact chunks, and two chunks plus one byte. For each fixture it reads the declared encrypted chunk lengths from frame headers, verifies that the largest exact declared length is accepted, and verifies that reducing the cap by exactly one byte rejects the same input.

**Execution status:** the new test file was committed to the audit branch but was not run in this audit environment. No pass/fail count is claimed. The complete suite, ruff, bandit, pip-audit and supported-Python matrix must run in CI before relying on it.

Recommended next tests (not added in this pass):
1. Legacy Fernet chunk insertion before, between and after v1 streams, with both `allow_legacy=True` and `False`.
2. Atomic replacement race tests on POSIX and Windows, including symlink replacement and permission preservation.
3. Memory-pressure tests using a deliberately low `max_chunk_size` and a hostile declared length at, below and above the limit.
4. A release test job that installs the built wheel in a clean environment and runs the public API tests against the exact tagged artifact.
5. Atheris or Hypothesis fuzzing of frame parsing, truncated reads, malformed Fernet tokens and mixed legacy/v1 stream transitions.

### 6. Prioritized remediation plan

1. **High priority:** decide the compatibility policy for `allow_legacy`; use `False` for untrusted input and address mixed legacy/v1 stream boundaries in CofferFile.
2. **High priority:** harden CofferFile atomic destination replacement against directory attackers; until then, document and enforce private destination directories for sensitive use.
3. **Medium priority:** use released/pinned CofferFile versions in compatibility CI and add a separate pinned integration job for engine development.
4. **Medium priority:** make dependency-audit failures visible and define a release-blocking severity policy.
5. **Medium priority:** make the test suite a required release gate; test Python 3.13 and 3.14 where supported.
6. **Medium priority:** pin GitHub Actions to full commit SHAs.
7. **Ongoing:** retain low-memory reader guidance, the Fernet timestamp warning, AES-128 description and application-level file identity warning.
8. **Ongoing:** add mixed-format regression tests and periodic parser fuzzing; keep all old reports and test characterization history.

### 7. Verification record

- Repository metadata and source baseline were retrieved on 2026-12-17.
- Baseline commit reviewed: `6a070b7ace21fd11d708440348a93ef015692c63`.
- Current FernetFile source, package metadata, security policy, tests, CircleCI configuration and GitHub publish workflow were reviewed.
- CofferFile master audit v4.0 (2026-12-15) was consulted for inherited engine risks. Those findings are attributed to the engine audit and are not represented as independently reproduced here.
- New test added: `tests/test_gpt6_limit_boundaries.py` (seven parameterized cases).
- Test execution: **not run by this agent**. No tests are reported as passed or failed.
- No production cryptographic source was modified.
- No dependency advisory scan, fuzzing campaign, filesystem race reproduction or PyPI artifact parity check was performed.

---
*End of report v4.0.*


## Report v3.0 — 2026-12-12

| Field | Value |
|---|---|
| **Report version** | 3.0 — independent reassessment; prior reports preserved below |
| **Date** | 2026-12-12 |
| **Auditor** | OpenAI — ChatGPT |
| **Agent / model version** | GPT-6 |
| **Repository** | https://github.com/bibi21000/FernetFile |
| **Reviewed baseline** | 26c46fe283a6d539cac9fbe2e801c0c7cc87f243 (main, before this audit's test-only commit) |
| **Scope** | Public source files, packaging metadata, existing AUDITS.md and boundary/security tests; cross-project engine interactions where applicable |
| **Method** | Static source review and review of existing audit evidence/tests; no local execution, fuzzing, dependency advisory scan, full clone or release artifact verification in this pass |
| **Test status** | A new hostile chunk-length boundary test was committed in this audit; execution has not been verified |
| **Limitations** | Findings attributed to v2.0 are carried forward unless explicitly stated otherwise; this report does not claim to reproduce them |

### 1. Executive summary

This is an independent source-level reassessment, not a claim of completed dynamic penetration testing. No new critical/high issue is asserted from this pass. The most important inherited risks are the Fernet/NaCl legacy downgrade, the AES mutable-key aliasing issue, weak caller-supplied KDF overrides, and the inability of wrappers to configure the unauthenticated chunk-size ceiling. Release parity between GitHub HEAD and published packages remains a release gate requiring a fresh artifact comparison.

### Project-specific review

FernetFile delegates framing and stream sequencing to CofferFile and uses the cryptography Fernet implementation for authenticated encryption.

### Findings carried forward

- **v2-C-1 — Medium, inherited:** the prior report found a complete (format=0, suite=0) header rewrite can route Fernet chunks through the legacy decrypt path and bypass the format-v1 sequence/header-copy check. This permits chunk removal, reordering or cross-file chunk substitution under the same key. Use allow_legacy=False for untrusted inputs until the suite-0 path is hardened.
- **v2-C-3 — Low, inherited:** KDF override parameters can permit very weak Argon2 settings; validate minimum memory, iterations and parallelism on caller-supplied overrides, with explicit opt-in for intentionally weak test profiles.
- **v2-F-1 — Info:** Fernet uses AES-128-CBC plus HMAC-SHA256 internally; a 256-bit derived key does not imply 256-bit AES confidentiality.
- **v2-F-2 — Info:** permissive Base64 decoding may accept non-canonical encodings that decode to the same token/plaintext. This is canonicalization, not demonstrated plaintext forgery.
- **v2-F-3 — Low:** per-chunk Fernet timestamps disclose approximate write time.
- **v2-C-2 / v2-C-6 — Low / Medium inherited:** wrapper cannot lower the unauthenticated chunk-size cap; previous release mismatch must be resolved before claiming repository hardening is present in published artifacts.

### Additional review notes

- Treat Fernet tokens as authenticated but not metadata-free. Token timestamps and token length can leak timing and approximate plaintext size.
- Avoid extremely small chunk_size values in production: per-chunk token framing, Base64 expansion and sequence headers can dominate payload size and amplify CPU/memory overhead.
- Validate KDF profile and override bounds before invoking Argon2; keep historical profiles available only for compatibility, not as defaults for new encryption.
- Pin a minimum compatible cofferfile version and test wrapper/engine compatibility in a clean environment.
- Keep tests for wrong keys, malformed tokens, truncation, non-canonical Base64, header downgrade and chunk reordering. Ensure authentication failures do not leak key material or backend internals.

### Review scope and confidence

Source-level review of package metadata and existing report/test material. Downgrade, KDF and timestamp findings are inherited from the previous report and were not newly reproduced. No fuzzing, runtime test execution, dependency scan or PyPI artifact comparison was performed. The new boundary test has been committed but not executed.

### Cross-project hardening priorities

1. Fix and remove strict xfails only after the relevant regression tests pass; never convert a known failure into a passing characterization test without documenting the risk.
2. Add max_chunk_size to each public wrapper and propagate it consistently through constructors, open(), tar and zstd adapters. Use a conservative reader default for untrusted inputs.
3. Fix the Fernet/NaCl suite-0 downgrade and add tests proving that legacy ciphertext remains readable while downgraded suite-v1 ciphertext is rejected.
4. Copy mutable key inputs defensively (AesFile) and validate every key/KDF argument before opening or truncating a destination.
5. Set tested minimum dependency versions, constrain supported versions, and verify wheel/sdist contents against the exact Git tag before publishing.
6. Pin CI actions to full commit SHAs, enable automated dependency updates, and ensure release workflows use OIDC and protected environments.
7. Define a real private vulnerability-reporting channel in SECURITY.md and replace template version claims with the project's actual support policy.
8. Add CI jobs for boundary tests across supported Python/backend versions, plus periodic fuzzing (Atheris or Hypothesis) for parser, chunk framing and archive extraction.

### New test committed by this audit

tests/test_gpt6_boundaries.py introduces a hostile chunk header whose declared encrypted payload length is one byte above MAX_CHUNK_SIZE, while providing no payload. Expected behaviour: the reader raises ValueError before attempting to buffer the declared payload. This is a deterministic boundary regression test, not a fuzzing campaign. Run the complete project test suite and the new test in CI before relying on it.

### Verification record

- Repository metadata and source files were retrieved from GitHub on 2026-12-12.
- Existing audit reports and test suites were inspected; earlier findings are cited by their stable IDs.
- No test command was executed by this agent; no pass/fail count is claimed.
- No code in the cryptographic implementation was modified; only the new test file and this report were added.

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
