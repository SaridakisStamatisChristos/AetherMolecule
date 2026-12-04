import base64
import json
import os
import sqlite3
import subprocess
import sys
import threading
import urllib.request
import urllib.error
from pathlib import Path
import pytest
from aethermolecule import chem
from aethermolecule.domain import DomainError,digest
from aethermolecule.store import Project,SCHEMA
from aethermolecule.api import LabServer

# Independent direct RDKit 2025.09.4 fixture generation, not via production wrapper.
# MolWt, NumHDonors, NumHAcceptors, CalcTPSA, Crippen.MolLogP,
# CalcNumRotatableBonds.Strict, CalcNumRings, CalcFractionCSP3.
@pytest.mark.parametrize("s,expected",[
    ("O",[18.015,0,0,31.5,-.8247,0,0,0]),
    ("CCO",[46.069,1,1,20.23,-.0014,0,0,1]),
    ("c1ccccc1",[78.114,0,0,0,1.6866,0,1,0]),
    ("CC(=O)O",[60.052,1,1,37.3,.0909,0,0,.5]),
    ("CCCC",[58.124,0,0,0,1.8064,1,0,1]),
    ("CC(C)O",[60.096,1,1,20.23,.3871,0,0,1]),
    ("[13CH4]",[17.03535484,0,0,0,.6361,0,0,1]),
    ("[Na+].[Cl-]",[58.443,0,0,0,-5.992,0,0,0])
])
def test_pinned_descriptor_catalogue(s,expected):
    names=["average_mass","hbd","hba","tpsa","estimated_logp","rotatable_bonds","rings","fraction_csp3"]
    d={x["name"]:x for x in chem.descriptor_values(s,"fixture")}
    assert [d[n]["value"] for n in names]==pytest.approx(expected,abs=1e-7)
    assert all(d[n]["status"]=="ok" for n in names)

@pytest.mark.parametrize("s",[" ","C(C)(C)(C)(C)C","C1CC","[Xx]","C"*257,"C"*2049])
def test_rejected_graphs(s):
    with pytest.raises(DomainError):chem.identity(s)

def test_migration_foreign_keys_and_mutated_graph(tmp_path):
    root=tmp_path/"old project";root.mkdir();(root/"blobs").mkdir()
    with sqlite3.connect(root/"project.sqlite") as db:db.executescript(SCHEMA)
    p=Project(root)
    a,b=p.import_bytes(b"CCO first\nO second\n","smiles")["records"]
    with pytest.raises(sqlite3.IntegrityError):
        with p.transaction() as c:c.execute("INSERT INTO collection_memberships VALUES('default','not-a-record')")
    with p.transaction() as c:c.execute("UPDATE records SET current_revision=? WHERE id=?",(b["revision"],a["id"]))
    with pytest.raises(DomainError,match="ownership"):p.verify()
    graph=p.inspect(a["id"],a["revision"])["graph"];graph["smiles"]="CC"
    with p.transaction() as c:
        c.execute("UPDATE records SET current_revision=? WHERE id=?",(a["revision"],a["id"]))
        c.execute("UPDATE revisions SET graph_json=? WHERE id=?",(json.dumps(graph),a["revision"]))
    with pytest.raises(DomainError,match="Representation key"):p.verify()

def test_blob_failure_before_publication_and_traversal(tmp_path,monkeypatch):
    p=Project(tmp_path/"lab",create=True)
    raw=b"CCO ethanol"
    def fail(*args):raise OSError("injected replace failure")
    with monkeypatch.context() as m:
        m.setattr("aethermolecule.store.os.replace",fail)
        with pytest.raises(OSError):p.import_bytes(raw,"smiles")
    assert p.list()==[] and not p.blob_path(digest(raw)).exists()
    assert not list(p.blobs.glob(".tmp-*"))
    with pytest.raises(DomainError):p.blob_path("../escape")
    other=tmp_path/"outside";other.mkdir()
    link=p.blobs/("a"*64)
    if os.name=="nt":
        subprocess.run(["cmd","/c","mklink","/J",str(link),str(other)],check=True,capture_output=True)
    else:link.symlink_to(other,target_is_directory=True)
    try:
        with pytest.raises(DomainError,match="Symlinks"):p.blob_path("a"*64)
    finally:
        if os.name=="nt":link.rmdir()
        else:link.unlink()
    assert not list(other.iterdir()) and p.verify()["ok"]

def test_real_api_cli_sdk_contract(tmp_path):
    p=Project(tmp_path/"lab α space",create=True)
    a,b=p.import_bytes(b"CCO ethanol\nO water\n","smiles")["records"]
    p.tag(a["id"],"teaching")
    server=LabServer(p,0)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    base=server.origin+"/api/v1/"
    def get(path):return json.load(urllib.request.urlopen(base+path,timeout=30))
    def post(path,data,csrf=True):
        headers={"Origin":server.origin,"Content-Type":"application/json"}
        if csrf:headers["X-AMOL-CSRF"]=get("session")["csrf"]
        return json.load(urllib.request.urlopen(urllib.request.Request(base+path,data=json.dumps(data).encode(),headers=headers),timeout=30))
    def cli(*args):
        r=subprocess.run([sys.executable,"-m","aethermolecule.cli",args[0],str(p.root),*args[1:]],capture_output=True,check=True)
        return json.loads(r.stdout)
    try:
        expected=p.page(limit=50,tag="teaching")
        assert get("records?tag=teaching")==cli("page","--tag","teaching")==expected
        record=get("records/"+a["id"]);record.pop("history")
        assert record==cli("inspect",a["id"])==p.inspect(a["id"])
        for kind in ("descriptors","fingerprint"):
            assert get("records/"+a["id"]+"/"+kind)==cli(kind,a["id"])==p.cached(a["id"],kind)
        with pytest.raises(urllib.error.HTTPError) as e:post("collections",{"name":"blocked"},csrf=False)
        assert e.value.code==403
        with pytest.raises(urllib.error.HTTPError) as e:get("records?project=../../outside")
        assert e.value.code==400
        assert len(p.collections())==1
        assert len(p.list())==2
        before=p.inspect(a["id"])
        with pytest.raises(urllib.error.HTTPError):post("records/"+a["id"]+"/edit",{"revision":a["revision"],"operations":[{"kind":"add_bond","a":0,"b":0,"bond":"single"}]})
        assert p.inspect(a["id"])==before
    finally:
        server.shutdown();server.server_close();thread.join(timeout=10)

def test_paged_duplicate_counts_independent_of_filters(tmp_path):
    p=Project(tmp_path/"lab",create=True)
    records=p.import_bytes(b"CCO alpha\nOCC beta\nO gamma\ninvalid bad\n","smiles")["records"]
    p.tag(records[0]["id"],"marked")
    p.tag(records[2]["id"],"marked")
    all_rows=p.page(limit=50,sort="name")["items"]
    assert {r["name"]:r["duplicates"] for r in all_rows}=={"alpha":2,"beta":2,"gamma":1,"bad":0}
    assert [r["name"] for r in p.page(duplicates=True,sort="name")["items"]]==["alpha","beta"]
    filtered=p.page(tag="marked",duplicates=True)
    assert filtered["total"]==1 and filtered["items"][0]["name"]=="alpha" and filtered["items"][0]["duplicates"]==2
    assert [r["name"] for r in p.page(duplicates=True,sort="name",limit=1,offset=1)["items"]]==["beta"]
    p.edit(records[1]["id"],records[1]["revision"],"CC")
    assert p.page(duplicates=True)["total"]==0
