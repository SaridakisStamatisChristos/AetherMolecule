# Evidence status — ongoing A–F implementation
Initial foundation, not a release candidate. No stage is declared fully closed.
- A0: standalone Linux smoke and Windows/Ubuntu Python 3.11/3.12 CI smoke succeeded at 7a351316d0ae; full bundled license inventory and renderer decision acceptance pending.
- A1: pinned runtime dependencies, scripts and CI; wheel/sdist clean install, offline wheelhouse and full lock/asset manifest pending.
- A2: SMILES, CSV and MOL/SDF import, raw input digest, record-level errors and worker timeout implemented; streaming/offset completeness, strict malformed cases and memory enforcement outstanding.
- A3: versioned canonical graph, append-only edits, explicit revision checkout, editor and revision cache separation implemented; parent view, mapping audit and full roundtrip oracles outstanding.
- A4: SQLite migrations, collection membership, tags, input and report/render blobs, backup verification implemented; crash/fault tests, consistent backup failure cleanup and restore gate outstanding.
- A5: core CLI, SDK and serve/render/run/exports; wheel invocation and typed parity gates outstanding.
- B1–B5: descriptor/fingerprint/similarity/SMARTS/clustering kernels; caches, filters and highlighted searches; exact matrix/statistics/plots, complete pagination and reference fixtures remain.
- C1–C3: conformer and geometry kernels, durable conformer sets, CPU projection; full optimization and geometry acceptance pending.
- C4–C5: snapshot experiments, fenced publication, record checkpoints, cancellation/resume and CSV/JSON/SDF/Markdown exports; scoped CI passed f1ad2ff1f340. Crash recovery, real in-flight cancellation, full metadata roundtrip, multiworker mode and reproducibility pack gates outstanding.
- D1–D5: local HTTP application, import, filters, graph editor, revision navigation, CPU 3D viewer, comparison, experiments and report downloads implemented; real browser/video scoped run pending, plus full UX/stale/keyboard/cancel-resume/compare alignment gates.
- E1–E3: four themes, SVG/PNG and FFmpeg rotation implementation; actual visual review, figure composer and full video progress/frame fallback outstanding.
- E4–E5: initial teaching project and installer scripts; remaining examples, offline wheelhouse, clean target OS operator tests outstanding.
- F1–F5: scoped independent tests exist, but full adversarial, performance, cross-platform browser/video, offline, packaging and release gates open.
G–L not started. No performance, security, or scientific validity claims. Do not merge as v1.0.
