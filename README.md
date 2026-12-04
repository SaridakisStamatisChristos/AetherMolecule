# AetherMolecule
**Local-first molecular informatics and scientific visualization laboratory.**  
Development branch — initial A–F implementation in progress; not v1.0 or a verified release.

```mermaid
flowchart TD
    UI[Local browser] --> API[Loopback HTTP]
    CLI[CLI / Python SDK] --> S[Project services]
    API --> S
    S --> DB[(SQLite + SHA256 blobs)]
    S --> W[Bounded RDKit worker]
    S --> R[Durable experiment runner]
    W --> V[Depictions and conformers]
    V --> CPU[CPU SVG / PNG / optional FFmpeg]
    R --> DB
```

## Install and launch
Windows PowerShell: `powershell -ExecutionPolicy Bypass -File scripts/install.ps1`  
Ubuntu: `bash scripts/install.sh`  
Or create a Python 3.11/3.12 venv and run `python -m pip install .`.

```sh
aethermolecule doctor
aethermolecule init "my lab"
aethermolecule import "my lab" examples/intro/teaching.csv
aethermolecule serve "my lab"
```

Open http://127.0.0.1:8765 . All application assets are installed locally. No GPU or paid APIs are required. FFmpeg is an optional local executable for MP4. The browser workspace supports collection import, filtering, tags, record inspection, graph editing and revision navigation, computed conformer viewing, measurements, comparisons and experiment reports.

CLI examples: `aethermolecule list "my lab"`, `aethermolecule verify "my lab"`, `aethermolecule backup "my lab" "my lab backup"`, `aethermolecule run "my lab" examples/intro/study.json`. Use returned record IDs for descriptors, fingerprints, similarity, conformers and rendering. Export accepts an explicit output file path; files are created without overwriting existing files.

## Verification
`python -m pip install .[test]`; `python -m pytest -q`. Browser tests are a separate required lane: install `.[test,ui]`, run `python -m playwright install chromium`, then `python -m pytest -q -o addopts="" tests/ui`. FFmpeg and ffprobe are required for `python scripts/video_smoke.py`. Do not interpret scoped green CI as full release acceptance.

See [Master Handoff](docs/Master-Implementation-Handoff.md), [evidence status](docs/verification/status.md), [stack decision](docs/adr/0001-stack.md) and [local interface](docs/adr/0002-local-interface.md). No drug design, synthesis guidance, target optimization or measured-property claims. G–L remain deferred.

## Scientific publishing and replay

- Exact search and bounded collection analytics: `aethermolecule search PROJECT --smarts '[#8]' --limit 50 --offset 0`, `aethermolecule analyze PROJECT`.
- Publication graphics: [figure and plot guide](docs/guide/figures.md); browser exports actual comparison panels and descriptor plots.
- Reproducibility: [evidence archive and replay guide](docs/guide/reproducibility.md). `aethermolecule export PROJECT RUN --format pack --output evidence.zip`; `aethermolecule verify-pack evidence.zip`; `aethermolecule replay PROJECT RUN`.
- [Hash-locked offline install](docs/guide/offline-install.md) and verified backup/restore. Use `aethermolecule restore BACKUP NEW_PROJECT` to recover into a new directory.
- Frame-only ZIP archives work without FFmpeg; rotation and label reveal are educational visualization, not dynamics. Browser render jobs expose progress and cancellation.

The experiment environment now includes a computation pipeline version. Older snapshots lacking the version remain readable; exact replay/resume is intentionally refused rather than silently mixing algorithm versions. Existing conformer sets remain inspectable; new calculations use the new optimization-provenance cache key.
