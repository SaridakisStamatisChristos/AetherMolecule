import io
import json
import zipfile
import numpy as np
import pytest
from PIL import Image
from aethermolecule.geometry import alignment
from aethermolecule.render import compare_conformers,scene_from_set,frame_bundle,publish
from aethermolecule.store import Project
from aethermolecule.domain import digest,DomainError

def test_independent_proper_alignment():
    x=np.array([[0,0,0],[1,0,0],[0,2,0],[0,0,3]],float)
    rot=np.array([[0,-1,0],[1,0,0],[0,0,1]])
    y=x@rot+np.array([4,3,-2])
    fit=alignment(x,y)
    assert np.allclose(fit["aligned"],y,atol=1e-10)
    assert abs(fit["determinant"]-1)<1e-10
    assert alignment(x,y[[2,0,3,1]],[1,3,0,2])["rmsd"]<1e-10
    assert alignment(x,y*np.array([-1,1,1]))["rmsd"]>.1
    with pytest.raises(DomainError):alignment(x,y,[0,0,2,3])

def test_alignment_and_frame_archive(tmp_path,monkeypatch):
    p=Project(tmp_path/"lab",create=True)
    r=p.import_bytes(b"CCO ethanol","smiles")["records"][0]
    a=p.conformer_set(r["id"],r["revision"],count=1)
    b=p.conformer_set(r["id"],r["revision"],seed=1728,count=1)
    fit=compare_conformers(p,r["revision"],a["set_id"],0,b["set_id"],0,"all")
    assert len(fit["indices"])==9 and fit["determinant"]==pytest.approx(1)
    assert fit["rmsd"]==pytest.approx(np.sqrt(np.mean(np.sum((np.array(fit["aligned_a"])-fit["reference_b"])**2,axis=1))))
    assert p.get_conformer_set(a["set_id"],r["revision"])==a
    scene=scene_from_set(a)
    monkeypatch.setattr("aethermolecule.render.shutil.which",lambda _:None)
    raw,manifest=frame_bundle(scene,width=320,height=240,fps=4,seconds=1)
    assert raw==frame_bundle(scene,width=320,height=240,fps=4,seconds=1)[0]
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert json.loads(z.read("manifest.json"))==manifest
        for f in manifest["frames"]:
            data=z.read(f["path"])
            assert digest(data)==f["sha256"]
            image=Image.open(io.BytesIO(data))
            assert image.size==(320,240) and len(image.getcolors(100000))>10
        assert manifest["frames"][3]["time_numerator"]==3
    with pytest.raises(DomainError,match="cancelled"):frame_bundle(scene,cancel=lambda:True)
    result=publish(p,r["id"],r["revision"],"frames",set_id=a["set_id"],width=320,height=240)
    assert p.artifact(result["id"])[1].startswith(b"PK")
    assert p.verify()["ok"]
