import pytest
from aethermolecule.store import Project
from aethermolecule.domain import DomainError,digest
def test_preview_is_read_only_and_exact(tmp_path):
    p=Project(tmp_path/"project",create=True)
    raw="smiles,name\nCCO,αιθανόλη\ninvalid,bad\nO,water\n".encode()
    report=p.preview_import(raw,"csv",limit=2)
    assert report["total"]==3 and report["sampled"]==2 and not report["complete"]
    assert report["sample_valid"]==1 and report["sample_invalid"]==1
    assert report["sha256"]==digest(raw)
    assert p.list()==[] and not p.blob_path(digest(raw)).exists()
    assert report["items"][0]["label"]=="αιθανόλη"
    with pytest.raises(DomainError):p.preview_import(b'smiles,name\n"unclosed',"csv")
    assert p.import_bytes(raw,"csv")["valid"]==2
