import json

import pytest

from gnosis import config
from gnosis.keyfile import EncryptedKeyFile, KeyFileError

PASSPHRASE = "correct horse battery staple"


def test_roundtrip_encrypts_key_and_restricts_permissions(tmp_path) -> None:
    path = tmp_path / "gnosis" / "keys.enc"
    store = EncryptedKeyFile(path)
    store.set("gemini", "AIza-secret-value", passphrase=PASSPHRASE)
    assert path.exists()
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.parent.stat().st_mode & 0o777 == 0o700
    raw = path.read_text()
    assert "AIza-secret-value" not in raw
    assert "gemini" not in raw
    envelope = json.loads(raw)
    assert envelope["version"] == 1
    assert set(envelope) == {"version", "salt", "nonce", "ciphertext"}
    assert store.get("gemini", passphrase=PASSPHRASE) == "AIza-secret-value"
    assert store.get("openrouter", passphrase=PASSPHRASE) is None
    assert store.providers(passphrase=PASSPHRASE) == ["gemini"]


def test_wrong_or_missing_passphrase_fails_without_overwriting(tmp_path) -> None:
    path = tmp_path / "keys.enc"
    store = EncryptedKeyFile(path)
    store.set("gemini", "old", passphrase=PASSPHRASE)
    with pytest.raises(KeyFileError):
        store.get("gemini", passphrase="wrong")
    with pytest.raises(KeyFileError):
        store.get("gemini", passphrase="")
    with pytest.raises(KeyFileError):
        EncryptedKeyFile(path).get("gemini")
    with pytest.raises(KeyFileError):
        store.set("gemini", "new", passphrase="wrong")
    assert store.get("gemini", passphrase=PASSPHRASE) == "old"


def test_delete_and_damaged_file(tmp_path) -> None:
    path = tmp_path / "keys.enc"
    store = EncryptedKeyFile(path)
    assert store.get("gemini", passphrase=PASSPHRASE) is None
    store.set("gemini", "one", passphrase=PASSPHRASE)
    store.set("openrouter", "two", passphrase=PASSPHRASE)
    assert store.providers(passphrase=PASSPHRASE) == ["gemini", "openrouter"]
    assert store.delete("gemini", passphrase=PASSPHRASE) is True
    assert store.delete("gemini", passphrase=PASSPHRASE) is False
    assert store.providers(passphrase=PASSPHRASE) == ["openrouter"]
    with pytest.raises(ValueError):
        store.set("gemini", "   ", passphrase=PASSPHRASE)
    path.write_text("not json")
    with pytest.raises(KeyFileError):
        store.get("openrouter", passphrase=PASSPHRASE)


def test_key_passphrase_is_read_from_environment(monkeypatch) -> None:
    monkeypatch.delenv("GNOSIS_KEY_PASSPHRASE", raising=False)
    assert config.key_passphrase() is None
    monkeypatch.setenv("GNOSIS_KEY_PASSPHRASE", "runtime-pass")
    assert config.key_passphrase() == "runtime-pass"
