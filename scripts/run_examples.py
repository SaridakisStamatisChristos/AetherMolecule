import json
from pathlib import Path
import sys
from aethermolecule.store import Project
from aethermolecule.experiments import Runner
from aethermolecule.render import publish

def main():
    out=Path(sys.argv[1] if len(sys.argv)>1 else "evidence/examples");out.mkdir(parents=True,exist_ok=True)
    for name in ("intro","analysis","conformers"):
        source=Path("examples")/name
        dest=out/name;dest.mkdir()
        p=Project(dest/"lab",create=True)
        a=p.import_file(source/("teaching.csv" if name=="intro" else "collection.csv"))
        assert a["invalid"]==0 and a["valid"]>0
        r=Runner(p);spec=json.loads((source/"study.json").read_text())
        rid=r.create(spec)["id"];state=r.execute(rid)
        # The intro deliberately includes a disconnected representation. Preserve its status, never hide it.
        assert state["counts"]["PENDING"]==0 and state["counts"]["SUCCEEDED"]>0
        if name!="intro":assert state["state"]=="SUCCEEDED"
        for fmt in spec["outputs"]:
            ref,data=r.export(rid,fmt);(dest/("report."+fmt)).write_bytes(data)
        first=a["records"][0]
        if name=="analysis":
            analysis=p.analyze()
            assert len(analysis["matrix"])==a["valid"]
            assert all(analysis["matrix"][i][i]==1 for i in range(a["valid"]))
            (dest/"analysis.json").write_text(json.dumps(analysis,indent=2))
        if name=="conformers":
            c=p.conformer_set(first["id"],first["revision"],count=2)
            for fmt in ("png","svg"):
                ref=publish(p,first["id"],first["revision"],fmt,set_id=c["set_id"])
                _,data=p.artifact(ref["id"]);(dest/("conformer."+fmt)).write_bytes(data)
        assert p.verify()["ok"]
        (dest/"status.json").write_text(json.dumps(state,indent=2))

if __name__=="__main__":main()
