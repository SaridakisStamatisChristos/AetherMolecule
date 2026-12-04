"""Only module handling mutable RDKit objects."""
from __future__ import annotations
import math
import json
import base64
from .themes import THEMES, rgb
from rdkit import Chem, rdBase, DataStructs
from rdkit.Chem import AllChem, Crippen, Descriptors, Lipinski, rdMolDescriptors, rdFingerprintGenerator, rdDepictor
from rdkit.Chem.Draw import rdMolDraw2D
from .domain import DomainError, MAX_TEXT, MAX_HEAVY_ATOMS, MAX_ATOMS, POLICY, FP_PROFILE, graph_key, digest, canonical_json

VERSION = rdBase.rdkitVersion

def parse(text: str, fmt: str = "smiles"):
    if not isinstance(text, str) or not text.strip():
        raise DomainError("empty", "Empty molecular input")
    if fmt == "smiles":
        if len(text) > MAX_TEXT:
            raise DomainError("limit", "SMILES exceeds limit")
        p = Chem.SmilesParserParams()
        p.parseName = False
        p.allowCXSMILES = False
        p.removeHs = False
        m = Chem.MolFromSmiles(text.strip(), p)
    elif fmt == "mol":
        if len(text.encode("utf-8")) > 2 * 1024 * 1024:
            raise DomainError("limit", "MOL record exceeds limit")
        m = Chem.MolFromMolBlock(text, sanitize=True, removeHs=False, strictParsing=True)
    else:
        raise DomainError("format", "Unsupported graph format")
    if m is None or m.GetNumAtoms() == 0:
        raise DomainError("invalid_graph", "RDKit could not sanitize molecular graph")
    if m.GetNumHeavyAtoms() > MAX_HEAVY_ATOMS or m.GetNumAtoms() > MAX_ATOMS:
        raise DomainError("limit", "Graph exceeds atom limit")
    return m

def identity(text: str, fmt: str = "smiles", policy: str = POLICY) -> dict:
    m = parse(text, fmt)
    if policy not in {POLICY,"explicit_parent_view:v1"}:
        raise DomainError("policy", "Unknown identity policy")
    # Explicit H atoms and atom-map numbers are retained as representation features.
    s = Chem.MolToSmiles(m, canonical=True, isomericSmiles=True)
    c = parse(s)
    atoms = [{"index": a.GetIdx(), "element": a.GetSymbol(), "isotope": a.GetIsotope(),
              "charge": a.GetFormalCharge(), "explicit_h": a.GetNumExplicitHs(),
              "implicit_h": a.GetNumImplicitHs(), "aromatic": a.GetIsAromatic(),
              "radicals": a.GetNumRadicalElectrons(), "stereo": str(a.GetChiralTag()),
              "atom_map": a.GetAtomMapNum()} for a in c.GetAtoms()]
    bonds = [{"a": b.GetBeginAtomIdx(), "b": b.GetEndAtomIdx(), "type": str(b.GetBondType()),
              "aromatic": b.GetIsAromatic(), "stereo": str(b.GetStereo()),
              "stereo_atoms": list(b.GetStereoAtoms())} for b in c.GetBonds()]
    return {"smiles": s, "graph_key": graph_key(s, policy, VERSION), "policy": policy,
            "rdkit": VERSION, "sanitized": True, "atoms": atoms, "bonds": bonds,
            "fragments": len(Chem.GetMolFrags(c))}

def descriptor_values(smiles: str, revision: str) -> list[dict]:
    m = parse(smiles)
    registry = [
        ("formula", "", "CalcMolFormula", lambda: rdMolDescriptors.CalcMolFormula(m)),
        ("average_mass", "Da", "MolWt", lambda: Descriptors.MolWt(m)),
        ("exact_mass", "Da", "CalcExactMolWt", lambda: rdMolDescriptors.CalcExactMolWt(m)),
        ("formal_charge", "e", "GetFormalCharge", lambda: Chem.GetFormalCharge(m)),
        ("heavy_atoms", "count", "GetNumHeavyAtoms", m.GetNumHeavyAtoms),
        ("hbd", "count", "NumHDonors", lambda: Lipinski.NumHDonors(m)),
        ("hba", "count", "NumHAcceptors", lambda: Lipinski.NumHAcceptors(m)),
        ("tpsa", "angstrom^2", "CalcTPSA", lambda: rdMolDescriptors.CalcTPSA(m)),
        ("estimated_logp", "1", "Crippen.MolLogP", lambda: Crippen.MolLogP(m)),
        ("rotatable_bonds", "count", "CalcNumRotatableBonds.Strict", lambda: rdMolDescriptors.CalcNumRotatableBonds(m, rdMolDescriptors.NumRotatableBondsOptions.Strict)),
        ("rings", "count", "CalcNumRings", lambda: rdMolDescriptors.CalcNumRings(m)),
        ("fraction_csp3", "1", "CalcFractionCSP3", lambda: rdMolDescriptors.CalcFractionCSP3(m)),
        ("fragments", "count", "GetMolFrags", lambda: len(Chem.GetMolFrags(m))),
    ]
    rows = []
    for name, unit, method, fn in registry:
        status = "ok"
        try:
            value = fn()
            if isinstance(value, float) and not math.isfinite(value):
                raise ValueError("nonfinite")
        except (RuntimeError, ValueError, OverflowError):
            value, status = None, "failed"
        rows.append(dict(name=name, unit=unit, value=value, status=status,
                         method=method, version=VERSION, revision=revision,
                         parameter_digest=digest(canonical_json({"registry": "basic_v1", "method": method}).encode())))
    return rows

def fingerprint(smiles: str) -> dict:
    m = parse(smiles)
    gen = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048, includeChirality=True,
                                                     useBondTypes=True, countSimulation=False)
    fp = gen.GetFingerprint(m)
    bits = bytearray(256)
    for i in fp.GetOnBits():
        bits[i // 8] |= 1 << (i % 8)
    return dict(profile=FP_PROFILE, version=VERSION, hex_bits=bits.hex(), digest=digest(bytes(bits)), active=fp.GetNumOnBits())

def substructure(smiles: str, query: str, chiral: bool = True, max_matches: int = 100) -> dict:
    if not isinstance(query, str) or not query or len(query) > MAX_TEXT or not 1 <= max_matches <= 1000:
        raise DomainError("invalid_query", "Invalid SMARTS or match limit")
    q = Chem.MolFromSmarts(query)
    if q is None or not 1 <= q.GetNumAtoms() <= 128:
        raise DomainError("invalid_query", "Invalid or excessive SMARTS")
    m = parse(smiles)
    matches = m.GetSubstructMatches(q, useChirality=chiral, maxMatches=max_matches+1)
    return {"matches": [list(x) for x in matches[:max_matches]], "complete": len(matches) <= max_matches,
            "chiral": chiral, "query": query, "version": VERSION}

def draw_2d(smiles: str, highlights: list[int] | None = None, width: int = 640, height: int = 420,
            theme: str = "laboratory", labels: bool = False, fmt: str = "svg") -> str:
    if type(width)!=int or type(height)!=int or not 64 <= width <= 2400 or not 64 <= height <= 2400:
        raise DomainError("limit", "Depiction size outside limits")
    if theme not in THEMES or fmt not in {"svg","png"}:
        raise DomainError("theme","Invalid theme or format")
    m = parse(smiles)
    rdDepictor.Compute2DCoords(m)
    atoms = highlights or []
    if any(type(i)!=int or i < 0 or i >= m.GetNumAtoms() for i in atoms):
        raise DomainError("atom_mapping", "Invalid highlighted atom index")
    drawer = rdMolDraw2D.MolDraw2DSVG(width,height) if fmt=="svg" else rdMolDraw2D.MolDraw2DCairo(width,height)
    t=THEMES[theme];options=drawer.drawOptions()
    options.setBackgroundColour(rgb(t["background"]))
    options.setSymbolColour(rgb(t["foreground"]))
    options.setLegendColour(rgb(t["foreground"]))
    options.setAnnotationColour(rgb(t["foreground"]))
    options.setAtomNoteColour(rgb(t["foreground"]))
    options.setBondNoteColour(rgb(t["foreground"]))
    options.setHighlightColour(rgb(t["accent"]))
    options.setAtomPalette({i:rgb(t["elements"].get(Chem.GetPeriodicTable().GetElementSymbol(i),t["foreground"])) for i in range(1,119)})
    options.addAtomIndices=labels
    drawer.DrawMolecule(m, highlightAtoms=atoms)
    drawer.FinishDrawing()
    result=drawer.GetDrawingText()
    return result if fmt=="svg" else base64.b64encode(result).decode("ascii")

def depiction(smiles: str, highlights: list[int] | None = None, width: int = 640, height: int = 420,
              theme: str = "laboratory", labels: bool = False) -> str:
    return draw_2d(smiles,highlights,width,height,theme,labels)

def edit_graph(smiles: str, operations: list[dict]) -> dict:
    if not isinstance(operations,list) or not 1<=len(operations)<=32:
        raise DomainError("edit","Invalid edit operation count")
    source=parse(smiles);m=Chem.RWMol(source)
    for a in m.GetAtoms():a.SetIntProp("_amolOriginalIndex",a.GetIdx())
    elements={"H","B","C","N","O","F","P","S","Cl","Br","I"}
    bondtypes={"single":Chem.BondType.SINGLE,"double":Chem.BondType.DOUBLE,"triple":Chem.BondType.TRIPLE}
    def atom(i):
        if type(i)!=int or not 0<=i<m.GetNumAtoms():raise DomainError("atom_mapping","Unknown atom index")
        return m.GetAtomWithIdx(i)
    for op in operations:
        if not isinstance(op,dict):raise DomainError("edit","Operation must be an object")
        k=op.get("kind")
        if k in {"add_atom","set_atom"}:
            fields={"kind","element","charge"}|({"index"} if k=="set_atom" else set())
            if set(op)!=fields or op["element"] not in elements or type(op["charge"])!=int or not -3<=op["charge"]<=3:
                raise DomainError("edit","Unsupported element, charge or fields")
            if k=="add_atom":
                a=Chem.Atom(op["element"]);a.SetFormalCharge(op["charge"]);m.AddAtom(a)
            else:
                a=atom(op["index"])
                a.SetAtomicNum(Chem.GetPeriodicTable().GetAtomicNumber(op["element"]));a.SetFormalCharge(op["charge"])
        elif k=="delete_atom":
            if set(op)!={"kind","index"}:raise DomainError("edit","Invalid delete fields")
            atom(op["index"]);m.RemoveAtom(op["index"])
        elif k in {"add_bond","set_bond","delete_bond"}:
            fields={"kind","a","b"}|({"bond"} if k!="delete_bond" else set())
            if set(op)!=fields:raise DomainError("edit","Invalid bond fields")
            a,b=op["a"],op["b"];atom(a);atom(b)
            if a==b:raise DomainError("edit","Self-bond is invalid")
            old=m.GetBondBetweenAtoms(a,b)
            if k=="add_bond":
                if old is not None or op["bond"] not in bondtypes:raise DomainError("edit","Invalid new bond")
                m.AddBond(a,b,bondtypes[op["bond"]])
            elif k=="set_bond":
                if old is None or old.GetIsAromatic() or op["bond"] not in bondtypes:raise DomainError("edit","Cannot change this bond")
                old.SetBondType(bondtypes[op["bond"]])
            else:
                if old is None:raise DomainError("edit","Unknown bond")
                m.RemoveBond(a,b)
        else:raise DomainError("edit","Unknown edit operation")
        if m.GetNumAtoms()>MAX_ATOMS or m.GetNumHeavyAtoms()>MAX_HEAVY_ATOMS:raise DomainError("limit","Graph exceeds atom limit")
    if m.GetNumAtoms()==0:raise DomainError("empty","Edit removed all atoms")
    try:
        Chem.SanitizeMol(m)
        Chem.AssignStereochemistry(m,cleanIt=True,force=True)
        s=Chem.MolToSmiles(m,canonical=True,isomericSmiles=True)
        result=identity(s)
    except (ValueError,RuntimeError) as exc:
        raise DomainError("invalid_graph","Edited graph cannot be sanitized") from exc
    mapping=None
    try:
        order=json.loads(m.GetProp("_smilesAtomOutputOrder"))
        if sorted(order)==list(range(m.GetNumAtoms())) and len(order)==len(result["atoms"]):
            mapped=[]
            for new,old in enumerate(order):
                a=m.GetAtomWithIdx(old);b=result["atoms"][new]
                if (a.GetSymbol(),a.GetIsotope(),a.GetFormalCharge(),a.GetAtomMapNum())!=(b["element"],b["isotope"],b["charge"],b["atom_map"]):break
                mapped.append(a.GetIntProp("_amolOriginalIndex") if a.HasProp("_amolOriginalIndex") else None)
            if len(mapped)==len(order):
                # Validate full edited connectivity in output order, not merely element labels.
                inverse={old:new for new,old in enumerate(order)}
                observed={(*sorted((inverse[b.GetBeginAtomIdx()],inverse[b.GetEndAtomIdx()])),str(b.GetBondType()),b.GetIsAromatic()) for b in m.GetBonds()}
                expected={(*sorted((b["a"],b["b"])),b["type"],b["aromatic"]) for b in result["bonds"]}
                if observed==expected and result["smiles"]==s:
                    mapping=mapped
    except (KeyError,ValueError,RuntimeError):pass
    warnings=["Atom indices are revision-scoped; previous conformers are not transferred."]
    if any(a.GetChiralTag()!=Chem.ChiralType.CHI_UNSPECIFIED for a in source.GetAtoms()) or any(b.GetStereo()!=Chem.BondStereo.STEREONONE for b in source.GetBonds()):
        warnings.append("Review stereochemical changes after editing; sanitization can remove no-longer-valid stereo assignments.")
    if Chem.GetFormalCharge(source)!=sum(a["charge"] for a in result["atoms"]):warnings.append("Formal charge changed.")
    if mapping is None:warnings.append("Atom correspondence was not verified.")
    return {"graph":result,"mapping":mapping,"warnings":warnings}

def conformers(smiles: str, revision: str, root_seed: int, count: int = 4,
               force_field: str = "none", max_iterations: int = 200) -> dict:
    if not 1 <= count <= 32 or not 1 <= max_iterations <= 2000 or not 0 <= root_seed < 2**63:
        raise DomainError("limit", "Invalid conformer parameters")
    if force_field not in {"none", "MMFF94", "MMFF94s", "UFF"}:
        raise DomainError("force_field", "Unknown force field")
    m = parse(smiles)
    if len(Chem.GetMolFrags(m)) != 1:
        raise DomainError("disconnected", "No interfragment geometry is inferred")
    base_count = m.GetNumAtoms()
    h = Chem.AddHs(m)
    if h.GetNumAtoms() > MAX_ATOMS:
        raise DomainError("limit", "Hydrogen-added graph exceeds limit")
    seed = int(digest(canonical_json([root_seed, revision]).encode())[:16], 16) % (2**31-1)
    p = AllChem.ETKDGv3()
    p.randomSeed = seed
    p.numThreads = 1
    p.maxIterations = 100
    p.pruneRmsThresh = 0.1
    if force_field.startswith("MMFF") and not AllChem.MMFFHasAllMoleculeParams(h):
        raise DomainError("unsupported_force_field", "MMFF parameters unavailable")
    if force_field == "UFF" and not AllChem.UFFHasAllMoleculeParams(h):
        raise DomainError("unsupported_force_field", "UFF parameters unavailable")
    ids = list(AllChem.EmbedMultipleConfs(h, numConfs=count, params=p))
    if not ids:
        raise DomainError("embedding_failed", "No conformers generated")
    rows = []
    for cid in ids:
        code, energy, initial_energy = None, None, None
        initial=h.GetConformer(cid).GetPositions().tolist()
        if force_field != "none":
            if force_field == "UFF":
                ff = AllChem.UFFGetMoleculeForceField(h, confId=cid)
            else:
                props = AllChem.MMFFGetMoleculeProperties(h, mmffVariant=force_field)
                ff = AllChem.MMFFGetMoleculeForceField(h, props, confId=cid)
            if ff is None:raise DomainError("unsupported_force_field","Force field construction failed")
            initial_energy=float(ff.CalcEnergy())
            if not math.isfinite(initial_energy):raise DomainError("nonfinite","Invalid initial energy")
            code = ff.Minimize(maxIts=max_iterations)
            energy = float(ff.CalcEnergy())
        coords = h.GetConformer(cid).GetPositions().tolist()
        if not all(math.isfinite(x) for row in coords for x in row) or (energy is not None and not math.isfinite(energy)):
            raise DomainError("nonfinite", "Invalid computed geometry")
        cd = digest(canonical_json(coords).encode())
        rows.append(dict(id=digest(canonical_json([revision, seed, int(cid), cd, force_field]).encode()),
                         revision=revision, coordinates=coords, coordinate_digest=cd, unit="angstrom",
                         initial_coordinates=initial, initial_coordinate_digest=digest(canonical_json(initial).encode()),
                         force_field=force_field, initial_energy=initial_energy, energy=energy, energy_unit="kcal/mol" if energy is not None else None,
                         convergence=code, status="unoptimized" if code is None else ("converged" if code==0 else "nonconverged")))
    return dict(revision=revision, version=VERSION, method="ETKDGv3", seed=seed, root_seed=root_seed,
                threads=1, attempts=100, prune_rmsd=0.1, requested=count, actual=len(rows),
                hydrogen_policy="AddHs", max_iterations=max_iterations,
                atom_map=[i if i < base_count else None for i in range(h.GetNumAtoms())],
                elements=[a.GetSymbol() for a in h.GetAtoms()],
                bonds=[[b.GetBeginAtomIdx(), b.GetEndAtomIdx()] for b in h.GetBonds()], conformers=rows)

def sdf_block(smiles: str, coordinates: list[list[float]] | None = None) -> str:
    """Serialize a graph; supplied conformer uses AddHs ordering and angstrom units."""
    m=parse(smiles)
    if coordinates is not None:
        m=Chem.AddHs(m)
        if len(coordinates)!=m.GetNumAtoms() or any(len(row)!=3 or any(not math.isfinite(x) for x in row) for row in coordinates):
            raise DomainError("geometry","Coordinate and graph atom count mismatch")
        conf=Chem.Conformer(m.GetNumAtoms())
        conf.Set3D(True)
        for i,row in enumerate(coordinates):
            conf.SetAtomPosition(i,tuple(float(x) for x in row))
        m.AddConformer(conf,assignId=True)
    else:
        rdDepictor.Compute2DCoords(m)
    return Chem.MolToMolBlock(m,forceV3000=True)

def validate_query(query: str) -> dict:
    if not isinstance(query,str) or not query or len(query)>MAX_TEXT:
        raise DomainError("invalid_query","Invalid or excessive SMARTS")
    q=Chem.MolFromSmarts(query)
    if q is None or not 1<=q.GetNumAtoms()<=128:
        raise DomainError("invalid_query","Invalid or excessive SMARTS")
    return {"valid":True,"atoms":q.GetNumAtoms(),"version":VERSION}

def parent_view(smiles: str, fragment: int) -> dict:
    m=parse(smiles);mapping=[]
    parts=Chem.GetMolFrags(m,asMols=True,sanitizeFrags=True,fragsMolAtomMapping=mapping)
    if type(fragment)!=int or not 0<=fragment<len(parts):
        raise DomainError("fragment","Unknown explicit fragment index")
    s=Chem.MolToSmiles(parts[fragment],canonical=True,isomericSmiles=True)
    return {"graph":identity(s,policy="explicit_parent_view:v1"),"transformation":{"kind":"explicit_fragment_selection","selected":fragment,
            "fragments":[Chem.MolToSmiles(p,canonical=True,isomericSmiles=True) for p in parts],"selected_source_indices":list(mapping[fragment]),
            "source_graph":identity(smiles)["graph_key"],"neutralized":False,"stereo_removed_by_policy":False}}

def batch_items(operation: str, items: list[dict]) -> list[dict]:
    allowed={"identity":identity,"descriptors":descriptor_values,"fingerprint":fingerprint}
    if operation not in allowed or not isinstance(items,list) or not 1<=len(items)<=64:
        raise DomainError("batch","Unsupported bounded batch")
    result=[]
    for args in items:
        try:
            if not isinstance(args,dict):raise DomainError("batch","Invalid item")
            result.append({"ok":True,"result":allowed[operation](**args)})
        except DomainError as exc:
            result.append({"ok":False,"code":exc.code,"message":str(exc)})
        except (RuntimeError,ValueError,TypeError,OverflowError):
            result.append({"ok":False,"code":"operation_error","message":"Chemistry operation failed"})
    return result
