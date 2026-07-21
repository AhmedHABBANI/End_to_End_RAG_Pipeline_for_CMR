from __future__ import annotations

import http.client
import json
import time
from dataclasses import dataclass
from typing import Callable


TokenCallback = Callable[[str], None]


@dataclass(frozen=True)
class LocalGeneration:
    text: str
    first_token_seconds: float
    total_seconds: float


class LlamaCppClient:
    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8080,
        *,
        model: str = "qwen3-1.7b-q8",
        timeout_seconds: float = 120.0,
        max_tokens: int = 64,
    ) -> None:
        self.host = host
        self.port = port
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.max_tokens = max_tokens

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        on_token: TokenCallback | None = None,
    ) -> LocalGeneration:
        payload = {
            "model": self.model,
            "temperature": 0.0,
            "max_tokens": self.max_tokens,
            "stream": True,
            "chat_template_kwargs": {"enable_thinking": False},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"/no_think\n{user_prompt}"},
            ],
        }
        connection = http.client.HTTPConnection(
            self.host, self.port, timeout=self.timeout_seconds
        )
        started = time.perf_counter()
        try:
            connection.request(
                "POST",
                "/v1/chat/completions",
                body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            response = connection.getresponse()
            if response.status != 200:
                detail = response.read().decode("utf-8", errors="replace")
                raise RuntimeError(f"Serveur LLM HTTP {response.status}: {detail}")
            first_token_at = None
            fragments = []
            while True:
                line = response.readline()
                if not line:
                    break
                decoded = line.decode("utf-8").strip()
                if not decoded.startswith("data: "):
                    continue
                data = decoded[6:]
                if data == "[DONE]":
                    break
                item = json.loads(data)
                if "error" in item:
                    raise RuntimeError(f"Erreur SSE du serveur LLM: {item['error']}")
                content = item["choices"][0].get("delta", {}).get("content", "")
                if not content:
                    continue
                if first_token_at is None:
                    first_token_at = time.perf_counter()
                fragments.append(content)
                if on_token is not None:
                    on_token(content)
            finished = time.perf_counter()
            return LocalGeneration(
                text="".join(fragments),
                first_token_seconds=round(
                    (first_token_at or finished) - started, 4
                ),
                total_seconds=round(finished - started, 4),
            )
        finally:
            connection.close()
