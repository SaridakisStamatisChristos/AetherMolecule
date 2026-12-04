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
