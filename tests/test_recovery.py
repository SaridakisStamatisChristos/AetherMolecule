import subprocess
import sys
import time
from aethermolecule.store import Project
from aethermolecule.experiments import Runner

def test_real_process_interruption_and_replay(tmp_path):
    p=Project(tmp_path/"lab",create=True)
    p.import_bytes(b"CCO ethanol\n"*12,"smiles")
    r=Runner(p)
    spec={"schema_version":1,"name":"recovery","collection":"default","operations":[{"kind":"descriptors","profile":"basic_v1"},{"kind":"fingerprints","profile":"morgan_r2_2048_chiral"}],"seed":1729,"resources":{"workers":1,"timeout_seconds_per_item":30},"outputs":["json"]}
    rid=r.create(spec)["id"]
    cmd=[sys.executable,"-c","from aethermolecule.store import Project; from aethermolecule.experiments import Runner; import sys; Runner(Project(sys.argv[1])).execute(sys.argv[2])",str(p.root),rid]
    proc=subprocess.Popen(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        until=time.monotonic()+60
        while time.monotonic()<until:
            s=r.status(rid)
            if s["state"]=="RUNNING" and s["counts"]["SUCCEEDED"]>0:
                break
            assert proc.poll() is None
            time.sleep(.025)
        else:
            raise AssertionError("No checkpoint observed")
        proc.kill()
        proc.wait(timeout=15)
        checkpoint=r.status(rid)
        assert checkpoint["state"]=="RUNNING"
        assert 0<checkpoint["counts"]["SUCCEEDED"]<12
        assert r.execute(rid,resume=True,recover=True)["state"]=="SUCCEEDED"
        fresh=r.create(spec)["id"]
        assert r.execute(fresh)["state"]=="SUCCEEDED"
        assert r.report(rid)["result_digest"]==r.report(fresh)["result_digest"]
        assert p.verify()["ok"]
    finally:
        if proc.poll() is None:
            proc.kill();proc.wait(timeout=15)
