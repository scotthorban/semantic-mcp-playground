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


# Module-level fixtures for reusable test data
@pytest.fixture
def test_question() -> str:
    """Common test question for LLM queries."""
    return "test"


@pytest.fixture
def test_context() -> str:
    """Common test semantic layer context."""
    return "test"


@pytest.fixture
def test_template() -> str:
    """Common test prompt template."""
    return "{question}"


@pytest.fixture
def mock_anthropic_success_response() -> Mock:
    """Mock successful Anthropic API response."""
    mock_content = Mock()
    mock_content.text = "SELECT * FROM test_table"
    mock_response = Mock()
    mock_response.content = [mock_content]
    return mock_response


@pytest.fixture
def mock_openai_success_response() -> Mock:
    """Mock successful OpenAI API response."""
    mock_message = Mock()
    mock_message.content = "SELECT * FROM test_table"
    mock_choice = Mock()
    mock_choice.message = mock_message
    mock_response = Mock()
    mock_response.choices = [mock_choice]
    return mock_response


class TestAnthropicClient:
    """Test suite for AnthropicClient implementation."""

    @classmethod
    def setup_class(cls) -> None:
        """Initialize shared test fixtures once for all Anthropic tests."""
        cls.settings = LlmSettings(
            provider="anthropic",
            api_key="test-key",
            model="claude-3-5-sonnet-20241022",
            timeout_seconds=30.0,
        )
        cls.settings_with_retry = LlmSettings(
            provider="anthropic",
            api_key="test-key",
            model="claude-3-5-sonnet-20241022",
            timeout_seconds=30.0,
            max_retries=1,
        )
        # Create clients once - safe to share since each test mocks the internal _client independently
        cls.client = AnthropicClient(settings=cls.settings)
        cls.client_with_retry = AnthropicClient(settings=cls.settings_with_retry)

    def test_generates_sql_successfully(
        self,
        mock_anthropic_success_response: Mock,
        test_question: str,
        test_context: str,
        test_template: str,
    ) -> None:
        """Test AnthropicClient generates SQL from natural language question."""
        client = self.client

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

    def test_raises_auth_error_on_401(self, test_question: str, test_context: str, test_template: str) -> None:
        """Test AnthropicClient raises LlmAuthError on 401 authentication failure."""
        client = self.client

        # Mock 401 error
        mock_error = MockAnthropicError(message="Invalid API key", status_code=401)

        client._client.messages.create = Mock(side_effect=mock_error)

        with pytest.raises(LlmAuthError, match="authentication failed"):
            # Bypass retry decorator to avoid test slowdown
            client.generate_sql.__wrapped__(
                client,
                question=test_question,
                semantic_layer_context=test_context,
                prompt_template=test_template,
            )

    def test_raises_rate_limit_error_on_429(self, test_question: str, test_context: str, test_template: str) -> None:
        """Test AnthropicClient raises LlmRateLimitError on 429 rate limit."""
        client = self.client_with_retry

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
                question=test_question,
                semantic_layer_context=test_context,
                prompt_template=test_template,
            )

    def test_raises_api_error_on_500(self, test_question: str, test_context: str, test_template: str) -> None:
        """Test AnthropicClient raises LlmApiError on 500 server error."""
        client = self.client_with_retry

        # Mock 500 error
        mock_error = MockAnthropicError(message="Internal server error", status_code=500)

        client._client.messages.create = Mock(side_effect=mock_error)

        with pytest.raises(LlmApiError, match="server error"):
            client.generate_sql.__wrapped__(
                client,
                question=test_question,
                semantic_layer_context=test_context,
                prompt_template=test_template,
            )

    def test_raises_response_error_on_empty_content(
        self,
        test_question: str,
        test_context: str,
        test_template: str,
    ) -> None:
        """Test AnthropicClient raises LlmResponseError when API returns empty content."""
        client = self.client

        # Mock empty response
        mock_response = Mock()
        mock_response.content = []

        client._client.messages.create = Mock(return_value=mock_response)

        with pytest.raises(LlmResponseError, match="empty response"):
            # Bypass retry decorator to avoid test slowdown
            client.generate_sql.__wrapped__(
                client,
                question=test_question,
                semantic_layer_context=test_context,
                prompt_template=test_template,
            )


class TestOpenAiClient:
    """Test suite for OpenAiClient implementation."""

    @classmethod
    def setup_class(cls) -> None:
        """Initialize shared test fixtures once for all OpenAI tests."""
        cls.settings = LlmSettings(
            provider="openai",
            api_key="test-key",
            model="gpt-4",
            timeout_seconds=30.0,
        )
        cls.settings_with_retry = LlmSettings(
            provider="openai",
            api_key="test-key",
            model="gpt-4",
            timeout_seconds=30.0,
            max_retries=1,
        )
        # Create clients once - safe to share since each test mocks the internal _client independently
        cls.client = OpenAiClient(settings=cls.settings)
        cls.client_with_retry = OpenAiClient(settings=cls.settings_with_retry)

    def test_generates_sql_successfully(
        self,
        mock_openai_success_response: Mock,
        test_question: str,
        test_context: str,
        test_template: str,
    ) -> None:
        """Test OpenAiClient generates SQL from natural language question."""
        client = self.client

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

    def test_raises_auth_error_on_401(self, test_question: str, test_context: str, test_template: str) -> None:
        """Test OpenAiClient raises LlmAuthError on 401 authentication failure."""
        client = self.client

        # Mock 401 error
        mock_error = MockOpenAIError(message="Invalid API key", status_code=401)

        client._client.chat.completions.create = Mock(side_effect=mock_error)

        with pytest.raises(LlmAuthError, match="authentication failed"):
            # Bypass retry decorator to avoid test slowdown
            client.generate_sql.__wrapped__(
                client,
                question=test_question,
                semantic_layer_context=test_context,
                prompt_template=test_template,
            )

    def test_raises_rate_limit_error_on_429(self, test_question: str, test_context: str, test_template: str) -> None:
        """Test OpenAiClient raises LlmRateLimitError on 429 rate limit."""
        client = self.client_with_retry

        # Mock 429 error
        mock_error = MockOpenAIError(message="Rate limit exceeded", status_code=429)

        client._client.chat.completions.create = Mock(side_effect=mock_error)

        with pytest.raises(LlmRateLimitError, match="rate limit exceeded"):
            client.generate_sql.__wrapped__(
                client,
                question=test_question,
                semantic_layer_context=test_context,
                prompt_template=test_template,
            )

    def test_raises_response_error_on_none_content(
        self,
        test_question: str,
        test_context: str,
        test_template: str,
    ) -> None:
        """Test OpenAiClient raises LlmResponseError when API returns None content."""
        client = self.client

        # Mock None content response
        mock_message = Mock()
        mock_message.content = None

        mock_choice = Mock()
        mock_choice.message = mock_message

        mock_response = Mock()
        mock_response.choices = [mock_choice]

        client._client.chat.completions.create = Mock(return_value=mock_response)

        with pytest.raises(LlmResponseError, match="None content"):
            # Bypass retry decorator to avoid test slowdown
            client.generate_sql.__wrapped__(
                client,
                question=test_question,
                semantic_layer_context=test_context,
                prompt_template=test_template,
            )


class TestOllamaClient:
    """Test suite for OllamaClient implementation."""

    @classmethod
    def setup_class(cls) -> None:
        """Initialize shared test fixtures once for all Ollama tests."""
        cls.settings = LlmSettings(
            provider="ollama",
            model="llama3.3",
            base_url="http://localhost:11434",
            timeout_seconds=30.0,
        )
        cls.settings_with_retry = LlmSettings(
            provider="ollama",
            model="llama3.3",
            base_url="http://localhost:11434",
            timeout_seconds=30.0,
            max_retries=1,
        )
        cls.settings_short_timeout = LlmSettings(
            provider="ollama",
            model="llama3.3",
            base_url="http://localhost:11434",
            timeout_seconds=1.0,
            max_retries=1,
        )
        # Create clients once - safe to share since tests use requests_mock which is stateless
        cls.client = OllamaClient(settings=cls.settings)
        cls.client_with_retry = OllamaClient(settings=cls.settings_with_retry)
        cls.client_short_timeout = OllamaClient(settings=cls.settings_short_timeout)

    def test_generates_sql_successfully(self) -> None:
        """Test OllamaClient generates SQL from natural language question."""
        client = self.client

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

    def test_raises_rate_limit_error_on_429(self, test_question: str, test_context: str, test_template: str) -> None:
        """Test OllamaClient raises LlmRateLimitError on 429 rate limit."""
        client = self.client_with_retry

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
                    question=test_question,
                    semantic_layer_context=test_context,
                    prompt_template=test_template,
                )

    def test_raises_api_error_on_500(self, test_question: str, test_context: str, test_template: str) -> None:
        """Test OllamaClient raises LlmApiError on 500 server error."""
        client = self.client_with_retry

        with requests_mock.Mocker() as mock:
            mock.post(
                url="http://localhost:11434/api/generate",
                status_code=500,
                text="Internal server error",
            )

            with pytest.raises(LlmApiError, match="server error"):
                client.generate_sql.__wrapped__(  # type: ignore[attr-defined]
                    client,
                    question=test_question,
                    semantic_layer_context=test_context,
                    prompt_template=test_template,
                )

    def test_raises_timeout_error(self, test_question: str, test_context: str, test_template: str) -> None:
        """Test OllamaClient raises LlmTimeoutError on request timeout."""
        client = self.client_short_timeout

        with requests_mock.Mocker() as mock:
            mock.post(
                url="http://localhost:11434/api/generate",
                exc=requests.exceptions.Timeout,
            )

            with pytest.raises(LlmTimeoutError, match="timed out"):
                client.generate_sql.__wrapped__(  # type: ignore[attr-defined]
                    client,
                    question=test_question,
                    semantic_layer_context=test_context,
                    prompt_template=test_template,
                )

    def test_raises_api_error_on_connection_failure(
        self,
        test_question: str,
        test_context: str,
        test_template: str,
    ) -> None:
        """Test OllamaClient raises LlmApiError on connection failure."""
        client = self.client_with_retry

        with requests_mock.Mocker() as mock:
            mock.post(
                url="http://localhost:11434/api/generate",
                exc=requests.exceptions.ConnectionError,
            )

            with pytest.raises(LlmApiError, match="Failed to connect"):
                client.generate_sql.__wrapped__(  # type: ignore[attr-defined]
                    client,
                    question=test_question,
                    semantic_layer_context=test_context,
                    prompt_template=test_template,
                )

    def test_raises_response_error_on_invalid_json(
        self,
        test_question: str,
        test_context: str,
        test_template: str,
    ) -> None:
        """Test OllamaClient raises LlmResponseError on invalid JSON response."""
        client = self.client

        with requests_mock.Mocker() as mock:
            mock.post(
                url="http://localhost:11434/api/generate",
                text="not valid json",
            )

            with pytest.raises(LlmResponseError, match="invalid JSON"):
                # Bypass retry decorator to avoid test slowdown
                client.generate_sql.__wrapped__(  # type: ignore[attr-defined]
                    client,
                    question=test_question,
                    semantic_layer_context=test_context,
                    prompt_template=test_template,
                )

    def test_raises_response_error_on_missing_response_field(
        self,
        test_question: str,
        test_context: str,
        test_template: str,
    ) -> None:
        """Test OllamaClient raises LlmResponseError when response field is missing."""
        client = self.client

        with requests_mock.Mocker() as mock:
            mock.post(
                url="http://localhost:11434/api/generate",
                json={"error": "some error"},
            )

            with pytest.raises(LlmResponseError, match="missing 'response' field"):
                # Bypass retry decorator to avoid test slowdown
                client.generate_sql.__wrapped__(  # type: ignore[attr-defined]
                    client,
                    question=test_question,
                    semantic_layer_context=test_context,
                    prompt_template=test_template,
                )


class TestCreateLlmClient:
    """Test suite for create_llm_client factory function."""

    def test_returns_anthropic_client(self) -> None:
        """Test factory function creates AnthropicClient for anthropic provider."""
        settings = LlmSettings(
            provider="anthropic",
            api_key="test-key",
            model="claude-3-5-sonnet-20241022",
            timeout_seconds=30.0,
        )

        client = create_llm_client(settings=settings)

        assert isinstance(client, AnthropicClient)

    def test_returns_openai_client(self) -> None:
        """Test factory function creates OpenAiClient for openai provider."""
        settings = LlmSettings(
            provider="openai",
            api_key="test-key",
            model="gpt-4",
            timeout_seconds=30.0,
        )

        client = create_llm_client(settings=settings)

        assert isinstance(client, OpenAiClient)

    def test_returns_ollama_client(self) -> None:
        """Test factory function creates OllamaClient for ollama provider."""
        settings = LlmSettings(
            provider="ollama",
            model="llama3.3",
            base_url="http://localhost:11434",
            timeout_seconds=30.0,
        )

        client = create_llm_client(settings=settings)

        assert isinstance(client, OllamaClient)

    def test_raises_value_error_on_invalid_provider(self) -> None:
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
