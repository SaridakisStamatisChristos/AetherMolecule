from fractions import Fraction
import pytest
from aethermolecule.store import Project
from aethermolecule.domain import DomainError
from aethermolecule.services import chemistry,batch_chemistry

def test_utf8_source_spans_and_parent(tmp_path):
    p=Project(tmp_path/"lab",create=True)
    raw="smiles,name\r\n[Na+].[Cl-],άλας\r\nCCO,ethanol\r\n".encode()
    records=p.import_bytes(raw,"csv")["records"];row=p.inspect(records[0]["id"])
    s=row["source"];assert raw[s["byte_start"]:s["byte_end"]].decode()=="[Na+].[Cl-],άλας\r\n"
    preview=p.parent_view(row["id"],row["revision"],0)
    assert preview["graph"]["fragments"]==1
    assert p.inspect(row["id"])["revision"]==row["revision"]
    derived=p.parent_view(row["id"],row["revision"],0,True)
    assert derived["graph"]["policy"]=="explicit_parent_view:v1"
    assert derived["source_sha"]==row["source_sha"]
    assert derived["graph"]["normalization_history"][0]["source_revision"]==row["revision"]
    assert p.inspect(row["id"],row["revision"])["graph"]["fragments"]==2

def test_batch_and_analysis(tmp_path):
    p=Project(tmp_path/"lab",create=True)
    result=p.import_bytes(b"CCO a\nOCC b\nO c\ninvalid bad\n","smiles")
    assert result["valid"]==3
    a=p.analyze(cutoff="0")
    assert a["invalid_records"]==1 and len(a["matrix"])==3
    assert a["diversity"]["pairs"]==3
    assert sorted(len(x["members"]) for x in a["clustering"]["groups"])==[1,2]
    h=a["descriptors"]["heavy_atoms"]
    assert h["count"]==3 and h["missing"]==0 and h["mean"]==pytest.approx(7/3)
    assert sum(h["histogram"]["counts"])==3
    assert p.similarity(result["records"][0]["id"],top=2,threshold="1")[0]["similarity"]==1
    assert p.analyze()==p.analyze()
    with pytest.raises(DomainError):p.analyze(max_rows=2)
    assert chemistry("resource_status")["mode"] in {"hard_address_space","hard_windows_job","parent_working_set_monitor"}

def test_batch_errors():
    result=batch_chemistry("identity",[{"text":"O"},{"text":""},{"text":"CCO"}])
    assert [r["ok"] for r in result]==[True,False,True]
