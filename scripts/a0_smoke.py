"""Actual dependency and ethanol smoke; produces evidence in selected folder."""
import hashlib
import importlib.metadata as md
import json
import platform
import sys
from pathlib import Path
from rdkit import Chem, rdBase
from rdkit.Chem import AllChem, Draw, rdFingerprintGenerator, rdMolDescriptors

def main():
    out = Path(sys.argv[1] if len(sys.argv)>1 else "evidence/a0")
    out.mkdir(parents=True, exist_ok=True)
    m = Chem.MolFromSmiles("CCO")
    assert rdMolDescriptors.CalcMolFormula(m) == "C2H6O"
    fp = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048, includeChirality=True).GetFingerprint(m)
    assert fp.GetNumBits()==2048 and fp.GetNumOnBits()==6
    h=Chem.AddHs(m)
    p=AllChem.ETKDGv3();p.randomSeed=1729;p.numThreads=1
    assert AllChem.EmbedMolecule(h,p)==0
    assert h.GetNumAtoms()==9
    Draw.MolToFile(m,str(out/"ethanol.png"))
    with Chem.SDWriter(str(out/"ethanol.sdf")) as writer:
        writer.write(h)
    back=next(iter(Chem.SDMolSupplier(str(out/"ethanol.sdf"),removeHs=False)))
    assert Chem.MolToSmiles(Chem.RemoveHs(back))=="CCO"
    licenses={}
    for name in ("rdkit","numpy","Pillow"):
        d=md.distribution(name)
        paths=[p for p in d.files or [] if "license" in str(p).lower() and d.locate_file(p).is_file()]
        assert paths
        licenses[name]={"version":d.version,"requirements":d.requires,"license_files":{str(p):hashlib.sha256(d.locate_file(p).read_bytes()).hexdigest() for p in paths}}
    from aethermolecule.services import chemistry
    import os
    worker=chemistry("resource_status")
    if os.environ.get("AMOL_REQUIRE_HARD_MEMORY")=="1":
        assert worker["mode"] in {"hard_address_space","hard_windows_job"},worker
    assert chemistry("identity",text="CCO")["smiles"]=="CCO"
    report={"worker_memory":worker,"python":sys.version,"platform":platform.platform(),"rdkit":rdBase.rdkitVersion,
            "formula":"C2H6O","fingerprint_bits":6,"embedding":0,"atoms":9,"sdf_roundtrip":True,
            "licenses":licenses,"artifacts":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.glob("ethanol.*")}}
    (out/"smoke.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))

if __name__=="__main__":
    main()
