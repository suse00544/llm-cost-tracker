"""
Drop-in wrappers for OpenAI and Anthropic clients that automatically track costs.

Usage:
    from llm_cost_tracker import wrap_openai
    import openai

    client = wrap_openai(openai.OpenAI())
    # Use client as normal - all calls are automatically tracked
"""

from typing import Optional
from .tracker import get_tracker, CostTracker


def wrap_openai(client, tracker: Optional[CostTracker] = None):
    """
    Wrap an OpenAI client to automatically track token usage and costs.

    Args:
        client: An openai.OpenAI() instance
        tracker: Optional CostTracker instance. Uses default if not provided.

    Returns:
        The same client with patched chat.completions.create method.

    Example:
        import openai
        from llm_cost_tracker import wrap_openai

        client = wrap_openai(openai.OpenAI())
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": "Hello!"}]
        )
        # Cost is automatically tracked!
    """
    if tracker is None:
        tracker = get_tracker()

    original_create = client.chat.completions.create

    def tracked_create(*args, **kwargs):
        response = original_create(*args, **kwargs)

        # Extract token usage from response
        if hasattr(response, "usage") and response.usage:
            model = getattr(response, "model", kwargs.get("model", "unknown"))
            input_tokens = response.usage.prompt_tokens or 0
            output_tokens = response.usage.completion_tokens or 0

            tracker.track(
                provider="openai",
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )

        return response

    client.chat.completions.create = tracked_create

    # Also wrap async if available
    if hasattr(client, "beta") and hasattr(client.beta, "chat"):
        pass  # Future: wrap beta/streaming endpoints

    return client


def wrap_anthropic(client, tracker: Optional[CostTracker] = None):
    """
    Wrap an Anthropic client to automatically track token usage and costs.

    Args:
        client: An anthropic.Anthropic() instance
        tracker: Optional CostTracker instance. Uses default if not provided.

    Returns:
        The same client with patched messages.create method.

    Example:
        import anthropic
        from llm_cost_tracker import wrap_anthropic

        client = wrap_anthropic(anthropic.Anthropic())
        response = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1024,
            messages=[{"role": "user", "content": "Hello!"}]
        )
        # Cost is automatically tracked!
    """
    if tracker is None:
        tracker = get_tracker()

    original_create = client.messages.create

    def tracked_create(*args, **kwargs):
        response = original_create(*args, **kwargs)

        # Extract token usage from response
        if hasattr(response, "usage") and response.usage:
            model = getattr(response, "model", kwargs.get("model", "unknown"))
            input_tokens = response.usage.input_tokens or 0
            output_tokens = response.usage.output_tokens or 0

            tracker.track(
                provider="anthropic",
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )

        return response

    client.messages.create = tracked_create
    return client


def wrap_google(client, tracker: Optional[CostTracker] = None):
    """
    Wrap a Google GenerativeAI model to automatically track token usage and costs.

    Args:
        client: A google.generativeai.GenerativeModel instance
        tracker: Optional CostTracker instance. Uses default if not provided.

    Returns:
        The same client with patched generate_content method.

    Example:
        import google.generativeai as genai
        from llm_cost_tracker.wrappers import wrap_google

        model = wrap_google(genai.GenerativeModel("gemini-2.5-pro"))
        response = model.generate_content("Hello!")
        # Cost is automatically tracked!
    """
    if tracker is None:
        tracker = get_tracker()

    original_generate = client.generate_content

    def tracked_generate(*args, **kwargs):
        response = original_generate(*args, **kwargs)

        # Extract token usage from response
        if hasattr(response, "usage_metadata") and response.usage_metadata:
            model_name = getattr(client, "model_name", "unknown")
            # Strip "models/" prefix if present
            if model_name.startswith("models/"):
                model_name = model_name[7:]

            input_tokens = getattr(response.usage_metadata, "prompt_token_count", 0) or 0
            output_tokens = getattr(response.usage_metadata, "candidates_token_count", 0) or 0

            tracker.track(
                provider="google",
                model=model_name,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )

        return response

    client.generate_content = tracked_generate
    return client
