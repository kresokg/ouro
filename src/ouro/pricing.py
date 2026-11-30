"""Per-model prices in USD per million tokens, used for the cost shown after each task.

Claude prices are built in. Models on your own machine (ollama/, lmstudio/, or a provider you
mark `local: true`) cost $0. For any other model, add its price under `prices:` in config.yaml:

    prices:
      openai/<model>: [1.00, 4.00, 0.10]   # input, output, cache read (example numbers)

Without a price the cost is unknown: ouro says so and only the turn limit applies.
"""

from __future__ import annotations

from typing import Any

# input, output, cache read. Cache writes are billed at 1.25x input.
PRICES: dict[str, tuple[float, float, float]] = {
    "claude-fable-5-2": (8.00, 40.00, 0.20),
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "claude-opus-5": (5.00, 25.00, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10),
    "claude-sonnet-5": (2.00, 10.00, 0.20),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
}
_CLAUDE_FALLBACK = PRICES["claude-opus-5-5"]  # an unlisted Claude model is priced high, not free


def _price_tuple(value: Any) -> tuple[float, float, float]:
    if isinstance(value, dict):
        return (float(value.get("input", 0)), float(value.get("output", 0)),
                float(value.get("cache_read", value.get("input", 0))))
    vals = [float(v) for v in value]
    if len(vals) == 2:
        vals.append(vals[0])
    if len(vals) != 3:
        raise ValueError(f"a price is [input, output] or [input, output, cache_read] per million tokens, got {value!r}")
    return vals[0], vals[1], vals[2]


def price_for(model: str, overrides: dict[str, Any] | None = None, *, local: bool = False
              ) -> tuple[float, float, float] | None:
    """The price of a model, or None when ouro doesn't know it."""
    if overrides and model in overrides:
        return _price_tuple(overrides[model])
    bare = model.split("/", 1)[1] if model.startswith("anthropic/") else model
    if overrides and bare in overrides:
        return _price_tuple(overrides[bare])
    if local:
        return (0.0, 0.0, 0.0)
    if bare in PRICES:
        return PRICES[bare]
    if "/" not in bare and bare.startswith("claude"):
        return _CLAUDE_FALLBACK
    return None


def cost_usd(model: str, usage: Any, overrides: dict[str, Any] | None = None, *,
             local: bool = False) -> float | None:
    price = price_for(model, overrides, local=local)
    if price is None:
        return None
    inp, out, cache_read = price

    def get(key: str) -> int:
        return getattr(usage, key, None) or 0

    return (
        get("input_tokens") * inp
        + get("output_tokens") * out
        + get("cache_read_input_tokens") * cache_read
        + get("cache_creation_input_tokens") * inp * 1.25
    ) / 1_000_000
