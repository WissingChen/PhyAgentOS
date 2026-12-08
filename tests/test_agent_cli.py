from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from PhyAgentOS.cli.app import app

NODE = shutil.which("node")
WORKER = (
    Path(__file__).parents[1]
    / "PhyAgentOS"
    / "agent_core"
    / "dist"
    / "worker.mjs"
)
pytestmark = pytest.mark.skipif(
    NODE is None or not WORKER.is_file(),
    reason="agent_core is not built or Node.js is unavailable",
)


def test_paos_agent_uses_the_fake_model_for_a_normal_turn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    result = CliRunner().invoke(
        app,
        [
            "agent",
            "--provider",
            "fake",
            "--fake-response",
            "fake hello",
            "--conversation",
            "cli-smoke",
            "--message",
            "hi",
        ],
    )
    assert result.exit_code == 0, result.output
    assert "fake hello" in result.output
    saved = tmp_path / ".PhyAgentOS" / "agent" / "conversations" / "cli-smoke.json"
    assert saved.is_file()
