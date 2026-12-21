# ADR-0008: Cloud provider is Gemini

- **Status:** Accepted
- **Date:** 2026-12-19
- **Deciders:** VakhoTse

## Context

The plan left the cloud provider open between Gemini and OpenRouter until Day 10.
The owner chose Gemini's direct API. It must implement the same adapter
interface as Ollama, and its key must stay out of the settings file, repository,
logs, traces, and browser.

## Decision

Use the Gemini API under `https://generativelanguage.googleapis.com/v1beta` with
the `x-goog-api-key` header:

- `POST /models/{model}:streamGenerateContent?alt=sse` for streamed chat,
  including function calls and function responses in message parts;
- `POST /models/{model}:batchEmbedContents` for embeddings, requesting 768
  dimensions by default to match Gnosis memory vectors;
- `GET /models` for the model list and `GET /models/{model}` for capabilities.

The default cloud chat model is `gemini-3.5-flash-lite`, the fastest model in
Google's docs on 2026-12-19. It is configurable through
`GEMINI_CHAT_MODEL` (`Settings.gemini_chat_model`).

Errors map to distinct provider error types: `ProviderKeyMissing`
(`key_missing`), `ProviderKeyRejected` (`key_rejected`), `ProviderRateLimited`
(`rate_limit`), `ProviderUnavailable` (`unavailable`), `ProviderTimeout`
(`timeout`), and `ModelNotInstalled` (`model_missing`). Key failures name
Gemini without repeating the key or provider response text.

## Consequences

Gemini uses the same stream, tool, embedding, usage, and error contract as
Ollama; recorded fixtures live in `server/tests/fixtures/gemini/`. Gemini
responses have no Ollama load or evaluation durations, so those usage fields
are zero while token counts are recorded. Model IDs change over time, so the
default must be updated when Google retires it. Users should check Google's
data-use terms for their account type.
