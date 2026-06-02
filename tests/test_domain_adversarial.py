from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from app_compiler.ai_gateway import AIGateway
from app_compiler.appspec_domain import DOMAIN_ENTITY_RULES
from app_compiler.appspec_pipeline import extract_app_intent


class DomainAdversarialTests(unittest.TestCase):
    def setUp(self) -> None:
        self.gateway = AIGateway(live_mode=False)

    def assert_domain(self, prompt: str, app_type: str, required: set[str] | None = None) -> None:
        intent = extract_app_intent(prompt, None, self.gateway)
        rule = DOMAIN_ENTITY_RULES[app_type]
        required_entities = required or rule["required"]
        self.assertEqual(intent["appType"], app_type, intent)
        self.assertEqual(intent["domain"], app_type, intent)
        self.assertGreaterEqual(intent["confidence"], 0.80, intent)
        self.assertTrue(intent["domain_evidence"], intent)
        for entity in required_entities:
            self.assertIn(entity, intent["entities"], intent)
        for entity in rule["forbidden"]:
            self.assertNotIn(entity, intent["entities"], intent)

    def test_education_domain(self) -> None:
        self.assert_domain("School ERP for students, teachers, attendance, fees, classes, parents, exams, and grades.", "school_erp")

    def test_healthcare_domain(self) -> None:
        self.assert_domain("Hospital system for patients, doctors, appointments, prescriptions, billing, wards, and medical records.", "hospital")

    def test_veterinary_domain(self) -> None:
        self.assert_domain("Veterinary clinic app for pets, owners, veterinarians, vaccinations, treatments, and appointments.", "veterinary_clinic")

    def test_recruitment_domain(self) -> None:
        self.assert_domain("Recruitment CRM for candidates, jobs, interviews, applications, and recruiters.", "recruitment")

    def test_logistics_domain(self) -> None:
        self.assert_domain("Logistics platform for vehicles, drivers, routes, shipments, deliveries, and warehouses.", "logistics")

    def test_ngo_domain(self) -> None:
        self.assert_domain("NGO platform for volunteers, donations, campaigns, beneficiaries, and events.", "ngo")

    def test_legal_domain(self) -> None:
        self.assert_domain("Legal case management for cases, clients, documents, court dates, and lawyers.", "legal")

    def test_restaurant_domain(self) -> None:
        self.assert_domain("Restaurant operations system for menu items, tables, orders, reservations, kitchen tickets, and inventory.", "restaurant")

    def test_gym_domain(self) -> None:
        self.assert_domain("Gym management app for members, trainers, workout plans, subscriptions, and attendance.", "gym")

    def test_manufacturing_domain(self) -> None:
        self.assert_domain("Manufacturing platform for work orders, machines, materials, production batches, products, and quality checks.", "manufacturing")

    def test_agriculture_domain(self) -> None:
        self.assert_domain("Agriculture app for farms, fields, crops, harvest planning, equipment, and irrigation schedules.", "agriculture")

    def test_real_estate_domain(self) -> None:
        self.assert_domain("Real estate CRM for properties, leads, agents, visits, owners, and deals.", "real_estate")

    def test_low_confidence_crm_requests_clarification(self) -> None:
        intent = extract_app_intent("Build a CRM", None, self.gateway)
        self.assertEqual(intent["appType"], "crm", intent)
        self.assertTrue(intent["clarification_required"], intent)
        self.assertTrue(intent["clarification_questions"], intent)
        self.assertIn("What type of CRM", intent["clarification_questions"][0], intent)
        self.assertIn("clarification_reason", intent, intent)

    def test_clarification_answer_reruns_domain_extraction(self) -> None:
        intent = extract_app_intent("Build a CRM\nClarification: Real estate CRM for property agents.", None, self.gateway)
        self.assertEqual(intent["appType"], "real_estate", intent)
        self.assertEqual(intent["domain"], "real_estate", intent)
        self.assertFalse(intent["clarification_required"], intent)
        self.assertIn("Real estate CRM for property agents.", intent["clarification_answers"], intent)
        for entity in ["Property", "Agent", "Lead"]:
            self.assertIn(entity, intent["entities"], intent)


if __name__ == "__main__":
    unittest.main()
