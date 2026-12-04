# Dependency notices (initial inventory, not redistribution clearance)
- RDKit toolkit: BSD-3-Clause; installed rdkit/license.txt SHA256 daeb8d194502cbcf34c05c39541a0d02be65bc9bada5b891c1974cd24e9fca30. https://github.com/rdkit/rdkit
- RDKit Python wheel packaging: MIT, Christopher Kuenneth 2022; installed dist-info/LICENSE.md SHA256 e39092217179a1f07b086c349ef4e2ef3e816742c7643dce5351e2e3b88df9d6. https://github.com/kuelumbus/rdkit-pypi
- NumPy BSD-3-Clause and bundled notices (OpenBLAS, LAPACK, GCC runtime exceptions, etc.); installed license SHA256 2046a3130e50b11c01659b3a0d963e6ae0b7436ff8e89cbcfd9e87bc6112d595. https://github.com/numpy/numpy
- Pillow MIT-CMU plus bundled libraries; installed full license recorded by A0 smoke. See installed full license and https://github.com/python-pillow/Pillow .
Do not redistribute bundled wheels or optional encoders until platform-specific notices are checked and included. No third-party binaries are committed. AetherMolecule's original project code and documentation are licensed under MIT (see LICENSE). Third-party works and bundled dependencies retain their respective licenses; the project license does not relicense them.

## Platform package inventory
Each CI offline bundle now includes wheel-license-inventory.json, actual bundled notice bytes in notices/, and requirements.lock with exact wheel SHA256 values. Native binary names and dependency METADATA are recorded. Review coverage of each embedded native component before redistribution. Optional FFmpeg and Playwright Chromium are separately installed tools, not bundled runtime dependencies.

The development bundle inventories the exact platform build/test/lint/browser-driver Python wheels and notices separately from the runtime wheelhouse. Chromium binaries are fetched by the operator/CI using Playwright and are not shipped in the runtime package. Review actual native-component notices before external redistribution; absence of a license text is a release blocker, not implicit permission.
