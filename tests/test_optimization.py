import math
import numpy as np
import pytest
from aethermolecule.chem import conformers
from aethermolecule.domain import DomainError,digest,canonical_json
from aethermolecule.geometry import angle,dihedral

@pytest.mark.parametrize("method",["MMFF94","MMFF94s","UFF"])
def test_real_optimization_provenance(method):
    r=conformers("CCCC","fixture",1729,count=1,force_field=method,max_iterations=1)
    c=r["conformers"][0]
    assert c["force_field"]==method and c["energy_unit"]=="kcal/mol"
    assert c["status"] in {"converged","nonconverged"}
    assert c["status"]==("converged" if c["convergence"]==0 else "nonconverged")
    assert math.isfinite(c["initial_energy"]) and math.isfinite(c["energy"])
    assert np.isfinite(np.array(c["coordinates"])).all()
    assert c["initial_coordinate_digest"]==digest(canonical_json(c["initial_coordinates"]).encode())
    assert len(c["initial_coordinates"])==len(c["coordinates"])==len(r["atom_map"])
    unoptimized=conformers("CCCC","fixture",1729,count=1)
    assert np.allclose(c["initial_coordinates"],unoptimized["conformers"][0]["coordinates"],atol=1e-8)
    assert unoptimized["conformers"][0]["initial_energy"] is None

def test_unsupported_force_field_is_not_substituted():
    with pytest.raises(DomainError,match="MMFF parameters unavailable"):
        conformers("[He]","fixture",1729,count=1,force_field="MMFF94")
    with pytest.raises(DomainError,match="interfragment"):
        conformers("[Na+].[Cl-]","fixture",1729,count=1)

def test_geometry_oracles():
    assert angle([1,0,0],[0,0,0],[0,1,0])==pytest.approx(90)
    assert abs(dihedral([0,1,0],[0,0,0],[1,0,0],[1,0,1]))==pytest.approx(90)
