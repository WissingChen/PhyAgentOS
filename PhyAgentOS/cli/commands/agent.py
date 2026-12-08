"""The ``paos agent`` command: create one PAOS conversation over the Node Core."""

from __future__ import annotations

from pathlib import Path

import typer

from PhyAgentOS.cli.common import console


def agent_chat(
    message: str | None = typer.Option(
        None, "--message", "-m", help="Send one message and exit"
    ),
    conversation: str | None = typer.Option(
        None, "--conversation", "-c", help="Conversation ID to open or resume"
    ),
    provider: str | None = typer.Option(
        None, "--provider", help="Model provider (openai-compatible or fake)"
    ),
    model: str | None = typer.Option(None, "--model", help="Model name"),
    base_url: str | None = typer.Option(
        None, "--base-url", help="OpenAI-compatible base URL"
    ),
    api_key_env: str | None = typer.Option(
        None, "--api-key-env", help="Environment variable holding the model API key"
    ),
    fake_response: list[str] | None = typer.Option(
        None,
        "--fake-response",
        help="Scripted text reply for --provider fake; repeatable",
    ),
    system_prompt: str | None = typer.Option(
        None, "--system-prompt", help="Override the default agent system prompt"
    ),
):
    """Talk to the PAOS agent through the Python Host and Node Core."""
    import asyncio

    from PhyAgentOS.agent_host import (
        AgentHost,
        ConversationStore,
        ModelConfig,
    )
    from PhyAgentOS.agent_host.worker import WorkerStartError
    from PhyAgentOS.config.loader import load_config
    from PhyAgentOS.interfaces.tui import AgentChatTUI
    from PhyAgentOS.skill_runtime.integration import discover_active_runtime

    settings = load_config().agent_host
    selected_model = ModelConfig(
        provider=provider or settings.model.provider,
        model=model or settings.model.model,
        base_url=base_url or settings.model.base_url,
        api_key_env=(
            api_key_env
            if api_key_env is not None
            else settings.model.api_key_env
        ),
        temperature=settings.model.temperature,
        max_tokens=settings.model.max_tokens,
    )
    if selected_model.provider == "fake":
        if not fake_response:
            console.print(
                "[red]Error: --provider fake requires at least one --fake-response[/red]"
            )
            raise typer.Exit(1)
        from dataclasses import replace

        selected_model = replace(
            selected_model,
            fake_responses=tuple({"text": text} for text in fake_response),
        )
    store = ConversationStore(
        Path(settings.conversation_dir).expanduser()
        if settings.conversation_dir
        else None
    )
    selected_prompt = system_prompt or settings.system_prompt

    try:
        active_runtime = discover_active_runtime()
    except Exception as error:
        console.print(f"[red]Error: {error}[/red]")
        raise typer.Exit(1)
    if active_runtime is None:
        console.print(
            "[dim]No active Skill runtime; Forge Query tools are unavailable.[/dim]"
        )
    else:
        console.print(
            f"[dim]Forge Skill: {active_runtime.skill_name} "
            f"({active_runtime.gateway_url})[/dim]"
        )

    async def run() -> None:
        from PhyAgentOS.agent_host.config import DEFAULT_SYSTEM_PROMPT

        host: AgentHost | None = None
        try:
            host = await AgentHost.create(
                store=store,
                conversation_id=conversation,
                model=selected_model,
                active_runtime=active_runtime,
                system_prompt=selected_prompt or DEFAULT_SYSTEM_PROMPT,
            )
            exit_code = await AgentChatTUI(console).run(host, message)
            if exit_code:
                raise typer.Exit(exit_code)
        except WorkerStartError as error:
            console.print(f"[red]Error: {error}[/red]")
            raise typer.Exit(1)
        except typer.Exit:
            raise
        except Exception as error:
            console.print(f"[red]Error: {error}[/red]")
            raise typer.Exit(1)
        finally:
            if host is not None:
                await host.close()

    try:
        asyncio.run(run())
    except typer.Exit:
        raise
    except KeyboardInterrupt:
        console.print()
        raise typer.Exit(130)
