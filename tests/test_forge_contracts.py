from __future__ import annotations

import unittest

from pydantic import ValidationError

from PhyAgentOS.config.schema import Config


class ForgeConfigContractTests(unittest.TestCase):
    def test_legacy_runtime_config_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValidationError, "legacy `runtime` configuration"):
            Config.model_validate({"runtime": {"enabled": True}})

    def test_forge_execution_endpoints_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValidationError, "active installed Skill"):
            Config.model_validate(
                {
                    "forge": {
                        "enabled": True,
                        "apiVersion": "paos-forge-gateway-mvp-plus.v1",
                    }
                }
            )


if __name__ == "__main__":
    unittest.main()
