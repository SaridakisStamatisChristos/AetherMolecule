# Evidence status
Initial foundation, not a release candidate. No stage is declared closed.
A0: local standalone smoke executed; target OS matrix, license closure and rendering dependency decision pending.
A1: packaging, install scripts and scoped CI; clean wheel install unverified.
A2: SMILES, CSV and MOL/SDF import, raw input digest, record-level errors and worker timeout implemented; streaming/offset completeness, strict malformed cases and resource/memory enforcement outstanding.
A3: versioned canonical graph, append-only edits, explicit revision checkout and revision cache separation implemented; parent view, mapping, undo/redo UX and full roundtrip oracles outstanding.
A4: SQLite, collection membership, tags schema, input blobs and backup verification implemented; crash/fault tests, migrations, backup failure cleanup, artifact coverage and restore gate outstanding.
A5: doctor, init, import, list, inspect, analytics and verify/backup CLI implemented; wheel invocation and typed parity gates outstanding.
B1–B5: descriptor/fingerprint/similarity/SMARTS/clustering kernels; caches for descriptor/fingerprint; collection filters, matrix, stats/plots, full oracles and highlighting pending.
C1–C3: conformer and geometry kernels; durable scenes, explicit optimization provenance and full geometry acceptance pending.
C4–C5, D1–D5, E1–E5, F1–F5: release gates open.
G–L not started.
No performance, security, or scientific validity claims. CI is scoped to the current kernels and persistence, not the complete release gate.
