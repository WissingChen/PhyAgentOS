"""Select the tools a conversation may call and enforce its Host policy."""

from __future__ import annotations

from typing import Any, Protocol, Sequence

from PhyAgentOS.agent_host.protocol import text_content
from PhyAgentOS.forge.agent_tools import ForgeQueryTool, ForgeQueryTools, ForgeToolResult


class AgentToolset(Protocol):
    """The Host-side tool set and execution boundary."""

    @property
    def tools(self) -> list[ForgeQueryTool]: ...

    def get(self, model_name: str) -> ForgeQueryTool | None: ...

    async def invoke(
        self,
        tool: ForgeQueryTool,
        arguments: dict[str, Any],
        *,
        caller_id: str,
    ) -> ForgeToolResult: ...

    async def close(self) -> None: ...


class RuntimeBinding(Protocol):
    """The fixed Skill/Runtime identity a conversation may use for Queries."""

    skill_name: str
    runtime_instance_id: str
    client: Any


class ToolPolicy:
    """One conversation's visible tools and its call-time checks."""

    def __init__(
        self,
        toolset: AgentToolset | None = None,
        *,
        tools: Sequence[ForgeQueryTool] = (),
        active_runtime: RuntimeBinding | None = None,
        state_store: Any | None = None,
    ) -> None:
        self.toolset = toolset
        self._tools = tuple(tools)
        self.active_runtime = active_runtime
        if active_runtime is not None and state_store is None:
            from PhyAgentOS.skill_runtime.state import RuntimeStateStore

            state_store = RuntimeStateStore()
        self.state_store = state_store

    @property
    def tools(self) -> tuple[ForgeQueryTool, ...]:
        return self._tools

    @classmethod
    async def from_client(
        cls,
        client: Any,
        *,
        tool_ids: Sequence[str] | None = None,
        active_runtime: RuntimeBinding | None = None,
        state_store: Any | None = None,
    ) -> ToolPolicy:
        """Discover the conversation's visible Query tools and bind them."""
        toolset = ForgeQueryTools(client, tool_ids=tool_ids, limit=1)
        tools = await toolset.discover()
        return cls(
            toolset,
            tools=tools,
            active_runtime=active_runtime,
            state_store=state_store,
        )

    def get(self, model_name: str) -> ForgeQueryTool | None:
        return self.toolset.get(model_name) if self.toolset is not None else None

    async def execute(
        self,
        name: str,
        arguments: dict[str, Any],
        *,
        caller_id: str,
    ) -> ForgeToolResult:
        """Return one model-facing result, rejecting unavailable or unbound calls."""
        tool = self.get(name)
        if tool is None:
            return ForgeToolResult(
                content=text_content(
                    f"Tool {name!r} is not available in this conversation. "
                    "Do not claim it was executed."
                ),
                is_error=True,
                details={"error": "tool_not_available", "tool": name},
            )

        binding_error = self._runtime_binding_error()
        if binding_error is not None:
            text, details = binding_error
            return ForgeToolResult(
                content=text_content(text),
                is_error=True,
                details=details,
            )

        assert self.toolset is not None
        try:
            return await self.toolset.invoke(
                tool,
                arguments,
                caller_id=caller_id,
            )
        except Exception as error:
            return ForgeToolResult(
                content=text_content(
                    f"Forge Query {tool.tool_id} failed before a Gateway result was "
                    f"available: {error}"
                ),
                is_error=True,
                details={
                    "tool_id": tool.tool_id,
                    "error": "host_exception",
                    "error_type": type(error).__name__,
                },
            )

    async def close(self) -> None:
        if self.toolset is not None:
            await self.toolset.close()

    def _runtime_binding_error(self) -> tuple[str, dict[str, Any]] | None:
        if self.active_runtime is None or self.state_store is None:
            return None
        expected = self.active_runtime.runtime_instance_id
        skill_name = self.active_runtime.skill_name
        try:
            state = self.state_store.load(skill_name)
        except Exception as error:
            return (
                f"Cannot verify the Forge Skill runtime binding for {skill_name!r}: {error}. "
                "Start a new conversation after confirming the active runtime.",
                {
                    "error": "runtime_binding_unverifiable",
                    "skill_name": skill_name,
                    "expected_runtime_instance_id": expected,
                    "error_type": type(error).__name__,
                },
            )
        if state is None or state.status != "running":
            return (
                f"Forge Skill runtime {skill_name!r} is no longer running. "
                "Start a new conversation after confirming the active runtime.",
                {
                    "error": "runtime_binding_changed",
                    "skill_name": skill_name,
                    "expected_runtime_instance_id": expected,
                    "current_status": None if state is None else state.status,
                    "current_runtime_instance_id": (
                        None if state is None else state.runtime_instance_id
                    ),
                },
            )
        if state.runtime_instance_id != expected:
            return (
                f"Forge Skill runtime {skill_name!r} changed from {expected} to "
                f"{state.runtime_instance_id}. This conversation is bound to the old "
                "instance; start a new conversation instead of replaying the query.",
                {
                    "error": "runtime_binding_changed",
                    "skill_name": skill_name,
                    "expected_runtime_instance_id": expected,
                    "current_status": state.status,
                    "current_runtime_instance_id": state.runtime_instance_id,
                },
            )
        return None


__all__ = ["AgentToolset", "RuntimeBinding", "ToolPolicy"]
