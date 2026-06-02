from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from .appspec_models import CostRecord
from .utils import stable_json

ROOT = Path(__file__).resolve().parent
ROUTING_CONFIG = ROOT / "routing_config.json"

COST_TABLE: dict[str, dict[str, float]] = {
    "gpt-4o": {"inputPer1K": 0.005, "outputPer1K": 0.015},
    "gpt-4o-mini": {"inputPer1K": 0.00015, "outputPer1K": 0.0006},
    "claude-3-5-sonnet": {"inputPer1K": 0.003, "outputPer1K": 0.015},
    "claude-3-haiku": {"inputPer1K": 0.00025, "outputPer1K": 0.00125},
    "llama-3.1-8b-instant": {"inputPer1K": 0.00005, "outputPer1K": 0.00008},
    "llama3-70b-8192": {"inputPer1K": 0.00059, "outputPer1K": 0.00079},
    "gemini-1.5-flash": {"inputPer1K": 0.000075, "outputPer1K": 0.0003},
    "gemini-1.5-pro": {"inputPer1K": 0.00125, "outputPer1K": 0.005},
    "deepseek-v2": {"inputPer1K": 0.00014, "outputPer1K": 0.00028},
    "deepseek-coder": {"inputPer1K": 0.00014, "outputPer1K": 0.00028},
    "mistral-large": {"inputPer1K": 0.002, "outputPer1K": 0.006},
    "mistral-7b": {"inputPer1K": 0.0001, "outputPer1K": 0.0001},
    "google/gemini-pro-1.5": {"inputPer1K": 0.00125, "outputPer1K": 0.005},
    "openai/gpt-4o-mini": {"inputPer1K": 0.00015, "outputPer1K": 0.0006},
    "meta-llama/llama-3.1-8b-instruct:free": {"inputPer1K": 0.0, "outputPer1K": 0.0},
    "google/gemini-flash-1.5": {"inputPer1K": 0.000075, "outputPer1K": 0.0003},
}


class ProviderError(RuntimeError):
    def __init__(self, message: str, retryable: bool = True) -> None:
        super().__init__(message)
        self.retryable = retryable


class AIProvider(ABC):
    name: str
    env_key: str

    def __init__(self, name: str, env_key: str) -> None:
        self.name = name
        self.env_key = env_key

    @property
    def api_key(self) -> str | None:
        return os.getenv(self.env_key)

    @abstractmethod
    def generate(self, model: str, prompt: str, schema: dict[str, Any] | None = None) -> str:
        raise NotImplementedError


class JsonHttpProvider(AIProvider):
    endpoint: str = ""

    def post_json(self, payload: dict[str, Any], headers: dict[str, str]) -> dict[str, Any]:
        request = urllib.request.Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={**headers, "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            retryable = exc.code == 429 or exc.code >= 500
            raise ProviderError(f"{self.name} HTTP {exc.code}", retryable=retryable) from exc
        except urllib.error.URLError as exc:
            raise ProviderError(f"{self.name} network error: {exc.reason}", retryable=True) from exc


class OpenAIProvider(JsonHttpProvider):
    endpoint = "https://api.openai.com/v1/chat/completions"

    def __init__(self) -> None:
        super().__init__("openai", "OPENAI_API_KEY")

    def generate(self, model: str, prompt: str, schema: dict[str, Any] | None = None) -> str:
        if not self.api_key:
            raise ProviderError("OPENAI_API_KEY is not configured", retryable=False)
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
            "response_format": {"type": "json_object"} if schema else {"type": "json_object"},
        }
        data = self.post_json(payload, {"Authorization": f"Bearer {self.api_key}"})
        return str(data["choices"][0]["message"]["content"])


class GeminiProvider(JsonHttpProvider):
    def __init__(self, name: str = "gemini", env_key: str = "GEMINI_API_KEY") -> None:
        super().__init__(name, env_key)

    def generate(self, model: str, prompt: str, schema: dict[str, Any] | None = None) -> str:
        if not self.api_key:
            raise ProviderError(f"{self.env_key} is not configured", retryable=False)
        self.endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={self.api_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
        }
        data = self.post_json(payload, {})
        return str(data["candidates"][0]["content"]["parts"][0]["text"])


class GroqProvider(JsonHttpProvider):
    endpoint = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(self) -> None:
        super().__init__("groq", "GROQ_API_KEY")

    def generate(self, model: str, prompt: str, schema: dict[str, Any] | None = None) -> str:
        if not self.api_key:
            raise ProviderError("GROQ_API_KEY is not configured", retryable=False)
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
            "response_format": {"type": "json_object"},
        }
        data = self.post_json(payload, {"Authorization": f"Bearer {self.api_key}"})
        return str(data["choices"][0]["message"]["content"])


class CompatibleChatProvider(JsonHttpProvider):
    def __init__(self, name: str, env_key: str, endpoint: str) -> None:
        super().__init__(name, env_key)
        self.endpoint = endpoint

    def generate(self, model: str, prompt: str, schema: dict[str, Any] | None = None) -> str:
        if not self.api_key:
            raise ProviderError(f"{self.env_key} is not configured", retryable=False)
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
            "response_format": {"type": "json_object"},
        }
        data = self.post_json(payload, {"Authorization": f"Bearer {self.api_key}"})
        return str(data["choices"][0]["message"]["content"])


class AnthropicProvider(AIProvider):
    def __init__(self) -> None:
        super().__init__("anthropic", "ANTHROPIC_API_KEY")

    def generate(self, model: str, prompt: str, schema: dict[str, Any] | None = None) -> str:
        raise ProviderError("Anthropic provider stub is registered; live adapter is not enabled in this slice.", retryable=True)


class DeepSeekProvider(CompatibleChatProvider):
    def __init__(self) -> None:
        super().__init__("deepseek", "DEEPSEEK_API_KEY", "https://api.deepseek.com/chat/completions")


class MistralProvider(CompatibleChatProvider):
    def __init__(self) -> None:
        super().__init__("mistral", "MISTRAL_API_KEY", "https://api.mistral.ai/v1/chat/completions")


class OpenRouterProvider(CompatibleChatProvider):
    def __init__(self) -> None:
        super().__init__("openrouter", "OPENROUTER_API_KEY", "https://openrouter.ai/api/v1/chat/completions")


class GoogleAIProvider(GeminiProvider):
    def __init__(self) -> None:
        super().__init__("google_ai", "GOOGLE_AI_API_KEY")


def load_routing_config() -> dict[str, Any]:
    return json.loads(ROUTING_CONFIG.read_text(encoding="utf-8"))


def estimate_tokens(value: Any) -> int:
    text = value if isinstance(value, str) else stable_json(value)
    return max(1, int(len(text) / 4))


def estimate_cost(model: str, tokens: int) -> float:
    table = COST_TABLE.get(model, {"inputPer1K": 0.0002, "outputPer1K": 0.0004})
    input_tokens = int(tokens * 0.65)
    output_tokens = max(1, tokens - input_tokens)
    return round((input_tokens / 1000) * table["inputPer1K"] + (output_tokens / 1000) * table["outputPer1K"], 6)


class AIGateway:
    def __init__(self, routing_config: dict[str, Any] | None = None, live_mode: bool | None = None) -> None:
        self.routing_config = routing_config or load_routing_config()
        self.live_mode = os.getenv("ONEATLAS_LIVE_AI", "0") == "1" if live_mode is None else live_mode
        self.providers: dict[str, AIProvider] = {
            "openai": OpenAIProvider(),
            "gemini": GeminiProvider(),
            "google_ai": GoogleAIProvider(),
            "groq": GroqProvider(),
            "anthropic": AnthropicProvider(),
            "deepseek": DeepSeekProvider(),
            "mistral": MistralProvider(),
            "openrouter": OpenRouterProvider(),
        }
        self.records: list[dict[str, Any]] = []
        self.failures: list[dict[str, Any]] = []

    def complete(self, stage: str, prompt: str, schema: dict[str, Any] | None = None, produced_by: dict[str, str] | None = None) -> dict[str, Any]:
        route = self.route_for(stage, produced_by)
        providers = self.provider_chain(route)
        first_provider = providers[0]
        provider_chain = self.provider_chain_labels(providers)
        if not self.live_mode:
            return self.record(stage, first_provider["provider"], first_provider["model"], prompt, 1, "simulated", 0, None, source="deterministic_fallback", provider_chain=provider_chain)

        last_result: dict[str, Any] | None = None
        for index, candidate in enumerate(providers):
            attempts = [1, 2] if index == 0 else [1]
            for attempt in attempts:
                result = self.try_provider(stage, candidate["provider"], candidate["model"], prompt, schema, attempt, fallback=index > 0, provider_chain=provider_chain)
                last_result = result
                if result["ok"]:
                    return result
                if index == 0 and not result.get("retryable", True):
                    break
        fallback = providers[-1]
        return self.record(stage, fallback["provider"], fallback["model"], prompt, 1, "failed", 0, (last_result or {}).get("error"), source="deterministic_fallback", fallback_used=len(providers) > 1, provider_chain=provider_chain)

    def try_provider(
        self,
        stage: str,
        provider_name: str,
        model: str,
        prompt: str,
        schema: dict[str, Any] | None,
        attempt: int,
        fallback: bool = False,
        provider_chain: list[str] | None = None,
    ) -> dict[str, Any]:
        provider = self.providers.get(provider_name)
        start = time.perf_counter()
        if not provider:
            return self.record(stage, provider_name, model, prompt, attempt, "failed", 0, "provider not registered", ok=False, source="deterministic_fallback", fallback_used=fallback, provider_chain=provider_chain)
        try:
            output = provider.generate(model, prompt, schema)
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            result = self.record(stage, provider_name, model, prompt + output, attempt, "fallback" if fallback else "ok", latency_ms, None, source="llm", fallback_used=fallback, provider_chain=provider_chain)
            result["output"] = output
            return result
        except ProviderError as exc:
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            status = "fallback" if fallback else "retry"
            result = self.record(stage, provider_name, model, prompt, attempt, status, latency_ms, str(exc), ok=False, source="llm", fallback_used=fallback, provider_chain=provider_chain)
            result["retryable"] = exc.retryable
            self.failures.append({"stage": stage, "provider": provider_name, "model": model, "attempt": attempt, "error": str(exc), "retryable": exc.retryable, "fallbackUsed": fallback})
            return result

    def route_for(self, stage: str, produced_by: dict[str, str] | None = None) -> dict[str, Any]:
        key = "repair" if stage == "repair" else stage
        route = json.loads(json.dumps(self.routing_config[key]))
        override_env = route.get("routing", {}).get("overrideEnv")
        if override_env and os.getenv(override_env):
            override_provider = os.getenv(override_env)
            if route.get("providers"):
                route["providers"][0]["provider"] = override_provider
            else:
                route["primary"]["provider"] = override_provider
        if key == "repair":
            if route.get("providers") and route["providers"][0]["provider"] == "same" and produced_by:
                route["providers"][0] = produced_by
            elif route.get("primary", {}).get("provider") == "same" and produced_by:
                route["primary"] = produced_by
        return route

    def provider_chain(self, route: dict[str, Any]) -> list[dict[str, str]]:
        if route.get("providers"):
            return [
                {"provider": item["provider"], "model": item["model"]}
                for item in route["providers"]
                if item.get("provider") and item.get("model")
            ]
        chain = [route["primary"]]
        fallback = route.get("fallback")
        if fallback:
            chain.append(fallback)
        return chain

    def provider_chain_labels(self, providers: list[dict[str, str]]) -> list[str]:
        return [f"{item['provider']}:{item['model']}" for item in providers]

    def record(
        self,
        stage: str,
        provider: str,
        model: str,
        prompt: str,
        attempt: int,
        status: str,
        latency_ms: float,
        error: str | None,
        ok: bool = True,
        source: str = "deterministic_fallback",
        fallback_used: bool = False,
        provider_chain: list[str] | None = None,
    ) -> dict[str, Any]:
        tokens = estimate_tokens(prompt)
        item = CostRecord(
            stage=stage,  # type: ignore[arg-type]
            provider=provider,
            model=model,
            tokens=tokens,
            latencyMs=latency_ms,
            costUsd=estimate_cost(model, tokens),
            attempt=attempt,
            status=status,  # type: ignore[arg-type]
            error=error,
            source=source,  # type: ignore[arg-type]
            fallbackUsed=fallback_used,
            providerChain=provider_chain or [],
        ).model_dump()
        self.records.append(item)
        return {"ok": ok, **item}

    def cost_breakdown(self) -> dict[str, Any]:
        return {
            "records": self.records,
            "totalTokens": sum(item["tokens"] for item in self.records),
            "estimatedUsd": round(sum(float(item["costUsd"]) for item in self.records), 6),
            "failures": self.failures,
            "liveMode": self.live_mode,
            "providerChain": self.provider_chain_labels(self.provider_chain(self.route_for("intent"))),
        }
