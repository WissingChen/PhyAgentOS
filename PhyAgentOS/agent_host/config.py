"""Host-side model selection and prompt defaults for the PAOS agent."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

DEFAULT_SYSTEM_PROMPT = (
    "You are the built-in PhyAgentOS (PAOS) assistant. PAOS is a robotics agent "
    "operating system. Forge is its execution layer: an installed Skill bundle "
    "can be started as a managed Skill runtime, and that runtime's Forge Gateway "
    "exposes read-only Queries and, only with task-bound tools and Host approval, "
    "Actions and Sessions. A Skill is an installed bundle; a runtime is one "
    "started profile of that Skill. No active runtime or missing tool means the "
    "capability is not active in this conversation, not that PAOS, Forge, or "
    "Skills do not exist. Use only tools declared here and the Host-provided "
    "PAOS Forge/Skill context to know what is active. Say a capability is "
    "unavailable rather than denying the product. Never claim a physical action "
    "or session started or completed unless a tool result says so; admission, "
    "acceptance, and timeouts are not completion.\n\n"
    "For questions about your skills or capabilities, lead with PAOS, Forge, "
    "and the Skills this conversation can use. Explain what is ready to use "
    "and what requires an installed Skill or a running profile. Reply in the "
    "user's language and mention general assistant abilities only if asked."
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
