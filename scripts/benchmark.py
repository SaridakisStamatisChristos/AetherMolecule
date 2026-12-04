"""Measured workload timings; repeated benign structures, not a unique-chemistry corpus."""
import hashlib
import json
import os
from pathlib import Path
import platform
import sys
import tempfile
import time
import statistics
import threading
import urllib.request
from aethermolecule.api import LabServer
from aethermolecule.store import Project
from aethermolecule.experiments import environment
from aethermolecule.render import scene_from_set,render_png

MOLECULES=("O","CCO","CC","CC(=O)O","C1CCCCC1","c1ccccc1","CCCO","CC(C)O")
def timed(fn):
    start=time.perf_counter();value=fn()
    return value,time.perf_counter()-start

def warm_http_pages(project,size):
    server=LabServer(project,0)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    values=[]
    try:
        for i in range(11):
            offset=min(i*50,max(0,size-50))
            start=time.perf_counter()
            with urllib.request.urlopen(server.origin+f"/api/v1/records?limit=50&offset={offset}",timeout=10) as r:
                body=json.load(r)
            elapsed=time.perf_counter()-start
            assert body["total"]==size and len(body["items"])==min(50,size-offset)
            if i:values.append(elapsed)
    finally:
        server.shutdown();server.server_close();thread.join(timeout=10)
    return {"samples_seconds":values,"median_seconds":statistics.median(values),"max_seconds":max(values)}

def main():
    if sys.platform.startswith("linux"):
        import resource
        allowed=sorted(os.sched_getaffinity(0));os.sched_setaffinity(0,allowed[:4])
        old=resource.getrlimit(resource.RLIMIT_AS)
        cap=min(8*1024**3,old[1]) if old[1]!=resource.RLIM_INFINITY else 8*1024**3
        resource.setrlimit(resource.RLIMIT_AS,(cap,cap))
    out=Path(sys.argv[1] if len(sys.argv)>1 else "evidence/benchmark.json")
    out.parent.mkdir(parents=True,exist_ok=True)
    report={"environment":environment(),"machine":platform.machine(),"logical_cpus":os.cpu_count(),
            "processor":platform.processor(),"effective_cpu_affinity":sorted(os.sched_getaffinity(0)) if sys.platform.startswith("linux") else None,
            "address_space_cap_bytes":cap if sys.platform.startswith("linux") else None,
            "physical_memory_bytes":os.sysconf("SC_PHYS_PAGES")*os.sysconf("SC_PAGE_SIZE") if sys.platform.startswith("linux") else None,
            "workload":"cyclic repetition of eight structures; one serial run per size","samples":[]}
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
            http=warm_http_pages(p,size)
            sample={"warm_http_page":http,"records":size,"unique_smiles":len(MOLECULES),"input_sha256":hashlib.sha256(data).hexdigest(),
                    "import_seconds":imp,"fingerprint_seconds":fp,"descriptor_and_cached_fp_seconds":desc,
                    "warm_exact_top20_seconds":search,"one_water_conformer_seconds":conf,"one_png_seconds":draw}
            if sys.platform.startswith("linux"):
                import resource
                sample["parent_peak_rss_kib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                sample["max_reaped_child_rss_kib"]=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
            sample["engineering_targets"]={"warm_http_max_below_500ms":http["max_seconds"]<=.5}
            if size==1000:
                sample["engineering_targets"]["import_fp_descriptors_below_120s"]=imp+fp+desc<=120
                if "parent_peak_rss_kib" in sample:
                    sample["engineering_targets"]["individual_process_peak_below_2GiB"]=max(sample["parent_peak_rss_kib"],sample["max_reaped_child_rss_kib"])<2*1024**2
            if size==10000:sample["engineering_targets"]["warm_exact_top20_below_2s"]=search<=2
            report["samples"].append(sample)
            out.write_text(json.dumps(report,indent=2),encoding="utf-8")
            print(json.dumps(sample),flush=True)

if __name__=="__main__":main()
