# ADR-0009: Provider keys in an encrypted key file

- **Status:** Accepted
- **Date:** 2026-12-19
- **Deciders:** VakhoTse

## Context

The plan requires provider keys to stay out of the settings file and to live in
the operating system keychain or an encrypted key file. This computer has
`secret-tool` and a keyring, but the owner chose the encrypted file with a
passphrase supplied at runtime.

## Decision

Store keys in `~/.config/gnosis/keys.enc`, managed by
`gnosis.keyfile.EncryptedKeyFile` and the hidden-input CLI
`python -m gnosis.keys` (`set`, `list`, `delete`).

The file is a JSON envelope with a format version, random 16-byte salt, random
12-byte nonce, and AES-256-GCM ciphertext of the provider-to-key JSON map. The
32-byte encryption key is derived from the passphrase with scrypt
(N=2^14, r=8, p=1). The directory is mode 0700, the file mode 0600, and writes
use a temporary file followed by an atomic replace.

The passphrase is supplied at runtime through `GNOSIS_KEY_PASSPHRASE` or a
hidden prompt. Environment reads stay in `gnosis/config.py`; the passphrase is
never written to the settings file or repository. `gnosis.keys set` tests the
key against Gemini before saving it, hides key input, and never prints the key.

## Consequences

Provider keys are never stored in plaintext on disk. Losing the passphrase makes
the stored keys unrecoverable; they must be deleted and entered again. The
server or settings UI must supply or prompt for the passphrase at runtime, and
an unreadable or missing passphrase is reported as a missing key until unlock
flow wiring is added. Changing the KDF or cipher requires a new file version and
an ADR.
