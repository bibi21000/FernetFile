# -*- encoding: utf-8 -*-
"""Perverse boundary tests of audit v7.0 (2026-12-29).

Two kinds of test, as in ``test_audit_v6_limits.py`` (the findings which were
open when the report was written are fixed, their tests are now plain ones):

* plain tests pin a guarantee;
* ``known_risk`` tests characterize what is by design today: update the test and
  AUDITS.md together when it changes.

The guarantees on dropped writers and failed writes need ``cofferfile`` 2.1.0.
"""
import errno
import gc
import io
import pathlib
import random
import tarfile
import warnings
from importlib.metadata import version

import pytest
from cryptography.fernet import Fernet

import fernetfile
import fernetfile.tar
import fernetfile.zstd
from cofferfile import IntegrityError, TruncatedError

ROOT = pathlib.Path(__file__).resolve().parent.parent
KEY = Fernet.generate_key()
LAYERS = {
    'raw': fernetfile.FernetFile,
    'zstd': fernetfile.zstd.FernetFile,
    'tar': fernetfile.tar.TarFile,
}
STREAMS = ['raw', 'zstd']
# Incompressible and fixed: every run cuts the files at the same places
PAYLOAD = random.Random(7).randbytes(5000)

pytestmark = pytest.mark.filterwarnings('ignore::cofferfile.UnpatchedTarfileWarning')


class Kept(io.BytesIO):
    """A BytesIO which survives the close() of the writer."""
    def close(self):
        pass


def put(layer, handle, data, name='m'):
    if layer == 'tar':
        info = tarfile.TarInfo(name)
        info.size = len(data)
        handle.addfile(info, io.BytesIO(data))
    else:
        handle.write(data)


def get(layer, source, **kwargs):
    with LAYERS[layer](None, 'r', fileobj=source, fernet_key=KEY, **kwargs) as handle:
        if layer == 'tar':
            return b''.join(handle.extractfile(m).read() for m in handle.getmembers())
        return handle.read()


def build(layer, data, **kwargs):
    out = Kept()
    handle = LAYERS[layer](None, 'w', fileobj=out, fernet_key=KEY, **kwargs)
    put(layer, handle, data)
    handle.close()
    return out.getvalue()


def test_the_engine_is_at_least_2_1_0():
    major, minor = (int(x) for x in version('cofferfile').split('.')[:2])
    assert (major, minor) >= (2, 1), 'upgrade cofferfile: see finding F7-M-3'


# --------------------------------------------------------------------------
# A disk which fails at every possible moment, in every possible way
# --------------------------------------------------------------------------

class Saboteur(Kept):
    """Fails at the ``at``-th write() only, then works again (the worst case:
    a caller which swallows the error can carry on)."""
    def __init__(self, at, fault):
        super().__init__()
        self.at, self.fault, self.calls = at, fault, 0

    def write(self, data):
        self.calls += 1
        if self.calls != self.at:
            return super().write(data)
        if self.fault == 'torn':            # half is written, then the error
            super().write(bytes(data[:len(data) // 2]))
            raise OSError(errno.ENOSPC, 'torn write')
        if self.fault == 'stuck':           # accepts nothing
            return 0
        if self.fault == 'interrupt':
            raise KeyboardInterrupt
        raise OSError(errno.ENOSPC, 'disk full')


@pytest.mark.parametrize('fault', ['full', 'torn', 'stuck', 'interrupt'])
@pytest.mark.parametrize('layer', list(LAYERS))
def test_no_write_fault_ever_yields_a_silently_different_file(layer, fault):
    """Every write() call of the output is sabotaged in turn. The caller
    swallows everything and carries on. What is on disk is either refused by a
    reader, or is exactly the data with no error ever reported."""
    at = 0
    while True:
        at += 1
        out = Saboteur(at, fault)
        errors = []
        handle = None
        try:
            handle = LAYERS[layer](None, 'w', fileobj=out, fernet_key=KEY,
                chunk_size=512)
            put(layer, handle, PAYLOAD)
        except (OSError, KeyboardInterrupt) as exc:
            errors.append(exc)
        if handle is not None:
            try:
                handle.close()
            except (OSError, KeyboardInterrupt) as exc:
                errors.append(exc)
        if out.calls < at:
            break       # the fault was never reached: every call was covered
        try:
            got = get(layer, io.BytesIO(out.getvalue()))
        except Exception:
            assert errors, f'write #{at}: unreadable file, but no error was raised'
        else:
            assert got == PAYLOAD, f'write #{at}: silent corruption'
    assert at > 1


@pytest.mark.parametrize('layer', list(LAYERS))
def test_an_output_which_takes_one_byte_at_a_time(layer):
    class Dribble(Kept):
        def write(self, data):
            return super().write(bytes(data[:1]))

    out = Dribble()
    handle = LAYERS[layer](None, 'w', fileobj=out, fernet_key=KEY, chunk_size=700)
    put(layer, handle, PAYLOAD)
    handle.close()
    assert get(layer, io.BytesIO(out.getvalue())) == PAYLOAD


# --------------------------------------------------------------------------
# Sources which stall or dribble
# --------------------------------------------------------------------------

class Stalling(io.RawIOBase):
    """Non blocking: the ``at``-th read() returns None; short reads."""
    def __init__(self, data, at=0, step=None):
        self.data, self.at, self.step, self.calls = io.BytesIO(data), at, step, 0

    def readable(self):
        return True

    def read(self, size=-1):
        self.calls += 1
        if self.calls == self.at:
            return None
        if self.step and size > 0:
            size = min(size, self.step)
        return self.data.read(size)


def test_a_stall_at_any_read_loses_nothing_when_the_caller_reads_until_empty():
    blob = build('raw', PAYLOAD, chunk_size=512)
    at = 0
    while True:
        at += 1
        source = Stalling(blob, at=at, step=97)
        got = b''
        with fernetfile.FernetFile(None, 'r', fileobj=source, fernet_key=KEY) as handle:
            while True:
                try:
                    piece = handle.read()
                except BlockingIOError:
                    continue
                if piece == b'':
                    break
                got += piece or b''
        assert got == PAYLOAD, f'stall at read #{at}'
        if source.calls < at:
            break


def test_one_read_of_a_stalling_source_may_be_partial_known_risk():
    """The io convention of non blocking streams: only b'' is the end."""
    blob = build('raw', PAYLOAD, chunk_size=512)
    source = Stalling(blob, at=11, step=97)
    with fernetfile.FernetFile(None, 'r', fileobj=source, fernet_key=KEY) as handle:
        first = handle.read()
        assert 0 < len(first) < len(PAYLOAD)
        assert first + handle.read() == PAYLOAD


def test_a_stall_at_any_read_of_a_zstd_file_never_shortens_it_silently():
    blob = build('zstd', PAYLOAD, chunk_size=512)
    at = 0
    while True:
        at += 1
        source = Stalling(blob, at=at, step=97)
        try:
            got = get('zstd', source)
        except BlockingIOError:
            pass
        else:
            assert got == PAYLOAD, f'stall at read #{at}: partial data'
        if source.calls < at:
            break


@pytest.mark.parametrize('layer', STREAMS)
def test_a_source_which_gives_one_byte_at_a_time(layer):
    blob = build(layer, PAYLOAD, chunk_size=512)
    assert get(layer, Stalling(blob, step=1)) == PAYLOAD


# --------------------------------------------------------------------------
# Truncation at every single byte
# --------------------------------------------------------------------------

@pytest.mark.parametrize('layer', list(LAYERS))
def test_truncation_at_every_byte_offset(layer):
    data = PAYLOAD[:600]
    blob = build(layer, data, chunk_size=256)
    for cut in range(len(blob)):
        try:
            got = get(layer, io.BytesIO(blob[:cut]))
        except Exception:
            continue
        # tarfile may stop at its end-of-archive blocks, before our end marker
        assert layer == 'tar' and got == data, f'{layer}: cut at {cut} accepted'


# --------------------------------------------------------------------------
# Absurd sizes, many sessions
# --------------------------------------------------------------------------

@pytest.mark.parametrize('layer', STREAMS)
@pytest.mark.parametrize('chunk_size,buffer_size', [(1, 1), (1, 4096), (4096, 1)])
def test_one_byte_chunks_and_buffers_over_random_append_sessions(
        random_path, layer, chunk_size, buffer_size):
    rnd = random.Random(chunk_size * 31 + buffer_size)
    path = f'{random_path}/f'
    model = b''
    # only the raw layer takes write_buffer_size (F7-I-2)
    extra = {'write_buffer_size': buffer_size} if layer == 'raw' else {}
    for session in range(6):
        with LAYERS[layer](path, 'ab' if session else 'wb', fernet_key=KEY,
                chunk_size=chunk_size, **extra) as handle:
            for _ in range(rnd.randrange(4)):    # sessions with no write too
                piece = rnd.randbytes(rnd.choice([0, 1, 2, 63]))
                handle.write(piece)
                model += piece
    with LAYERS[layer](path, 'rb', fernet_key=KEY) as handle:
        assert handle.read() == model


# --------------------------------------------------------------------------
# Writers which are abandoned in the most hostile way
# --------------------------------------------------------------------------

@pytest.mark.parametrize('atomic', [False, True])
@pytest.mark.parametrize('layer', list(LAYERS))
def test_a_writer_lost_in_a_reference_cycle_with_warnings_as_errors(
        random_path, layer, atomic):
    path = pathlib.Path(random_path) / 'f'
    path.write_bytes(build(layer, b'previous'))
    was_enabled = gc.isenabled()
    gc.disable()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error')
            handle = LAYERS[layer](str(path), 'w', fernet_key=KEY, atomic=atomic)
            put(layer, handle, b'half')
            cycle = [handle]
            cycle.append(cycle)
            del handle, cycle
            gc.collect()
    finally:
        if was_enabled:
            gc.enable()
    if atomic:
        assert get(layer, io.BytesIO(path.read_bytes())) == b'previous'
        assert [p.name for p in path.parent.iterdir()] == ['f']
    else:
        with pytest.raises(Exception):
            get(layer, io.BytesIO(path.read_bytes()))


@pytest.mark.parametrize('atomic', [False, True])
@pytest.mark.parametrize('layer', STREAMS)
def test_ctrl_c_in_a_with_block(random_path, layer, atomic):
    path = f'{random_path}/f'
    with LAYERS[layer](path, 'wb', fernet_key=KEY) as handle:
        handle.write(b'previous')
    with pytest.raises(KeyboardInterrupt):
        with LAYERS[layer](path, 'wb', fernet_key=KEY, atomic=atomic) as handle:
            handle.write(PAYLOAD)
            raise KeyboardInterrupt
    if atomic:
        with LAYERS[layer](path, 'rb', fernet_key=KEY) as handle:
            assert handle.read() == b'previous'
    else:
        with pytest.raises(TruncatedError):
            with LAYERS[layer](path, 'rb', fernet_key=KEY) as handle:
                handle.read()


# --------------------------------------------------------------------------
# Hostile arguments never destroy an existing file
# --------------------------------------------------------------------------

HOSTILE = [
    {'chunk_size': 0}, {'chunk_size': 2 ** 62}, {'max_chunk_size': 0},
    {'allow_legacy': 0}, {'permissions': -1}, {'permissions': '600'},
    {'level_or_option': {'x': 1}}, {'level_or_option': 999},
    {'zstd_dict': b'not a dict'}, {'write_buffer_size': -1}, {'bogus': None},
]


@pytest.mark.parametrize('kwargs', HOSTILE, ids=repr)
@pytest.mark.parametrize('layer', list(LAYERS))
def test_a_refused_argument_leaves_the_file_untouched(random_path, layer, kwargs):
    path = pathlib.Path(random_path) / 'f'
    before = build(layer, b'precious')
    path.write_bytes(before)
    try:
        LAYERS[layer](str(path), 'w', fernet_key=KEY, **kwargs).close()
    except Exception:
        gc.collect()
        assert path.read_bytes() == before


@pytest.mark.parametrize('atomic', [False, True])
@pytest.mark.parametrize('mode', ['wt', 'xt', 'at', 'rt'])
def test_a_text_mode_of_tar_open_is_refused_without_damage(random_path, mode, atomic):
    path = pathlib.Path(random_path) / 'f'
    before = build('tar', b'precious')
    path.write_bytes(before)
    with pytest.raises(ValueError, match='binary'):
        fernetfile.tar.open(str(path), mode, fernet_key=KEY, atomic=atomic)
    gc.collect()
    assert path.read_bytes() == before
    assert [p.name for p in path.parent.iterdir()] == ['f']


@pytest.mark.parametrize('mode', ['wt', 'xt'])
def test_a_text_mode_of_tar_open_creates_nothing(random_path, mode):
    with pytest.raises(ValueError):
        fernetfile.tar.open(f'{random_path}/new', mode, fernet_key=KEY)
    assert list(pathlib.Path(random_path).iterdir()) == []


@pytest.mark.parametrize('atomic', [False, True])
def test_a_failed_tar_with_block_releases_its_files(random_path, atomic):
    handle = fernetfile.tar.TarFile(f'{random_path}/f', 'w', fernet_key=KEY,
        atomic=atomic)
    try:
        with pytest.raises(KeyError):
            with handle:
                raise KeyError
        assert handle.fernet_file.closed
    finally:
        handle.close()


@pytest.mark.parametrize('atomic', [False, True])
def test_close_after_a_failed_tar_with_block_releases_without_sealing(
        random_path, atomic):
    path = pathlib.Path(random_path) / 'f'
    handle = fernetfile.tar.TarFile(str(path), 'w', fernet_key=KEY, atomic=atomic)
    with pytest.raises(KeyError):
        with handle:
            put('tar', handle, b'half')
            raise KeyError
    handle.close()
    assert handle.fernet_file.closed
    if atomic:
        assert list(path.parent.iterdir()) == []
    else:
        with pytest.raises(Exception):
            get('tar', io.BytesIO(path.read_bytes()))


@pytest.mark.parametrize('atomic', [False, True])
@pytest.mark.parametrize('mode', ['a', 'ab', 'a:'])
@pytest.mark.parametrize('opener', ['TarFile', 'open'])
def test_appending_to_a_tar_archive_is_refused_without_damage(
        random_path, opener, mode, atomic):
    path = pathlib.Path(random_path) / 'f'
    before = build('tar', b'first')
    path.write_bytes(before)
    for target in (path, path.parent / 'new'):
        with pytest.raises(io.UnsupportedOperation, match='appended'):
            getattr(fernetfile.tar, opener)(str(target), mode, fernet_key=KEY,
                atomic=atomic)
    assert path.read_bytes() == before
    assert [p.name for p in path.parent.iterdir()] == ['f']


@pytest.mark.parametrize('fault', ['full', 'torn', 'stuck', 'interrupt'])
@pytest.mark.parametrize('size', [100, 600_000], ids=['buffered', 'flushed'])
@pytest.mark.parametrize('at', [1, 2, 3])
def test_a_dying_disk_inside_a_tar_with_block_reports_the_first_error(
        at, size, fault):
    """Whether the disk fails inside the block or during the clean up, the
    error reported is the first one, and the files are released. Only a Ctrl-C
    during the clean up takes over: it is never swallowed."""
    out = Saboteur(at, fault)
    handle = fernetfile.tar.TarFile(None, 'w', fileobj=out, fernet_key=KEY,
        chunk_size=512)
    reached_my_error = False
    with pytest.raises((OSError, KeyboardInterrupt, KeyError)) as raised:
        with handle:
            put('tar', handle, random.Random(3).randbytes(size))
            reached_my_error = True
            raise KeyError('mine')
    if not reached_my_error:
        assert raised.type is not KeyError
    elif raised.type is not KeyError:
        assert raised.type is KeyboardInterrupt and fault == 'interrupt'
    assert handle.fernet_file.closed
    with pytest.raises(Exception):
        get('tar', io.BytesIO(out.getvalue()))


# --------------------------------------------------------------------------
# Known risks
# --------------------------------------------------------------------------

def test_interleaved_appenders_corrupt_the_file_but_never_lie_known_risk(random_path):
    path = f'{random_path}/f'
    fernetfile.open(path, 'wb', fernet_key=KEY).close()
    a, b = (fernetfile.open(path, 'ab', fernet_key=KEY, chunk_size=100)
        for _ in range(2))
    for _ in range(3):
        for handle, byte in ((a, b'a'), (b, b'b')):
            handle.write(byte * 200)
            handle.flush()
    a.close()
    b.close()
    with pytest.raises(IntegrityError):
        with fernetfile.open(path, 'rb', fernet_key=KEY) as handle:
            handle.read()


def test_data_is_recoverable_after_an_interrupted_zstd_append_known_risk(random_path):
    """The recipe of UPGRADING.md, run verbatim."""
    path = f'{random_path}/f'
    with fernetfile.zstd.open(path, 'wb', fernet_key=KEY) as handle:
        handle.write(b'old' * 10)
    with pytest.raises(KeyError):
        with fernetfile.zstd.open(path, 'ab', fernet_key=KEY) as handle:
            handle.write(b'new')
            raise KeyError
    text = (ROOT / 'UPGRADING.md').read_text(encoding='utf-8')
    section = text.split('## Recovering after an interrupted append')[1]
    scope = {}
    exec(section.split('```python\n')[1].split('```')[0], scope)
    data, error = scope['recover'](path, KEY)
    assert data.startswith(b'old' * 10) and error is not None


def test_a_short_tar_member_swallowed_by_the_caller_known_risk(random_path):
    """Same as the standard library: the archive is sealed, authentic and wrong."""
    path = f'{random_path}/f'
    with fernetfile.tar.TarFile(path, 'w', fernet_key=KEY) as handle:
        info = tarfile.TarInfo('a')
        info.size = 1000
        with pytest.raises(OSError):
            handle.addfile(info, io.BytesIO(b'short'))
        put('tar', handle, b'B' * 1000, name='b')
    with fernetfile.tar.TarFile(path, 'r', fernet_key=KEY) as handle:
        assert handle.getnames() == ['a']


@pytest.mark.parametrize('layer', list(LAYERS))
def test_the_file_object_of_the_caller_is_closed_known_risk(layer):
    out = io.BytesIO()
    LAYERS[layer](None, 'w', fileobj=out, fernet_key=KEY).close()
    assert out.closed


def test_a_tiny_file_expands_twenty_thousand_times_known_risk():
    out = Kept()
    with fernetfile.zstd.FernetFile(None, 'w', fileobj=out, fernet_key=KEY) as handle:
        for _ in range(64):
            handle.write(bytes(1 << 20))
    assert len(out.getvalue()) < (64 << 20) // 5000
    with fernetfile.zstd.FernetFile(None, 'r', fileobj=io.BytesIO(out.getvalue()),
            fernet_key=KEY) as handle:
        assert len(handle.read(4096)) <= 4096     # bounded reads stay bounded


# --------------------------------------------------------------------------
# The documentation and the package
# --------------------------------------------------------------------------

def readme_tar_class():
    text = (ROOT / 'README.md').read_text(encoding='utf-8')
    section = text.split('## And chain it to tar and bz2')[1]
    scope = {}
    exec(section.split('```\n')[1], scope)
    return scope['TarBz2FernetFile']


def test_readme_tar_bz2_round_trip_and_traversal(random_path):
    cls = readme_tar_class()
    path = f'{random_path}/f'
    with cls(path, 'w', fernet_key=KEY) as handle:
        put('tar', handle, b'evil', name='../escaped')
    out = pathlib.Path(random_path) / 'out'
    out.mkdir()
    with cls(path, 'r', fernet_key=KEY) as handle:
        assert handle.extractfile('../escaped').read() == b'evil'
        with pytest.raises(tarfile.TarError):
            handle.extractall(out)
    assert not (out.parent / 'escaped').exists()


@pytest.mark.parametrize('kwargs', [
    {'mode': 'wb'}, {'mode': 'a'}, {'mode': 'w', 'compresslevel': 99}], ids=repr)
def test_readme_tar_bz2_bad_arguments_destroy_nothing(random_path, kwargs):
    path = pathlib.Path(random_path) / 'f'
    path.write_bytes(b'precious')
    with pytest.raises(ValueError):
        readme_tar_class()(str(path), fernet_key=KEY, **kwargs)
    assert path.read_bytes() == b'precious'


def test_readme_tar_bz2_exception_does_not_seal(random_path):
    cls = readme_tar_class()
    path = f'{random_path}/f'
    with pytest.raises(KeyError):
        with cls(path, 'w', fernet_key=KEY) as handle:
            put('tar', handle, b'half')
            raise KeyError
    assert handle.fernet_file.closed
    with pytest.raises(Exception):
        with cls(path, 'r', fernet_key=KEY) as handle:
            handle.getmembers()


def test_no_patch_leftover_is_packaged():
    assert not list((ROOT / 'fernetfile').glob('*.rej'))
