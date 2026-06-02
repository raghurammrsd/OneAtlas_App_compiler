from __future__ import annotations

import time
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from .ai_gateway import AIGateway
from .appspec_repair import repair_stage
from .appspec_runtime import execute_appspec_runtime
from .appspec_validation import validate_stage
from .integration_registry import INTEGRATION_ALIASES, action_exists, first_action, integration_exists, valid_integrations
from .utils import contains_any, normalize_text, pluralize, slugify, stable_hash, title_case, words

EventSink = Callable[[dict[str, Any]], None]

APP_TYPE_PROFILES: dict[str, dict[str, Any]] = {
    "school_erp": {
        "label": "School ERP",
        "domain": "school_erp",
        "keywords": ["school", "erp", "student", "students", "teacher", "teachers", "parent", "parents", "class", "section", "attendance", "exam", "grade", "subject", "fee", "fees"],
        "entities": ["Student", "Teacher", "Parent", "Class", "Section", "Attendance", "Exam", "Grade", "Subject", "Fee"],
        "features": ["auth", "rbac", "attendance", "fees", "exams", "notifications", "reporting", "crud"],
        "roles": ["admin", "teacher", "parent", "student"],
    },
    "hospital": {
        "label": "Hospital",
        "domain": "hospital",
        "keywords": ["hospital", "clinic", "patient", "patients", "doctor", "doctors", "appointment", "appointments", "prescription", "medical record", "ward", "billing", "insurance claim"],
        "entities": ["Patient", "Doctor", "Appointment", "Prescription", "MedicalRecord", "Ward", "Billing", "InsuranceClaim"],
        "features": ["auth", "rbac", "scheduling", "billing", "medical_records", "reporting", "crud"],
        "roles": ["admin", "doctor", "nurse", "receptionist"],
    },
    "veterinary_clinic": {
        "label": "Veterinary Clinic",
        "domain": "veterinary_clinic",
        "keywords": ["veterinary", "vet", "pet", "pets", "owner", "owners", "veterinarian", "vaccination", "treatment"],
        "entities": ["Pet", "Owner", "Veterinarian", "Appointment", "Vaccination", "Treatment", "Prescription"],
        "features": ["auth", "rbac", "scheduling", "vaccinations", "treatments", "notifications", "crud"],
        "roles": ["admin", "veterinarian", "receptionist"],
    },
    "restaurant": {
        "label": "Restaurant",
        "domain": "restaurant",
        "keywords": ["restaurant", "menu", "menu item", "table", "reservation", "kitchen", "kitchen ticket", "order", "orders", "inventory"],
        "entities": ["Order", "MenuItem", "Table", "Reservation", "KitchenTicket", "Inventory"],
        "features": ["auth", "rbac", "ordering", "reservations", "inventory", "kitchen_workflow", "crud"],
        "roles": ["admin", "manager", "server", "kitchen_staff"],
    },
    "gym": {
        "label": "Gym",
        "domain": "gym",
        "keywords": ["gym", "fitness", "member", "members", "trainer", "workout", "workout plan", "subscription"],
        "entities": ["Member", "Trainer", "WorkoutPlan", "Subscription", "Attendance"],
        "features": ["auth", "rbac", "subscriptions", "attendance", "scheduling", "crud"],
        "roles": ["admin", "trainer", "member"],
    },
    "recruitment": {
        "label": "Recruitment",
        "domain": "recruitment",
        "keywords": ["recruitment", "recruiting", "candidate", "candidates", "job", "jobs", "interview", "application", "recruiter", "hiring"],
        "entities": ["Candidate", "Job", "Interview", "Application", "Recruiter"],
        "features": ["auth", "rbac", "pipeline", "interviews", "approvals", "notifications", "crud"],
        "roles": ["admin", "recruiter", "hiring_manager"],
    },
    "real_estate": {
        "label": "Real Estate",
        "domain": "real_estate",
        "keywords": ["real estate", "property", "properties", "agent", "agents", "visit", "visits", "owner", "owners", "leads", "deal", "deals"],
        "entities": ["Property", "Lead", "Agent", "Deal", "Visit", "Owner"],
        "features": ["auth", "rbac", "scheduling", "pipeline", "notifications", "crud"],
        "roles": ["admin", "agent", "owner"],
    },
    "logistics": {
        "label": "Logistics",
        "domain": "logistics",
        "keywords": ["logistics", "vehicle", "vehicles", "driver", "drivers", "route", "routes", "shipment", "shipments", "delivery", "deliveries", "warehouse"],
        "entities": ["Vehicle", "Driver", "Route", "Shipment", "Delivery", "Warehouse"],
        "features": ["auth", "rbac", "routing", "delivery_tracking", "warehouse", "reporting", "crud"],
        "roles": ["admin", "dispatcher", "driver", "warehouse_manager"],
    },
    "legal": {
        "label": "Legal Case Management",
        "domain": "legal",
        "keywords": ["legal", "law", "case", "cases", "client", "clients", "document", "documents", "court date", "court dates", "lawyer", "lawyers"],
        "entities": ["Case", "Client", "Document", "CourtDate", "Lawyer"],
        "features": ["auth", "rbac", "document_management", "scheduling", "case_tracking", "crud"],
        "roles": ["admin", "lawyer", "paralegal"],
    },
    "ngo": {
        "label": "NGO",
        "domain": "ngo",
        "keywords": ["ngo", "nonprofit", "volunteer", "volunteers", "donation", "donations", "campaign", "campaigns", "beneficiary", "beneficiaries", "event", "events"],
        "entities": ["Volunteer", "Donation", "Campaign", "Event", "Beneficiary"],
        "features": ["auth", "rbac", "donations", "campaigns", "events", "reporting", "crud"],
        "roles": ["admin", "coordinator", "volunteer"],
    },
    "manufacturing": {
        "label": "Manufacturing",
        "domain": "manufacturing",
        "keywords": ["manufacturing", "factory", "production", "work order", "work orders", "machine", "machines", "material", "materials", "quality check", "quality checks", "batch", "batches"],
        "entities": ["Product", "WorkOrder", "Machine", "Material", "ProductionBatch", "QualityCheck", "Supplier", "Inventory"],
        "features": ["auth", "rbac", "production_planning", "quality_control", "inventory", "reporting", "crud"],
        "roles": ["admin", "plant_manager", "operator", "quality_manager"],
    },
    "agriculture": {
        "label": "Agriculture",
        "domain": "agriculture",
        "keywords": ["agriculture", "farm", "farms", "field", "fields", "crop", "crops", "harvest", "harvests", "irrigation", "equipment", "livestock"],
        "entities": ["Farm", "Field", "Crop", "Harvest", "Equipment", "IrrigationSchedule", "Inventory"],
        "features": ["auth", "rbac", "crop_tracking", "harvest_planning", "irrigation", "inventory", "reporting", "crud"],
        "roles": ["admin", "farm_manager", "field_worker"],
    },
    "crm": {
        "label": "CRM",
        "domain": "crm",
        "keywords": ["crm", "sales", "leads", "contact", "contacts", "deal", "pipeline"],
        "entities": ["Lead", "Contact", "Company", "Deal", "Activity"],
        "features": ["auth", "rbac", "dashboard", "search", "crud"],
        "roles": ["admin", "manager", "agent"],
    },
    "project_management": {
        "label": "Project Management",
        "domain": "project_management",
        "keywords": ["task", "tasks", "project", "projects", "milestone", "engineering team", "tracker"],
        "entities": ["Project", "Milestone", "Task", "Comment"],
        "features": ["auth", "dashboard", "notifications", "crud"],
        "roles": ["admin", "team_lead", "member"],
    },
    "ecommerce": {
        "label": "E-Commerce",
        "domain": "ecommerce",
        "keywords": ["ecommerce", "e-commerce", "commerce", "shop", "store", "orders", "customers"],
        "entities": ["Product", "Customer", "Order", "Payment"],
        "features": ["auth", "dashboard", "payments", "crud"],
        "roles": ["admin", "staff", "customer"],
    },
    "hr_tool": {
        "label": "HR Tool",
        "domain": "hr_tool",
        "keywords": ["hr", "employee", "employees", "leave", "performance", "reviews", "company"],
        "entities": ["Employee", "LeaveRequest", "PerformanceReview"],
        "features": ["auth", "rbac", "approval", "dashboard", "crud"],
        "roles": ["admin", "manager", "employee"],
    },
    "inventory": {
        "label": "Inventory",
        "domain": "inventory",
        "keywords": ["inventory", "warehouse", "stock", "supplier", "suppliers", "products"],
        "entities": ["Product", "StockMovement", "Supplier"],
        "features": ["auth", "dashboard", "notifications", "crud"],
        "roles": ["admin", "operator", "manager"],
    },
    "content_platform": {
        "label": "Content Platform",
        "domain": "content_platform",
        "keywords": ["notion", "cms", "content", "blog", "doctors", "docs", "knowledge", "wiki"],
        "entities": ["Workspace", "Page", "Comment"],
        "features": ["auth", "dashboard", "search", "crud"],
        "roles": ["admin", "editor", "member"],
    },
    "analytics": {
        "label": "Analytics",
        "domain": "analytics",
        "keywords": ["analytics platform", "analytics app", "metrics dashboard", "reports dashboard", "kpi dashboard"],
        "entities": ["Report", "Metric", "AnalyticsEvent"],
        "features": ["auth", "dashboard", "analytics", "crud"],
        "roles": ["admin", "analyst", "viewer"],
    },
    "custom": {
        "label": "Custom App",
        "domain": "custom",
        "keywords": ["app", "tool", "platform", "system", "portal"],
        "entities": ["Record", "Request"],
        "features": ["auth", "dashboard", "crud"],
        "roles": ["admin", "member"],
    },
}

ENTITY_KEYWORDS: dict[str, list[str]] = {
    "Student": ["student", "students", "student records"],
    "Teacher": ["teacher", "teachers"],
    "Parent": ["parent", "parents"],
    "Class": ["class", "classes"],
    "Section": ["section", "sections"],
    "Attendance": ["attendance"],
    "Exam": ["exam", "exams"],
    "Grade": ["grade", "grades"],
    "Subject": ["subject", "subjects"],
    "Fee": ["fee", "fees", "fee tracking"],
    "Doctor": ["doctor", "doctors"],
    "Appointment": ["appointment", "appointments"],
    "Prescription": ["prescription", "prescriptions"],
    "MedicalRecord": ["medical record", "medical records"],
    "Ward": ["ward", "wards"],
    "Billing": ["billing"],
    "InsuranceClaim": ["insurance claim", "insurance claims"],
    "Pet": ["pet", "pets"],
    "Owner": ["owner", "owners"],
    "Veterinarian": ["veterinarian", "veterinarians", "vet", "vets"],
    "Vaccination": ["vaccination", "vaccinations", "vaccine", "vaccines"],
    "Treatment": ["treatment", "treatments"],
    "MenuItem": ["menu item", "menu items", "menu"],
    "Table": ["table", "tables"],
    "Reservation": ["reservation", "reservations"],
    "KitchenTicket": ["kitchen ticket", "kitchen tickets", "kitchen"],
    "Inventory": ["inventory"],
    "Member": ["member", "members"],
    "Trainer": ["trainer", "trainers"],
    "WorkoutPlan": ["workout plan", "workout plans", "workout"],
    "Candidate": ["candidate", "candidates"],
    "Interview": ["interview", "interviews"],
    "Application": ["application", "applications"],
    "Recruiter": ["recruiter", "recruiters"],
    "Agent": ["agent", "agents"],
    "Visit": ["visit", "visits", "showing", "showings"],
    "Vehicle": ["vehicle", "vehicles"],
    "Driver": ["driver", "drivers"],
    "Route": ["route", "routes"],
    "Shipment": ["shipment", "shipments"],
    "Delivery": ["delivery", "deliveries"],
    "Warehouse": ["warehouse", "warehouses"],
    "Case": ["case", "cases"],
    "Client": ["client", "clients"],
    "Document": ["document", "documents"],
    "CourtDate": ["court date", "court dates", "hearing", "hearings"],
    "Lawyer": ["lawyer", "lawyers", "attorney", "attorneys"],
    "Volunteer": ["volunteer", "volunteers"],
    "Donation": ["donation", "donations"],
    "Campaign": ["campaign", "campaigns"],
    "Beneficiary": ["beneficiary", "beneficiaries"],
    "WorkOrder": ["work order", "work orders"],
    "Machine": ["machine", "machines", "equipment line"],
    "Material": ["material", "materials", "raw material", "raw materials"],
    "ProductionBatch": ["production batch", "production batches", "batch", "batches"],
    "QualityCheck": ["quality check", "quality checks", "inspection", "inspections"],
    "Farm": ["farm", "farms"],
    "Field": ["field", "fields"],
    "Crop": ["crop", "crops"],
    "Harvest": ["harvest", "harvests"],
    "Equipment": ["equipment", "tractor", "tractors"],
    "IrrigationSchedule": ["irrigation", "irrigation schedule", "watering"],
    "Record": ["record", "records"],
    "Request": ["request", "requests"],
    "User": ["login", "user", "users", "role", "roles", "auth"],
    "Lead": ["leads", "sales lead", "sales leads"],
    "Contact": ["contact", "contacts"],
    "Company": ["company", "companies", "account", "accounts"],
    "Deal": ["deal", "deals", "pipeline", "opportunity"],
    "Property": ["property", "properties", "real estate", "listing"],
    "Activity": ["activity", "follow up", "follow-up"],
    "Project": ["project", "projects", "tracker"],
    "Milestone": ["milestone", "milestones"],
    "Task": ["task", "tasks", "todo"],
    "Comment": ["comment", "comments", "notes"],
    "Product": ["product", "products", "catalog"],
    "StockMovement": ["stock movement", "stock movements", "stock", "warehouse", "low stock"],
    "Supplier": ["supplier", "suppliers"],
    "Customer": ["customer", "customers"],
    "Order": ["order", "orders"],
    "Payment": ["payment", "payments", "charge", "checkout"],
    "Plan": ["plan", "premium", "pricing"],
    "Subscription": ["subscription", "subscriptions"],
    "Employee": ["employee", "employees"],
    "LeaveRequest": ["leave request", "leave requests", "leave"],
    "PerformanceReview": ["performance review", "performance reviews", "review"],
    "Event": ["event", "events"],
    "Attendee": ["attendee", "attendees", "register", "registration"],
    "CheckIn": ["check-in", "check in", "qr"],
    "Workspace": ["workspace", "notion"],
    "Page": ["page", "pages", "doc", "docs", "notion"],
    "Patient": ["doctor", "doctors", "patient", "patients"],
    "MedicalNote": ["medical note", "medical notes"],
    "Invoice": ["invoice", "invoices", "invoicing"],
    "AnalyticsEvent": ["analytics", "metrics"],
    "Report": ["report", "reports"],
}

FEATURE_KEYWORDS: dict[str, list[str]] = {
    "auth": ["login", "sign in", "auth", "authentication", "roles"],
    "rbac": ["role", "roles", "permissions", "admin"],
    "dashboard": ["dashboard", "overview", "analytics"],
    "analytics": ["analytics", "metrics", "reports"],
    "payments": ["payment", "payments", "stripe", "checkout", "subscription", "subscriptions", "premium"],
    "notifications": ["notification", "notifications", "message", "alert", "alerts", "email", "slack", "whatsapp"],
    "approval": ["approve", "approved", "approval"],
    "search": ["search", "filter"],
    "attendance": ["attendance", "check in", "check-in"],
    "fees": ["fee", "fees", "tuition"],
    "exams": ["exam", "exams", "grade", "grades"],
    "billing": ["billing", "invoice", "invoices", "insurance", "claim", "claims"],
    "medical_records": ["medical record", "medical records", "prescription", "prescriptions"],
    "scheduling": ["appointment", "appointments", "schedule", "scheduling", "reservation", "reservations", "court date", "court dates", "visit", "visits"],
    "vaccinations": ["vaccination", "vaccinations", "vaccine", "vaccines"],
    "treatments": ["treatment", "treatments"],
    "ordering": ["order", "orders", "menu"],
    "reservations": ["reservation", "reservations", "table", "tables"],
    "kitchen_workflow": ["kitchen", "kitchen ticket", "kitchen tickets"],
    "subscriptions": ["subscription", "subscriptions", "membership"],
    "interviews": ["interview", "interviews"],
    "routing": ["route", "routes", "routing"],
    "delivery_tracking": ["delivery", "deliveries", "shipment", "shipments"],
    "warehouse": ["warehouse", "warehouses"],
    "document_management": ["document", "documents"],
    "case_tracking": ["case", "cases", "court"],
    "donations": ["donation", "donations"],
    "campaigns": ["campaign", "campaigns"],
    "events": ["event", "events"],
    "production_planning": ["production", "work order", "work orders", "batch", "batches"],
    "quality_control": ["quality", "quality check", "quality checks", "inspection", "inspections"],
    "crop_tracking": ["crop", "crops", "field", "fields"],
    "harvest_planning": ["harvest", "harvests"],
    "irrigation": ["irrigation", "watering"],
    "real_time_chat": ["chat", "real-time chat", "realtime chat"],
    "file_uploads": ["file upload", "file uploads", "attachments"],
    "native_mobile": ["native mobile", "mobile app"],
    "marketplace": ["marketplace", "vendors"],
    "ai_prioritization": ["smart", "smarter", "ai", "prioritize", "prioritization"],
}

FIELD_TEMPLATES: dict[str, list[tuple[str, str, bool]]] = {
    "Student": [("name", "string", False), ("admissionNumber", "string", False), ("gradeLevel", "string", True), ("status", "enum", False)],
    "Teacher": [("name", "string", False), ("email", "email", True), ("department", "string", True), ("status", "enum", False)],
    "Parent": [("name", "string", False), ("phone", "string", True), ("email", "email", True), ("status", "enum", False)],
    "Class": [("name", "string", False), ("academicYear", "string", True), ("status", "enum", False)],
    "Section": [("name", "string", False), ("capacity", "integer", True), ("status", "enum", False)],
    "Attendance": [("attendanceDate", "datetime", False), ("status", "enum", False), ("remarks", "text", True)],
    "Exam": [("name", "string", False), ("examDate", "datetime", True), ("status", "enum", False)],
    "Grade": [("score", "decimal", False), ("gradeLetter", "string", True), ("remarks", "text", True)],
    "Subject": [("name", "string", False), ("code", "string", True), ("status", "enum", False)],
    "Fee": [("amount", "decimal", False), ("dueDate", "datetime", True), ("status", "enum", False)],
    "Doctor": [("name", "string", False), ("specialty", "string", True), ("email", "email", True), ("status", "enum", False)],
    "Appointment": [("scheduledAt", "datetime", False), ("reason", "text", True), ("status", "enum", False)],
    "Prescription": [("medication", "string", False), ("dosage", "string", True), ("instructions", "text", True), ("issuedAt", "datetime", True)],
    "MedicalRecord": [("summary", "text", False), ("recordType", "enum", True), ("recordedAt", "datetime", False)],
    "Ward": [("name", "string", False), ("capacity", "integer", True), ("status", "enum", False)],
    "Billing": [("amount", "decimal", False), ("status", "enum", False), ("billedAt", "datetime", True)],
    "InsuranceClaim": [("claimNumber", "string", False), ("status", "enum", False), ("amount", "decimal", True)],
    "Pet": [("name", "string", False), ("species", "string", False), ("breed", "string", True), ("status", "enum", False)],
    "Owner": [("name", "string", False), ("phone", "string", True), ("email", "email", True), ("status", "enum", False)],
    "Veterinarian": [("name", "string", False), ("email", "email", True), ("licenseNumber", "string", True), ("status", "enum", False)],
    "Vaccination": [("vaccineName", "string", False), ("administeredAt", "datetime", True), ("nextDueAt", "datetime", True), ("status", "enum", False)],
    "Treatment": [("summary", "text", False), ("startedAt", "datetime", True), ("status", "enum", False)],
    "MenuItem": [("name", "string", False), ("price", "decimal", False), ("category", "enum", True), ("status", "enum", False)],
    "Table": [("tableNumber", "string", False), ("capacity", "integer", True), ("status", "enum", False)],
    "Reservation": [("reservedAt", "datetime", False), ("partySize", "integer", True), ("status", "enum", False)],
    "KitchenTicket": [("ticketNumber", "string", False), ("status", "enum", False), ("notes", "text", True)],
    "Inventory": [("itemName", "string", False), ("quantity", "integer", False), ("reorderLevel", "integer", True), ("status", "enum", False)],
    "Member": [("name", "string", False), ("email", "email", True), ("membershipStatus", "enum", False)],
    "Trainer": [("name", "string", False), ("specialty", "string", True), ("email", "email", True), ("status", "enum", False)],
    "WorkoutPlan": [("name", "string", False), ("goal", "string", True), ("schedule", "json", True), ("status", "enum", False)],
    "Candidate": [("name", "string", False), ("email", "email", True), ("stage", "enum", False), ("resumeUrl", "url", True)],
    "Interview": [("scheduledAt", "datetime", False), ("stage", "enum", True), ("feedback", "text", True), ("status", "enum", False)],
    "Application": [("appliedAt", "datetime", True), ("status", "enum", False), ("source", "string", True)],
    "Recruiter": [("name", "string", False), ("email", "email", True), ("status", "enum", False)],
    "Agent": [("name", "string", False), ("email", "email", True), ("phone", "string", True), ("status", "enum", False)],
    "Visit": [("scheduledAt", "datetime", False), ("notes", "text", True), ("status", "enum", False)],
    "Vehicle": [("plateNumber", "string", False), ("vehicleType", "enum", True), ("status", "enum", False)],
    "Driver": [("name", "string", False), ("phone", "string", True), ("licenseNumber", "string", True), ("status", "enum", False)],
    "Route": [("name", "string", False), ("origin", "string", True), ("destination", "string", True), ("status", "enum", False)],
    "Shipment": [("trackingNumber", "string", False), ("status", "enum", False), ("weight", "decimal", True)],
    "Delivery": [("deliveredAt", "datetime", True), ("status", "enum", False), ("proofOfDelivery", "url", True)],
    "Warehouse": [("name", "string", False), ("location", "string", True), ("status", "enum", False)],
    "Case": [("caseNumber", "string", False), ("title", "string", False), ("status", "enum", False), ("openedAt", "datetime", True)],
    "Client": [("name", "string", False), ("email", "email", True), ("phone", "string", True), ("status", "enum", False)],
    "Document": [("title", "string", False), ("documentType", "enum", True), ("fileUrl", "url", True), ("status", "enum", False)],
    "CourtDate": [("scheduledAt", "datetime", False), ("courtName", "string", True), ("status", "enum", False)],
    "Lawyer": [("name", "string", False), ("email", "email", True), ("barNumber", "string", True), ("status", "enum", False)],
    "Volunteer": [("name", "string", False), ("email", "email", True), ("phone", "string", True), ("status", "enum", False)],
    "Donation": [("amount", "decimal", False), ("donorName", "string", True), ("receivedAt", "datetime", True), ("status", "enum", False)],
    "Campaign": [("name", "string", False), ("goalAmount", "decimal", True), ("status", "enum", False)],
    "Beneficiary": [("name", "string", False), ("program", "string", True), ("status", "enum", False)],
    "WorkOrder": [("workOrderNumber", "string", False), ("status", "enum", False), ("dueDate", "datetime", True), ("quantity", "integer", True)],
    "Machine": [("name", "string", False), ("machineCode", "string", True), ("status", "enum", False), ("lastMaintenanceAt", "datetime", True)],
    "Material": [("name", "string", False), ("sku", "string", True), ("quantityOnHand", "decimal", True), ("status", "enum", False)],
    "ProductionBatch": [("batchNumber", "string", False), ("startedAt", "datetime", True), ("completedAt", "datetime", True), ("status", "enum", False)],
    "QualityCheck": [("checkType", "enum", False), ("result", "enum", False), ("checkedAt", "datetime", True), ("notes", "text", True)],
    "Farm": [("name", "string", False), ("location", "string", True), ("status", "enum", False)],
    "Field": [("name", "string", False), ("acreage", "decimal", True), ("soilType", "string", True), ("status", "enum", False)],
    "Crop": [("name", "string", False), ("variety", "string", True), ("season", "string", True), ("status", "enum", False)],
    "Harvest": [("harvestedAt", "datetime", True), ("yieldQuantity", "decimal", True), ("status", "enum", False)],
    "Equipment": [("name", "string", False), ("equipmentType", "enum", True), ("status", "enum", False)],
    "IrrigationSchedule": [("scheduledAt", "datetime", False), ("durationMinutes", "integer", True), ("status", "enum", False)],
    "Record": [("name", "string", False), ("status", "enum", False), ("description", "text", True)],
    "Request": [("title", "string", False), ("status", "enum", False), ("description", "text", True)],
    "Lead": [("name", "string", False), ("email", "email", True), ("phone", "string", True), ("status", "enum", False), ("source", "string", True)],
    "Contact": [("firstName", "string", False), ("lastName", "string", False), ("email", "email", True), ("phone", "string", True), ("status", "enum", False)],
    "Company": [("name", "string", False), ("website", "url", True), ("industry", "string", True), ("status", "enum", False)],
    "Deal": [("name", "string", False), ("amount", "decimal", True), ("stage", "enum", False), ("status", "enum", False), ("closeDate", "datetime", True)],
    "Property": [("address", "string", False), ("city", "string", True), ("price", "decimal", True), ("status", "enum", False)],
    "Activity": [("type", "enum", False), ("summary", "text", True), ("dueAt", "datetime", True), ("completed", "boolean", False)],
    "Project": [("name", "string", False), ("description", "text", True), ("status", "enum", False), ("dueDate", "datetime", True)],
    "Milestone": [("name", "string", False), ("dueDate", "datetime", True), ("status", "enum", False)],
    "Task": [("title", "string", False), ("description", "text", True), ("dueDate", "datetime", True), ("priority", "enum", False), ("status", "enum", False)],
    "Comment": [("body", "text", False)],
    "Product": [("name", "string", False), ("sku", "string", True), ("price", "decimal", True), ("quantity", "integer", True), ("reorderLevel", "integer", True), ("status", "enum", False)],
    "StockMovement": [("quantity", "integer", False), ("movementType", "enum", False), ("reason", "string", True), ("occurredAt", "datetime", False)],
    "Supplier": [("name", "string", False), ("email", "email", True), ("phone", "string", True)],
    "Customer": [("name", "string", False), ("email", "email", True), ("phone", "string", True), ("status", "enum", False)],
    "Order": [("orderNumber", "string", False), ("status", "enum", False), ("totalAmount", "decimal", False), ("placedAt", "datetime", True)],
    "Payment": [("amount", "decimal", False), ("status", "enum", False), ("providerReference", "string", True)],
    "Plan": [("name", "string", False), ("price", "decimal", False), ("billingInterval", "enum", False), ("features", "json", True)],
    "Subscription": [("status", "enum", False), ("currentPeriodEnd", "datetime", True)],
    "Employee": [("name", "string", False), ("email", "email", False), ("department", "string", True), ("managerId", "uuid", True), ("status", "enum", False)],
    "LeaveRequest": [("startsAt", "datetime", False), ("endsAt", "datetime", False), ("status", "enum", False), ("reason", "text", True)],
    "PerformanceReview": [("period", "string", False), ("rating", "integer", True), ("summary", "text", True), ("status", "enum", False)],
    "Event": [("name", "string", False), ("startsAt", "datetime", False), ("location", "string", True), ("status", "enum", False)],
    "Attendee": [("name", "string", False), ("email", "email", True), ("ticketCode", "string", True), ("status", "enum", False)],
    "CheckIn": [("checkedInAt", "datetime", False), ("qrCode", "string", True), ("status", "enum", False)],
    "Workspace": [("name", "string", False), ("visibility", "enum", False)],
    "Page": [("title", "string", False), ("body", "text", True), ("status", "enum", False)],
    "Patient": [("name", "string", False), ("dateOfBirth", "datetime", True), ("phone", "string", True), ("status", "enum", False)],
    "MedicalNote": [("summary", "text", False), ("visibility", "enum", False), ("signedAt", "datetime", True)],
    "Invoice": [("invoiceNumber", "string", False), ("status", "enum", False), ("amountDue", "decimal", False), ("dueDate", "datetime", True)],
    "AnalyticsEvent": [("eventName", "string", False), ("entity", "string", True), ("occurredAt", "datetime", False), ("properties", "json", True)],
    "Report": [("name", "string", False), ("period", "string", True), ("definition", "json", True)],
    "Metric": [("name", "string", False), ("value", "decimal", False), ("period", "string", True)],
    "User": [("email", "email", False), ("name", "string", False), ("role", "enum", False), ("status", "enum", False)],
}

RELATION_RULES: list[tuple[str, str, str, str]] = [
    ("Deal", "Company", "companyId", "setNull"),
    ("Deal", "Contact", "contactId", "setNull"),
    ("Property", "Deal", "dealId", "setNull"),
    ("Activity", "Contact", "contactId", "cascade"),
    ("Milestone", "Project", "projectId", "cascade"),
    ("Task", "Project", "projectId", "cascade"),
    ("Task", "User", "assigneeUserId", "setNull"),
    ("Comment", "Task", "taskId", "cascade"),
    ("Comment", "Page", "pageId", "cascade"),
    ("StockMovement", "Product", "productId", "cascade"),
    ("StockMovement", "Supplier", "supplierId", "setNull"),
    ("Order", "Customer", "customerId", "restrict"),
    ("Payment", "Order", "orderId", "setNull"),
    ("Payment", "Customer", "customerId", "restrict"),
    ("Subscription", "Customer", "customerId", "restrict"),
    ("Subscription", "Plan", "planId", "restrict"),
    ("LeaveRequest", "Employee", "employeeId", "cascade"),
    ("PerformanceReview", "Employee", "employeeId", "cascade"),
    ("Attendee", "Event", "eventId", "cascade"),
    ("CheckIn", "Attendee", "attendeeId", "cascade"),
    ("Page", "Workspace", "workspaceId", "cascade"),
    ("MedicalNote", "Patient", "patientId", "cascade"),
    ("Invoice", "Customer", "customerId", "restrict"),
    ("WorkOrder", "Product", "productId", "restrict"),
    ("WorkOrder", "Machine", "machineId", "setNull"),
    ("ProductionBatch", "WorkOrder", "workOrderId", "cascade"),
    ("QualityCheck", "ProductionBatch", "productionBatchId", "cascade"),
    ("Harvest", "Crop", "cropId", "cascade"),
    ("Harvest", "Field", "fieldId", "restrict"),
    ("IrrigationSchedule", "Field", "fieldId", "cascade"),
]


def run_appspec_pipeline(
    prompt: str,
    previous_spec: dict[str, Any] | None = None,
    event_sink: EventSink | None = None,
    gateway: AIGateway | None = None,
) -> dict[str, Any]:
    gateway = gateway or AIGateway()
    start = time.perf_counter()
    stages: list[dict[str, Any]] = []
    validations: dict[str, Any] = {}
    repair_log: list[dict[str, Any]] = []
    stage_outputs: dict[str, Any] = {}

    context: dict[str, Any] = {"prompt": prompt, "previousSpec": previous_spec, "gateway": gateway}

    intent_result = run_stage("intent", lambda: extract_app_intent(prompt, previous_spec, gateway), context, stages, validations, repair_log, event_sink)
    if not intent_result["valid"]:
        return final_result(prompt, False, start, stages, validations, repair_log, gateway, stage_outputs, {}, {}, event_sink, intent_result["output"])
    intent = intent_result["output"]
    stage_outputs["intent"] = intent
    context["intent"] = intent

    schema_result = run_stage("schema", lambda: generate_data_schema(intent, previous_spec, gateway), context, stages, validations, repair_log, event_sink)
    if not schema_result["valid"]:
        return final_result(prompt, False, start, stages, validations, repair_log, gateway, stage_outputs, {}, {}, event_sink, intent)
    data_schema = schema_result["output"]
    stage_outputs["dataSchema"] = data_schema
    context["dataSchema"] = data_schema

    appspec_result = run_stage("appspec", lambda: generate_app_spec(intent, data_schema, previous_spec, gateway), context, stages, validations, repair_log, event_sink)
    app_spec = appspec_result["output"]
    stage_outputs["appSpec"] = app_spec
    if not appspec_result["valid"]:
        return final_result(prompt, False, start, stages, validations, repair_log, gateway, stage_outputs, {}, {}, event_sink, intent)

    emit(event_sink, "stage_start", "runtime", {"stage": "runtime"})
    runtime_start = time.perf_counter()
    runtime = execute_appspec_runtime(app_spec)
    runtime_validation = validate_stage("runtime", runtime)
    validations["runtime"] = runtime_validation
    stage_runtime = round((time.perf_counter() - runtime_start) * 1000, 2)
    stages.append({"name": "runtime", "agent": "Runtime Agent", "status": "complete" if runtime["ok"] else "failed", "latencyMs": stage_runtime, "output": runtime})
    emit(event_sink, "stage_complete" if runtime["ok"] else "stage_failed", "runtime", {"latencyMs": stage_runtime, "output": runtime, "validation": runtime_validation})

    ok = appspec_result["valid"] and runtime["ok"]
    graphs = build_appspec_graphs(app_spec, runtime)
    return final_result(prompt, ok, start, stages, validations, repair_log, gateway, stage_outputs, runtime, graphs, event_sink, intent)


def run_stage(
    stage_name: str,
    producer: Callable[[], dict[str, Any]],
    context: dict[str, Any],
    stages: list[dict[str, Any]],
    validations: dict[str, Any],
    repair_log: list[dict[str, Any]],
    event_sink: EventSink | None,
) -> dict[str, Any]:
    emit(event_sink, "stage_start", stage_name, {"stage": stage_name})
    started = time.perf_counter()
    gateway = context.get("gateway")
    record_start = len(gateway.records) if gateway else 0
    output = producer()
    generation_records = gateway.records[record_start:] if gateway else []
    generation_metadata = stage_generation_metadata(stage_name, generation_records)
    validation = validate_stage(stage_name, output, context)
    if not validation["valid"]:
        repair = repair_stage(stage_name, output, validation, context)
        output = repair["output"]
        validation = repair["validation"]
        repair_log.extend(repair["repairLog"])
        for item in repair["repairLog"]:
            emit(event_sink, "repair_applied", stage_name, item)
    latency_ms = round((time.perf_counter() - started) * 1000, 2)
    status = "complete" if validation["valid"] else "failed"
    stages.append({
        "name": stage_name,
        "agent": agent_name(stage_name),
        "status": status,
        "latencyMs": latency_ms,
        "input": stage_input_summary(stage_name, context),
        "output": output,
        "validation": validation,
        "generation": generation_metadata,
    })
    validations[stage_name] = validation
    emit(event_sink, "stage_complete" if validation["valid"] else "stage_failed", stage_name, {"latencyMs": latency_ms, "output": output, "validation": validation, "generation": generation_metadata})
    return {"output": output, "valid": validation["valid"], "validation": validation}


def extract_app_intent(prompt: str, previous_spec: dict[str, Any] | None, gateway: AIGateway) -> dict[str, Any]:
    gateway.complete("intent", f"Extract AppIntent JSON for: {prompt}")
    base_prompt, clarification_answers = split_clarification_answers(prompt)
    text = normalize_text(prompt)
    token_list = words(base_prompt)
    previous_intent = previous_spec.get("intent") if isinstance(previous_spec, dict) else None
    if previous_intent is None and isinstance(previous_spec, dict):
        previous_intent = {
            "appType": previous_spec.get("appType"),
            "features": [],
        }
    domain_result = detect_domain(text, previous_intent)
    if clarification_answers:
        answer_result = detect_domain(normalize_text(" ".join(clarification_answers)), previous_intent)
        if answer_result["appType"] != "custom":
            domain_result = answer_result
        domain_result["confidence"] = max(float(domain_result["confidence"]), 0.86)
        domain_result["domain_evidence"] = unique([*domain_result.get("domain_evidence", []), *clarification_answers])
    app_type = domain_result["appType"]
    profile = APP_TYPE_PROFILES[app_type]
    features = set(profile["features"])
    prompt_entities = extract_prompt_entities(text)
    explicit_entities = set(prompt_entities)
    entities = [entity for entity in prompt_entities if should_include_extracted_entity(entity, app_type, text)]
    assumptions: list[str] = []

    if domain_result["confidence"] > 0.70:
        for entity in profile["entities"]:
            if should_include_profile_entity(entity, app_type, explicit_entities):
                entities.append(entity)
    elif not entities:
        entities.extend(profile["entities"])

    if previous_spec:
        assumptions.append("Existing AppSpec is preserved and this prompt is treated as a schema evolution request.")
        for entity in previous_spec.get("dataSchema", {}).get("entities", []):
            if entity.get("name") not in entities:
                entities.append(entity["name"])
        for feature in previous_intent.get("features", []) if isinstance(previous_intent, dict) else []:
            features.add(feature)

    for feature, terms in FEATURE_KEYWORDS.items():
        if contains_any(text, terms):
            features.add(feature)
    for entity, terms in ENTITY_KEYWORDS.items():
        if contains_any(text, terms) and entity not in entities and should_include_extracted_entity(entity, app_type, text):
            entities.append(entity)

    if "payments" in features:
        for entity in ["Plan", "Subscription", "Payment"]:
            if entity not in entities:
                entities.append(entity)
        if "Customer" in explicit_entities and "Customer" not in entities:
            entities.append("Customer")
    if "analytics" in features and "AnalyticsEvent" not in entities:
        entities.append("AnalyticsEvent")
    if "auth" in features and "User" not in entities:
        entities.append("User")
    if app_type == "content_platform" and ("doctors" in text or "doctor" in text):
        for entity in ["Patient", "MedicalNote"]:
            if entity not in entities:
                entities.append(entity)
        assumptions.append("Doctor-focused Notion-style request is modeled as a content workspace with patient-linked private notes.")

    integrations = detect_integrations(text)
    if "payments" in features and "stripe" not in integrations:
        integrations.append("stripe")
    if contains_any(text, ["email alert", "email confirmation", "confirmation sent", "sent via gmail"]) and "gmail" not in integrations:
        integrations.append("gmail")

    needs_clarification = domain_result["confidence"] < 0.80 or len(token_list) < 4 or normalize_text(base_prompt) in {"an app", "build app", "build an app", "app"}
    answered_enough = bool(clarification_answers) and domain_result["confidence"] >= 0.80
    if needs_clarification and not answered_enough:
        assumptions.append("Prompt is vague, so the compiler selected a safe authenticated internal-tool MVP.")
        clarification_required = True
        clarification_questions = clarification_questions_for(app_type, text)
        clarification_question = clarification_questions[0]
        clarification_reason = f"Domain confidence {domain_result['confidence']:.2f} is below the 0.80 compilation threshold."
    else:
        clarification_required = False
        clarification_questions = []
        clarification_question = None
        clarification_reason = "Domain confidence met the 0.80 threshold; no clarification is required."
    if clarification_answers and not clarification_required:
        clarification_reason = "Clarification answers were applied and intent extraction was re-run with enough domain confidence."

    if "smart" in token_list or "smarter" in token_list:
        features.add("ai_prioritization")
        assumptions.append("The vague modifier 'smart' is implemented as deterministic AI task prioritization metadata in the MVP.")

    domain_hits = detected_domains(text)
    if len(domain_hits) > 1:
        assumptions.append(f"Conflicting domains detected ({', '.join(domain_hits)}); {profile['label']} was selected as the MVP shell and other domains are modeled as modules.")

    cuts = overscope_cuts(features, text)
    if cuts:
        assumptions.append(f"Over-scoped request reduced to MVP; deferred capabilities: {', '.join(cuts)}.")
        for cut in cuts:
            features.discard(cut)

    if "auth" not in features:
        features.add("auth")
        assumptions.append("Email/password auth is included because generated business apps need tenant-scoped ownership.")
    if "rbac" not in features:
        features.add("rbac")
        assumptions.append("Default admin/member RBAC is included for safe production execution.")
    assumptions.append("All generated entities are tenant-scoped with tenantId for multi-tenant safety.")

    intent = {
        "appName": infer_app_name(prompt, profile["label"], previous_spec),
        "appType": app_type,
        "domain": profile["domain"],
        "confidence": domain_result["confidence"],
        "domain_evidence": domain_result.get("domain_evidence", []),
        "domain_reasoning": domain_reasoning(profile, domain_result.get("domain_evidence", []), domain_hits, text),
        "features": sorted(features),
        "entities": unique(entities),
        "integrations_requested": valid_integrations(integrations),
        "assumptions": sorted(unique(assumptions)),
        "clarification_required": clarification_required,
        "clarification_question": clarification_question,
        "clarification_questions": clarification_questions,
        "clarification_answers": clarification_answers,
        "clarification_reason": clarification_reason,
    }
    return intent


def generate_data_schema(intent: dict[str, Any], previous_spec: dict[str, Any] | None, gateway: AIGateway) -> dict[str, Any]:
    gateway.complete("schema", f"Generate DataSchema from AppIntent: {intent}")
    previous_entities = [
        entity.get("name")
        for entity in previous_spec.get("dataSchema", {}).get("entities", [])
        if isinstance(previous_spec, dict) and entity.get("name")
    ] if isinstance(previous_spec, dict) else []
    entity_names = unique([*previous_entities, *intent["entities"]])
    if not entity_names:
        entity_names = intent["entities"]
    for relation in RELATION_RULES:
        child, parent = relation[0], relation[1]
        if child in entity_names and parent not in entity_names and child not in {"Comment"}:
            entity_names.append(parent)
    entities = [entity_schema(name) for name in unique(entity_names)]
    by_name = {entity["name"]: entity for entity in entities}
    for child, parent, foreign_key, on_delete in RELATION_RULES:
        if child not in by_name or parent not in by_name:
            continue
        child_entity = by_name[child]
        parent_entity = by_name[parent]
        ensure_field(child_entity, relation_field(foreign_key, parent))
        ensure_relation(child_entity, {"type": "belongsTo", "target": parent, "foreignKey": foreign_key, "onDelete": on_delete})
        ensure_relation(parent_entity, {"type": "hasMany", "target": child, "foreignKey": foreign_key, "onDelete": on_delete})
    return {"entities": sorted(entities, key=lambda item: item["name"])}


def generate_app_spec(intent: dict[str, Any], data_schema: dict[str, Any], previous_spec: dict[str, Any] | None, gateway: AIGateway) -> dict[str, Any]:
    gateway.complete("appspec", f"Generate AppSpec from DataSchema: {data_schema}")
    entities = [entity["name"] for entity in data_schema["entities"]]
    primary = first_product_entity(entities)
    roles = roles_for_intent(intent)
    pages = [
        {"name": "Dashboard", "route": "/dashboard", "layout": "dashboard", "boundEntity": primary, "components": ["card", "chart", "table"]},
        *[
            {
                "name": f"{entity} List",
                "route": f"/{slugify(entity)}",
                "layout": "list",
                "boundEntity": entity,
                "components": ["table", "form"],
            }
            for entity in entities
            if entity != "User"
        ],
    ]
    api_endpoints: list[dict[str, Any]] = []
    for entity in entities:
        api_endpoints.extend(entity_endpoints(entity, auth_required=True))
    auth_rules = {"roles": roles, "permissionMatrix": permission_matrix(roles, entities)}
    hooks, workflows = workflow_stubs(intent, entities, primary)
    spec = {
        "appName": intent["appName"],
        "appType": intent["appType"],
        "assumptions": intent["assumptions"],
        "dataSchema": data_schema,
        "pages": pages,
        "apiEndpoints": dedupe_routes(api_endpoints),
        "authRules": auth_rules,
        "integrationHooks": hooks,
        "workflowStubs": workflows,
    }
    if previous_spec:
        spec["assumptions"] = sorted(unique([*spec["assumptions"], "Schema evolution preserved existing entities and routes before applying additive changes."]))
    return spec


GENERIC_ENTITY_GUARDRAIL = {"Project", "Task", "Deal", "Customer", "Company"}


def split_clarification_answers(prompt: str) -> tuple[str, list[str]]:
    marker = "Clarification:"
    if marker not in prompt:
        return prompt, []
    base, answer_text = prompt.split(marker, 1)
    answers = [
        answer.strip(" -\t")
        for answer in answer_text.replace("\r", "\n").split("\n")
        if answer.strip(" -\t")
    ]
    return base.strip() or prompt, answers


def detect_domain(text: str, previous_intent: dict[str, Any] | None) -> dict[str, Any]:
    scores: list[tuple[float, str, list[str]]] = []
    for app_type, profile in APP_TYPE_PROFILES.items():
        matches = [keyword for keyword in profile["keywords"] if contains_any(text, [keyword])]
        entity_matches = [
            entity
            for entity in profile["entities"]
            if any(contains_any(text, [term]) for term in ENTITY_KEYWORDS.get(entity, [entity]))
        ]
        score = len(matches) + (0.6 * len(entity_matches))
        if app_type == "custom":
            score = min(score, 0.5)
        scores.append((score, app_type, unique([*matches, *entity_matches])))
    scores.sort(key=lambda item: (-item[0], item[1]))
    if previous_intent and text.startswith(("add ", "also ", "include ", "then ", "and ")):
        top_score, top_type, evidence = scores[0]
        if top_score <= 1 or top_type == "analytics":
            app_type = previous_intent.get("appType", "custom")
            return {"appType": app_type, "confidence": 0.82 if app_type != "custom" else 0.45, "domain_evidence": evidence or ["previous app state"]}
    if scores and scores[0][0] > 0:
        top_score, app_type, evidence = scores[0]
        confidence = round(min(0.98, 0.36 + (top_score * 0.17)), 2)
        return {"appType": app_type, "confidence": confidence, "domain_evidence": evidence}
    if previous_intent and previous_intent.get("appType"):
        return {"appType": previous_intent["appType"], "confidence": 0.68, "domain_evidence": ["previous app state"]}
    return {"appType": "custom", "confidence": 0.35, "domain_evidence": []}


def clarification_questions_for(app_type: str, text: str) -> list[str]:
    if app_type == "crm":
        return [
            "What type of CRM should this be?",
            "Should it be sales, recruitment, real estate, healthcare, or customer support?",
        ]
    if app_type == "custom" or "management platform" in text:
        return [
            "What industry is this app for?",
            "Who are the primary users and what records should they manage?",
        ]
    label = APP_TYPE_PROFILES.get(app_type, APP_TYPE_PROFILES["custom"])["label"]
    return [f"Should I proceed with a {label} MVP, and are there any required records I should include?"]


def domain_reasoning(profile: dict[str, Any], evidence: list[str], domain_hits: list[str], text: str) -> str:
    label = profile["label"]
    evidence_preview = ", ".join(evidence[:5]) if evidence else "general app language"
    reason = f"Detected {label.lower()} concepts from evidence: {evidence_preview}."
    if "crm" in text and profile["domain"] != "crm":
        reason += " CRM was interpreted as a business function rather than the primary domain."
    if len(domain_hits) > 1:
        reason += f" Competing domains were detected ({', '.join(domain_hits)}), so the domain with stronger specific evidence was selected."
    return reason


def choose_app_type(text: str, previous_intent: dict[str, Any] | None) -> str:
    return detect_domain(text, previous_intent)["appType"]


def extract_prompt_entities(text: str) -> list[str]:
    entities: list[str] = []
    for entity, terms in ENTITY_KEYWORDS.items():
        if contains_any(text, terms):
            entities.append(entity)
    return unique(entities)


def should_include_profile_entity(entity: str, app_type: str, explicit_entities: set[str]) -> bool:
    if entity not in GENERIC_ENTITY_GUARDRAIL:
        return True
    if entity in explicit_entities:
        return True
    return app_type in {"crm", "project_management", "real_estate"} and entity in set(APP_TYPE_PROFILES[app_type]["entities"])


def should_include_extracted_entity(entity: str, app_type: str, text: str) -> bool:
    if entity in {"Record", "Request"}:
        return app_type == "custom"
    if entity not in GENERIC_ENTITY_GUARDRAIL:
        return True
    if app_type in {"crm", "project_management", "real_estate", "ecommerce"}:
        return True
    return False


def detected_domains(text: str) -> list[str]:
    domains = []
    for app_type, profile in APP_TYPE_PROFILES.items():
        if app_type == "custom":
            continue
        keyword_matches = [keyword for keyword in profile["keywords"] if contains_any(text, [keyword])]
        entity_matches = [
            entity
            for entity in profile["entities"]
            if any(contains_any(text, [term]) for term in ENTITY_KEYWORDS.get(entity, [entity]))
        ]
        if len(keyword_matches) + len(entity_matches) >= 2:
            domains.append(app_type)
    return sorted(set(domains))


def detect_integrations(text: str) -> list[str]:
    found: list[str] = []
    for integration_id, aliases in INTEGRATION_ALIASES.items():
        if integration_id == "notion" and contains_any(text, ["like notion", "notion for"]):
            continue
        if contains_any(text, aliases):
            found.append(integration_id)
    if contains_any(text, ["email alert", "email confirmation"]):
        found.append("gmail")
    return unique(found)


def overscope_cuts(features: set[str], text: str) -> list[str]:
    cuts: list[str] = []
    for feature in ["real_time_chat", "file_uploads", "native_mobile"]:
        if feature in features:
            cuts.append(feature)
    if len(features) > 9 and "marketplace" in features and not contains_any(text, ["vendors", "listings", "buyers"]):
        cuts.append("marketplace")
    return sorted(unique(cuts))


def infer_app_name(prompt: str, fallback_label: str, previous_spec: dict[str, Any] | None) -> str:
    text = normalize_text(prompt)
    if previous_spec and text.startswith(("add ", "also ", "include ")):
        return previous_spec.get("appName", previous_spec.get("app", {}).get("name", f"{fallback_label} App"))
    if "school" in text:
        return "School ERP"
    if "hospital" in text:
        return "Hospital App"
    if "veterinary" in text or "vet" in text:
        return "Veterinary Clinic App"
    if "restaurant" in text:
        return "Restaurant App"
    if "recruitment" in text or "recruiting" in text:
        return "Recruitment App"
    if "logistics" in text:
        return "Logistics App"
    if "ngo" in text or "nonprofit" in text:
        return "NGO App"
    if "legal" in text or "case management" in text:
        return "Legal Case Management App"
    if "manufacturing" in text or "factory" in text:
        return "Manufacturing App"
    if "agriculture" in text or "farm" in text:
        return "Agriculture App"
    if "crm" in text:
        return "CRM"
    if "task manager" in text:
        return "Task Manager"
    if "inventory" in text or "warehouse" in text:
        return "Inventory System"
    if "e-commerce" in text or "ecommerce" in text:
        return "E-Commerce Backend"
    if "event" in text:
        return "Event Management Platform"
    if "hr" in text:
        return "HR Tool"
    return f"{fallback_label} App"


def entity_schema(name: str) -> dict[str, Any]:
    fields = [
        {"name": "id", "type": "uuid", "nullable": False, "isRelation": False, "isPrimary": True, "isUnique": True, "references": None},
        {"name": "tenantId", "type": "uuid", "nullable": False, "isRelation": False, "isPrimary": False, "isUnique": False, "references": None},
    ]
    for field_name, field_type, nullable in FIELD_TEMPLATES.get(name, [("name", "string", False), ("status", "enum", False), ("description", "text", True)]):
        fields.append({"name": field_name, "type": field_type, "nullable": nullable, "isRelation": field_name.endswith("Id"), "isPrimary": False, "isUnique": field_name in {"email", "sku", "orderNumber", "invoiceNumber"}, "references": None})
    fields.extend([
        {"name": "createdAt", "type": "datetime", "nullable": False, "isRelation": False, "isPrimary": False, "isUnique": False, "references": None},
        {"name": "updatedAt", "type": "datetime", "nullable": False, "isRelation": False, "isPrimary": False, "isUnique": False, "references": None},
    ])
    return {"name": name, "tableName": pluralize(slugify(name)), "fields": dedupe_fields(fields), "relations": []}


def relation_field(name: str, target: str) -> dict[str, Any]:
    return {"name": name, "type": "uuid", "nullable": False, "isRelation": True, "isPrimary": False, "isUnique": False, "references": target}


def ensure_field(entity: dict[str, Any], field: dict[str, Any]) -> None:
    if not any(existing["name"] == field["name"] for existing in entity["fields"]):
        entity["fields"].append(field)


def ensure_relation(entity: dict[str, Any], relation: dict[str, Any]) -> None:
    if not any(existing["type"] == relation["type"] and existing["target"] == relation["target"] and existing["foreignKey"] == relation["foreignKey"] for existing in entity["relations"]):
        entity["relations"].append(relation)


def dedupe_fields(fields: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    output: list[dict[str, Any]] = []
    for field in fields:
        if field["name"] not in seen:
            seen.add(field["name"])
            output.append(field)
    return output


def first_product_entity(entities: list[str]) -> str:
    for candidate in entities:
        if candidate not in {"User", "Plan", "Subscription", "Payment", "AnalyticsEvent"}:
            return candidate
    return entities[0] if entities else "Record"


def roles_for_intent(intent: dict[str, Any]) -> list[str]:
    roles = ["admin", "member"]
    for role in APP_TYPE_PROFILES[intent["appType"]]["roles"]:
        if role not in roles:
            roles.append(role)
    if "analytics" in intent["features"] and "analyst" not in roles:
        roles.append("analyst")
    if "customer" in [slugify(entity) for entity in intent["entities"]] and "customer" not in roles:
        roles.append("customer")
    return roles


def permission_matrix(roles: list[str], entities: list[str]) -> list[dict[str, Any]]:
    matrix = []
    for role in roles:
        for entity in entities:
            if role == "admin":
                read = write = delete = True
            elif role in {"viewer", "analyst"}:
                read, write, delete = True, False, False
            elif role == "customer" and entity not in {"Order", "Payment", "Customer", "Subscription"}:
                read, write, delete = False, False, False
            else:
                read, write, delete = True, entity not in {"AnalyticsEvent"}, False
            matrix.append({"role": role, "entity": entity, "read": read, "write": write, "delete": delete})
    return matrix


def entity_endpoints(entity: str, auth_required: bool) -> list[dict[str, Any]]:
    table = pluralize(slugify(entity))
    return [
        {"path": f"/api/{table}", "method": "GET", "handlerDescription": f"List {entity} records.", "boundEntity": entity, "authRequired": auth_required, "rateLimit": False},
        {"path": f"/api/{table}", "method": "POST", "handlerDescription": f"Create {entity} record.", "boundEntity": entity, "authRequired": auth_required, "rateLimit": True},
        {"path": f"/api/{table}/{{id}}", "method": "GET", "handlerDescription": f"Read one {entity} record.", "boundEntity": entity, "authRequired": auth_required, "rateLimit": False},
        {"path": f"/api/{table}/{{id}}", "method": "PATCH", "handlerDescription": f"Update one {entity} record.", "boundEntity": entity, "authRequired": auth_required, "rateLimit": True},
        {"path": f"/api/{table}/{{id}}", "method": "DELETE", "handlerDescription": f"Delete one {entity} record.", "boundEntity": entity, "authRequired": auth_required, "rateLimit": True},
    ]


def workflow_stubs(intent: dict[str, Any], entities: list[str], primary: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    hooks: list[dict[str, Any]] = []
    workflows: list[dict[str, Any]] = []
    for integration_id in intent["integrations_requested"]:
        entity, event, condition, action_id, payload = workflow_plan(integration_id, entities, intent)
        hook = {
            "integration": integration_id,
            "trigger": event,
            "action": action_id,
            "entity": entity,
            "payloadSchema": {key: infer_payload_type(value) for key, value in payload.items()},
        }
        if integration_exists(integration_id) and action_exists(integration_id, action_id):
            hooks.append(hook)
            workflows.append({
                "name": workflow_name(integration_id, entity, condition),
                "trigger": {"entity": entity, "event": event if event in {"created", "updated", "deleted", "status_changed"} else "updated", "condition": condition},
                "integration": integration_id,
                "action": action_id,
                "payload": payload,
            })
    return hooks, workflows


def workflow_plan(integration_id: str, entities: list[str], intent: dict[str, Any]) -> tuple[str, str, str | None, str, dict[str, str]]:
    if integration_id == "slack":
        entity = "Task" if "Task" in entities else "LeaveRequest" if "LeaveRequest" in entities else first_product_entity(entities)
        condition = "dueDate < now() && status != 'done'" if entity == "Task" else "status == 'approved'" if entity == "LeaveRequest" else None
        return entity, "status_changed", condition, "send_message", {"channel": "#ops", "text": f"{entity}.status + ' changed'", "recordId": f"{entity}.id"}
    if integration_id == "whatsapp":
        entity = "Deal" if "Deal" in entities else "Event" if "Event" in entities else "Booking" if "Booking" in entities else first_product_entity(entities)
        condition = "status == 'closed'" if entity == "Deal" else "status == 'confirmed'"
        return entity, "status_changed", condition, "send_template_message", {"to": f"{entity}.phone", "templateName": f"{slugify(entity)}_status_update", "variables": f"{entity}.json"}
    if integration_id == "gmail":
        entity = "Order" if "Order" in entities else "Product" if "Product" in entities else "LeaveRequest" if "LeaveRequest" in entities else first_product_entity(entities)
        condition = "quantity <= reorderLevel" if entity == "Product" else None
        return entity, "updated" if condition else "created", condition, "send_email", {"to": f"{entity}.email", "subject": f"{entity} notification", "body": f"{entity}.summary"}
    if integration_id == "stripe":
        entity = "Subscription" if "Subscription" in entities else "Payment" if "Payment" in entities else first_product_entity(entities)
        return entity, "created", "status == 'active' || status == 'succeeded'", "manage_subscription", {"customerId": f"{entity}.customerId", "priceId": "Plan.providerPriceId", "mode": "create_or_update"}
    if integration_id == "jira":
        entity = "Task" if "Task" in entities else first_product_entity(entities)
        return entity, "created", None, "create_issue", {"projectKey": "ONE", "summary": f"{entity}.title", "description": f"{entity}.description"}
    if integration_id == "google_sheets":
        entity = "Project" if "Project" in entities else "Task" if "Task" in entities else first_product_entity(entities)
        return entity, "updated", "weekly_progress_ready == true", "append_row", {"spreadsheetId": "configured_google_sheet", "sheetName": "Weekly Progress", "row": f"{entity}.json"}
    if integration_id == "webhook":
        entity = first_product_entity(entities)
        return entity, "updated", None, "post_payload", {"url": "configured_webhook_url", "payload": f"{entity}.json", "hmacSignature": "computed"}
    entity = first_product_entity(entities)
    return entity, "updated", None, first_action(integration_id), {"recordId": f"{entity}.id", "tenantId": f"{entity}.tenantId"}


def workflow_name(integration_id: str, entity: str, condition: str | None) -> str:
    suffix = f" when {condition}" if condition else ""
    return f"{title_case(integration_id)} workflow for {entity}{suffix}"


def infer_payload_type(mapping: str) -> str:
    if mapping.endswith(".id") or mapping.endswith("Id"):
        return "uuid"
    if "email" in mapping.lower():
        return "email"
    if "json" in mapping.lower() or mapping.startswith("{"):
        return "json"
    if "amount" in mapping.lower() or "price" in mapping.lower():
        return "decimal"
    return "string"


def build_appspec_graphs(app_spec: dict[str, Any], runtime: dict[str, Any]) -> dict[str, Any]:
    entities = app_spec.get("dataSchema", {}).get("entities", [])
    return {
        "entityRelationships": {
            "nodes": [{"id": entity["name"], "label": entity["name"], "type": "entity"} for entity in entities],
            "edges": [
                {"from": entity["name"], "to": relation["target"], "label": relation["type"]}
                for entity in entities
                for relation in entity.get("relations", [])
            ],
        },
        "apiDependencies": {
            "nodes": [
                *[{"id": entity["name"], "label": entity["name"], "type": "entity"} for entity in entities],
                *[{"id": f"{endpoint['method']}:{endpoint['path']}", "label": endpoint["path"], "type": "endpoint"} for endpoint in app_spec.get("apiEndpoints", [])],
            ],
            "edges": [{"from": f"{endpoint['method']}:{endpoint['path']}", "to": endpoint["boundEntity"], "label": endpoint["method"]} for endpoint in app_spec.get("apiEndpoints", [])],
        },
        "rbac": {
            "nodes": [
                *[{"id": role, "label": role, "type": "role"} for role in app_spec.get("authRules", {}).get("roles", [])],
                *[{"id": entity["name"], "label": entity["name"], "type": "entity"} for entity in entities],
            ],
            "edges": [
                {"from": permission["role"], "to": permission["entity"], "label": "/".join(action for action in ["read" if permission["read"] else "", "write" if permission["write"] else "", "delete" if permission["delete"] else ""] if action)}
                for permission in app_spec.get("authRules", {}).get("permissionMatrix", [])
                if permission.get("read") or permission.get("write") or permission.get("delete")
            ],
        },
        "pageEndpointMappings": {
            "nodes": [
                *[{"id": page["route"], "label": page["name"], "type": "page"} for page in app_spec.get("pages", [])],
                *[{"id": endpoint["path"], "label": endpoint["path"], "type": "endpoint"} for endpoint in app_spec.get("apiEndpoints", [])],
            ],
            "edges": [
                {"from": page["route"], "to": endpoint["path"], "label": page["boundEntity"]}
                for page in app_spec.get("pages", [])
                for endpoint in app_spec.get("apiEndpoints", [])
                if endpoint["boundEntity"] == page["boundEntity"]
            ][:80],
        },
        "runtimeExecution": {
            "nodes": [{"id": check["name"], "label": check["name"], "type": "runtime", "status": "passed" if check["ok"] else "failed"} for check in runtime.get("checks", [])],
            "edges": [
                {"from": runtime["checks"][index]["name"], "to": runtime["checks"][index + 1]["name"], "label": "then"}
                for index in range(max(0, len(runtime.get("checks", [])) - 1))
            ],
        },
        "integrationWorkflows": {
            "nodes": integration_workflow_nodes(app_spec.get("workflowStubs", [])),
            "edges": integration_workflow_edges(app_spec.get("workflowStubs", [])),
        },
    }


def integration_workflow_nodes(workflows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    for workflow in workflows:
        trigger = workflow.get("trigger", {})
        trigger_id = f"{workflow['name']}:trigger"
        integration_id = f"{workflow['name']}:integration"
        action_id = f"{workflow['name']}:action"
        nodes.extend([
            {"id": trigger_id, "label": f"{trigger.get('entity')} {trigger.get('event')}", "type": "entity"},
            {"id": integration_id, "label": title_case(workflow.get("integration")), "type": "integration"},
            {"id": action_id, "label": workflow.get("action"), "type": "endpoint"},
        ])
    return nodes


def integration_workflow_edges(workflows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    edges: list[dict[str, Any]] = []
    for workflow in workflows:
        trigger_id = f"{workflow['name']}:trigger"
        integration_id = f"{workflow['name']}:integration"
        action_id = f"{workflow['name']}:action"
        edges.extend([
            {"from": trigger_id, "to": integration_id, "label": workflow.get("trigger", {}).get("condition") or "triggers"},
            {"from": integration_id, "to": action_id, "label": "calls"},
        ])
    return edges


def final_result(
    prompt: str,
    ok: bool,
    start: float,
    stages: list[dict[str, Any]],
    validations: dict[str, Any],
    repair_log: list[dict[str, Any]],
    gateway: AIGateway,
    stage_outputs: dict[str, Any],
    runtime: dict[str, Any],
    graphs: dict[str, Any],
    event_sink: EventSink | None,
    intent: dict[str, Any] | None,
) -> dict[str, Any]:
    latency_ms = round((time.perf_counter() - start) * 1000, 2)
    app_spec = stage_outputs.get("appSpec", {})
    validation_errors = [error for report in validations.values() for error in report.get("errors", [])]
    result = {
        "ok": ok,
        "jobStatus": "complete" if ok else "failed",
        "promptHash": stable_hash(prompt),
        "intent": intent or stage_outputs.get("intent", {}),
        "dataSchema": stage_outputs.get("dataSchema", app_spec.get("dataSchema", {})),
        "appSpec": app_spec,
        "stages": stages,
        "validation": {
            "valid": not validation_errors,
            "reports": validations,
            "errors": validation_errors,
            "failureTypes": sorted({item["errorCode"] for item in validation_errors}),
            "counts": {"errors": len(validation_errors), "warnings": sum(len(report.get("warnings", [])) for report in validations.values())},
        },
        "repairLog": repair_log,
        "runtime": runtime,
        "metrics": {
            "latencyMs": latency_ms,
            "stageCount": len(stages),
            "repairCount": len(repair_log),
            "failureCount": len(validation_errors),
            "runtimeExecutionSuccessRate": runtime.get("diagnostics", {}).get("summary", {}).get("successRate", 0),
            "ambiguityScore": ambiguity_score(intent or {}),
            "migrationMetrics": {"preservedEntities": len((stage_outputs.get("dataSchema") or {}).get("entities", [])), "destructiveChanges": 0},
            "estimatedCostUsd": gateway.cost_breakdown()["estimatedUsd"],
        },
        "costBreakdown": gateway.cost_breakdown(),
        "generationMetadata": build_generation_metadata(stages, gateway.cost_breakdown()),
        "domainDiagnostics": build_domain_diagnostics(intent or {}),
        "agents": build_agents(stages),
        "graphs": graphs,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
    }
    emit(event_sink, "generation_complete", "compiler", {"ok": ok, "metrics": result["metrics"], "appSpec": app_spec})
    return result


def build_agents(stages: list[dict[str, Any]]) -> dict[str, Any]:
    agents = []
    for stage in stages:
        agents.append({
            "id": slugify(stage["agent"]),
            "name": stage["agent"],
            "stage": stage["name"],
            "status": stage["status"],
            "latencyMs": stage["latencyMs"],
            "input": stage.get("input", {}),
            "output": stage.get("output", {}),
            "validation": stage.get("validation", {}),
            "generation": stage.get("generation", {}),
        })
    return {
        "agents": agents,
        "edges": [
            {"from": agents[index]["id"], "to": agents[index + 1]["id"], "label": "passes validated output"}
            for index in range(max(0, len(agents) - 1))
        ],
    }


def stage_input_summary(stage_name: str, context: dict[str, Any]) -> dict[str, Any]:
    if stage_name == "intent":
        return {"prompt": context.get("prompt", "")}
    if stage_name == "schema":
        return {"intentEntities": context.get("intent", {}).get("entities", [])}
    if stage_name == "appspec":
        return {"schemaEntities": [entity["name"] for entity in context.get("dataSchema", {}).get("entities", [])]}
    return {}


def agent_name(stage_name: str) -> str:
    return {
        "intent": "Intent Agent",
        "schema": "Schema Agent",
        "appspec": "Design Agent",
        "runtime": "Runtime Agent",
    }.get(stage_name, title_case(stage_name))


def stage_generation_metadata(stage_name: str, records: list[dict[str, Any]]) -> dict[str, Any]:
    if not records:
        return {
            "stage": stage_name,
            "source": "deterministic_fallback",
            "records": [],
            "provider": None,
            "model": None,
            "latency_ms": 0,
            "tokens": 0,
            "cost": 0,
            "fallback_used": False,
        }
    selected = next((record for record in reversed(records) if record.get("status") in {"ok", "fallback", "simulated"}), records[-1])
    return {
        "stage": stage_name,
        "provider": selected.get("provider"),
        "model": selected.get("model"),
        "latency_ms": selected.get("latencyMs", 0),
        "tokens": selected.get("tokens", 0),
        "cost": selected.get("costUsd", 0),
        "source": selected.get("source", "deterministic_fallback"),
        "fallback_used": bool(selected.get("fallbackUsed") or selected.get("status") == "fallback" or any(record.get("fallbackUsed") for record in records)),
        "provider_chain": selected.get("providerChain", []),
        "records": records,
    }


def build_generation_metadata(stages: list[dict[str, Any]], cost_breakdown: dict[str, Any]) -> dict[str, Any]:
    by_stage = {stage["name"]: stage.get("generation", {}) for stage in stages if stage.get("generation")}
    return {
        "stages": by_stage,
        "records": cost_breakdown.get("records", []),
        "providerChain": cost_breakdown.get("providerChain", []),
        "liveMode": cost_breakdown.get("liveMode", False),
        "fallbackUsed": any(record.get("fallbackUsed") or record.get("status") == "fallback" for record in cost_breakdown.get("records", [])),
        "sourceSummary": dict_from_counts(record.get("source", "deterministic_fallback") for record in cost_breakdown.get("records", [])),
    }


def build_domain_diagnostics(intent: dict[str, Any]) -> dict[str, Any]:
    return {
        "domain": intent.get("domain"),
        "confidence": intent.get("confidence"),
        "evidence": intent.get("domain_evidence", []),
        "reasoning": intent.get("domain_reasoning"),
        "clarificationRequired": intent.get("clarification_required", False),
        "clarificationReason": intent.get("clarification_reason"),
        "clarificationQuestions": intent.get("clarification_questions", []),
        "clarificationAnswers": intent.get("clarification_answers", []),
    }


def dict_from_counts(items) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        counts[item] = counts.get(item, 0) + 1
    return counts


def ambiguity_score(intent: dict[str, Any]) -> float:
    if not intent:
        return 1.0
    score = 0.2
    if intent.get("clarification_required"):
        score += 0.45
    if intent.get("appType") == "custom":
        score += 0.15
    if len(intent.get("entities", [])) <= 2:
        score += 0.1
    return round(min(score, 1.0), 2)


def emit(event_sink: EventSink | None, event: str, stage: str, payload: dict[str, Any]) -> None:
    if event_sink:
        event_sink({"event": event, "stage": stage, "timestamp": datetime.now(timezone.utc).isoformat(), "payload": payload})


def dedupe_routes(endpoints: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    output: list[dict[str, Any]] = []
    for endpoint in endpoints:
        key = f"{endpoint['method']}:{endpoint['path']}"
        if key not in seen:
            seen.add(key)
            output.append(endpoint)
    return output


def unique(items: list[Any]) -> list[Any]:
    seen: set[Any] = set()
    output: list[Any] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            output.append(item)
    return output
