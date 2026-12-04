import json
import pytest
from aethermolecule.store import Project
from aethermolecule.experiments import Runner,normalize,csv_cell
from aethermolecule.domain import DomainError,digest
from aethermolecule.services import chemistry

def manifest():
    return {"schema_version":1,"name":"study","collection":"default","operations":[{"kind":"descriptors","profile":"basic_v1"}],"seed":1729,
            "resources":{"workers":1,"timeout_seconds_per_item":30},"outputs":["json","csv","sdf","markdown"]}

def test_snapshot_resume_exports(tmp_path):
    p=Project(tmp_path/"lab",create=True)
    a=p.import_bytes(b"CCO ethanol\nO water\ninvalid bad\n","smiles")
    r=Runner(p);run=r.create(manifest())["id"]
    first=a["records"][0]
    p.edit(first["id"],first["revision"],"CC")
    assert r.cancel(run)["state"]=="CANCELLED"
    status=r.execute(run,resume=True)
    assert status["state"]=="FAILED"
    assert status["counts"]=={"PENDING":0,"SUCCEEDED":2,"FAILED":1}
    rep=r.report(run)
    selected=next(x for x in rep["records"] if x["record_id"]==first["id"])
    assert selected["revision"]==first["revision"]
    assert selected["result"]["data"]["descriptors"][0]["value"]=="C2H6O"
    for fmt in ("json","csv","sdf","markdown"):
        ref,data=r.export(run,fmt)
        assert ref["sha"]==digest(data)
        assert p.blob_path(ref["sha"]).read_bytes()==data
        if fmt=="json":assert json.loads(data)["result_digest"]==rep["result_digest"]
        if fmt=="sdf":assert data.count(b"$$$$")==2
    assert p.verify()["ok"]
    p.backup(tmp_path/"backup")
    assert Project(tmp_path/"backup").verify()["ok"]

def test_manifest_and_csv():
    bad=manifest();bad["operations"]=[{"kind":"exec","code":"1+1"}]
    with pytest.raises(DomainError):normalize(bad)
    assert csv_cell("=1+1")=="'=1+1"
    assert csv_cell("=1+1",False)=="=1+1"
    assert csv_cell(-1)==-1

def test_actual_worker_cancel():
    with pytest.raises(DomainError,match="cancelled"):
        chemistry("identity",cancel=lambda:True,text="CCO")
