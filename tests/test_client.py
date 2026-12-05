"""
Tests for client.py.

Unit tests (default): mock the HTTP layer — fast, no Ollama needed.
Integration tests (-m integration): call real Ollama — requires 'ollama serve'.
"""

import json
import pytest
import httpx

from librarian.client import OllamaClient


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class MockTransport(httpx.BaseTransport):
    """Return a canned JSON response for any request."""

    def __init__(self, response_body: dict, status_code: int = 200):
        self._body = json.dumps(response_body).encode()
        self._status = status_code

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        return httpx.Response(self._status, content=self._body,
                              headers={"content-type": "application/json"})


def _client_with_mock(response_body: dict, status_code: int = 200) -> OllamaClient:
    client = OllamaClient(config={
        "ollama": {
            "base_url": "http://localhost:11434",
            "chat_model": "qwen3:4b-instruct",
            "large_model": "llama3.1:8b",
            "embed_model": "nomic-embed-text",
            "timeout_s": 5,
        }
    })
    # Patch the internal _post to use the mock transport
    original_post = client._post

    def mocked_post(path, payload, retries=2):
        transport = MockTransport(response_body, status_code)
        with httpx.Client(transport=transport) as http:
            r = http.post("http://localhost:11434" + path, json=payload, timeout=5)
            r.raise_for_status()
            return r.json()

    client._post = mocked_post
    return client


# ---------------------------------------------------------------------------
# Unit tests (mocked HTTP)
# ---------------------------------------------------------------------------

def test_chat_returns_string(librarian_config):
    mock_response = {"message": {"role": "assistant", "content": "hello from mock"}}
    client = _client_with_mock(mock_response)
    result = client.chat("say hello")
    assert isinstance(result, str)
    assert result == "hello from mock"


def test_chat_includes_system_prompt(librarian_config):
    mock_response = {"message": {"role": "assistant", "content": "ok"}}
    client = _client_with_mock(mock_response)
    # Just verify no exception is raised when system is set
    result = client.chat("test", system="You are a tester.")
    assert result == "ok"


def test_embed_returns_list_of_vectors(librarian_config):
    mock_vectors = [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]
    mock_response = {"embeddings": mock_vectors}
    client = _client_with_mock(mock_response)
    result = client.embed(["hello", "world"])
    assert isinstance(result, list)
    assert len(result) == 2
    assert isinstance(result[0], list)
    assert all(isinstance(v, float) for v in result[0])


def test_embed_single_text(librarian_config):
    mock_response = {"embeddings": [[0.1, 0.2]]}
    client = _client_with_mock(mock_response)
    result = client.embed(["single"])
    assert len(result) == 1


def test_chat_propagates_connect_error(librarian_config):
    client = OllamaClient(config=librarian_config)
    # Point at an unreachable port
    client.base_url = "http://localhost:19999"
    with pytest.raises(RuntimeError, match="ollama serve"):
        client.chat("test")


# ---------------------------------------------------------------------------
# Integration tests — require real Ollama (pytest -m integration)
# ---------------------------------------------------------------------------

pytestmark_integration = pytest.mark.integration


@pytest.mark.integration
def test_integration_chat_real_ollama(librarian_config):
    client = OllamaClient(config=librarian_config)
    if not client.is_available():
        pytest.skip("Ollama not running")
    result = client.chat("Reply with the single word: pong")
    assert isinstance(result, str)
    assert len(result) > 0


@pytest.mark.integration
def test_integration_embed_shape(librarian_config):
    client = OllamaClient(config=librarian_config)
    if not client.is_available():
        pytest.skip("Ollama not running")
    result = client.embed(["test sentence"])
    assert len(result) == 1
    # nomic-embed-text produces 768-dim vectors
    assert len(result[0]) == 768
    assert all(isinstance(v, float) for v in result[0])


@pytest.mark.integration
def test_integration_embed_multiple(librarian_config):
    client = OllamaClient(config=librarian_config)
    if not client.is_available():
        pytest.skip("Ollama not running")
    texts = ["first sentence", "second sentence", "third sentence"]
    result = client.embed(texts)
    assert len(result) == 3
    # Different texts should produce different vectors
    assert result[0] != result[1]
