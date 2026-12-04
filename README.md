<p align="center">
  <img src="docs/assets/banner.svg" alt="AetherMolecule — local-first molecular informatics laboratory" width="100%">
</p>

<p align="center">
  <a href="https://github.com/SaridakisStamatisChristos/AetherMolecule/actions/runs/47303645234"><img alt="Verified candidate CI 14 of 14" src="https://img.shields.io/badge/RC%20verification-14%2F14-16865c"></a>
  <img alt="Version 1.0.0rc1" src="https://img.shields.io/badge/version-1.0.0rc1-176e85">
  <img alt="Python 3.11 and 3.12" src="https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776ab">
  <img alt="Windows and Ubuntu" src="https://img.shields.io/badge/platform-Windows%20%7C%20Ubuntu-475569">
  <img alt="CPU only" src="https://img.shields.io/badge/core-CPU%20first-176e85">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-16865c"></a>
  <img alt="Offline ready" src="https://img.shields.io/badge/runtime-offline%20ready-16865c">
</p>

**AetherMolecule** is a local-first molecular informatics and scientific visualization workstation for teaching, computational exploration, reproducible experiments and publication-ready molecular representations. It brings molecular libraries, deterministic analysis, conformer generation, graph editing and scientific reporting together in a browser-based laboratory with a CLI and Python service layer.

No GPU, account, paid API or runtime cloud dependency is required. The core uses RDKit, NumPy, Pillow and SQLite. Optional local FFmpeg enables MP4 export.

[Quick start](#quick-start) · [Capabilities](#capabilities) · [Scientific gallery](#scientific-gallery) · [Architecture](#architecture) · [Performance](#measured-performance) · [Verification](#verification-and-release-status) · [Documentation](#documentation)

## A laboratory you can run on your own computer

![Actual browser laboratory showing molecule import, collection, experiments and ethanol inspector](docs/assets/workspace.jpg)

*Actual Ubuntu browser acceptance screenshot, cropped for readability. The application is served on loopback; the collection, molecular inspector and experiment controls are live functionality, not a mockup.*

| Local workspace | Scientific analysis | Reproducible outputs |
|---|---|---|
| SMILES, CSV, MOL and SDF import | Formula, mass and descriptor profiles | SVG and PNG scientific figures |
| Read-only import preview and collection filters | Chiral Morgan fingerprints and exact Tanimoto | Histograms, scatter and correlation plots |
| Immutable graph edits, undo/redo and explicit fragment selection | SMARTS substructure search, matrices and clustering | MP4 rotation/comparison and frame archives |
| Local project switching and bounded worker jobs | Seeded ETKDGv3 conformers and MMFF/UFF | Verified evidence ZIPs and snapshot replay |

## Quick start

### Requirements

- Windows or Ubuntu, with Python **3.11 or 3.12**.
- A standard CPU machine. Reference hardware acceptance remains separate from hosted CI.
- Optional: FFmpeg and ffprobe for MP4 rendering and video tests.
- Internet access for the initial dependency installation, or a matching offline bundle.

### 1. Install

Clone the repository and enter it:

```bash
git clone https://github.com/SaridakisStamatisChristos/AetherMolecule.git
cd AetherMolecule
```

**Windows (PowerShell)**

```powershell
powershell -ExecutionPolicy Bypass -File scripts/install.ps1
.\.venv\Scripts\Activate.ps1
```

**Ubuntu**

```bash
bash scripts/install.sh
source .venv/bin/activate
```

Alternatively use your own Python virtual environment and `python -m pip install .`.

### 2. Create and launch your laboratory

```bash
aethermolecule doctor
aethermolecule init "my lab"
aethermolecule preview-import "my lab" examples/intro/teaching.csv --format csv
aethermolecule import "my lab" examples/intro/teaching.csv
aethermolecule serve "my lab"
```

Open **http://127.0.0.1:8765** in your browser. Use the actual record identifiers returned by the library when invoking CLI commands.

### 3. Install entirely offline

The verified CI run produces target-specific bundles with wheel/sdist, source archive, SHA-256 lock files, runtime and development wheelhouses, actual license inventories and install evidence. Choose the matching OS and Python version from [the candidate artifacts](https://github.com/SaridakisStamatisChristos/AetherMolecule/actions/runs/47303645234#artifacts).

```bash
bash scripts/install.sh /path/to/bundle
```

```powershell
powershell -ExecutionPolicy Bypass -File scripts/install.ps1 -Bundle "C:\path\to\bundle"
```

Installation uses the bundle's hashes and local wheels. The application does not require network access after installation. See the [offline install guide](docs/guide/offline-install.md).

## Capabilities

### Molecular library and graph identity

Import SMILES, CSV, MOL and SDF into durable local projects. Preview file validation before making changes; the preview reports its sampled chemistry coverage. Invalid records retain explicit error status and original bytes. Browse by text, tags and duplicate groups, with stable pagination.

Molecular graph revisions retain charge, isotope and stereochemical identity according to the defined policy. Edits are sanitized before commit, and atom mapping and warnings are retained where available. Explicit parent-fragment views require an operator choice; there is no silent neutralization or salt removal. Undo and redo navigate immutable revisions.

### Molecular descriptors and exact search

The `basic_v1` profile includes formula, average and exact molecular mass, formal charge, heavy atoms, hydrogen bond donors/acceptors, TPSA, estimated logP, rotatable bonds, rings, fraction sp3 and fragment count. Each result carries revision and computation provenance. Estimated properties are not measurements.

Versioned Morgan radius-2, 2048-bit chiral fingerprints enable **exact** Tanimoto ranking with rational thresholds, deterministic ties and bounded pagination. SMARTS matching exposes chirality, revision-bound atom indices, limits and incomplete results. Collection analytics provide exact pairwise matrices, threshold-connected clusters and missing-aware statistics.

![Actual five-record exact fingerprint similarity matrix](docs/assets/similarity-matrix.svg)

*The included analysis example contains two equivalent ethanol representations. Fingerprint equality alone is not used as proof of molecular graph identity.*

### Computed conformers and geometry

Generate seeded ETKDGv3 conformers with optional MMFF94, MMFF94s or UFF optimization. Initial and final coordinates, energies where applicable, convergence status, atom mapping and coordinate digests are retained. Unsupported force fields and failed computations are reported explicitly.

Inspect computed structures in a CPU-rendered orthographic viewer. Rotate, zoom, select atoms with the keyboard, measure geometry and compare conformers using proper-rotation Kabsch alignment for the explicitly mapped atoms. Energy ranking across different force fields is not offered.

### Experiments and scientific publishing

Run typed, bounded experiment manifests with one or two local workers. Each run freezes its input revisions and environment. Durable state, checkpointing and fenced attempts support interruption recovery, cancellation and resumption. Replay uses the original snapshot, not an edited collection, and refuses incompatible computation pipeline versions.

Export machine-readable JSON, CSV, SDF, Markdown or a verified evidence ZIP. The archive contains original input bytes, revision graphs, manifest, requested outputs and integrity hashes; it is not a substitute for project backup and restore.

## Scientific gallery

### Molecular comparison

![Actual computed ethanol and butane comparison figure](docs/assets/comparison.svg)

*Actual exported figure from the executed conformer example. Panel scales are independent; both structures are computed rather than experimentally observed.*

<table>
  <tr>
    <td width="50%"><img src="docs/assets/conformer.svg" alt="Computed ethanol conformer"></td>
    <td width="50%"><img src="docs/assets/histogram.png" alt="Actual heavy-atom count histogram from example collection"></td>
  </tr>
  <tr>
    <td align="center">Computed ethanol conformer — CPU orthographic view</td>
    <td align="center">Heavy-atom histogram — executed collection analysis</td>
  </tr>
</table>

### Four publication themes

![Twenty-four rendered molecular panels across laboratory, ivory, midnight and monochrome themes](docs/assets/contact-sheet.jpg)

*Actual rendered contact sheet: water, ethanol, benzene, stereo example, isotope and ionic representation. Four themes, with atom annotations contrast-checked in the final candidate.*

### Educational animations

Create camera rotation, label reveal and separate-panel comparison videos or deterministic PNG frame ZIPs. These are visualization timelines, **not molecular dynamics**. Video jobs provide progress and cancellation; frame-only export does not require FFmpeg.

[Actual video artifacts](https://github.com/SaridakisStamatisChristos/AetherMolecule/actions/runs/47303645234/artifacts/15825004215) · [Executed scientific examples](https://github.com/SaridakisStamatisChristos/AetherMolecule/actions/runs/47303645234/artifacts/15824647604) · [Image provenance](docs/assets/README.md)

## Architecture

```mermaid
flowchart TD
    UI["Local browser laboratory"] --> HTTP["Loopback HTTP / Host + Origin + CSRF"]
    CLI["CLI / Python SDK"] --> S["Project services"]
    HTTP --> S
    S --> DB[("SQLite / immutable revisions")]
    S --> B[("SHA-256 original and output blobs")]
    S --> W["Bounded RDKit workers"]
    S --> R["Durable experiment runner"]
    R --> W
    R --> DB
    W --> G["Descriptors / fingerprints / conformers"]
    G --> V["CPU figures / plots / frame renderer"]
    V --> F["SVG / PNG / optional FFmpeg"]
    F --> B
    R --> E["Verified scientific evidence ZIP"]
    E --> B
```

The local HTTP interface does not accept arbitrary filesystem paths. Additional existing projects are registered at launch through operator-supplied aliases. The browser and CLI share scientific services rather than implementing independent numerical contracts.

### Scientific data lifecycle

```mermaid
flowchart LR
    I["Original bytes + SHA-256"] --> R["Record / import provenance"]
    R --> A["Immutable revision A"]
    A --> B["Validated revision B"]
    A --> C["Frozen experiment snapshot"]
    B --> D["Descriptors / fingerprints / conformers"]
    C --> E["Computed outputs + digests"]
    D --> E
    E --> F["Verified archive / publication"]
```

A graph revision is distinct from a record and from a fingerprint. Source data, computed values and render outputs have separate identities and provenance. SQLite transactions and content-addressed blobs support verification and explicit backup/restore.

## CLI reference

Commands return JSON unless an output file is requested; errors use nonzero exit codes. Replace `RECORD_ID`, `SET_ID` and `RUN_ID` with actual returned identifiers.

### Library and analysis

```bash
aethermolecule page "my lab" --limit 50 --offset 0
aethermolecule page "my lab" --duplicates
aethermolecule inspect "my lab" RECORD_ID
aethermolecule descriptors "my lab" RECORD_ID
aethermolecule fingerprint "my lab" RECORD_ID
aethermolecule similar "my lab" RECORD_ID --top 20 --threshold 1/2
aethermolecule search "my lab" --smarts "[#8]" --limit 50 --offset 0
aethermolecule analyze "my lab"
aethermolecule parent-view "my lab" RECORD_ID --fragment 0
```

### Geometry and publishing

```bash
aethermolecule conformers "my lab" RECORD_ID --count 4 --force-field MMFF94 --seed 1729
aethermolecule render "my lab" RECORD_ID --set-id SET_ID --format png --output molecule.png
aethermolecule render "my lab" RECORD_ID --set-id SET_ID --format frames --timeline rotation --output frames.zip
aethermolecule plot "my lab" --kind histogram --x heavy_atoms --format svg --output histogram.svg
```

Use `--format mp4` for video when FFmpeg is installed. See the [figure and plot guide](docs/guide/figures.md) for multi-panel configurations.

### Reproducibility and recovery

```bash
aethermolecule run "my lab" examples/intro/study.json
aethermolecule status "my lab" RUN_ID
aethermolecule export "my lab" RUN_ID --format pack --output evidence.zip
aethermolecule verify-pack evidence.zip
aethermolecule replay "my lab" RUN_ID
aethermolecule verify "my lab"
aethermolecule backup "my lab" "my lab backup"
aethermolecule restore "my lab backup" "restored lab"
```

For multiple already-initialized local projects:

```bash
aethermolecule serve "my lab" --add-project "teaching=other lab"
```

See [HTTP and CLI contracts](docs/contracts/http-and-cli.md), [project workflow](docs/guide/project-workflow.md) and [reproducibility guide](docs/guide/reproducibility.md).

## Example projects

| Example | Demonstration | Verification |
|---|---|---|
| [Introductory structures](examples/intro/) | Formula, isotope, charge, stereo, descriptors and fingerprints | Expected 8 records; deliberate disconnected-structure conformer failure retained |
| [Collection analysis](examples/analysis/) | Exact similarity matrix, clustering and descriptor histogram | Expected 5 records, including equivalent ethanol notations |
| [Computed geometry](examples/conformers/) | Conformers, comparison figure and label-reveal frames | Expected 3 records, verified report and render artifacts |

Execute the included examples with `python scripts/run_examples.py` from the repository root in an installed environment. The runner checks formula and run-count fixtures and verifies evidence packs.

## Measured performance

![Measured import, fingerprint and descriptor time and warm HTTP pagination charts](docs/assets/benchmark.svg)

All measurements below come from the final verified candidate CI. Workload sizes refer to records; the benchmark repeats **eight unique structures**, so it is not a benchmark of ten thousand different molecules.

| Records | Import | Fingerprints | Descriptors + cached FP | Warm exact top-20 | Max warm HTTP page |
|---:|---:|---:|---:|---:|---:|
| 100 | 0.489 s | 0.502 s | 0.532 s | 8.72 ms | 3.08 ms |
| 1,000 | 3.908 s | 4.072 s | 4.401 s | 78.93 ms | 8.21 ms |
| 10,000 | 39.184 s | 40.973 s | 44.532 s | 1.307 s | 162.93 ms |

| Automated engineering target | Measured | Target |
|---|---:|---:|
| 1,000-record compute stages combined | 12.38 s | ≤ 120 s |
| 10,000-record exact top-20 search | 1.307 s | ≤ 2 s |
| 10,000-record warm HTTP page | 162.93 ms | ≤ 500 ms |
| 1,000-record browser pagination (Windows) | 124.08 ms | ≤ 500 ms |
| 1,000-record browser pagination (Ubuntu) | 112.23 ms | ≤ 500 ms |
| 1,000-record peak individual process RSS | 105.8 MiB | &lt; 2 GiB |

At 10,000 records, measured peak individual process RSS was approximately 485 MiB. The benchmark uses hosted Ubuntu CPU-affinity and address-space constraints. It does not certify performance on the physical reference workstation, measure aggregate system RSS, or guarantee equivalent results on different molecular libraries. [Benchmark source data](docs/assets/benchmark-data.json) · [CI evidence](https://github.com/SaridakisStamatisChristos/AetherMolecule/actions/runs/47303645234).

## Verification and release status

**Owner-approved v1.0.0rc1 candidate, merged into main.** The exact implementation commit `3216fdbc728f1bdddf91cf2af4ace580c4aa3ee6` passed **14/14** final checks. This documentation update leaves the verified application code unchanged.

| Verification category | Result |
|---|---:|
| Chemistry — Windows/Ubuntu × Python 3.11/3.12 | 4/4 |
| Offline installer, build and package targets | 4/4 |
| Windows and Ubuntu browser workflows | 2/2 |
| Static verification | 1/1 |
| Executed examples | 1/1 |
| Actual video generation | 1/1 |
| Performance benchmark | 1/1 |
| **Total** | **14/14** |

Tests exercise malformed input, stereo/isotope/charge roundtrips, numerical oracles, stale edits, fault injection, persisted digest/ownership corruption, cancellation/recovery, actual browser downloads, offline install and rendered output. Ubuntu network denial is verified using a loopback-only namespace; Windows uses program-specific firewall rules with external reachability checked before and after the test. This is not a claim of a fully isolated Windows sandbox.

Run local checks:

```bash
python -m pip install ".[test]"
python -m pytest -q
python -m pip install ".[test,ui]"
python -m playwright install chromium
python -m pytest -q -o addopts="" tests/ui
```

See [acceptance ledger](docs/verification/status.md), [master implementation handoff](docs/Master-Implementation-Handoff.md), [merged PR #1](https://github.com/SaridakisStamatisChristos/AetherMolecule/pull/1) and [exact-head CI](https://github.com/SaridakisStamatisChristos/AetherMolecule/actions/runs/47303645234).

## Trust model and scientific limitations

AetherMolecule is a trusted-local-operator application, not a hardened public multi-tenant web service. The server binds to loopback, uses Host/Origin/CSRF checks and constrains inputs, workers and jobs. Project data should be backed up. Evidence archives may retain complete original source files, including unselected records; inspect before sharing.

Computed descriptors and structures are estimates or algorithmic representations. The workstation does not provide experimental validation, target-conditioned molecule optimization, synthesis planning, dosing, medicinal chemistry recommendations or molecular dynamics. The CPU viewer uses orthographic projection and explicit atom correspondence, not unrestricted symmetry alignment or a WebGL engine.

## Repository layout

```text
src/aethermolecule/    scientific core, persistence, CLI, local HTTP, browser
tests/                 chemistry, numerical, persistence and adversarial tests
tests/ui/              real browser acceptance
examples/              three runnable scientific studies
scripts/               installation, offline bundles, benchmarks and media smoke
requirements/          pinned developer dependency inputs
docs/contracts/        scientific and interface contracts
docs/guide/            operator workflow and scientific publishing guides
docs/verification/     evidence and acceptance history
docs/assets/           actual screenshots, scientific outputs and documentation charts
```

## Documentation

| Guide | Purpose |
|---|---|
| [Project workflow](docs/guide/project-workflow.md) | Local project selection and import preview |
| [Offline installation](docs/guide/offline-install.md) | Locked platform packages and installer |
| [Descriptor registry](docs/contracts/descriptor-registry.md) | Units, methods and scientific provenance |
| [HTTP and CLI](docs/contracts/http-and-cli.md) | Shared public interface |
| [Figures and plots](docs/guide/figures.md) | Publication export and panel configuration |
| [Reproducibility](docs/guide/reproducibility.md) | Evidence packs, replay and integrity |
| [Stack decision](docs/adr/0001-stack.md) | Core technical choices |
| [Local interface decision](docs/adr/0002-local-interface.md) | Local-first service architecture |
| [Master handoff](docs/Master-Implementation-Handoff.md) | Full campaign requirements and planned expansions |
| [Acceptance ledger](docs/verification/status.md) | Exact implementation and verification scope |
| [Changelog](CHANGELOG.md) | Candidate history |
| [Third-party notices](THIRD_PARTY_NOTICES.md) | Dependency licensing and wheel inventory |

## Roadmap

The A–F engineering candidate is complete and verified in CI. The G–L expansion campaigns remain deferred. The project is still at release-candidate version; physical reference-workstation testing and third-party redistribution review remain external acceptance conditions.

## License and acknowledgements

AetherMolecule's original project code and documentation are released under the [MIT License](LICENSE), permitting use, modification, redistribution and commercial use subject to retaining the copyright and license notices. The software is provided without warranty. Third-party dependencies and optional tools retain their own licenses; see [third-party notices](THIRD_PARTY_NOTICES.md) and the platform bundle license inventories before distributing binaries. MIT licensing of the project is not blanket redistribution clearance for third-party binary bundles.

AetherMolecule relies on the RDKit, NumPy, Pillow, Python and Playwright ecosystems; FFmpeg is an optional separately installed tool.

<p align="center"><strong>AetherMolecule</strong> · Scientific computing, without surrendering local control.</p>
