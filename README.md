[![CircleCI](https://dl.circleci.com/status-badge/img/gh/bibi21000/FernetFile/tree/main.svg?style=shield)](https://dl.circleci.com/status-badge/redirect/gh/bibi21000/FernetFile/tree/main)
[![CodeQL](https://github.com/bibi21000/FernetFile/actions/workflows/codeql.yml/badge.svg)](https://github.com/bibi21000/FernetFile/actions/workflows/codeql.yml)
[![codecov](https://codecov.io/gh/bibi21000/FernetFile/graph/badge.svg?token=4124GIOJAK)](https://codecov.io/gh/bibi21000/FernetFile)
![PyPI - Downloads](https://img.shields.io/pypi/dm/fernetfile)

# FernetFile

A python xxxFile like (ie TarFile, GzipFile, BZ2File, pyzstd.ZstdFile, ...)
for encrypting files with cryptography Fernet.

This project is part of the CofferFile : https://github.com/bibi21000/CofferFile

If you're looking for a more powerfull storage for your sensible datas,
look at PyCoffer : https://github.com/bibi21000/PyCoffer.


## Install

```
    pip install fernetfile
```

## Create your encryption key

```
    from cryptography.fernet import Fernet

    key = Fernet.generate_key()
```
and store it in a safe place (disk, database, ...).

This key is essential to encrypt and decrypt data.
Losing this key means losing the data.

## "open" your encrypted files like normal files

Text files :

```
    import fernetfile

    with fernetfile.open('test.txc', mode='wt', fernet_key=key, encoding="utf-8") as ff:
        ff.write(data)

    with fernetfile.open('test.txc', "rt", fernet_key=key, encoding="utf-8") as ff:
        data = ff.read()

    with fernetfile.open('test.txc', mode='wt', fernet_key=key, encoding="utf-8") as ff:
        ff.writelines(data)

    with fernetfile.open('test.txc', "rt", fernet_key=key, encoding="utf-8") as ff:
        data = ff.readlines()
```

Binary files :

```
    import fernetfile

    with fernetfile.open('test.dac', mode='wb', fernet_key=key) as ff:
        ff.write(data)

    with fernetfile.open('test.dac', "rb", fernet_key=key) as ff:
        data = ff.read()
```

## Or compress and crypt them with pyzstd

Look at https://github.com/bibi21000/CofferFile/blob/main/BENCHMARK.md.

```
    pip install fernetfile[zstd]
```

```
    from fernetfile.zstd import FernetFile

    with FernetFile('test.dac', mode='wb', fernet_key=key) as ff:
        ff.write(data)

    with FernetFile('test.dac', mode='rb', fernet_key=key) as ff:
        data = ff.read()
```

## And chain it to tar and bz2

`fernetfile.tar` (tar + zstd) is ready to use. To chain another compressor, keep the
three protections of `fernetfile.tar.TarFile`: safe extraction, no seal when an
exception leaves the `with` block, and arguments checked *before* the file is truncated.

```
import bz2
import io
import tarfile

import fernetfile
from cofferfile import AbortOnErrorMixin, SafeExtractionMixin


class TarBz2FernetFile(AbortOnErrorMixin, SafeExtractionMixin, tarfile.TarFile):

    _encrypted_attr = 'fernet_file'

    def __init__(self, name, mode='r', fernet_key=None, compresslevel=9,
            chunk_size=fernetfile.CHUNK_SIZE):
        # tarfile modes only: 'rb' or 'wb' would fail after the file was emptied
        if mode not in ('r', 'w', 'x'):
            raise ValueError(f"mode must be 'r', 'w' or 'x', not {mode!r}")
        bz2.BZ2File(io.BytesIO(), 'w', compresslevel=compresslevel).close()
        self.fernet_file = fernetfile.FernetFile(name, mode,
            fernet_key=fernet_key, chunk_size=chunk_size)
        self.bz2_file = None
        try:
            self.bz2_file = bz2.BZ2File(self.fernet_file, mode=mode,
                compresslevel=compresslevel)
            super().__init__(fileobj=self.bz2_file, mode=mode)
        except BaseException:
            self.fernet_file.abort()
            self._close_files()
            raise

    def _close_files(self):
        try:
            if self.bz2_file is not None:
                self.bz2_file.close()
        finally:
            self.fernet_file.close()

    def close(self):
        try:
            super().close()
        finally:
            self._close_files()

    def __exit__(self, exc_type, exc_value, traceback):
        # tarfile.TarFile.__exit__ does not call close() after an exception
        if exc_type is not None:
            self.abort()
        self.close()
```

```
    with TarBz2FernetFile('test.tbc', mode='w', fernet_key=key) as ff:
        ff.add(dataf1, 'file1.out')
        ff.add(dataf2, 'file2.out')

    with TarBz2FernetFile('test.tbc', mode='r', fernet_key=key) as ff:
        fdata1 = ff.extractfile('file1.out').read()
        fdata2 = ff.extractfile('file2.out').read()
```

## Encrypt / decrypt existing files

Encrypt :
```
    import fernetfile

    with open(source, 'rb') as fin, fernetfile.open(destination, mode='wb', fernet_key=key) as fout:
        while True:
            data = fin.read(7777)
            if not data:
                break
            fout.write(data)
```

Decrypt :
```
    import fernetfile

    with fernetfile.open(source, mode='rb', fernet_key=key) as fin, open(destination, 'wb') as fout :
        while True:
            data = fin.read(8888)
            if not data:
                break
            fout.write(data)
```

Or

Encrypt :
```
    import fernetfile.zstd

    with open(source, 'rb') as fin, fernetfile.zstd.open(destination, mode='wb', fernet_key=key) as fout:
        while True:
            data = fin.read(7777)
            if not data:
                break
            fout.write(data)
```

Decrypt :
```
    import fernetfile.zstd

    with fernetfile.zstd.open(source, mode='rb', fernet_key=key) as fin, open(destination, 'wb') as fout :
        while True:
            data = fin.read(8888)
            if not data:
                break
            fout.write(data)
```

## Security

* Read [SECURITY.md](https://github.com/bibi21000/FernetFile/blob/main/SECURITY.md): how to report a vulnerability, what is protected and what is not.
* **Upgrading from 1.x**: 2.0 is a major release, the files it writes can not be read by 1.0.x
  ([UPGRADING.md](https://github.com/bibi21000/FernetFile/blob/main/UPGRADING.md)).
* Opening a file you do not trust: pass `allow_legacy=False` (the default `True` still accepts the old, less
  protected formats: a valid legacy chunk can be replayed or spliced around a current stream), lower
  `max_chunk_size` (a Fernet token is base64: an encrypted chunk is a third bigger than its data, 87500 bytes
  for the default `chunk_size`), and do not act on the data before the end of the file was read without error.
* Files written by 1.0.x (the 1.0.1 on PyPI included): their chunk headers are not authenticated and can be
  altered without the key when read with the default settings. Read them with `allow_legacy=False` and
  rewrite them with 2.x ([SECURITY.md](https://github.com/bibi21000/FernetFile/blob/main/SECURITY.md)).
* Writing: use a `with` block or call `close()`. A file dropped without it is closed by the garbage
  collector, in no fixed order: it may be left without its end-of-stream marker (and with the last data not
  written), and a reader then reports it as truncated.
* Use `cofferfile` **2.1.0 or later** (`pip install -U "cofferfile>=2.1.0,<3"`). The package still
  accepts 2.0.2, with which a writer dropped without `close()` can seal partial data, and a failed write which
  your code catches can end in a `close()` without error for a file which can not be read.
* `cryptography` 44 or later.
* Extracting an untrusted tar archive needs a patched Python: 3.10.22, 3.11.17, 3.12.15, 3.13.16, 3.14.9 or
  later (CVE-2025-4517, CVE-2026-82049 and others). Python 3.9 has no upstream fix.

## Things to know

* **Do not use a text mode with `fernetfile.tar.open()`.** With `'wt'` it raises `AttributeError` *after* the
  existing archive was emptied. Tar archives are binary: use `'r'`, `'w'` or `'x'`.
* A tar archive can not be appended to (mode `'a'` raises `io.UnsupportedOperation`).
* After an exception in a `with fernetfile.tar.TarFile(...)` block, call `close()` yourself to release the file
  (and the temporary file of `atomic=True`) without waiting for the garbage collector.
* Closing a `FernetFile` also closes the file object you gave it. Keep the bytes of a `BytesIO` with a
  subclass whose `close()` does nothing.
* Only one process may append to a file at a time: there is no locking.
* An exception in a `with` block opened in `'a'` mode leaves the whole file unsealed
  ([recovery](https://github.com/bibi21000/FernetFile/blob/main/UPGRADING.md#recovering-after-an-interrupted-append)).
* A small compressed file can expand enormously (22 KB to 512 MB): read untrusted files by blocks and
  put your own limit on the total size.

Look at documentation : https://bibi21000.github.io/FernetFile/

