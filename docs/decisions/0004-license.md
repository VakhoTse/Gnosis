# ADR-0004: License: GPL-3.0

- **Status:** Accepted
- **Date:** 2026-12-18
- **Deciders:** VakhoTse

## Context

The project is public and should stay open. GPL-3.0 requires source release when a modified version is distributed, without the network-use clause of AGPL-3.0.

## Decision

License the project under GPL-3.0. Keep `LICENSE`, `NOTICE`, and a fork rule in `CONTRIBUTING.md`.

## Consequences

Distributed modifications must publish their source under GPL-3.0. Private modified use does not by itself require publishing. Cost: a lawyer should review this before public release, and a contributor agreement is recommended so a commercial license stays possible.
