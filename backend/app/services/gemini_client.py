# Shared Gemini API client
from __future__ import annotations

import json
from typing import Any

import httpx

from app.core.config import settings


class GeminiClientError(Exception):
    pass


class GeminiAPIError(GeminiClientError):
    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        self.message = message
        super().__init__(f"Gemini API error {status_code}: {message}")


def extract_json(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.strip("`")
        if stripped.startswith("json"):
            stripped = stripped[4:].strip()
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("No JSON object found")
    return json.loads(stripped[start : end + 1])


async def call_gemini(
    system_prompt: str,
    user_prompt: str,
    timeout_seconds: int = 30,
    response_mime_type: str | None = None,
) -> str:
    endpoint = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.LLM_MODEL_FAST}:generateContent"
    )
    api_key = settings.GOOGLE_AI_API_KEY
    if not api_key:
        raise GeminiClientError("GOOGLE_AI_API_KEY is not configured")
    url = f"{endpoint}?key={api_key}"
    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": response_mime_type or "text/plain",
        },
    }
    async with httpx.AsyncClient(timeout=timeout_seconds) as client:
        response = await client.post(url, json=payload)
    if response.status_code != 200:
        try:
            error_data = response.json()
            error_msg = error_data.get("error", {}).get("message", "Unknown error")
        except json.JSONDecodeError:
            error_msg = response.text
        raise GeminiAPIError(response.status_code, error_msg)
    data = response.json()
    candidates = data.get("candidates", [])
    if not candidates:
        raise GeminiClientError("Gemini returned no candidates")
    parts = candidates[0].get("content", {}).get("parts", [])
    text = "".join(part.get("text", "") for part in parts if isinstance(part, dict)).strip()
    if not text:
        raise GeminiClientError("Gemini returned empty content")
    return text


async def call_gemini_json(
    system_prompt: str,
    user_prompt: str,
    timeout_seconds: int = 30,
) -> dict[str, Any]:
    raw = await call_gemini(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        timeout_seconds=timeout_seconds,
        response_mime_type="application/json",
    )
    return extract_json(raw)