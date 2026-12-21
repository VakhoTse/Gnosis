import argparse
import asyncio
from pathlib import Path

from sqlalchemy.orm import Session

from gnosis.config import Settings
from gnosis.db.connection import migrate
from gnosis.keys import load_gemini_key
from gnosis.nerve_files import load_nerve_dir
from gnosis.providers.gemini import GeminiAdapter
from gnosis.providers.ollama import OllamaAdapter
from gnosis.services.turns import TurnResult, run_turn

DEFAULT_NERVES_DIR = Path(__file__).resolve().parents[2] / "nerves" / "core"


def format_summary(result: TurnResult, model: str) -> str:
    injected = ", ".join(result.injected) if result.injected else "(none)"
    suppressed = (
        ", ".join(f"{slug} ({reason})" for slug, reason in result.suppressed)
        if result.suppressed
        else "(none)"
    )
    unavailable = (
        ", ".join(f"{slug} (missing {', '.join(missing)})" for slug, missing in result.unavailable)
        if result.unavailable
        else "(none)"
    )
    lines = [
        f"Turn: {result.turn_id}",
        f"Model: {model}",
        f"Prompt hash: {result.prompt_hash}",
        f"Injected ({len(result.injected)}): {injected}",
        f"Suppressed ({len(result.suppressed)}): {suppressed}",
        f"Unavailable ({len(result.unavailable)}): {unavailable}",
    ]
    if result.usage is not None:
        lines.append(f"Tokens: {result.usage.prompt_tokens} in / {result.usage.output_tokens} out")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gnosis", description="Run one turn from the command line."
    )
    parser.add_argument("message", help="message to send")
    parser.add_argument(
        "--disable",
        action="append",
        default=[],
        metavar="SLUG",
        help="turn off a nerve by slug (repeatable)",
    )
    parser.add_argument(
        "--nerve-dir",
        default=None,
        help="directory of nerve files (default: nerves/core)",
    )
    parser.add_argument("--conversation", default=None, help="continue an existing conversation id")
    parser.add_argument(
        "--local-only",
        action="store_true",
        help="use only local models from the fallback chain",
    )
    return parser


async def run_cli(args: argparse.Namespace) -> TurnResult:
    settings = Settings()
    engine = migrate(settings.gnosis_data_dir)
    ollama = OllamaAdapter(settings.ollama_base_url)
    gemini = GeminiAdapter(load_gemini_key)
    try:
        nerve_dir = Path(args.nerve_dir) if args.nerve_dir else DEFAULT_NERVES_DIR
        nerves = load_nerve_dir(nerve_dir)
        with Session(engine) as session:
            result = await run_turn(
                session=session,
                adapters={"ollama": ollama, "gemini": gemini},
                settings=settings,
                message=args.message,
                nerves=nerves,
                disabled=set(args.disable),
                conversation_id=args.conversation,
                local_only=args.local_only,
            )
            session.commit()
        return result
    finally:
        await ollama.aclose()
        await gemini.aclose()
        engine.dispose()


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = asyncio.run(run_cli(args))
    print(result.reply)
    print()
    print(format_summary(result, result.model or Settings().chat_model))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
