# ADR-0006: Ollama listens on all interfaces on the development machine

- **Status:** Accepted
- **Date:** 2026-12-18
- **Deciders:** VakhoTse

## Context

Ollama has no authentication. The plan requires it to bind `127.0.0.1:11434` in every mode. On this computer it is configured as `OLLAMA_HOST=0.0.0.0:11434` through a systemd drop-in, so any device on the local network can reach it without credentials.

## Decision

Keep `0.0.0.0:11434` on the development machine, by explicit owner decision. Gnosis itself always calls Ollama at `127.0.0.1:11434`. The rule in the plan (Ollama bound to loopback) still applies to every packaged build and every other machine.

## Consequences

This is a deliberate exception, not a pattern to copy. Anyone on the local network can use the models, read model names, and pull models. Revisit if the machine joins an untrusted network. Verify the listening address after every update with `ss -ltn | grep 11434`.
