# ADR-0007: Download prompt for the embedding helper (copy spec)

- **Status:** Accepted
- **Date:** 2026-12-18
- **Deciders:** VakhoTse

## Context

Before a turn can search memories by meaning, the embedding model
(`nomic-embed-text:v1.5`, 274 MB installed, 768 dimensions) must be on the
computer. Ollama downloads model files only on request, and the plan requires
the user to see what is downloaded, its size, the free space, and the memory it
will use before agreeing.

## Decision

The copy shown when the embedding helper is not installed:

Request (one or two sentences, plain words):

> Gnosis can add a small helper that lets it find things you saved by what they
> mean, not just the exact words you type. It is a one-time download of about
> 275 MB — download it now?

Buttons: **Download (275 MB)** and **Not now**.

Shown before the user agrees:

| Line | Value |
|---|---|
| What it is for | Find your saved notes and memories by meaning |
| Size | Live size from Ollama; 275 MB when unknown (installed size 274 MB) |
| Space it needs | The download size; recommend at least 500 MB free |
| Free space on this computer | Shown live, e.g. "You have 63 GB free." |
| If space is short | "There is not enough free space. This needs about 275 MB. Free up some space, then try again." Download stays disabled |
| Runs on | This computer only; nothing is sent anywhere |
| Memory while in use | About 300 MB, shown next to the computer's total memory |
| Can it be undone | Yes — remove it later in Settings; a cancelled download can resume |

If the user says no:

> That's fine — nothing has been downloaded. Gnosis will still keep your notes
> and memories, but it will only find them by the exact words you type. You can
> add the helper whenever you like in Settings → Providers.

## Consequences

The size line reads the real figure from Ollama and only falls back to "about
275 MB" if the catalogue does not report it. The copy uses no technical terms
(no "embedding", "model", "vector"). Without the helper, saving and listing
memories still work; only meaning-based search is unavailable.
