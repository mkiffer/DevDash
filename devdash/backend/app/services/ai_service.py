# app/services/ai_service.py
from typing import List, Optional

from anthropic import AsyncAnthropic

# Each user brings their own Anthropic API key. The browser sends it with every
# chat message, it is used for that one request, and it is never stored or
# logged here. DevDash's own key is no longer used for chat.

# Models users can pick from. The IDs are checked against this list before any
# call to Anthropic, so the frontend can't send an arbitrary model string.
AVAILABLE_MODELS = [
    {
        "id": "claude-haiku-5-5",
        "label": "Claude Haiku 5.5",
        "description": "Fastest and cheapest",
    },
    {
        "id": "claude-sonnet-5-5",
        "label": "Claude Sonnet 5.5",
        "description": "Balanced speed, quality and cost",
    },
    {
        "id": "claude-opus-5-5",
        "label": "Claude Opus 5.5",
        "description": "Most capable, highest cost",
    },
]
AVAILABLE_MODEL_IDS = {model["id"] for model in AVAILABLE_MODELS}
DEFAULT_MODEL = "claude-sonnet-5-5"

# Hard latency ceiling: the chat route is served by Lambda behind an API Gateway
# HTTP API, whose integration timeout maxes out at 30s. Anything slower than that
# reaches the user as a 504 no matter how the Lambda is configured, so this
# service is tuned for a bounded response time rather than maximum depth:
#   - effort "low" keeps adaptive thinking short (all three models accept it)
#   - a modest max_tokens caps how long generation can run
#   - the client timeout stops a slow call before API Gateway gives up
# Streaming would lift this constraint properly, but it needs SSE support end to
# end (API Gateway, Mangum, and the frontend), which is a larger change.
MAX_TOKENS = 2048
EFFORT = "low"
REQUEST_TIMEOUT_SECONDS = 25


class AIService:
    async def get_response(
        self,
        message: str,
        api_key: str,
        model: str = DEFAULT_MODEL,
        conversation_history: Optional[List[dict]] = None,
    ) -> str:
        if model not in AVAILABLE_MODEL_IDS:
            raise ValueError(f"Unsupported model: {model}")

        # Convert conversation history to Anthropic format
        messages = []
        if conversation_history:
            for msg in conversation_history:
                role = "user" if msg["role"] == "user" else "assistant"
                messages.append({"role": role, "content": msg["content"]})

        # Add the new message
        messages.append({"role": "user", "content": message})

        # A client per request, because the key belongs to whoever sent this
        # message. No retries: a retry could push the call past API Gateway's
        # 30 s limit, and a rejected key won't start working on a second try.
        client = AsyncAnthropic(
            api_key=api_key,
            max_retries=0,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        async with client:
            response = await client.messages.create(
                model=model,
                messages=messages,
                max_tokens=MAX_TOKENS,
                # Left at the default display ("omitted") because the UI renders
                # assistant text only.
                thinking={"type": "adaptive"},
                output_config={"effort": EFFORT},
            )

        # content is a list of blocks and the first one is not necessarily text —
        # with thinking enabled a ThinkingBlock can come first, so select by type
        # rather than indexing.
        return "".join(block.text for block in response.content if block.type == "text")
