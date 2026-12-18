# ADR-0002: Vanilla Angular with Three.js as the only added library

- **Status:** Accepted
- **Date:** 2026-12-18
- **Deciders:** VakhoTse

## Context

The website must stay small and fast on low-end hardware, and the 3D view must not fight the framework's change detection.

## Decision

Angular with standalone components, signals for local state, and OnPush change detection everywhere. No component library at the start; a small set of shared components is written by the team. Three.js is the only third-party library added at the start.

## Consequences

Full control of rendering cost and bundle size, and no library upgrade treadmill. Cost: more UI code is written by hand, and each new dependency needs a decision record.
