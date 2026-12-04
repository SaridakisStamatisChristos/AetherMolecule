import io
import xml.etree.ElementTree as ET
import pytest
from PIL import Image
from aethermolecule.store import Project
from aethermolecule.domain import DomainError,digest
from aethermolecule.render import scene_from_set,publish,render_svg,render_png
from aethermolecule.themes import THEMES
from aethermolecule.services import chemistry

def test_edit_and_scene_exports(tmp_path):
    p=Project(tmp_path/"lab",create=True)
    r=p.import_bytes(b"CCO ethanol","smiles")["records"][0]
    old=r["revision"];id=r["id"]
    op=[{"kind":"set_atom","index":2,"element":"N","charge":0}]
    preview=p.preview_edit(id,old,op)
    assert preview["graph"]["smiles"]=="CCN"
    assert p.inspect(id)["revision"]==old
    result=p.edit_operations(id,old,op)
    assert p.cached(id,"descriptors")[0]["value"]=="C2H7N"
    with pytest.raises(DomainError):p.edit_operations(id,old,op)
    p.checkout_revision(id,result["revision"],old)
    assert p.cached(id,"descriptors")[0]["value"]=="C2H6O"
    data=p.conformer_set(id,old,count=1)
    scene=scene_from_set(data)
    assert scene["revision"]==old
    assert len(scene["elements"])==9
    assert p.conformer_set(id,old,count=1)["set_id"]==data["set_id"]
    with pytest.raises(DomainError):p.get_conformer_set(data["set_id"],result["revision"])
    for theme in THEMES:
        svg=render_svg(scene,320,240,theme=theme)
        assert ET.fromstring(svg).attrib["viewBox"]=="0 0 320 240"
        png=render_png(scene,width=320,height=240,theme=theme)
        im=Image.open(io.BytesIO(png));assert im.size==(320,240) and len(im.getcolors(100000))>10
        for fmt in ("svg","png"):
            a=publish(p,id,old,fmt,theme,width=320,height=240)
            ref,content=p.artifact(a["id"])
            assert digest(content)==ref["sha"]
            if fmt=="svg":ET.fromstring(content)
            else:assert Image.open(io.BytesIO(content)).size==(320,240)
    a=publish(p,id,old,"png","laboratory",data["set_id"],width=320,height=240)
    assert Image.open(io.BytesIO(p.artifact(a["id"])[1])).size==(320,240)
    assert p.verify()["ok"]

def test_invalid_valence_and_filters(tmp_path):
    p=Project(tmp_path/"lab",create=True)
    ids=p.import_bytes(b"CCO one\nOCC two\nO water","smiles")["records"]
    a=ids[0]
    p.tag(a["id"],"Greek α")
    assert p.page(tag="Greek α")["total"]==1
    assert p.page(duplicates=True)["total"]==2
    assert p.page(q="water")["total"]==1
    assert p.page(limit=1)["total"]==3
    with pytest.raises(DomainError):
        p.edit_operations(a["id"],a["revision"],[{"kind":"set_atom","index":1,"element":"F","charge":0}])
    assert p.inspect(a["id"])["revision"]==a["revision"]
