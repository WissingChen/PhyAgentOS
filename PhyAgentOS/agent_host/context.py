"""Project Host-owned conversation state into the Core's model context."""

from __future__ import annotations

from typing import Any, Sequence

from PhyAgentOS.agent_host.config import ModelConfig
from PhyAgentOS.agent_host.history import normalize_history_for_model
from PhyAgentOS.agent_host.protocol import PROTOCOL_VERSION


def build_open_message(
    *,
    conversation_id: str,
    system_prompt: str,
    messages: list[dict[str, Any]],
    tools: Sequence[Any],
    model: ModelConfig,
    system_context: str = "",
) -> dict[str, Any]:
    """Build the ``open`` message that projects Host history into Core state."""
    declarations = [
        dict(tool.declaration()) if hasattr(tool, "declaration") else dict(tool)
        for tool in tools
    ]
    return {
        "type": "open",
        "protocol_version": PROTOCOL_VERSION,
        "conversation_id": conversation_id,
        "system_prompt": system_prompt,
        "system_context": system_context,
        "history": normalize_history_for_model(messages),
        "tools": declarations,
        "model": model.to_wire(),
    }


__all__ = ["build_open_message", "normalize_history_for_model"]
