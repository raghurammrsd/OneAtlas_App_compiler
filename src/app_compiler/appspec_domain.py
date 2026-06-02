from __future__ import annotations

from typing import Any


DOMAIN_ENTITY_RULES: dict[str, dict[str, set[str]]] = {
    "school_erp": {
        "required": {"Student", "Teacher", "Parent", "Attendance", "Fee"},
        "allowed": {"Student", "Teacher", "Parent", "Class", "Section", "Attendance", "Exam", "Grade", "Subject", "Fee", "User", "AnalyticsEvent"},
        "forbidden": {"Deal", "Lead", "Property", "Customer", "Company"},
    },
    "hospital": {
        "required": {"Patient", "Doctor", "Appointment"},
        "allowed": {"Patient", "Doctor", "Appointment", "Prescription", "MedicalRecord", "Ward", "Billing", "InsuranceClaim", "User", "AnalyticsEvent"},
        "forbidden": {"Deal", "Lead", "Property", "Customer", "Company"},
    },
    "veterinary_clinic": {
        "required": {"Pet", "Owner", "Veterinarian", "Appointment"},
        "allowed": {"Pet", "Owner", "Veterinarian", "Appointment", "Vaccination", "Treatment", "Prescription", "User", "AnalyticsEvent"},
        "forbidden": {"Deal", "Lead", "Property", "Customer", "Company"},
    },
    "restaurant": {
        "required": {"Order", "MenuItem", "Table"},
        "allowed": {"Order", "MenuItem", "Table", "Reservation", "KitchenTicket", "Inventory", "User", "AnalyticsEvent"},
        "forbidden": {"Deal", "Lead", "Property", "Customer", "Company"},
    },
    "gym": {
        "required": {"Member", "Trainer", "WorkoutPlan"},
        "allowed": {"Member", "Trainer", "WorkoutPlan", "Subscription", "Attendance", "Payment", "Plan", "User", "AnalyticsEvent"},
        "forbidden": {"Deal", "Lead", "Property", "Customer", "Company"},
    },
    "recruitment": {
        "required": {"Candidate", "Job", "Interview", "Application", "Recruiter"},
        "allowed": {"Candidate", "Job", "Interview", "Application", "Recruiter", "User", "AnalyticsEvent"},
        "forbidden": {"Deal", "Lead", "Property", "Customer", "Company"},
    },
    "real_estate": {
        "required": {"Property", "Lead", "Agent"},
        "allowed": {"Property", "Lead", "Agent", "Deal", "Visit", "Owner", "Contact", "User", "AnalyticsEvent"},
        "forbidden": {"Project", "Task", "Candidate", "Patient", "Pet"},
    },
    "logistics": {
        "required": {"Vehicle", "Driver", "Route", "Shipment", "Warehouse"},
        "allowed": {"Vehicle", "Driver", "Route", "Shipment", "Delivery", "Warehouse", "User", "AnalyticsEvent"},
        "forbidden": {"Deal", "Lead", "Property", "Customer", "Company"},
    },
    "legal": {
        "required": {"Case", "Client", "Document", "CourtDate", "Lawyer"},
        "allowed": {"Case", "Client", "Document", "CourtDate", "Lawyer", "User", "AnalyticsEvent"},
        "forbidden": {"Deal", "Lead", "Property", "Customer", "Company"},
    },
    "ngo": {
        "required": {"Volunteer", "Donation", "Campaign", "Beneficiary"},
        "allowed": {"Volunteer", "Donation", "Campaign", "Event", "Beneficiary", "User", "AnalyticsEvent"},
        "forbidden": {"Deal", "Lead", "Property", "Customer", "Company"},
    },
    "manufacturing": {
        "required": {"Product", "WorkOrder", "Machine", "Material", "QualityCheck"},
        "allowed": {"Product", "WorkOrder", "Machine", "Material", "ProductionBatch", "QualityCheck", "Supplier", "Inventory", "User", "AnalyticsEvent"},
        "forbidden": {"Deal", "Lead", "Property", "Customer", "Company"},
    },
    "agriculture": {
        "required": {"Farm", "Field", "Crop", "Harvest", "Equipment"},
        "allowed": {"Farm", "Field", "Crop", "Harvest", "Equipment", "IrrigationSchedule", "Inventory", "User", "AnalyticsEvent"},
        "forbidden": {"Deal", "Lead", "Property", "Customer", "Company"},
    },
}

PAYMENT_SUPPORT_ENTITIES = {"Plan", "Subscription", "Payment"}


def domain_rule_for(intent_or_domain: Any) -> dict[str, set[str]] | None:
    if isinstance(intent_or_domain, str):
        key = intent_or_domain
    elif isinstance(intent_or_domain, dict):
        key = str(intent_or_domain.get("domain") or intent_or_domain.get("appType") or "")
    else:
        key = str(getattr(intent_or_domain, "domain", "") or getattr(intent_or_domain, "appType", ""))
    return DOMAIN_ENTITY_RULES.get(key)


def domain_consistency_issues(intent_or_domain: Any, entities: list[str] | set[str]) -> dict[str, list[str]]:
    rule = domain_rule_for(intent_or_domain)
    if not rule:
        return {"missing": [], "forbidden": []}
    entity_set = set(entities)
    allowed = set(rule["allowed"])
    if any(entity in entity_set for entity in PAYMENT_SUPPORT_ENTITIES):
        allowed.update(PAYMENT_SUPPORT_ENTITIES)
    forbidden = sorted(entity_set & set(rule["forbidden"]))
    outside_allowed = sorted(entity for entity in entity_set - allowed if entity not in PAYMENT_SUPPORT_ENTITIES)
    return {
        "missing": sorted(set(rule["required"]) - entity_set),
        "forbidden": sorted(set(forbidden) | set(outside_allowed)),
    }


def repair_domain_entities(intent_or_domain: Any, entities: list[str]) -> list[str]:
    rule = domain_rule_for(intent_or_domain)
    if not rule:
        return unique_entities(entities)
    issues = domain_consistency_issues(intent_or_domain, entities)
    forbidden = set(issues["forbidden"])
    repaired = [entity for entity in entities if entity not in forbidden]
    for required in sorted(rule["required"]):
        if required not in repaired:
            repaired.append(required)
    return unique_entities(repaired)


def unique_entities(entities: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for entity in entities:
        if entity and entity not in seen:
            seen.add(entity)
            output.append(entity)
    return output
