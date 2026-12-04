import itertools
from fractions import Fraction
import numpy as np
import pytest
from aethermolecule import chem
from aethermolecule.domain import DomainError,Fingerprint
from aethermolecule.analytics import score,exact_search,clusters
from aethermolecule.geometry import rmsd,distance,angle,dihedral

def fp(s, profile="p"):
    return Fingerprint(profile,"v",sum(1<<i for i in s).to_bytes(256,"little").hex())

def test_identity():
    assert chem.identity("CCO")["graph_key"]==chem.identity("OCC")["graph_key"]
    for a,b in [("C","[13CH4]"),("N","[NH4+]"),("F[C@H](Cl)Br","F[C@@H](Cl)Br")]:
        assert chem.identity(a)["graph_key"]!=chem.identity(b)["graph_key"]
    for x in ("","C(C)(C)(C)(C)C"):
        with pytest.raises(DomainError):
            chem.identity(x)

def test_descriptors():
    d={r["name"]:r["value"] for r in chem.descriptor_values("CCO","r")}
    assert d["formula"]=="C2H6O"
    assert d["formal_charge"]==0 and d["heavy_atoms"]==3
    assert abs(d["exact_mass"]-(2*12+6*1.00782503223+15.99491461957))<1e-6
    assert d["average_mass"]!=d["exact_mass"]

def test_exhaustive_set_oracle():
    sets=[{i for i in range(5) if n&(1<<i)} for n in range(32)]
    for a,b in itertools.product(sets,repeat=2):
        expected=Fraction(len(a&b),len(a|b)) if a|b else Fraction(1)
        assert score(fp(a),fp(b))==expected
    with pytest.raises(DomainError):
        score(fp({0}),fp({0},"other"))

def test_search_cluster():
    q=fp({0,1})
    rows=[("b","r2",fp({0})),("a","r1",fp({1})),("c","r3",fp({2}))]
    assert [r["record"] for r in exact_search(q,rows,"1/2",1)]==["a"]
    assert clusters([("A",fp({0})),("B",fp({0,1})),("C",fp({1}))],"1/2")==[["A","B","C"]]

def test_fingerprint_and_smarts():
    assert chem.fingerprint("CCO")==chem.fingerprint("OCC")
    assert chem.substructure("CCO","[#8]")["matches"]==[[2]]
    assert chem.substructure("CCO","[#7]")["matches"]==[]
    with pytest.raises(DomainError):
        chem.substructure("CCO","[")

def test_geometry():
    a=np.array([[0,0,0],[1,0,0],[0,2,0],[0,0,3]],float)
    r=np.array([[0,-1,0],[1,0,0],[0,0,1]])
    assert rmsd(a,a@r+7)<1e-10
    assert rmsd(a,a*np.array([-1,1,1]))>0.1
    assert distance([0,0,0],[3,4,0])==5
    assert angle([1,0,0],[0,0,0],[0,1,0])==90
    with pytest.raises(DomainError):
        dihedral([0,0,0],[1,0,0],[2,0,0],[3,0,0])

def test_conformer():
    a=chem.conformers("CCO","r",1729,2)
    b=chem.conformers("CCO","r",1729,2)
    assert a["actual"]>=1 and a["actual"]<=2
    assert a["atom_map"][:3]==[0,1,2]
    assert np.allclose(a["conformers"][0]["coordinates"],b["conformers"][0]["coordinates"],atol=1e-8)
    with pytest.raises(DomainError):
        chem.conformers("[Na+].[Cl-]","r",1)
