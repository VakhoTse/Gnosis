# ADR-0005: Contributions through forks and pull requests

- **Status:** Accepted
- **Date:** 2026-12-18
- **Deciders:** VakhoTse

## Context

There is one original repository and a small team. Outside changes must be reviewable before they reach `main`, and a fork must stay visibly linked to the original.

## Decision

Every change reaches `main` through a pull request with one approval from the other developer. Outside contributors work in a GitHub fork and open pull requests to the original repository. `main` blocks direct pushes, force pushes, and deletion.

## Consequences

This is a norm enforced by the license and by GitHub's visibility, not a technical lock. Cost: review time is on the critical path, so pull requests stay small and one task each.
