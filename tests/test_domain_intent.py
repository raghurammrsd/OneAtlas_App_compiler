from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from app_compiler.ai_gateway import AIGateway
from app_compiler.appspec_pipeline import extract_app_intent


class DomainFirstIntentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.gateway = AIGateway(live_mode=False)

    def assert_intent(
        self,
        prompt: str,
        app_type: str,
        domain: str,
        entities: list[str],
        features: list[str],
    ) -> None:
        intent = extract_app_intent(prompt, None, self.gateway)
        self.assertEqual(intent["appType"], app_type, intent)
        self.assertEqual(intent["domain"], domain, intent)
        self.assertGreaterEqual(intent["confidence"], 0.70, intent)
        for entity in entities:
            self.assertIn(entity, intent["entities"], intent)
        for feature in features:
            self.assertIn(feature, intent["features"], intent)

    def test_school_erp_intent(self) -> None:
        self.assert_intent(
            "Create a school ERP with student records, attendance, fee tracking, exams, grades, subjects, and parent notifications.",
            "school_erp",
            "school_erp",
            ["Student", "Attendance", "Fee", "Parent", "Teacher", "Class", "Section", "Subject", "Exam", "Grade"],
            ["attendance", "fees", "exams", "notifications"],
        )

    def test_hospital_intent(self) -> None:
        self.assert_intent(
            "Build a hospital system for patients, doctors, appointments, prescriptions, medical records, ward billing, and insurance claims.",
            "hospital",
            "hospital",
            ["Patient", "Doctor", "Appointment", "Prescription", "MedicalRecord", "Ward", "Billing", "InsuranceClaim"],
            ["scheduling", "billing", "medical_records"],
        )

    def test_veterinary_clinic_intent(self) -> None:
        self.assert_intent(
            "Create a veterinary clinic app for pets, owners, veterinarians, appointments, vaccinations, treatments, and prescriptions.",
            "veterinary_clinic",
            "veterinary_clinic",
            ["Pet", "Owner", "Veterinarian", "Appointment", "Vaccination", "Treatment", "Prescription"],
            ["scheduling", "vaccinations", "treatments"],
        )

    def test_restaurant_intent(self) -> None:
        self.assert_intent(
            "Build a restaurant operations app with orders, menu items, tables, reservations, kitchen tickets, and inventory.",
            "restaurant",
            "restaurant",
            ["Order", "MenuItem", "Table", "Reservation", "KitchenTicket", "Inventory"],
            ["ordering", "reservations", "kitchen_workflow", "inventory"],
        )

    def test_recruitment_crm_intent(self) -> None:
        intent = extract_app_intent(
            "Build a recruitment CRM for candidates, jobs, applications, interviews, and recruiters.",
            None,
            self.gateway,
        )
        self.assertEqual(intent["appType"], "recruitment", intent)
        self.assertEqual(intent["domain"], "recruitment", intent)
        for entity in ["Candidate", "Job", "Application", "Interview", "Recruiter"]:
            self.assertIn(entity, intent["entities"], intent)
        for feature in ["pipeline", "interviews"]:
            self.assertIn(feature, intent["features"], intent)
        self.assertNotIn("Deal", intent["entities"], intent)
        self.assertNotIn("Customer", intent["entities"], intent)
        self.assertNotIn("Company", intent["entities"], intent)

    def test_logistics_intent(self) -> None:
        self.assert_intent(
            "Create a logistics platform for vehicles, drivers, routes, shipments, deliveries, and warehouses.",
            "logistics",
            "logistics",
            ["Vehicle", "Driver", "Route", "Shipment", "Delivery", "Warehouse"],
            ["routing", "delivery_tracking", "warehouse"],
        )

    def test_ngo_intent(self) -> None:
        self.assert_intent(
            "Build an NGO management app for volunteers, donations, campaigns, events, and beneficiaries.",
            "ngo",
            "ngo",
            ["Volunteer", "Donation", "Campaign", "Event", "Beneficiary"],
            ["donations", "campaigns", "events", "reporting"],
        )

    def test_legal_case_management_intent(self) -> None:
        self.assert_intent(
            "Create legal case management software for cases, clients, documents, court dates, and lawyers.",
            "legal",
            "legal",
            ["Case", "Client", "Document", "CourtDate", "Lawyer"],
            ["case_tracking", "document_management", "scheduling"],
        )


if __name__ == "__main__":
    unittest.main()

