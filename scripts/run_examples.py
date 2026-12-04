import json
from pathlib import Path
import sys
from aethermolecule.store import Project
from aethermolecule.experiments import Runner
from aethermolecule.render import publish,scene_from_set,frame_bundle
from aethermolecule.figures import composition,plot
from aethermolecule.interchange import verify_pack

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
        expected=json.loads((source/"expected.json").read_text())
        assert a["valid"]==expected["records"]
        assert state["counts"]==expected["counts"]
        for record,formula in zip(a["records"],expected["formulas"]):
            descriptors=p.cached(record["id"],"descriptors")
            assert next(x["value"] for x in descriptors if x["name"]=="formula")==formula
        _,pack=r.export(rid,"pack");assert verify_pack(pack)["ok"];(dest/"evidence.zip").write_bytes(pack)
        for fmt in spec["outputs"]:
            ref,data=r.export(rid,fmt);(dest/("report."+fmt)).write_bytes(data)
        first=a["records"][0]
        if name=="analysis":
            analysis=p.analyze()
            assert len(analysis["matrix"])==a["valid"]
            assert all(analysis["matrix"][i][i]==1 for i in range(a["valid"]))
            pos={x["record"]:i for i,x in enumerate(analysis["records"])}
            assert analysis["matrix"][pos[a["records"][1]["id"]]][pos[a["records"][2]["id"]]]==1
            assert sorted(len(x["members"]) for x in p.analyze(cutoff="0")["clustering"]["groups"])==[1,1,1,2]
            (dest/"analysis.json").write_text(json.dumps(analysis,indent=2))
            ref=plot(p,"default","histogram","heavy_atoms",fmt="png");(dest/"histogram.png").write_bytes(p.artifact(ref["id"])[1])
        if name=="conformers":
            c=p.conformer_set(first["id"],first["revision"],count=2)
            for fmt in ("png","svg"):
                ref=publish(p,first["id"],first["revision"],fmt,set_id=c["set_id"])
                _,data=p.artifact(ref["id"]);(dest/("conformer."+fmt)).write_bytes(data)
            other=a["records"][1];d=p.conformer_set(other["id"],other["revision"],count=1)
            ref=composition(p,[{"record":first["id"],"revision":first["revision"],"set_id":c["set_id"]},{"record":other["id"],"revision":other["revision"],"set_id":d["set_id"]}],"svg")
            (dest/"comparison.svg").write_bytes(p.artifact(ref["id"])[1])
            lesson=json.loads((source/"lesson.json").read_text())
            raw,meta=frame_bundle(scene_from_set(c),**lesson)
            assert len(meta["frames"])==lesson["fps"]*lesson["seconds"]
            (dest/"lesson-frames.zip").write_bytes(raw)
        assert p.verify()["ok"]
        (dest/"status.json").write_text(json.dumps(state,indent=2))

if __name__=="__main__":main()
