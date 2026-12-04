"""Fixed-operation worker; never evaluates user code."""
import json
import sys
from .domain import DomainError, canonical_json
from .limits import worker_limits
LIMITS=worker_limits()
from . import chem

OPERATIONS = {"identity": chem.identity, "descriptors": chem.descriptor_values,
              "fingerprint": chem.fingerprint, "substructure": chem.substructure,
              "depiction": chem.depiction, "conformers": chem.conformers,
              "sdf_block": chem.sdf_block, "validate_query": chem.validate_query,
              "edit_graph": chem.edit_graph, "draw_2d": chem.draw_2d,
              "parent_view":chem.parent_view,"batch":chem.batch_items,"resource_status":lambda:LIMITS}

def main():
    try:
        job = json.loads(sys.stdin.buffer.read(4 * 1024 * 1024 + 1))
        if set(job) != {"operation", "args"} or job["operation"] not in OPERATIONS:
            raise DomainError("operation", "Unsupported operation")
        if LIMITS["mode"]=="unsupported" and job["operation"]!="resource_status":
            raise DomainError("resource_unsupported","Hard worker resource mode unavailable")
        result = OPERATIONS[job["operation"]](**job["args"])
        print(canonical_json({"ok": True, "result": result}))
    except DomainError as exc:
        print(canonical_json({"ok": False, "code": exc.code, "message": str(exc)}))
    except (ValueError, TypeError, RuntimeError, OverflowError):
        print(canonical_json({"ok": False, "code": "operation_error", "message": "Chemistry operation failed"}))

if __name__ == "__main__":
    main()
