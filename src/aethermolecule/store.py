"""Local SQLite state and immutable content-addressed original inputs."""
from __future__ import annotations
import csv
import io
import json
import os
import re
import sqlite3
import stat
import tempfile
import uuid
from contextlib import contextmanager, closing
from pathlib import Path
from .domain import DomainError, MAX_INPUT, MAX_RECORDS, canonical_json, digest, Fingerprint
from .services import chemistry
from .analytics import exact_search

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

    def import_bytes(self,data,fmt,name="input",column="smiles",collection="default"):
        if not isinstance(data,bytes) or len(data)>MAX_INPUT:
            raise DomainError("limit","Import exceeds 64 MiB")
        if not data:
            raise DomainError("empty","Empty import")
        if len(name)>1024:
            raise DomainError("limit","Input label too long")
        items=list(read_records(data,fmt,column))
        if not items:
            raise DomainError("empty","No import records")
        if len(items)>MAX_RECORDS:
            raise DomainError("limit","Too many records")
        with closing(self.connect()) as c:
            if not c.execute("SELECT 1 FROM collections WHERE id=?",(collection,)).fetchone():
                raise DomainError("collection","Unknown collection")
        sha=self.put_blob(data); source=new_id(); results=[]
        for ordinal,(label,original,meta,parsefmt) in enumerate(items,1):
            record=new_id(); rev=None; graph=None; error=None
            try:
                graph=chemistry("identity",text=original,fmt=parsefmt)
                rev=new_id()
            except DomainError as exc:
                error={"code":exc.code,"message":str(exc)}
            results.append((record,ordinal,label,original,meta,rev,graph,error))
        with self.transaction() as c:
            c.execute("INSERT INTO inputs VALUES(?,?,?,?,?)",(source,sha,len(data),name,fmt))
            for record,ordinal,label,original,meta,rev,graph,error in results:
                c.execute("INSERT INTO records VALUES(?,?,?,?,?,?,?,NULL)",(record,source,ordinal,label,original,canonical_json(meta),canonical_json(error) if error else None))
                if rev:
                    c.execute("INSERT INTO revisions VALUES(?,?,?,?,?)",(rev,record,None,graph["graph_key"],canonical_json(graph)))
                    c.execute("UPDATE records SET current_revision=? WHERE id=?",(rev,record))
                c.execute("INSERT INTO collection_memberships VALUES(?,?)",(collection,record))
        return {"input":source,"sha256":sha,"total":len(results),"valid":sum(r[5] is not None for r in results),
                "invalid":sum(r[5] is None for r in results),"records":[{"id":r[0],"ordinal":r[1],"revision":r[5],"error":r[7]} for r in results]}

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
        base=""" FROM records r JOIN collection_memberships m ON m.record_id=r.id
                LEFT JOIN revisions v ON v.id=r.current_revision WHERE m.collection_id=?"""
        args=[collection]
        if q:
            base+=" AND (instr(lower(r.name),lower(?))>0 OR instr(r.original,?)>0 OR instr(coalesce(json_extract(v.graph_json,'$.smiles'),''),?)>0)"
            args.extend([q,q,q])
        if tag:
            base+=" AND EXISTS(SELECT 1 FROM tags t WHERE t.record_id=r.id AND t.tag=?)";args.append(tag)
        duplicate_sql="""(SELECT count(*) FROM records r2 JOIN collection_memberships m2 ON m2.record_id=r2.id
            JOIN revisions v2 ON v2.id=r2.current_revision WHERE m2.collection_id=m.collection_id AND v2.graph_key=v.graph_key)"""
        if duplicates:base+=" AND "+duplicate_sql+">1"
        with closing(self.connect()) as c:
            c.execute("BEGIN")
            total=c.execute("SELECT count(*)"+base,args).fetchone()[0]
            rows=[dict(r) for r in c.execute("SELECT r.id,r.name,r.ordinal,r.current_revision,r.error_json,v.graph_key, "+duplicate_sql+" AS duplicates"+base+" ORDER BY "+order+" LIMIT ? OFFSET ?",[*args,limit,offset])]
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
        result=self.edit(record,expected_revision,preview["graph"]["smiles"])
        return {**result,"edit_mapping":preview["mapping"],"warnings":preview["warnings"]}

    def conformer_set(self,record,revision=None,seed=1729,count=4,force_field="none",max_iterations=200):
        row=self.inspect(record,revision)
        if not row["graph"]:raise DomainError("invalid_graph","Record has no valid graph")
        params=canonical_json({"seed":seed,"count":count,"force_field":force_field,"max_iterations":max_iterations,
                               "rdkit":row["graph"]["rdkit"],"method":"ETKDGv3"})
        with closing(self.connect()) as c:
            hit=c.execute("SELECT id,result FROM conformers WHERE revision=? AND parameters=?",(row["revision"],params)).fetchone()
        if hit:return {"set_id":hit[0],**json.loads(hit[1])}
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
        data=self.blob_path(row["sha"]).read_bytes()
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

    def edit(self,record,expected_revision,smiles):
        graph=chemistry("identity",text=smiles); rid=new_id()
        with self.transaction() as c:
            r=c.execute("SELECT current_revision FROM records WHERE id=?",(record,)).fetchone()
            if r is None or r[0]!=expected_revision or expected_revision is None:
                raise DomainError("stale_revision","Revision changed or missing")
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
        args={"smiles":row["graph"]["smiles"]}
        if kind=="descriptors": args["revision"]=rid
        result=chemistry(op,**args)
        with self.transaction() as c:
            c.execute(f"INSERT OR IGNORE INTO {table} VALUES(?,?)",(rid,canonical_json(result)))
        return result

    def similarity(self,record,top=20,threshold="0",collection="default"):
        q=self.cached(record,"fingerprint")
        with closing(self.connect()) as c:
            rows=c.execute("""SELECT r.id,r.current_revision FROM records r JOIN collection_memberships m
                           ON r.id=m.record_id WHERE m.collection_id=? AND r.current_revision IS NOT NULL ORDER BY r.id""",(collection,)).fetchall()
        def fp(d): return Fingerprint(d["profile"],d["version"],d["hex_bits"])
        data=[(r[0],r[1],fp(self.cached(r[0],"fingerprint",r[1]))) for r in rows]
        return exact_search(fp(q),data,threshold,top)

    def verify(self):
        with closing(self.connect()) as c:
            if c.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or c.execute("PRAGMA foreign_key_check").fetchone():
                raise DomainError("integrity","SQLite integrity failed")
            rows=c.execute("SELECT sha,size FROM inputs UNION SELECT sha,size FROM artifacts UNION SELECT sha,size FROM render_artifacts").fetchall()
        for sha,size in rows:
            p=self.blob_path(sha)
            if not p.is_file() or p.stat().st_size!=size or digest(p.read_bytes())!=sha:
                raise DomainError("corrupt_blob","Missing or corrupt original input")
        return {"ok":True,"blobs_verified":len(rows)}

    def backup(self,destination):
        dest=safe(Path(os.path.abspath(destination)))
        if dest.exists():
            raise DomainError("destination_exists","Backup destination must not exist")
        dest.mkdir(parents=True)
        (dest/"blobs").mkdir()
        with closing(self.connect()) as src, closing(sqlite3.connect(dest/"project.sqlite")) as dst:
            src.backup(dst)
            rows=dst.execute("SELECT sha,size FROM inputs UNION SELECT sha,size FROM artifacts UNION SELECT sha,size FROM render_artifacts").fetchall()
        for sha,size in rows:
            data=self.blob_path(sha).read_bytes()
            if len(data)!=size or digest(data)!=sha:
                raise DomainError("corrupt_blob","Backup source corrupt")
            (dest/"blobs"/sha).write_bytes(data)
        copied=Project(dest)
        result=copied.verify()
        return result

def read_records(data,fmt,column):
    try:
        text=data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DomainError("encoding","Input is not UTF-8") from exc
    if fmt=="csv":
        reader=csv.DictReader(io.StringIO(text,newline=""),strict=True)
        try:
            if not reader.fieldnames or column not in reader.fieldnames or len(set(reader.fieldnames))!=len(reader.fieldnames):
                raise DomainError("csv_header","Missing molecule column or duplicate headers")
            for i,row in enumerate(reader):
                if i>=MAX_RECORDS:
                    raise DomainError("limit","Too many records")
                if None in row or any(v is None for v in row.values()):
                    yield "", "", {"line":reader.line_num,"fields":row_to_json(row),"malformed":True}, "smiles"
                else:
                    yield row.get("name",""),row[column],{"line":reader.line_num,"fields":row},"smiles"
        except csv.Error as exc:
            raise DomainError("csv_syntax","Malformed CSV") from exc
    elif fmt=="smiles":
        for i,line in enumerate(text.splitlines(),1):
            if not line.strip(): continue
            fields=line.strip().split(maxsplit=1)
            yield fields[1] if len(fields)>1 else "",fields[0],{"line":i,"original_line":line},"smiles"
    elif fmt=="mol":
        yield text.splitlines()[0] if text.splitlines() else "",text,{"line":1},"mol"
    elif fmt=="sdf":
        lines=[]; start=1
        for i,line in enumerate(text.splitlines(keepends=True),1):
            if line.strip()=="$$$$":
                block="".join(lines)
                mol=block.split("M  END",1)
                # Retain entire SDF record in metadata; parser receives just CTAB.
                ctab=mol[0]+"M  END\n" if len(mol)==2 else block
                yield lines[0].strip() if lines else "",ctab,{"line":start,"sdf_record":block},"mol"
                lines=[]; start=i+1
            else:
                lines.append(line)
        if any(s.strip() for s in lines):
            # Unterminated SDF must be recorded as invalid, not silently accepted.
            yield "", "", {"line":start,"sdf_record":"".join(lines),"unterminated":True},"mol"
    else:
        raise DomainError("format","Unsupported file format")

def row_to_json(row):
    return {str(k):v for k,v in row.items()}
