from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from app_compiler.pipeline import compile_app


class PipelineTests(unittest.TestCase):
    def test_crm_prompt_compiles_and_executes(self) -> None:
        result = compile_app("Build a CRM with login, contacts, dashboard, role-based access, and premium plan with payments. Admins can see analytics.")
        self.assertTrue(result["ok"], result["validation"])
        self.assertTrue(result["runtime"]["ok"], result["runtime"])
        tables = {table["name"] for table in result["config"]["database"]["tables"]}
        self.assertIn("contacts", tables)
        self.assertIn("payments", tables)
        self.assertIn("analytics_events", tables)

    def test_missing_table_fault_is_repaired(self) -> None:
        result = compile_app("Build a marketplace with vendors, listings, orders, and payments.", simulate_fault="missing_table")
        self.assertTrue(result["ok"], result["validation"])
        self.assertGreater(result["metrics"]["repairActions"], 0)

    def test_deterministic_for_same_input(self) -> None:
        prompt = "Create a support desk with customers, tickets, agents, comments, and dashboard."
        first = compile_app(prompt)
        second = compile_app(prompt)
        self.assertEqual(first["config"]["buildId"], second["config"]["buildId"])
        self.assertEqual(first["config"]["database"], second["config"]["database"])


if __name__ == "__main__":
    unittest.main()
