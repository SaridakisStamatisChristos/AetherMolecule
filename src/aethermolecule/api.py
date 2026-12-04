"""Loopback-only local HTTP laboratory. No remote assets or arbitrary paths."""
from __future__ import annotations
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import importlib.resources as resources
import json
import re
import secrets
import threading
from urllib.parse import urlsplit,parse_qs
from .domain import DomainError,canonical_json,MAX_INPUT,Fingerprint
from .store import Project,new_id
from .services import chemistry
from .experiments import Runner
from .analytics import counts
from .render import publish,scene_from_set,compare_conformers
from .geometry import distance
from .themes import THEMES

MAX_BODY=90*1024*1024
ID=re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")

def id_value(x):
    if not isinstance(x,str) or not ID.fullmatch(x):raise DomainError("id","Invalid identifier")
    return x

def fields(obj,required,optional=()):
    if not isinstance(obj,dict) or not set(required)<=set(obj)<=set(required)|set(optional):
        raise DomainError("request","Missing or unknown request fields")
    return obj

def integer(x,lo,hi):
    if type(x)!=int or not lo<=x<=hi:raise DomainError("limit","Integer outside allowed range")
    return x

class Jobs:
    def __init__(self):
        self.lock=threading.Lock()
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix="amol-job")
        self.rows={}
        self.events={}
    def submit(self,fn,cancellable=False):
        event=threading.Event()
        with self.lock:
            if sum(x["state"] in {"PENDING","RUNNING"} for x in self.rows.values())>=2:
                raise DomainError("busy","Local job queue is full")
            while len(self.rows)>=32:
                old=next((k for k,v in self.rows.items() if v["state"] not in {"PENDING","RUNNING"}),None)
                if old is None:raise DomainError("busy","Job queue is full")
                del self.rows[old];self.events.pop(old,None)
            rid=new_id();self.rows[rid]={"id":rid,"state":"PENDING","result":None,"error":None,
                                        "cancellable":cancellable,"cancel_requested":False,"progress":None}
            self.events[rid]=event
        def progress(done,total,phase):
            with self.lock:
                self.rows[rid]["progress"]={"done":done,"total":total,"phase":phase}
        def task():
            with self.lock:
                if event.is_set():
                    self.rows[rid].update(state="CANCELLED",error={"code":"cancelled","message":"Job cancelled before execution"})
                    return
                self.rows[rid]["state"]="RUNNING"
            try:
                value=fn(event.is_set,progress) if cancellable else fn()
                # A completed publication is authoritative even if a cancellation arrives late.
                with self.lock:self.rows[rid].update(state="SUCCEEDED",result=value)
            except DomainError as exc:
                with self.lock:self.rows[rid].update(state="CANCELLED" if exc.code=="cancelled" else "FAILED",error={"code":exc.code,"message":str(exc)})
            except Exception:
                with self.lock:self.rows[rid].update(state="FAILED",error={"code":"operation_error","message":"Local job failed"})
        self.pool.submit(task)
        return {"job_id":rid}
    def get(self,rid):
        with self.lock:
            if rid not in self.rows:raise DomainError("job_missing","Job not found")
            return dict(self.rows[rid])
    def cancel(self,rid):
        with self.lock:
            if rid not in self.rows:raise DomainError("job_missing","Job not found")
            row=self.rows[rid]
            if not row["cancellable"]:raise DomainError("job_state","Job is not cancellable by this endpoint")
            if row["state"] in {"PENDING","RUNNING"}:
                self.events[rid].set();row["cancel_requested"]=True
            return dict(row)
    def close(self):
        with self.lock:
            for rid,row in self.rows.items():
                if row["cancellable"] and row["state"] in {"PENDING","RUNNING"}:self.events[rid].set()
        self.pool.shutdown(wait=True,cancel_futures=True)

class LabServer(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=True
    def __init__(self,project,port,additional=None):
        self.project=project;self.runner=Runner(project);self.jobs=Jobs();self.csrf=secrets.token_urlsafe(32)
        # Registry is operator-supplied at launch, never writable through HTTP.
        self.projects={"default":(project,self.runner)}
        for name,other in (additional or {}).items():
            if name=="default" or not re.fullmatch(r"[A-Za-z0-9_-]{1,48}",name):
                raise DomainError("project","Invalid or duplicate project alias")
            if any(other.root==p.root for p,_ in self.projects.values()):
                raise DomainError("project","Project already registered")
            self.projects[name]=(other,Runner(other))
        self.slots=threading.BoundedSemaphore(8)
        super().__init__(("127.0.0.1",port),Handler)
        self.origin=f"http://127.0.0.1:{self.server_port}"
    def process_request(self,request,address):
        if not self.slots.acquire(blocking=False):
            try:request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            finally:self.shutdown_request(request)
            return
        try:super().process_request(request,address)
        except BaseException:self.slots.release();raise
    def process_request_thread(self,request,address):
        try:super().process_request_thread(request,address)
        finally:self.slots.release()
    def server_close(self):
        super().server_close();self.jobs.close()

class Handler(BaseHTTPRequestHandler):
    server_version="AetherMolecule"
    sys_version=""
    def log_message(self,format,*args):
        # Do not log request content, tokens, file names or local paths.
        pass
    def setup(self):
        super().setup();self.connection.settimeout(35)
    def headers_for(self,status,typ,length,attachment=None):
        self.send_response(status);self.send_header("Content-Type",typ);self.send_header("Content-Length",str(length))
        self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer");self.send_header("Cross-Origin-Resource-Policy","same-origin")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob: data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        if attachment:self.send_header("Content-Disposition",f'attachment; filename="{attachment}"')
        self.end_headers()
    def send_data(self,data,typ="application/json; charset=utf-8",status=200,attachment=None):
        self.headers_for(status,typ,len(data),attachment)
        self.wfile.write(data)
    def send_json(self,value,status=200):
        self.send_data(canonical_json(value).encode(),status=status)
    def guard(self,mutation=False):
        if len(self.headers.get_all("Host",[]))!=1 or self.headers.get("Host")!=self.server.origin.removeprefix("http://"):
            raise DomainError("host","Unexpected Host")
        if len(self.headers.get_all("Origin",[]))>1:raise DomainError("origin","Duplicate Origin")
        origin=self.headers.get("Origin")
        if origin is not None and origin!=self.server.origin:
            raise DomainError("origin","Unexpected Origin")
        if mutation:
            if origin!=self.server.origin or not secrets.compare_digest(self.headers.get("X-AMOL-CSRF",""),self.server.csrf):
                raise DomainError("csrf","Local mutation requires same-origin session token")
            if self.headers.get("Transfer-Encoding") is not None:
                raise DomainError("request","Transfer-Encoding is unsupported")
            if self.headers.get("Content-Type","").split(";")[0].strip()!="application/json":
                raise DomainError("request","JSON content type required")
    def body(self):
        if len(self.headers.get_all("Content-Length",[]))!=1:raise DomainError("request","Single Content-Length required")
        try:n=int(self.headers.get("Content-Length",""))
        except ValueError as exc:raise DomainError("request","Content-Length required") from exc
        if not 0<n<=MAX_BODY:raise DomainError("limit","Request body size outside limits")
        raw=self.rfile.read(n)
        if len(raw)!=n:raise DomainError("request","Truncated request")
        try:return json.loads(raw,parse_constant=lambda _:(_ for _ in ()).throw(ValueError()))
        except (ValueError,UnicodeDecodeError) as exc:raise DomainError("request","Invalid JSON") from exc
    def route(self,mutation):
        self.guard(mutation)
        parsed=urlsplit(self.path)
        if parsed.scheme or parsed.netloc:raise DomainError("request","Absolute request targets are not accepted")
        if len(parsed.path)>512 or len(parsed.query)>8192:raise DomainError("limit","Request URL too long")
        if not mutation and parsed.path in {"/","/app.js","/style.css"}:
            f={"/":("index.html","text/html; charset=utf-8"),"/app.js":("app.js","application/javascript; charset=utf-8"),"/style.css":("style.css","text/css; charset=utf-8")}[parsed.path]
            return self.send_data(resources.files("aethermolecule.web").joinpath(f[0]).read_bytes(),f[1])
        if not parsed.path.startswith("/api/v1/"):raise DomainError("route_missing","Unknown route")
        path=parsed.path[len("/api/v1/"):].split("/")
        q=parse_qs(parsed.query,keep_blank_values=True,max_num_fields=24)
        if any(len(v)!=1 for v in q.values()):raise DomainError("request","Duplicate query parameters")
        query={k:v[0] for k,v in q.items()}
        project_name=query.pop("project","default")
        if project_name not in self.server.projects:raise DomainError("project","Unknown project alias")
        p,r=self.server.projects[project_name];j=self.server.jobs
        if not mutation:
            if path==["health"]:return self.send_json({"status":"ok","schema_version":3,"local_only":True})
            if path==["session"]:return self.send_json({"csrf":self.server.csrf})
            if path==["project"]:return self.send_json({"collections":p.collections(),"schema_version":3,"project":project_name,"projects":list(self.server.projects)})
            if path==["themes"]:return self.send_json(THEMES)
            if path==["records"]:
                return self.send_json(p.page(collection=query.get("collection","default"),q=query.get("q",""),tag=query.get("tag",""),
                    limit=int(query.get("limit","50")),offset=int(query.get("offset","0")),duplicates=query.get("duplicates")=="1",sort=query.get("sort","id")))
            if path[0]=="records" and len(path) in (2,3):
                rid=id_value(path[1]);rev=id_value(query["revision"]) if "revision" in query else None
                if len(path)==2:return self.send_json({**p.inspect(rid,rev),"history":p.history(rid)})
                if path[2] in {"descriptors","fingerprint"}:return self.send_json(p.cached(rid,path[2],rev))
                if path[2]=="depiction":
                    row=p.inspect(rid,rev)
                    if not row["graph"]:raise DomainError("invalid_graph","No graph for depiction")
                    highlights=[int(x) for x in query.get("highlights","").split(",") if x]
                    svg=chemistry("depiction",smiles=row["graph"]["smiles"],theme=query.get("theme","laboratory"),labels=query.get("labels")=="1",highlights=highlights)
                    return self.send_data(svg.encode(),"image/svg+xml")
            if len(path)==2 and path[0]=="jobs":return self.send_json(j.get(id_value(path[1])))
            if path==["runs"]:
                with closing(p.connect()) as c:ids=[row[0] for row in c.execute("SELECT id FROM experiments ORDER BY rowid DESC LIMIT 100")]
                return self.send_json([r.status(x) for x in ids])
            if len(path) in (2,3) and path[0]=="runs":
                rid=id_value(path[1])
                if len(path)==2:return self.send_json(r.status(rid))
                if path[2]=="report":return self.send_json(r.report(rid))
            if len(path)==2 and path[0]=="artifacts":
                ref,data=p.artifact(id_value(path[1]));fmt=ref["format"]
                ext={"csv-raw":"csv","markdown":"md","frames":"zip","pack":"zip"}.get(fmt,fmt)
                typ={"json":"application/json","csv":"text/csv","csv-raw":"text/csv","sdf":"chemical/x-mdl-sdfile","markdown":"text/markdown","svg":"image/svg+xml","png":"image/png","mp4":"video/mp4","frames":"application/zip","pack":"application/zip"}[fmt]
                return self.send_data(data,typ,attachment=ref["id"]+"."+ext)
            raise DomainError("route_missing","Unknown GET route")
        obj=self.body()
        if len(path)==3 and path[0]=="jobs" and path[2]=="cancel":
            fields(obj,[]);return self.send_json(j.cancel(id_value(path[1])))
        if path==["collections"]:
            fields(obj,["name"]);return self.send_json(p.create_collection(obj["name"]),201)
        if path in (["import"],["import-preview"]):
            fields(obj,["data","format","name","collection"],["column","sha256"])
            if not isinstance(obj["data"],str) or len(obj["data"])>((MAX_INPUT+2)//3)*4:
                raise DomainError("limit","Encoded import too large")
            try:data=base64.b64decode(obj["data"],validate=True)
            except (ValueError,TypeError) as exc:raise DomainError("encoding","Invalid base64 import") from exc
            from .domain import digest
            if "sha256" in obj and obj["sha256"]!=digest(data):raise DomainError("input_changed","Preview input digest does not match")
            if path==["import-preview"]:
                return self.send_json(j.submit(lambda:p.preview_import(data,obj["format"],obj.get("column","smiles"))),202)
            return self.send_json(j.submit(lambda:p.import_bytes(data,obj["format"],obj["name"],obj.get("column","smiles"),obj["collection"])),202)
        if len(path)==3 and path[0]=="records":
            rid=id_value(path[1]);action=path[2]
            if action=="tag":
                fields(obj,["tag"],["remove"]);return self.send_json(p.tag(rid,obj["tag"],obj.get("remove",False)))
            if action in {"edit-preview","edit"}:
                fields(obj,["revision","operations"])
                fn=p.preview_edit if action=="edit-preview" else p.edit_operations
                return self.send_json(fn(rid,id_value(obj["revision"]),obj["operations"]))
            if action=="parent-view":
                fields(obj,["revision","fragment"],["commit"])
                if type(obj.get("commit",False))!=bool:raise DomainError("request","Commit flag must be boolean")
                return self.send_json(p.parent_view(rid,id_value(obj["revision"]),obj["fragment"],obj.get("commit",False)))
            if action=="checkout":
                fields(obj,["revision","target"])
                return self.send_json(p.checkout_revision(rid,id_value(obj["revision"]),id_value(obj["target"])))
            if action=="conformers":
                fields(obj,["revision","seed","count","force_field"],["max_iterations"])
                rev=id_value(obj["revision"]);seed=integer(obj["seed"],0,2**63-1);count=integer(obj["count"],1,32)
                it=integer(obj.get("max_iterations",200),1,2000)
                if obj["force_field"] not in {"none","MMFF94","MMFF94s","UFF"}:raise DomainError("force_field","Unsupported force field")
                return self.send_json(j.submit(lambda:p.conformer_set(rid,rev,seed,count,obj["force_field"],it)),202)
            if action=="render":
                fields(obj,["revision","format","theme"],["set_id","index","width","height","labels","fps","seconds","timeline","comparison"])
                rev=id_value(obj["revision"]);sid=id_value(obj["set_id"]) if obj.get("set_id") else None
                return self.send_json(j.submit(lambda cancel,progress:publish(p,rid,rev,obj["format"],obj["theme"],sid,
                    obj.get("index",0),obj.get("width",960),obj.get("height",540),obj.get("labels",True),
                    obj.get("fps",12),obj.get("seconds",2),obj.get("timeline","rotation"),cancel,progress,obj.get("comparison")),cancellable=True),202)
        if path==["measure"]:
            fields(obj,["revision","set_id","index","a","b"])
            scene=scene_from_set(p.get_conformer_set(id_value(obj["set_id"]),id_value(obj["revision"])),obj["index"])
            a=integer(obj["a"],0,len(scene["coordinates"])-1);b=integer(obj["b"],0,len(scene["coordinates"])-1)
            return self.send_json({"distance":distance(scene["coordinates"][a],scene["coordinates"][b]),"unit":"angstrom","revision":scene["revision"],"conformer_id":scene["conformer_id"],"a":a,"b":b})
        if path==["align"]:
            fields(obj,["revision","a_set","a_index","b_set","b_index"],["subset"])
            return self.send_json(compare_conformers(p,id_value(obj["revision"]),id_value(obj["a_set"]),obj["a_index"],id_value(obj["b_set"]),obj["b_index"],obj.get("subset","heavy")))
        if path==["compare"]:
            fields(obj,["a","b","a_revision","b_revision"])
            def f(record,revision):
                v=p.cached(id_value(record),"fingerprint",id_value(revision));return Fingerprint(v["profile"],v["version"],v["hex_bits"])
            a,b=f(obj["a"],obj["a_revision"]),f(obj["b"],obj["b_revision"]);i,u=counts(a,b)
            left=p.inspect(obj["a"],obj["a_revision"]);right=p.inspect(obj["b"],obj["b_revision"])
            d1=p.cached(obj["a"],"descriptors",obj["a_revision"]);d2=p.cached(obj["b"],"descriptors",obj["b_revision"])
            delta=[]
            for x,y in zip(d1,d2):
                v=x["value"];w=y["value"];delta.append({"name":x["name"],"unit":x["unit"],"a":v,"b":w,"difference":w-v if isinstance(v,(int,float)) and isinstance(w,(int,float)) else None})
            return self.send_json({"similarity":i/u if u else 1,"intersection":i,"union":u,"graph_equal":left["graph"]["graph_key"]==right["graph"]["graph_key"],"descriptors":delta})
        if path==["substructure"]:
            fields(obj,["query","collection"],["limit","offset","chiral","max_matches"])
            return self.send_json(j.submit(lambda:p.substructure_page(obj["query"],obj["collection"],obj.get("limit",100),
                obj.get("offset",0),obj.get("chiral",True),obj.get("max_matches",100))),202)
        if path==["figure"]:
            fields(obj,["panels"],["format","theme","width","height"])
            from .figures import composition
            return self.send_json(j.submit(lambda:composition(p,obj["panels"],obj.get("format","svg"),obj.get("theme","laboratory"),obj.get("width",1200),obj.get("height",600))),202)
        if path==["plot"]:
            fields(obj,["collection","kind","x"],["y","format","theme","width","height"])
            from .figures import plot
            return self.send_json(j.submit(lambda:plot(p,obj["collection"],obj["kind"],obj["x"],obj.get("y"),obj.get("format","svg"),obj.get("theme","laboratory"),obj.get("width",960),obj.get("height",540))),202)
        if path==["analyze"]:
            fields(obj,["collection"],["cutoff","max_rows"])
            return self.send_json(j.submit(lambda:p.analyze(obj["collection"],obj.get("cutoff","1/2"),obj.get("max_rows",200))),202)
        if path==["similarity"]:
            fields(obj,["record","collection"],["top","threshold","offset"])
            return self.send_json(j.submit(lambda:p.similarity(id_value(obj["record"]),obj.get("top",20),obj.get("threshold","0"),obj["collection"],obj.get("offset",0))),202)
        if path==["runs"]:
            status=r.create(obj);rid=status["id"]
            try:job=j.submit(lambda:r.execute(rid))
            except DomainError:return self.send_json({"run_id":rid,"state":"PENDING","job_id":None},202)
            return self.send_json({"run_id":rid,**job},202)
        if len(path)==3 and path[0]=="runs":
            rid=id_value(path[1]);action=path[2]
            if action=="cancel":
                fields(obj,[]);return self.send_json(r.cancel(rid))
            if action=="resume":
                fields(obj,[],["recover"]);return self.send_json(j.submit(lambda:r.execute(rid,resume=True,recover=obj.get("recover",False))),202)
            if action=="export":
                fields(obj,["format"]);return self.send_json(j.submit(lambda:r.export(rid,obj["format"])[0]),202)
        raise DomainError("route_missing","Unknown POST route")
    def dispatch(self,mutation):
        try:self.route(mutation)
        except (BrokenPipeError,ConnectionResetError,TimeoutError):pass
        except DomainError as exc:
            code=403 if exc.code in {"host","origin","csrf"} else (404 if exc.code.endswith("_missing") else (409 if exc.code in {"stale_revision","run_state","busy"} else 400))
            self.send_json({"code":exc.code,"message":str(exc),"details":{},"request_id":new_id()},code)
        except (ValueError,TypeError,KeyError,OverflowError):
            self.send_json({"code":"request","message":"Invalid request parameters","details":{},"request_id":new_id()},400)
        except Exception:
            self.send_json({"code":"operation_error","message":"Local operation failed","details":{},"request_id":new_id()},500)
    def do_GET(self):self.dispatch(False)
    def do_POST(self):self.dispatch(True)

def serve(project,port=8765,additional=None):
    if type(port)!=int or not 1<=port<=65535:raise DomainError("port","Invalid port")
    with LabServer(project,port,additional) as server:
        print("AetherMolecule: "+server.origin,flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
