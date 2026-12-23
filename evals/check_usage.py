"""Synthetic usage tests. No provider credentials or network requests required."""
import asyncio
import os
from types import SimpleNamespace
from unittest.mock import patch, AsyncMock

import httpx

from backend.planner import interpret
from .check_phase8 import report


async def check():
    state = SimpleNamespace(search={}, results=[], offer=None)
    url = "https://example.invalid/v1"
    os.environ.update(GENIE_PROVIDER="gemini", GEMINI_API_KEY="test-only", GENIE_LLM_URL=url)
    valid = {"usage": {"prompt_tokens": 200, "completion_tokens": 50},
             "choices": [{"message": {"content": '{"action":"search","query":"dosa","preference":"any"}'}}]}
    for payload in [[], {"usage": []}, valid]:
        response = httpx.Response(200, json=payload, request=httpx.Request("POST", url))
        with patch("httpx.AsyncClient.post", AsyncMock(return_value=response)) as post:
            plan = await interpret("find me breakfast", state)
            args, kwargs = post.call_args
            assert args[0] == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
            assert kwargs["headers"] == {"Authorization": "Bearer test-only"}
            assert kwargs["json"]["model"] == "gemini-3.1-flash-lite"
            assert kwargs["json"]["response_format"]["type"] == "json_schema"
            assert bool(plan) == (payload is valid)
    os.environ.update(GENIE_INPUT_USD_PER_MILLION="1", GENIE_OUTPUT_USD_PER_MILLION="4")
    row = dict(success=True, violations=[], turns=[dict(usage=state.usage, planner="llm", tools=[], ms=1)])
    assert report([row])["summary"]["provider_usd"] == 0.0004
    del os.environ["GENIE_INPUT_USD_PER_MILLION"]
    assert report([row])["summary"]["provider_usd"] is None
    with patch("httpx.AsyncClient.post", AsyncMock(return_value=httpx.Response(429))):
        assert await interpret("please suggest breakfast", state) is None
        assert state.usage["error"] == "HTTP 429"
    for timeout in (httpx.ReadTimeout("timeout"), TimeoutError()):
        with patch("httpx.AsyncClient.post", AsyncMock(side_effect=[timeout, response])) as post:
            assert (await interpret("suggest a meal", state)).query == "dosa"
            assert post.await_count == 2 and state.usage["unreported_attempts"] == 1
            assert report([dict(row, turns=[dict(row["turns"][0], usage=state.usage)])])["summary"]["model_calls"] == 2
    with patch("httpx.AsyncClient.post", AsyncMock(side_effect=TimeoutError())) as post:
        assert await interpret("suggest a meal", state) is None
        assert post.await_count == 2 and state.usage["error"] == "timeout"
    with patch("httpx.AsyncClient.post", AsyncMock(return_value=httpx.Response(429))) as post:
        assert await interpret("suggest a meal", state) is None and post.await_count == 1
    print("Synthetic provider accounting and malformed response checks passed")


if __name__ == "__main__":
    asyncio.run(check())

