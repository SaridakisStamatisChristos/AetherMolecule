import io
import json
import zipfile
from rdkit import Chem
import pytest
from aethermolecule.domain import DomainError
from aethermolecule.store import Project
from aethermolecule.experiments import Runner
from aethermolecule.interchange import verify_pack

def test_exact_snapshot_replay_and_pack(tmp_path):
    p=Project(tmp_path/"lab",create=True)
    records=p.import_bytes(b"CCO ethanol\n[13CH4] isotope\n","smiles")["records"]
    r=Runner(p)
    spec={"schema_version":1,"name":"pack","collection":"default","operations":[{"kind":"descriptors","profile":"basic_v1"},{"kind":"conformers","count":1,"force_field":"none","max_iterations":200}],"seed":1729,"resources":{"workers":1,"timeout_seconds_per_item":30},"outputs":["json","csv","sdf","markdown"]}
    run=r.create(spec)["id"];assert r.execute(run)["state"]=="SUCCEEDED"
    first=r.report(run)
    p.edit(records[0]["id"],records[0]["revision"],"CC")
    p.import_bytes(b"O water","smiles")
    replay=r.replay(run)
    assert replay["state"]=="SUCCEEDED"
    assert r.report(replay["id"])["result_digest"]==first["result_digest"]
    ref,raw=r.export(run,"pack")
    assert verify_pack(raw)["result_digest"]==first["result_digest"]
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert json.loads(z.read("report.json"))["result_digest"]==first["result_digest"]
        mols=list(Chem.ForwardSDMolSupplier(io.BytesIO(z.read("report.sdf")),removeHs=False))
        assert len(mols)==2 and all(m is not None for m in mols)
        for m in mols:
            assert m.GetProp("coordinate_unit")=="angstrom"
            assert len(m.GetProp("coordinate_digest"))==64
            assert len(json.loads(m.GetProp("atom_map")))==m.GetNumAtoms()
        broken=io.BytesIO()
        with zipfile.ZipFile(broken,"w") as out:
            for n in z.namelist():out.writestr(n,b"corrupt" if n=="spec.json" else z.read(n))
    with pytest.raises(DomainError):verify_pack(broken.getvalue())
    bad=io.BytesIO()
    with zipfile.ZipFile(bad,"w") as out:out.writestr("../escape",b"data")
    with pytest.raises(DomainError):verify_pack(bad.getvalue())
    assert p.artifact(ref["id"])[1]==raw
