from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

LOCAL_PROVIDERS = frozenset({"ollama"})


@dataclass(frozen=True)
class Price:
    provider: str
    model: str
    input_per_million: float
    output_per_million: float
    effective_from: str


def normalize_date(value: str) -> str:
    return date.fromisoformat(value).isoformat()


def validate_price(
    *,
    provider: str,
    model: str,
    input_per_million: float,
    output_per_million: float,
    effective_from: str,
) -> Price:
    provider = provider.strip()
    model = model.strip()
    if not provider:
        raise ValueError("provider is required")
    if not model:
        raise ValueError("model is required")
    if input_per_million < 0 or output_per_million < 0:
        raise ValueError("prices must not be negative")
    return Price(
        provider=provider,
        model=model,
        input_per_million=float(input_per_million),
        output_per_million=float(output_per_million),
        effective_from=normalize_date(effective_from),
    )


def estimate_cost(
    input_tokens: int,
    output_tokens: int,
    input_per_million: float,
    output_per_million: float,
) -> float:
    if input_tokens < 0 or output_tokens < 0:
        raise ValueError("token counts must not be negative")
    if input_per_million < 0 or output_per_million < 0:
        raise ValueError("prices must not be negative")
    return (input_tokens * input_per_million + output_tokens * output_per_million) / 1_000_000


def price_in_force(prices: Sequence[Price], on_date: str) -> Price | None:
    target = normalize_date(on_date)
    eligible = [price for price in prices if price.effective_from <= target]
    if not eligible:
        return None
    return max(eligible, key=lambda price: price.effective_from)
