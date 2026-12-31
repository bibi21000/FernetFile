"""Tar archives in a zstd compressed Fernet file.

The layer is :class:`cofferfile.tar.TarCofferFile`: safe extraction, and ``'a'`` mode
which rewrites the archive.
"""
from cofferfile.tar import TarCofferFile, open_tar

from . import APPEND, CHUNK_SIZE, EXCLUSIVE, MAX_CHUNK_SIZE, READ, WRITE  # noqa F401
from .zstd import FernetFile as ZstdFernetFile


class TarFile(TarCofferFile):
    zstd_class = ZstdFernetFile
    _encrypted_attr = 'fernet_file'

    def __init__(self, name=None, mode='r', fileobj=None, fernet_key=None, **kwargs):
        super().__init__(name, mode, fileobj=fileobj, fernet_key=fernet_key, **kwargs)

    def __repr__(self):
        s = repr(self.fernet_file)
        return '<TarZstdFernet ' + s[1:-1] + ' ' + hex(id(self)) + '>'


def open(filename, mode="rb", fernet_key=None, **kwargs):
    """Open a zstd Fernet tar archive (modes ``r``, ``w``, ``x``, ``a``)."""
    return open_tar(TarFile, filename, mode=mode, fernet_key=fernet_key, **kwargs)
