# basic_v1 descriptor dictionary
| Field | Unit | Method |
|---|---|---|
| formula | none | RDKit CalcMolFormula |
| average_mass | Da | MolWt; isotope-aware average mass |
| exact_mass | Da | CalcExactMolWt |
| formal_charge | elementary charge | GetFormalCharge |
| heavy_atoms | count | GetNumHeavyAtoms |
| hbd / hba | count | NumHDonors / NumHAcceptors (Lipinski definitions) |
| tpsa | Å² | CalcTPSA (toolkit default) |
| estimated_logp | dimensionless | Crippen MolLogP estimate, not measurement |
| rotatable_bonds | count | CalcNumRotatableBonds.Strict |
| rings | count | CalcNumRings |
| fraction_csp3 | dimensionless | CalcFractionCSP3 |
| fragments | count | GetMolFrags |
Each computed row retains revision, RDKit version, method and parameter digest. Null with failed status differs from zero. The pinned fixture values in tests/test_release_contracts.py were obtained independently from direct RDKit 2025.09.4 calls, while isotope/formula mass oracles use element arithmetic. Toolkit differential results do not prove experimental validity.
