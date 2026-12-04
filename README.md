# AetherMolecule
Local-first educational molecular informatics laboratory. **Foundation branch; not v1.0 or a verified release.**

Current implementation: bounded chemistry worker, RDKit graph identity, descriptor catalogue, binary Morgan fingerprints, exact rational Tanimoto and threshold grouping, SMARTS, seeded ETKDG conformers, numerical geometry, SQLite records and immutable source blobs, revision checkout, CLI and backup verification.

## Install
Windows (PowerShell): `powershell -ExecutionPolicy Bypass -File scripts/install.ps1`
Ubuntu: `bash scripts/install.sh`
Or use a Python 3.11/3.12 virtual environment and `python -m pip install .`.

## Initial teaching collection
```sh
aethermolecule doctor
aethermolecule init "my lab"
aethermolecule import "my lab" examples/intro/teaching.csv
aethermolecule list "my lab"
aethermolecule verify "my lab"
aethermolecule backup "my lab" "my lab backup"
```
Use an ID returned by list for inspect, descriptors, fingerprint, similar or conformers. All result output is JSON. Import exits 4 on mixed errors. The search command is limited to the selected first page. Graph keys are versioned representation identifiers, not universal chemical identity. The force-field results are computed estimates, not measured structures or safety evidence.

See docs/adr/0001-stack.md and docs/verification/status.md for actual evidence and release gaps. No external runtime requests. No drug design, synthesis instructions or target-specific workflows. G–L remain deferred.
