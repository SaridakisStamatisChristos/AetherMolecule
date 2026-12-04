from __future__ import annotations
import json
import os
import subprocess
import sys
import time
from .domain import DomainError, canonical_json
from .limits import CAP,rss

def chemistry(worker_operation: str, timeout: float = 30, cancel=None, **args):
    if not 0 < timeout <= 120:
        raise DomainError("limit", "Invalid operation timeout")
    payload = canonical_json({"operation": worker_operation, "args": args}).encode("utf-8")
    if len(payload) > 4 * 1024 * 1024:
        raise DomainError("limit", "Worker input exceeds limit")
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", PYTHONIOENCODING="utf-8")
    if cancel is not None and cancel():
        raise DomainError("cancelled","Chemistry operation cancelled")
    with subprocess.Popen([sys.executable,"-m","aethermolecule.worker"],stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env) as process:
        deadline=time.monotonic()+timeout
        pending=payload
        try:
            while True:
                if cancel is not None and cancel():
                    raise DomainError("cancelled","Chemistry operation cancelled")
                memory=rss(process.pid)
                if memory is not None and memory>CAP:
                    raise DomainError("memory_limit","Chemistry worker exceeded working-set budget")
                left=deadline-time.monotonic()
                if left<=0:
                    raise DomainError("timeout","Chemistry worker terminated on timeout")
                try:
                    stdout,_=process.communicate(input=pending,timeout=min(left,0.2))
                    break
                except subprocess.TimeoutExpired:
                    pending=None
        except BaseException:
            process.kill()
            process.communicate()
            raise
        if process.returncode or len(stdout)>32*1024*1024:
            raise DomainError("worker_failure","Chemistry worker failed")
    try:
        reply=json.loads(stdout)
    except ValueError as exc:
        raise DomainError("worker_failure","Invalid chemistry worker output") from exc
    if not reply["ok"]:
        raise DomainError(reply["code"],reply["message"])
    return reply["result"]

def batch_chemistry(operation,items,timeout=30):
    """Bounded fixed-operation batching; recursively isolate native worker failures."""
    if not isinstance(items,list) or not items or len(items)>64:
        raise DomainError("batch","Batch must contain 1–64 items")
    try:
        result=chemistry("batch",timeout=timeout,operation=operation,items=items)
        if not isinstance(result,list) or len(result)!=len(items):raise DomainError("worker_failure","Batch cardinality mismatch")
        return result
    except DomainError as exc:
        if exc.code not in {"timeout","worker_failure","memory_limit","limit"}:raise
        if len(items)==1:return [{"ok":False,"code":exc.code,"message":str(exc)}]
        mid=len(items)//2
        return batch_chemistry(operation,items[:mid],timeout)+batch_chemistry(operation,items[mid:],timeout)
