"""Measured workload timings; repeated benign structures, not a unique-chemistry corpus."""
import hashlib
import json
import os
from pathlib import Path
import platform
import sys
import tempfile
import time
from aethermolecule.store import Project
from aethermolecule.experiments import environment
from aethermolecule.render import scene_from_set,render_png

MOLECULES=("O","CCO","CC","CC(=O)O","C1CCCCC1","c1ccccc1","CCCO","CC(C)O")
def timed(fn):
    start=time.perf_counter();value=fn()
    return value,time.perf_counter()-start

def main():
    out=Path(sys.argv[1] if len(sys.argv)>1 else "evidence/benchmark.json")
    out.parent.mkdir(parents=True,exist_ok=True)
    report={"environment":environment(),"machine":platform.machine(),"logical_cpus":os.cpu_count(),
            "processor":platform.processor(),"workload":"cyclic repetition of eight structures; one serial run per size","samples":[]}
    for size in (100,1000,10000):
        with tempfile.TemporaryDirectory() as d:
            p=Project(Path(d)/"lab",create=True)
            data="".join(f"{MOLECULES[i%len(MOLECULES)]} record-{i}\n" for i in range(size)).encode()
            result,imp=timed(lambda:p.import_bytes(data,"smiles"));assert result["valid"]==size
            _,fp=timed(lambda:p.analytics_snapshot())
            (rows,invalid),desc=timed(lambda:p.analytics_snapshot(descriptors=True));assert len(rows)==size and invalid==0
            rec=result["records"][0]
            hits,search=timed(lambda:p.similarity(rec["id"]));assert len(hits)==20 and hits[0]["similarity"]==1
            c,conf=timed(lambda:p.conformer_set(rec["id"],rec["revision"],count=1))
            png,draw=timed(lambda:render_png(scene_from_set(c)))
            assert png.startswith(b"\x89PNG")
            sample={"records":size,"unique_smiles":len(MOLECULES),"input_sha256":hashlib.sha256(data).hexdigest(),
                    "import_seconds":imp,"fingerprint_seconds":fp,"descriptor_and_cached_fp_seconds":desc,
                    "warm_exact_top20_seconds":search,"one_water_conformer_seconds":conf,"one_png_seconds":draw}
            if sys.platform.startswith("linux"):
                import resource
                sample["parent_peak_rss_kib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                sample["max_reaped_child_rss_kib"]=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
            report["samples"].append(sample)
            out.write_text(json.dumps(report,indent=2),encoding="utf-8")
            print(json.dumps(sample),flush=True)

if __name__=="__main__":main()
