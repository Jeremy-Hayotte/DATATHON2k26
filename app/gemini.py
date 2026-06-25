from __future__ import annotations

import hashlib
import json
import threading
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Callable, TypeVar

from pydantic import BaseModel
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential_jitter

from app.config import get_settings

T = TypeVar("T", bound=BaseModel)


class ModelUnavailable(RuntimeError):
    pass


def _retryable_gemini_error(exc: BaseException) -> bool:
    message = str(exc).lower()
    permanent_quota_markers = (
        "prepayment credits are depleted",
        "billing",
        "api key not valid",
        "permission_denied",
    )
    return not any(marker in message for marker in permanent_quota_markers)


class GenerativeModel(ABC):
    @abstractmethod
    def generate_structured(self, prompt: str, schema: type[T], system_instruction: str = "") -> T:
        raise NotImplementedError

    @abstractmethod
    def generate_text(self, prompt: str, system_instruction: str = "") -> str:
        raise NotImplementedError

    def run_tool_loop(
        self,
        question: str,
        tool_declarations: list[dict[str, Any]],
        executor: Callable[[str, dict[str, Any]], dict[str, Any]],
        *,
        system_instruction: str,
        max_tool_calls: int = 8,
    ) -> dict[str, Any]:
        raise ModelUnavailable("Ce fournisseur ne prend pas en charge l'appel autonome d'outils.")


class _RateLimiter:
    def __init__(self, requests_per_minute: int):
        self.interval = 60 / max(requests_per_minute, 1)
        self.lock = threading.Lock()
        self.last_call = 0.0

    def wait(self) -> None:
        with self.lock:
            delay = self.interval - (time.monotonic() - self.last_call)
            if delay > 0:
                time.sleep(delay)
            self.last_call = time.monotonic()


class GeminiModel(GenerativeModel):
    def __init__(self):
        settings = get_settings()
        if not settings.gemini_api_key:
            raise ModelUnavailable("GEMINI_API_KEY n'est pas configurée.")
        try:
            from google import genai
        except ImportError as exc:
            raise ModelUnavailable("Le paquet google-genai n'est pas installé.") from exc
        self._types = __import__("google.genai.types", fromlist=["GenerateContentConfig"])
        self.client = genai.Client(api_key=settings.gemini_api_key)
        self.model = settings.gemini_model
        self.cache_dir = settings.artifacts_path / "gemini_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.rate_limiter = _RateLimiter(settings.gemini_requests_per_minute)

    def _cache_key(self, kind: str, prompt: str, schema: type[BaseModel] | None = None) -> Path:
        payload = f"{self.model}|{kind}|{schema.__name__ if schema else ''}|{prompt}"
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.json"

    @retry(
        stop=stop_after_attempt(5),
        wait=wait_exponential_jitter(initial=2, max=60),
        retry=retry_if_exception(_retryable_gemini_error),
        reraise=True,
    )
    def _structured_call(self, prompt: str, schema: type[T], system_instruction: str) -> T:
        self.rate_limiter.wait()
        config = self._types.GenerateContentConfig(
            system_instruction=system_instruction or None,
            response_mime_type="application/json",
            response_schema=schema,
            temperature=0.1,
        )
        response = self.client.models.generate_content(model=self.model, contents=prompt, config=config)
        if getattr(response, "parsed", None) is not None:
            parsed = response.parsed
            return parsed if isinstance(parsed, schema) else schema.model_validate(parsed)
        return schema.model_validate_json(response.text)

    def generate_structured(self, prompt: str, schema: type[T], system_instruction: str = "") -> T:
        cache = self._cache_key("structured", system_instruction + prompt, schema)
        if cache.exists():
            return schema.model_validate_json(cache.read_text(encoding="utf-8"))
        result = self._structured_call(prompt, schema, system_instruction)
        cache.write_text(result.model_dump_json(indent=2), encoding="utf-8")
        return result

    @retry(
        stop=stop_after_attempt(5),
        wait=wait_exponential_jitter(initial=2, max=60),
        retry=retry_if_exception(_retryable_gemini_error),
        reraise=True,
    )
    def _text_call(self, prompt: str, system_instruction: str) -> str:
        self.rate_limiter.wait()
        config = self._types.GenerateContentConfig(
            system_instruction=system_instruction or None,
            temperature=0.2,
        )
        return self.client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=config,
        ).text

    def generate_text(self, prompt: str, system_instruction: str = "") -> str:
        cache = self._cache_key("text", system_instruction + prompt)
        if cache.exists():
            return json.loads(cache.read_text(encoding="utf-8"))["text"]
        text = self._text_call(prompt, system_instruction)
        cache.write_text(json.dumps({"text": text}, ensure_ascii=False), encoding="utf-8")
        return text

    def run_tool_loop(
        self,
        question: str,
        tool_declarations: list[dict[str, Any]],
        executor: Callable[[str, dict[str, Any]], dict[str, Any]],
        *,
        system_instruction: str,
        max_tool_calls: int = 8,
    ) -> dict[str, Any]:
        declarations = [
            self._types.FunctionDeclaration(
                name=item["name"],
                description=item["description"],
                parameters_json_schema=item["parameters"],
            )
            for item in tool_declarations
        ]
        config = self._types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=0.1,
            tools=[self._types.Tool(function_declarations=declarations)],
            tool_config=self._types.ToolConfig(
                function_calling_config=self._types.FunctionCallingConfig(mode="AUTO")
            ),
            automatic_function_calling=self._types.AutomaticFunctionCallingConfig(disable=True),
        )
        chat = self.client.chats.create(model=self.model, config=config)
        self.rate_limiter.wait()
        response = chat.send_message(question)
        calls: list[dict[str, Any]] = []

        while response.function_calls and len(calls) < max_tool_calls:
            response_parts = []
            for function_call in response.function_calls:
                if len(calls) >= max_tool_calls:
                    break
                name = function_call.name or ""
                arguments = dict(function_call.args or {})
                try:
                    result = executor(name, arguments)
                    calls.append({"name": name, "arguments": arguments, "status": "success"})
                    payload = {"status": "success", "data": result}
                except Exception as exc:
                    calls.append(
                        {
                            "name": name,
                            "arguments": arguments,
                            "status": "error",
                            "error": str(exc),
                        }
                    )
                    payload = {"status": "error", "error": str(exc)}
                response_parts.append(
                    self._types.Part.from_function_response(name=name, response=payload)
                )
            if not response_parts:
                break
            self.rate_limiter.wait()
            response = chat.send_message(response_parts)

        return {
            "final_text": response.text or "",
            "tool_calls": calls,
        }


def get_model() -> GenerativeModel:
    return GeminiModel()
