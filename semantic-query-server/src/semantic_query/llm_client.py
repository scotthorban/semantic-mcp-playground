"""LLM API client implementations for text-to-SQL generation.

This module provides a unified interface for multiple LLM providers (Anthropic Claude, OpenAI GPT,
and local Ollama models) with retry logic, timeout handling, and error management.
"""

import contextlib
import logging
from typing import Any, Protocol

import requests
from anthropic import APIError as AnthropicAPIError, Anthropic
from openai import APIError as OpenAIAPIError, OpenAI
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from semantic_query.config import LlmSettings

logger = logging.getLogger(__name__)


class LlmApiError(Exception):
    """Base exception for LLM API errors."""


class LlmTimeoutError(LlmApiError):
    """LLM request timed out."""


class LlmRateLimitError(LlmApiError):
    """LLM API rate limit exceeded."""

    def __init__(self, message: str, retry_after: int | None = None) -> None:
        """Initialize rate limit error.

        Parameters:
            message: Error message describing the rate limit
            retry_after: Suggested retry delay in seconds, if provided by the API
        """
        super().__init__(message)
        self.retry_after = retry_after


class LlmAuthError(LlmApiError):
    """LLM API authentication failed."""


class LlmResponseError(LlmApiError):
    """LLM API returned an unexpected or malformed response."""


class LlmClient(Protocol):
    """Protocol defining the LLM client interface."""

    def generate_sql(
        self,
        question: str,
        semantic_layer_context: str,
        prompt_template: str,
    ) -> str:
        """Generate SQL from a natural language question.

        Parameters:
            question: Natural language question from the user
            semantic_layer_context: Formatted semantic layer schema context
            prompt_template: Prompt template with {semantic_layer_context} and {question} placeholders

        Returns:
            Generated SQL query string

        Raises:
            LlmTimeoutError: Request timed out
            LlmRateLimitError: API rate limit exceeded
            LlmAuthError: Authentication failed
            LlmResponseError: Unexpected or malformed response
            LlmApiError: Other API errors
        """
        ...


class AnthropicClient:
    """Anthropic Claude LLM client implementation."""

    def __init__(self, settings: LlmSettings) -> None:
        """Initialize Anthropic client.

        Parameters:
            settings: LLM configuration settings
        """
        self._settings = settings
        api_key = settings.api_key.get_secret_value() if settings.api_key else ""
        self._client = Anthropic(api_key=api_key)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((LlmTimeoutError, LlmRateLimitError, LlmApiError)),
        reraise=True,
    )
    def generate_sql(
        self,
        question: str,
        semantic_layer_context: str,
        prompt_template: str,
    ) -> str:
        """Generate SQL from a natural language question using Claude.

        Parameters:
            question: Natural language question from the user
            semantic_layer_context: Formatted semantic layer schema context
            prompt_template: Prompt template with {semantic_layer_context} and {question} placeholders

        Returns:
            Generated SQL query string

        Raises:
            LlmTimeoutError: Request timed out
            LlmRateLimitError: API rate limit exceeded
            LlmAuthError: Authentication failed
            LlmResponseError: Unexpected or malformed response
            LlmApiError: Other API errors
        """
        prompt = prompt_template.format(
            semantic_layer_context=semantic_layer_context,
            question=question,
        )

        try:
            response = self._client.messages.create(
                model=self._settings.model,
                max_tokens=1024,
                messages=[{"role": "user", "content": prompt}],
                timeout=self._settings.timeout_seconds,
            )

            if not response.content:
                msg = "Anthropic API returned empty response"
                raise LlmResponseError(msg)

            # Extract text from the first content block
            content_block = response.content[0]
            if hasattr(content_block, "text"):
                text_value = content_block.text  # type: ignore[attr-defined]
                return str(text_value).strip()

            msg = f"Unexpected content block type: {type(content_block)}"
            raise LlmResponseError(msg)

        except AnthropicAPIError as e:
            error_message = str(e)
            status_code = getattr(e, "status_code", None)

            if status_code == 401:  # noqa: PLR2004
                msg = f"Anthropic authentication failed: {error_message}"
                raise LlmAuthError(msg) from e

            if status_code == 429:  # noqa: PLR2004
                # Extract retry-after if available
                retry_after = None
                if hasattr(e, "headers"):
                    headers = e.headers  # type: ignore[attr-defined]
                    if isinstance(headers, dict) and "retry-after" in headers:
                        with contextlib.suppress(ValueError, TypeError):
                            retry_after = int(headers["retry-after"])
                msg = f"Anthropic rate limit exceeded: {error_message}"
                raise LlmRateLimitError(msg, retry_after=retry_after) from e

            if status_code in {500, 502, 503, 504}:
                msg = f"Anthropic server error: {error_message}"
                raise LlmApiError(msg) from e

            msg = f"Anthropic API error: {error_message}"
            raise LlmApiError(msg) from e

        except TimeoutError as e:
            msg = f"Anthropic request timed out after {self._settings.timeout_seconds}s"
            raise LlmTimeoutError(msg) from e


class OpenAiClient:
    """OpenAI GPT LLM client implementation."""

    def __init__(self, settings: LlmSettings) -> None:
        """Initialize OpenAI client.

        Parameters:
            settings: LLM configuration settings
        """
        self._settings = settings
        api_key = settings.api_key.get_secret_value() if settings.api_key else ""
        self._client = OpenAI(api_key=api_key)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((LlmTimeoutError, LlmRateLimitError, LlmApiError)),
        reraise=True,
    )
    def generate_sql(
        self,
        question: str,
        semantic_layer_context: str,
        prompt_template: str,
    ) -> str:
        """Generate SQL from a natural language question using GPT.

        Parameters:
            question: Natural language question from the user
            semantic_layer_context: Formatted semantic layer schema context
            prompt_template: Prompt template with {semantic_layer_context} and {question} placeholders

        Returns:
            Generated SQL query string

        Raises:
            LlmTimeoutError: Request timed out
            LlmRateLimitError: API rate limit exceeded
            LlmAuthError: Authentication failed
            LlmResponseError: Unexpected or malformed response
            LlmApiError: Other API errors
        """
        prompt = prompt_template.format(
            semantic_layer_context=semantic_layer_context,
            question=question,
        )

        try:
            response = self._client.chat.completions.create(
                model=self._settings.model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=1024,
                timeout=self._settings.timeout_seconds,
            )

            if not response.choices:
                msg = "OpenAI API returned empty response"
                raise LlmResponseError(msg)

            message_content = response.choices[0].message.content
            if message_content is None:
                msg = "OpenAI API returned None content"
                raise LlmResponseError(msg)

            return message_content.strip()

        except OpenAIAPIError as e:
            error_message = str(e)
            status_code = getattr(e, "status_code", None)

            if status_code == 401:  # noqa: PLR2004
                msg = f"OpenAI authentication failed: {error_message}"
                raise LlmAuthError(msg) from e

            if status_code == 429:  # noqa: PLR2004
                # Extract retry-after if available
                retry_after = None
                if hasattr(e, "headers"):
                    headers = e.headers  # type: ignore[attr-defined]
                    if isinstance(headers, dict) and "retry-after" in headers:
                        with contextlib.suppress(ValueError, TypeError):
                            retry_after = int(headers["retry-after"])
                msg = f"OpenAI rate limit exceeded: {error_message}"
                raise LlmRateLimitError(msg, retry_after=retry_after) from e

            if status_code in {500, 502, 503, 504}:
                msg = f"OpenAI server error: {error_message}"
                raise LlmApiError(msg) from e

            msg = f"OpenAI API error: {error_message}"
            raise LlmApiError(msg) from e

        except TimeoutError as e:
            msg = f"OpenAI request timed out after {self._settings.timeout_seconds}s"
            raise LlmTimeoutError(msg) from e


class OllamaClient:
    """Ollama local LLM client implementation."""

    def __init__(self, settings: LlmSettings) -> None:
        """Initialize Ollama client.

        Parameters:
            settings: LLM configuration settings
        """
        self._settings = settings
        self._base_url = settings.base_url or "http://localhost:11434"

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((LlmTimeoutError, LlmRateLimitError, LlmApiError)),
        reraise=True,
    )
    def generate_sql(
        self,
        question: str,
        semantic_layer_context: str,
        prompt_template: str,
    ) -> str:
        """Generate SQL from a natural language question using Ollama.

        Parameters:
            question: Natural language question from the user
            semantic_layer_context: Formatted semantic layer schema context
            prompt_template: Prompt template with {semantic_layer_context} and {question} placeholders

        Returns:
            Generated SQL query string

        Raises:
            LlmTimeoutError: Request timed out
            LlmRateLimitError: API rate limit exceeded
            LlmResponseError: Unexpected or malformed response
            LlmApiError: Other API errors
        """
        prompt = prompt_template.format(
            semantic_layer_context=semantic_layer_context,
            question=question,
        )

        api_url = f"{self._base_url}/api/generate"
        payload: dict[str, Any] = {
            "model": self._settings.model,
            "prompt": prompt,
            "stream": False,
        }

        try:
            response = requests.post(
                url=api_url,
                json=payload,
                timeout=self._settings.timeout_seconds,
            )

            if response.status_code == 429:  # noqa: PLR2004
                retry_after = None
                if "retry-after" in response.headers:
                    with contextlib.suppress(ValueError, TypeError):
                        retry_after = int(response.headers["retry-after"])
                msg = f"Ollama rate limit exceeded: {response.text}"
                raise LlmRateLimitError(msg, retry_after=retry_after)

            if response.status_code in {500, 502, 503, 504}:
                msg = f"Ollama server error: {response.text}"
                raise LlmApiError(msg)

            response.raise_for_status()

            try:
                result = response.json()
            except requests.exceptions.JSONDecodeError as json_err:
                msg = f"Ollama returned invalid JSON: {response.text}"
                raise LlmResponseError(msg) from json_err

            if "response" not in result:
                msg = f"Ollama response missing 'response' field: {result}"
                raise LlmResponseError(msg)

            return result["response"].strip()

        except requests.exceptions.Timeout as e:
            msg = f"Ollama request timed out after {self._settings.timeout_seconds}s"
            raise LlmTimeoutError(msg) from e

        except requests.exceptions.ConnectionError as e:
            msg = f"Failed to connect to Ollama at {self._base_url}: {e}"
            raise LlmApiError(msg) from e

        except requests.exceptions.HTTPError as e:
            msg = f"Ollama HTTP error: {e}"
            raise LlmApiError(msg) from e


def create_llm_client(settings: LlmSettings) -> LlmClient:
    """Create an LLM client based on the configured provider.

    Parameters:
        settings: LLM configuration settings

    Returns:
        LLM client implementation

    Raises:
        ValueError: If LLM_PROVIDER is invalid
    """
    provider = settings.provider.lower()

    if provider == "anthropic":
        return AnthropicClient(settings=settings)

    if provider == "openai":
        return OpenAiClient(settings=settings)

    if provider == "ollama":
        return OllamaClient(settings=settings)

    msg = f"Invalid LLM_PROVIDER: {settings.provider}. Must be one of: anthropic, openai, ollama"
    raise ValueError(msg)
