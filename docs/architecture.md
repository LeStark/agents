# How an agent fits into the catalog

The manifest in `agents/<id>/agent.json` is the source of truth. The public index is derived. The runtime reads a coordinator and its specialists from separate TOML files. A specialist profile is an available role, not a promise that the client will spawn it.

| Location | Responsibility |
| --- | --- |
| `agents/<id>/codex/` | Runtime-specific profiles |
| `agents/<id>/docs/` | Setup, use and version history |
| `skills/` | LeStark workflows and resources |
| `src/` | Shared implementation, included when packaging |
| `vendor/` | Pinned upstream content and provenance |
| `tools/`, `schemas/` | Manifest checks and builds |
| `tests/` | Isolated checks with synthetic inputs |
| `dist/` | Generated downloads, ignored by Git |

Only Codex is implemented. Adding another runtime requires an adapter, manifest support and tests. Do not mark a client supported because it happens to read Markdown.

## Publication boundary

A tagged release is built from tracked source files. Local profiles, tokens, private data and build caches do not belong to the release. Keep read-only validation separate from the job authorized to publish. Do not run research on live data in CI.
