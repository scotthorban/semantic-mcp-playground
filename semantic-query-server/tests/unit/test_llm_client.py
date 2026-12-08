"""Unit tests for LLM API client implementations."""

from unittest.mock import Mock

import pytest
import requests
import requests_mock
from anthropic import APIError as AnthropicAPIError
from openai import APIError as OpenAIAPIError

from semantic_query.config import LlmSettings
from semantic_query.llm_client import (
    AnthropicClient,
    LlmApiError,
    LlmAuthError,
    LlmRateLimitError,
    LlmResponseError,
    LlmTimeoutError,
    OllamaClient,
    OpenAiClient,
    create_llm_client,
)


# Create mock error classes that inherit from SDK exceptions
class MockAnthropicError(AnthropicAPIError):
    """Mock Anthropic API error for testing."""

    def __init__(self, message: str, status_code: int, headers: dict[str, str] | None = None) -> None:
        """Initialize mock error without SDK request/body validation."""
        Exception.__init__(self, message)
        self.status_code = status_code
        if headers:
            self.headers = headers


class MockOpenAIError(OpenAIAPIError):
    """Mock OpenAI API error for testing."""

    def __init__(self, message: str, status_code: int) -> None:
        """Initialize mock error without SDK request/body validation."""
        Exception.__init__(self, message)
        self.status_code = status_code


def test_anthropic_client_generates_sql_successfully() -> None:
    """Test AnthropicClient generates SQL from natural language question."""
    settings = LlmSettings(
        provider="anthropic",
        api_key="test-key",
        model="claude-3-5-sonnet-20241022",
        timeout_seconds=30.0,
    )
    client = AnthropicClient(settings=settings)

    # Mock the Anthropic API response
    mock_content = Mock()
    mock_content.text = "SELECT * FROM continent"

    mock_response = Mock()
    mock_response.content = [mock_content]

    client._client.messages.create = Mock(return_value=mock_response)

    result = client.generate_sql(
        question="Show me all continents",
        semantic_layer_context="continent table...",
        prompt_template="{question} {semantic_layer_context}",
    )

    assert result == "SELECT * FROM continent"


def test_anthropic_client_raises_auth_error_on_401() -> None:
    """Test AnthropicClient raises LlmAuthError on 401 authentication failure."""
    settings = LlmSettings(
        provider="anthropic",
        api_key="invalid-key",
        model="claude-3-5-sonnet-20241022",
        timeout_seconds=30.0,
    )
    client = AnthropicClient(settings=settings)

    # Mock 401 error
    mock_error = MockAnthropicError(message="Invalid API key", status_code=401)

    client._client.messages.create = Mock(side_effect=mock_error)

    with pytest.raises(LlmAuthError, match="authentication failed"):
        client.generate_sql(
            question="test",
            semantic_layer_context="test",
            prompt_template="{question}",
        )


def test_anthropic_client_raises_rate_limit_error_on_429() -> None:
    """Test AnthropicClient raises LlmRateLimitError on 429 rate limit."""
    settings = LlmSettings(
        provider="anthropic",
        api_key="test-key",
        model="claude-3-5-sonnet-20241022",
        timeout_seconds=30.0,
        max_retries=1,
    )
    client = AnthropicClient(settings=settings)

    # Mock 429 error with retry-after header
    mock_error = MockAnthropicError(
        message="Rate limit exceeded",
        status_code=429,
        headers={"retry-after": "60"},
    )

    client._client.messages.create = Mock(side_effect=mock_error)

    with pytest.raises(LlmRateLimitError, match="rate limit exceeded"):
        # Disable retry decorator for this test
        client.generate_sql.__wrapped__(
            client,
            question="test",
            semantic_layer_context="test",
            prompt_template="{question}",
        )


def test_anthropic_client_raises_api_error_on_500() -> None:
    """Test AnthropicClient raises LlmApiError on 500 server error."""
    settings = LlmSettings(
        provider="anthropic",
        api_key="test-key",
        model="claude-3-5-sonnet-20241022",
        timeout_seconds=30.0,
        max_retries=1,
    )
    client = AnthropicClient(settings=settings)

    # Mock 500 error
    mock_error = MockAnthropicError(message="Internal server error", status_code=500)

    client._client.messages.create = Mock(side_effect=mock_error)

    with pytest.raises(LlmApiError, match="server error"):
        client.generate_sql.__wrapped__(
            client,
            question="test",
            semantic_layer_context="test",
            prompt_template="{question}",
        )


def test_anthropic_client_raises_response_error_on_empty_content() -> None:
    """Test AnthropicClient raises LlmResponseError when API returns empty content."""
    settings = LlmSettings(
        provider="anthropic",
        api_key="test-key",
        model="claude-3-5-sonnet-20241022",
        timeout_seconds=30.0,
    )
    client = AnthropicClient(settings=settings)

    # Mock empty response
    mock_response = Mock()
    mock_response.content = []

    client._client.messages.create = Mock(return_value=mock_response)

    with pytest.raises(LlmResponseError, match="empty response"):
        client.generate_sql(
            question="test",
            semantic_layer_context="test",
            prompt_template="{question}",
        )


def test_openai_client_generates_sql_successfully() -> None:
    """Test OpenAiClient generates SQL from natural language question."""
    settings = LlmSettings(
        provider="openai",
        api_key="test-key",
        model="gpt-4",
        timeout_seconds=30.0,
    )
    client = OpenAiClient(settings=settings)

    # Mock the OpenAI API response
    mock_message = Mock()
    mock_message.content = "SELECT * FROM country"

    mock_choice = Mock()
    mock_choice.message = mock_message

    mock_response = Mock()
    mock_response.choices = [mock_choice]

    client._client.chat.completions.create = Mock(return_value=mock_response)

    result = client.generate_sql(
        question="Show me all countries",
        semantic_layer_context="country table...",
        prompt_template="{question} {semantic_layer_context}",
    )

    assert result == "SELECT * FROM country"


def test_openai_client_raises_auth_error_on_401() -> None:
    """Test OpenAiClient raises LlmAuthError on 401 authentication failure."""
    settings = LlmSettings(
        provider="openai",
        api_key="invalid-key",
        model="gpt-4",
        timeout_seconds=30.0,
    )
    client = OpenAiClient(settings=settings)

    # Mock 401 error
    mock_error = MockOpenAIError(message="Invalid API key", status_code=401)

    client._client.chat.completions.create = Mock(side_effect=mock_error)

    with pytest.raises(LlmAuthError, match="authentication failed"):
        client.generate_sql(
            question="test",
            semantic_layer_context="test",
            prompt_template="{question}",
        )


def test_openai_client_raises_rate_limit_error_on_429() -> None:
    """Test OpenAiClient raises LlmRateLimitError on 429 rate limit."""
    settings = LlmSettings(
        provider="openai",
        api_key="test-key",
        model="gpt-4",
        timeout_seconds=30.0,
        max_retries=1,
    )
    client = OpenAiClient(settings=settings)

    # Mock 429 error
    mock_error = MockOpenAIError(message="Rate limit exceeded", status_code=429)

    client._client.chat.completions.create = Mock(side_effect=mock_error)

    with pytest.raises(LlmRateLimitError, match="rate limit exceeded"):
        client.generate_sql.__wrapped__(
            client,
            question="test",
            semantic_layer_context="test",
            prompt_template="{question}",
        )


def test_openai_client_raises_response_error_on_none_content() -> None:
    """Test OpenAiClient raises LlmResponseError when API returns None content."""
    settings = LlmSettings(
        provider="openai",
        api_key="test-key",
        model="gpt-4",
        timeout_seconds=30.0,
    )
    client = OpenAiClient(settings=settings)

    # Mock None content response
    mock_message = Mock()
    mock_message.content = None

    mock_choice = Mock()
    mock_choice.message = mock_message

    mock_response = Mock()
    mock_response.choices = [mock_choice]

    client._client.chat.completions.create = Mock(return_value=mock_response)

    with pytest.raises(LlmResponseError, match="None content"):
        client.generate_sql(
            question="test",
            semantic_layer_context="test",
            prompt_template="{question}",
        )


def test_ollama_client_generates_sql_successfully() -> None:
    """Test OllamaClient generates SQL from natural language question."""
    settings = LlmSettings(
        provider="ollama",
        model="llama3.3",
        base_url="http://localhost:11434",
        timeout_seconds=30.0,
    )
    client = OllamaClient(settings=settings)

    with requests_mock.Mocker() as mock:
        mock.post(
            url="http://localhost:11434/api/generate",
            json={"response": "SELECT * FROM airport"},
        )

        result = client.generate_sql(
            question="Show me all airports",
            semantic_layer_context="airport table...",
            prompt_template="{question} {semantic_layer_context}",
        )

        assert result == "SELECT * FROM airport"


def test_ollama_client_raises_rate_limit_error_on_429() -> None:
    """Test OllamaClient raises LlmRateLimitError on 429 rate limit."""
    settings = LlmSettings(
        provider="ollama",
        model="llama3.3",
        base_url="http://localhost:11434",
        timeout_seconds=30.0,
        max_retries=1,
    )
    client = OllamaClient(settings=settings)

    with requests_mock.Mocker() as mock:
        mock.post(
            url="http://localhost:11434/api/generate",
            status_code=429,
            text="Rate limit exceeded",
            headers={"retry-after": "30"},
        )

        with pytest.raises(LlmRateLimitError, match="rate limit exceeded"):
            client.generate_sql.__wrapped__(  # type: ignore[attr-defined]
                client,
                question="test",
                semantic_layer_context="test",
                prompt_template="{question}",
            )


def test_ollama_client_raises_api_error_on_500() -> None:
    """Test OllamaClient raises LlmApiError on 500 server error."""
    settings = LlmSettings(
        provider="ollama",
        model="llama3.3",
        base_url="http://localhost:11434",
        timeout_seconds=30.0,
        max_retries=1,
    )
    client = OllamaClient(settings=settings)

    with requests_mock.Mocker() as mock:
        mock.post(
            url="http://localhost:11434/api/generate",
            status_code=500,
            text="Internal server error",
        )

        with pytest.raises(LlmApiError, match="server error"):
            client.generate_sql.__wrapped__(  # type: ignore[attr-defined]
                client,
                question="test",
                semantic_layer_context="test",
                prompt_template="{question}",
            )


def test_ollama_client_raises_timeout_error() -> None:
    """Test OllamaClient raises LlmTimeoutError on request timeout."""
    settings = LlmSettings(
        provider="ollama",
        model="llama3.3",
        base_url="http://localhost:11434",
        timeout_seconds=1.0,
        max_retries=1,
    )
    client = OllamaClient(settings=settings)

    with requests_mock.Mocker() as mock:
        mock.post(
            url="http://localhost:11434/api/generate",
            exc=requests.exceptions.Timeout,
        )

        with pytest.raises(LlmTimeoutError, match="timed out"):
            client.generate_sql.__wrapped__(  # type: ignore[attr-defined]
                client,
                question="test",
                semantic_layer_context="test",
                prompt_template="{question}",
            )


def test_ollama_client_raises_api_error_on_connection_failure() -> None:
    """Test OllamaClient raises LlmApiError on connection failure."""
    settings = LlmSettings(
        provider="ollama",
        model="llama3.3",
        base_url="http://localhost:11434",
        timeout_seconds=30.0,
        max_retries=1,
    )
    client = OllamaClient(settings=settings)

    with requests_mock.Mocker() as mock:
        mock.post(
            url="http://localhost:11434/api/generate",
            exc=requests.exceptions.ConnectionError,
        )

        with pytest.raises(LlmApiError, match="Failed to connect"):
            client.generate_sql.__wrapped__(  # type: ignore[attr-defined]
                client,
                question="test",
                semantic_layer_context="test",
                prompt_template="{question}",
            )


def test_ollama_client_raises_response_error_on_invalid_json() -> None:
    """Test OllamaClient raises LlmResponseError on invalid JSON response."""
    settings = LlmSettings(
        provider="ollama",
        model="llama3.3",
        base_url="http://localhost:11434",
        timeout_seconds=30.0,
    )
    client = OllamaClient(settings=settings)

    with requests_mock.Mocker() as mock:
        mock.post(
            url="http://localhost:11434/api/generate",
            text="not valid json",
        )

        with pytest.raises(LlmResponseError, match="invalid JSON"):
            client.generate_sql(
                question="test",
                semantic_layer_context="test",
                prompt_template="{question}",
            )


def test_ollama_client_raises_response_error_on_missing_response_field() -> None:
    """Test OllamaClient raises LlmResponseError when response field is missing."""
    settings = LlmSettings(
        provider="ollama",
        model="llama3.3",
        base_url="http://localhost:11434",
        timeout_seconds=30.0,
    )
    client = OllamaClient(settings=settings)

    with requests_mock.Mocker() as mock:
        mock.post(
            url="http://localhost:11434/api/generate",
            json={"error": "some error"},
        )

        with pytest.raises(LlmResponseError, match="missing 'response' field"):
            client.generate_sql(
                question="test",
                semantic_layer_context="test",
                prompt_template="{question}",
            )


def test_create_llm_client_returns_anthropic_client() -> None:
    """Test factory function creates AnthropicClient for anthropic provider."""
    settings = LlmSettings(
        provider="anthropic",
        api_key="test-key",
        model="claude-3-5-sonnet-20241022",
        timeout_seconds=30.0,
    )

    client = create_llm_client(settings=settings)

    assert isinstance(client, AnthropicClient)


def test_create_llm_client_returns_openai_client() -> None:
    """Test factory function creates OpenAiClient for openai provider."""
    settings = LlmSettings(
        provider="openai",
        api_key="test-key",
        model="gpt-4",
        timeout_seconds=30.0,
    )

    client = create_llm_client(settings=settings)

    assert isinstance(client, OpenAiClient)


def test_create_llm_client_returns_ollama_client() -> None:
    """Test factory function creates OllamaClient for ollama provider."""
    settings = LlmSettings(
        provider="ollama",
        model="llama3.3",
        base_url="http://localhost:11434",
        timeout_seconds=30.0,
    )

    client = create_llm_client(settings=settings)

    assert isinstance(client, OllamaClient)


def test_create_llm_client_raises_value_error_on_invalid_provider() -> None:
    """Test factory function raises ValueError for invalid provider."""
    settings = LlmSettings(
        provider="anthropic",
        api_key="test-key",
        model="test-model",
        timeout_seconds=30.0,
    )

    # Use object.__setattr__ to bypass pydantic validation
    object.__setattr__(settings, "provider", "invalid_provider")

    with pytest.raises(ValueError, match="Invalid LLM_PROVIDER"):
        create_llm_client(settings=settings)
