"""Behaviour shared by the cipher packages: see ``cofferfile_tests``."""
from cofferfile_tests import CipherContract, CipherSpec, CompatContract

def payload_size(n):
    """A Fernet token is base64 text."""
    return 4 * ((57 + 16 * ((n + 82) // 16 + 1) + 2) // 3)


SPEC = CipherSpec("fernet", payload_size=payload_size)


class TestContract(CipherContract):
    spec = SPEC


class TestCompat(CompatContract):
    spec = SPEC
