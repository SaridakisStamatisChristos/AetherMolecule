# Offline installation and package audit
The CI package lane builds the wheel and source distribution, downloads target-compatible native wheels, inventories actual wheel METADATA, native library paths and bundled notice files, and writes a SHA256 requirements.lock and package manifest. It then installs in a fresh virtual environment with --no-index and --require-hashes. Package downloads are installation-time only. Retain the manifest and original notice bytes. The inventory is not legal clearance for redistribution; review native component coverage and obligations before public distribution.
Use the wheelhouse and matching Python/OS from the package artifact:
```sh
python -m venv .venv
# Activate the environment or invoke its python explicitly.
python -m pip install --no-index --find-links wheelhouse --require-hashes -r requirements.lock
aethermolecule doctor
aethermolecule init "my lab"
aethermolecule serve "my lab"
```
The Ubuntu browser lane runs an additional smoke in a network namespace containing only loopback. Windows no-index install and browser route blocking are separate evidence and not Windows OS-level network denial. The scoped static lane checks fatal Python lint rules, compilation and strict typing of the dependency-free domain module; broader typing remains an open gate.

The Windows CI harness uses narrowly scoped outbound Windows Defender Firewall rules for the test Python and Chromium executables, checks an external TCP connection before and after the rule, and removes only its own temporary rule group in a finally block. This proves scoped executable egress denial, not system-wide network isolation. Developer wheels are separately hash-locked and installed without an index, then the wheel is rebuilt using those pinned build tools.
