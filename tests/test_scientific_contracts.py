import json
import random
import sqlite3
import subprocess
import sys
from fractions import Fraction
import pytest
from rdkit import Chem
from aethermolecule import chem
from aethermolecule.domain import DomainError,Fingerprint,digest
from aethermolecule.analytics import exact_search,clusters
from aethermolecule.store import Project

@pytest.mark.parametrize("s,formula,charge,mass",[
    ("O","H2O",0,18.010564684),
    ("CCO","C2H6O",0,46.041864812),
    ("c1ccccc1","C6H6",0,78.046950192),
    ("CC(=O)O","C2H4O2",0,60.021129368),
    ("[13CH4]","CH4",0,17.034654968),
    ("[Na+].[Cl-]","ClNa",0,57.95862196),
    ("[NH4+]","H4N+",1,18.033825548)
])
def test_manual_formula_mass(s,formula,charge,mass):
    d={x["name"]:x for x in chem.descriptor_values(s,"fixture")}
    assert d["formula"]["value"]==formula
    assert d["formal_charge"]["value"]==charge
    assert d["exact_mass"]["value"]==pytest.approx(mass,abs=2e-6)
    assert all(x["revision"]=="fixture" and x["parameter_digest"] for x in d.values())

@pytest.mark.parametrize("s",["F[C@H](Cl)Br","F[C@@H](Cl)Br","F/C=C/F","F/C=C\\F","[13CH4]","[Na+].[Cl-]","[NH4+]","[CH3:7][OH:8]"])
def test_mol_graph_roundtrip_and_permutation(s):
    original=chem.identity(s)
    block=chem.sdf_block(s)
    assert chem.identity(block,"mol")["graph_key"]==original["graph_key"]
    m=Chem.MolFromSmiles(s)
    other=Chem.MolToSmiles(Chem.RenumberAtoms(m,list(reversed(range(m.GetNumAtoms())))),canonical=False,isomericSmiles=True)
    assert chem.identity(other)["graph_key"]==original["graph_key"]

def test_stereo_and_match_limits():
    a="F[C@H](Cl)Br";b="F[C@@H](Cl)Br"
    assert chem.identity(a)["graph_key"]!=chem.identity(b)["graph_key"]
    assert chem.substructure(a,a,chiral=True)["matches"]
    assert not chem.substructure(b,a,chiral=True)["matches"]
    assert chem.substructure(b,a,chiral=False)["matches"]
    result=chem.substructure("CCCC","C",max_matches=1)
    assert len(result["matches"])==1 and not result["complete"]

def test_random_set_oracles():
    rng=random.Random(42)
    sets=[{i for i in range(32) if rng.random()<.3} for _ in range(36)]+[set(),set()]
    ids=[f"{i:04d}" for i in range(len(sets))]
    def fp(s):return Fingerprint("profile","v",sum(1<<i for i in s).to_bytes(256,"little").hex())
    def score(a,b):return Fraction(len(a&b),len(a|b)) if a|b else Fraction(1)
    rows=[(id,"revision",fp(s)) for id,s in zip(ids,sets)]
    expected=sorted([(score(sets[0],s),id) for id,s in zip(ids,sets) if score(sets[0],s)>=Fraction(1,4)],key=lambda x:(-x[0],x[1]))
    rng.shuffle(rows)
    got=exact_search(fp(sets[0]),rows,"1/4",3,1)
    assert [r["record"] for r in got]==[id for _,id in expected[1:4]]
    remaining=set(range(len(sets)));groups=[]
    while remaining:
        stack=[min(remaining)];seen=set()
        while stack:
            i=stack.pop()
            if i in seen:continue
            seen.add(i)
            stack.extend(j for j in remaining-seen if 1-score(sets[i],sets[j])<=Fraction(3,4))
        remaining-=seen;groups.append(sorted(ids[i] for i in seen))
    assert clusters([(id,f) for id,_,f in rows],"3/4")==sorted(groups)

def test_fault_rollback_and_source_spans(tmp_path):
    p=Project(tmp_path/"lab α space",create=True)
    raw=b"smiles,name\nCCO,ethanol\n"
    with p.transaction() as c:
        c.execute("CREATE TRIGGER reject_input BEFORE INSERT ON records BEGIN SELECT RAISE(ABORT,'injected failure'); END")
    with pytest.raises(sqlite3.IntegrityError):p.import_bytes(raw,"csv")
    assert p.list()==[] and p.verify()["ok"]
    assert p.blob_path(digest(raw)).read_bytes()==raw # orphan is safe; no committed dangling reference
    with p.transaction() as c:c.execute("DROP TRIGGER reject_input")
    r=p.import_bytes(raw,"csv")["records"][0]
    change=[{"kind":"set_atom","index":2,"element":"N","charge":0}]
    edited=p.edit_operations(r["id"],r["revision"],change)
    assert edited["edit_mapping"]==[0,1,2]
    assert p.inspect(r["id"])["graph"]["edit_provenance"]["source_revision"]==r["revision"]
    assert p.inspect(r["id"],r["revision"])["graph"]["smiles"]=="CCO"
    with pytest.raises(DomainError):p.import_bytes(b"smiles,name\n\"CCO,unterminated","csv")
    assert len(p.list())==1
    bad=p.import_bytes(b"junk mol\n$$$$\nunfinished","sdf")
    assert bad["invalid"]==2
    assert all(x["error"] for x in bad["records"])

def test_cli_search_sdk_parity(tmp_path):
    p=Project(tmp_path/"lab α space",create=True)
    p.import_bytes(b"CCO first\nO second\nCC third\n","smiles")
    first=p.substructure_page("O",limit=2)
    assert first["next_offset"]==2
    last=p.substructure_page("O",limit=2,offset=2)
    assert last["next_offset"] is None
    assert len({x["record"] for x in first["items"]+last["items"]})==3
    result=subprocess.run([sys.executable,"-m","aethermolecule.cli","search",str(p.root),"--smarts","O","--limit","2"],capture_output=True,check=True)
    assert json.loads(result.stdout)==first
