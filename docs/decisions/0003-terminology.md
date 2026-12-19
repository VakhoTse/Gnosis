# ADR-0003: Product terminology

- **Status:** Accepted
- **Date:** 2026-12-18
- **Deciders:** VakhoTse

## Context

The product needs words for its parts that are consistent in the interface, the code, the tests, and the documentation. A metaphor that drifts between documents confuses users and contributors.

## Decision

Use these words everywhere: **nerve** (one behavior rule), **neuron** (the 3D object for a nerve), **synapse** (a stored link between nerves), **axon** (the curve drawn for a synapse), **region** (one of the four functional groups), **turn** (one user message and its reply), **trace** (what was given to the model), **injected / suppressed / unavailable / used by tool** (the only allowed labels for what happened to a nerve).

## Consequences

One vocabulary across UI, API, code, and docs. The interface never says a rule caused a sentence; it says the rule was injected. Influence is measured only by replay.
