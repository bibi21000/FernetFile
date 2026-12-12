"""GPT-6 adversarial boundary regression tests for FernetFile."""
import io, struct
import pytest
from cofferfile import MAX_CHUNK_SIZE
from cryptography.fernet import Fernet
from fernetfile import FernetFile

KEY = Fernet.generate_key()
class Keep(io.BytesIO):
    def close(self): pass

def test_rejects_chunk_length_one_byte_over_limit_before_payload_read():
    hostile_header = struct.pack("<8I", MAX_CHUNK_SIZE + 1, 1, 1, 0, 0, 0, 0, 0)
    with FernetFile(fileobj=Keep(hostile_header), mode="rb", fernet_key=KEY) as f:
        with pytest.raises(ValueError, match="too large"):
            f.read(1)
