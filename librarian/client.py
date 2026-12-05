"""Thin wrapper over the Ollama OpenAI-compatible HTTP API."""

from __future__ import annotations

import sys
import time
from typing import Any

import httpx

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


def _load_config(config_path: str = "config/librarian.toml") -> dict[str, Any]:
    with open(config_path, "rb") as f:
        return tomllib.load(f)


class OllamaClient:
    def __init__(self, config: dict[str, Any] | None = None, config_path: str = "config/librarian.toml"):
        if config is None:
            config = _load_config(config_path)
        cfg = config["ollama"]
        self.base_url = cfg["base_url"].rstrip("/")
        self.chat_model = cfg["chat_model"]
        self.large_model = cfg["large_model"]
        self.embed_model = cfg["embed_model"]
        self.timeout = cfg.get("timeout_s", 60)

    def chat(
        self,
        prompt: str,
        *,
        model: str | None = None,
        system: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 512,
    ) -> str:
        """Send a chat prompt and return the response text."""
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": model or self.chat_model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        response = self._post("/api/chat", payload)
        return response["message"]["content"]

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one embedding vector per input text."""
        payload = {"model": self.embed_model, "input": texts}
        response = self._post("/api/embed", payload)
        return response["embeddings"]

    def _post(self, path: str, payload: dict[str, Any], retries: int = 2) -> dict[str, Any]:
        url = self.base_url + path
        last_exc: Exception | None = None
        for attempt in range(retries + 1):
            try:
                r = httpx.post(url, json=payload, timeout=self.timeout)
                r.raise_for_status()
                return r.json()
            except httpx.ConnectError as e:
                raise RuntimeError(
                    f"Cannot reach Ollama at {self.base_url}. Is 'ollama serve' running?"
                ) from e
            except httpx.TimeoutException as e:
                last_exc = e
                if attempt < retries:
                    time.sleep(2 ** attempt)
        raise RuntimeError(f"Ollama request to {path} timed out after {retries + 1} attempts") from last_exc

    def is_available(self) -> bool:
        try:
            httpx.get(self.base_url + "/api/tags", timeout=5).raise_for_status()
            return True
        except Exception:
            return False
