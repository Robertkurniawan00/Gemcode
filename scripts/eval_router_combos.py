"""
Offline & Live Evaluation Harness for 9Router Combos and RTK Credit Saver.
Compares routing combos, RTK compression ratios, and estimated USD cost
using synthetic benchmark payloads (safe, zero external network calls by default).
"""

import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src import config as config_mod
from src.providers.router import SmartRouterProvider, estimate_cost_usd
from src.providers.rtk import apply_rtk_to_contents


def run_benchmark() -> dict:
    sample_test_log = (
        "\n".join(f"test_case_{i} (tests.test_sample.Suite) ... ok" for i in range(40))
        + "\nFAIL: test_edge_case (tests.test_sample.Suite)\nAssertionError: 1 != 2\n"
    )
    sample_contents = [
        {"role": "user", "parts": [{"text": "Fix the failing unit test"}]},
        {
            "role": "user",
            "parts": [{"functionResponse": {"name": "run_command", "response": {"output": sample_test_log}}}],
        },
    ]
    heavy_payload = [
        {"role": "user", "parts": [{"text": "Analyze this production architecture trace:\n" + ("traceback line failed AssertionError at module.py\n" * 140)}]},
    ]

    with tempfile.TemporaryDirectory() as td:
        cfg_file = Path(td) / "settings.json"
        router_file = Path(td) / "router_config.json"
        app_cfg = {"provider": "router", "gemini_api_key": "dummy-app-key"}
        cfg_file.write_text(json.dumps(app_cfg), encoding="utf-8")
        router_file.write_text(
            json.dumps({
                "default_combo": "balanced",
                "free_only_mode": False,
                "connections": [
                    {
                        "id": "conn_or_paid",
                        "preset": "openrouter",
                        "name": "OpenRouter",
                        "api_key": "sk-or-test",
                        "tier": 1,
                        "enabled": True,
                        "models": ["openai/gpt-4o", "openai/gpt-4o-mini"],
                    },
                    {
                        "id": "conn_gem_free",
                        "preset": "gemini",
                        "name": "Gemini Free",
                        "api_key": "AIza-test",
                        "tier": 3,
                        "enabled": True,
                        "models": ["gemini-flash-lite-latest", "gemini-2.5-flash"],
                    },
                ],
                "combos": [
                    {
                        "id": "balanced",
                        "name": "Balanced",
                        "strategy": "fallback",
                        "auto_include_tiers": False,
                        "targets": [
                            {"connection_id": "conn_gem_free", "model": "gemini-flash-lite-latest"},
                            {"connection_id": "conn_or_paid", "model": "openai/gpt-4o-mini"},
                        ],
                    },
                    {
                        "id": "ultra",
                        "name": "Ultra",
                        "strategy": "fallback",
                        "auto_include_tiers": False,
                        "targets": [
                            {"connection_id": "conn_or_paid", "model": "openai/gpt-4o"},
                            {"connection_id": "conn_gem_free", "model": "gemini-2.5-flash"},
                        ],
                    },
                ],
            }),
            encoding="utf-8",
        )
        with patch.object(config_mod, "CONFIG_FILE", cfg_file):
            _, stats_bal = apply_rtk_to_contents(sample_contents, max_chars=2400, min_compress_chars=600)
            _, stats_ultra = apply_rtk_to_contents(sample_contents, max_chars=1200, min_compress_chars=350)
            _, stats_heavy = apply_rtk_to_contents(heavy_payload, max_chars=2400, min_compress_chars=600)
            router = SmartRouterProvider(app_config=app_cfg)
            bal_list, _ = router.resolve_targets(requested_model="balanced", role_hint="research", complexity_hint="low")
            ult_list, _ = router.resolve_targets(requested_model="ultra", role_hint="planner", complexity_hint="high")
            balanced_targets = [f"{t['connection_id']}:{t['model']}" for t in bal_list]
            ultra_targets = [f"{t['connection_id']}:{t['model']}" for t in ult_list]

    return {
        "rtk_balanced": stats_bal,
        "rtk_ultra": stats_ultra,
        "rtk_heavy_user_3k": stats_heavy,
        "router_balanced_targets": balanced_targets,
        "router_ultra_targets": ultra_targets,
        "cost_gpt4o_mini_1m": estimate_cost_usd("gpt-4o-mini", 500_000, 500_000, tier=2),
        "cost_gpt4o_1m": estimate_cost_usd("gpt-4o", 500_000, 500_000, tier=1),
        "cost_free_tier3": estimate_cost_usd("gemini-flash-lite-latest", 500_000, 500_000, tier=3),
    }


if __name__ == "__main__":
    print(json.dumps(run_benchmark(), indent=2))
