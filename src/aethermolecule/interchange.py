"""Bounded portable scientific evidence archive. No extraction or executable inputs."""
from __future__ import annotations
import io
import json
import re
import zipfile
from .domain import DomainError,canonical_json,digest,graph_key
from .store import new_id

CAP=64*1024*1024
MAX_FILES=10000
HEX=re.compile(r"^[0-9a-f]{64}$")
ID=re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
def check(ok,message):
    if not ok:raise DomainError("pack",message)

def verify_pack(raw):
    check(isinstance(raw,bytes) and len(raw)<=CAP,"Archive exceeds byte budget")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos=z.infolist()
            check(0<len(infos)<=MAX_FILES,"Archive file-count limit")
            paths=[i.filename for i in infos]
            check(len(set(paths))==len(paths),"Duplicate archive path")
            for i in infos:
                check(not i.is_dir() and not i.flag_bits&1 and i.compress_type==zipfile.ZIP_STORED,
                      "Only unencrypted, stored files are supported")
                check(i.filename in {"manifest.json","report.json","spec.json","report.csv","report.sdf","report.markdown"}
                      or re.fullmatch(r"inputs/[0-9a-f]{64}",i.filename)
                      or re.fullmatch(r"revisions/[0-9a-f-]{36}\.json",i.filename),"Unexpected archive path")
            check(sum(i.file_size for i in infos)<=CAP,"Expanded archive exceeds budget")
            check("manifest.json" in paths,"Missing manifest")
            manifest=json.loads(z.read("manifest.json"))
            check(isinstance(manifest,dict) and set(manifest)=={"schema_version","run_id","result_digest","files"} and manifest["schema_version"]==1,"Unknown archive schema")
            check(isinstance(manifest["files"],list) and len(manifest["files"])==len(paths)-1,"Incorrect manifest count")
            entries={}
            for item in manifest["files"]:
                check(isinstance(item,dict) and set(item)=={"path","sha256","bytes"},"Malformed manifest entry")
                path=item["path"]
                check(path in paths and path!="manifest.json" and path not in entries,"Unexpected manifest file")
                data=z.read(path)
                check(len(data)==item["bytes"] and digest(data)==item["sha256"],"File digest mismatch")
                entries[path]=data
            check(set(entries)==set(paths)-{"manifest.json"},"Incomplete manifest")
            report=json.loads(entries["report.json"])
            spec=json.loads(entries["spec.json"])
            check(report["manifest"]==spec,"Report/spec mismatch")
            check(report["run"]["id"]==manifest["run_id"],"Run mismatch")
            check(digest(canonical_json(spec).encode())==report["run"]["spec_hash"],"Frozen spec hash mismatch")
            rows=report["records"]
            snapshot=[dict(record=r["record_id"],revision=r["revision"],input_sha=r["input_sha"],graph_key=r["graph_key"]) for r in rows]
            check(snapshot==spec["snapshot"],"Record snapshot mismatch")
            deterministic=[{**{k:v for k,v in r.items() if k not in {"run_id","result"}},"result":r["result"]["data"] if r["result"] else None} for r in rows]
            check(digest(canonical_json(deterministic).encode())==report["result_digest"]==manifest["result_digest"],"Result digest mismatch")
            for r in rows:
                check(digest(entries["inputs/"+r["input_sha"]])==r["input_sha"],"Original input hash mismatch")
                if r["revision"]:
                    check(ID.fullmatch(r["revision"]) is not None,"Invalid revision identifier")
                    rev=json.loads(entries["revisions/"+r["revision"]+".json"])
                    graph=rev["graph"]
                    check(rev["id"]==r["record_id"] and rev["revision"]==r["revision"] and rev["source_sha"]==r["input_sha"],"Revision provenance mismatch")
                    check(graph["graph_key"]==r["graph_key"]==graph_key(graph["smiles"],graph["policy"],graph["rdkit"]),"Graph identity digest mismatch")
                if r["status"]=="SUCCEEDED":
                    check(bool(r["revision"]),"Successful item requires a graph revision")
                    data=r["result"]["data"]
                    check(data["smiles"]==graph["smiles"],"Computed graph mismatch")
                    for c in data.get("conformers",{}).get("conformers",[]):
                        check(c["revision"]==r["revision"] and c["coordinate_digest"]==digest(canonical_json(c["coordinates"]).encode()),"Conformer digest mismatch")
            return {"ok":True,"run_id":manifest["run_id"],"result_digest":manifest["result_digest"],"files_verified":len(entries)}
    except DomainError:raise
    except (ValueError,TypeError,KeyError,AttributeError,RuntimeError,OSError,zipfile.BadZipFile) as exc:
        raise DomainError("pack","Malformed or inconsistent evidence archive") from exc

def export_pack(runner,rid):
    report=runner.report(rid)
    check(report["run"]["state"] in {"SUCCEEDED","FAILED","CANCELLED"},"Finish or cancel run before packing")
    p=runner.p
    data={}
    total=0
    def add(path,raw):
        nonlocal total
        if path in data:
            check(data[path]==raw,"Conflicting archive entry");return
        total+=len(raw)
        check(total<=CAP-1024*1024 and len(data)<MAX_FILES-1,"Evidence pack budget exceeded")
        data[path]=raw
    add("report.json",canonical_json(report).encode())
    add("spec.json",canonical_json(report["manifest"]).encode())
    for row in report["records"]:
        sha=row["input_sha"]
        check(HEX.fullmatch(sha) is not None,"Invalid input digest")
        path="inputs/"+sha
        if path not in data:
            source=p.blob_path(sha)
            check(source.stat().st_size<=CAP-total,"Input exceeds remaining archive budget")
            raw=source.read_bytes();check(digest(raw)==sha,"Original input corrupted")
            add(path,raw)
        if row["revision"]:
            rec=p.inspect(row["record_id"],row["revision"])
            # Export only immutable revision identity and source digest, not live tags/current pointer.
            rev={k:rec[k] for k in ("id","revision","graph","source_sha")}
            add("revisions/"+row["revision"]+".json",canonical_json(rev).encode())
    # Requested derived exports are computed by the same authoritative exporter.
    for fmt in report["manifest"]["spec"]["outputs"]:
        if fmt=="json":continue
        _,raw=runner.export(rid,fmt)
        add("report."+fmt,raw)
    # A resumed run may have changed during export: refuse to mix two snapshots.
    check(runner.report(rid)["result_digest"]==report["result_digest"],"Run changed during export")
    manifest={"schema_version":1,"run_id":rid,"result_digest":report["result_digest"],
              "files":[{"path":k,"sha256":digest(v),"bytes":len(v)} for k,v in sorted(data.items())]}
    add("manifest.json",canonical_json(manifest).encode())
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_STORED) as z:
        for path,raw in sorted(data.items()):
            z.writestr(zipfile.ZipInfo(path,date_time=(1980,1,1,0,0,0)),raw)
    raw=out.getvalue();verify_pack(raw)
    sha=p.put_blob(raw)
    with p.transaction() as c:
        c.execute("INSERT OR IGNORE INTO artifacts VALUES(?,?,?,?,?)",(new_id(),rid,"pack",sha,len(raw)))
        ref=c.execute("SELECT * FROM artifacts WHERE run_id=? AND format='pack' AND sha=?",(rid,sha)).fetchone()
    return dict(ref),raw
