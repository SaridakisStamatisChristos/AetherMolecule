"""Local SQLite state and immutable content-addressed original inputs."""
from __future__ import annotations
import csv
import io
import itertools
import json
import time
import importlib.metadata as md
import os
import re
import sqlite3
import stat
import tempfile
import uuid
from contextlib import contextmanager, closing
from pathlib import Path
from .domain import DomainError, MAX_INPUT, MAX_RECORDS, canonical_json, digest, Fingerprint, graph_key
from .services import chemistry,batch_chemistry
from .analytics import exact_search,collection_analysis

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS collections(id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS inputs(id TEXT PRIMARY KEY, sha TEXT NOT NULL, size INTEGER NOT NULL, name TEXT NOT NULL, format TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY, input_id TEXT NOT NULL REFERENCES inputs(id), ordinal INTEGER NOT NULL, name TEXT NOT NULL, original TEXT NOT NULL, source_json TEXT NOT NULL, error_json TEXT, current_revision TEXT REFERENCES revisions(id), UNIQUE(input_id,ordinal));
CREATE TABLE IF NOT EXISTS revisions(id TEXT PRIMARY KEY, record_id TEXT NOT NULL REFERENCES records(id), parent TEXT REFERENCES revisions(id), graph_key TEXT NOT NULL, graph_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS collection_memberships(collection_id TEXT REFERENCES collections(id), record_id TEXT REFERENCES records(id), PRIMARY KEY(collection_id,record_id));
CREATE TABLE IF NOT EXISTS tags(record_id TEXT REFERENCES records(id), tag TEXT NOT NULL, PRIMARY KEY(record_id,tag));
CREATE TABLE IF NOT EXISTS descriptor_values(revision TEXT PRIMARY KEY REFERENCES revisions(id), result TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS fingerprints(revision TEXT PRIMARY KEY REFERENCES revisions(id), result TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS graph_idx ON revisions(graph_key);
INSERT OR IGNORE INTO schema_migrations VALUES(1);
INSERT OR IGNORE INTO collections VALUES('default','Default');
"""
def new_id():
    return str(uuid.uuid4())

def safe(path: Path):
    # Reject symbolic links and Windows reparse points for every existing component.
    for p in (path, *path.parents):
        try:
            s = p.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(s.st_mode) or getattr(s,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0):
            raise DomainError("path_escape","Symlinks and reparse points are not supported in project paths")
    return path

class Project:
    def __init__(self, root, create=False):
        self.root = safe(Path(os.path.abspath(root)))
        self.db = safe(self.root/"project.sqlite")
        self.blobs = safe(self.root/"blobs")
        if create:
            self.root.mkdir(parents=True,exist_ok=True)
            self.blobs.mkdir(exist_ok=True)
        if not create and (not self.db.is_file() or not self.blobs.is_dir()):
            raise DomainError("project_missing","Project does not exist")
        if create:
            with closing(self.connect()) as c:
                c.execute("PRAGMA journal_mode=WAL")
                c.executescript(SCHEMA)
        with self.transaction() as c:
            versions=[r[0] for r in c.execute("SELECT version FROM schema_migrations ORDER BY version")]
            if versions==[1]:
                for statement in (
                    "CREATE TABLE experiments(id TEXT PRIMARY KEY, spec TEXT NOT NULL, spec_hash TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('PENDING','RUNNING','SUCCEEDED','FAILED','CANCELLED')), attempt INTEGER NOT NULL DEFAULT 0, token TEXT, cancel_requested INTEGER NOT NULL DEFAULT 0)",
                    "CREATE TABLE run_records(run_id TEXT NOT NULL REFERENCES experiments(id), ordinal INTEGER NOT NULL, record_id TEXT NOT NULL REFERENCES records(id), revision TEXT REFERENCES revisions(id), input_sha TEXT NOT NULL, graph_key TEXT, status TEXT NOT NULL CHECK(status IN ('PENDING','SUCCEEDED','FAILED')), result TEXT, PRIMARY KEY(run_id,ordinal), UNIQUE(run_id,record_id))",
                    "CREATE TABLE artifacts(id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES experiments(id), format TEXT NOT NULL, sha TEXT NOT NULL, size INTEGER NOT NULL, UNIQUE(run_id,format,sha))",
                ):
                    c.execute(statement)
                c.execute("INSERT INTO schema_migrations VALUES(2)")
                versions=[1,2]
            if versions==[1,2]:
                c.execute("CREATE TABLE conformers(id TEXT PRIMARY KEY, revision TEXT NOT NULL REFERENCES revisions(id), parameters TEXT NOT NULL, result TEXT NOT NULL, UNIQUE(revision,parameters))")
                c.execute("CREATE TABLE render_artifacts(id TEXT PRIMARY KEY, revision TEXT NOT NULL REFERENCES revisions(id), format TEXT NOT NULL, sha TEXT NOT NULL, size INTEGER NOT NULL, scene_json TEXT NOT NULL)")
                c.execute("INSERT INTO schema_migrations VALUES(3)")
            elif versions!=[1,2,3]:
                raise DomainError("schema","Unsupported schema version")

    def connect(self):
        c=sqlite3.connect(safe(self.db),timeout=10)
        c.row_factory=sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        return c

    @contextmanager
    def transaction(self):
        with closing(self.connect()) as c:
            with c:
                c.execute("BEGIN IMMEDIATE")
                yield c

    def blob_path(self, sha):
        if not re.fullmatch("[0-9a-f]{64}",sha):
            raise DomainError("digest","Invalid SHA256")
        return safe(self.blobs/sha)

    def put_blob(self, data):
        sha=digest(data); path=self.blob_path(sha)
        if not path.exists():
            fd,tmp=tempfile.mkstemp(dir=safe(self.blobs),prefix=".tmp-")
            try:
                with os.fdopen(fd,"wb") as f:
                    f.write(data); f.flush(); os.fsync(f.fileno())
                os.replace(tmp,path)
            finally:
                Path(tmp).unlink(missing_ok=True)
        if digest(path.read_bytes())!=sha:
            raise DomainError("corrupt_blob","Blob digest mismatch")
        return sha

    def preview_import(self,data,fmt,column="smiles",limit=20):
        """Read-only whole-file syntax check and bounded sample of chemistry validation."""
        if not isinstance(data,bytes) or not data or len(data)>MAX_INPUT:
            raise DomainError("limit","Import must contain 1 byte to 64 MiB")
        if type(limit)!=int or not 1<=limit<=64:
            raise DomainError("limit","Preview limit must be 1–64")
        sample=[];total=0
        for row in read_records(data,fmt,column):
            total+=1
            if total>MAX_RECORDS:raise DomainError("limit","Too many records")
            if len(sample)<limit:sample.append(row)
        if not total:raise DomainError("empty","No import records")
        output=batch_chemistry("identity",[{"text":r[1],"fmt":r[3]} for r in sample],timeout=15)
        items=[]
        for i,((label,original,meta,_),result) in enumerate(zip(sample,output),1):
            if meta.get("malformed") or meta.get("unterminated"):
                result={"ok":False,"code":"malformed_record","message":"Malformed or unterminated source record"}
            items.append({"ordinal":i,"label":label,"source_span":{"byte_start":meta["byte_start"],"byte_end":meta["byte_end"]},
                          "smiles":result["result"]["smiles"] if result["ok"] else None,
                          "error":None if result["ok"] else {"code":result["code"],"message":result["message"]}})
        valid=sum(x["error"] is None for x in items)
        return {"sha256":digest(data),"total":total,"sampled":len(items),"sample_valid":valid,
                "sample_invalid":len(items)-valid,"complete":len(items)==total,"items":items}

    def import_bytes(self,data,fmt,name="input",column="smiles",collection="default"):
        if not isinstance(data,bytes) or len(data)>MAX_INPUT:
            raise DomainError("limit","Import exceeds 64 MiB")
        if not data:
            raise DomainError("empty","Empty import")
        if len(name)>1024:
            raise DomainError("limit","Input label too long")
        # First pass validates complete source syntax and hard record cap before committing any rows.
        total=0
        for _ in read_records(data,fmt,column):
            total+=1
            if total>MAX_RECORDS:raise DomainError("limit","Too many records")
        if not total:raise DomainError("empty","No import records")
        sha=self.put_blob(data);source=new_id();results=[];valid=0;ordinal=0;deadline=time.monotonic()+900
        iterator=iter(read_records(data,fmt,column))
        with self.transaction() as c:
            if not c.execute("SELECT 1 FROM collections WHERE id=?",(collection,)).fetchone():
                raise DomainError("collection","Unknown collection")
            c.execute("INSERT INTO inputs VALUES(?,?,?,?,?)",(source,sha,len(data),name,fmt))
            while True:
                chunk=list(itertools.islice(iterator,64))
                if not chunk:break
                if time.monotonic()>deadline:raise DomainError("timeout","Import exceeded 900-second transaction budget")
                args=[{"text":r[1],"fmt":r[3]} for r in chunk]
                output=batch_chemistry("identity",args,timeout=15)
                for (label,original,meta,_),item in zip(chunk,output):
                    ordinal+=1;record=new_id();rev=None;error=None
                    if meta.get("malformed") or meta.get("unterminated"):
                        item={"ok":False,"code":"malformed_record","message":"Malformed or unterminated source record"}
                    if item["ok"]:
                        graph=item["result"];rev=new_id();valid+=1
                    else:error={"code":item["code"],"message":item["message"]}
                    c.execute("INSERT INTO records VALUES(?,?,?,?,?,?,?,NULL)",(record,source,ordinal,label,original,canonical_json(meta),canonical_json(error) if error else None))
                    if rev:
                        c.execute("INSERT INTO revisions VALUES(?,?,?,?,?)",(rev,record,None,graph["graph_key"],canonical_json(graph)))
                        c.execute("UPDATE records SET current_revision=? WHERE id=?",(rev,record))
                    c.execute("INSERT INTO collection_memberships VALUES(?,?)",(collection,record))
                    results.append({"id":record,"ordinal":ordinal,"revision":rev,"error":error})
        return {"input":source,"sha256":sha,"total":total,"valid":valid,"invalid":total-valid,"records":results}

    def import_file(self,path,fmt="auto",column="smiles",collection="default"):
        path=Path(path)
        if fmt=="auto":
            fmt={".smi":"smiles",".smiles":"smiles",".csv":"csv",".mol":"mol",".sdf":"sdf"}.get(path.suffix.lower(),"")
        with path.open("rb") as f:
            data=f.read(MAX_INPUT+1)
        return self.import_bytes(data,fmt,path.name,column,collection)

    def list(self,collection="default",limit=100,offset=0):
        if not 1<=limit<=1000 or offset<0:
            raise DomainError("limit","Invalid pagination")
        with closing(self.connect()) as c:
            return [dict(r) for r in c.execute("""SELECT r.id,r.name,r.ordinal,r.current_revision,r.error_json,v.graph_key
                FROM records r JOIN collection_memberships m ON m.record_id=r.id
                LEFT JOIN revisions v ON v.id=r.current_revision WHERE m.collection_id=?
                ORDER BY r.id LIMIT ? OFFSET ?""",(collection,limit,offset))]

    def collections(self):
        with closing(self.connect()) as c:
            return [dict(r) for r in c.execute("""SELECT c.id,c.name,count(m.record_id) AS count FROM collections c
                LEFT JOIN collection_memberships m ON m.collection_id=c.id GROUP BY c.id ORDER BY c.name,c.id""")]

    def create_collection(self,name):
        if not isinstance(name,str) or not 1<=len(name.strip())<=200:
            raise DomainError("collection","Invalid collection name")
        rid=new_id()
        try:
            with self.transaction() as c:c.execute("INSERT INTO collections VALUES(?,?)",(rid,name.strip()))
        except sqlite3.IntegrityError as exc:
            raise DomainError("collection","Collection name already exists") from exc
        return {"id":rid,"name":name.strip()}

    def tag(self,record,tag,remove=False):
        if not isinstance(tag,str) or not 1<=len(tag.strip())<=100:
            raise DomainError("tag","Invalid tag")
        with self.transaction() as c:
            if not c.execute("SELECT 1 FROM records WHERE id=?",(record,)).fetchone():
                raise DomainError("record_missing","Unknown record")
            if remove:c.execute("DELETE FROM tags WHERE record_id=? AND tag=?",(record,tag.strip()))
            else:c.execute("INSERT OR IGNORE INTO tags VALUES(?,?)",(record,tag.strip()))
        return self.inspect(record)

    def history(self,record):
        self.inspect(record)
        with closing(self.connect()) as c:
            return [dict(r) for r in c.execute("SELECT id,parent,graph_key FROM revisions WHERE record_id=? ORDER BY id",(record,))]

    def page(self,collection="default",limit=100,offset=0,q="",tag="",duplicates=False,sort="id"):
        if type(limit)!=int or not 1<=limit<=1000 or type(offset)!=int or offset<0:
            raise DomainError("limit","Invalid pagination")
        if not isinstance(q,str) or len(q)>256 or not isinstance(tag,str) or len(tag)>100:
            raise DomainError("limit","Invalid filter")
        order={"id":"r.id","name":"r.name COLLATE NOCASE,r.id","ordinal":"r.ordinal,r.id","graph":"v.graph_key,r.id"}.get(sort)
        if order is None:raise DomainError("sort","Unsupported sort")
        # Aggregate duplicate counts once per collection before filtering/page slicing.
        # Counts must describe the entire collection, not the filtered page.
        cte="""WITH duplicate_counts AS (
            SELECT v2.graph_key,count(*) AS n FROM collection_memberships m2
            JOIN records r2 ON r2.id=m2.record_id JOIN revisions v2 ON v2.id=r2.current_revision
            WHERE m2.collection_id=? GROUP BY v2.graph_key) """
        base=""" FROM records r JOIN collection_memberships m ON m.record_id=r.id
                LEFT JOIN revisions v ON v.id=r.current_revision
                LEFT JOIN duplicate_counts dup ON dup.graph_key=v.graph_key WHERE m.collection_id=?"""
        args=[collection,collection]
        if q:
            base+=" AND (instr(lower(r.name),lower(?))>0 OR instr(r.original,?)>0 OR instr(coalesce(json_extract(v.graph_json,'$.smiles'),''),?)>0)"
            args.extend([q,q,q])
        if tag:
            base+=" AND EXISTS(SELECT 1 FROM tags t WHERE t.record_id=r.id AND t.tag=?)";args.append(tag)
        if duplicates:base+=" AND coalesce(dup.n,0)>1"
        with closing(self.connect()) as c:
            c.execute("BEGIN")
            if not c.execute("SELECT 1 FROM collections WHERE id=?",(collection,)).fetchone():raise DomainError("collection","Unknown collection")
            total=c.execute(cte+"SELECT count(*)"+base,args).fetchone()[0]
            rows=[dict(r) for r in c.execute(cte+"SELECT r.id,r.name,r.ordinal,r.current_revision,r.error_json,v.graph_key, coalesce(dup.n,0) AS duplicates"+base+" ORDER BY "+order+" LIMIT ? OFFSET ?",[*args,limit,offset])]
            for row in rows:
                row["tags"]=[x[0] for x in c.execute("SELECT tag FROM tags WHERE record_id=? ORDER BY tag",(row["id"],))]
                row["error"]=json.loads(row.pop("error_json") or "null")
        return {"items":rows,"total":total,"limit":limit,"offset":offset}

    def preview_edit(self,record,expected_revision,operations):
        row=self.inspect(record)
        if row["revision"]!=expected_revision or not row["graph"]:
            raise DomainError("stale_revision","Revision changed or missing")
        return chemistry("edit_graph",smiles=row["graph"]["smiles"],operations=operations)

    def edit_operations(self,record,expected_revision,operations):
        preview=self.preview_edit(record,expected_revision,operations)
        result=self.edit(record,expected_revision,preview["graph"]["smiles"],edit_provenance={
            "operations":operations,"mapping":preview["mapping"],"warnings":preview["warnings"],
            "source_revision":expected_revision})
        return {**result,"edit_mapping":preview["mapping"],"warnings":preview["warnings"]}

    def conformer_set(self,record,revision=None,seed=1729,count=4,force_field="none",max_iterations=200):
        row=self.inspect(record,revision)
        if not row["graph"]:raise DomainError("invalid_graph","Record has no valid graph")
        params=canonical_json({"seed":seed,"count":count,"force_field":force_field,"max_iterations":max_iterations,
                               "rdkit":row["graph"]["rdkit"],"method":"ETKDGv3","optimization_provenance":2})
        with closing(self.connect()) as c:
            hit=c.execute("SELECT id,result FROM conformers WHERE revision=? AND parameters=?",(row["revision"],params)).fetchone()
        if hit:return {"set_id":hit[0],**json.loads(hit[1])}
        assert_toolkit(row["graph"])
        data=chemistry("conformers",smiles=row["graph"]["smiles"],revision=row["revision"],root_seed=seed,count=count,
                       force_field=force_field,max_iterations=max_iterations)
        with self.transaction() as c:
            c.execute("INSERT OR IGNORE INTO conformers VALUES(?,?,?,?)",(new_id(),row["revision"],params,canonical_json(data)))
            hit=c.execute("SELECT id,result FROM conformers WHERE revision=? AND parameters=?",(row["revision"],params)).fetchone()
        return {"set_id":hit[0],**json.loads(hit[1])}

    def get_conformer_set(self,set_id,revision):
        with closing(self.connect()) as c:
            row=c.execute("SELECT result FROM conformers WHERE id=? AND revision=?",(set_id,revision)).fetchone()
            if row is None:raise DomainError("conformer_missing","Unknown conformer set or revision mismatch")
        return {"set_id":set_id,**json.loads(row[0])}

    def publish_render(self,revision,fmt,data,scene):
        sha=self.put_blob(data);rid=new_id()
        with self.transaction() as c:
            c.execute("INSERT INTO render_artifacts VALUES(?,?,?,?,?,?)",(rid,revision,fmt,sha,len(data),canonical_json(scene)))
        return {"id":rid,"revision":revision,"format":fmt,"sha":sha,"size":len(data)}

    def artifact(self,artifact_id):
        with closing(self.connect()) as c:
            row=c.execute("SELECT id,format,sha,size FROM artifacts WHERE id=? UNION ALL SELECT id,format,sha,size FROM render_artifacts WHERE id=?",(artifact_id,artifact_id)).fetchone()
        if row is None:raise DomainError("artifact_missing","Unknown artifact")
        path=self.blob_path(row["sha"])
        if not path.is_file():raise DomainError("corrupt_blob","Artifact blob missing")
        data=path.read_bytes()
        if len(data)!=row["size"] or digest(data)!=row["sha"]:raise DomainError("corrupt_blob","Artifact integrity failed")
        return dict(row),data

    def inspect(self,record,revision=None):
        with closing(self.connect()) as c:
            row=c.execute("SELECT r.*,i.sha AS source_sha FROM records r JOIN inputs i ON i.id=r.input_id WHERE r.id=?",(record,)).fetchone()
            if row is None:
                raise DomainError("record_missing","Unknown record")
            result=dict(row)
            result["error"]=json.loads(result.pop("error_json") or "null")
            result["source"]=json.loads(result.pop("source_json"))
            result["tags"]=[r[0] for r in c.execute("SELECT tag FROM tags WHERE record_id=? ORDER BY tag",(record,))]
            rid=revision or result["current_revision"]
            result["revision"]=rid
            result["graph"]=None
            if rid:
                rev=c.execute("SELECT * FROM revisions WHERE id=? AND record_id=?",(rid,record)).fetchone()
                if rev is None:
                    raise DomainError("revision_missing","Unknown record revision")
                result["graph"]=json.loads(rev["graph_json"])
            return result

    def edit(self,record,expected_revision,smiles,edit_provenance=None):
        before=self.inspect(record,expected_revision)
        if not before["graph"]:raise DomainError("invalid_graph","No graph for editing")
        graph=chemistry("identity",text=smiles,policy=before["graph"]["policy"]); rid=new_id()
        if "normalization_history" in before["graph"]:
            graph["normalization_history"]=before["graph"]["normalization_history"]
        if edit_provenance is not None:
            graph["edit_provenance"]=edit_provenance
        with self.transaction() as c:
            r=c.execute("SELECT current_revision FROM records WHERE id=?",(record,)).fetchone()
            if r is None or r[0]!=expected_revision or expected_revision is None:
                raise DomainError("stale_revision","Revision changed or missing")
            c.execute("INSERT INTO revisions VALUES(?,?,?,?,?)",(rid,record,expected_revision,graph["graph_key"],canonical_json(graph)))
            c.execute("UPDATE records SET current_revision=? WHERE id=?",(rid,record))
        return self.inspect(record,rid)

    def parent_view(self,record,expected_revision,fragment,commit=False):
        before=self.inspect(record)
        if before["revision"]!=expected_revision or not before["graph"]:
            raise DomainError("stale_revision","Revision changed or missing")
        preview=chemistry("parent_view",smiles=before["graph"]["smiles"],fragment=fragment)
        preview["transformation"]["source_graph"]=before["graph"]["graph_key"]
        preview["transformation"]["source_revision"]=expected_revision
        if not commit:return preview
        graph=preview["graph"];graph["normalization_history"]=[*before["graph"].get("normalization_history",[]),preview["transformation"]]
        rid=new_id()
        with self.transaction() as c:
            row=c.execute("SELECT current_revision FROM records WHERE id=?",(record,)).fetchone()
            if row is None or row[0]!=expected_revision:raise DomainError("stale_revision","Revision changed")
            c.execute("INSERT INTO revisions VALUES(?,?,?,?,?)",(rid,record,expected_revision,graph["graph_key"],canonical_json(graph)))
            c.execute("UPDATE records SET current_revision=? WHERE id=?",(rid,record))
        return self.inspect(record,rid)

    def checkout_revision(self,record,expected_revision,revision):
        with self.transaction() as c:
            if not c.execute("SELECT 1 FROM revisions WHERE id=? AND record_id=?",(revision,record)).fetchone():
                raise DomainError("revision_missing","Unknown revision")
            cur=c.execute("UPDATE records SET current_revision=? WHERE id=? AND current_revision=?",(revision,record,expected_revision))
            if cur.rowcount!=1:
                raise DomainError("stale_revision","Revision changed")
        return self.inspect(record,revision)

    def cached(self,record,kind,revision=None):
        row=self.inspect(record,revision)
        if row["graph"] is None:
            raise DomainError("invalid_graph","Record has no valid graph")
        rid=row["revision"]
        table,op={"descriptors":("descriptor_values","descriptors"),"fingerprint":("fingerprints","fingerprint")}[kind]
        with closing(self.connect()) as c:
            hit=c.execute(f"SELECT result FROM {table} WHERE revision=?",(rid,)).fetchone()
        if hit:
            return json.loads(hit[0])
        assert_toolkit(row["graph"])
        args={"smiles":row["graph"]["smiles"]}
        if kind=="descriptors": args["revision"]=rid
        result=chemistry(op,**args)
        with self.transaction() as c:
            c.execute(f"INSERT OR IGNORE INTO {table} VALUES(?,?)",(rid,canonical_json(result)))
        return result

    def analytics_snapshot(self,collection="default",descriptors=False,max_rows=100000):
        with closing(self.connect()) as c:
            c.execute("BEGIN")
            rows=c.execute("""SELECT r.id,r.current_revision,v.graph_json,f.result AS fp,d.result AS desc
                FROM records r JOIN collection_memberships m ON m.record_id=r.id
                LEFT JOIN revisions v ON v.id=r.current_revision LEFT JOIN fingerprints f ON f.revision=r.current_revision
                LEFT JOIN descriptor_values d ON d.revision=r.current_revision
                WHERE m.collection_id=? ORDER BY r.id LIMIT ?""",(collection,max_rows+1)).fetchall()
        if len(rows)>max_rows:raise DomainError("limit","Collection exceeds analysis budget")
        data=[];invalid=0
        for r in rows:
            if not r["current_revision"]:invalid+=1;continue
            data.append({"record":r["id"],"revision":r["current_revision"],"graph":json.loads(r["graph_json"]),
                         "fingerprint":json.loads(r["fp"]) if r["fp"] else None,
                         "descriptors":json.loads(r["desc"]) if r["desc"] else None})
        for kind,table,op in [("fingerprint","fingerprints","fingerprint"),("descriptors","descriptor_values","descriptors")]:
            if kind=="descriptors" and not descriptors:continue
            missing=[x for x in data if x[kind] is None]
            for first in range(0,len(missing),64):
                chunk=missing[first:first+64];args=[]
                for x in chunk:
                    assert_toolkit(x["graph"])
                    a={"smiles":x["graph"]["smiles"]}
                    if kind=="descriptors":a["revision"]=x["revision"]
                    args.append(a)
                results=batch_chemistry(op,args)
                with self.transaction() as c:
                    for x,r in zip(chunk,results):
                        if not r["ok"]:raise DomainError(r["code"],r["message"])
                        x[kind]=r["result"]
                        c.execute(f"INSERT OR IGNORE INTO {table} VALUES(?,?)",(x["revision"],canonical_json(x[kind])))
        return data,invalid

    def similarity(self,record,top=20,threshold="0",collection="default",offset=0):
        q=self.cached(record,"fingerprint")
        data,_=self.analytics_snapshot(collection)
        def fp(d):return Fingerprint(d["profile"],d["version"],d["hex_bits"])
        return exact_search(fp(q),[(x["record"],x["revision"],fp(x["fingerprint"])) for x in data],threshold,top,offset)

    def substructure_page(self,query,collection="default",limit=100,offset=0,chiral=True,max_matches=100,timeout=10):
        if type(chiral)!=bool or type(max_matches)!=int or not 1<=max_matches<=1000:
            raise DomainError("request","Invalid chirality or match limit")
        if type(timeout) not in (int,float) or not 0<timeout<=30:
            raise DomainError("limit","Search item timeout must be within 30 seconds")
        chemistry("validate_query",query=query,timeout=timeout)
        page=self.page(collection=collection,limit=limit,offset=offset)
        items=[]
        for x in page["items"]:
            rid=x["id"];rev=x["current_revision"]
            if rev is None:
                items.append({"record":rid,"revision":None,"error":"invalid_graph","complete":False})
                continue
            rec=self.inspect(rid,rev)
            try:
                assert_toolkit(rec["graph"])
                result=chemistry("substructure",smiles=rec["graph"]["smiles"],query=query,chiral=chiral,max_matches=max_matches,timeout=timeout)
            except DomainError as exc:
                result={"error":exc.code,"complete":False}
            items.append({"record":rid,"revision":rev,**result})
        end=offset+len(items)
        return {"items":items,"searched":sum("error" not in x for x in items),"total":page["total"],
                "offset":offset,"limit":limit,"next_offset":end if end<page["total"] else None,
                "complete":end>=page["total"] and all(x.get("complete",False) for x in items)}

    def analyze(self,collection="default",cutoff="1/2",max_rows=2000):
        if type(max_rows)!=int or not 1<=max_rows<=2000:raise DomainError("limit","Exact matrix cap is 2000")
        data,invalid=self.analytics_snapshot(collection,descriptors=True,max_rows=max_rows)
        return collection_analysis(data,invalid,cutoff)

    def verify(self):
        with closing(self.connect()) as c:
            if c.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or c.execute("PRAGMA foreign_key_check").fetchone():
                raise DomainError("integrity","SQLite integrity failed")
            if c.execute("""SELECT 1 FROM records r JOIN revisions v ON v.id=r.current_revision WHERE v.record_id<>r.id
                         UNION SELECT 1 FROM revisions v JOIN revisions parent ON parent.id=v.parent WHERE parent.record_id<>v.record_id""").fetchone():
                raise DomainError("integrity","Revision ownership mismatch")
            try:
                for v in c.execute("SELECT id,graph_key,graph_json FROM revisions"):
                    g=json.loads(v["graph_json"])
                    if v["graph_key"]!=g["graph_key"] or g["graph_key"]!=graph_key(g["smiles"],g["policy"],g["rdkit"]):
                        raise DomainError("integrity","Representation key mismatch")
                for f in c.execute("SELECT result FROM fingerprints"):
                    x=json.loads(f[0]);bits=bytes.fromhex(x["hex_bits"])
                    if len(bits)!=256 or digest(bits)!=x["digest"] or int.from_bytes(bits,"little").bit_count()!=x["active"]:
                        raise DomainError("integrity","Fingerprint digest mismatch")
                for v in c.execute("SELECT revision,result FROM conformers"):
                    x=json.loads(v["result"])
                    if x["revision"]!=v["revision"]:raise DomainError("integrity","Conformer revision mismatch")
                    for item in x["conformers"]:
                        if item["revision"]!=v["revision"] or item["coordinate_digest"]!=digest(canonical_json(item["coordinates"]).encode()):
                            raise DomainError("integrity","Conformer digest mismatch")
                for v in c.execute("SELECT spec,spec_hash FROM experiments"):
                    if digest(v["spec"].encode())!=v["spec_hash"]:raise DomainError("integrity","Experiment manifest digest mismatch")
            except DomainError:raise
            except (ValueError,TypeError,KeyError,AttributeError) as exc:raise DomainError("integrity","Malformed persisted scientific record") from exc
            rows=c.execute("SELECT sha,size FROM inputs UNION SELECT sha,size FROM artifacts UNION SELECT sha,size FROM render_artifacts").fetchall()
        for sha,size in rows:
            p=self.blob_path(sha)
            if not p.is_file() or p.stat().st_size!=size or digest(p.read_bytes())!=sha:
                raise DomainError("corrupt_blob","Missing or corrupt original input")
        return {"ok":True,"blobs_verified":len(rows)}

    def backup(self,destination):
        """Copy a consistent SQLite snapshot and verify all immutable blobs before publication."""
        import shutil
        dest=safe(Path(os.path.abspath(destination)))
        if dest.exists():
            raise DomainError("destination_exists","Backup destination must not exist")
        if dest==self.root or self.root in dest.parents:
            raise DomainError("destination","Backup must be outside source project")
        dest.parent.mkdir(parents=True,exist_ok=True)
        stage=Path(tempfile.mkdtemp(prefix=".amol-backup-",dir=safe(dest.parent)))
        try:
            (stage/"blobs").mkdir()
            with closing(self.connect()) as src, closing(sqlite3.connect(stage/"project.sqlite")) as dst:
                src.backup(dst)
                rows=dst.execute("SELECT sha,size FROM inputs UNION SELECT sha,size FROM artifacts UNION SELECT sha,size FROM render_artifacts").fetchall()
            manifest=[]
            for sha,size in sorted(rows):
                data=self.blob_path(sha).read_bytes()
                if len(data)!=size or digest(data)!=sha:
                    raise DomainError("corrupt_blob","Backup source corrupt")
                with (stage/"blobs"/sha).open("wb") as f:
                    f.write(data);f.flush();os.fsync(f.fileno())
                manifest.append({"sha":sha,"size":size})
            copied=Project(stage)
            result=copied.verify()
            with (stage/"backup-manifest.json").open("w",encoding="utf-8") as f:
                f.write(canonical_json({"schema_version":1,"blobs":manifest}))
                f.flush();os.fsync(f.fileno())
            if dest.exists():raise DomainError("destination_exists","Backup destination appeared during copy")
            stage.rename(dest)
            return result
        finally:
            if stage.exists():shutil.rmtree(stage)

    @classmethod
    def restore(cls,source,destination):
        """Restore only to a new location; never mutate the original backup."""
        src=cls(source)
        manifest_path=safe(src.root/"backup-manifest.json")
        if not manifest_path.is_file():
            raise DomainError("backup_manifest","Backup manifest missing")
        manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
        with closing(src.connect()) as c:
            rows=c.execute("SELECT sha,size FROM inputs UNION SELECT sha,size FROM artifacts UNION SELECT sha,size FROM render_artifacts").fetchall()
        expected={"schema_version":1,"blobs":[{"sha":sha,"size":size} for sha,size in sorted(rows)]}
        if manifest!=expected:raise DomainError("backup_manifest","Backup manifest differs from database references")
        src.verify()
        return src.backup(destination)

def assert_toolkit(graph):
    def normal(v):
        try:return tuple(int(x) for x in v.split("."))
        except ValueError:return (v,)
    if normal(graph["rdkit"])!=normal(md.version("rdkit")):
        raise DomainError("incompatible_environment","Graph was created by another RDKit version")

def read_records(data,fmt,column):
    try:text=data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:raise DomainError("encoding","Input is not UTF-8") from exc
    bom=3 if data.startswith(b"\xef\xbb\xbf") else 0
    stream=io.StringIO(text,newline="")
    if fmt=="csv":
        reader=csv.DictReader(stream,strict=True)
        try:
            if not reader.fieldnames or column not in reader.fieldnames or len(set(reader.fieldnames))!=len(reader.fieldnames):
                raise DomainError("csv_header","Missing molecule column or duplicate headers")
            cursor=stream.tell();byte_cursor=bom+len(text[:cursor].encode());line=reader.line_num+1
            for i,row in enumerate(reader):
                if i>=MAX_RECORDS:raise DomainError("limit","Too many records")
                new=stream.tell();end=byte_cursor+len(text[cursor:new].encode())
                meta={"line":line,"end_line":reader.line_num,"byte_start":byte_cursor,"byte_end":end,"fields":row_to_json(row)}
                if None in row or any(v is None for v in row.values()):
                    meta["malformed"]=True;yield "","",meta,"smiles"
                else:yield row.get("name",""),row[column],meta,"smiles"
                cursor=new;byte_cursor=end;line=reader.line_num+1
        except csv.Error as exc:raise DomainError("csv_syntax","Malformed CSV") from exc
    elif fmt=="smiles":
        cursor=bom
        for i,line in enumerate(stream,1):
            end=cursor+len(line.encode())
            if line.strip():
                parts=line.strip().split(maxsplit=1)
                yield parts[1] if len(parts)>1 else "",parts[0],{"line":i,"byte_start":cursor,"byte_end":end,"original_line":line},"smiles"
            cursor=end
    elif fmt=="mol":
        yield text.splitlines()[0] if text.splitlines() else "",text,{"line":1,"byte_start":bom,"byte_end":len(data)},"mol"
    elif fmt=="sdf":
        lines=[];start=1;cursor=bom;start_byte=bom
        for i,line in enumerate(stream,1):
            end=cursor+len(line.encode())
            if line.strip()=="$$$$":
                block="".join(lines)
                terminal=next((k for k,s in enumerate(lines) if s.rstrip("\r\n")=="M  END"),None)
                ctab="".join(lines[:terminal+1]) if terminal is not None else ""
                meta={"line":start,"end_line":i,"byte_start":start_byte,"byte_end":end,"sdf_record":block}
                if terminal is None:meta["malformed"]=True
                yield lines[0].strip() if lines else "",ctab,meta,"mol"
                lines=[];start=i+1;start_byte=end
            else:lines.append(line)
            cursor=end
        if any(s.strip() for s in lines):
            yield "","",{"line":start,"byte_start":start_byte,"byte_end":len(data),"sdf_record":"".join(lines),"unterminated":True},"mol"
    else:raise DomainError("format","Unsupported file format")

def row_to_json(row):
    return {str(k):v for k,v in row.items()}
