# Public interface
The HTTP service binds to 127.0.0.1 only. GET requests identify a project using the launch-time alias in the project query parameter; unknown aliases are rejected. POST requires a same-origin Origin header and X-AMOL-CSRF from /api/v1/session. Responses use strict JSON and typed errors (code/message/details/request_id). HTTP jobs return job_id; poll /api/v1/jobs/{id}; run resume must track its job until terminal state. No arbitrary server paths through HTTP. CLI paths are explicit operator inputs.
| Service | CLI | HTTP route |
|---|---|---|
| Project metadata | serve / init | GET project, health |
| Import preview | preview-import PROJECT FILE --format csv | POST import-preview |
| Import | import PROJECT FILE | POST import |
| Paginated collection | page PROJECT | GET records |
| Inspect revision | inspect PROJECT RECORD | GET records/{id} |
| Descriptors / fingerprint | descriptors / fingerprint | GET records/{id}/descriptors or fingerprint |
| Exact search | similar / search | POST similarity / substructure |
| Analysis | analyze | POST analyze |
| Parent view | parent-view | POST records/{id}/parent-view |
| Conformers / alignment | conformers / align | POST records/{id}/conformers, align |
| Figure / plot / render | figure / plot / render | POST figure, plot, records/{id}/render |
| Run / resume / cancel / status / export | corresponding commands | POST runs and runs/{id}/action, GET runs/{id} |
| Backup/restore/verify/replay/verify-pack | local operator CLI | deliberately not browser filesystem actions |
CLI list retains the older compact list contract; page matches HTTP pagination. API includes history in inspect; SDK and CLI share the record fields. Machine-readable outputs are JSON; errors nonzero. Browser-only editing/tagging functions also have SDK methods. This is a local trusted-operator interface, not a multi-tenant API.
