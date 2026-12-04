import json
from pathlib import Path
import pytest
from aethermolecule.store import Project
from aethermolecule.domain import DomainError
from aethermolecule.services import chemistry

def test_persistence_revision_backup(tmp_path):
    p=Project(tmp_path/"Greek α space",create=True)
    raw=b"smiles,name\nCCO,ethanol\nOCC,other\nnot-a-smiles,bad\n"
    result=p.import_bytes(raw,"csv")
    assert (result["valid"],result["invalid"])==(2,1)
    a,b,bad=[r["id"] for r in result["records"]]
    ar=p.inspect(a);br=p.inspect(b)
    assert ar["id"]!=br["id"] and ar["graph"]["graph_key"]==br["graph"]["graph_key"]
    assert p.inspect(bad)["graph"] is None
    with pytest.raises(DomainError):p.cached(bad,"descriptors")
    old=ar["revision"]
    assert p.cached(a,"descriptors")[0]["value"]=="C2H6O"
    new=p.edit(a,old,"CC")
    assert new["revision"]!=old and new["source_sha"]==ar["source_sha"]
    assert p.cached(a,"descriptors")[0]["value"]=="C2H6"
    with pytest.raises(DomainError):p.edit(a,old,"O")
    p.checkout_revision(a,new["revision"],old)
    assert p.cached(a,"descriptors")[0]["value"]=="C2H6O"
    assert p.blob_path(result["sha256"]).read_bytes()==raw
    assert Project(p.root).inspect(a)["revision"]==old
    assert p.backup(tmp_path/"copy")["ok"]
    assert Project(tmp_path/"copy").inspect(a)==p.inspect(a)
    p.blob_path(result["sha256"]).write_bytes(b"bad")
    with pytest.raises(DomainError):p.verify()

def test_worker_timeout():
    with pytest.raises(DomainError,match="timeout"):
        chemistry("identity",timeout=0.00001,text="CCO")

def test_bad_import_no_records(tmp_path):
    p=Project(tmp_path/"p",create=True)
    with pytest.raises(DomainError):p.import_bytes(b"foo,bar\n1,2","csv")
    assert p.list()==[]

def test_backup_restore_and_failed_publication(tmp_path):
    p=Project(tmp_path/"source",create=True)
    r=p.import_bytes(b"CCO ethanol","smiles")
    backup=tmp_path/"backup"
    assert p.backup(backup)["ok"]
    assert Project.restore(backup,tmp_path/"restored")["ok"]
    assert Project(tmp_path/"restored").list()==p.list()
    (backup/"backup-manifest.json").write_text('{"schema_version":1,"blobs":[]}')
    with pytest.raises(DomainError):Project.restore(backup,tmp_path/"bad-restore")
    assert not (tmp_path/"bad-restore").exists()
    p.blob_path(r["sha256"]).write_bytes(b"corruption")
    with pytest.raises(DomainError):p.backup(tmp_path/"bad-backup")
    assert not (tmp_path/"bad-backup").exists()
    assert not list(tmp_path.glob(".amol-backup-*"))
