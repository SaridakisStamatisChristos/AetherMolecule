from __future__ import annotations
import hashlib
import json
from dataclasses import dataclass

MAX_INPUT = 64 * 1024 * 1024
MAX_RECORDS = 100_000
MAX_TEXT = 2048
MAX_HEAVY_ATOMS = 256
MAX_ATOMS = 2048
POLICY = "as_imported_sanitized:v1"
FP_PROFILE = "morgan:binary:r2:2048:chiral:connectivity:v1"

class DomainError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code

def canonical_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)

def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def graph_key(smiles: str, policy: str, version: str) -> str:
    fields = [s.encode("utf-8") for s in ("aethermolecule.graph.v1", smiles, policy, version)]
    return digest(b"".join(len(x).to_bytes(8, "big") + x for x in fields))

@dataclass(frozen=True)
class Fingerprint:
    profile: str
    version: str
    hex_bits: str

    def __post_init__(self) -> None:
        if len(self.hex_bits) != 512 or len(bytes.fromhex(self.hex_bits)) != 256:
            raise DomainError("invalid_fingerprint", "Expected 2048 bits")

    @property
    def bits(self) -> int:
        return int.from_bytes(bytes.fromhex(self.hex_bits), "little")
