""" TarFile interface.

"""
__author__ = 'bibi21000 aka Sébastien GALLET'
__email__ = 'bibi21000@gmail.com'

import contextlib
import io
import tarfile

from cofferfile import AbortOnErrorMixin, SafeExtractionMixin, _open_cls

from . import APPEND, CHUNK_SIZE, EXCLUSIVE, MAX_CHUNK_SIZE, READ, WRITE  # noqa F401
from .zstd import FernetFile as ZstdFernetFile


class TarFile(AbortOnErrorMixin, SafeExtractionMixin, tarfile.TarFile):
    """The container of the store. Based on TarFfile with encryption"""

    _encrypted_attr = 'fernet_file'
    # Safe extract()/extractall() : no path traversal, no absolute path, no link
    # outside the destination (see cofferfile.SafeExtractionMixin).

    def __init__(self, name, mode='r', fileobj=None,
            chunk_size=CHUNK_SIZE,
            level_or_option=None, zstd_dict=None,
            fernet_key=None, **kwargs
        ):
        """Init the TarZstdFernetFile"""
        kwargs.pop('cryptor', None)
        format_version = kwargs.pop('format_version', None)
        allow_legacy = kwargs.pop('allow_legacy', True)
        max_chunk_size = kwargs.pop('max_chunk_size', MAX_CHUNK_SIZE)
        atomic = kwargs.pop('atomic', False)
        verify_append = kwargs.pop('verify_append', True)
        permissions = kwargs.pop('permissions', None)
        nofollow = kwargs.pop('nofollow', False)
        if mode.startswith('a'):
            # tarfile must read the archive to append to it, and an encrypted
            # file opened for appending is write only
            raise io.UnsupportedOperation(
                f"A tar archive can not be appended to (mode {mode!r}): write a new one")
        if mode.startswith(('w', 'x')):
            # Opening truncates the file: try the tarfile arguments on a scratch
            # buffer first, so that a bad one destroys nothing
            tarfile.TarFile(fileobj=io.BytesIO(), mode=mode.replace('b', ''), **kwargs).close()
        self.fernet_file = ZstdFernetFile(name, mode, fileobj=fileobj,
            fernet_key=fernet_key, level_or_option=level_or_option,
                zstd_dict=zstd_dict, chunk_size=chunk_size,
            format_version=format_version, allow_legacy=allow_legacy, max_chunk_size=max_chunk_size,
            atomic=atomic, verify_append=verify_append,
            permissions=permissions, nofollow=nofollow)
        try:
            super().__init__(fileobj=self.fernet_file, mode=mode.replace('b', ''), **kwargs)

        except BaseException:
            # Never seal or commit a half built file
            self.fernet_file.abort()
            self.fernet_file.close()
            raise

    def __exit__(self, exc_type, exc_value, traceback):
        """Close, also after an exception: tarfile.TarFile.__exit__ does not.
        The file is then abandoned, not sealed."""
        if exc_type is None:
            self.close()
            return
        self.abort()
        # the exception of the with block is the one to report
        with contextlib.suppress(Exception):
            self.close()

    def close(self):
        """Close the TarZstdFernetFile"""
        try:
            super().close()

        finally:
            if self.fernet_file is not None:
                self.fernet_file.close()

    def __repr__(self):

        s = repr(self.fernet_file)
        return '<TarZstdFernet ' + s[1:-1] + ' ' + hex(id(self)) + '>'

def open(filename, mode="rb", fernet_key=None,
        chunk_size=CHUNK_SIZE,
        level_or_option=None, zstd_dict=None,
        **cryptor_args):
    """Open a ZstdFernet TarFile in binary mode.

    The filename argument can be an actual filename (a str or bytes object), or
    an existing file object to read from or write to.

    The mode argument can be "r", "w" or "x". A tar archive is binary: a text
    mode raises ``ValueError`` before any file is touched.

    """
    if 't' in mode:
        raise ValueError(f"A tar archive is binary, not {mode!r}")
    return _open_cls(filename, mode=mode,
        chunk_size=chunk_size, fernet_key=fernet_key,
        coffer_cls = TarFile,
        level_or_option=level_or_option, zstd_dict=zstd_dict,
        cryptor='fernet', **cryptor_args)
