"""

.. include:: ../README.md
   :start-line: 1


"""
__author__ = 'bibi21000 aka Sébastien GALLET'
__email__ = 'bibi21000@gmail.com'

__all__ = ["AuthenticationError", "FernetCryptor", "FernetFile", "open"]

from cofferfile import (  # noqa F401
    APPEND,
    CHUNK_SIZE,
    EXCLUSIVE,
    MAX_CHUNK_SIZE,
    READ,
    WRITE,
    WRITE_BUFFER_SIZE,
    AuthenticationError,
    Cryptor,
    EncryptFile,
    _open_t,
)
from cofferfile.decorator import reify
from cofferfile.kdf import KdfProfiles

class FernetFile(EncryptFile):
    """
    `fernetfile.zstd`
    `fernetfile.tar`
    """

    def __init__(self, filename=None, mode=None, fileobj=None,
            chunk_size=CHUNK_SIZE, write_buffer_size=WRITE_BUFFER_SIZE,
            fernet_key=None, format_version=None, allow_legacy=True,
            atomic=False, verify_append=True, permissions=None, nofollow=False,
            max_chunk_size=MAX_CHUNK_SIZE,
        ):
        """Constructor for the FernetFile class.

        At least one of fileobj and filename must be given a
        non-trivial value.

        The new class instance is based on fileobj, which can be a regular
        file, an io.BytesIO object, or any other object which simulates a file.
        It defaults to None, in which case filename is opened to provide
        a file object.

        When fileobj is not None, the filename argument is not opened: it is
        only used as the name of the file object. It defaults to the name of
        fileobj, if discernible; otherwise, it defaults to the empty string.

        The mode argument can be any of 'r', 'rb', 'a', 'ab', 'w', 'wb', 'x', or
        'xb' depending on whether the file will be read or written.  The default
        is the mode of fileobj if discernible; otherwise, the default is 'rb'.
        A mode of 'r' is equivalent to one of 'rb', and similarly for 'w' and
        'wb', 'a' and 'ab', and 'x' and 'xb'.

        The fernet_key argument is the Fernet key used to crypt/decrypt data.

        Encryption is done by chunks to reduce memory footprint. The default
        chunk_size is 64KB.

        ``atomic``, ``verify_append``, ``permissions`` and ``nofollow`` are
        handled by :class:`cofferfile.EncryptFile` (see its documentation):
        write to a temporary file renamed on close, check the existing file
        before appending, mode of the created file, and refusal of symbolic
        links. ``permissions`` is ``None`` or an ``int`` between 0 and 0o777
        (``ValueError`` otherwise, before any file is touched).

        ``allow_legacy`` (reading, default ``True``) accepts the files written before
        cipher suite 1. Their chunks have no authenticated sequence number or end
        marker, and the header of the chunks written by 1.0.x is not authenticated:
        while it is ``True``, a valid legacy chunk can be replayed or spliced before or
        after a current stream, and anybody who can modify a file written by 1.0.x can
        drop or reorder its chunks without the key. Pass ``allow_legacy=False`` for
        files you do not trust, or once your files were rewritten in the current
        format: a legacy chunk then raises :class:`cofferfile.LegacyFormatError`.

        ``max_chunk_size`` (reading) is the biggest encrypted chunk accepted, 64 MiB by
        default. A reader allocates a chunk *before* it can authenticate it: lower it
        (for example ``max_chunk_size=1024 * 1024``) when you open files you do not
        trust and know the ``chunk_size`` they were written with. A file written with a
        bigger ``chunk_size`` is then refused. A Fernet token is base64 text, so an
        encrypted chunk is about a third bigger than its data:
        ``4 * ceil((57 + 16 * ((chunk_size + 58) // 16 + 1)) / 3)`` bytes (87500 for the
        default ``chunk_size``, 65504).

        A chunk which fails authentication (wrong key, modified data or
        header) raises :class:`AuthenticationError`.
        """
        super().__init__(filename=filename, mode=mode, fileobj=fileobj,
            chunk_size=chunk_size, write_buffer_size=write_buffer_size,
            cryptor='fernet', fernet_key=fernet_key,
            format_version=format_version, allow_legacy=allow_legacy,
            atomic=atomic, verify_append=verify_append,
            permissions=permissions, nofollow=nofollow,
            max_chunk_size=max_chunk_size)

    def __repr__(self):
        s = repr(self.myfileobj)
        return '<FernetFile ' + s[1:-1] + ' ' + hex(id(self)) + '>'

class FernetCryptor(Cryptor):
    """Fernet, chunk by chunk.

    Fernet has no associated data, so the header of a chunk can not be bound
    the way an AEAD does. Suite 1 puts a copy of the header (format version,
    cipher suite: ``Cryptor.header_aad``) at the start of the encrypted data,
    where the HMAC of Fernet authenticates it, and the reader checks that it
    equals the header it found next to the chunk. A modified header fails the
    authentication (``AuthenticationError``). Cost: 32 bytes per chunk.

    Suite 0: the header is not authenticated (files written by the previous
    releases, still readable).
    """

    SUITE_VERSION = 1
    AAD_SUITE = 1

    @reify
    def _imp_hmac(cls):
        """Lazy loader for hmac"""
        import importlib
        return importlib.import_module('hmac')

    @reify
    def _imp_base64(cls):
        """Lazy loader for base64"""
        import importlib
        return importlib.import_module('base64')

    @reify
    def _imp_cryptography_fernet(cls):
        """Lazy loader for cryptography.fernet"""
        import importlib
        return importlib.import_module('cryptography.fernet')

    @reify
    def _imp_cryptography_argon2(cls):
        """Lazy loader for cryptography.hazmat.primitives.kdf.argon2"""
        import importlib
        return importlib.import_module('cryptography.hazmat.primitives.kdf.argon2')

    def __init__(self, fernet_key=None, **kwargs):
        super().__init__(**kwargs)
        if fernet_key is None:
            raise ValueError(f"Invalid fernet_key: {fernet_key!r}")
        self.fernet = self._imp_cryptography_fernet.Fernet(fernet_key)

    KDF_FLOOR_KEYS = ('iterations', 'memory_cost')

    KDF_PROFILES = KdfProfiles({
        # Frozen profiles: never edit one, add a new one (see UPGRADING.md).
        # 1: first releases (1 pass, 64 MiB).
        1: {'key_len': 32, 'iterations': 1, 'lanes': 4, 'memory_cost': 64 * 1024, 'salt_len': 16},
        # 2: RFC 9106 "second recommended option" with 4 times the memory
        # (3 passes, 256 MiB).
        2: {'key_len': 32, 'iterations': 3, 'lanes': 4, 'memory_cost': 256 * 1024, 'salt_len': 16},
    }, default=2)

    @classmethod
    def derive(cls, password, salt=None, key_len=None, iterations=None,
            lanes=None, memory_cost=None, *, profile=None, normalize=None, allow_weak=False):
        """Derive a key from password (experimental)
        See https://cryptography.io/en/latest/hazmat/primitives/key-derivation-functions/#argon2id

        The parameters come from the KDF profile (see ``KDF_PROFILES``). The
        default profile is the strongest one; ``profile=1`` derives again the
        key of the previous releases. Explicit ``key_len``, ``iterations``,
        ``lanes`` and ``memory_cost`` (KiB) override the profile. ``iterations`` and
        ``memory_cost`` are refused below the weakest frozen profile (1 pass,
        64 MiB, see ``kdf_floors()``) unless ``allow_weak=True``.

        An empty password is refused. ``normalize`` (``'NFC'``...) applies a
        Unicode normalization to a ``str`` password, see ``Cryptor.derive``.
        A caller-supplied ``salt`` must be bytes-like and at least
        ``salt_len`` bytes long (an empty or too-short salt would silently
        weaken the derivation); ``None`` generates ``salt_len`` random bytes.

        The profile and the salt are not stored in the encrypted file: keep
        them with it. Returns ``(salt, urlsafe base64 key)``.
        """
        cls._check_kdf_floors(allow_weak, iterations=iterations, memory_cost=memory_cost)
        params = cls.kdf_params(profile, key_len=key_len, iterations=iterations,
            lanes=lanes, memory_cost=memory_cost, normalize=normalize)
        salt = cls._derive_salt(salt, params)
        password = cls._password_bytes(password, params.get('normalize'))
        kdf = cls._imp_cryptography_argon2.Argon2id(
            salt=salt,
            length=params['key_len'],
            iterations=params['iterations'],
            lanes=params['lanes'],
            memory_cost=params['memory_cost']
        )
        return salt, cls._imp_base64.urlsafe_b64encode(kdf.derive(password))

    def auth_errors(self):
        return (self._imp_cryptography_fernet.InvalidToken,)

    def _decrypt(self, chunk):
        return self.fernet.decrypt(chunk)

    def _encrypt(self, chunk):
        return self.fernet.encrypt(chunk)

    def _decrypt_suite_0(self, chunk):
        # Suite 0: no header in the data. A suite-1 chunk whose header words were
        # rewritten to 0 would come out here with the copy of its header in front
        # of the data (finding v2-C-1): refuse it.
        return self._refuse_header_copy(self._decrypt(chunk))

    def _encrypt_aad(self, chunk, aad):
        return self.fernet.encrypt(aad + chunk)

    def _decrypt_aad(self, chunk, aad):
        plain = self.fernet.decrypt(chunk)
        if not self._imp_hmac.compare_digest(plain[:len(aad)], aad):
            # Authentic data, but written under another header
            raise self._imp_cryptography_fernet.InvalidToken()
        return plain[len(aad):]


def open(filename, mode="rb", fernet_key=None,
         encoding=None, errors=None, newline=None,
         chunk_size=CHUNK_SIZE, format_version=None, allow_legacy=True,
         atomic=False, verify_append=True, permissions=None, nofollow=False,
         max_chunk_size=MAX_CHUNK_SIZE):
    """Open a Fernet file in binary or text mode.

    The filename argument can be an actual filename (a str or bytes object), or
    an existing file object to read from or write to.

    The mode argument can be "r", "rb", "w", "wb", "x", "xb", "a" or "ab" for
    binary mode, or "rt", "wt", "xt" or "at" for text mode. The default mode is
    "rb".

    For binary mode, this function is equivalent to the FernetFile constructor:
    FernetFile(filename, mode, fernet_key). In this case, the encoding, errors
    and newline arguments must not be provided.

    For text mode, a FernetFile object is created, and wrapped in an
    io.TextIOWrapper instance with the specified encoding, error handling
    behavior, and line ending(s).

    Encryption is done by chunks to reduce memory footprint. The default
    chunk_size is 64KB.

    Files are written with the chunk format ``format_version`` (default: the
    current one). Older files are read unless ``allow_legacy=False``.

    ``atomic``, ``verify_append``, ``permissions`` and ``nofollow`` are
    described in :class:`cofferfile.EncryptFile`.

    ``max_chunk_size`` is the biggest encrypted chunk a reader accepts (default 64 MiB,
    see :class:`cofferfile.Cryptor`): lower it to bound the memory used before a
    chunk is authenticated.
    """
    return _open_t(filename, mode=mode,
         encoding=encoding, errors=errors, newline=newline,
         chunk_size=chunk_size,
         cryptor='fernet', fernet_key=fernet_key,
         format_version=format_version, allow_legacy=allow_legacy,
         atomic=atomic, verify_append=verify_append,
         permissions=permissions, nofollow=nofollow,
         max_chunk_size=max_chunk_size)
