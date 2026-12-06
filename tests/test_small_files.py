# -*- encoding: utf-8 -*-
"""Test module

"""
import os
import importlib
import time
from random import randbytes
import urllib.request
import zipfile
import tarfile

from cryptography.fernet import Fernet, InvalidToken

import fernetfile
from fernetfile import FernetFile
from fernetfile.zstd import FernetFile as _ZstdFernetFile, open as fernetz_open
from fernetfile.tar import TarFile as _TarZstdFernetFile

import pytest


class ZstdFernetFile(_ZstdFernetFile):
    pass

class TarZstdFernetFile(_TarZstdFernetFile):
    pass

@pytest.mark.parametrize("fcls, size, nb", [
    (TarZstdFernetFile, 129, 100),
    (TarZstdFernetFile, 533, 20),
    (TarZstdFernetFile, 1089, 5),
])
def test_benchmark_tar(random_path, fcls, size, nb):

    params = {
        'fernet_key': Fernet.generate_key(),
    }
    dataf = os.path.join(random_path, 'test.frnt')
    time_start = time.time()
    file_size = 0
    data1f = os.path.join(random_path, 'file.data')
    data1 = randbytes(size)
    with open(data1f, 'wb') as ff:
        ff.write(data1)
    with fcls(dataf, mode='w', **params) as ff:
        for i in range(nb):
            ff.add(data1f, "%s-file.data"%i)
            file_size += os.path.getsize(data1f)
    time_write = time.time()
    with fcls(dataf, "r", **params) as ff:
        ff.extractall(os.path.join(random_path, 'extract_tar'), filter='data')
    time_read = time.time()
    # ~ assert data == datar
    comp_size = os.path.getsize(dataf)
    for i in range(nb):
        with open(os.path.join(random_path, 'extract_tar', "%s-file.data"%i),'rb') as ff:
            data1r = ff.read()
            assert data1 == data1r


