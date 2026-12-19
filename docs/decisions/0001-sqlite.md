# ADR-0001: SQLite with sqlite-vec instead of PostgreSQL

- **Status:** Accepted
- **Date:** 2026-12-18
- **Deciders:** VakhoTse

## Context

This is a single-user workspace on one computer. There is no database server to install, no port to protect, and a backup must be one file that a user can copy. Vectors are needed for memory and document search.

## Decision

Use one SQLite file with the sqlite-vec extension. All SQL lives behind repositories in `server/gnosis/db/`, so the storage engine can be replaced without touching the engine or the API.

## Consequences

No server process and no credentials to manage; the whole gnosis is one file. Cost: writes are serialized, so long-running jobs must not hold transactions. If multi-user support is ever needed, the repository interface is the seam to replace.
