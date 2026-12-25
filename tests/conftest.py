# -*- encoding: utf-8 -*-
import pytest


@pytest.fixture
def random_path():
    """Create and return temporary directory"""
    import tempfile
    tmpdir = tempfile.TemporaryDirectory()
    yield tmpdir.name
    tmpdir.cleanup()

@pytest.fixture
def random_name():
    """Return a random string that can be used as filename"""
    import random
    import string
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))


def pytest_report_header(config):
    """Print the versions of what the tests exercise: the log of a CI says which engine it ran."""
    from importlib.metadata import PackageNotFoundError, version
    names = ("cofferfile", "fernetfile", "cryptography", "pyzstd", "coverage")
    versions = []
    for name in names:
        try:
            versions.append(f"{name} {version(name)}")
        except PackageNotFoundError:
            versions.append(f"{name} (no metadata)")
    import cofferfile
    return ["versions: " + ", ".join(versions), "cofferfile imported from: " + cofferfile.__file__]
