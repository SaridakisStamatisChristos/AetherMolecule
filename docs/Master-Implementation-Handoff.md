# AetherMolecule — Master Implementation Handoff v1.0

**Status:** implementation specification, not implemented or independently validated software.  
**Target:** `https://github.com/SaridakisStamatisChristos/AetherMolecule`  
**Owner workflow:** core-code-first; autonomous engineering; scoped tests during development; complete integration gates before release.  
**Release:** A–F (30 stages). Subsequent expansion: G–L (30 stages). A0 is a prerequisite decision gate, not a counted stage.  
**Platforms:** Windows and Ubuntu, CPU-first, offline after explicit installation and acquisition of optional licensed assets.  
**Primary use:** reproducible molecular graph analysis, library management, benign educational chemistry, scientific figures, conformer comparison and data-centric experiments.

## 1. Product decision and scope

Do not create another general-purpose molecular drawing package. Avogadro already provides mature molecular editing and visualization. RDKit provides established cheminformatics primitives. AetherMolecule must combine these capabilities into an auditable, local research workflow: import a collection, understand its chemical representations, calculate transparent descriptors, compare molecules, visualize conformers, run repeatable batch experiments, and export independently interpretable results. The owner should be able to use the laboratory from a browser, a command line, Python, or structured job manifests without a hosted account.

AetherAudioStudio is deferred by design: Audacity and Ardour cover conventional editing and production. Later, integrate existing audio tooling and local narration into the Aether video pipelines instead of rebuilding a DAW.

### 1.1 Functional v1 scope

- Validated SMILES, MOL/SDF and CSV imports; record-level error reporting; immutable raw inputs and explicit normalization policies.
- Chemical identity inspector: formula, charge, fragments, stereo information, masses, graph and descriptor metadata. No invented IUPAC names; use user-supplied names with provenance.
- SQLite-backed collections, tags, search, filters, comparisons, duplicate groups, revisions and reproducible export manifests.
- Fixed descriptor catalogue, binary fingerprints, exact Tanimoto/Jaccard similarity, substructure queries, diversity summaries and reproducible clustering.
- Seeded conformer generation and force-field geometry optimization for supported small, benign molecules; explicit unsupported/failure status; 2D and interactive 3D visualization.
- Interactive editor for common atoms/bonds with sanitization, revision history and undo/redo; simple graphical inspection rather than replacing Avogadro's entire editor.
- Local experiment runner, declarative pipelines, stable output ordering, cancel/resume at record boundaries, CSV/JSON/SDF exports, SVG/PNG figures, Markdown reports and optional FFmpeg videos.
- Native CPU operation and offline assets, loopback-only browser application, installation scripts and actual browser tests.

### 1.2 Scope boundaries

This is an informatics and educational workbench, not an autonomous drug-design or synthesis system. Do not implement target-specific bioactivity optimization, toxic potency prediction, pathogen/chemical weapon workflows, controlled-substance synthesis guidance, experimental dosing, or an unrestricted generative chemistry agent. Do not claim safety, efficacy, toxicity, synthesizability, experimentally established conformations or clinical relevance from computed descriptors. Do not provide operational wet-lab protocols. Examples use ordinary educational molecules and nonhazardous benchmark records, with no biological target selection. General chemistry analysis is not a replacement for trained scientific judgment. Extensions must preserve this scope. No cloud API keys, proprietary services, laboratory hardware control, or mandatory GPU.

Not v1: general-purpose quantum chemistry, protein docking, molecular dynamics at biological scale, exhaustive tautomer/protomer enumeration, arbitrary Python supplied through the web UI, full electronic-structure solvers, commercial molecule database licensing. Defer molecular materials modules to L only as specified. Do not implement extra features merely because a dependency supports them.

## 2. A0 reuse gate and technical references

Read the current repo and installed tools before committing to dependencies. Prefer existing validated chemistry routines over homegrown chemistry perception. Verify actual license texts, compatible versions, platform wheels, package data and transitive dependencies; record in `docs/adr/0001-stack.md` and `THIRD_PARTY_NOTICES.md`. Do not import an entire archive or blindly execute upstream install scripts. Check the real target branch and repository conventions; preserve working code and history. If the repo is empty, bootstrap minimally. No other repository writes without explicit owner approval.

Primary references, checked during preparation (not pinned installation versions):

- RDKit overview: https://www.rdkit.org/docs/Overview.html
- RDKit book, including conformer and fingerprint semantics: https://www.rdkit.org/docs/RDKit_Book.html
- RDKit Python introduction: https://www.rdkit.org/docs/GettingStartedInPython.html
- Official RDKit source: https://github.com/rdkit/rdkit
- Avogadro documentation: https://avogadro.cc/docs/index.html
- Avogadro app source: https://github.com/OpenChemistry/avogadroapp
- Audacity features: https://www.audacityteam.org/features/
- Ardour features: https://ardour.org/features.html

At A0, execute a small Windows/Linux-compatible smoke prototype: parse ethanol, compute formula and Morgan fingerprint, generate a conformer, draw a depiction, write/read SDF. Record real results. Select versions supported by both platforms; never infer wheel compatibility from a README. If a browser 3D library is selected, prefer a locally vendored, licensed, pinned build of 3Dmol.js or a comparable renderer; test CPU/software WebGL support, and provide a non-WebGL orthographic fallback. Keep all required JS/CSS/fonts local. Avogadro integration is via interoperable files rather than an embedded dependency. If a feature cannot be supported by chosen libraries on both OSes, mark the gate blocked and repair or propose an explicit contract-preserving replacement.

## 3. Architecture and technology

Default Python 3.11/3.12 (verify actual support), RDKit, NumPy, SciPy where necessary, SQLite (stdlib), FastAPI/Pydantic, Uvicorn, local HTML/CSS/ES modules, RDKit drawing plus a deterministic SVG scene layer, Pillow or an inspected local SVG rasterizer, optional FFmpeg. Use pytest, property tests, Ruff, type checking on core boundaries, browser automation for UI acceptance. A Node build chain may be dev-only; runtime must not require it. Optional extras are separate. No Redis, Kubernetes or mandatory Docker. Do not use a model to generate chemical results; models can help author code and explanations, but numerical and graph evidence comes from actual algorithms.

```mermaid
flowchart TD
  UI[Local browser laboratory] --> API[Validated loopback API]
  CLI[CLI / Python SDK] --> S[Application services]
  API --> S
  S --> ID[Identity and graph service]
  S --> DB[(SQLite and immutable input store)]
  S --> EXP[Experiment runner]
  ID --> RD[RDKit adapter]
  EXP --> RD
  EXP --> ANA[Search and analysis]
  EXP --> CONF[Conformer workers]
  EXP --> DB
  ID --> VIEW[Shared depiction and scene model]
  CONF --> VIEW
  ANA --> VIEW
  VIEW --> OUT[SVG PNG MP4 reports]
  DB --> OUT
```

### 3.1 Boundaries and ownership

`domain` has typed records, IDs, policies, errors and invariants; no UI or persistence dependencies. `chem` is the only layer that directly depends on RDKit's mutable molecule objects. Convert inputs into fresh instances for every mutation; no shared mutable molecule across threads or records. `store` owns transactions, migrations and artifact integrity. `services` coordinate pure chemistry operations and storage; API/CLI call services rather than duplicating semantics. `experiments` owns run state, bounded workers and checkpoint logic. `render` consumes serialized geometry and declared drawing parameters; it never alters chemical graphs. `adapters` isolate optional external tools and sibling repositories. A UI revision is bound to an immutable graph version and selected conformer; stale results must not overwrite newly selected versions. Shared code must not import optional dependencies eagerly.

### 3.2 Repository structure

```text
AetherMolecule/
  pyproject.toml                 # package, extras, CLI entry point
  src/aethermolecule/
    domain/                     # identity, models, validation, errors
    chem/                       # parse, normalize, descriptors, fp, conformers
    store/                      # migrations, SQLite, artifacts, backups
    services/                   # collection, analysis, editing, import/export
    experiments/                # manifest, runner, checkpoint, aggregation
    render/                     # depiction, scene, camera, figures, animation
    api/                        # typed HTTP endpoints and static serving
    web/                        # local assets, editor, tables, viewer, reports
    adapters/                   # external/sibling integrations (optional)
    cli.py
  tests/{unit,property,integration,fixtures,ui,regression}/
  examples/{intro,collections,conformers,analysis,films}/
  scripts/{install.ps1,install.sh,doctor.py,offline_bundle.py}
  docs/{adr,contracts,guide,verification,benchmarks,roadmap}/
  .github/workflows/
  README.md
  AGENTS.md
  CLAUDE.md
  THIRD_PARTY_NOTICES.md
  CHANGELOG.md
```

### 3.3 Default runtime limits

Initially limit input to 64 MiB per import, 100,000 records, 2,048 characters per SMILES/SMARTS, 256 heavy atoms per molecular graph, 32 conformers per request, and explicit limits on search matches, result pages, worker count and temporary disk. These are engineering defaults, not scientific validity limits. Reject over-limit requests visibly; offer documented local override where safe; never silently truncate. SMARTS matching and native-library calculations run with bounded process execution for expensive/untrusted inputs; timeouts terminate processes, not merely abandon a thread. Default one or two chemistry workers to avoid BLAS/RDKit oversubscription. Limit memory and subprocess time; where OS enforcement is unavailable, state that fact and fail safely on unsupported modes. Large-library extensions revise limits only with tests.

## 4. Chemical and numerical contracts

### 4.1 Graph and identity

A molecular representation is a labeled graph with element, isotope, formal charge, explicit/implicit H semantics, aromaticity, bond type, radical electron count where supported, stereo and connectivity. Coordinates are optional and distinct from identity. Accept only parseable/sanitized supported graphs; preserve malformed records with typed errors but do not assign valid descriptors to them. Do not silently drop fragments, neutralize, change charge, remove stereochemistry or change isotopes. Explicitly record RDKit sanitization state. Empty molecule input is invalid. A disconnected graph may be valid. A graph may contain unspecified stereo, and that must not be interpreted as a particular stereoisomer.

Use a namespaced graph key e.g. SHA-256 of canonical isomeric SMILES plus identity-policy ID and RDKit version, UTF-8 encoded with length-delimited fields. This is a versioned representation key, not universal chemical identity. Preserve original bytes/hash, original input string, record ID, current revision ID, source fields and normalization history. Do not use names or formula as unique identifiers. Separate graph equivalence under the selected canonicalization from same source record and same conformer. If optional InChI is available and verified, record Standard InChI/InChIKey, tool version and limitations; do not make availability mandatory. Tautomer/fragment grouping is distinct from strict representation identity. Atom maps may be preserved as metadata or influence key policy explicitly; never lose them silently. Test canonical key equality for equivalent atom ordering and inequality for stereoisomer/isotope/charge examples.

Normalization profiles: `as_imported_sanitized` (default; chemical toolkit canonical perception only), `explicit_parent_view` (user-selected derived record with fragment handling and policy log), and later `standardized_group_view` (G). Original data is never overwritten. All atom indices in UI and coordinates are revision-scoped. A mutation produces a new record revision, with mapping only where verified. Undo and redo move a revision pointer, not mutate historical graphs.

### 4.2 Descriptors

Fixed v1 registry: molecular formula, average molecular weight (Da), monoisotopic/exact mass (Da, defined by toolkit method), formal charge (elementary charge), heavy atom count, H-bond donor/acceptor counts (toolkit definitions), TPSA (square angstroms), estimated octanol/water logP (dimensionless model estimate), rotatable bond count (specified strictness), ring count (specified algorithm), fraction Csp3 (dimensionless), number of fragments. Every descriptor record includes descriptor name, unit, value or null, status, method/version, graph revision and parameter digest. NaN/Inf are never serialized as JSON numbers; missing and invalid are distinct from zero. Do not present model-estimated logP as measured. Do not call generic heuristic limits a safety or therapeutic score.

Formula and simple mass examples independently check against known element counts and isotope masses within a stated tolerance; other descriptors use pinned toolkit reference values and metamorphic invariants. Test neutral water, ethanol, benzene, acetic acid, an isotope-labeled ordinary molecule, an ionic pair and a stereochemical pair. Average mass and exact mass must be distinct for molecules with naturally distributed isotopes. Do not compare mass values across incompatible conventions. Whole-record descriptors operate on all fragments unless a derived profile is explicitly chosen. Geometry-specific properties must refer to a conformer revision.

### 4.3 Fingerprints, exact similarity and substructure

Default Morgan binary fingerprint radius 2, 2048 bits, explicit chirality setting (default true), explicit feature/invariant configuration, versioned ID. Store bit vector in a documented byte order and its digest; expose method, width and parameters. Do not confuse count and binary fingerprints. Let A and B be sets of active bits: T = |A∩B| / |A∪B|. If both empty, define T=1 by explicit convention; only one empty gives 0. Similarities must lie in [0,1], symmetric, identical vectors score 1. Equal fingerprint is not proof of graph equivalence; hash collisions and fingerprint collisions are expected limitations. Compare compatible fingerprint configurations only. Exact scan is the v1 reference, stable sorted by descending similarity then ascending immutable record ID; threshold inclusion `>=` and top-k tie semantics are explicit. For search threshold rounding, use integer intersection/union and rational comparison where appropriate; export the counts or sufficient provenance. Search should return revision IDs, not stale names.

SMARTS matching uses the documented toolkit query semantics, chirality flag, maximum matches, explicit timeout and invalid-query diagnostics. No false claim that a SMARTS query represents every possible chemical interpretation. Match highlighting must use actual atom mapping to the rendered revision. Limit query complexity. Do not accept arbitrary evaluation code. Invariants: matched indices exist in graph, chirality mode is honored for fixtures, no matches is a successful empty result, and timeouts are not no-match.

### 4.4 Conformers and geometry

Use RDKit ETKDG with explicit method variant, seed, hydrogen addition policy, prune RMSD threshold, number of attempts/threads and requested count. Derive per-record seeds from root seed and stable record/revision key using SHA-256, with a documented valid toolkit seed mapping (no special random sentinel). Prefer one thread per molecule for repeatability. Geometry optimization is optional and explicit: MMFF variant if parameters available, else UFF only if selected/allowed and supported. No implicit force-field substitution; record chosen method and status, iteration limit, convergence code and energy in toolkit-defined units (normally kcal/mol; verify adapter). Nonconverged conformers may be displayed as nonconverged, not ranked as converged. Do not compare energies across different molecules, charge states, force fields or incompatible parameterizations. Disconnected species, unsupported elements and failed embedding require clear outcomes; default conformer workflow rejects disconnected graphs rather than inventing interfragment geometry.

Record conformer ID, parent graph revision, coordinate ordering, atom map from hydrogen-added graph to base graph, coordinate units (angstrom), actual seed, algorithm version, method, convergence state and coordinate digest. Require finite Nx3 arrays and matching graph atom count. Do not imply minimum-energy or experimentally measured structure. Same locked stack and single-threaded seed should yield repeatable results within documented tolerance; cross-platform byte-identical floats are not promised. Keep topology exact and compare coordinate results geometrically. RMSD computed after proper rigid alignment, no reflection by default: minimize sqrt((1/N) Σ||Rxi+t−yi||²), det(R)=+1. Use Kabsch with explicit atom correspondence, symmetry mode if supported, report atom subset and mapping. Do not compare arbitrary coordinate orders. Preserve chirality and source coordinates; tests on translated/rotated coordinates, mirrored noncoplanar fixture, permutations, rank-degenerate cases. Bond lengths, angles and dihedrals use explicit units and defined singular/degenerate status. UI may animate rotation of a single structure; no fake dynamic trajectory from different conformers.

### 4.5 Statistics and grouping

Use exact pairwise similarities for small sets; distance d=1−T, no assertion of Euclidean geometry. v1 clustering uses deterministic threshold-connected components (single-link semantics): edges exist at d <= cutoff, components via union-find, stable sort. Clearly distinguish transitive grouping from all-pairs similarity. Report within-cluster summaries and threshold; no claim of chemical family identity. Restrict exact pair matrices to 2,000 records by default and stream aggregates when possible. Diversity estimates must specify whether exact or sampled, sample size and seed. Descriptor statistics define missing handling, sample count and population versus sample variance; no silent zero imputation. Percentiles use named method; distributions show bins and units. Do not infer causality or predictive chemistry from descriptive plots.

## 5. Storage, experiments and interface contracts

### 5.1 Persistence

SQLite foreign keys enabled; migrations numbered and tested from previous schemas; WAL where supported, explicit transaction boundaries, single writer for experiment state or serialized writes. Tables: `projects`, `collections`, `inputs`, `records`, `revisions`, `collection_memberships`, `source_refs`, `descriptor_values`, `fingerprints`, `conformers`, `experiments`, `run_records`, `artifacts`, `tags`, `schema_migrations`. Immutable revision and artifact records; edits append. Use UUID or stable digest IDs with validated format; do not rely on row ordering. Separate same graph across different records from duplicate record IDs. Preserve import ordinal and independent per-record errors. Blob storage under project root, content-addressed SHA-256, atomic temporary-write and rename. Commit DB reference only after blob verification. On crash, orphan blobs can be identified and explicitly garbage-collected; never remove referenced artifacts. No pickle or arbitrary object deserialization. Paths are confined to selected project root; reject traversal, symlinks/reparse points escaping root and archive bombs. Use parameterized SQL, size limits and safe filenames.

Backups use SQLite backup API plus a verified immutable artifact manifest; refuse inconsistent backups. Restore into new location, check hashes and foreign keys before switching. Delete by explicit action with preview; do not delete input artifacts in a background cleanup unless unreferenced and authorized. Project export uses schema-versioned manifest and relative paths; no credentials or user home paths by default.

### 5.2 Experiment contract

An experiment spec has schema version, immutable input selection (snapshot of revision IDs), operation type, method/version/configuration, seed, resource budget and requested outputs. JSON schema validates supported fields and operation enum. Hash canonical spec including toolkit version, input digests and policy versions. No executable expressions or dynamic imports. Work items are independent by record except explicit aggregate stages. `PENDING -> RUNNING -> SUCCEEDED | FAILED | CANCELLED`, with durable partial record completion and explicit resumed attempts. A restart may recompute a record but cannot publish two authoritative results for a given run/item key. Failed record remains distinct from missing record and skipped-by-policy. Snapshot a stable input list before execution; changes to collections do not alter active runs. Persist item results atomically; aggregate only completed item set, reporting denominators and failures. Resume only if input and config digests match. New settings create a new run. Stop dispatching on cancellation; terminate bounded child processes after grace, preserve already committed results. Result manifests include environment, seed, config hash, input hashes, statuses, durations, outputs, warnings and exact rerun command. JSON strict numbers; sorted canonical output for deterministic sections, timestamps separated from content digests.

Example manifest (proposed public schema, implementation must make example executable):

```json
{
  "schema_version": 1,
  "name": "introductory-structure-study",
  "collection": "teaching-molecules",
  "operations": [
    {"kind": "descriptors", "profile": "basic_v1"},
    {"kind": "fingerprints", "profile": "morgan_r2_2048_chiral"},
    {"kind": "conformers", "count": 4, "force_field": "MMFF94", "max_iterations": 200}
  ],
  "seed": 1729,
  "resources": {"workers": 2, "timeout_seconds_per_item": 30},
  "outputs": ["csv", "sdf", "json", "markdown"]
}
```

### 5.3 CLI and API

Proposed CLI `aethermolecule` (alias `amol` optional): `doctor`, `init PROJECT`, `serve PROJECT --port 8765`, `import PROJECT FILE --format auto`, `list PROJECT`, `inspect PROJECT RECORD`, `search PROJECT --smarts QUERY`, `similar PROJECT RECORD --top 20`, `run PROJECT SPEC`, `resume PROJECT RUN`, `cancel PROJECT RUN`, `export PROJECT RUN --format csv`, `render PROJECT SCENE`, `backup PROJECT DEST`, `verify PROJECT`. Commands have `--json` for machine output, documented exit codes 0 success, 2 invalid input, 3 operation error, 4 partial batch, 5 incompatible environment; logs stderr. Avoid shell interpolation; structured argv only. Inputs that begin with `-` must be supported via explicit `--` or named parameters.

API version `/api/v1`: health, project, collections, records/revisions, import job, descriptors, fingerprints, similarity, substructure, conformer jobs, edit revisions, experiment lifecycle, reports, render jobs and download by artifact ID. Use typed request/response models, pagination, max sizes, structured errors `{code,message,details,request_id}`, optimistic revision preconditions for edits and stable sorting. Bind 127.0.0.1 by default, reject unexpected Host and Origin, no permissive CORS, mutation CSRF/session protection even on loopback, no unauthenticated external network exposure. No arbitrary server paths or shell execution via HTTP. Escape user text in browser, SVG and Markdown; export CSV with explicit spreadsheet-safe mode to mitigate formula injection, preserving a raw machine export alternative. Do not expose traceback, secrets or local filesystem paths in public errors. API/CLI share service methods and results. Long jobs return IDs with polling; do not block event loop on RDKit.

### 5.4 UI and visuals

Three-column workspace: left collection navigator/search; center table or molecular canvas; right properties, provenance and conformers. Global project switch, import wizard with validation preview, experiment builder, jobs drawer, report gallery. Table includes sortable named columns, filter builder, tags, duplicate group inspector, batch selection, pagination and explicit missing markers. Inspector shows 2D depiction, atom numbering toggle, formula, descriptors, graph identity, source, normalization diff and raw input. Compare screen provides side-by-side 2D/3D, exact similarity, descriptor differences, aligned conformers and highlighted query match; never confuse visual alignment with chemical equivalence. Accessible keyboard navigation, visible focus, useful empty/loading/error states, readable contrast and Greek/Unicode text. High-quality original themes: laboratory light, midnight research, publication ivory, and monochrome print. No remote fonts/CDNs. Responsive minimum 1024x768; functional at 1366x768 and 1920x1080. Rendering is consistent with exported data, no fake metric cards.

3D viewer: rotate, zoom, reset, choose conformer, show atom labels, ball-and-stick, space-filling with documented radius palette, selection and measurement. Atom colors and bond styles have legend; stereo depiction and aromatic conventions follow toolkit. Provide SVG-based projected 3D fallback on software-only machines; depth sort and orthographic camera, no reliance on hardware WebGL for basic use. A 2D drawing is not 3D coordinates. Export publication SVG with viewBox, correct clipping and accessible metadata; PNG includes resolution, DPI when meaningful; video frame timing uses frame n/fps, explicitly bounded output dimensions and local FFmpeg process. Annotated camera rotation, staged descriptor reveal and comparison templates are educational visualization, not physical simulation.

## 6. Implementation campaigns A–F (initial release)

Every stage requires implementation, tests, documentation, a command or UI route that exercises the feature, and an evidence ledger entry. A test of mocks alone is not a release gate. Scope tests during development, run complete integration checks at F; repair gates at the same semantics, never lower them to green.

### Campaign A — Chemical core and persistence

#### A1 — Bootstrap, dependency and reproducibility contract
Implement package scaffold, versioned configuration, `doctor`, locked supported environments, explicit extras, offline-ready asset manifest and CI scaffold. Document installation (not silently modifying global system), license inventory and decision record from A0. Test actual import of chemistry/native packages on both OSes and a clean virtual environment install; doctor must detect absent optional tools and allow core operation. Gate: clean installation and executable smoke commands, no undeclared network calls during runtime.

#### A2 — Parsing and graph validation
Implement validated SMILES, MOL/SDF records and CSV with specified molecule column; preserve source bytes, row offsets, original labels and per-record errors. Reject empty, invalid, excessive and malformed inputs; stream large SDF/CSV, preserve Unicode. Gate: mixed valid/invalid batch yields exact counts; isotopes, charges, disconnected fragments and stereo survive supported round-trips; independent fixtures distinguish invalid and unsupported; no unbounded native parse.

#### A3 — Identity and revision engine
Implement canonical representation keys, source/graph distinction, atom metadata, normalization preview and explicit parent view, edit revision state and undo/redo. Gate: equivalent SMILES and atom permutations share graph key under same policy, different stereo/isotope/charge do not; original record bytes unchanged; revision edits invalidate cached results without deleting historical results; atom mapping tests.

#### A4 — SQLite repository and artifact store
Implement migrations, transactions, collection membership, graph/revision records, tags, dedup grouping, content hashes, atomic artifact commits and backup/restore. Gate: reopen yields exact state, FK/unique constraints enforced, fault injection before/after blob commit leaves no dangling committed references, corrupted blob fails verification, backup restores into new directory.

#### A5 — Shared services and machine interface
Implement CLI, typed domain errors, service layer, schema validation and core Python SDK; expose import, inspect, list, backup and verify. Gate: CLI/SDK return equivalent graph records and statuses; clean invocation from paths with spaces/Unicode; bad requests nonzero and no partial mutation; integration test installs wheel then uses public command, not source-path hacks.

### Campaign B — Cheminformatics analytics

#### B1 — Descriptor catalogue
Implement fixed registry defined in §4.2, per-value provenance, nullable states and batch calculation with revision cache. Gate: independent formula/charge/mass fixtures, pinned references for toolkit-defined values, invalid records yield explicit failures, edited revision cannot reuse stale values. Export descriptor dictionary with units and method notes.

#### B2 — Fingerprint engine
Implement versioned binary Morgan fingerprints, serialization and stable digest, cache and byte-level bitset oracle. Gate: round-trip exact bits, configuration differences rejected at similarity time, deterministic same-stack output, atom-order invariance, no claim of collision-free identity. Include bit counts and configuration metadata.

#### B3 — Exact similarity search
Implement exact scan/top-k/threshold queries using compatible fingerprints, stable ties, pagination and explainable intersection/union counts. Gate: independent Python set oracle including empty vectors, duplicates, tie cutoff and threshold edges; exhaustive small bitsets; brute-force agreement across randomized fixture libraries. Measure scan time without promising speed before evidence.

#### B4 — Substructure search and atom highlighting
Implement validated SMARTS with bounded evaluation, explicit stereo setting, match result indices, query errors and timeout status. Gate: hand-verified positive and negative fixtures, invalid syntax, chirality toggle, timeout/limit tests, selected atom highlights correspond to returned indices on matching revision. No browser-side reinterpretation of chemistry.

#### B5 — Collection analysis and deterministic clustering
Implement filters, exact small-set similarity matrices, threshold-connected components, descriptor summaries and plots (histogram, scatter, correlation with missing handling). Gate: hand-computable chain example shows transitive clustering, independent union-find/graph oracle, row permutation invariance, missing descriptor denominators correct, large matrix refusal explicit. Export table and parameters.

### Campaign C — Conformers and experiment workflows

#### C1 — Seeded conformer generation
Implement bounded ETKDG adapter, deterministic per-record seeds, hydrogen mapping, actual result counts and error classification. Gate: ordinary small molecules produce finite coordinate arrays with correct atom counts; unsupported/disconnected/failed cases reported; fixed environment repeats within documented geometry tolerance; no requirement that requested count always achieved.

#### C2 — Force-field optimization and geometry measures
Implement selected MMFF/UFF adapters with parameter checks, convergence status, energies and coordinate provenance; distance, angle, dihedral calculations. Gate: independent geometric fixtures (90° angle, linear singular case, translated distance), force-field mismatch cannot silently rank; iteration-limit outcome visible; original conformer immutable. Energy descent only tested where convergence/method justifies it; no universal guarantee.

#### C3 — Conformer comparison and 3D scene representation
Implement proper-rotation Kabsch, selected atom subset, mapping, optional toolkit symmetry mode and portable scene schema. Gate: rotation/translation near-zero RMSD, reflected noncoplanar case nonzero, degenerate and mismatched maps explicit; finite positions; source coordinates unchanged; same scene used for viewer and export. Distinguish conformer ID and molecule ID.

#### C4 — Declarative experiment runner
Implement typed pipeline, resource bounds, stable item order, durable state, record-level checkpoints, cancellation and restart. Gate: terminate mid-run, reopen/resume and match uninterrupted deterministic outputs; invalid config and changed input digests cannot resume; failed item not counted as success; actual child worker timeout test; no user code execution through manifest.

#### C5 — Scientific result and interchange pack
Implement CSV/JSON/SDF export with provenance sidecars, record/atom ordering guarantees, report generator and import verification. Gate: round-trip supported graph/stereo/isotope/charge and conformer metadata; export missing values explicitly; manifest digests verify; spreadsheet-safe CSV tested; malformed external tool output rejected; Markdown report values traceable to actual computed data.

### Campaign D — Interactive local laboratory

#### D1 — API and local app shell
Implement versioned API, static offline application, project opening, health, import/experiment job polling, structured errors and loopback security. Gate: real browser page launches after offline install; no external asset requests; malformed requests and unexpected origin/host rejected; API/CLI result parity; runtime not blocking on chemistry calculation.

#### D2 — Library manager
Implement import wizard, collections, table, sorting, filters, tags, revisions and duplicate grouping. Gate: browser automation imports mixed dataset, reviews errors, filters and tags, saves/reopens, verifies correct row/revision IDs; large tables paginated; keyboard reachable controls; missing state distinct from numeric zero.

#### D3 — Molecular inspector and editor
Implement 2D depiction and common atom/bond graph editing, graph sanitization preview, commit/reject, undo/redo and stereo/charge warning flows. Gate: user edits ordinary molecule and obtains actual new graph/descriptor result; invalid valence is rejected with original preserved; undo restores old depiction and data; stale asynchronous descriptor response cannot overwrite current revision. Do not emulate an entire external editor.

#### D4 — 3D viewer and comparative laboratory
Implement local viewer, orthographic fallback, conformer picker, labels, measurement, comparisons, query highlights and descriptor deltas. Gate: browser rotates/zooms actual conformer and selects atom pair; measured distance matches numeric service; fallback works with WebGL disabled; graph/conformer mismatch detected; two molecules with same fingerprint not falsely declared identical.

#### D5 — Experiment builder and report gallery
Implement typed operation form, input snapshot, seed/budget options, jobs/progress/cancel/resume and report download. Gate: browser runs genuine batch, sees partial errors, cancels and resumes, downloads verifiable report; invalid operation blocked; screenshot from actual workflow and no placeholder charts; accessible progress/error announcements.

### Campaign E — Scientific publishing and operational usability

#### E1 — Premium depiction themes
Implement four themes from §5.4, style tokens, vector depictions, captions, legends and automatic layout. Gate: actual contact sheet for representative molecules; independent visual review at target sizes; no clipped labels, stereo markers or invalid text; monochrome legible; exported labels match source data. Keep chemistry semantics invariant under themes.

#### E2 — Figure composer
Implement side-by-side figures, descriptor plots, highlighted substructures, annotated conformer panels, SVG/PNG exports and user-defined resolution. Gate: actual files open and parse; dimensions correct; SVG safe XML, paths inside expected bounds; axes/units visible; graph/revision and source metadata embedded or sidecar; no simulated plot data.

#### E3 — Educational animation pipeline
Implement deterministic frame scene definitions for molecule rotation, atom label reveal and comparisons; local frame renderer, optional FFmpeg encode, progress/cancel and source manifest. Gate: real short MP4 with expected frame count, fps, resolution and nonblank frames; absence of FFmpeg is clearly reported with frame-only export; no fake conformer interpolation presented as dynamics. Use only locally licensed assets.

#### E4 — Runnable example laboratory
Ship three complete projects: ordinary molecule identity/descriptor teaching collection; similarity and clustering demonstration; conformer/figure demonstration. Include one short lesson film spec and known expected output tables. Gate: clean CLI and browser execution from fresh project roots offline; expected numerical checks independently defined; actual reports and artifacts generated; no externally downloaded private/unclear dataset required.

#### E5 — Installation and operator experience
Implement PowerShell/Bash installers, explicit environment checks, launch shortcuts/commands, optional offline wheelhouse pack, troubleshooting and backup documentation. Gate: fresh installation Windows and Ubuntu, local paths with spaces, missing optional encoder and dependency failure produce actionable messages; uninstall does not remove projects; offline launch tested using network denial. Verify license notices and source links.

### Campaign F — Verification and release

#### F1 — Independent scientific oracles
Build separate formula/count, bit similarity, graph connectivity, rigid transform and cluster oracles; pin toolkit fixtures independently of production wrapper; metamorphic tests for atom reordering, translation, rotation, record order and cache identity. Gate: documented expected values and actual test runs, mutation/fault tests catch known injected faults; no circular test merely calling same implementation twice and declaring independent validation.

#### F2 — Adversarial input and failure audit
Test malformed SDF/CSV/SMILES, invalid SMARTS, enormous inputs, unicode and escaping, traversal, symlink escapes, CSV formula injection, stale UI, interrupted imports/exports, missing artifacts, cancellation, timeout, backup corruption and API origin checks. Gate: no silent corruption, explicit errors, no unexpected file access or code execution; findings and minimized regressions preserved. Do not claim comprehensive sandbox or security proof.

#### F3 — Performance and reproducibility baseline
Run deterministic 100/1,000/10,000 record workloads from benign fixtures (report unique versus repeated records); separate parsing, descriptors, fp, search, conformer and rendering costs. Record wall time, peak RSS, CPU, OS, Python/RDKit versions, workers, cache warm/cold, seeds and failures. Targets on declared ordinary 4-core/8GB machine: import+basic descriptors for 1,000 small records within 120s; exact search 10,000 cached fingerprints within 2s; local paginated UI responds within 500ms after warm start; peak memory below 2GB for standard 1,000-record run. These are unmeasured engineering goals; publish misses and never adjust workload or claim achieved without measurement. CI smoke uses generous timeout, not misleading hardware speed claims.

#### F4 — Complete cross-platform CI
Run clean installation, lint/types, unit/property/integration tests, browser tests, offline smoke, wheel packaging, manifest validation, examples and optional video smoke with encoder explicitly installed for that gate. Use maintained pinned actions with least permissions; run matrix on Windows and Ubuntu, actual supported Python versions. Preserve logs, test reports, screenshots and generated sample artifacts. Required tests cannot be marked skipped to obtain green. Optional dependency absent test is separate from required installed feature test. Gate: all required checks green on exact final commit, no cancelled/stale evidence accepted.

#### F5 — Release candidate and consolidation
Produce versioned wheel/sdist, source archive, examples, install guide, complete README with actual visuals and Mermaid architecture, changelog, schema docs, limitations, license notices, release manifest and evidence ledger. Independently verify candidate revision and PR checks before requesting merge. Release tag only if owner authorized. Gate: reproducible install from candidate artifacts; final acceptance checklist in §9; no unverified merges, no fabricated CI/screenshots or readiness. Label incomplete gates `BLOCKED` or `UNVERIFIED` and preserve code for continuation.

## 7. Expansion campaigns G–L (post-v1, full implementation gates)

Execute sequentially after F passes and the owner explicitly directs expansion. Each campaign adds its own schema/migration, tests, reproducible example, documentation and scoped evidence. Revalidate upstream contracts and complete integration checks at consolidated release boundaries. Every capability must have an actual operating implementation or a clearly reported blocker. The research scope in §1.2 applies throughout. Do not invent novelty, efficacy or scientific discovery claims.

### Campaign G — Molecular data quality, scalable libraries and graph indexing

#### G1 — Explicit standardization and equivalence views
Implement versioned optional derived views for fragment grouping, canonical tautomer representation and standardized representations, using documented toolkit policies where supported. Preview before applying, preserve all source records, log each transformation, handle unsupported cases and bound enumeration. Strict identity from A3 remains distinct; do not silently collapse distinct species or stereochemical records. Gate: tests compare charged/disconnected/isotope/stereo cases, show which differences are preserved in strict keys and which are grouped by explicit view, confirm repeated normalization is stable for declared idempotent profiles, and verify original input hashes never change. Export transformation trace and policy version.

#### G2 — Streaming collection ingestion and durable indexing
Implement resumable import batches with deterministic record identity scoped to import source and ordinal, staged validation, incremental indexing and progress. Design for at least 100,000 small records without keeping all molecules in memory; allow explicit operator limits. Maintain transaction-safe indexes by graph key, properties, tags and collection ID. Gate: crash during import, resume without duplicated or lost records, reconcile every input ordinal with a terminal status; mixed duplicate source records remain separately addressable; report peak memory and import time for 100k records on actual hardware. No silent sampling or deduplication.

#### G3 — Exact fingerprint acceleration
Implement packed bit-vector array scan, popcount and optional candidate filtering using the safe bound `min(a,b)/max(a,b)` for active-bit counts a,b (handle zero separately). Use immutable index generation keyed by fingerprint profile and input revision snapshot. Return the same exact results and deterministic ordering as B3. Gate: exhaustive reduced bit-vector comparison, threshold/tie boundaries, random library differential tests, corrupted/stale index detection, and actual benchmark against B3 with identical semantics. Reject optimization if it changes the result set; report speedup or lack thereof.

#### G4 — Scaffold and structural summaries
Implement toolkit-backed scaffold grouping for benign teaching collections, ring system summaries, connected-component decomposition and graph topology statistics. Specify scaffold algorithm, acyclic behavior and empty scaffold category. Expose side-by-side parent and scaffold depictions with actual mapping where available. Gate: hand-curated ring and chain fixtures, atom-order invariance, no assumption all scaffold members are chemically equivalent, empty scaffold separate from failure, group counts sum to valid inputs. Export group membership and method version. No target-conditioned scaffold optimization.

#### G5 — Project federation and library QA
Implement read-only multi-project library search using explicit local paths and snapshot IDs; optional verified merge imports into a new destination, conflict and source duplicate report, schema compatibility checker. Include stale-cache audit, broken source links and artifact verification. Gate: two projects with overlapping names but different IDs merge without loss; duplicate representations grouped without deleting provenance; source projects byte/record unchanged; crash leaves original projects intact; incompatible schema rejected. Verify indexes after restore and publish integrity report.

### Campaign H — Statistical cheminformatics and research methodology

#### H1 — Descriptor feature matrices and quality controls
Implement versioned numeric feature table export, explicit column order, units, missing masks, duplicate indicators and constant-column detection. Fit optional standardization using only designated training partition for predictive examples, recording mean/std and zero-variance handling. Gate: hand matrix fixtures, independent mean/variance checks, missing values not silently imputed, fit/transform separation, stable column order across runs and preserved record IDs. Provide CSV plus JSON schema/metadata; optional Parquet only after dependency/roundtrip checks.

#### H2 — Dimensionality reduction and exploratory maps
Implement PCA using stable SVD with documented sign ambiguity, explained variance and projection of held-out rows. Optional reproducible seeded embedding method only if dependencies and resource limits justified; label nonlinear embedding as exploratory. Interactive point plot links to actual molecules. Gate: known low-rank matrix, orthogonality/residual tolerances, repeated eigenvalues compared by subspace not basis, held-out rows do not refit model, metadata and source links verify. Do not claim clustering geometry corresponds to chemical function or biological properties.

#### H3 — Clustering, diversity and representative subsets
Implement deterministic agglomerative clustering with an explicitly chosen linkage and metric compatibility; retain G/B exact reference modes. Add seeded farthest-point selection and representative selection from existing benign collection, not generation of new compounds. Define tie handling, complexity, resource caps and sampled-versus-exact measures. Gate: small hand-computable cases, comparison against independent reference, permutation stability under immutable ID tie rule, objective recorded and no claim of global optimality without proof; large-matrix limits enforced. Show sensitivity to threshold and linkage.

#### H4 — Bounded educational statistical modeling
Implement an offline demonstration of supervised regression for benign physical-property teaching datasets (e.g. recorded simple bulk properties with licensed provenance), with transparent baseline models and no biologically targeted labels, toxicity/potency/safety prediction or compound optimization. A supplied dataset must have documented target meaning, units and allowed educational scope. Fit preprocessing on training data only; split by documented group to prevent duplicate/scaffold leakage, hold out final evaluation, report MAE/RMSE and sample counts against mean baseline, uncertainty limitations and domain of data. Gate: synthetic linear fixture and real permitted sample data provenance; leakage adversary detected; fixed seed split; no silent exclusion of errors; no promotion of unvalidated predictions to facts. Do not offer medical or synthesis recommendations.

#### H5 — Statistical reports and reproducibility cards
Implement report generator for preprocessing, samples, metric definitions, split IDs, baselines, charts and limitations. Add paired bootstrap confidence intervals where assumptions are met; specify independent sampling unit and fixed seed, decline small/invalid cases. Gate: hand-check metrics, bootstrap reproducibility, no fabricated uncertainty for missing evidence, all charts link to exact experiment artifact hashes. Include an explicit evidence statement: exploratory, executed, or externally validated; only use latter with actual evidence.

### Campaign I — Scientific interoperability and geometry analysis

#### I1 — Avogadro file interchange
Implement export/import of supported MOL/SDF and XYZ geometry exchange; document XYZ's missing bond/charge/stereo metadata. Use sidecar mapping and explicit loss reports; do not infer missing bonds as ground truth. Optional launch of a user-configured local editor using fixed argv, not arbitrary shell. Gate: actual round-trip using a supported installed external editor if available, independently inspect graph/coordinate preservation and lost fields; otherwise mark external execution unverified while file-level tests pass. No automatic upstream code installation.

#### I2 — Extended structural format adapters
Implement bounded parsing of MOL V2000/V3000 features supported by selected toolkit and basic PDB coordinate-only educational viewing for local nonbiological molecular records. Preserve coordinate units, labels and source metadata, reject unsupported records or clearly label partial import; do not infer macromolecular bonding or implement protein-target workflows. Gate: public-domain or owner-created fixtures with independently known atoms/coordinates; malformed counts/truncated records rejected; roundtrip graph where representation supports it; no hidden format conversions.

#### I3 — Conformer ensembles and comparison
Implement ensemble tables, within-molecule energy ranking limited to identical graph, force-field and method configuration, RMSD-based grouping, conformer diversity and selection by stated heuristic. Use bounded jobs and explicit atom mapping; no Boltzmann population claim without justified thermodynamic model. Gate: independent transformed and permuted coordinate fixtures, verify rank handling for nonconvergence and incompatible energy units, stable representative selection, ensemble count and failure counts exact. Report method-dependent limitations.

#### I4 — Geometric descriptors and surface views
Implement radius of gyration, principal moments and selected toolkit 3D descriptors with mass-weighting choice, coordinate revision and units. Provide educational van der Waals sphere-union visual approximation (not solvent accessible surface unless properly implemented), section view and bounding extents. Gate: analytic symmetric and asymmetric point/mass fixtures, translation/rotation invariance, eigenvalue degeneracy handling, valid axis labels, visual sphere radii traceable to documented table. Reject nonfinite or missing coordinates; no inferred biochemical interactions.

#### I5 — External-result import and scientific comparison
Implement read-only import of a narrow documented schema for externally produced geometry/energy results for benign teaching molecules. Preserve method, software version, basis/units where applicable, convergence, input hash and source; distinguish experimental, externally calculated and internally calculated. No executable external files, no quantum solver requirement. Gate: fixture imports with unit conversions independently checked, incomparable methods explicitly separated, malformed and incomplete records produce diagnostics, external results never attributed to AetherMolecule computation. Export comparison with provenance.

### Campaign J — Reproducible computational experiments and AetherGrid

#### J1 — Versioned experiment DAG
Extend C4 to an acyclic typed pipeline graph with named input/output ports, allowed operations, content hashes and deterministic topological ordering. No scripts or dynamic code from manifests. Plan before execution; detect cycles, unknown ops, type mismatch and incompatible input revisions. Gate: branching/merging DAG fixtures, cycle rejection, independently verified output equivalence to sequential operations, restart after partial branch completion, cache invalidation when any upstream dependency changes.

#### J2 — Parallel local batch execution
Implement bounded process pool for record-independent jobs, stable per-item seeds, single publication authority, cancellation and retry rules for explicit transient failures. No exactly-once computation promise; authoritative result is committed once per run/item. Gate: compare 1 versus N workers on same fixture, deterministic results within declared numerical tolerance, kill worker mid-item, no duplicate authoritative result, recover durable status, memory and CPU budget observed. Benchmark wall time, process overhead and oversubscription; report any regressions.

#### J3 — AetherGrid adapter
Inspect actual AetherGrid APIs and accepted workload profiles before implementation; define a versioned approved chemistry profile for independent benign descriptor, fingerprint and conformer batches. No arbitrary remote code, shell or silent deployment. Send immutable input digests/configuration and record worker environment; validate results against schema and expected IDs, reject stale leases and incompatible method versions. Gate: actual coordinator+worker execution if available, compare local and remote results with correct tolerance, retry and stale result adversaries, mixed CPU nodes, disconnected worker status. If sibling API unavailable, implement tested local transport seam and label real integration blocked, not complete. No sibling repository changes without authorization.

#### J4 — Experiment archive and result integrity
Implement content-addressed run bundles, exact input snapshots, schema version, environment lock, provenance manifests and replay command. Include integrity verifier and report comparison classifying bitwise versus tolerance-based differences. Gate: verify exported archive from fresh project, alter a single byte and detect, resume only compatible input/config, compare replay on supported platforms, preserve negative results. No claim that a hash validates scientific truth.

#### J5 — Reproducible benchmark laboratory
Implement benchmark suite for import, exact search, descriptor batches, geometry, archive and UI response with fixed benign datasets and separate cold/warm runs. Record raw trials, median, spread, failures, hardware and versions; compare B/G/J baselines with equal semantics. Gate: no cherry-picking or mixed workloads, benchmark checker flags missing metadata and invalid baselines, independent rerun confirms stated results within measured variability. Scale targets chosen based on evidence; no unsupported SOTA claim.

### Campaign K — Scientific graphics and Aether creative ecosystem

#### K1 — Advanced figure layout and typography
Implement publication composer with grid/panels, captions, legends, scalebars where geometrically meaningful, reference links and consistent styles. Include grayscale and color-vision-safe modes, local fonts with licenses, Unicode and Greek labels. Gate: rendered contact sheets reviewed for overlap, clipping and readability; SVG viewBox/units correct; measured lengths not inferred from arbitrary perspective projection; all graph/descriptor content linked to source revision. Export editable figure configuration and PNG/SVG.

#### K2 — Animated scientific scenes
Implement bounded timeline with deterministic frame sampling, camera keyframes, rigid rotations, selection highlights and transitions between separate structures clearly marked as comparisons. Do not imply molecular motion, reaction mechanism or simulated dynamics when none was computed. Gate: exact frame count, camera interpolation endpoint checks, labels persist and fit, actual FFmpeg render and frame review, rerender deterministic visual data within declared raster tolerance. Provide 16:9 and 9:16 presets.

#### K3 — Local narrated educational presentations
Implement optional imported WAV narration, user-provided subtitle timing and optional locally installed Kokoro adapter (verify actual model/voice licenses and tool interface). No voice cloning or remote API requirement. Synchronize frames and captions from declared timestamps, mix audio with FFmpeg using bounded arguments, retain silent fallback. Gate: actual 30-second benign educational video, verify stream duration and subtitle bounds via ffprobe, missing voice handled, no generated scientific claim without traceable data. Document licenses and install path.

#### K4 — AetherScholar and video-engine interchange
Inspect actual sibling repos before choosing adapters. Export versioned figure and clip bundles with source references, captions, graph/revision IDs, PNG/SVG/MP4 paths, manifests and accessible alt text. Implement actual import or handoff demo for at least one available consumer (AetherScholar, AetherRendering, AetherMotionStudio), keeping AetherMolecule independent. Gate: real end-to-end file transfer and consumer render/import evidence if supported; otherwise report precise blocked integration, not invented API. No writing sibling repos without approval. Use scientific and asset provenance through transformations.

#### K5 — Educational project templates and report authoring
Ship editable templates for molecular representation, isomers, geometry, fingerprint similarity and descriptive statistics, with generated figures and short videos from real results. Provide Markdown report authoring and static HTML package with locally embedded resources. Gate: all templates execute offline from clean project, values independently checked, charts and captions match run outputs, no missing external links required for viewing; distinguish diagrams and computed structures from experimental observations.

### Campaign L — Materials education, extensibility and native performance

#### L1 — Periodic geometry teaching module
Implement a small read-only unit cell representation (lattice vectors in angstrom, fractional positions, elements, explicit periodicity) and import a constrained, documented CIF subset via inspected library. Reject unsupported disorder, occupancy or symmetry assumptions rather than guessing; expand symmetry only if validated with established library, otherwise label input as explicit sites. Compute cell volume `|det(A)|`, metric tensor and fractional-to-Cartesian transform. Gate: analytic cubic/orthorhombic/skew cell fixtures, nonzero determinant validation, roundtrip coordinates, unsupported symmetry clear, no claim of material stability or synthesis feasibility.

#### L2 — Periodic visualization and geometric measurements
Implement supercell replication within strict size cap, cell outline, selectable sites, periodic distances using a verified closest-image method for supported lattices (componentwise rounding alone is not generally correct for skew cells). Use independently enumerated reference search with safe bounds or established validated implementation. Gate: orthogonal and skew cases including a rounding counterexample, translation invariance by lattice vectors, replication counts, no incorrect bond inference, labels and units. Restrict highly ill-conditioned lattices or unsupported cells explicitly. No energetics, material synthesis, or hazardous materials optimization.

#### L3 — Compiled exact kernels and capability detection
Profile actual workloads first. Where justified, optimize bitset scan, geometry or rendering via vectorized NumPy or optional native extension; CPU fallback always authoritative and installation remains functional without compiler/GPU. Optional GPU for batched numeric kernels only after hardware discovery and exact/tolerance contract; do not move chemistry perception to a speculative GPU implementation. Gate: differential oracle across boundary sizes, zero/all-one bitsets, unaligned/tail cases, diverse CPU features; actual benchmarks, fallback forced tests, unavailable hardware marked unverified, no fabricated CUDA performance.

#### L4 — Typed extension SDK and trusted adapter registry
Implement versioned extension interfaces for benign descriptors, figure layouts and import/export formats. Extensions are local operator-installed, explicitly trusted code, not executable inputs uploaded through UI. Validate declared capabilities, dependency versions, output schema, provenance and compatibility. Provide a built-in example (element count descriptor or figure theme) with tests. Gate: incompatible extension rejected, missing optional module cleanly reported, wrong output caught, no auto-discovery/execution of unknown project files, extension cannot silently override core identity policy. Do not claim untrusted plugin sandboxing.

#### L5 — Research Edition consolidation
Integrate G–L migrations, docs, all examples, performance evidence, UI and adapters. Re-run all A–L required gates on consolidated commit, independent adversarial review, reproducibility matrix and actual releases. Publish feature availability table separating core, optional installed, hardware-verified and blocked. Gate: install from wheel, restore old project, offline workflow, full tests and actual browser/media artifacts, no regressions in initial scientific contracts. Provide tagged release only with owner approval and merge only after exact-head checks. Record open limitations honestly.

## 8. Verification strategy and evidence ledger

### 8.1 Independent oracle catalogue

| Contract | Independent or differential test |
|---|---|
| Graph identity | curated equivalent SMILES and distinct charge/isotope/stereo fixtures; verify provenance not conflated |
| Formula / simple masses | manual element-count calculations and fixed expected isotope masses with documented tolerance |
| Fingerprint similarity | Python sets / integer bit counts, exhaustive small bit patterns, empty sets, ties |
| Substructure | hand-checked matches and no-matches; explicit stereochemical cases |
| Conformer geometry | finite atom-mapped coordinates; rigid transform analytic fixtures; nonconvergence handling |
| Kabsch | analytic rotations/translations, mirrored noncoplanar points, degenerate rank |
| Clustering | explicit adjacency matrix and traversal; transitive chain counterexample |
| Statistics | tiny hand-computed data, missing masks, leakage/duplicates, independent formula |
| Persistence | transaction interruption, missing/corrupt blobs, immutable revision roundtrip |
| Parallel workflows | serial reference, worker kill, duplicate retry, stale result, cancel/resume |
| Rendering | verify real image size/content, visible legends, data/scene alignment, human visual review |
| Periodic geometry | explicit lattice-image enumeration with validated bounds on test fixtures |

Tests must use independent oracles where feasible and be clear where evidence is toolkit differential rather than independent scientific validation. Never declare a proof or formal verification unless an actual appropriate checker or complete proof supports it. Record numerical tolerances in tests with justification. Distinguish algorithm correctness from model validity and from empirical measurements.

### 8.2 Mandatory adversarial cases

1. Equivalent graph but distinct source records; duplicate source name with different graphs; stale revision cache after edit.
2. Enantiomer, isotope, charge state, unspecified stereo, disconnected salt, invalid valence, empty input, unsupported elements.
3. Invalid SMARTS, zero matches, excessive query, timeout; maximum matches exceeded must not look complete.
4. Exact fingerprint ties at threshold, empty vectors and incompatible fingerprints; collisions do not imply identity.
5. Seeded conformer request returns fewer structures, unsupported optimization, nonconvergence, incompatible force-field energy comparisons.
6. Mirrored coordinates, mismatched atom order, no finite coordinates, degenerate geometry and improper rotation.
7. Crash between writing artifact and transaction commit; database rollback; cancellation during worker compute; cache config changes.
8. Path escape, malformed archive, formula injection, unsafe SVG text, huge records, unexpected API origins and local file leakage.
9. Browser stale responses and WebGL-disabled fallback; network-denied launch and missing FFmpeg.
10. Post-v1: preprocessing leakage, invalid group split, periodic skew rounding counterexample, incompatible remote worker, duplicated result, unavailable GPU and untrusted plugin file.

### 8.3 Evidence file format

Maintain `docs/verification/ledger.jsonl` and human summary. Each entry contains stage ID, claim, exact commit SHA, environment, command, input/fixture digests, expected acceptance rule, observed result, artifact/log path, evidence class (`reasoned`, `executed`, `CI-verified`, `external-verified`), status (`PASS`, `FAIL`, `PARTIAL`, `BLOCKED`, `UNVERIFIED`), limitation and next action. Append new entries instead of rewriting history. A PASS for older commit cannot establish a changed feature. Re-run invalidated gates. Record CI run URL and exact head. Do not use fabricated timestamps, performance metrics, screenshots or results.

## 9. Definition of done

Initial A–F acceptance: installation and doctor on both supported OSes; offline loopback UI; actual valid/invalid record import and persistence; audited identity and revision semantics; descriptor registry with units and provenance; exact fingerprint search and verified SMARTS; seeded conformer generation with failure handling; usable 2D and 3D/fallback editor/inspector; experiment cancel/resume; verifiable exports; actual example reports and images and installed-FFmpeg video smoke; independent scientific tests; negative input and persistence checks; actual browser flows; complete current CI; complete documentation; explicitly marked external and hardware limitations. No fake completion.

Expansion acceptance: all initial contracts survive, every G–L stage has implementation evidence and actual examples, optional dependency gates verified in declared supported environment, integrations tested with real consumer or accurately blocked, all migrations backward compatible or explicitly versioned and documented, independent release audit complete. No unsupported medical, chemical safety, synthesis, scientific discovery or performance claims.

### 9.1 Suggested execution order and scope control

A1–A5 → B1–B5 → C1–C5 → D1–D5 → E1–E5 → F1–F5. Prepare minimal UI in D after authoritative services exist. Run targeted tests immediately after each kernel or persistence change; integrate at campaign boundaries. Reserve costly full matrix for final candidate and required repair checks. Do not defer core security boundaries to F. If a two-day target cannot fit all gates, preserve verified functionality and name exactly which gates remain. Do not redefine v1 scope behind the owner's back or claim complete merely because files exist. The target is ambitious; it is not a measured schedule or promise.

After v1 is accepted and owner directs, execute G, H, I, J, K, L in order. A0 and adapter availability checks precede any external integration. Keep atomic coherent commits, preserve history, use a feature branch and draft PR; do not merge without verified checks and authorization. Never rewrite a live branch used by another agent. Before each new session inspect current branch/head, open PRs, CI and evidence ledger, then continue from the first unmet gate rather than re-reading and rebuilding completed campaigns.

## 10. Repository agent instructions (proposed AGENTS.md / CLAUDE.md)

```markdown
# AetherMolecule engineering rules

Read the current implementation specification, stage ledger, and repository state.
Core-code-first; one authoritative chemistry service; no fake frontend calculations.
Use RDKit and validated numerical libraries rather than reimplementing chemistry perception.
Preserve graph identity, charge, isotope, stereo, provenance and immutable revisions.
Never treat fingerprints as unique identity or computed descriptors as measured properties.
Conformer algorithms and energy models are estimates; report failure and convergence.
Keep examples benign, educational and non-targeted; preserve the specification's scientific scope.
No operational wet-lab guidance, biological optimization, or invented experimental data.
CPU-first, offline after install, Windows and Ubuntu, bounded processes, local-only interface.
Respect all dependency/data/model licenses; no automatic unknown code execution.
Use approved work manifests, no arbitrary Python/shell through UI.
Use actual independent/differential tests and scoped verification during work.
Full CI on exact release candidate; no weakened tests or skipped required gates.
Preserve existing source/history; no sibling repo mutation without authorization.
No unsupported performance, scientific, security, or readiness claims.
Report real evidence, blocked features and remaining limitations; never fabricate logs.
```

Keep `CLAUDE.md` as a short pointer to the same authoritative `AGENTS.md` and this handoff. Do not maintain diverging instructions.

## 11. Starting prompt — new implementation session

Copy the following text into a new chat and attach this Markdown file. Create or initialize the target repository if needed before starting; the session must verify actual repository existence and permissions.

```text
Execute the attached AetherMolecule Master Implementation Handoff end to end.

Use UCS-Pro R7, Trillion Developer++, Algorithm Foundry, Cognitive Expansion Operator v2.0, OmO Controller, Aether Synthesis, Adversarial Reviewer, Assurance Kernel and any other relevant available skills. Activate Trillion Protocol.

Target repository:
https://github.com/SaridakisStamatisChristos/AetherMolecule

Inspect the actual repository, current branch, CI, existing instructions and installed capabilities. Read the attached specification in full. Execute A0, including real dependency/license verification and RDKit smoke tests, then implement Campaigns A–F, all subcampaigns A1–F5, in full.

Follow core-code-first development. Build a genuinely usable local-first CPU-capable molecular informatics and scientific visualization laboratory for Windows and Ubuntu. Reuse RDKit and established chemistry algorithms rather than reimplementing chemistry perception or cloning Avogadro. Deliver molecular identity and revisions, validated file imports, a compound library, descriptors, exact fingerprint similarity, bounded substructure search, seeded conformers, numerical geometry, a real local interactive editor and 3D/fallback viewer, durable experiments, verifiable scientific reports and actual graphics/video exports.

Preserve every scientific, graph, numerical, provenance, resource, persistence and reproducibility contract in the handoff. Keep the application within the defined benign educational and data-centric chemistry scope. No target-conditioned drug or hazardous compound design, invented chemical efficacy/safety claims, or operational wet-lab protocols. No placeholders, fabricated benchmarks, fake screenshots, weakened tests, skipped required verification or unsupported readiness claims.

Make autonomous engineering decisions. Use scoped tests during development; reserve the complete CI matrix for final integration and necessary repairs. Verify actual browser workflows and actual rendered artifacts. Keep CPU-only operation mandatory, GPU optional, no paid APIs or runtime cloud dependencies.

Preserve repository history and licenses. Do not modify sibling repositories or merge unverified changes. Deliver the verified v1.0 release candidate with working examples, documentation, installation commands, test/CI evidence and release artifacts. If execution constraints prevent completion, preserve all work and list exact outstanding gates.

Campaigns G–L are fully specified in Section 7 for later execution. Do not begin them before A–F are complete unless explicitly directed. Execute without routine questions.
```

## 12. Expansion prompt — after verified A–F

```text
Continue AetherMolecule using the attached Master Implementation Handoff, Section 7. Inspect actual current main, feature branches, open PRs, latest CI and the causal evidence ledger. Reconcile any incomplete gates from A–F first. Preserve verified work.

Use UCS-Pro R7, Trillion Developer++, Algorithm Foundry, Cognitive Expansion Operator v2.0, OmO Controller, Aether Synthesis, Adversarial Reviewer, Assurance Kernel and other applicable available skills. Activate Trillion Protocol.

Execute G–L (G1–L5) sequentially in full under their existing scientific scope, numerical and provenance contracts. Use scoped checks per stage; perform complete final regression and integration matrix on the exact consolidated revision. Inspect the actual sibling repositories before any adapters, do not modify them without explicit authorization, and distinguish real integration evidence from mock transport or unavailable tooling. Hardware-dependent results must come from actual hardware execution; no fabricated GPU or performance claims.

Produce a verified Research Edition release candidate with migration tests, real experiments, publication-quality graphics, evidence ledger, actual CI, documentation and explicitly stated limitations. Do not merge unverified changes. If blocked by a real dependency or unavailable execution capability, preserve completed work and identify the specific remaining gate rather than manufacturing completion.
```

## 13. Decisions, limitations and open questions

This handoff chose a data-centric molecular laboratory over a conventional audio studio or general molecular editor. RDKit is the preferred chemistry backend; Avogadro is an optional interoperability tool. SQLite and a loopback browser UI are selected for portability and speed of development. CPU-first computation is a hard requirement; actual native wheel compatibility and software-rendering behavior must be established at A0. FFmpeg and Kokoro are optional integrations with independently checked installations and licenses. All example commands, schema names, performance targets and architecture choices are specifications, not observed implementation results. The actual target repository, dependency installations, CI, benchmarks, UI, physical LAN and GPU have not been verified by the author of this handoff. No repository has been changed. The document is a planning artifact and cannot certify scientific validity, security or production readiness. Future engineering must produce evidence before those claims.
