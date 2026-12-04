from __future__ import annotations
import numpy as np
from .domain import DomainError

def points(x):
    p = np.asarray(x, dtype=float)
    if p.ndim != 2 or p.shape[1] != 3 or not len(p) or not np.isfinite(p).all():
        raise DomainError("geometry", "Expected finite Nx3 coordinates")
    return p

def alignment(a,b,mapping=None):
    """Align A onto B using an explicitly ordered correspondence; proper rotations only."""
    a,b=points(a),points(b)
    if mapping is not None:
        if len(mapping)!=len(a) or len(set(mapping))!=len(mapping) or any(type(i)!=int or not 0<=i<len(b) for i in mapping):
            raise DomainError("mapping","Invalid atom correspondence")
        b=b[mapping]
    if a.shape!=b.shape:
        raise DomainError("mapping","Coordinate counts differ")
    x,y=a-a.mean(0),b-b.mean(0)
    if min(np.linalg.matrix_rank(x),np.linalg.matrix_rank(y))<2:
        raise DomainError("degenerate","Alignment rank below two")
    u,_,vt=np.linalg.svd(x.T@y)
    correction=np.eye(3)
    correction[-1,-1]=1 if np.linalg.det(u@vt)>0 else -1
    r=u@correction@vt
    t=b.mean(0)-a.mean(0)@r
    aligned=a@r+t
    return {"rmsd":float(np.sqrt(np.mean(np.sum((aligned-b)**2,axis=1)))),
            "rotation":r.tolist(),"translation":t.tolist(),"determinant":float(np.linalg.det(r)),
            "aligned":aligned.tolist(),"unit":"angstrom","mapping":list(mapping) if mapping is not None else list(range(len(a)))}

def rmsd(a,b,mapping=None):
    return alignment(a,b,mapping)["rmsd"]

def distance(a,b):
    p=points([a,b])
    return float(np.linalg.norm(p[0]-p[1]))

def angle(a,b,c):
    p=points([a,b,c]); x,y=p[0]-p[1],p[2]-p[1]
    n=np.linalg.norm(x)*np.linalg.norm(y)
    if n==0:
        raise DomainError("degenerate","Zero-length angle arm")
    return float(np.degrees(np.arccos(np.clip(x@y/n,-1,1))))

def dihedral(a,b,c,d):
    p=points([a,b,c,d]); b0=p[0]-p[1]; b1=p[2]-p[1]; b2=p[3]-p[2]
    n=np.linalg.norm(b1)
    if n==0:
        raise DomainError("degenerate","Zero central bond")
    axis=b1/n
    v=b0-(b0@axis)*axis; w=b2-(b2@axis)*axis
    if np.linalg.norm(v)<1e-12 or np.linalg.norm(w)<1e-12:
        raise DomainError("degenerate","Undefined collinear dihedral")
    return float(np.degrees(np.arctan2(np.cross(axis,v)@w,v@w)))
