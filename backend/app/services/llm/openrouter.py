"""
OpenRouter LLM Provider
========================
Concrete implementation using OpenAI-compatible API via OpenRouter.

Supports streaming, native tool calling, and multi-turn history.
No thinking support (free tier models không hỗ trợ).

Drop-in replacement cho GeminiLLMProvider — implement đúng LLMProvider interface.
"""
from __future__ import annotations

import logging
from typing import AsyncGenerator, Optional

from openai import AsyncOpenAI

from app.services.llm.base import LLMProvider
from app.services.llm.types import LLMMessage, LLMResult, StreamChunk

logger = logging.getLogger(__name__)


class OpenRouterLLMProvider(LLMProvider):
    """OpenRouter text generation via OpenAI-compatible API."""

    def __init__(
        self,
        api_key: str,
        model: str = "minimax/minimax-m2.5:free",
        site_url: str = "http://localhost:5174",
        site_name: str = "NexusRAG",
    ):
        self._model = model
        self._client = AsyncOpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=api_key,
            default_headers={
                # OpenRouter yêu cầu 2 header này để identify app
                "HTTP-Referer": site_url,
                "X-Title": site_name,
            },
        )
        self.last_response_content: dict | None = None  # mirror Gemini interface

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _to_openai_messages(
        messages: list[LLMMessage],
        system_prompt: Optional[str] = None,
    ) -> list[dict]:
        """Convert LLMMessage list sang OpenAI message dicts."""
        result: list[dict] = []

        if system_prompt:
            result.append({"role": "system", "content": system_prompt})

        for msg in messages:
            # Raw dict đã được lưu từ lần trước (tool call history)
            if msg._raw_provider_content is not None:
                result.append(msg._raw_provider_content)
                continue

            role = msg.role
            # "assistant" giữ nguyên, "system" và "user" giữ nguyên
            result.append({"role": role, "content": msg.content or ""})

        return result

    # ------------------------------------------------------------------
    # LLMProvider interface
    # ------------------------------------------------------------------

    def complete(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 4096,
        system_prompt: Optional[str] = None,
        think: bool = False,  # OpenRouter free không hỗ trợ thinking
    ) -> str | LLMResult:
        """Sync complete — chạy async trong event loop mới."""
        import asyncio

        async def _run():
            return await self.acomplete(
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                system_prompt=system_prompt,
            )

        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # Đang trong async context — dùng thread pool
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor() as pool:
                    future = pool.submit(asyncio.run, _run())
                    return future.result()
            else:
                return loop.run_until_complete(_run())
        except Exception as e:
            logger.error(f"OpenRouter complete() failed: {e}")
            return ""

    async def acomplete(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 4096,
        system_prompt: Optional[str] = None,
        think: bool = False,
    ) -> str | LLMResult:
        """Async non-streaming completion."""
        oai_messages = self._to_openai_messages(messages, system_prompt)

        try:
            response = await self._client.chat.completions.create(
                model=self._model,
                messages=oai_messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            content = response.choices[0].message.content or ""
            return content
        except Exception as e:
            logger.error(f"OpenRouter acomplete() failed: {e}")
            return ""

    async def astream(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 4096,
        system_prompt: Optional[str] = None,
        think: bool = False,  # ignored — free models không có thinking
        tools: list | None = None,
    ) -> AsyncGenerator[StreamChunk, None]:
        """Streaming generation via OpenRouter SSE.

        Sau khi stream xong, ``self.last_response_content`` chứa dict
        message cuối (assistant) để dùng cho multi-turn tool call history.
        """
        oai_messages = self._to_openai_messages(messages, system_prompt)

        params: dict = dict(
            model=self._model,
            messages=oai_messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
        )
        if tools:
            params["tools"] = tools
            params["tool_choice"] = "auto"

        # Tích lũy để build last_response_content
        accumulated_content = ""
        accumulated_tool_calls: list[dict] = []

        try:
            stream = await self._client.chat.completions.create(**params)

            async for chunk in stream:
                choice = chunk.choices[0] if chunk.choices else None
                if not choice:
                    continue

                delta = choice.delta

                # Text content
                if delta.content:
                    accumulated_content += delta.content
                    yield StreamChunk(type="text", text=delta.content)

                # Tool calls (streaming — accumulate across chunks)
                if delta.tool_calls:
                    for tc in delta.tool_calls:
                        idx = tc.index
                        # Mở rộng list nếu cần
                        while len(accumulated_tool_calls) <= idx:
                            accumulated_tool_calls.append({
                                "id": "",
                                "type": "function",
                                "function": {"name": "", "arguments": ""},
                            })
                        if tc.id:
                            accumulated_tool_calls[idx]["id"] = tc.id
                        if tc.function:
                            if tc.function.name:
                                accumulated_tool_calls[idx]["function"]["name"] += tc.function.name
                            if tc.function.arguments:
                                accumulated_tool_calls[idx]["function"]["arguments"] += tc.function.arguments

                # Khi finish_reason = tool_calls → emit từng tool call
                if choice.finish_reason == "tool_calls":
                    import json
                    for tc in accumulated_tool_calls:
                        try:
                            args = json.loads(tc["function"]["arguments"] or "{}")
                        except json.JSONDecodeError:
                            args = {}
                        yield StreamChunk(
                            type="function_call",
                            function_call={
                                "name": tc["function"]["name"],
                                "args": args,
                                # id cần cho tool result message
                                "id": tc.get("id", ""),
                            },
                        )

        except Exception as e:
            logger.error(f"OpenRouter streaming failed: {e}", exc_info=True)
            yield StreamChunk(type="text", text="")

        finally:
            # Lưu lại assistant message để dùng cho multi-turn history
            # (mirror Gemini's last_response_content — dạng raw dict)
            msg: dict = {"role": "assistant", "content": accumulated_content or None}
            if accumulated_tool_calls:
                msg["tool_calls"] = accumulated_tool_calls
            self.last_response_content = msg

    # ------------------------------------------------------------------
    # Capability flags
    # ------------------------------------------------------------------

    def supports_vision(self) -> bool:
        # minimax-m2.5:free và nemotron-3-super:free không có vision
        # Nếu đổi model có vision thì override trong subclass
        return False

    def supports_thinking(self) -> bool:
        # Free tier OpenRouter models không hỗ trợ thinking
        return False

    def supports_native_tools(self) -> bool:
        # minimax-m2.5 và nemotron-3-super đều hỗ trợ tool calling
        return True
