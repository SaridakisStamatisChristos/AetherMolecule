"""Typed, revision-snapshotted, bounded experiment execution and content-addressed exports."""
from __future__ import annotations
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import csv
import importlib.metadata as md
import io
import json
import platform
import sys
import time
from .domain import DomainError, canonical_json, digest, MAX_RECORDS
from .store import Project,new_id
from .services import chemistry

def require(condition,message):
    if not condition: raise DomainError("manifest",message)

def integer(value,lo,hi):
    return type(value)==int and lo<=value<=hi

def normalize(spec):
    require(isinstance(spec,dict),"Manifest must be an object")
    require(set(spec)=={"schema_version","name","collection","operations","seed","resources","outputs"},"Unknown or missing manifest keys")
    require(type(spec["schema_version"])==int and spec["schema_version"]==1,"Unsupported schema version")
    require(isinstance(spec["name"],str) and 0<len(spec["name"])<=200,"Invalid experiment name")
    require(isinstance(spec["collection"],str) and 0<len(spec["collection"])<=200,"Invalid collection")
    require(integer(spec["seed"],0,2**63-1),"Invalid seed")
    resources=spec["resources"]
    require(isinstance(resources,dict) and set(resources)=={"workers","timeout_seconds_per_item"},"Invalid resource fields")
    require(integer(resources["workers"],1,2),"Workers must be one or two")
    require(integer(resources["timeout_seconds_per_item"],1,120),"Invalid worker timeout")
    require(isinstance(spec["outputs"],list) and 0<len(spec["outputs"])<=4 and all(isinstance(x,str) and x in {"csv","json","sdf","markdown"} for x in spec["outputs"]),"Unsupported outputs")
    require(len(set(spec["outputs"]))==len(spec["outputs"]),"Duplicate outputs")
    ops=spec["operations"]
    require(isinstance(ops,list) and 0<len(ops)<=3,"Invalid operations")
    kinds=[]
    for op in ops:
        require(isinstance(op,dict),"Operation must be an object")
        k=op.get("kind")
        require(isinstance(k,str) and k in {"descriptors","fingerprints","conformers"} and k not in kinds,"Unsupported or duplicate operation")
        kinds.append(k)
        if k=="descriptors": require(op=={"kind":k,"profile":"basic_v1"},"Unknown descriptor profile")
        if k=="fingerprints": require(op=={"kind":k,"profile":"morgan_r2_2048_chiral"},"Unknown fingerprint profile")
        if k=="conformers":
            require(set(op)=={"kind","count","force_field","max_iterations"},"Invalid conformer fields")
            require(integer(op["count"],1,32) and integer(op["max_iterations"],1,2000),"Invalid conformer bounds")
            require(isinstance(op["force_field"],str) and op["force_field"] in {"none","MMFF94","MMFF94s","UFF"},"Invalid force field")
    return json.loads(canonical_json(spec))

def environment():
    return {"python":platform.python_version(),"rdkit":md.version("rdkit"),"numpy":md.version("numpy"),"pillow":md.version("Pillow"),"platform":platform.platform(),"pipeline":"amol-experiment-v2"}

def csv_cell(value,safe=True):
    if value is None:return ""
    if safe and isinstance(value,str) and value.lstrip().startswith(("=","+","-","@","\t","\r")):
        return "'"+value
    return value

class Runner:
    def __init__(self,project: Project):
        self.p=project

    def create(self,spec):
        spec=normalize(spec);rid=new_id()
        with self.p.transaction() as c:
            col=c.execute("SELECT id FROM collections WHERE id=? OR name=? ORDER BY id",(spec["collection"],spec["collection"])).fetchall()
            require(len(col)==1,"Collection not found or ambiguous")
            rows=c.execute("""SELECT r.id,r.current_revision,i.sha,v.graph_key
                FROM records r JOIN collection_memberships m ON m.record_id=r.id
                JOIN inputs i ON i.id=r.input_id LEFT JOIN revisions v ON v.id=r.current_revision
                WHERE m.collection_id=? ORDER BY r.id""",(col[0][0],)).fetchall()
            require(0<len(rows)<=MAX_RECORDS,"Empty or excessive snapshot")
            snapshot=[dict(record=r[0],revision=r[1],input_sha=r[2],graph_key=r[3]) for r in rows]
            frozen={"spec":spec,"snapshot":snapshot,"environment":environment(),"identity_policy":"as_imported_sanitized:v1"}
            body=canonical_json(frozen)
            c.execute("INSERT INTO experiments(id,spec,spec_hash,state) VALUES(?,?,?,'PENDING')",(rid,body,digest(body.encode())))
            c.executemany("INSERT INTO run_records(run_id,ordinal,record_id,revision,input_sha,graph_key,status) VALUES(?,?,?,?,?,?,'PENDING')",
                          [(rid,i,r["record"],r["revision"],r["input_sha"],r["graph_key"]) for i,r in enumerate(snapshot)])
        return self.status(rid)

    def status(self,rid):
        with closing(self.p.connect()) as c:
            r=c.execute("SELECT id,spec_hash,state,attempt,cancel_requested FROM experiments WHERE id=?",(rid,)).fetchone()
            if r is None:raise DomainError("run_missing","Unknown run")
            counts={s:0 for s in ("PENDING","SUCCEEDED","FAILED")}
            counts.update(dict(c.execute("SELECT status,count(*) FROM run_records WHERE run_id=? GROUP BY status",(rid,))))
        return {**dict(r),"counts":counts}

    def cancel(self,rid):
        with self.p.transaction() as c:
            r=c.execute("SELECT state FROM experiments WHERE id=?",(rid,)).fetchone()
            if r is None:raise DomainError("run_missing","Unknown run")
            if r[0]=="PENDING":
                c.execute("UPDATE experiments SET state='CANCELLED',cancel_requested=1 WHERE id=?",(rid,))
            elif r[0]=="RUNNING":
                c.execute("UPDATE experiments SET cancel_requested=1 WHERE id=?",(rid,))
        return self.status(rid)

    def stopped(self,rid,token):
        with closing(self.p.connect()) as c:
            r=c.execute("SELECT token,cancel_requested,state FROM experiments WHERE id=?",(rid,)).fetchone()
            return r is None or r[0]!=token or r[1] or r[2]!="RUNNING"

    def execute(self,rid,resume=False,recover=False):
        token=new_id()
        self.p.verify()
        with self.p.transaction() as c:
            run=c.execute("SELECT * FROM experiments WHERE id=?",(rid,)).fetchone()
            if not run:raise DomainError("run_missing","Unknown run")
            allowed={"PENDING"} if not resume else {"PENDING","CANCELLED","FAILED"}
            if resume and recover:allowed.add("RUNNING")
            if run["state"] not in allowed:raise DomainError("run_state","Run cannot start in current state")
            frozen=json.loads(run["spec"])
            require(digest(canonical_json(frozen).encode())==run["spec_hash"],"Run manifest digest mismatch")
            normalize(frozen["spec"])
            require(frozen["environment"]==environment(),"Environment changed; create a new run")
            rows=c.execute("SELECT * FROM run_records WHERE run_id=? ORDER BY ordinal",(rid,)).fetchall()
            snap=[dict(record=r["record_id"],revision=r["revision"],input_sha=r["input_sha"],graph_key=r["graph_key"]) for r in rows]
            require(snap==frozen["snapshot"],"Run input snapshot changed")
            for r in rows:
                actual=c.execute("""SELECT i.sha FROM records r JOIN inputs i ON i.id=r.input_id WHERE r.id=?""",(r["record_id"],)).fetchone()
                require(actual is not None and actual[0]==r["input_sha"],"Original input changed")
                if r["revision"]:
                    v=c.execute("SELECT graph_key FROM revisions WHERE id=? AND record_id=?",(r["revision"],r["record_id"])).fetchone()
                    require(v is not None and v[0]==r["graph_key"],"Revision snapshot changed")
            c.execute("UPDATE experiments SET state='RUNNING',token=?,attempt=attempt+1,cancel_requested=0 WHERE id=?",(token,rid))
        spec=frozen["spec"]
        stopped=lambda:self.stopped(rid,token)
        def compute(r):
            if stopped():return None
            start=time.monotonic()
            result={};status="SUCCEEDED"
            try:
                if r["revision"] is None:raise DomainError("invalid_graph","Input has no valid graph")
                rec=self.p.inspect(r["record_id"],r["revision"])
                smiles=rec["graph"]["smiles"]
                for op in spec["operations"]:
                    kind=op["kind"]
                    args={"smiles":smiles}
                    fn=kind
                    if kind=="descriptors":args["revision"]=r["revision"]
                    if kind=="fingerprints":fn="fingerprint"
                    if kind=="conformers":
                        args.update(revision=r["revision"],root_seed=spec["seed"],count=op["count"],force_field=op["force_field"],max_iterations=op["max_iterations"])
                    remaining=spec["resources"]["timeout_seconds_per_item"]-(time.monotonic()-start)
                    if remaining<=0:raise DomainError("timeout","Record budget exhausted")
                    result[kind]=chemistry(fn,timeout=remaining,cancel=stopped,**args)
                result["smiles"]=smiles
            except DomainError as exc:
                if exc.code=="cancelled" or stopped():return None
                status="FAILED";result={"error":{"code":exc.code,"message":str(exc)},"completed_operations":result}
            return status,canonical_json({"data":result,"duration_seconds":time.monotonic()-start})
        # At most N outstanding subprocess operations. Only this coordinator publishes.
        todo=iter(r for r in rows if r["status"]=="PENDING")
        workers=spec["resources"]["workers"]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            active={}
            def fill():
                while len(active)<workers and not stopped():
                    row=next(todo,None)
                    if row is None:break
                    active[pool.submit(compute,row)]=row
            fill()
            while active:
                done,_=wait(active,timeout=.2,return_when=FIRST_COMPLETED)
                for f in sorted(done,key=lambda f:active[f]["ordinal"]):
                    row=active.pop(f)
                    computed=f.result()
                    if computed is None:continue
                    status,payload=computed
                    with self.p.transaction() as c:
                        owner=c.execute("SELECT token,cancel_requested,state FROM experiments WHERE id=?",(rid,)).fetchone()
                        if owner[0]!=token or owner[1] or owner[2]!="RUNNING":continue
                        c.execute("UPDATE run_records SET status=?,result=? WHERE run_id=? AND ordinal=? AND status='PENDING'",
                                  (status,payload,rid,row["ordinal"]))
                fill()
        with self.p.transaction() as c:
            owner=c.execute("SELECT token,cancel_requested FROM experiments WHERE id=?",(rid,)).fetchone()
            if owner[0]==token:
                pending=c.execute("SELECT count(*) FROM run_records WHERE run_id=? AND status='PENDING'",(rid,)).fetchone()[0]
                failed=c.execute("SELECT count(*) FROM run_records WHERE run_id=? AND status='FAILED'",(rid,)).fetchone()[0]
                state="CANCELLED" if owner[1] or pending else ("FAILED" if failed else "SUCCEEDED")
                c.execute("UPDATE experiments SET state=?,token=NULL WHERE id=?",(state,rid))
        return self.status(rid)

    def replay(self,rid):
        """Create a new run from the exact frozen input snapshot, not the current collection."""
        new=new_id()
        with self.p.transaction() as c:
            old=c.execute("SELECT spec,spec_hash,state FROM experiments WHERE id=?",(rid,)).fetchone()
            if old is None:raise DomainError("run_missing","Unknown run")
            if old["state"] in {"RUNNING","PENDING"}:raise DomainError("run_state","Finish or cancel the source run")
            require(digest(old["spec"].encode())==old["spec_hash"],"Source manifest digest mismatch")
            frozen=json.loads(old["spec"]);normalize(frozen["spec"])
            require(frozen["environment"]==environment(),"Environment changed; exact replay unavailable")
            c.execute("INSERT INTO experiments(id,spec,spec_hash,state) VALUES(?,?,?,'PENDING')",(new,old["spec"],old["spec_hash"]))
            c.execute("""INSERT INTO run_records(run_id,ordinal,record_id,revision,input_sha,graph_key,status)
                SELECT ?,ordinal,record_id,revision,input_sha,graph_key,'PENDING'
                FROM run_records WHERE run_id=? ORDER BY ordinal""",(new,rid))
        return self.execute(new)

    def report(self,rid):
        status=self.status(rid)
        with closing(self.p.connect()) as c:
            frozen=json.loads(c.execute("SELECT spec FROM experiments WHERE id=?",(rid,)).fetchone()[0])
            rows=[]
            for row in c.execute("SELECT * FROM run_records WHERE run_id=? ORDER BY ordinal",(rid,)):
                x=dict(row);x["result"]=json.loads(x["result"]) if x["result"] else None;rows.append(x)
        deterministic=[{**{k:v for k,v in r.items() if k not in {"run_id","result"}},"result":r["result"]["data"] if r["result"] else None} for r in rows]
        return {"schema_version":1,"run":status,"manifest":frozen,"records":rows,
                "result_digest":digest(canonical_json(deterministic).encode()),
                "limitations":["Computed descriptors and conformers are method-dependent estimates.","No measured or biological claims."],
                "rerun_argv":["aethermolecule","replay","PROJECT",rid]}

    def export(self,rid,fmt):
        if fmt=="pack":
            from .interchange import export_pack
            return export_pack(self,rid)
        if fmt not in {"csv","csv-raw","json","sdf","markdown"}:raise DomainError("format","Unsupported export format")
        report=self.report(rid)
        if report["run"]["state"]=="RUNNING":raise DomainError("run_state","Stop or finish run before export")
        rows=report["records"]
        if fmt=="json": data=canonical_json(report).encode()
        elif fmt in {"csv","csv-raw"}:
            out=io.StringIO(newline="");w=csv.writer(out)
            names=sorted({d["name"] for r in rows if r["status"]=="SUCCEEDED" for d in r["result"]["data"].get("descriptors",[])})
            w.writerow(["record","revision","status","smiles",*names])
            for r in rows:
                x=r["result"]["data"] if r["result"] else {}
                values={d["name"]:d["value"] for d in x.get("descriptors",[])}
                w.writerow([csv_cell(v,fmt=="csv") for v in [r["record_id"],r["revision"],r["status"],x.get("smiles"),*[values.get(n) for n in names]]])
            data=out.getvalue().encode("utf-8")
        elif fmt=="sdf":
            blocks=[]
            for r in rows:
                if r["status"]!="SUCCEEDED":continue
                x=r["result"]["data"]
                conformers=x.get("conformers",{}).get("conformers",[])
                for conf in conformers or [None]:
                    block=chemistry("sdf_block",smiles=x["smiles"],coordinates=conf["coordinates"] if conf else None)
                    props={"record_id":r["record_id"],"revision":r["revision"],"conformer_id":conf["id"] if conf else "",
                           "coordinate_kind":"computed_conformer" if conf else "2d_depiction","graph_key":r["graph_key"],
                           "source_sha256":r["input_sha"],"coordinate_unit":"angstrom" if conf else "",
                           "coordinate_digest":conf["coordinate_digest"] if conf else "",
                           "force_field":conf["force_field"] if conf else "",
                           "convergence_status":conf["status"] if conf else "",
                           "root_seed":str(x.get("conformers",{}).get("root_seed","")),
                           "atom_map":canonical_json(x.get("conformers",{}).get("atom_map",[])) if conf else "[]"}
                    blocks.append(block+"\n"+"\n".join(">  <"+k+">\n"+v+"\n" for k,v in props.items())+"\n$$$$\n")
            data="".join(blocks).encode("utf-8")
        else:
            lines=["# AetherMolecule experiment report","",f"Run: {rid}",f"Specification: {report['run']['spec_hash']}",f"Result digest: {report['result_digest']}",f"State: {report['run']['state']}","",
                   "| Record | Status | Formula | Average mass (Da) |","|---|---|---|---|"]
            for r in rows:
                x=r["result"]["data"] if r["result"] else {}
                d={v["name"]:v["value"] for v in x.get("descriptors",[])}
                lines.append(f"| {r['record_id']} | {r['status']} | {d.get('formula','—')} | {d.get('average_mass','—')} |")
            lines+=["","Computed data, not measured properties; see JSON report for method provenance and warnings."]
            data=("\n".join(lines)+"\n").encode()
        sha=self.p.put_blob(data)
        with self.p.transaction() as c:
            c.execute("INSERT OR IGNORE INTO artifacts VALUES(?,?,?,?,?)",(new_id(),rid,fmt,sha,len(data)))
            row=c.execute("SELECT * FROM artifacts WHERE run_id=? AND format=? AND sha=?",(rid,fmt,sha)).fetchone()
        return dict(row),data
