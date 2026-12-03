from __future__ import annotations

import unittest
from pathlib import Path


class RepositoryGuardTests(unittest.TestCase):
    def test_removed_agent_trees_and_imports_do_not_return(self) -> None:
        root = Path(__file__).resolve().parents[1]
        package = root / "PhyAgentOS"

        removed_trees = [
            "agent",
            "bus",
            "channels",
            "cron",
            "heartbeat",
            "plugins",
            "providers",
            "session",
            "templates",
            "skills",
            "verification",
        ]
        self.assertEqual(
            [name for name in removed_trees if (package / name).exists()], []
        )
        removed_modules = [
            "embodiment_registry.py",
            "forge/binding.py",
            "forge/evidence.py",
            "forge/observation.py",
            "forge/reconciliation.py",
            "forge/task.py",
            "forge/interaction",
        ]
        self.assertEqual(
            [name for name in removed_modules if (package / name).exists()], []
        )

        removed_tree = package / ("run" + "time")
        self.assertFalse(removed_tree.exists())

        forbidden_imports = [
            "PhyAgentOS." + part
            for part in (
                "agent",
                "bus",
                "channels",
                "cron",
                "heartbeat",
                "plugins",
                "providers",
                "run" + "time",
                "session",
                "verification",
            )
        ]
        offenders = []
        for path in [*package.rglob("*.py"), *(root / "scripts").rglob("*.py")]:
            text = path.read_text(encoding="utf-8")
            if any(name in text for name in forbidden_imports):
                offenders.append(str(path.relative_to(root)))
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
