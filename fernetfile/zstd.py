"""Zstd compressed Fernet files (multithreaded zstd compressor).

The layer is :class:`cofferfile.zstd.ZstdCofferFile`.
"""
from pyzstd import CParameter, DParameter  # noqa F401

from cofferfile.zstd import ZstdCofferFile, open_zstd

from . import APPEND, CHUNK_SIZE, EXCLUSIVE, MAX_CHUNK_SIZE, READ, WRITE  # noqa F401
from . import FernetFile as _FernetFile


class FernetFile(ZstdCofferFile):
    coffer_class = _FernetFile
    _encrypted_attr = 'fernet_file'

    def __init__(self, name=None, mode='r', fileobj=None, fernet_key=None, **kwargs):
        """``kwargs``: those of :class:`fernetfile.FernetFile`, ``level_or_option``,
        ``zstd_dict`` and the other arguments of ``pyzstd.ZstdFile``."""
        super().__init__(name, mode, fileobj=fileobj, fernet_key=fernet_key, **kwargs)

    def __repr__(self):
        s = repr(self.fernet_file)
        return '<ZstdFernetFile ' + s[1:-1] + ' ' + hex(id(self)) + '>'


def open(filename, mode="rb", fernet_key=None, encoding=None, errors=None, newline=None, **kwargs):
    """Open a zstd Fernet file in binary or text mode."""
    return open_zstd(FernetFile, filename, mode=mode, encoding=encoding, errors=errors,
        newline=newline, fernet_key=fernet_key, **kwargs)
