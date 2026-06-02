"""
Pricing table for major LLM providers.

Prices are in USD per 1 million tokens.
Format: { "model_name": {"input": price_per_1M, "output": price_per_1M} }

Last updated: 2026-06-01
"""

# OpenAI pricing (per 1M tokens)
OPENAI_PRICING: dict[str, dict[str, float]] = {
    # GPT-4.1 family
    "gpt-4.1": {"input": 2.00, "output": 8.00},
    "gpt-4.1-mini": {"input": 0.40, "output": 1.60},
    "gpt-4.1-nano": {"input": 0.10, "output": 0.40},
    # GPT-4o family
    "gpt-4o": {"input": 2.50, "output": 10.00},
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    # o-series (reasoning)
    "o3": {"input": 2.00, "output": 8.00},
    "o3-mini": {"input": 1.10, "output": 4.40},
    "o4-mini": {"input": 1.10, "output": 4.40},
    # GPT-4 legacy
    "gpt-4-turbo": {"input": 10.00, "output": 30.00},
    "gpt-4": {"input": 30.00, "output": 60.00},
    # GPT-3.5
    "gpt-3.5-turbo": {"input": 0.50, "output": 1.50},
}

# Anthropic pricing (per 1M tokens)
ANTHROPIC_PRICING: dict[str, dict[str, float]] = {
    # Claude 4 family
    "claude-opus-4": {"input": 15.00, "output": 75.00},
    "claude-opus-4-0": {"input": 15.00, "output": 75.00},
    "claude-sonnet-4": {"input": 3.00, "output": 15.00},
    "claude-sonnet-4-0": {"input": 3.00, "output": 15.00},
    "claude-sonnet-4-6": {"input": 3.00, "output": 15.00},
    # Claude 3.5 family
    "claude-sonnet-4-20250514": {"input": 3.00, "output": 15.00},
    "claude-3-5-sonnet-20241022": {"input": 3.00, "output": 15.00},
    "claude-3-5-haiku-20241022": {"input": 0.80, "output": 4.00},
    # Claude 3 family
    "claude-3-opus-20240229": {"input": 15.00, "output": 75.00},
    "claude-3-sonnet-20240229": {"input": 3.00, "output": 15.00},
    "claude-3-haiku-20240307": {"input": 0.25, "output": 1.25},
}

# Google Gemini pricing (per 1M tokens)
GOOGLE_PRICING: dict[str, dict[str, float]] = {
    # Gemini 2.5
    "gemini-2.5-pro": {"input": 1.25, "output": 10.00},
    "gemini-2.5-flash": {"input": 0.15, "output": 0.60},
    # Gemini 2.0
    "gemini-2.0-flash": {"input": 0.10, "output": 0.40},
    # Gemini 1.5
    "gemini-1.5-pro": {"input": 1.25, "output": 5.00},
    "gemini-1.5-flash": {"input": 0.075, "output": 0.30},
}

# DeepSeek pricing (per 1M tokens)
DEEPSEEK_PRICING: dict[str, dict[str, float]] = {
    "deepseek-chat": {"input": 0.27, "output": 1.10},
    "deepseek-reasoner": {"input": 0.55, "output": 2.19},
    "deepseek-coder": {"input": 0.14, "output": 0.28},
}

# Mistral pricing (per 1M tokens)
MISTRAL_PRICING: dict[str, dict[str, float]] = {
    "mistral-large-latest": {"input": 2.00, "output": 6.00},
    "mistral-medium-latest": {"input": 2.70, "output": 8.10},
    "mistral-small-latest": {"input": 0.20, "output": 0.60},
    "codestral-latest": {"input": 0.30, "output": 0.90},
    "open-mistral-nemo": {"input": 0.15, "output": 0.15},
}

# Combined pricing table
PRICING: dict[str, dict[str, float]] = {
    **OPENAI_PRICING,
    **ANTHROPIC_PRICING,
    **GOOGLE_PRICING,
    **DEEPSEEK_PRICING,
    **MISTRAL_PRICING,
}


def get_cost(model: str, input_tokens: int, output_tokens: int) -> float | None:
    """
    Calculate the cost for a given model and token counts.

    Returns the cost in USD, or None if the model is not in the pricing table.
    Uses prefix matching: if "gpt-4o-2024-08-06" is not found, tries "gpt-4o".
    """
    prices = _resolve_pricing(model)
    if prices is None:
        return None

    cost = (input_tokens * prices["input"] + output_tokens * prices["output"]) / 1_000_000
    return round(cost, 8)


def _resolve_pricing(model: str) -> dict[str, float] | None:
    """Resolve pricing for a model, trying exact match first, then prefix matching."""
    # Exact match
    if model in PRICING:
        return PRICING[model]

    # Prefix match: find the longest key that is a prefix of the model string
    best_match = None
    best_len = 0
    for key in PRICING:
        if model.startswith(key) and len(key) > best_len:
            best_match = key
            best_len = len(key)

    if best_match:
        return PRICING[best_match]

    return None


def list_models() -> list[str]:
    """Return all supported model names."""
    return sorted(PRICING.keys())
