from __future__ import annotations

import time
import threading
from collections import deque
from datetime import datetime, timezone

from google import genai
from google.genai import types


class GeminiEmbeddingService:
    def __init__(
        self,
        api_key: str,
        model: str = "gemini-embedding-001",
        dimension: int = 768,
        rpm_limit: int = 95,
        tpm_limit: int = 29000,
        rpd_limit: int = 950,
    ):
        self._client = genai.Client(api_key=api_key)
        self._model = model
        self._dimension = dimension
        self._rpm_limit = max(1, rpm_limit)
        self._tpm_limit = max(1, tpm_limit)
        self._rpd_limit = max(1, rpd_limit)
        self._lock = threading.Lock()
        self._request_ts = deque()
        self._token_ts = deque()  # (timestamp, estimated_tokens)
        self._day = datetime.now(timezone.utc).date()
        self._day_reqs = 0

    @staticmethod
    def _estimate_tokens(texts: list[str]) -> int:
        # rough heuristic: 1 token ~= 4 chars
        chars = sum(len(t or "") for t in texts)
        return max(1, chars // 4)

    def _throttle(self, estimated_tokens: int) -> None:
        while True:
            sleep_for = 0.0
            now = time.time()
            now_day = datetime.now(timezone.utc).date()

            with self._lock:
                if now_day != self._day:
                    self._day = now_day
                    self._day_reqs = 0
                    self._request_ts.clear()
                    self._token_ts.clear()

                while self._request_ts and (now - self._request_ts[0]) >= 60.0:
                    self._request_ts.popleft()
                while self._token_ts and (now - self._token_ts[0][0]) >= 60.0:
                    self._token_ts.popleft()

                minute_tokens = sum(tok for _, tok in self._token_ts)

                if self._day_reqs >= self._rpd_limit:
                    raise RuntimeError(
                        f"Gemini embedding daily limit reached: {self._day_reqs}/{self._rpd_limit}"
                    )

                if len(self._request_ts) >= self._rpm_limit:
                    sleep_for = max(sleep_for, 60.0 - (now - self._request_ts[0]) + 0.05)

                if minute_tokens + estimated_tokens > self._tpm_limit:
                    if self._token_ts:
                        sleep_for = max(sleep_for, 60.0 - (now - self._token_ts[0][0]) + 0.05)
                    else:
                        pass

                if sleep_for <= 0:
                    self._request_ts.append(now)
                    self._token_ts.append((now, estimated_tokens))
                    self._day_reqs += 1
                    return

            time.sleep(min(sleep_for, 5.0))

    def embed_text(self, text: str) -> list[float]:
        self._throttle(self._estimate_tokens([text]))
        result = self._client.models.embed_content(
            model=self._model,
            contents=[text],
            config=types.EmbedContentConfig(output_dimensionality=self._dimension),
        )
        return result.embeddings[0].values

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        all_embs: list[list[float]] = []
        for i in range(0, len(texts), 100):
            batch = texts[i : i + 100]
            self._throttle(self._estimate_tokens(batch))
            result = self._client.models.embed_content(
                model=self._model,
                contents=batch,
                config=types.EmbedContentConfig(output_dimensionality=self._dimension),
            )
            all_embs.extend([e.values for e in result.embeddings])
        return all_embs

    def embed_query(self, query: str) -> list[float]:
        return self.embed_text(query)

    @property
    def dimension(self) -> int:
        return self._dimension
