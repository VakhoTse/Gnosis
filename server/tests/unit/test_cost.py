import pytest

from gnosis.cost import Price, estimate_cost, price_in_force, validate_price

OLD = Price(
    provider="gemini",
    model="gemini-3.5-flash-lite",
    input_per_million=1.0,
    output_per_million=2.0,
    effective_from="2026-01-01",
)
NEW = Price(
    provider="gemini",
    model="gemini-3.5-flash-lite",
    input_per_million=3.0,
    output_per_million=4.0,
    effective_from="2026-01-15",
)


def test_estimate_cost_covers_input_and_output_tokens() -> None:
    assert estimate_cost(1_000_000, 0, 0.5, 2.0) == 0.5
    assert estimate_cost(0, 500_000, 0.5, 2.0) == 1.0
    assert estimate_cost(1_000_000, 500_000, 1.0, 2.0) == 2.0
    assert estimate_cost(0, 0, 1.0, 2.0) == 0.0


def test_estimate_cost_rejects_negative_values() -> None:
    with pytest.raises(ValueError):
        estimate_cost(-1, 0, 1.0, 2.0)
    with pytest.raises(ValueError):
        estimate_cost(0, -1, 1.0, 2.0)
    with pytest.raises(ValueError):
        estimate_cost(1, 1, -1.0, 2.0)
    with pytest.raises(ValueError):
        estimate_cost(1, 1, 1.0, -2.0)


def test_price_change_in_the_middle_of_a_month() -> None:
    prices = [OLD, NEW]
    before = price_in_force(prices, "2026-01-10")
    boundary = price_in_force(prices, "2026-01-15")
    after = price_in_force(prices, "2026-01-20")
    assert before == OLD
    assert boundary == NEW
    assert after == NEW
    assert (
        estimate_cost(1_000_000, 500_000, before.input_per_million, before.output_per_million)
        == 2.0
    )
    assert (
        estimate_cost(1_000_000, 500_000, after.input_per_million, after.output_per_million) == 5.0
    )
    assert price_in_force(prices, "2025-12-31") is None
    assert price_in_force([], "2026-01-10") is None


def test_validate_price_normalizes_date_and_rejects_bad_values() -> None:
    price = validate_price(
        provider=" gemini ",
        model=" gemini-3.5-flash-lite ",
        input_per_million=1,
        output_per_million=2,
        effective_from="2026-01-01",
    )
    assert price == OLD
    with pytest.raises(ValueError):
        validate_price(
            provider="gemini",
            model="m",
            input_per_million=-1,
            output_per_million=0,
            effective_from="2026-01-01",
        )
    with pytest.raises(ValueError):
        validate_price(
            provider="gemini",
            model="m",
            input_per_million=0,
            output_per_million=0,
            effective_from="not-a-date",
        )
    with pytest.raises(ValueError):
        validate_price(
            provider="",
            model="m",
            input_per_million=0,
            output_per_million=0,
            effective_from="2026-01-01",
        )
