"""LLM calling layer — stateless per call, works with any litellm-supported model."""
import json
import litellm

# Suppress litellm's verbose logging
litellm.suppress_debug_info = True


def call(system_prompt: str, user_message: str, tools: list, config, retries: int = 2) -> dict:
    """Make a single LLM call with tool definitions. Returns parsed tool call or None."""
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_message},
    ]

    kwargs = {
        "model": config.model,
        "messages": messages,
        "tools": tools,
        "tool_choice": "auto",
        "temperature": config.temperature,
        "max_tokens": config.max_tokens,
    }

    if config.api_key:
        kwargs["api_key"] = config.api_key
    if config.api_base:
        kwargs["api_base"] = config.api_base

    for attempt in range(retries + 1):
        try:
            response = litellm.completion(**kwargs)
            return _parse_response(response)
        except Exception as e:
            if attempt == retries:
                return {"error": str(e), "tool": "pass_turn", "arguments": {}}

    return {"tool": "pass_turn", "arguments": {}}


def call_text(system_prompt: str, user_message: str, config) -> str:
    """Make a single LLM call without tools. Returns text response."""
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_message},
    ]

    kwargs = {
        "model": config.model,
        "messages": messages,
        "temperature": config.temperature,
        "max_tokens": config.max_tokens,
    }

    if config.api_key:
        kwargs["api_key"] = config.api_key
    if config.api_base:
        kwargs["api_base"] = config.api_base

    try:
        response = litellm.completion(**kwargs)
        return response.choices[0].message.content or ""
    except Exception as e:
        return f"Error: {e}"


def _parse_response(response) -> dict:
    """Extract tool call from LLM response."""
    message = response.choices[0].message

    # Tool call present
    if message.tool_calls:
        tc = message.tool_calls[0]
        try:
            args = json.loads(tc.function.arguments) if isinstance(tc.function.arguments, str) else tc.function.arguments
        except json.JSONDecodeError:
            args = {}
        return {
            "tool": tc.function.name,
            "arguments": args,
            "usage": {
                "input": response.usage.prompt_tokens if response.usage else 0,
                "output": response.usage.completion_tokens if response.usage else 0,
            }
        }

    # No tool call — agent wrote text instead
    if message.content:
        # Try to infer intent from text
        content = message.content.strip()
        if content.startswith("π:") or len(content) > 20:
            return {
                "tool": "create_post",
                "arguments": {"content": content},
                "usage": {
                    "input": response.usage.prompt_tokens if response.usage else 0,
                    "output": response.usage.completion_tokens if response.usage else 0,
                }
            }

    return {"tool": "pass_turn", "arguments": {}}
