from __future__ import annotations
import json
import os
import subprocess
import sys
from .domain import DomainError, canonical_json

def chemistry(operation: str, timeout: float = 30, **args):
    if not 0 < timeout <= 120:
        raise DomainError("limit", "Invalid operation timeout")
    payload = canonical_json({"operation": operation, "args": args}).encode("utf-8")
    if len(payload) > 4 * 1024 * 1024:
        raise DomainError("limit", "Worker input exceeds limit")
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", PYTHONIOENCODING="utf-8")
    try:
        result = subprocess.run([sys.executable, "-m", "aethermolecule.worker"], input=payload,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, env=env)
    except subprocess.TimeoutExpired as exc:
        raise DomainError("timeout", "Chemistry worker terminated on timeout") from exc
    if result.returncode or len(result.stdout) > 32*1024*1024:
        raise DomainError("worker_failure", "Chemistry worker failed")
    try:
        reply = json.loads(result.stdout)
    except ValueError as exc:
        raise DomainError("worker_failure", "Invalid chemistry worker output") from exc
    if not reply["ok"]:
        raise DomainError(reply["code"], reply["message"])
    return reply["result"]
