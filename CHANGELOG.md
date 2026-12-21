# Changelog

All notable changes to this project are recorded here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses semantic versions. A change that breaks an existing gnosis
export is a major version.

## [Unreleased]

### Added

- Repository baseline: `NOTICE`, `CONTRIBUTING.md`, `CHANGELOG.md`.
- Decision records 0001 to 0006 in `docs/decisions`.
- Hardware record in `docs/runbooks/hardware.md`.
- Copy for the embedding helper download prompt (ADR-0007).

### Security

- Recorded that Ollama listens on all interfaces on the development machine
  (ADR-0006), a deliberate exception to the "local only" rule.

## [0.1.0] - planned

First working product: the server (settings, database, Ollama adapter, cloud
adapter, engine, one turn from the command line, usage and cost, login, API,
event stream, fallback, nerve versions, compaction, onboarding) followed by the
website (shell, login, onboarding, chat with streaming, queue and stop, failure
cards, Why panel, provider setup).
