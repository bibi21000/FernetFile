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
        if exc_type is None:
            self.close()
            return
        self.abort()
        try:
            self.close()
        except Exception:
            pass    # keep the first exception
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
* **3.0 is a major release**: it needs Python 3.11+ and `cofferfile` 3, and the files it writes can not be
  read by 1.x or 2.x. Read [UPGRADING.md](https://github.com/bibi21000/FernetFile/blob/main/UPGRADING.md) first.
* Files written by 1.x and 2.x are read with the same keys. Files from before 1.0 are refused unless
  `allow_legacy=True`: use it only for files whose origin you trust.
* Files written by 1.0.x have unauthenticated chunk headers: convert them with `cofferf convert`.
* Opening a file you do not trust: lower `max_chunk_size`, and do not act on the data before the end
  of the file was read without error.
* Use `context=` to bind a file to its name, and `anchor=` to detect a replaced file or removed sessions.
* Writing: use a `with` block. A writer which failed or was not closed is never sealed.
* Appending chains the sessions; a second appender raises `BlockingIOError` (POSIX only).
* Tar mode `'a'` rewrites the archive (room for a second copy is needed).
* `close()` leaves the file object you passed in open.
* Writing through a symbolic link is refused, unless `nofollow=False` or `atomic=True`.
* Extracting an untrusted tar archive needs the latest patch release of a maintained Python.
* A Fernet token is base64 text: an encrypted chunk is about a third bigger than its data
  (87544 bytes for the default `chunk_size`).
* `cryptography` 44 or later.
* An exception in a `with` block opened in `'a'` mode leaves the whole file unsealed
  ([recovery](https://github.com/bibi21000/FernetFile/blob/main/UPGRADING.md#recovering-after-an-interrupted-append)):
  keep a copy, or write with `atomic=True` when you can not afford it.
* A small compressed file can expand enormously: read untrusted files by blocks and limit the total size.

Look at documentation : https://bibi21000.github.io/FernetFile/

