from __future__ import annotations
import argparse
import importlib.metadata as md
import json
import platform
import shutil
import sys
from .domain import DomainError,canonical_json
from .store import Project
from .services import chemistry
from .experiments import Runner
from .render import publish,compare_conformers

def main(argv=None):
    p=argparse.ArgumentParser(prog="aethermolecule")
    p.add_argument("--json",action="store_true",help="All results are JSON; accepted for explicit machine mode")
    sub=p.add_subparsers(dest="command",required=True)
    sub.add_parser("doctor")
    verify_pack_parser=sub.add_parser("verify-pack");verify_pack_parser.add_argument("archive")
    for name in ("init","list","verify","import","inspect","descriptors","fingerprint","similar","search","conformers","backup","analyze","parent-view"):
        q=sub.add_parser(name);q.add_argument("project")
        if name=="import":
            q.add_argument("file");q.add_argument("--format",default="auto");q.add_argument("--column",default="smiles")
        if name in ("inspect","descriptors","fingerprint","similar","conformers"):
            q.add_argument("record")
        if name=="list":
            q.add_argument("--limit",type=int,default=100);q.add_argument("--offset",type=int,default=0)
        if name=="similar":
            q.add_argument("--top",type=int,default=20);q.add_argument("--threshold",default="0");q.add_argument("--offset",type=int,default=0);q.add_argument("--collection",default="default")
        if name=="search":
            q.add_argument("--smarts",required=True);q.add_argument("--limit",type=int,default=100);q.add_argument("--offset",type=int,default=0);q.add_argument("--collection",default="default");q.add_argument("--ignore-chirality",action="store_true");q.add_argument("--max-matches",type=int,default=100)
        if name=="conformers":
            q.add_argument("--seed",type=int,default=1729);q.add_argument("--count",type=int,default=4);q.add_argument("--force-field",default="none")
        if name=="backup":q.add_argument("destination")
        if name=="analyze":
            q.add_argument("--collection",default="default");q.add_argument("--cutoff",default="1/2")
        if name=="parent-view":
            q.add_argument("record");q.add_argument("--fragment",type=int,required=True);q.add_argument("--commit",action="store_true")
    page=sub.add_parser("page");page.add_argument("project");page.add_argument("--collection",default="default")
    page.add_argument("--limit",type=int,default=50);page.add_argument("--offset",type=int,default=0);page.add_argument("--q",default="")
    page.add_argument("--tag",default="");page.add_argument("--duplicates",action="store_true");page.add_argument("--sort",default="id")
    preview=sub.add_parser("preview-import");preview.add_argument("project");preview.add_argument("file");preview.add_argument("--format",required=True);preview.add_argument("--column",default="smiles")
    server=sub.add_parser("serve")
    server.add_argument("project");server.add_argument("--port",type=int,default=8765)
    server.add_argument("--add-project",action="append",default=[],metavar="ALIAS=PATH",help="Allow another existing local project in the browser")
    render=sub.add_parser("render")
    render.add_argument("project");render.add_argument("record");render.add_argument("--format",choices=["svg","png","mp4","frames"],default="svg")
    render.add_argument("--theme",default="laboratory");render.add_argument("--set-id");render.add_argument("--index",type=int,default=0)
    render.add_argument("--output");render.add_argument("--width",type=int,default=960);render.add_argument("--height",type=int,default=540)
    render.add_argument("--fps",type=int,default=12);render.add_argument("--seconds",type=int,default=2);render.add_argument("--timeline",choices=["rotation","label_reveal","comparison"],default="rotation")
    render.add_argument("--compare-revision");render.add_argument("--compare-set");render.add_argument("--compare-index",type=int,default=0)
    for name in ("run","resume","cancel","status","export","replay"):
        q=sub.add_parser(name);q.add_argument("project")
        q.add_argument("manifest" if name=="run" else "run")
        if name=="resume":q.add_argument("--recover",action="store_true")
        if name=="export":
            q.add_argument("--format",required=True);q.add_argument("--output")
    figure=sub.add_parser("figure");figure.add_argument("project");figure.add_argument("config");figure.add_argument("--output",required=True)
    plot=sub.add_parser("plot");plot.add_argument("project");plot.add_argument("--collection",default="default")
    plot.add_argument("--kind",choices=["histogram","scatter","correlation"],required=True);plot.add_argument("--x",required=True);plot.add_argument("--y")
    plot.add_argument("--format",choices=["svg","png"],default="svg");plot.add_argument("--theme",default="laboratory");plot.add_argument("--output",required=True)
    align=sub.add_parser("align")
    align.add_argument("project");align.add_argument("revision");align.add_argument("a_set");align.add_argument("b_set")
    align.add_argument("--a-index",type=int,default=0);align.add_argument("--b-index",type=int,default=0);align.add_argument("--subset",choices=["heavy","all"],default="heavy")
    restore=sub.add_parser("restore")
    restore.add_argument("project");restore.add_argument("destination")
    try:
        a=p.parse_args(argv)
        c=a.command; code=0
        if c=="doctor":
            result={"python":sys.version,"platform":platform.platform(),"dependencies":{n:md.version(n) for n in ("rdkit","numpy","Pillow")},
                    "ffmpeg_available":shutil.which("ffmpeg") is not None,"smoke":chemistry("identity",text="CCO")["smiles"],
                    "worker_memory":chemistry("resource_status")}
        elif c=="verify-pack":
            from .interchange import verify_pack,CAP
            with open(a.archive,"rb") as f:raw=f.read(CAP+1)
            result=verify_pack(raw)
        else:
            db=Project(a.project,create=c=="init")
            if c=="serve":
                from .api import serve
                additional={}
                for item in a.add_project:
                    alias,sep,path=item.partition("=")
                    if not sep or not path or alias in additional:raise DomainError("project","Use unique ALIAS=PATH")
                    additional[alias]=Project(path)
                serve(db,a.port,additional);return 0
            if c=="init": result={"initialized":True}
            elif c=="verify": result=db.verify()
            elif c=="list":result=db.list(limit=a.limit,offset=a.offset)
            elif c=="page":result=db.page(a.collection,a.limit,a.offset,a.q,a.tag,a.duplicates,a.sort)
            elif c=="preview-import":
                from .domain import MAX_INPUT
                with open(a.file,"rb") as f:raw=f.read(MAX_INPUT+1)
                result=db.preview_import(raw,a.format,a.column)
            elif c=="import":
                result=db.import_file(a.file,a.format,a.column);code=4 if result["invalid"] else 0
            elif c=="inspect":result=db.inspect(a.record)
            elif c in ("descriptors","fingerprint"):result=db.cached(a.record,c)
            elif c=="similar":result=db.similarity(a.record,a.top,a.threshold,a.collection,a.offset)
            elif c=="backup":result=db.backup(a.destination)
            elif c=="restore":result=Project.restore(a.project,a.destination)
            elif c in {"figure","plot"}:
                from .figures import composition,plot
                if c=="figure":
                    with open(a.config,"rb") as f:raw=f.read(1024*1024+1)
                    if len(raw)>1024*1024:raise DomainError("limit","Figure config too large")
                    spec=json.loads(raw)
                    if not isinstance(spec,dict) or not {"panels"}<=set(spec)<={"panels","fmt","theme","width","height"}:
                        raise DomainError("figure","Invalid figure config")
                    result=composition(db,**spec)
                else:result=plot(db,a.collection,a.kind,a.x,a.y,a.format,a.theme)
                _,data=db.artifact(result["id"])
                with open(a.output,"xb") as f:f.write(data)
            elif c=="align":result=compare_conformers(db,a.revision,a.a_set,a.a_index,a.b_set,a.b_index,a.subset)
            elif c=="analyze":result=db.analyze(a.collection,a.cutoff)
            elif c=="parent-view":
                row=db.inspect(a.record);result=db.parent_view(a.record,row["revision"],a.fragment,a.commit)
            elif c=="conformers":
                r=db.inspect(a.record)
                if not r["graph"]:raise DomainError("invalid_graph","No graph")
                result=db.conformer_set(a.record,r["revision"],a.seed,a.count,a.force_field)
            elif c=="render":
                r=db.inspect(a.record)
                comparison={"revision":a.compare_revision,"set_id":a.compare_set,"index":a.compare_index} if a.compare_set else None
                result=publish(db,a.record,r["revision"],a.format,a.theme,a.set_id,a.index,a.width,a.height,fps=a.fps,seconds=a.seconds,timeline=a.timeline,comparison=comparison)
                if a.output:
                    _,data=db.artifact(result["id"])
                    with open(a.output,"xb") as f:f.write(data)
            elif c in ("run","resume","cancel","status","export","replay"):
                runner=Runner(db)
                if c=="run":
                    from pathlib import Path
                    with Path(a.manifest).open("rb") as f:raw=f.read(1024*1024+1)
                    if len(raw)>1024*1024:raise DomainError("limit","Manifest exceeds one MiB")
                    result=runner.execute(runner.create(json.loads(raw))["id"])
                elif c=="replay":result=runner.replay(a.run)
                elif c=="resume":result=runner.execute(a.run,resume=True,recover=a.recover)
                elif c=="cancel":result=runner.cancel(a.run)
                elif c=="status":result=runner.status(a.run)
                else:
                    result,data=runner.export(a.run,a.format)
                    if a.output:
                        with open(a.output,"xb") as f:f.write(data)
                if result.get("state") in {"FAILED","CANCELLED"}:code=4
            elif c=="search":
                result=db.substructure_page(a.smarts,a.collection,a.limit,a.offset,not a.ignore_chirality,a.max_matches)
                if any("error" in x for x in result["items"]):code=4
        print(canonical_json(result));return code
    except (DomainError,ValueError,OSError) as exc:
        print(canonical_json({"code":getattr(exc,"code","error"),"message":str(exc)}),file=sys.stderr)
        return 5 if getattr(exc,"code","") in {"incompatible_environment","incompatible_fingerprint","resource_unsupported"} else (2 if isinstance(exc,ValueError) else 3)

if __name__=="__main__":
    raise SystemExit(main())
