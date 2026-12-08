"""Host-side model selection and prompt defaults for the PAOS agent."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

DEFAULT_SYSTEM_PROMPT = (
    "You are the built-in PhyAgentOS assistant. Answer the user directly when no "
    "tool is needed. Use only the tools declared in this conversation. Never claim "
    "that a physical action happened or completed unless a tool result says so; "
    "admission, acceptance, and timeouts are not completion."
)


@dataclass(frozen=True)
class ModelConfig:
    """One model selected by the Host and resolved by the Core process."""

    provider: str = "openai-compatible"
    model: str = "deepseek-chat"
    base_url: str = "https://api.deepseek.com/v1"
    api_key_env: str | None = "DEEPSEEK_API_KEY"
    temperature: float | None = None
    max_tokens: int | None = None
    fake_responses: tuple[dict[str, Any], ...] = field(default_factory=tuple)

    def to_wire(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "provider": self.provider,
            "model": self.model,
            "baseUrl": self.base_url,
        }
        if self.api_key_env is not None:
            payload["apiKeyEnv"] = self.api_key_env
        if self.temperature is not None:
            payload["temperature"] = self.temperature
        if self.max_tokens is not None:
            payload["maxTokens"] = self.max_tokens
        if self.fake_responses:
            payload["fakeResponses"] = list(self.fake_responses)
        return payload


__all__ = ["DEFAULT_SYSTEM_PROMPT", "ModelConfig"]
