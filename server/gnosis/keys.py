import argparse
import asyncio
import getpass

from gnosis.config import Settings, key_passphrase
from gnosis.keyfile import EncryptedKeyFile, KeyFileError
from gnosis.providers.base import ProviderError
from gnosis.providers.gemini import GeminiAdapter

PROVIDERS = ("gemini",)


def prompt_passphrase(*, confirm: bool) -> str:
    configured = key_passphrase()
    if configured:
        return configured
    first = getpass.getpass("Key file passphrase: ")
    if not first:
        raise KeyFileError("passphrase must not be empty")
    if confirm:
        second = getpass.getpass("Confirm passphrase: ")
        if first != second:
            raise KeyFileError("passphrases do not match")
    return first


def load_gemini_key() -> str | None:
    passphrase = key_passphrase()
    if not passphrase:
        return None
    try:
        return EncryptedKeyFile().get("gemini", passphrase=passphrase)
    except KeyFileError:
        return None


async def check_gemini_key(key: str, settings: Settings) -> None:
    adapter = GeminiAdapter(lambda: key)
    try:
        capabilities = await adapter.get_capabilities(settings.gemini_chat_model)
        if "completion" not in capabilities:
            raise ProviderError(
                f"Gemini model {settings.gemini_chat_model} cannot generate content"
            )
    finally:
        await adapter.aclose()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gnosis.keys", description="Store provider keys in the encrypted key file."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    set_parser = commands.add_parser("set", help="test and store a provider key")
    set_parser.add_argument("provider", choices=PROVIDERS)
    set_parser.add_argument(
        "--no-verify",
        action="store_true",
        help="store the key without calling the provider",
    )
    delete_parser = commands.add_parser("delete", help="remove a provider key")
    delete_parser.add_argument("provider", choices=PROVIDERS)
    commands.add_parser("list", help="list providers that have a stored key")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    store = EncryptedKeyFile()
    try:
        if args.command == "set":
            settings = Settings()
            passphrase = prompt_passphrase(confirm=not store.path.exists())
            key = getpass.getpass(f"{args.provider.capitalize()} API key: ").strip()
            if not key:
                print("No key entered; nothing saved.")
                return 1
            if not args.no_verify:
                asyncio.run(check_gemini_key(key, settings))
                print(f"Key accepted by {settings.gemini_chat_model}.")
            store.set(args.provider, key, passphrase=passphrase)
            print(f"Stored {args.provider} key in {store.path}.")
            return 0
        if args.command == "delete":
            passphrase = prompt_passphrase(confirm=False)
            removed = store.delete(args.provider, passphrase=passphrase)
            if removed:
                print(f"Removed {args.provider} key.")
            else:
                print(f"No {args.provider} key stored.")
            return 0
        passphrase = prompt_passphrase(confirm=False)
        providers = store.providers(passphrase=passphrase)
        print("\n".join(providers) if providers else "(no keys stored)")
        return 0
    except KeyFileError as exc:
        print(f"Key file error: {exc}")
        return 1
    except ProviderError as exc:
        print(f"Key check failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
