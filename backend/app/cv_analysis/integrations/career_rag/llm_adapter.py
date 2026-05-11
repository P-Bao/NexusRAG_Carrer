from __future__ import annotations

import asyncio

from google import genai
from google.genai import types


async def lightrag_llm_func(prompt, system_prompt=None, history_messages=None, **kwargs):
    api_key_str = kwargs.get("gemini_api_key", "")
    model = kwargs.get("gemini_model", "gemini-3.1-flash-lite-preview")
    sys = system_prompt or "You are a helpful assistant for career knowledge extraction."

    def _sync_call() -> str:
        import time
        import random
        from google.genai.errors import ClientError

        keys = [k.strip() for k in api_key_str.split(",") if k.strip()]
        if not keys:
            raise ValueError("No API key provided.")

        current_key = random.choice(keys)
        client = genai.Client(api_key=current_key)

        for attempt in range(10):
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=[types.Content(role="user", parts=[types.Part(text=prompt)])],
                    config=types.GenerateContentConfig(system_instruction=sys, temperature=0.0),
                )
                return response.text or ""
            except ClientError as e:
                err_str = str(e)
                if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                    # Chờ và đổi key khác
                    sleep_time = 3 + random.uniform(1, 3)
                    print(f"⚠️ [LLM Adapter] Key {current_key[:5]}... hit rate limit 429. Switching key... (Attempt {attempt+1}/10)")
                    current_key = random.choice(keys)
                    client = genai.Client(api_key=current_key)
                    time.sleep(sleep_time)
                elif "503" in err_str:
                    # Chờ server hết quá tải
                    sleep_time = 30 + random.uniform(5, 30)
                    print(f"⚠️ [LLM Adapter] Server 503. Waiting {sleep_time:.1f}s... (Attempt {attempt+1}/10)")
                    time.sleep(sleep_time)
                else:
                    raise e
        raise Exception("LLM call failed after 10 retries due to rate limits.")

    return await asyncio.to_thread(_sync_call)
