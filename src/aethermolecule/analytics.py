from __future__ import annotations
from fractions import Fraction
from .domain import DomainError, Fingerprint

def counts(a: Fingerprint, b: Fingerprint) -> tuple[int,int]:
    if (a.profile, a.version) != (b.profile, b.version):
        raise DomainError("incompatible_fingerprint", "Fingerprint profiles differ")
    return (a.bits & b.bits).bit_count(), (a.bits | b.bits).bit_count()

def score(a: Fingerprint, b: Fingerprint) -> Fraction:
    i,u = counts(a,b)
    return Fraction(i,u) if u else Fraction(1)

def exact_search(query: Fingerprint, rows: list[tuple[str,str,Fingerprint]], threshold: str = "0",
                 top: int = 20, offset: int = 0) -> list[dict]:
    cutoff = Fraction(threshold)
    if not 0 <= cutoff <= 1 or not 1 <= top <= 1000 or offset < 0:
        raise DomainError("limit", "Invalid search parameters")
    out = []
    for record, revision, fp in rows:
        i,u = counts(query,fp)
        s = Fraction(i,u) if u else Fraction(1)
        if s >= cutoff:
            out.append((s,record,revision,i,u))
    out.sort(key=lambda x: (-x[0],x[1]))
    return [dict(record=r, revision=v, similarity=float(s), intersection=i, union=u)
            for s,r,v,i,u in out[offset:offset+top]]

def clusters(rows: list[tuple[str,Fingerprint]], cutoff: str) -> list[list[str]]:
    d = Fraction(cutoff)
    if len(rows)>2000 or not 0<=d<=1 or len({r for r,_ in rows}) != len(rows):
        raise DomainError("limit", "Invalid clustering input")
    rows = sorted(rows)
    parent = list(range(len(rows)))
    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i,(_,a) in enumerate(rows):
        for j in range(i):
            if 1-score(a,rows[j][1]) <= d:
                x,y = root(i),root(j)
                if x!=y:
                    parent[max(x,y)] = min(x,y)
    groups = {}
    for i,(r,_) in enumerate(rows):
        groups.setdefault(root(i),[]).append(r)
    return sorted(groups.values())

def collection_analysis(data,invalid,cutoff):
    """Exact Tanimoto matrix and connected-component groups, with finite missing-aware statistics."""
    import math
    import statistics
    import numpy as np
    if len(data)+invalid>2000:raise DomainError("limit","Exact matrix cap is 2000")
    if len({x["record"] for x in data})!=len(data):raise DomainError("record","Duplicate record identifiers")
    data=sorted(data,key=lambda x:x["record"])
    fps=[Fingerprint(x["fingerprint"]["profile"],x["fingerprint"]["version"],x["fingerprint"]["hex_bits"]) for x in data]
    ids=[x["record"] for x in data];index={x:i for i,x in enumerate(ids)}
    matrix=[[0.0]*len(data) for _ in data];pair_sum=0.0;pair_count=0
    for i,a in enumerate(fps):
        matrix[i][i]=1.0
        for j in range(i):
            v=float(score(a,fps[j]));matrix[i][j]=matrix[j][i]=v;pair_sum+=1-v;pair_count+=1
    groups=clusters(list(zip(ids,fps)),cutoff);group_stats=[]
    for group in groups:
        v=[matrix[index[a]][index[b]] for i,a in enumerate(group) for b in group[:i]]
        group_stats.append({"members":group,"pairs":len(v),"mean_similarity":statistics.fmean(v) if v else None,
                            "min_similarity":min(v) if v else None,"max_similarity":max(v) if v else None})
    columns={}
    for row in data:
        for d in row["descriptors"]:
            if d["name"]=="formula":continue
            columns.setdefault(d["name"],{"unit":d["unit"],"values":{}})
            v=d["value"]
            if d["status"]=="ok" and type(v) in (int,float) and math.isfinite(v):
                columns[d["name"]]["values"][row["record"]]=v
    summaries={}
    for name,col in sorted(columns.items()):
        values=list(col["values"].values());n=len(values)
        edges,counts_=[],[]
        if n:
            counts,edges_=np.histogram(values,bins=min(10,max(1,int(math.sqrt(n)))))
            edges=edges_.tolist();counts_=counts.tolist()
        summaries[name]={"unit":col["unit"],"count":n,"missing":len(data)-n,"mean":statistics.fmean(values) if n else None,
            "sample_variance":statistics.variance(values) if n>1 else None,
            "percentiles":{str(p):float(np.percentile(values,p,method="linear")) for p in (25,50,75)} if n else {},
            "histogram":{"edges":edges,"counts":counts_},"values":col["values"]}
    corr={}
    for i,(a,ac) in enumerate(sorted(columns.items())):
        for b,bc in list(sorted(columns.items()))[i:]:
            shared=sorted(set(ac["values"])&set(bc["values"]));x=[ac["values"][k] for k in shared];y=[bc["values"][k] for k in shared]
            v=statistics.correlation(x,y) if len(shared)>1 and len(set(x))>1 and len(set(y))>1 else None
            corr[a+" / "+b]={"n":len(shared),"pearson":v}
    return {"records":[{"record":r["record"],"revision":r["revision"]} for r in data],"invalid_records":invalid,"matrix":matrix,
            "fingerprint_profile":fps[0].profile if fps else None,"fingerprint_version":fps[0].version if fps else None,
            "clustering":{"method":"threshold_connected_components","distance_cutoff":str(cutoff),"groups":group_stats},
            "diversity":{"mode":"exact","pairs":pair_count,"mean_distance":pair_sum/pair_count if pair_count else None},
            "descriptors":summaries,"correlation":corr,"variance":"sample","percentile_method":"linear","missing_policy":"exclude per descriptor/pair"}
