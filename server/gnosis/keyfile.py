import base64
import binascii
import contextlib
import hashlib
import json
import os
import tempfile
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

DEFAULT_KEY_FILE = Path.home() / ".config" / "gnosis" / "keys.enc"
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SALT_BYTES = 16
_NONCE_BYTES = 12


class KeyFileError(Exception):
    pass


def _derive_key(passphrase: str, salt: bytes) -> bytes:
    if not passphrase:
        raise KeyFileError("a passphrase is required to open the key file")
    return hashlib.scrypt(
        passphrase.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=32,
    )


class EncryptedKeyFile:
    def __init__(self, path: str | Path | None = None, passphrase: str | None = None) -> None:
        self.path = Path(path) if path is not None else DEFAULT_KEY_FILE
        self._passphrase = passphrase

    def _pass(self, passphrase: str | None) -> str:
        value = self._passphrase if passphrase is None else passphrase
        if value is None:
            raise KeyFileError("a passphrase is required to open the key file")
        return value

    def _read_keys(self, passphrase: str) -> dict[str, str]:
        if not self.path.exists():
            return {}
        try:
            envelope = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(envelope, dict) or envelope.get("version") != 1:
                raise KeyFileError("key file has an unexpected format")
            salt = base64.b64decode(envelope["salt"])
            nonce = base64.b64decode(envelope["nonce"])
            ciphertext = base64.b64decode(envelope["ciphertext"])
            cipher = AESGCM(_derive_key(passphrase, salt))
            plaintext = cipher.decrypt(nonce, ciphertext, None)
            data = json.loads(plaintext.decode("utf-8"))
        except KeyFileError:
            raise
        except (OSError, ValueError, KeyError, TypeError, InvalidTag, binascii.Error) as exc:
            raise KeyFileError("could not open key file: wrong passphrase or damaged file") from exc
        if not isinstance(data, dict) or not all(
            isinstance(key, str) and isinstance(value, str) for key, value in data.items()
        ):
            raise KeyFileError("key file has an unexpected format")
        return data

    def _write_keys(self, passphrase: str, keys: dict[str, str]) -> None:
        salt = os.urandom(_SALT_BYTES)
        nonce = os.urandom(_NONCE_BYTES)
        plaintext = json.dumps(keys, sort_keys=True).encode("utf-8")
        ciphertext = AESGCM(_derive_key(passphrase, salt)).encrypt(nonce, plaintext, None)
        envelope = {
            "version": 1,
            "salt": base64.b64encode(salt).decode("ascii"),
            "nonce": base64.b64encode(nonce).decode("ascii"),
            "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
        }
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        descriptor, temp_name = tempfile.mkstemp(prefix=".keys-", dir=self.path.parent)
        try:
            os.fchmod(descriptor, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                handle.write(json.dumps(envelope))
            os.replace(temp_name, self.path)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(temp_name)
            raise

    def get(self, provider: str, passphrase: str | None = None) -> str | None:
        return self._read_keys(self._pass(passphrase)).get(provider)

    def set(self, provider: str, api_key: str, passphrase: str | None = None) -> None:
        provider = provider.strip()
        api_key = api_key.strip()
        if not provider:
            raise ValueError("provider name is required")
        if not api_key:
            raise ValueError("API key is required")
        secret = self._pass(passphrase)
        keys = self._read_keys(secret)
        keys[provider] = api_key
        self._write_keys(secret, keys)

    def delete(self, provider: str, passphrase: str | None = None) -> bool:
        secret = self._pass(passphrase)
        keys = self._read_keys(secret)
        if provider not in keys:
            return False
        del keys[provider]
        self._write_keys(secret, keys)
        return True

    def providers(self, passphrase: str | None = None) -> list[str]:
        return sorted(self._read_keys(self._pass(passphrase)))
