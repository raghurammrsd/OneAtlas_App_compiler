from __future__ import annotations

import sys
import time
import unittest
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from app_compiler.pipeline import compile_app
from app_compiler.appspec_jobs import create_generation_job, get_generation_job, manual_repair
from app_compiler.appspec_pipeline import run_appspec_pipeline
from app_compiler.integration_registry import get_integration_registry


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

    def test_appspec_pipeline_generates_executable_workflows(self) -> None:
        result = run_appspec_pipeline("Task manager for an engineering team. Tasks have due dates, assignees, priorities, and status. Team lead gets a Slack message when a task is overdue.")
        self.assertTrue(result["ok"], result["validation"])
        self.assertEqual(result["intent"]["integrations_requested"], ["slack"])
        self.assertTrue(result["runtime"]["ok"], result["runtime"])
        workflows = result["appSpec"]["workflowStubs"]
        self.assertTrue(any(workflow["integration"] == "slack" and workflow["trigger"]["entity"] == "Task" for workflow in workflows))

    def test_appspec_schema_requires_tenant_and_bidirectional_relations(self) -> None:
        result = run_appspec_pipeline("Build a CRM with contacts, companies, and deals.")
        self.assertTrue(result["ok"], result["validation"])
        entities = {entity["name"]: entity for entity in result["dataSchema"]["entities"]}
        self.assertTrue(all(any(field["name"] == "tenantId" for field in entity["fields"]) for entity in entities.values()))
        deal = entities["Deal"]
        company_relation = next(relation for relation in deal["relations"] if relation["target"] == "Company")
        company = entities["Company"]
        self.assertTrue(any(relation["target"] == "Deal" and relation["foreignKey"] == company_relation["foreignKey"] for relation in company["relations"]))

    def test_appspec_repair_fixes_missing_tenant_and_page_api(self) -> None:
        result = run_appspec_pipeline("Build CRM")
        broken_schema = deepcopy(result["dataSchema"])
        broken_schema["entities"][0]["fields"] = [field for field in broken_schema["entities"][0]["fields"] if field["name"] != "tenantId"]
        repaired_schema = manual_repair(None, "schema", broken_schema)
        self.assertTrue(repaired_schema["ok"], repaired_schema)
        self.assertGreater(len(repaired_schema["repairLog"]), 0)

        broken_spec = deepcopy(result["appSpec"])
        entity = broken_spec["pages"][0]["boundEntity"]
        broken_spec["apiEndpoints"] = [endpoint for endpoint in broken_spec["apiEndpoints"] if endpoint["boundEntity"] != entity]
        repaired_spec = manual_repair(None, "appspec", broken_spec, "page has no endpoint")
        self.assertTrue(repaired_spec["ok"], repaired_spec)
        self.assertTrue(any(entry["strategy"] == "consistency_repair" for entry in repaired_spec["repairLog"]))

    def test_integration_registry_exposes_required_implemented_integrations(self) -> None:
        registry = get_integration_registry()
        implemented = set(registry["implemented"])
        self.assertTrue({"slack", "whatsapp", "gmail", "stripe", "webhook"}.issubset(implemented))
        self.assertGreaterEqual(len(registry["stubbed"]), 5)

    def test_generation_job_records_events_and_costs(self) -> None:
        created = create_generation_job("E-commerce backend. Products, orders, customers, payments via Stripe. Order confirmation sent via Gmail.", previous_spec=None)
        job = None
        for _ in range(20):
            job = get_generation_job(created["jobId"])
            if job and job["status"] in {"complete", "failed"}:
                break
            time.sleep(0.02)
        self.assertIsNotNone(job)
        self.assertEqual(job["status"], "complete", job)
        self.assertTrue(job["events"])
        self.assertGreater(job["result"]["costBreakdown"]["estimatedUsd"], 0)


if __name__ == "__main__":
    unittest.main()
