import io
import json
import xml.etree.ElementTree as ET
from PIL import Image
import pytest
from aethermolecule.store import Project
from aethermolecule.figures import composition,plot
from aethermolecule.domain import digest,DomainError

def test_real_figure_and_plots(tmp_path):
    p=Project(tmp_path/"lab",create=True)
    records=p.import_bytes(b"O water\nCCO ethanol\nCC ethane\nCC(=O)O acetic\n","smiles")["records"]
    panels=[{"record":r["id"],"revision":r["revision"]} for r in records[:2]]
    panels[1]["query"]="[#8]"
    for fmt in ("svg","png"):
        ref=composition(p,panels,fmt,width=1000,height=540)
        data=p.artifact(ref["id"])[1]
        assert digest(data)==ref["sha"]
        if fmt=="svg":
            root=ET.fromstring(data);assert root.get("viewBox")=="0 0 1000 540"
            meta=json.loads(root.find("{http://www.w3.org/2000/svg}metadata").text)
        else:
            im=Image.open(io.BytesIO(data));assert im.size==(1000,540)
            meta=json.loads(im.info["AetherMolecule"])
        assert meta["panels"][1]["revision"]==records[1]["revision"]
        assert meta["panels"][1]["highlights"]==[2]
        for kind in ("histogram","scatter","correlation"):
            ref=plot(p,"default",kind,"heavy_atoms",None if kind=="histogram" else "average_mass",fmt)
            data=p.artifact(ref["id"])[1]
            if fmt=="svg":meta=json.loads(ET.fromstring(data).find("{http://www.w3.org/2000/svg}metadata").text)
            else:meta=json.loads(Image.open(io.BytesIO(data)).info["AetherMolecule"])
            assert meta["sample_count"]==4 and meta["missing"]==0
            assert sorted(x["x"] for x in meta["observations"])==[1,2,3,4]
            if kind=="histogram":assert sum(meta["histogram"]["counts"])==4
    with pytest.raises(DomainError):composition(p,panels,width=10)
    assert p.verify()["ok"]
